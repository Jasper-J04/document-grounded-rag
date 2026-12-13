"""Expose only grouped metrics from archived benchmark summaries."""

import re
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .index import ROOT


router = APIRouter()
ARCHIVE = ROOT / "output"
STUDIES = {
    "formal": ("runs/formal", "cpu-local"),
    "pilot": ("runs/pilot", "pilot-local"),
}


class Measurement(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    scope: Literal["all", "django", "flask"]
    method: Literal["bm25", "dense", "rrf"]
    top_k: int
    n: int
    answerable_n: int
    median_ms: float
    p95_ms: float


class Retrieval(Measurement):
    evidence_recall: float | None
    all_evidence_hit: float | None


class Pair(Measurement):
    setting: Literal["unchecked", "checked"]
    answerable_coverage: float | None
    correct_refusal: float | None
    cited_evidence_recall: float | None
    shown_claims: int
    flagged_claims: int


class Summary(BaseModel):
    retrieval: list[Retrieval] = Field(min_length=1)
    paired: list[Pair]


@router.get("/api/experiments")
def experiments():
    batches = []
    for batch in sorted(ARCHIVE.glob("????-??-??-*"), reverse=True):
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}-[\w-]+", batch.name):
            continue
        studies = {}
        for study, folders in STUDIES.items():
            for folder in folders:
                source = batch / "data" / folder / "summary.json"
                try:
                    if not source.is_file() or source.resolve() != source:
                        continue
                    summary = Summary.model_validate_json(source.read_bytes())
                except (OSError, ValidationError):
                    # An incomplete batch must not hide the other archives.
                    continue
                studies[study] = {"source": source.relative_to(ARCHIVE).as_posix(), **summary.model_dump()}
                break
        if studies:
            batches.append({"id": batch.name, "studies": studies})
    return {"batches": batches}
