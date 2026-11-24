import asyncio
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from rag.app import create_app
from rag.chat import ChatInput, chat_stream
from rag.models import ChatClient


class LocalChatTests(unittest.TestCase):
    def setUp(self):
        self.local = ChatClient("local", "http://127.0.0.1:18081/v1", "test-model")
        self.addCleanup(self.local.client.close)
        self.app = create_app(SimpleNamespace(clients={"local": self.local}))

    def upstream(self, generate, *, context_size=8192):
        def handler(request):
            if request.url.path == "/props":
                return httpx.Response(200, json={
                    "model_alias": self.local.model, "default_generation_settings": {"n_ctx": context_size},
                })
            body = json.loads(request.content)
            if request.url.path == "/apply-template":
                self.assertTrue(body["add_generation_prompt"])
                return httpx.Response(200, json={"prompt": json.dumps(body["messages"])})
            if request.url.path == "/tokenize":
                self.assertTrue(body["add_special"] and body["parse_special"])
                messages = json.loads(body["content"])
                count = sum(8 + len(message["content"]) for message in messages)
                return httpx.Response(200, json={"tokens": [0] * count})
            self.assertEqual(request.url.path, "/v1/chat/completions")
            return generate(body)

        return httpx.AsyncClient(base_url="http://127.0.0.1:18081", transport=httpx.MockTransport(handler))

    def ask(self, upstream, payload):
        with patch("rag.chat.httpx.AsyncClient", return_value=upstream), TestClient(self.app) as client:
            response = client.post("/api/chat", json=payload)
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/event-stream", response.headers["content-type"])
        return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]

    def test_stream_keeps_whole_recent_turns_under_token_budget(self):
        def generate(body):
            self.assertTrue(body["stream"])
            self.assertEqual(body["max_tokens"], 1024)
            self.assertNotIn("response_format", body)
            self.assertEqual(body["messages"][1:], [
                {"role": "user", "content": "Remember CI-73."},
                {"role": "assistant", "content": "Recorded."},
                {"role": "user", "content": "What is the code?"},
            ])
            deltas = [
                {"choices": [{"delta": {"content": "代号是 "}}]},
                {"choices": [{"delta": {"content": "CI-73"}}]},
                {"choices": [{"delta": {}, "finish_reason": "stop"}]},
            ]
            wire = "".join(f"data: {json.dumps(delta)}\n\n" for delta in deltas) + "data: [DONE]\n\n"
            return httpx.Response(200, text=wire)

        events = self.ask(self.upstream(generate), {"message": "What is the code?", "history": [
            {"user": "x" * 7000, "assistant": "Old turn"}, {"user": "Remember CI-73.", "assistant": "Recorded."},
        ]})
        self.assertEqual(events[0]["model"], "test-model")
        self.assertEqual(events[0]["history_turns"], 1)
        self.assertEqual(events[0]["input_budget"], 7000)
        self.assertLessEqual(events[0]["input_tokens"], events[0]["input_budget"])
        self.assertEqual("".join(event["text"] for event in events if event["type"] == "delta"), "代号是 CI-73")
        self.assertEqual(events[-1], {"type": "done", "finish_reason": "stop"})

    def test_oversized_message_uses_runtime_context_limit(self):
        upstream = self.upstream(lambda _body: self.fail("An oversized message should never generate."), context_size=4096)
        events = self.ask(upstream, {"message": "字" * 3100})
        self.assertEqual([event["type"] for event in events], ["error"])
        self.assertIn("Split it into smaller messages", events[0]["message"])

    def test_offline_model_reports_an_error(self):
        def offline(request):
            raise httpx.ConnectError("Connection refused", request=request)

        upstream = httpx.AsyncClient(base_url="http://127.0.0.1:18081", transport=httpx.MockTransport(offline))
        events = self.ask(upstream, {"message": "Hello"})
        self.assertEqual([event["type"] for event in events], ["error"])
        self.assertIn("offline", events[0]["message"])

    def test_closing_stream_while_waiting_releases_model_connection(self):
        class PendingReply(httpx.AsyncByteStream):
            closed = False

            async def __aiter__(self):
                yield await asyncio.Future()

            async def aclose(self):
                self.closed = True

        reply = PendingReply()
        upstream = self.upstream(lambda _body: httpx.Response(200, stream=reply))

        async def close_during_heartbeat():
            events = chat_stream(self.local, ChatInput(message="Hello"))
            try:
                self.assertIn('"type":"context"', await anext(events))
                self.assertEqual(await asyncio.wait_for(anext(events), 1), ": keep-alive\n\n")
            finally:
                await events.aclose()

        with patch("rag.chat.httpx.AsyncClient", return_value=upstream), patch("rag.chat.HEARTBEAT_SECONDS", 0.01):
            asyncio.run(close_during_heartbeat())
        self.assertTrue(reply.closed)
        self.assertTrue(upstream.is_closed)
