"""Prepare condition-blind review material and score source-checked judgments."""

import argparse
from collections import defaultdict
from functools import lru_cache
from hashlib import sha256
import json

from rag.benchmark import GOLD, MAIN_CONFIGS, ratio, read_questions, write_json
from rag.index import ROOT, CorpusIndex
from scripts._experiment_paths import OUTPUT_ROOT

from .metrics import OUTPUT, RUNS, VIEWS, jsonl, key, write_table
from .supplement import cohorts


def digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12]


@lru_cache(maxsize=None)
def raw_lines(path):
    return (ROOT / path).read_text(encoding="utf-8").splitlines()


def review_items(pairs):
    sources, claims, answers = {}, {}, {}
    assignments = []
    for pair in pairs:
        question = pair["question_id"]
        evidence = {}
        for hit in pair["evidence"]:
            path, start, end = hit["path"], hit["start_line"], hit["end_line"]
            anchor = {"path": path, "start_line": start, "end_line": end, "url": hit["source_url"],
                      "text": "\n".join(raw_lines(path)[start - 1:end])}
            evidence[hit["evidence_id"]] = digest(anchor)
            sources[evidence[hit["evidence_id"]]] = anchor
        for view in VIEWS:
            result = pair[view]
            shown = []
            for item in result["claims"]:
                claim = {"text": item["text"], "sources": sorted(evidence[ref] for ref in item["evidence_ids"])}
                claim_id = digest([question, claim])
                claims[claim_id] = claim
                shown.append(claim_id)
            answer = {"claims": shown, "gap": result["missing_information"]}
            answer_id = digest([question, answer])
            answers[answer_id] = answer
            assignments.append({"question_id": question, "method": pair["method"], "top_k": pair["top_k"],
                                "view": view, "answer": answer_id})
    used = {source for claim in claims.values() for source in claim["sources"]}
    return {"sources": {ref: sources[ref] for ref in sorted(used)},
            "claims": dict(sorted(claims.items())), "answers": dict(sorted(answers.items()))}, assignments


def pairs_available(include_historical):
    pairs = {}
    if include_historical:
        pairs.update((key(row), row) for row in jsonl(OUTPUT_ROOT / "2026-11-24-initial-evaluation" / "data" / "cpu-local" / "paired.jsonl"))
    for folder in (RUNS / "formal", RUNS / "supplement"):
        joined = folder / "paired.jsonl"
        if joined.is_file():
            pairs.update((key(row), row) for row in jsonl(joined))
        else:
            for checkpoint in (folder / ".cases").glob("*.json"):
                row = json.loads(checkpoint.read_text())
                pairs[key(row)] = row
    return pairs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--question", help="Print evidence and anonymous items for an individual question.")
    parser.add_argument("--include-historical", action="store_true",
                        help="Allow draft review preparation from earlier records. Scoring always uses fresh records.")
    options = parser.parse_args()
    if options.include_historical and not options.question:
        parser.error("Historical fallback is for preparing source review only.")
    index = CorpusIndex()
    rows = read_questions(GOLD, index)
    questions = {row["id"]: row for row in rows}
    small, full = cohorts(rows)
    small_ids = {row["id"] for row in small}
    full_ids = {row["id"] for row in full}
    pairs = pairs_available(options.include_historical)
    if options.question:
        q = questions[options.question]
        items, _ = review_items(pair for row_key, pair in pairs.items() if row_key[0] == q["id"])
        print(json.dumps({"question": q, **items}, ensure_ascii=False, indent=2))
        return

    out = OUTPUT / "review"
    judgments = {row["question_id"]: row for row in jsonl(out / "judgments.jsonl")}
    rated = []
    review_pairs = []
    for qid in sorted(full_ids):
        runs = [pair for row_key, pair in pairs.items() if row_key[0] == qid]
        if len(runs) != (9 if qid in small_ids else 4):
            raise ValueError(f"Incomplete real runs for {qid}: {len(runs)}")
        items, assignments = review_items(runs)
        judgment = judgments[qid]
        missing_claims = items["claims"].keys() - judgment["claims"].keys()
        missing_answers = items["answers"].keys() - judgment["answers"].keys()
        if missing_claims or missing_answers:
            raise ValueError(f"Unreviewed fresh content for {qid}: {missing_claims=} {missing_answers=}")
        answers_by_config = {(row["method"], row["top_k"], row["view"]): row["answer"] for row in assignments}
        for run in runs:
            method, k = run["method"], run["top_k"]
            off_id, on_id = (answers_by_config[(method, k, view)] for view in VIEWS)
            off = items["answers"][off_id]["claims"]
            on = items["answers"][on_id]["claims"]
            removed = list(off)
            for item in on:
                removed.remove(item)
            review_pairs.append({
                "question_id": qid, "scope": run["scope"], "category": run["category"], "method": method, "top_k": k,
                "grade_off": judgment["answers"][off_id], "grade_on": judgment["answers"][on_id],
                "supported_removed": sum(judgment["claims"][item][0] for item in removed),
                "unsupported_removed": sum(not judgment["claims"][item][0] for item in removed),
                "unsupported_remaining": sum(not judgment["claims"][item][0] for item in on),
            })
        for assignment in assignments:
            answer_id = assignment["answer"]
            answer = items["answers"][answer_id]
            grade = judgment["answers"][answer_id]
            if grade not in (0, 1, 2):
                raise ValueError(f"Invalid accuracy grade: {qid} {answer_id}")
            supports, citations = 0, 0
            for claim_id in answer["claims"]:
                supported, contributors = judgment["claims"][claim_id]
                submitted = items["claims"][claim_id]["sources"]
                if type(supported) is not bool or set(contributors) - set(submitted) or (supported and not contributors):
                    raise ValueError(f"Invalid citation support judgment: {qid} {claim_id}")
                supports += supported
                citations += sum(source in contributors for source in submitted)
            rated.append({
                **assignment, "answer_grade": grade, "shown_claims": len(answer["claims"]),
                "supported_claims": supports, "citation_pairs": sum(len(items["claims"][cid]["sources"]) for cid in answer["claims"]),
                "supporting_citations": citations,
            })
    write_table(out / "ratings.csv", rated)
    write_table(out / "review-paired-effects.csv", review_pairs)
    aggregate = []
    for cohort, cohort_ratings in (("formal24", [r for r in rated if (r["method"], r["top_k"]) in MAIN_CONFIGS]),
                                    ("all_nine_12", [r for r in rated if r["question_id"] in small_ids])):
        groups = defaultdict(list)
        for row in cohort_ratings:
            groups[row["method"], row["top_k"], row["view"]].append(row)
        for (method, k, view), group in sorted(groups.items()):
            counts = {name: sum(row[name] for row in group) for name in
                      ("shown_claims", "supported_claims", "citation_pairs", "supporting_citations")}
            correct = sum(row["answer_grade"] == 2 for row in group)
            partial = sum(row["answer_grade"] == 1 for row in group)
            aggregate.append({
                "cohort": cohort, "method": method, "top_k": k, "view": view, "n": len(group),
                "correct": correct, "partial": partial, "incorrect": len(group) - correct - partial,
                **counts, "accuracy": ratio(correct, len(group)),
                "supported_claim_rate": ratio(counts["supported_claims"], counts["shown_claims"]),
                "citation_precision": ratio(counts["supporting_citations"], counts["citation_pairs"]),
            })
    write_table(out / "review-configs.csv", aggregate)
    write_json(out / "review-configs.json", aggregate)
    print(f"Scored {len(rated)} real response views against exact claim text and source excerpts.")


if __name__ == "__main__":
    main()
