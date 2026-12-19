"""离线校验和合并，Python 3.9+，仅使用标准库。不会评分或覆盖已有文件。
把本脚本与 blind.jsonl 放在同一目录，打开终端，进入该目录。
校验单份结果示例    python validate_merge.py result.csv
合并分批结果示例    python validate_merge.py results/ -o merged.csv
允许部分完成示例    python validate_merge.py results/ --partial -o partial.csv
results/ 中只放当前评审的已评分 CSV。部分合并仅写入已评分行。
"""
import argparse
import csv
import json
from pathlib import Path

FIELDS = "review_id correctness strict_refusal supported_claims valid_citation_pairs grounded_gold_facts notes".split()

def require(condition, message):
    if not condition:
        raise ValueError(message)

def binary_list(a, n):
    return type(a) is list and len(a) == n and all(type(x) is int and x in (0, 1) for x in a)

def check(row, item):
    claims = item["answer"]
    nf = len(item["reference_facts"])
    c, r = row["correctness"].strip(), row["strict_refusal"].strip()
    if nf:
        require(c in ("0", "1", "2") and r == "", "可回答题需填 correctness，strict_refusal 留空")
        require(claims or c == "0", "可回答题空答应为 0")
    else:
        require(r in ("0", "1") and c == "", "证据不足题需填 strict_refusal，correctness 留空")
        require(not claims or r == "0", "存在陈述时不能计严格拒答")
    labs, pairs, facts = (json.loads(row[f]) for f in FIELDS[3:6])
    require(type(labs) is list and len(labs) == len(claims) and
            all(x in ("S", "C", "I") for x in labs), "陈述标签错误或数量不符")
    require(type(pairs) is list and len(pairs) == len(claims) and
            all(binary_list(xs, len(cl["citations"])) for xs, cl in zip(pairs, claims)), "引文评分错误或维度不符")
    require(binary_list(facts, nf) and (claims or not any(facts)), "事实评分错误或维度不符")

def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("input", type=Path, nargs="+")
    parser.add_argument("-o", "--output", type=Path)
    parser.add_argument("--partial", action="store_true")
    args = parser.parse_args()
    records = {}
    with Path(__file__).with_name("blind.jsonl").open(encoding="utf-8-sig") as data:
        for line in data:
            item = json.loads(line)
            rid = item["review_id"]
            require(rid not in records, "原始编号重复")
            records[rid] = item
    files = [p for path in args.input for p in (sorted(path.glob("*.csv")) if path.is_dir() else [path])]
    rows = {}
    for path in files:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream, strict=True)
            require(reader.fieldnames == FIELDS, f"{path} 表头不一致")
            for row in reader:
                rid = row["review_id"]
                try:
                    require(None not in row and None not in row.values(), "列数错误")
                    require(rid in records, "未知编号")
                    require(rid not in rows, "重复编号")
                    check(row, records[rid])
                except ValueError as exc:
                    raise SystemExit(f"{path} 第 {reader.line_num} 行 {rid}  {exc}")
                rows[rid] = row
    require(rows, "没有有效评分行")
    missing = [rid for rid in records if rid not in rows]
    print(f"已校验 {len(rows)}/{len(records)}，缺少 {len(missing)} 条")
    if missing:
        print("缺失编号（最多展示 20 条）", ", ".join(missing[:20]))
        if not args.partial:
            raise SystemExit("尚未评完，未写入文件。")
    if args.output:
        with args.output.open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(rows[key] for key in records if key in rows)

if __name__ == "__main__":
    main()
