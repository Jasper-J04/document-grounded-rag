import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

from rag.app import create_app
from rag.experiments import ARCHIVE


class ExperimentTests(unittest.TestCase):
    def setUp(self):
        # Avoid starting model clients and building an index for an archive-only read.
        self.client = TestClient(create_app())
        self.addCleanup(self.client.close)

    def test_archived_layouts_and_metrics(self):
        response = self.client.get("/api/experiments")
        self.assertEqual(response.status_code, 200)
        batches = response.json()["batches"]
        ids = [batch["id"] for batch in batches]
        self.assertEqual(ids, sorted(ids, reverse=True))
        for batch_id, latency in [
            ("2026-11-26-cloud-rerun", 2.5),
            ("2026-11-24-initial-evaluation", 2.06),
        ]:
            studies = batches[ids.index(batch_id)]["studies"]
            formal = studies["formal"]
            runs = [row for row in formal["retrieval"] if row["scope"] == "all"]
            self.assertEqual(len(runs), 9)
            self.assertEqual(runs[0]["evidence_recall"], 0.6812)
            self.assertEqual(runs[0]["median_ms"], latency)
            self.assertEqual(sum(row["n"] for row in formal["paired"]
                                 if row["scope"] == "all" and row["setting"] == "checked"), 240)
            self.assertEqual(studies["pilot"]["retrieval"][0]["n"], 11)
            self.assertNotIn("cross_diagnostics", formal)
            self.assertNotIn("question_id", response.text)

    def test_ignores_non_archives_malformed_data_and_external_links(self):
        archived = ARCHIVE / "2026-11-26-cloud-rerun/data/runs/formal/summary.json"
        with TemporaryDirectory() as directory, patch("rag.experiments.ARCHIVE", Path(directory).resolve()):
            root = Path(directory)
            self.assertEqual(self.client.get("/api/experiments").json(), {"batches": []})
            for name in (".work", "2026-12-01-incomplete", "2026-12-01-link", "2026-12-01-ok"):
                path = root / name / "data/runs/formal/summary.json"
                path.parent.mkdir(parents=True)
                if name.endswith("-link"):
                    try:
                        path.symlink_to(archived)
                    except OSError:
                        continue  # Some Windows installations disallow symlinks.
                else:
                    path.write_bytes(b"{" if name.endswith("-incomplete") else archived.read_bytes())
            batches = self.client.get("/api/experiments").json()["batches"]
            self.assertEqual([batch["id"] for batch in batches], ["2026-12-01-ok"])
            self.assertEqual(list(batches[0]["studies"]), ["formal"])
