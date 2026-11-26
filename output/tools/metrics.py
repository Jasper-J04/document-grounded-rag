"""Turn saved case results into exportable summary tables."""

from collections import Counter
import csv
from itertools import product
import json
from pathlib import Path
from unittest.mock import patch

from rag.benchmark import GOLD, MAIN_CONFIGS, PILOT, quantile, ratio, read_questions, write_json
from rag.index import METHODS, TOP_K, CorpusIndex
from rag.pipeline import context_for
from rag.reference import required_spans, span_count


OUTPUT = Path(__file__).resolve().parents[1]
RUNS = OUTPUT / "runs"
METRICS = OUTPUT / "metrics"
SETTINGS = tuple(product(METHODS, TOP_K))
VIEWS = ("unchecked", "checked")


def jsonl(path):
    with path.open(encoding="utf-8") as source:
        return [json.loads(line) for line in source]


def write_table(path, rows):
    with path.open("w", encoding="utf-8", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def key(row):
    return row["question_id"], row["method"], row["top_k"]


def retrieval_rows(records, questions, index):
    rows = []
    for row in records:
        evidence = row["evidence"]
        question = questions[row["question_id"]]
        gold = required_spans(question)
        excerpts = context_for(question["question"], [
            {**hit, "text": index.chunks[hit["id"]].text} for hit in evidence
        ])
        if span_count(gold, evidence) != row["gold_hits"]:
            raise ValueError(f"Stored gold coverage differs for {key(row)}")
        rows.append({
            **{name: value for name, value in row.items() if name != "evidence"},
            "passages": len(evidence), "context_spans": span_count(gold, excerpts),
            "context_chars": sum(len(hit["text"]) for hit in excerpts),
            "clipped_passages": sum("retrieved_start_line" in hit for hit in excerpts),
            "retrieval_ms": round(row["search_ms"] + row["embedding_ms"], 3),
        })
    return rows


def summarize_retrieval(group):
    answerable = [row for row in group if row["expected_answerable"]]
    gold = sum(row["gold_spans"] for row in answerable)
    hits = sum(row["gold_hits"] for row in answerable)
    context_hits = sum(row["context_spans"] for row in answerable)
    times = [row["retrieval_ms"] for row in group]
    return {
        "n": len(group), "answerable_n": len(answerable), "gold_spans": gold,
        "retrieved_spans": hits, "context_spans": context_hits,
        "retrieval_recall": ratio(hits, gold), "context_recall": ratio(context_hits, gold),
        "all_retrieved": ratio(sum(row["gold_hits"] == row["gold_spans"] for row in answerable), len(answerable)),
        "all_in_context": ratio(sum(row["context_spans"] == row["gold_spans"] for row in answerable), len(answerable)),
        "p50_ms": quantile(times, 50), "p95_ms": quantile(times, 95),
        "context_chars_p50": quantile([row["context_chars"] for row in group], 50),
    }


def summarize_qa(group, view):
    results = [row[view] for row in group]
    answerable = [row for row in group if row["expected_answerable"]]
    insufficient = [row for row in group if not row["expected_answerable"]]
    generation = [row["generation"] for row in group if row["generation"]]
    verification = [row["verification"] for row in group if row["verification"]] if view == "checked" else []
    timings = [row["retrieval_ms"] + row["generation"].get("elapsed_ms", 0)
               + (row["verification"].get("elapsed_ms", 0) if view == "checked" else 0) for row in group]
    issues = Counter(issue["status"] for result in results for issue in result["issues"])
    return {
        "n": len(group), "answerable_n": len(answerable), "insufficient_n": len(insufficient),
        "answerable_show_n": sum(bool(row[view]["claims"]) for row in answerable),
        "false_refusal_n": sum(not row[view]["claims"] for row in answerable),
        "insufficient_no_claim_n": sum(not row[view]["claims"] for row in insufficient),
        "shown_claims": sum(len(row["claims"]) for row in results),
        "shown_citation_pairs": sum(len(claim["evidence_ids"]) for row in results for claim in row["claims"]),
        "flagged_conflicting": issues["conflicting"], "flagged_insufficient": issues["insufficient_evidence"],
        "invalid_citation_claims": sum(len(row["unchecked"]["issues"]) for row in group),
        "cited_gold_spans": sum(row[view]["cited_gold_hits"] for row in answerable),
        "gold_spans": sum(row["gold_spans"] for row in answerable),
        "generation_calls": len(generation), "verification_calls": len(verification),
        "generation_input_tokens": sum(call["prompt_tokens"] or 0 for call in generation),
        "generation_output_tokens": sum(call["completion_tokens"] or 0 for call in generation),
        "verification_input_tokens": sum(call["prompt_tokens"] or 0 for call in verification),
        "verification_output_tokens": sum(call["completion_tokens"] or 0 for call in verification),
        "retrieval_p50_ms": quantile([row["retrieval_ms"] for row in group], 50),
        "generation_p50_ms": quantile([row["elapsed_ms"] for row in generation], 50),
        "generation_p95_ms": quantile([row["elapsed_ms"] for row in generation], 95),
        "verification_p50_ms": quantile([row["elapsed_ms"] for row in verification], 50),
        "verification_p95_ms": quantile([row["elapsed_ms"] for row in verification], 95),
        "e2e_p50_ms": quantile(timings, 50), "e2e_p95_ms": quantile(timings, 95),
    }


def stratified(records):
    yield "all", "all", records
    for scope in sorted({row["scope"] for row in records}):
        group = [row for row in records if row["scope"] == scope]
        yield scope, "all", group
        for category in sorted({row["category"] for row in group}):
            yield scope, category, [row for row in group if row["category"] == category]


def main():
    formal = RUNS / "formal"
    pilot = RUNS / "pilot"
    extra = RUNS / "supplement"
    index = CorpusIndex()
    formal_questions = read_questions(GOLD, index)
    pilot_questions = read_questions(PILOT, index)
    questions = {row["id"]: row for row in formal_questions + pilot_questions}
    all_retrieval = jsonl(formal / "retrieval.jsonl") + jsonl(pilot / "retrieval.jsonl") + jsonl(extra / "cross-retrieval.jsonl")
    assert len(all_retrieval) == len(questions) * len(SETTINGS) == len({key(row) for row in all_retrieval})
    retrieval = retrieval_rows(all_retrieval, questions, index)
    row_lookup = {key(row): row for row in retrieval}
    full_lookup = {key(row): row["evidence"] for row in all_retrieval}

    for question in questions:
        for method in METHODS:
            largest = full_lookup[(question, method, max(TOP_K))]
            assert all(full_lookup[(question, method, k)] == largest[:k] for k in TOP_K), (question, method)

    formal_pairs = jsonl(formal / "paired.jsonl")
    pilot_pairs = jsonl(pilot / "paired.jsonl")
    more_pairs = jsonl(extra / "paired.jsonl")
    selected = set(json.loads((extra / "manifest.json").read_text())["qa_question_ids"])
    assert len(formal_pairs) == 246 and len(pilot_pairs) == 12 and len(more_pairs) == 60
    all_pairs = formal_pairs + pilot_pairs + more_pairs
    assert len(all_pairs) == len({key(row) for row in all_pairs})
    main = [row for row in formal_pairs if row["scope"] != "both"]
    matrix = [row for row in main + more_pairs if row["question_id"] in selected]
    assert len(main) == 60 * len(MAIN_CONFIGS) and len(matrix) == len(selected) * len(SETTINGS)

    transitions = []
    for pair in all_pairs:
        base = pair["unchecked"]
        result = pair["checked"]
        raw = full_lookup[key(pair)]
        assert [hit["id"] for hit in pair["evidence"]] == [hit["id"] for hit in raw], key(pair)
        kept = {claim["claim_id"] for claim in result["claims"]}
        before = {claim["claim_id"] for claim in base["claims"]}
        assert kept <= before, key(pair)
        stats = row_lookup[key(pair)]
        removed = [issue["status"] for issue in result["issues"] if issue["claim_id"] in before - kept]
        transitions.append({
            "question_id": pair["question_id"], "scope": pair["scope"], "category": pair["category"],
            "method": pair["method"], "top_k": pair["top_k"], "expected_answerable": pair["expected_answerable"],
            "gold_spans": stats["gold_spans"], "retrieved_spans": stats["gold_hits"],
            "context_spans": stats["context_spans"], "cited_spans_off": base["cited_gold_hits"],
            "cited_spans_on": result["cited_gold_hits"], "status_off": base["status"], "status_on": result["status"],
            "shown_off": len(before), "shown_on": len(kept),
            "removed_conflicting": removed.count("conflicting"), "removed_insufficient": removed.count("insufficient_evidence"),
            "invalid_citation_claims": len(base["issues"]), "retrieval_ms": pair["retrieval_ms"],
            "generation_ms": pair["generation"].get("elapsed_ms", 0),
            "added_verification_ms": pair["verification"].get("elapsed_ms", 0),
        })

    formal_ids = {row["id"] for row in formal_questions}
    pilot_ids = {row["id"] for row in pilot_questions}
    retrieval_groups = {"formal": [row for row in retrieval if row["question_id"] in formal_ids],
                        "pilot": [row for row in retrieval if row["question_id"] in pilot_ids]}
    formal_raw = [row for row in all_retrieval if row["question_id"] in formal_ids and row["scope"] != "both"]
    budget_study = []
    for budget in (400, 650, 1000, 1400):
        with patch("rag.pipeline.CONTEXT_CHARS_PER_PASSAGE", budget):
            replay = retrieval_rows(formal_raw, questions, index)
        for method, k in SETTINGS:
            subset = [row for row in replay if (row["method"], row["top_k"]) == (method, k)]
            summary = summarize_retrieval(subset)
            budget_study.append({"characters_per_excerpt": budget, "method": method, "top_k": k,
                                 **{name: summary[name] for name in ("n", "gold_spans", "retrieved_spans",
                                     "context_spans", "context_recall", "all_in_context", "context_chars_p50")}})
    qa_groups = {
        "formal": main, "all_nine_sample": matrix, "pilot": pilot_pairs,
        "cross_formal": [row for row in formal_pairs if row["scope"] == "both"],
    }
    retr_summary = []
    for dataset, group in retrieval_groups.items():
        cross = [row for row in group if row["scope"] == "both"]
        single = [row for row in group if row["scope"] != "both"]
        for scope, category, strata in [*stratified(single), ("both", "all", cross)]:
            for method, k in SETTINGS:
                subset = [row for row in strata if (row["method"], row["top_k"]) == (method, k)]
                if subset:
                    retr_summary.append({"dataset": dataset, "scope": scope, "category": category,
                                         "method": method, "top_k": k, **summarize_retrieval(subset)})
    qa_summary = []
    for dataset, group in qa_groups.items():
        for scope, category, strata in stratified(group):
            for (method, k), view in product(SETTINGS, VIEWS):
                subset = [row for row in strata if (row["method"], row["top_k"]) == (method, k)]
                if subset:
                    qa_summary.append({"dataset": dataset, "scope": scope, "category": category,
                                       "method": method, "top_k": k, "view": view, **summarize_qa(subset, view)})
    METRICS.mkdir(exist_ok=True)
    write_table(METRICS / "retrieval-cases.csv", retrieval)
    write_table(METRICS / "retrieval-configs.csv", retr_summary)
    write_table(METRICS / "context-budget.csv", budget_study)
    write_table(METRICS / "qa-configs.csv", qa_summary)
    write_table(METRICS / "checking-pairs.csv", transitions)
    write_json(METRICS / "overview.json", {
        "retrieval_runs": len(retrieval), "paired_runs": len(all_pairs),
        "formal_single_scope_pairs": len(main), "formal_cross_pairs": len(qa_groups["cross_formal"]),
        "pilot_pairs": len(pilot_pairs), "supplement_pairs": len(more_pairs),
        "nine_config_sample_pairs": len(matrix), "shown_off": sum(row["shown_off"] for row in transitions),
        "shown_on": sum(row["shown_on"] for row in transitions),
        "matched_retrieval_ids_and_ranks": True, "top_k_prefixes_checked": True,
        "supplement_question_ids": sorted(selected),
        "formal_retrieval": [row for row in retr_summary if row["dataset"] == "formal" and row["scope"] == row["category"] == "all"],
        "formal_qa": [row for row in qa_summary if row["dataset"] == "formal" and row["scope"] == row["category"] == "all"],
    })


if __name__ == "__main__":
    main()
