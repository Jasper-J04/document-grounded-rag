import argparse
import csv
import hashlib
import json
import platform
from concurrent.futures import ThreadPoolExecutor
from importlib.metadata import version
from pathlib import Path
from random import Random
from tempfile import NamedTemporaryFile
from time import perf_counter

import numpy as np

from scripts._experiment_paths import DATA
from scripts._lock import file_lock

from .index import CANDIDATES, CORPUS, METHODS, ROOT, RRF_CONSTANT, TOP_K, CorpusIndex
from .models import ServiceError, configured_clients
from .pipeline import Ask, CONTEXT_CHARS_PER_PASSAGE, GENERATION_VERSION, Pipeline, VERIFICATION_VERSION, context_for, elapsed
from .reference import GOLD, required_spans, span_count


PILOT = ROOT / "data" / "annotations" / "pilot.jsonl"
MAIN_CONFIGS = (("bm25", 3), ("bm25", 8), ("rrf", 3), ("rrf", 8))
CROSS_CONFIG = ("rrf", 5)


def write_json(path: Path, value):
    with NamedTemporaryFile(mode="w", dir=path.parent, delete=False, encoding="utf-8") as output:
        output.write(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    Path(output.name).replace(path)


def write_lines(path: Path, rows: list[dict]):
    with NamedTemporaryFile(mode="w", dir=path.parent, delete=False, encoding="utf-8") as output:
        for row in rows:
            output.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
    Path(output.name).replace(path)


def read_questions(path: Path, index: CorpusIndex) -> list[dict]:
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    allowed = {chunk.path: (chunk.framework, chunk.version) for chunk in index.chunks.values()}
    known = set()
    for row in rows:
        if row["id"] in known:
            raise ValueError(f"Duplicate case ID: {row['id']}")
        known.add(row["id"])
        if row["status"] not in {"insufficient_evidence", "answerable"}:
            raise ValueError(f"Invalid answerability label: {row['id']}")
        if (row["status"] == "answerable") != bool(row["claims"]):
            raise ValueError(f"Expected evidence claims for {row['id']}")
        if not row["claims"] and not row["missing_information"]:
            raise ValueError(f"Missing insufficiency rationale: {row['id']}")
        for claim in row["claims"]:
            if not claim["evidence"]:
                raise ValueError(f"Unannotated claim: {row['id']}")
            for span in claim["evidence"]:
                framework, revision = allowed[span["path"]]
                if f"{framework}@{revision}" not in row["scope"]:
                    raise ValueError(f"Evidence outside selected scope: {row['id']}")
                lines = (ROOT / span["path"]).read_text(encoding="utf-8").splitlines()
                start, stop = span["start_line"], span["end_line"]
                if not (1 <= start <= stop <= len(lines)) or "\n".join(lines[start - 1:stop]) != span["quote"]:
                    raise ValueError(f"Evidence text or line mismatch: {row['id']}")
    return rows


def scope_of(row: dict) -> str:
    return "both" if len(row["scope"]) == 2 else row["scope"][0].split("@")[0]


def stem(row: dict, method: str, k: int) -> dict:
    return {
        "question_id": row["id"], "scope": scope_of(row), "category": row["category"],
        "method": method, "top_k": k, "expected_answerable": row["status"] == "answerable",
    }


def locators(evidence: list[dict]) -> list[dict]:
    return [{key: value for key, value in hit.items() if key != "text"} for hit in evidence]


def retrieval_experiment(rows, pipeline):
    records = []
    for row in rows:
        if scope_of(row) == "both":
            continue
        begin = perf_counter()
        vector = pipeline.embedder.encode([row["question"]], query=True)[0]
        embedding_ms = elapsed(begin)
        gold = required_spans(row)
        for method in METHODS:
            for k in TOP_K:
                ask = Ask(question=row["question"], scope=scope_of(row), method=method, top_k=k)
                begin = perf_counter()
                hits = pipeline.retrieve(ask, query_vector=vector)
                records.append({
                    **stem(row, method, k), "evidence": locators(hits), "gold_spans": len(gold),
                    "gold_hits": span_count(gold, hits), "search_ms": elapsed(begin),
                    "embedding_ms": embedding_ms if method != "bm25" else 0.0,
                })
    return records


def measure(row, method, k, pipeline, backend):
    ask = Ask(question=row["question"], scope=scope_of(row), method=method, top_k=k, backend=backend)
    begin = perf_counter()
    hits = context_for(ask.question, pipeline.retrieve(ask))
    retrieval_ms = elapsed(begin)
    draft, generation = pipeline.generate(ask, hits)
    unchecked, _ = pipeline.present(ask.model_copy(update={"verify": False}), draft, hits)
    checked, verification = pipeline.present(ask, draft, hits)
    gold = required_spans(row)
    evidence = locators(hits)

    def compact(result):
        used = set(ref for claim in result["claims"] for ref in claim["evidence_ids"])
        cited = [hit for hit in evidence if hit["evidence_id"] in used]
        return {
            **{k: v for k, v in result.items() if k != "evidence"},
            "cited_gold_hits": span_count(gold, cited),
        }

    return {
        **stem(row, method, k), "question": row["question"], "gold_spans": len(gold),
        "evidence": evidence, "draft": draft.model_dump(), "retrieval_ms": retrieval_ms,
        "generation": generation, "verification": verification,
        "unchecked": compact(unchecked), "checked": compact(checked),
    }


def quantile(values, percent):
    return round(float(np.percentile(values, percent)), 2) if values else None


def ratio(numerator, denominator):
    return round(numerator / denominator, 4) if denominator else None


def summarize(retrieval, paired):
    retrieval_summary = []
    main = [row for row in paired if row["scope"] != "both"]
    paired_summary = []
    for framework in ("all", "django", "flask"):
        for method in METHODS:
            for k in TOP_K:
                group = [r for r in retrieval if r["method"] == method and r["top_k"] == k
                         and framework in ("all", r["scope"])]
                valid = [r for r in group if r["gold_spans"]]
                times = [r["search_ms"] + r["embedding_ms"] for r in group]
                if not group:
                    continue
                retrieval_summary.append({
                    "scope": framework, "method": method, "top_k": k, "n": len(group), "answerable_n": len(valid),
                    "evidence_recall": ratio(sum(r["gold_hits"] for r in valid), sum(r["gold_spans"] for r in valid)),
                    "all_evidence_hit": ratio(sum(r["gold_hits"] == r["gold_spans"] for r in valid), len(valid)),
                    "median_ms": quantile(times, 50), "p95_ms": quantile(times, 95),
                })
        for method, k in MAIN_CONFIGS:
            group = [r for r in main if r["method"] == method and r["top_k"] == k and framework in ("all", r["scope"])]
            if not group:
                continue
            for setting in ("unchecked", "checked"):
                answerable = [r for r in group if r["expected_answerable"]]
                unanswerable = [r for r in group if not r["expected_answerable"]]
                shown = [claim for r in group for claim in r[setting]["claims"]]
                blocked = [issue for r in group for issue in r[setting]["issues"]]
                times = [
                    r["retrieval_ms"] + r["generation"].get("elapsed_ms", 0.0)
                    + (r["verification"].get("elapsed_ms", 0.0) if setting == "checked" else 0.0)
                    for r in group
                ]
                paired_summary.append({
                    "scope": framework, "method": method, "top_k": k, "setting": setting, "n": len(group),
                    "answerable_n": len(answerable), "insufficient_n": len(unanswerable),
                    "answerable_coverage": ratio(sum(bool(r[setting]["claims"]) for r in answerable), len(answerable)),
                    "false_refusal": ratio(sum(not r[setting]["claims"] for r in answerable), len(answerable)),
                    "correct_refusal": ratio(sum(not r[setting]["claims"] for r in unanswerable), len(unanswerable)),
                    "cited_evidence_recall": ratio(sum(r[setting]["cited_gold_hits"] for r in answerable),
                                                   sum(r["gold_spans"] for r in answerable)),
                    "shown_claims": len(shown), "flagged_claims": len(blocked),
                    "median_ms": quantile(times, 50), "p95_ms": quantile(times, 95),
                    "generation_output_tokens": sum(r["generation"].get("completion_tokens") or 0 for r in group),
                    "verification_output_tokens": sum(r["verification"].get("completion_tokens") or 0 for r in group)
                    if setting == "checked" else 0,
                })
    return {
        "retrieval_records": len(retrieval), "main_pairs": len(main),
        "cross_diagnostics": [r for r in paired if r["scope"] == "both"],
        "retrieval": retrieval_summary, "paired": paired_summary,
    }


def blind_review(path: Path, rows: list[dict], pairs: list[dict]):
    random = Random(5701)
    sampled = []
    for scope in ("django", "flask"):
        for category in ("single_passage", "multi_passage", "insufficient_evidence"):
            candidates = [r["id"] for r in rows if scope_of(r) == scope and r["category"] == category]
            sampled.extend(random.sample(candidates, min(len(candidates), 4)))
    mapping, tasks = [], []
    lookup = {row["id"]: row for row in rows}
    for row in pairs:
        if row["question_id"] not in sampled:
            continue
        for setting in ("unchecked", "checked"):
            tasks.append((row, setting))
    random.shuffle(tasks)
    with NamedTemporaryFile(mode="w", dir=path, delete=False, encoding="utf-8", newline="") as file:
        columns = [
            "item", "question", "reference_answer", "gold_evidence", "displayed_claims", "missing_information",
            "submitted_evidence", "shown_claims", "citation_pairs", "answer_correctness",
            "supported_claims", "supporting_citations", "reviewer_notes",
        ]
        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()
        for i, (row, setting) in enumerate(tasks, 1):
            key = f"review-{i:03}"
            gold = lookup[row["question_id"]]
            answer = row[setting]
            refs = {source["evidence_id"]: source for source in row["evidence"]}
            claims = answer["claims"]
            excerpts = []
            for claim in claims:
                for reference in claim["evidence_ids"]:
                    source = refs[reference]
                    lines = (ROOT / source["path"]).read_text(encoding="utf-8").splitlines()
                    span = "\n".join(lines[source["start_line"] - 1:source["end_line"]])
                    excerpts.append(f'{claim["claim_id"]} [{reference}] {source["source_url"]}\n{span}')
            writer.writerow({
                "item": key, "question": row["question"],
                "reference_answer": gold["reference_answer"] or gold["missing_information"],
                "gold_evidence": "\n".join(span["quote"] for c in gold["claims"] for span in c["evidence"]),
                "displayed_claims": "\n".join(claim["text"] for claim in claims),
                "missing_information": answer["missing_information"],
                "submitted_evidence": "\n\n".join(excerpts),
                "shown_claims": len(claims), "citation_pairs": len(excerpts),
            })
            mapping.append({
                "item": key, "question_id": row["question_id"], "method": row["method"], "top_k": row["top_k"],
                "setting": setting, "shown_claims": len(claims), "citation_pairs": len(excerpts),
            })
    write_json(path / "review-key.json", mapping)
    Path(file.name).replace(path / "blind-review.csv")


def run(output: Path, dataset: Path, backend: str, retrieval_only: bool, workers: int):
    output.mkdir(parents=True, exist_ok=True)
    index = CorpusIndex()
    clients, embedder = configured_clients()
    try:
        pipeline = Pipeline(index, clients, embedder)
        rows = read_questions(dataset, index)
        if backend not in clients:
            raise ServiceError(f"The {backend} backend is not configured.")
        manifest = {
            "corpus_sha256": index.fingerprint, "dataset_sha256": hashlib.sha256(dataset.read_bytes()).hexdigest(),
            "dataset": dataset.relative_to(ROOT).as_posix(), "chunking": json.loads(CORPUS.read_text(encoding="utf-8")),
            "backend": backend, "generator_and_verifier": clients[backend].model, "temperature": 0,
            "concurrent_requests": workers, "latency_mode": "warm client requests including service scheduling",
            "context_chars_per_passage": CONTEXT_CHARS_PER_PASSAGE,
            "embedding": {"model": embedder.model, "fingerprint": embedder.fingerprint},
            "retrieval_settings": {"methods": METHODS, "top_k": TOP_K, "candidate_pool": CANDIDATES,
                                   "rrf_constant": RRF_CONSTANT},
            "main_configs": MAIN_CONFIGS, "cross_config": CROSS_CONFIG,
            "prompt_versions": [GENERATION_VERSION, VERIFICATION_VERSION],
            "machine": platform.machine(), "python": platform.python_version(),
            "dependencies": {p: version(p) for p in ("httpx", "numpy", "pydantic")},
        }
        manifest = json.loads(json.dumps(manifest))
        metadata = output / "manifest.json"
        if metadata.is_file() and json.loads(metadata.read_text(encoding="utf-8")) != manifest:
            raise ValueError("This output folder belongs to a different fixed run configuration.")
        write_json(metadata, manifest)
        retrieval_path = output / "retrieval.jsonl"
        if retrieval_path.is_file():
            retrieval = [json.loads(line) for line in retrieval_path.read_text(encoding="utf-8").splitlines()]
        else:
            retrieval = retrieval_experiment(rows, pipeline)
            write_lines(retrieval_path, retrieval)
        print(f"Retrieval records: {len(retrieval)}", flush=True)
        if retrieval_only:
            write_json(output / "summary.json", summarize(retrieval, []))
            return
        cache = output / ".cases"
        cache.mkdir(exist_ok=True)
        paired_path = output / "paired.jsonl"
        completed = {
            (record["question_id"], record["method"], record["top_k"]): record
            for record in (map(json.loads, paired_path.read_text(encoding="utf-8").splitlines()) if paired_path.is_file() else ())
        }
        pilot_configs = (("bm25", 3),)
        single_scope = pilot_configs if dataset == PILOT else MAIN_CONFIGS
        cases = [(row, method, k) for row in rows
                 for method, k in (single_scope if scope_of(row) != "both" else (CROSS_CONFIG,))]

        def complete_case(case):
            row, method, k = case
            target = cache / f"{row['id']}-{method}-{k}.json"
            key = (row["id"], method, k)
            if key in completed:
                return completed[key]
            if target.is_file():
                return json.loads(target.read_text(encoding="utf-8"))
            try:
                record = measure(row, method, k, pipeline, backend)
            except ServiceError as error:
                with (output / "failures.jsonl").open("a", encoding="utf-8") as failed:
                    failed.write(json.dumps({**stem(row, method, k), "error": str(error),
                                             "output": error.output}) + "\n")
                print(f"Failed {row['id']} {method} {k}: {error}", flush=True)
                return None
            write_json(target, record)
            print(f"Measured {row['id']} {method}/{k}", flush=True)
            return record

        with ThreadPoolExecutor(max_workers=workers) as pool:
            paired = [record for record in pool.map(complete_case, cases) if record is not None]
        write_lines(paired_path, paired)
        write_json(output / "summary.json", summarize(retrieval, paired))
        if dataset == GOLD and len(paired) == len(cases) and not (output / "blind-review.csv").exists():
            blind_review(output, rows, paired)
        if len(paired) != len(cases):
            raise ServiceError(f"{len(paired)} of {len(cases)} pairs finished. Re-run to resume missing cases.")
        print(f"Completed all {len(cases)} paired cases.", flush=True)
    finally:
        for client in clients.values():
            client.client.close()
        embedder.client.close()


def main():
    parser = argparse.ArgumentParser(description="Run reproducible retrieval and paired verification experiments.")
    parser.add_argument("--output", type=Path, help="Override the current batch's formal or pilot directory.")
    parser.add_argument("--backend", choices=("local", "hosted"), default="local")
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--pilot", action="store_true")
    parser.add_argument("--retrieval-only", action="store_true")
    parser.add_argument("--prepare-review", action="store_true", help="Regenerate an unfilled review worksheet in a new directory.")
    parser.add_argument("--review-output", type=Path)
    options = parser.parse_args()
    if options.workers < 1:
        parser.error("--workers must be greater than zero")
    options.output = options.output or DATA / "runs" / ("pilot" if options.pilot else "formal")
    options.output.mkdir(parents=True, exist_ok=True)
    try:
        with file_lock(options.output / ".run.lock", wait=False):
            if options.prepare_review:
                if options.review_output is None or options.review_output.exists():
                    raise ValueError("Choose a new review directory with --review-output.")
                rows = read_questions(GOLD, CorpusIndex())
                paired = [json.loads(line) for line in (options.output / "paired.jsonl").read_text(encoding="utf-8").splitlines()]
                options.review_output.mkdir(parents=True)
                blind_review(options.review_output, rows, paired)
                print(f"Review worksheet ready in {options.review_output}")
            else:
                run(options.output, PILOT if options.pilot else GOLD, options.backend, options.retrieval_only, options.workers)
    except (ServiceError, ValueError, BlockingIOError, FileNotFoundError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
