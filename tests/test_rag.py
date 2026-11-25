import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from time import sleep
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from rag.app import create_app
from rag.benchmark import GOLD, read_questions, span_count
from rag.index import CorpusIndex, ROOT
from rag.models import ChatClient, Embedder
from rag.pipeline import Ask, Draft, Pipeline, context_for


ROUTING = "Which Django URL pattern wins when two patterns match, and which request path attribute is checked?"


class RAGTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = TemporaryDirectory()
        cls.index = CorpusIndex(Path(cls.directory.name))

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def pipeline(self, handler, backend="local", max_calls=None):
        url = "http://127.0.0.1:8081/v1" if backend == "local" else "https://models.example.test/v1"
        chat = ChatClient(backend, url, "test-model", key="test-key" if backend == "hosted" else "",
                          max_calls=max_calls, transport=httpx.MockTransport(handler))
        embedder = Embedder("http://127.0.0.1:8082/v1")
        self.addCleanup(chat.client.close)
        self.addCleanup(embedder.client.close)
        return Pipeline(self.index, {backend: chat}, embedder)

    def test_corpus_scope_and_exact_lines(self):
        hits = self.index.retrieve(ROUTING, "django", "bm25", 5)
        self.assertTrue(any("topics/http/urls.txt" in h.chunk.path for h in hits))
        for hit in hits:
            self.assertEqual(hit.chunk.framework, "django")
            raw = (ROOT / hit.chunk.path).read_text(encoding="utf-8").splitlines()
            self.assertEqual(hit.chunk.text, "\n".join(raw[hit.chunk.start_line - 1:hit.chunk.end_line]))
            self.assertTrue(hit.chunk.source_url.endswith(f"#L{hit.chunk.start_line}-L{hit.chunk.end_line}"))
        both = self.index.retrieve("How should Django and Flask deploy to production?", "both", "bm25", 3)
        self.assertEqual({hit.chunk.framework for hit in both}, {"django", "flask"})
        self.assertEqual(self.index.retrieve(ROUTING, "django", "bm25", 5), hits)
        clipped = context_for(ROUTING, [hit.public(i) for i, hit in enumerate(hits, 1)])
        self.assertEqual(len(clipped), 5)
        for excerpt in clipped:
            lines = (ROOT / excerpt["path"]).read_text(encoding="utf-8").splitlines()
            self.assertEqual(excerpt["text"], "\n".join(lines[excerpt["start_line"] - 1:excerpt["end_line"]]))
            self.assertTrue(excerpt["source_url"].endswith(f'#L{excerpt["start_line"]}-L{excerpt["end_line"]}'))

    def test_annotations_and_coverage(self):
        rows = read_questions(GOLD, self.index)
        self.assertEqual(len(rows), 66)
        self.assertEqual(sum(len(r["scope"]) == 2 for r in rows), 6)
        self.assertEqual(sum(r["status"] == "insufficient_evidence" for r in rows), 12)
        evidence = [{"path": "a", "start_line": 1, "end_line": 3}, {"path": "a", "start_line": 4, "end_line": 5}]
        self.assertEqual(span_count([("a", 2, 5), ("b", 2, 5)], evidence), 1)

    @staticmethod
    def reply(value):
        return httpx.Response(200, json={
            "model": "test-model", "choices": [{"message": {"content": json.dumps(value)}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 5, "completion_tokens": 8},
        })

    def test_ask_stream_and_citation_check(self):
        calls = []

        def handler(request):
            request_body = json.loads(request.content)
            calls.append(request_body)
            self.assertEqual(request.url.path, "/v1/chat/completions")
            self.assertEqual(request_body["response_format"]["type"], "json_object")
            if len(calls) == 1:
                return self.reply({
                    "claims": [
                        {"text": "The first match wins.", "evidence_ids": ["S1"]},
                        {"text": "The last match wins.", "evidence_ids": ["S1"]},
                    ],
                    "missing_information": "",
                })
            return self.reply({"verdicts": [
                {"claim_id": "C1", "status": "supported", "reason": "The source says first."},
                {"claim_id": "C2", "status": "conflicting", "reason": "The source says first, not last."},
            ]})

        with TestClient(create_app(self.pipeline(handler))) as client:
            response = client.post("/api/ask", json={"question": ROUTING, "scope": "django", "top_k": 3})
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/event-stream", response.headers["content-type"])
        events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
        self.assertEqual([e["stage"] for e in events if e.get("status") == "started"],
                         ["retrieval", "generation", "verification"])
        self.assertEqual(events[-1]["answer"]["claims"][0]["text"], "The first match wins.")
        self.assertEqual(events[-1]["answer"]["issues"][0]["status"], "conflicting")
        actual_outputs = [e["output"].get("response", {}) for e in events if isinstance(e.get("output"), dict)]
        self.assertTrue(any("verdicts" in call.get("content", "") for call in actual_outputs))
        self.assertEqual(len(calls), 2)
        retrieval = next(e for e in events if e.get("stage") == "retrieval" and e.get("status") == "complete")
        self.assertEqual(retrieval["settings"]["method"], "bm25")
        self.assertEqual(retrieval["settings"]["top_k"], 3)
        self.assertEqual(retrieval["settings"]["collections"], {"django": self.index.collections["django"]["version"]})
        self.assertEqual([e["rank"] for e in retrieval["output"]], [1, 2, 3])
        self.assertEqual(events[-1]["settings"], retrieval["settings"])

    def test_checking_comparison_reuses_one_draft_and_ranked_evidence(self):
        row = next(row for row in read_questions(GOLD, self.index) if row["id"] == "django-12")
        calls = []

        def handler(request):
            data = json.loads(json.loads(request.content)["messages"][1]["content"])
            calls.append(data)
            if "question" in data:
                self.assertEqual(set(data), {"question", "excerpts"})
                return self.reply({"claims": [{"text": "A cited claim.", "evidence_ids": ["S1"]}], "missing_information": ""})
            self.assertEqual(set(data), {"checks", "excerpts"})
            return self.reply({"verdicts": [{"claim_id": "C1", "status": "insufficient_evidence", "reason": "Unrelated passage."}]})

        pipeline = self.pipeline(handler)
        with patch.object(pipeline, "retrieve", wraps=pipeline.retrieve) as retrieval, TestClient(create_app(pipeline)) as client:
            response = client.post("/api/ask?compare_checking=true", json={
                "question": row["question"], "scope": "django", "top_k": 3, "verify": False,
            })
        events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
        a, b = (e for e in events if e["type"] in ("baseline", "result"))
        self.assertEqual(retrieval.call_count, 1)
        self.assertEqual(len(calls), 2)
        self.assertEqual(a["request_id"], b["request_id"])
        self.assertEqual(a["answer"]["evidence"], b["answer"]["evidence"])
        self.assertEqual(a["settings"], {**b["settings"], "verify": False})
        self.assertTrue(b["settings"]["verify"])
        self.assertEqual(a["answer"]["claims"][0]["text"], b["answer"]["issues"][0]["text"])
        self.assertEqual(a["reference"]["retrieved_spans"], 0)
        self.assertEqual(b["reference"]["spans"], 1)

    def test_bad_citation_is_flagged_without_model(self):
        def handler(request):
            self.fail("Invalid evidence should not be sent to the model.")
        pipeline = self.pipeline(handler)
        query = Ask(question=ROUTING, verify=True)
        draft = Draft(claims=[{"text": "Last match wins.", "evidence_ids": ["S9"]}], missing_information="")
        result, trace = pipeline.present(query, draft, pipeline.retrieve(query))
        self.assertEqual(result["status"], "insufficient_evidence")
        self.assertEqual(result["issues"][0]["status"], "insufficient_evidence")
        self.assertEqual(trace, {})
        omitted = Draft.model_validate({"claims": [{"text": "Last match wins."}], "missing_information": ""})
        ui, _ = pipeline.present(query, omitted, pipeline.retrieve(query))
        self.assertEqual(ui["issues"][0]["evidence_ids"], [])

    def test_hosted_contract_and_budget(self):
        def handler(request):
            self.assertEqual(request.url.host, "models.example.test")
            self.assertEqual(request.headers["Authorization"], "Bearer test-key")
            sent = json.loads(request.content)
            self.assertEqual(sent["response_format"]["type"], "json_schema")
            self.assertTrue(sent["response_format"]["json_schema"]["strict"])
            self.assertIn("max_completion_tokens", sent)
            return self.reply({"claims": [], "missing_information": "The manuals give no live metrics."})
        pipeline = self.pipeline(handler, backend="hosted", max_calls=1)
        query = Ask(question=ROUTING, backend="hosted")
        trace = list(pipeline.stream(query))
        self.assertEqual(trace[-1]["answer"]["status"], "insufficient_evidence")
        self.assertNotIn("test-key", json.dumps(trace))
        blocked = list(pipeline.stream(query))
        self.assertEqual(blocked[-1]["type"], "error")
        self.assertIn("limit", blocked[-1]["message"])

    def test_unavailable_model_is_an_execution_error(self):
        pipeline = self.pipeline(lambda request: httpx.Response(503))
        events = list(pipeline.stream(Ask(question=ROUTING)))
        self.assertEqual(events[-1]["type"], "error")
        self.assertEqual(events[-2]["stage"], "generation")
        self.assertIn("503", events[-1]["message"])
        self.assertEqual(events[-2]["output"], {"http_status": 503})

    def test_bad_model_json_shows_the_service_reply_in_debug(self):
        pipeline = self.pipeline(lambda request: self.reply({"unexpected": "proof of received payload"}))
        events = list(pipeline.stream(Ask(question=ROUTING)))
        self.assertEqual(events[-1]["type"], "error")
        self.assertIn("proof of received payload", events[-2]["output"]["content"])

    def test_stream_keeps_connection_active_during_model_call(self):
        def handler(request):
            sleep(0.05)
            return self.reply({"claims": [], "missing_information": "No evidence determines the answer."})
        with patch("rag.app.HEARTBEAT_SECONDS", 0.01), TestClient(create_app(self.pipeline(handler))) as client:
            body = client.post("/api/ask", json={"question": ROUTING}).text
        self.assertIn(": keep-alive\n\n", body)
        self.assertIn('"type":"result"', body)
