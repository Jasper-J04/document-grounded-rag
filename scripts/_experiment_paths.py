"""Locate the data directory shared by the current experiment's tools."""

import os
from pathlib import Path

OUTPUT_ROOT = Path(__file__).resolve().parents[1] / "output"
BATCH = Path(os.environ.get("RAG_EXPERIMENT_DIR", OUTPUT_ROOT / ".work")).resolve()
DATA = BATCH / "data"
