import csv
import gzip
import hashlib
import itertools
import json
import math
import random
import statistics
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

BATCH_DIR = Path(__file__).resolve().parents[1]
REPO = BATCH_DIR.parents[1]
R2_DATA = BATCH_DIR / "data"
REV_ROOT = R2_DATA / "review"
KEYS = REV_ROOT / "private-keys"
OUT_SUMMARY = R2_DATA / "metrics"
OUT_SUMMARY.mkdir(parents=True, exist_ok=True)

def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()

print("==========================================================")
print("1. CHECKSUM & BLIND VALIDATION")
print("==========================================================")
checksums = json.loads((KEYS / "checksums.json").read_text(encoding="utf-8"))
path_map = {
    "review-A/00_PROMPT.md": REV_ROOT / "review-A/00_PROMPT.md",
    "review-A/blind.jsonl": REV_ROOT / "review-A/blind.jsonl",
    "review-A/scores.csv": REV_ROOT / "review-A/scores.csv",
    "review-A/validate_merge.py": REV_ROOT / "review-A/validate_merge.py",
    "review-B/00_PROMPT.md": REV_ROOT / "review-B/00_PROMPT.md",
    "review-B/blind.jsonl": REV_ROOT / "review-B/blind.jsonl",
    "review-B/scores.csv": REV_ROOT / "review-B/scores.csv",
    "review-B/validate_merge.py": REV_ROOT / "review-B/validate_merge.py",
    "private/README.md": KEYS / "README.md",
    "private/not-reviewed.csv": KEYS / "not-reviewed.csv",
    "private/overlap.csv": KEYS / "overlap.csv",
    "private/private-key-A.csv": KEYS / "private-key-A.csv",
    "private/private-key-B.csv": KEYS / "private-key-B.csv",
}
for logical, p in path_map.items():
    actual = sha256_file(p)
    expected = checksums["files"][logical]
    assert actual == expected, f"SHA256 mismatch on {logical}: {actual} != {expected}"
print(f"Verified SHA-256 of all {len(path_map)} review & private key files against checksums.json!")

# Run validate_merge.py on scores_A.csv and scores_B.csv
for rev in ("A", "B"):
    res = subprocess.run(
        [sys.executable, str(REV_ROOT / f"review-{rev}/validate_merge.py"), str(REV_ROOT / f"review-{rev}/results_{rev}/scores_{rev}.csv")],
        capture_output=True, text=True, check=True
    )
    print(f"validate_merge.py [{rev}]: {res.stdout.strip()}")

scores_A_sha = sha256_file(REV_ROOT / "review-A/results_A/scores_A.csv")
meta_A = json.loads((REV_ROOT / "review-A/results_A/review_metadata.json").read_text(encoding="utf-8"))
assert scores_A_sha == meta_A["final_sha256"]
print(f"scores_A.csv SHA-256 matches review_metadata.json: {scores_A_sha}")

print("\n==========================================================")
print("2. EXECUTION SESSIONS, TIMINGS, PILOT & FAILURES AUDIT")
print("==========================================================")
Q = [json.loads(l) for l in (REPO / "data/annotations/test.jsonl").read_text(encoding="utf-8").splitlines()]
byid = {q["id"]: q for q in Q}
def scope_of(q):
    return "both" if len(q["scope"]) == 2 else q["scope"][0].split("@")[0]

sessions = {}
for sp in sorted((R2_DATA / "round2-v1/sessions").glob("*.json")):
    s = json.loads(sp.read_text(encoding="utf-8"))
    sessions[s["session"]] = s
    print(f"Session {s['session']}: gpu={s['gpu']}, runtime={s['runtime']}, driver={s['driver']}, time={s['time']}, load={s['load']}")

pilots = {}
for pp in sorted((R2_DATA / "round2-v1/pilot").glob("*.json.gz")):
    pdata = json.loads(gzip.decompress(pp.read_bytes()))
    pilots[pp.stem.replace(".json", "")] = pdata
    mean_on = statistics.mean(x["on_ms"] for x in pdata) / 1000.0
    print(f"Pilot {pp.name}: {len(pdata)} items, mean on_ms={mean_on:.2f}s")

failures = []
for fp in sorted((R2_DATA / "round2-v1/failures").glob("*.json")):
    failures.append(json.loads(fp.read_text(encoding="utf-8")))
print(f"Total failure log entries: {len(failures)}")
fail_by_job = Counter(f["job"] for f in failures)
fail_by_err = Counter((f["job"], f["error"], (f.get("output") or {}).get("finish_reason")) for f in failures)
for k, cnt in sorted(fail_by_err.items()):
    print(f"  Failure: job={k[0]}, error={k[1]!r}, finish_reason={k[2]}, count={cnt}")

# Load all 200 pairs/*.json.gz
pairs = {}
for pp in sorted((R2_DATA / "round2-v1/pairs").glob("*.json.gz")):
    rows = json.loads(gzip.decompress(pp.read_bytes()))
    for x in rows:
        kname = f"{x['id']}_{x['method']}_{x['k']}_{x['budget']}"
        assert kname not in pairs, f"Duplicate pair {kname}"
        pairs[kname] = x

print(f"Loaded {len(pairs)} / 1188 completed pairs from {len(list((R2_DATA / 'round2-v1/pairs').glob('*.json.gz')))} archive files.")
all_jobs = [f"{q['id']}_{m}_{k}_{b}" for q in Q for m in ("bm25", "dense", "rrf") for k in (3, 5, 8) for b in (650, 1000)]
missing_jobs = sorted(set(all_jobs) - set(pairs))
print("Missing jobs:", missing_jobs)
assert set(missing_jobs) == {"django-03_dense_5_1000", "django-03_dense_8_650"}

pair_by_session = Counter(x["session"] for x in pairs.values())
print("Completed pairs by session:", dict(pair_by_session))
total_gen_s = sum(x["generation_ms"] for x in pairs.values()) / 1000.0
total_ver_s = sum(x["verification_ms"] for x in pairs.values()) / 1000.0
total_ret_s = sum(x["retrieval_ms"] for x in pairs.values()) / 1000.0
total_on_s = sum(x["on_ms"] for x in pairs.values()) / 1000.0
print(f"Cumulative active inference time across 1,186 pairs: {total_on_s/3600:.2f} hours (ret={total_ret_s:.1f}s, gen={total_gen_s:.1f}s, ver={total_ver_s:.1f}s)")
ver_calls = sum(1 for x in pairs.values() if x["verification"])
print(f"Verification LLM calls triggered: {ver_calls} / {len(pairs)} ({100*ver_calls/len(pairs):.1f}%), skipped empty OFF: {len(pairs)-ver_calls}")

print("\n==========================================================")
print("3. RETRIEVAL & EXCERPT VISIBILITY ACROSS ALL METHODS")
print("==========================================================")
for sc_label, pred in [("Single-framework answerable (48 Q / 69 spans)", lambda x: x["scope"] != "both" and x["gold"] > 0),
                       ("Cross-framework (6 Q / 15 spans)", lambda x: x["scope"] == "both")]:
    print(f"--- {sc_label} ---")
    for m in ("bm25", "dense", "rrf"):
        for k in (3, 5, 8):
            for b in (650, 1000):
                grp = [x for x in pairs.values() if (x["method"], x["k"], x["budget"]) == (m, k, b) and pred(x)]
                g_sum = sum(x["gold"] for x in grp)
                h_sum = sum(x["retrieved"] for x in grp)
                v_sum = sum(x["visible"] for x in grp)
                all_vis = sum(x["visible"] == x["gold"] for x in grp)
                med_chars = statistics.median(sum(len(e["text"]) for e in x["excerpts"]) for x in grp)
                med_ptok = statistics.median(x["generation"]["prompt_tokens"] for x in grp)
                print(f"  {m:5s} k={k} b={b:4d} | N={len(grp):2d} | hits={h_sum:2d}/{g_sum:2d} ({100*h_sum/g_sum:5.1f}%) | vis={v_sum:2d}/{g_sum:2d} ({100*v_sum/g_sum:5.1f}%) | all_vis_Q={all_vis:2d}/{len(grp):2d} | med_chars={med_chars:6.1f} | med_ptok={med_ptok:6.1f}")

print("\n==========================================================")
print("4. UNBLINDING & INTER-RATER AGREEMENT (GPT-6 vs GEMINI)")
print("==========================================================")
def read_csv_dict(p: Path, key_col: str):
    with p.open(encoding="utf-8-sig", newline="") as f:
        return {r[key_col]: r for r in csv.DictReader(f)}

key_A = read_csv_dict(KEYS / "private-key-A.csv", "review_id")
key_B = read_csv_dict(KEYS / "private-key-B.csv", "review_id")
raw_A = read_csv_dict(REV_ROOT / "review-A/results_A/scores_A.csv", "review_id")
raw_B = read_csv_dict(REV_ROOT / "review-B/results_B/scores_B.csv", "review_id")
overlap = list(csv.DictReader((KEYS / "overlap.csv").open(encoding="utf-8-sig")))
assert len(key_A) == len(raw_A) == 2372
assert len(key_B) == len(raw_B) == len(overlap) == 144

def parse_row(srow, krow):
    job = krow["job"]
    ver = krow["verify"]
    x = pairs[job]
    q = byid[x["id"]]
    ans = x[ver]["claims"]
    pos = bool(q["claims"])
    cmap_inv = {anon: orig for orig, anon in json.loads(krow["citation_map"]).items()}
    cids = json.loads(krow["claim_ids"])
    assert cids == [c["claim_id"] for c in ans]
    labs = json.loads(srow["supported_claims"])
    vpairs = json.loads(srow["valid_citation_pairs"])
    gfacts = json.loads(srow["grounded_gold_facts"])
    assert len(labs) == len(ans) == len(vpairs)
    # Map citation pairs by (claim_id, orig_evidence_id)
    # Note: in blind.jsonl, citations of claim c were [rename[s] for s in c["evidence_ids"]] in exact order of c["evidence_ids"]!
    cite_dict = {}
    for c, vp_row in zip(ans, vpairs):
        assert len(vp_row) == len(c["evidence_ids"])
        for orig_ev, bit in zip(c["evidence_ids"], vp_row):
            cite_dict[(c["claim_id"], orig_ev)] = bit
    flat = [b for r in vpairs for b in r]
    return dict(
        review_id=srow["review_id"],
        job=job, verify=ver, id=x["id"], scope=x["scope"], category=x["category"],
        method=x["method"], k=x["k"], budget=x["budget"],
        positive=pos,
        correct=int(srow["correctness"]) if pos else None,
        refusal=int(srow["strict_refusal"]) if not pos else None,
        labels=labs,
        vpairs=vpairs,
        cite_dict=cite_dict,
        valid_cites=sum(flat),
        total_cites=len(flat),
        facts=gfacts,
        G=(sum(gfacts) / len(gfacts)) if pos else None,
        empty=(len(ans) == 0),
        shown_claims=len(ans),
        notes=srow["notes"],
    )

parsed_A = {}
for rid, srow in raw_A.items():
    p = parse_row(srow, key_A[rid])
    parsed_A[(p["job"], p["verify"])] = p

parsed_B = {}
for rid, srow in raw_B.items():
    p = parse_row(srow, key_B[rid])
    parsed_B[(p["job"], p["verify"])] = p

def cohen_kappa(pairs_ab, cats, power=0):
    n = len(pairs_ab)
    if n == 0:
        return None
    idx = {c: i for i, c in enumerate(cats)}
    m = len(cats)
    obs = [[0.0] * m for _ in range(m)]
    for a, b in pairs_ab:
        obs[idx[a]][idx[b]] += 1.0 / n
    row_m = [sum(obs[i][j] for j in range(m)) for i in range(m)]
    col_m = [sum(obs[i][j] for i in range(m)) for j in range(m)]
    exp = [[row_m[i] * col_m[j] for j in range(m)] for i in range(m)]
    if power == 0:
        w = [[0.0 if i == j else 1.0 for j in range(m)] for i in range(m)]
    else:
        w = [[(abs(i - j) / (m - 1)) ** power for j in range(m)] for i in range(m)]
    num = sum(w[i][j] * obs[i][j] for i in range(m) for j in range(m))
    den = sum(w[i][j] * exp[i][j] for i in range(m) for j in range(m))
    if den == 0:
        return 1.0 if num == 0 else None
    return 1.0 - num / den

c_ab, r_ab, l_ab, l_bin_ab, cite_ab, fact_ab = [], [], [], [], [], []
disagree_correct, disagree_refusal, disagree_claims = [], [], []
for ov in overlap:
    ra_id, rb_id = ov["review_id_A"], ov["review_id_B"]
    ka, kb = key_A[ra_id], key_B[rb_id]
    assert ka["job"] == kb["job"] and ka["verify"] == kb["verify"]
    pa = parsed_A[(ka["job"], ka["verify"])]
    pb = parsed_B[(kb["job"], kb["verify"])]
    if pa["positive"]:
        c_ab.append((pa["correct"], pb["correct"]))
        if pa["correct"] != pb["correct"]:
            disagree_correct.append((ka["job"], ka["verify"], ra_id, rb_id, pa["correct"], pb["correct"]))
        for fa, fb in zip(pa["facts"], pb["facts"]):
            fact_ab.append((fa, fb))
    else:
        r_ab.append((pa["refusal"], pb["refusal"]))
        if pa["refusal"] != pb["refusal"]:
            disagree_refusal.append((ka["job"], ka["verify"], ra_id, rb_id, pa["refusal"], pb["refusal"]))
    for idx_c, (la, lb) in enumerate(zip(pa["labels"], pb["labels"]), 1):
        l_ab.append((la, lb))
        l_bin_ab.append((int(la == "S"), int(lb == "S")))
        if la != lb:
            disagree_claims.append((ka["job"], ka["verify"], f"claim#{idx_c}", la, lb))
    for k_cite in sorted(pa["cite_dict"]):
        cite_ab.append((pa["cite_dict"][k_cite], pb["cite_dict"][k_cite]))

print(f"Overlap total: {len(overlap)} items (answerable={len(c_ab)}, unanswerable={len(r_ab)})")
print(f"Correctness (0/1/2, N={len(c_ab)}): raw={sum(a==b for a,b in c_ab)}/{len(c_ab)} ({100*sum(a==b for a,b in c_ab)/len(c_ab):.2f}%), "
      f"linear_kappa={cohen_kappa(c_ab,[0,1,2],1):.4f}, quad_kappa={cohen_kappa(c_ab,[0,1,2],2):.4f}, unwt_kappa={cohen_kappa(c_ab,[0,1,2],0):.4f}")
print("  Correctness confusion Counter(A,B):", dict(sorted(Counter(c_ab).items())))
print("  Full-correctness binary (2 vs <2):",
      f"A={sum(a==2 for a,_ in c_ab)}/112 ({100*sum(a==2 for a,_ in c_ab)/112:.1f}%), "
      f"B={sum(b==2 for _,b in c_ab)}/112 ({100*sum(b==2 for _,b in c_ab)/112:.1f}%), "
      f"binary_kappa={cohen_kappa([(int(a==2),int(b==2)) for a,b in c_ab],[0,1],0):.4f}")
print(f"Strict Refusal (0/1, N={len(r_ab)}): raw={sum(a==b for a,b in r_ab)}/{len(r_ab)} ({100*sum(a==b for a,b in r_ab)/len(r_ab):.2f}%), "
      f"kappa={cohen_kappa(r_ab,[0,1],0):.4f}, Counter(A,B)={dict(sorted(Counter(r_ab).items()))}")
print(f"Claim Support S/C/I (N={len(l_ab)}): raw={sum(a==b for a,b in l_ab)}/{len(l_ab)} ({100*sum(a==b for a,b in l_ab)/len(l_ab):.2f}%), "
      f"unwt_kappa={cohen_kappa(l_ab,['S','C','I'],0):.4f}, Counter(A,B)={dict(sorted(Counter(l_ab).items()))}")
print(f"Claim Support Binary (S vs C/I, N={len(l_bin_ab)}): raw={sum(a==b for a,b in l_bin_ab)}/{len(l_bin_ab)} ({100*sum(a==b for a,b in l_bin_ab)/len(l_bin_ab):.2f}%), "
      f"kappa={cohen_kappa(l_bin_ab,[0,1],0):.4f}")
print(f"Citation Pairs (0/1, N={len(cite_ab)}): raw={sum(a==b for a,b in cite_ab)}/{len(cite_ab)} ({100*sum(a==b for a,b in cite_ab)/len(cite_ab):.2f}%), "
      f"kappa={cohen_kappa(cite_ab,[0,1],0):.4f}")
print(f"Grounded Gold Facts (0/1, N={len(fact_ab)}): raw={sum(a==b for a,b in fact_ab)}/{len(fact_ab)} ({100*sum(a==b for a,b in fact_ab)/len(fact_ab):.2f}%), "
      f"kappa={cohen_kappa(fact_ab,[0,1],0):.4f}")
print(f"Disagreement counts: correctness={len(disagree_correct)}, strict_refusal={len(disagree_refusal)}, claim_SCI={len(disagree_claims)}")

# Also compare Reviewer A vs Reviewer B condition-level A/P/G on the 144 overlap items!
print("\n--- Overlap 144 Condition-Level Comparison (A=GPT-6 vs B=Gemini) ---")
for m in ("bm25", "rrf"):
    for b in (650, 1000):
        for v in ("OFF", "ON"):
            sub_keys = [k for k, p in parsed_B.items() if (p["method"], p["k"], p["budget"], p["verify"]) == (m, 8, b, v) and p["scope"] != "both"]
            ans_A = [parsed_A[k] for k in sub_keys if parsed_A[k]["positive"]]
            ans_B = [parsed_B[k] for k in sub_keys if parsed_B[k]["positive"]]
            A_a = sum(z["correct"] == 2 for z in ans_A) / len(ans_A)
            A_b = sum(z["correct"] == 2 for z in ans_B) / len(ans_B)
            P_a = sum(z["valid_cites"] for z in ans_A) / sum(z["total_cites"] for z in ans_A)
            P_b = sum(z["valid_cites"] for z in ans_B) / sum(z["total_cites"] for z in ans_B)
            G_a = statistics.mean(z["G"] for z in ans_A)
            G_b = statistics.mean(z["G"] for z in ans_B)
            print(f"  {m:4s} k=8 b={b:4d} {v:3s} (N_ans={len(ans_A)}): A={100*A_a:5.1f}% vs {100*A_b:5.1f}% | P={100*P_a:5.1f}% vs {100*P_b:5.1f}% | G={100*G_a:5.1f}% vs {100*G_b:5.1f}%")
