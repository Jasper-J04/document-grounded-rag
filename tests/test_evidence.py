import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from rag.app import create_app
from rag.index import ROOT, CorpusIndex
from rag.pipeline import Pipeline, context_for


class EvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = cls.enterClassContext(TemporaryDirectory())
        cls.index = CorpusIndex(Path(directory))
        cls.client = cls.enterClassContext(TestClient(create_app(Pipeline(cls.index, {}, None))))

    def test_original_passage_matches_snapshot_and_contains_model_excerpt(self):
        question = "Which matching Django URL pattern wins?"
        hits = self.index.retrieve(question, "django", "bm25", 5)
        excerpts = context_for(question, [hit.public(i) for i, hit in enumerate(hits, 1)])
        excerpt = next(item for item in excerpts if "retrieved_start_line" in item)
        response = self.client.get("/api/evidence/" + excerpt["id"])
        self.assertEqual(response.status_code, 200)
        passage = response.json()
        self.assertEqual(passage["path"], excerpt["path"])
        self.assertEqual(passage["start_line"], excerpt["retrieved_start_line"])
        self.assertEqual(passage["end_line"], excerpt["retrieved_end_line"])
        self.assertTrue(passage["source_url"].endswith(f'#L{passage["start_line"]}-L{passage["end_line"]}'))
        lines = (ROOT / passage["path"]).read_text(encoding="utf-8").splitlines()
        self.assertEqual(passage["text"], "\n".join(lines[passage["start_line"] - 1:passage["end_line"]]))
        self.assertIn(excerpt["text"], passage["text"])

    def test_only_indexed_ids_are_accepted(self):
        for identifier in ("0" * 20, "S1", "README.md", "..%2FREADME.md"):
            with self.subTest(identifier=identifier):
                self.assertEqual(self.client.get("/api/evidence/" + identifier).status_code, 404)
