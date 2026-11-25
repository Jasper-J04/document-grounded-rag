import json
from collections import defaultdict
from functools import cache

from .index import ROOT


GOLD = ROOT / "data" / "annotations" / "test.jsonl"


@cache
def reference_questions():
    if not GOLD.is_file():
        return {}
    rows = [json.loads(line) for line in GOLD.read_text(encoding="utf-8").splitlines()]
    return {(row["question"], frozenset(row["scope"])): row for row in rows}


def reference_for(question: str, collections: dict[str, str]):
    scope = frozenset(f"{framework}@{version}" for framework, version in collections.items())
    return reference_questions().get((question, scope))


def required_spans(row: dict):
    return sorted({
        (span["path"], span["start_line"], span["end_line"])
        for claim in row["claims"] for span in claim["evidence"]
    })


def span_count(spans: list, evidence: list[dict]) -> int:
    ranges = defaultdict(list)
    for hit in evidence:
        ranges[hit["path"]].append((hit["start_line"], hit["end_line"]))
    covered = 0
    for path, start, end in spans:
        current = start
        for low, high in sorted(ranges[path]):
            if low <= current <= high:
                current = high + 1
            if current > end:
                covered += 1
                break
    return covered
