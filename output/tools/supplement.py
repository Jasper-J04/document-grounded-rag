"""Add a balanced nine-setting QA comparison and cross-manual retrieval runs."""

from concurrent.futures import ThreadPoolExecutor
from itertools import product
from pathlib import Path
from random import Random
from time import perf_counter
import argparse
import json

from rag.benchmark import (
    GOLD, MAIN_CONFIGS, PILOT, locators, measure, read_questions, scope_of,
    stem, write_json, write_lines,
)
from rag.index import METHODS, TOP_K, CorpusIndex
from rag.models import ServiceError, configured_clients
from rag.pipeline import Ask, Pipeline, elapsed
from rag.reference import required_spans, span_count
from scripts._lock import file_lock


OUTPUT = Path(__file__).resolve().parents[1] / "runs" / "supplement"
CATEGORIES = ("single_passage", "multi_passage", "insufficient_evidence")
EXTRA_SETTINGS = tuple(setting for setting in product(METHODS, TOP_K) if setting not in MAIN_CONFIGS)


def cohorts(rows):
    random = Random(5701)
    selected, reviewed = [], []
    for scope, category in product(("django", "flask"), CATEGORIES):
        candidates = [row for row in rows if scope_of(row) == scope and row["category"] == category]
        sample = random.sample(candidates, 4)
        selected.extend(sample[:2])
        reviewed.extend(sample)
    return selected, reviewed


def cross_retrieval(rows, pipeline):
    for row in rows:
        if scope_of(row) != "both":
            continue
        start = perf_counter()
        vector = pipeline.embedder.encode([row["question"]], query=True)[0]
        embedding_ms = elapsed(start)
        gold = required_spans(row)
        for method, k in product(METHODS, TOP_K):
            ask = Ask(question=row["question"], scope="both", method=method, top_k=k)
            start = perf_counter()
            hits = pipeline.retrieve(ask, query_vector=vector)
            yield {
                **stem(row, method, k), "evidence": locators(hits), "gold_spans": len(gold),
                "gold_hits": span_count(gold, hits), "search_ms": elapsed(start),
                "embedding_ms": embedding_ms if method != "bm25" else 0.0,
            }


def run(retrieval_only=False):
    index = CorpusIndex()
    clients, embedder = configured_clients()
    try:
        pipeline = Pipeline(index, clients, embedder)
        formal = read_questions(GOLD, index)
        pilot = read_questions(PILOT, index)
        selected, reviewed = cohorts(formal)
        manifest = {
            "seed": 5701, "selection": "first two of the benchmark's four reviewed cases per framework and category",
            "qa_question_ids": [row["id"] for row in selected],
            "review_question_ids": [row["id"] for row in reviewed],
            "settings_measured_here": [list(setting) for setting in EXTRA_SETTINGS],
            "settings_from_formal_run": [list(setting) for setting in MAIN_CONFIGS],
            "cross_retrieval_question_ids": [row["id"] for row in formal + pilot if scope_of(row) == "both"],
            "qa_workers": 2, "formal_manifest": "../formal/manifest.json",
        }
        metadata = OUTPUT / "manifest.json"
        if metadata.is_file() and json.loads(metadata.read_text(encoding="utf-8")) != manifest:
            raise ValueError("Supplemental checkpoints were made with a different cohort.")
        write_json(metadata, manifest)
        retrieval = OUTPUT / "cross-retrieval.jsonl"
        if not retrieval.is_file():
            records = list(cross_retrieval(formal + pilot, pipeline))
            write_lines(retrieval, records)
            print(f"Cross-manual retrieval: {len(records)} runs", flush=True)
        if retrieval_only:
            return

        cache = OUTPUT / ".cases"
        cache.mkdir(exist_ok=True)

        def complete(case):
            row, method, k = case
            target = cache / f"{row['id']}-{method}-{k}.json"
            if target.is_file():
                return json.loads(target.read_text(encoding="utf-8"))
            try:
                record = measure(row, method, k, pipeline, "local")
            except ServiceError as error:
                return {**stem(row, method, k), "error": str(error), "output": error.output}
            write_json(target, record)
            print(f"Measured {row['id']} {method}/{k}", flush=True)
            return record

        cases = [(row, method, k) for row, (method, k) in product(selected, EXTRA_SETTINGS)]
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(complete, cases))
        pairs = [row for row in results if "error" not in row]
        write_lines(OUTPUT / "paired.jsonl", pairs)
        errors = [row for row in results if "error" in row]
        if errors:
            with (OUTPUT / "failures.jsonl").open("a", encoding="utf-8") as failed:
                for error in errors:
                    failed.write(json.dumps(error, ensure_ascii=False) + "\n")
            raise ServiceError(f"{len(pairs)} of {len(cases)} extra QA pairs finished. Re-run the missing cases.")
        print(f"Completed all {len(pairs)} supplemental QA pairs.", flush=True)
    finally:
        for client in clients.values():
            client.client.close()
        embedder.client.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--retrieval-only", action="store_true")
    options = parser.parse_args()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with file_lock(OUTPUT / ".run.lock", wait=False):
        run(options.retrieval_only)
