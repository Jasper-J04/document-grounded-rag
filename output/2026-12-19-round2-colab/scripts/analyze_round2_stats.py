import csv
import gzip
import hashlib
import itertools
import json
import random
import statistics
from collections import Counter, defaultdict
from pathlib import Path

BATCH_DIR = Path(__file__).resolve().parents[1]
REPO = BATCH_DIR.parents[1]
R2_DATA = BATCH_DIR / "data"
REV_ROOT = R2_DATA / "review"
KEYS = REV_ROOT / "private-keys"
OUT_SUMMARY = R2_DATA / "metrics"
OUT_SUMMARY.mkdir(parents=True, exist_ok=True)

Q = [json.loads(l) for l in (REPO / "data/annotations/test.jsonl").read_text(encoding="utf-8").splitlines()]
byid = {q["id"]: q for q in Q}
def scope_of(q):
    return "both" if len(q["scope"]) == 2 else q["scope"][0].split("@")[0]

pairs = {}
for pp in sorted((R2_DATA / "round2-v1/pairs").glob("*.json.gz")):
    for x in json.loads(gzip.decompress(pp.read_bytes())):
        pairs[f"{x['id']}_{x['method']}_{x['k']}_{x['budget']}"] = x

def read_csv_dict(p: Path, key_col: str):
    with p.open(encoding="utf-8-sig", newline="") as f:
        return {r[key_col]: r for r in csv.DictReader(f)}

key_A = read_csv_dict(KEYS / "private-key-A.csv", "review_id")
raw_A = read_csv_dict(REV_ROOT / "review-A/results_A/scores_A.csv", "review_id")

parsed_A = {}
for rid, srow in raw_A.items():
    krow = key_A[rid]
    job, ver = krow["job"], krow["verify"]
    x = pairs[job]
    q = byid[x["id"]]
    ans = x[ver]["claims"]
    pos = bool(q["claims"])
    labs = json.loads(srow["supported_claims"])
    vpairs = json.loads(srow["valid_citation_pairs"])
    gfacts = json.loads(srow["grounded_gold_facts"])
    flat = [b for r in vpairs for b in r]
    parsed_A[(job, ver)] = dict(
        review_id=rid, job=job, verify=ver, id=x["id"], scope=x["scope"], category=x["category"],
        method=x["method"], k=x["k"], budget=x["budget"], positive=pos,
        correct=int(srow["correctness"]) if pos else None,
        refusal=int(srow["strict_refusal"]) if not pos else None,
        labels=labs, vpairs=vpairs, valid_cites=sum(flat), total_cites=len(flat),
        facts=gfacts, G=(sum(gfacts) / len(gfacts)) if pos else None,
        empty=(len(ans) == 0), shown_claims=len(ans),
        gold_spans=x["gold"], retrieved_spans=x["retrieved"], visible_spans=x["visible"],
        draft_claims=len(x["draft"]["claims"]), invalid_id=len(x["OFF"]["issues"]),
        prompt_tokens=x["generation"]["prompt_tokens"] + ((x["verification"].get("prompt_tokens") or 0) if ver == "ON" and x["verification"] else 0),
        output_tokens=x["generation"]["completion_tokens"] + ((x["verification"].get("completion_tokens") or 0) if ver == "ON" and x["verification"] else 0),
        ms=x["on_ms"] if ver == "ON" else x["off_ms"],
        ret_ms=x["retrieval_ms"],
    )

print("==========================================================")
print("1. DENSE RETRIEVAL SINGLE-FRAMEWORK TABLE (UNTRUNCATED)")
print("==========================================================")
for m in ("bm25", "dense", "rrf"):
    for k in (3, 5, 8):
        for b in (650, 1000):
            grp = [x for x in pairs.values() if (x["method"], x["k"], x["budget"]) == (m, k, b) and x["scope"] != "both" and x["gold"] > 0]
            print(f"  {m:5s} k={k} b={b:4d} | N={len(grp):2d} | hits={sum(x['retrieved'] for x in grp):2d}/{sum(x['gold'] for x in grp):2d} | vis={sum(x['visible'] for x in grp):2d}/{sum(x['gold'] for x in grp):2d} | all_vis_Q={sum(x['visible']==x['gold'] for x in grp):2d}/{len(grp):2d}")

print("\n==========================================================")
print("2. COMPLETE 36-CONDITION RESULTS TABLE (SINGLE & CROSS)")
print("==========================================================")
def pct_q(vals, q):
    s = sorted(vals)
    if not s: return 0.0
    pos = (len(s) - 1) * q / 100.0
    lo = int(pos)
    hi = min(len(s) - 1, lo + 1)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)

summary_rows = []
for sc_mode in ("single", "cross"):
    print(f"\n--- {sc_mode.upper()} FRAMEWORK (36 DISPLAY CONDITIONS) ---")
    print("method k  budg  ver | N_ans  2/1/0       A%     P% (num/den)    G%   FRef  SRef/Unans  Shown/InvID  PTok    OTok    p50_s  p95_s")
    for m in ("bm25", "dense", "rrf"):
        for k in (3, 5, 8):
            for b in (650, 1000):
                for v in ("OFF", "ON"):
                    grp = [p for p in parsed_A.values()
                           if (p["method"], p["k"], p["budget"], p["verify"]) == (m, k, b, v)
                           and ((p["scope"] == "both") == (sc_mode == "cross"))]
                    ans = [p for p in grp if p["positive"]]
                    unans = [p for p in grp if not p["positive"]]
                    c2 = sum(p["correct"] == 2 for p in ans)
                    c1 = sum(p["correct"] == 1 for p in ans)
                    c0 = sum(p["correct"] == 0 for p in ans)
                    A_val = c2 / len(ans)
                    v_num = sum(p["valid_cites"] for p in ans)
                    v_den = sum(p["total_cites"] for p in ans)
                    P_val = v_num / v_den if v_den else None
                    all_num = sum(p["valid_cites"] for p in grp)
                    all_den = sum(p["total_cites"] for p in grp)
                    P_all = all_num / all_den if all_den else None
                    G_val = statistics.mean(p["G"] for p in ans)
                    fref = sum(p["empty"] for p in ans)
                    sref = sum(p["refusal"] for p in unans)
                    u_emp = sum(p["empty"] for p in unans)
                    shown = sum(p["shown_claims"] for p in grp)
                    inv_id = sum(p["invalid_id"] for p in grp)
                    ptok = sum(p["prompt_tokens"] for p in grp)
                    otok = sum(p["output_tokens"] for p in grp)
                    p50 = pct_q([p["ms"] for p in grp], 50) / 1000.0
                    p95 = pct_q([p["ms"] for p in grp], 95) / 1000.0
                    row = dict(
                        scope=sc_mode, method=m, k=k, budget=b, verify=v,
                        N_total=len(grp), N_ans=len(ans), N_unans=len(unans),
                        full_2=c2, partial_1=c1, zero_0=c0, A=round(A_val, 6),
                        valid_cites=v_num, total_cites=v_den, P=round(P_val, 6) if P_val is not None else "NA",
                        all_valid_cites=all_num, all_total_cites=all_den, P_all=round(P_all, 6) if P_all is not None else "NA",
                        G=round(G_val, 6),
                        false_refusal=fref, false_refusal_rate=round(fref / len(ans), 6),
                        strict_refusal=sref, unanswerable_empty=u_emp,
                        strict_refusal_rate=round(sref / len(unans), 6) if unans else "NA",
                        shown_claims=shown, invalid_id_claims=inv_id,
                        prompt_tokens=ptok, output_tokens=otok,
                        p50_s=round(p50, 3), p95_s=round(p95, 3),
                    )
                    summary_rows.append(row)
                    p_str = f"{100*P_val:5.1f}% ({v_num:3d}/{v_den:3d})" if P_val is not None else "   NA (  0/  0)"
                    sr_str = f"{sref:2d}/{len(unans):2d}" if unans else " -/ -"
                    print(f"{m:5s}  {k}  {b:4d}  {v:3s} |   {len(ans):2d}   {c2:2d}/{c1:2d}/{c0:2d}  {100*A_val:5.1f}%  {p_str}  {100*G_val:5.1f}%   {fref:2d}     {sr_str}     {shown:3d}/{inv_id:2d}    {ptok:6d}  {otok:5d}  {p50:5.2f}  {p95:5.2f}")

with (OUT_SUMMARY / "scores_summary_72.csv").open("w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(summary_rows[0].keys()))
    w.writeheader()
    w.writerows(summary_rows)

print("\n==========================================================")
print("3. 15 PRE-SPECIFIED PRIMARY COMPARISONS (BOOTSTRAP + PERMUTATION + HOLM)")
print("==========================================================")
# Following Section 5:
# "先逐题平均其余平衡因素，再比较 RRF−BM25、RRF−Dense、k8−k3、长−短、ON−OFF 对 A/P/G 的影响。
#  P 按条件合并分子与分母，重采样时重新计算。以问题为配对单位，保留整组配置，按框架和类别分层 bootstrap 10,000 次，种子 5704。
#  报告百分点差、95% 区间和逐题胜/平/负。15 项主要差异若作显著性声明，按题成组交换配对条件做双侧置换检验并用 Holm 校正。"

single_ans_qids = sorted(q["id"] for q in Q if scope_of(q) != "both" and q["claims"])
# Index parsed_A by (qid, m, k, b, v)
idx_A = {(p["id"], p["method"], p["k"], p["budget"], p["verify"]): p for p in parsed_A.values()}

def eval_contrast(name, pairs_of_cfgs_fn, exclude_qids=set()):
    # For each question qid, get the list of matched config pairs ((cfg_pos, cfg_neg), ...) where BOTH exist for qid!
    q_records = []
    excluded_pairs = 0
    for qid in single_ans_qids:
        if qid in exclude_qids:
            continue
        q = byid[qid]
        stratum = (scope_of(q), q["category"])
        matched = []
        for cfg_pos, cfg_neg in pairs_of_cfgs_fn():
            p_pos = idx_A.get((qid, *cfg_pos))
            p_neg = idx_A.get((qid, *cfg_neg))
            if p_pos is not None and p_neg is not None:
                matched.append((p_pos, p_neg))
            else:
                excluded_pairs += 1
        assert matched, f"No matched configs for {qid} in {name}"
        # Per-question average for A and G, and summed valid/total citations across matched balanced configs for P!
        a_pos = sum(1.0 if p[0]["correct"] == 2 else 0.0 for p in matched) / len(matched)
        a_neg = sum(1.0 if p[1]["correct"] == 2 else 0.0 for p in matched) / len(matched)
        g_pos = sum(p[0]["G"] for p in matched) / len(matched)
        g_neg = sum(p[1]["G"] for p in matched) / len(matched)
        vn_pos = sum(p[0]["valid_cites"] for p in matched)
        td_pos = sum(p[0]["total_cites"] for p in matched)
        vn_neg = sum(p[1]["valid_cites"] for p in matched)
        td_neg = sum(p[1]["total_cites"] for p in matched)
        q_records.append(dict(
            qid=qid, stratum=stratum, n_matched=len(matched),
            a_pos=a_pos, a_neg=a_neg,
            g_pos=g_pos, g_neg=g_neg,
            vn_pos=vn_pos, td_pos=td_pos,
            vn_neg=vn_neg, td_neg=td_neg,
        ))

    def metric_diff(recs, metric, flip_signs=None):
        if flip_signs is None:
            if metric == "A":
                return (sum(r["a_pos"] for r in recs) - sum(r["a_neg"] for r in recs)) / len(recs)
            elif metric == "G":
                return (sum(r["g_pos"] for r in recs) - sum(r["g_neg"] for r in recs)) / len(recs)
            elif metric == "P":
                p1 = sum(r["vn_pos"] for r in recs) / sum(r["td_pos"] for r in recs)
                p0 = sum(r["vn_neg"] for r in recs) / sum(r["td_neg"] for r in recs)
                return p1 - p0
        else:
            if metric == "A":
                return sum((r["a_pos"] - r["a_neg"]) * s for r, s in zip(recs, flip_signs)) / len(recs)
            elif metric == "G":
                return sum((r["g_pos"] - r["g_neg"]) * s for r, s in zip(recs, flip_signs)) / len(recs)
            elif metric == "P":
                num1 = sum(r["vn_pos"] if s == 1 else r["vn_neg"] for r, s in zip(recs, flip_signs))
                den1 = sum(r["td_pos"] if s == 1 else r["td_neg"] for r, s in zip(recs, flip_signs))
                num0 = sum(r["vn_neg"] if s == 1 else r["vn_pos"] for r, s in zip(recs, flip_signs))
                den0 = sum(r["td_neg"] if s == 1 else r["td_pos"] for r, s in zip(recs, flip_signs))
                return (num1 / den1) - (num0 / den0)

    # Group by stratum for stratified bootstrap
    by_stratum = defaultdict(list)
    for r in q_records:
        by_stratum[r["stratum"]].append(r)
    strata_keys = sorted(by_stratum)

    rng_boot = random.Random(5704)
    boot_samples = {"A": [], "P": [], "G": []}
    for _ in range(10000):
        sample = []
        for sk in strata_keys:
            grp = by_stratum[sk]
            sample.extend(rng_boot.choices(grp, k=len(grp)))
        for m_name in ("A", "P", "G"):
            boot_samples[m_name].append(metric_diff(sample, m_name))

    # Paired group-swap permutation test (10,000 Monte Carlo permutations with seed 5704; exact note: 2^48 is huge)
    rng_perm = random.Random(5704)
    perm_Flips = [[rng_perm.choice((-1, 1)) for _ in range(len(q_records))] for _ in range(10000)]

    out_metrics = {}
    for m_name in ("A", "P", "G"):
        obs = metric_diff(q_records, m_name)
        bs = sorted(boot_samples[m_name])
        lo = bs[250]   # 2.5th percentile
        hi = bs[9749]  # 97.5th percentile
        # Win / tie / loss at question level
        wins, ties, losses = 0, 0, 0
        for r in q_records:
            if m_name == "A":
                d = r["a_pos"] - r["a_neg"]
            elif m_name == "G":
                d = r["g_pos"] - r["g_neg"]
            else:
                p1 = r["vn_pos"] / r["td_pos"] if r["td_pos"] else 0.0
                p0 = r["vn_neg"] / r["td_neg"] if r["td_neg"] else 0.0
                d = p1 - p0
            if abs(d) < 1e-12:
                ties += 1
            elif d > 0:
                wins += 1
            else:
                losses += 1
        exceed = sum(1 for fl in perm_Flips if abs(metric_diff(q_records, m_name, fl)) >= abs(obs) - 1e-12)
        pval = (exceed + 1) / (len(perm_Flips) + 1)
        out_metrics[m_name] = dict(
            diff_pp=obs * 100.0, ci_lo_pp=lo * 100.0, ci_hi_pp=hi * 100.0,
            wins=wins, ties=ties, losses=losses, p_raw=pval,
            n_q=len(q_records), excluded_pairs=excluded_pairs,
        )
    return out_metrics

contrasts_spec = [
    ("RRF - BM25", lambda: [(("rrf", k, b, v), ("bm25", k, b, v)) for k in (3,5,8) for b in (650,1000) for v in ("OFF","ON")]),
    ("RRF - Dense", lambda: [(("rrf", k, b, v), ("dense", k, b, v)) for k in (3,5,8) for b in (650,1000) for v in ("OFF","ON")]),
    ("k=8 - k=3", lambda: [((m, 8, b, v), (m, 3, b, v)) for m in ("bm25","dense","rrf") for b in (650,1000) for v in ("OFF","ON")]),
    ("1000 - 650", lambda: [((m, k, 1000, v), (m, k, 650, v)) for m in ("bm25","dense","rrf") for k in (3,5,8) for v in ("OFF","ON")]),
    ("ON - OFF", lambda: [((m, k, b, "ON"), (m, k, b, "OFF")) for m in ("bm25","dense","rrf") for k in (3,5,8) for b in (650,1000)]),
]

for mode_label, excl in [("Primary (All 48 Q, common paired configs)", set()),
                         ("Sensitivity (47 complete Q, excluding django-03)", {"django-03"})]:
    print(f"\n--- {mode_label} ---")
    flat_tests = []
    for cname, fn in contrasts_spec:
        res = eval_contrast(cname, fn, exclude_qids=excl)
        for m_name in ("A", "P", "G"):
            flat_tests.append((cname, m_name, res[m_name]))
    # Holm-Bonferroni step-down adjustment across the 15 tests
    indexed = sorted(enumerate(flat_tests), key=lambda t: t[1][2]["p_raw"])
    holm = [0.0] * len(flat_tests)
    running_max = 0.0
    m_total = len(flat_tests)
    for rank, (orig_i, (_, _, d)) in enumerate(indexed):
        adj = min(1.0, d["p_raw"] * (m_total - rank))
        running_max = max(running_max, adj)
        holm[orig_i] = running_max
    for (cname, m_name, d), p_holm in zip(flat_tests, holm):
        d["p_holm"] = p_holm
        print(f"  {cname:12s} | {m_name} | Δ={d['diff_pp']:+6.2f} pp [{d['ci_lo_pp']:+6.2f}, {d['ci_hi_pp']:+6.2f}] | W/T/L={d['wins']:2d}/{d['ties']:2d}/{d['losses']:2d} | p={d['p_raw']:.4f} | p_holm={p_holm:.4f} (excl_pairs={d['excluded_pairs']})")
    if not excl:
        with (OUT_SUMMARY / "primary_15_comparisons.csv").open("w", encoding="utf-8", newline="") as f:
            rows_15 = [dict(contrast=c, metric=m, **d) for c, m, d in flat_tests]
            w = csv.DictWriter(f, fieldnames=list(rows_15[0].keys()))
            w.writeheader()
            w.writerows(rows_15)

print("\n==========================================================")
print("4. RQ2 EXPLORATORY: 5x1000 vs 8x650 & VISIBILITY TRANSITIONS")
print("==========================================================")
res_5x1000 = eval_contrast("5x1000 - 8x650", lambda: [((m, 5, 1000, v), (m, 8, 650, v)) for m in ("bm25","dense","rrf") for v in ("OFF","ON")])
for m_name in ("A", "P", "G"):
    d = res_5x1000[m_name]
    print(f"  5x1000 - 8x650 (pooled) | {m_name} | Δ={d['diff_pp']:+6.2f} pp [{d['ci_lo_pp']:+6.2f}, {d['ci_hi_pp']:+6.2f}] | W/T/L={d['wins']:2d}/{d['ties']:2d}/{d['losses']:2d} | p={d['p_raw']:.4f}")

# Decompose 650 -> 1000 across (qid, method, k) on the 48 answerable questions
trans = defaultdict(list)
for qid in single_ans_qids:
    for m in ("bm25", "dense", "rrf"):
        for k in (3, 5, 8):
            p650_off = idx_A.get((qid, m, k, 650, "OFF"))
            p1000_off = idx_A.get((qid, m, k, 1000, "OFF"))
            p650_on = idx_A.get((qid, m, k, 650, "ON"))
            p1000_on = idx_A.get((qid, m, k, 1000, "ON"))
            if not (p650_off and p1000_off):
                continue
            v650 = (p650_off["visible_spans"] == p650_off["gold_spans"])
            v1000 = (p1000_off["visible_spans"] == p1000_off["gold_spans"])
            if not v650 and v1000:
                cat = "newly_complete (缺->齐)"
            elif v650 and v1000:
                cat = "always_complete (一直齐)"
            elif not v650 and not v1000:
                cat = "still_incomplete (仍缺)"
            else:
                cat = "lost_visibility (齐->丢)"
            trans[cat].append((p650_off, p1000_off, p650_on, p1000_on))

print("\n--- 650 -> 1000 Excerpt Visibility Transition Decomposition (paired question x method x k) ---")
for cat, items in sorted(trans.items()):
    a650_off = sum(x[0]["correct"]==2 for x in items)/len(items)
    a1000_off = sum(x[1]["correct"]==2 for x in items)/len(items)
    a650_on = sum(x[2]["correct"]==2 for x in items)/len(items)
    a1000_on = sum(x[3]["correct"]==2 for x in items)/len(items)
    g650_off = statistics.mean(x[0]["G"] for x in items)
    g1000_off = statistics.mean(x[1]["G"] for x in items)
    g650_on = statistics.mean(x[2]["G"] for x in items)
    g1000_on = statistics.mean(x[3]["G"] for x in items)
    print(f"  {cat:28s} | N={len(items):3d} | OFF A: {100*a650_off:5.1f}% -> {100*a1000_off:5.1f}% ({100*(a1000_off-a650_off):+5.1f}), G: {100*g650_off:5.1f}% -> {100*g1000_off:5.1f}% ({100*(g1000_off-g650_off):+5.1f}) | ON A: {100*a650_on:5.1f}% -> {100*a1000_on:5.1f}% ({100*(a1000_on-a650_on):+5.1f}), G: {100*g650_on:5.1f}% -> {100*g1000_on:5.1f}% ({100*(g1000_on-g650_on):+5.1f})")
    if "lost_visibility" in cat:
        print("    Cases with lost full visibility:", [(x[0]["id"], x[0]["method"], x[0]["k"]) for x in items])

print("\n==========================================================")
print("5. RQ3 & RQ4: VERIFICATION DETECTION, COUNTERFACTUAL & STRATIFICATION")
print("==========================================================")
ver_details = []
intra_pair_same, intra_pair_total = 0, 0
for job, x in sorted(pairs.items()):
    poff = parsed_A[(job, "OFF")]
    pon = parsed_A[(job, "ON")]
    labs = poff["labels"]
    kept_ids = {c["claim_id"] for c in x["ON"]["claims"]}
    retained = [c["claim_id"] in kept_ids for c in x["OFF"]["claims"]]
    # Check intra-pair blind label consistency on retained claims between OFF and ON!
    kept_off_labs = [l for keep, l in zip(retained, labs) if keep]
    assert len(kept_off_labs) == len(pon["labels"])
    for l1, l2 in zip(kept_off_labs, pon["labels"]):
        intra_pair_total += 1
        if l1 == l2:
            intra_pair_same += 1
    actual_S = sum(keep and l == "S" for keep, l in zip(retained, labs))
    n_off = len(labs)
    m_on = len(kept_ids)
    s_off = labs.count("S")
    c_off = labs.count("C")
    i_off = labs.count("I")
    u_off = n_off - s_off
    exp_S = (m_on * s_off / n_off) if n_off else 0.0
    adv = actual_S - exp_S
    fdel = s_off - actual_S
    missed = m_on - actual_S
    detected = u_off - missed
    ver_details.append(dict(
        job=job, id=x["id"], scope=x["scope"], category=x["category"],
        method=x["method"], k=x["k"], budget=x["budget"],
        positive=poff["positive"],
        full_vis=(x["visible"] == x["gold"]) if poff["positive"] else False,
        draft_claims=len(x["draft"]["claims"]),
        invalid_id=len(x["OFF"]["issues"]),
        n_off=n_off, s_off=s_off, c_off=c_off, i_off=i_off, u_off=u_off,
        m_on=m_on, sem_del=n_off - m_on,
        selective=int(0 < m_on < n_off),
        kept_S=actual_S, exp_S=exp_S, advantage=adv,
        false_delete=fdel, missed=missed, detected=detected,
        a_off=poff["correct"], a_on=pon["correct"],
        g_off=poff["G"], g_on=pon["G"],
        sref_off=poff["refusal"], sref_on=pon["refusal"],
    ))

print(f"Reviewer A intra-pair blind consistency on retained claims (OFF vs ON): {intra_pair_same}/{intra_pair_total} ({100*intra_pair_same/intra_pair_total:.2f}%)")

for grp_name, pred in [
    ("Single-framework ALL (60 Q, 1078 pairs)", lambda r: r["scope"] != "both"),
    ("Single-framework Answerable (48 Q, 862 pairs)", lambda r: r["scope"] != "both" and r["positive"]),
    ("Single-framework Unanswerable (12 Q, 216 pairs)", lambda r: r["scope"] != "both" and not r["positive"]),
    ("Cross-framework (6 Q, 108 pairs)", lambda r: r["scope"] == "both"),
    ("RQ4: Single Answerable Budget=650", lambda r: r["scope"] != "both" and r["positive"] and r["budget"] == 650),
    ("RQ4: Single Answerable Budget=1000", lambda r: r["scope"] != "both" and r["positive"] and r["budget"] == 1000),
    ("RQ4: Single Answerable Excerpt FULL Visibility", lambda r: r["scope"] != "both" and r["positive"] and r["full_vis"]),
    ("RQ4: Single Answerable Excerpt INCOMPLETE Visibility", lambda r: r["scope"] != "both" and r["positive"] and not r["full_vis"]),
]:
    sub = [r for r in ver_details if pred(r)]
    draft = sum(r["draft_claims"] for r in sub)
    inv = sum(r["invalid_id"] for r in sub)
    n_off = sum(r["n_off"] for r in sub)
    s_off = sum(r["s_off"] for r in sub)
    c_off = sum(r["c_off"] for r in sub)
    i_off = sum(r["i_off"] for r in sub)
    u_off = sum(r["u_off"] for r in sub)
    m_on = sum(r["m_on"] for r in sub)
    sdel = sum(r["sem_del"] for r in sub)
    det = sum(r["detected"] for r in sub)
    fdel = sum(r["false_delete"] for r in sub)
    miss = sum(r["missed"] for r in sub)
    sel = sum(r["selective"] for r in sub)
    adv_sum = sum(r["advantage"] for r in sub)
    prec = det / sdel if sdel else 0.0
    rec = det / u_off if u_off else 0.0
    f1 = 2 * det / (sdel + u_off) if (sdel + u_off) else 0.0
    fdel_rate = fdel / s_off if s_off else 0.0
    print(f"\n[{grp_name}] (pairs={len(sub)})")
    print(f"  Draft claims={draft}, Invalid-ID={inv}, OFF valid={n_off} (S={s_off} [{100*s_off/n_off:.1f}%], C={c_off}, I={i_off}, Unsup={u_off})")
    print(f"  ON kept={m_on}, Semantic deleted={sdel} (Detected Unsup={det}, False Delete Sup={fdel}), Missed Unsup={miss}")
    print(f"  Detection Precision={100*prec:.2f}% ({det}/{sdel}), Recall={100*rec:.2f}% ({det}/{u_off}), F1={100*f1:.2f}%, False-Delete Rate={100*fdel_rate:.2f}% ({fdel}/{s_off})")
    print(f"  Counterfactual Random Retention: selective(0<m<n)={sel}/{len(sub)}, total advantage={adv_sum:+.2f} supported claims (mean per selective pair={adv_sum/sel if sel else 0:+.3f}, mean per pair={adv_sum/len(sub):+.3f})")
    ans_sub = [r for r in sub if r["positive"]]
    if ans_sub:
        a_up = sum((r["a_on"] == 2) > (r["a_off"] == 2) for r in ans_sub)
        a_dn = sum((r["a_on"] == 2) < (r["a_off"] == 2) for r in ans_sub)
        grade_up = sum(r["a_on"] > r["a_off"] for r in ans_sub)
        grade_dn = sum(r["a_on"] < r["a_off"] for r in ans_sub)
        a_off_r = sum(r["a_off"] == 2 for r in ans_sub) / len(ans_sub)
        a_on_r = sum(r["a_on"] == 2 for r in ans_sub) / len(ans_sub)
        g_off_r = statistics.mean(r["g_off"] for r in ans_sub)
        g_on_r = statistics.mean(r["g_on"] for r in ans_sub)
        print(f"  Answerable outcome shift: A {100*a_off_r:.2f}% -> {100*a_on_r:.2f}% ({100*(a_on_r-a_off_r):+.2f} pp; full-correct +:{a_up}/-:{a_dn}; 0/1/2 grade +:{grade_up}/-:{grade_dn}) | G {100*g_off_r:.2f}% -> {100*g_on_r:.2f}% ({100*(g_on_r-g_off_r):+.2f} pp)")
    unans_sub = [r for r in sub if not r["positive"]]
    if unans_sub:
        sr_off = sum(r["sref_off"] for r in unans_sub)
        sr_on = sum(r["sref_on"] for r in unans_sub)
        print(f"  Unanswerable Strict Refusal: {sr_off}/{len(unans_sub)} ({100*sr_off/len(unans_sub):.2f}%) -> {sr_on}/{len(unans_sub)} ({100*sr_on/len(unans_sub):.2f}%)")

with (OUT_SUMMARY / "verification_1186.csv").open("w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(ver_details[0].keys()))
    w.writeheader()
    w.writerows(ver_details)
