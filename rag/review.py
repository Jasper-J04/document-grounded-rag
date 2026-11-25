import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

from .benchmark import ratio


def score(worksheet: Path, keyfile: Path):
    keys = {row["item"]: row for row in json.loads(keyfile.read_text(encoding="utf-8"))}
    groups = defaultdict(list)
    seen = set()
    with worksheet.open(encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            item = row["item"]
            if item not in keys or item in seen:
                raise ValueError(f"Unknown or duplicate review item: {item}")
            seen.add(item)
            fields = [row[name].strip() for name in ("answer_correctness", "supported_claims", "supporting_citations")]
            if not any(fields):
                continue
            grade, claims, citations = map(int, fields)
            key = keys[item]
            if grade not in (0, 1, 2) or not 0 <= claims <= key["shown_claims"] or not 0 <= citations <= key["citation_pairs"]:
                raise ValueError(f"Review scores outside their allowed range: {item}")
            groups[(key["method"], key["top_k"], key["setting"])].append(
                (grade, claims, citations, key["shown_claims"], key["citation_pairs"])
            )
    if not groups:
        raise ValueError("The worksheet has no completed human review rows.")
    summary = []
    for (method, k, setting), cases in sorted(groups.items()):
        summary.append({
            "method": method, "top_k": k, "setting": setting, "reviewed_responses": len(cases),
            "answer_correct": ratio(sum(grade == 2 for grade, *_ in cases), len(cases)),
            "answer_partial": ratio(sum(grade == 1 for grade, *_ in cases), len(cases)),
            "claim_citation_coverage": ratio(sum(row[1] for row in cases), sum(row[3] for row in cases)),
            "citation_precision": ratio(sum(row[2] for row in cases), sum(row[4] for row in cases)),
        })
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Score the team's completed blind review worksheet.")
    parser.add_argument("worksheet", type=Path)
    parser.add_argument("--key", type=Path)
    args = parser.parse_args()
    try:
        result = score(args.worksheet, args.key or args.worksheet.with_name("review-key.json"))
    except (KeyError, OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))
