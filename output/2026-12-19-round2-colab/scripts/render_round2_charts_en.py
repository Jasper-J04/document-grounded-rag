"""Deterministically render Round 2 English publication figures (PNG + vector SVG) from archived CSV data."""
import csv
import os
import tempfile
from pathlib import Path

BATCH_DIR = Path(__file__).resolve().parents[1]
os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "mplcache_round2_en"))
Path(os.environ["MPLCONFIGDIR"]).mkdir(parents=True, exist_ok=True)

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

ANALYSIS = BATCH_DIR / "data" / "metrics"
FIG_DIR = BATCH_DIR / "figures-en"
FIG_DIR.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
    "axes.unicode_minus": False,
    "font.size": 10.0,
    "axes.spines.right": False,
    "axes.spines.top": False,
    "axes.titleweight": "bold",
    "axes.labelcolor": "#2C3A4E",
    "text.color": "#14233B",
    "axes.axisbelow": True,
    "axes.grid": True,
    "grid.alpha": 0.22,
    "grid.linewidth": 0.6,
    "axes.grid.axis": "y",
    "figure.facecolor": "white",
    "savefig.facecolor": "white",
})

C_BM25 = "#2F5F9A"
C_DENSE = "#C36228"
C_RRF = "#177D72"
C_OFF = "#95B3D7"
C_ON = "#1F4E79"
C_POS = "#177D72"
C_NEG = "#C3423F"
C_NEU = "#7B8794"


def save_both(fig, stem):
    fig.savefig(FIG_DIR / f"{stem}.png", dpi=220, bbox_inches="tight", pad_inches=0.22)
    fig.savefig(FIG_DIR / f"{stem}.svg", bbox_inches="tight", pad_inches=0.22)
    plt.close(fig)
    print(f"Saved {stem}.png and {stem}.svg")


summary_rows = list(csv.DictReader((ANALYSIS / "scores_summary_72.csv").open(encoding="utf-8")))
primary_15 = list(csv.DictReader((ANALYSIS / "primary_15_comparisons.csv").open(encoding="utf-8")))
ver_1186 = list(csv.DictReader((ANALYSIS / "verification_1186.csv").open(encoding="utf-8")))

by_cfg = {
    (r["scope"], r["method"], int(r["k"]), int(r["budget"]), r["verify"]): r
    for r in summary_rows
}


# ==============================================================================
# FIGURE 1: 6-Stage Architecture & Three Stage-Wise Evidence Loss Points
# ==============================================================================
def plot_fig1():
    fig, ax = plt.subplots(figsize=(14.0, 5.2))
    ax.set_xlim(0, 14.0)
    ax.set_ylim(0, 5.2)
    ax.axis("off")

    ax.text(0.2, 4.86, "Figure 1 | Six-Stage Local RAG Pipeline and Three Stage-Wise Evidence Loss Points",
            fontsize=14.6, fontweight="bold", color="#14233B")
    ax.text(0.2, 4.48, "Pinned Django 5.2.19 & Flask 3.1.3 manuals (1,350 chunks)  |  Local Qwen3-4B Q4_K_M & Nomic Embed v1.5  |  1,186 real pairs & dual-model blind review",
            fontsize=9.8, color="#526175")

    stages = [
        ("1. Pinned Corpus", "Django 5.2.19\nFlask 3.1.3\n47 docs / 1,350 chunks", "#EBF2FA", "#2F5F9A"),
        ("2. Multi-Retrieval", "BM25 / Dense / RRF\nTop-k: 3, 5, 8\nExact path & line span", "#EBF2FA", "#2F5F9A"),
        ("3. Sliding Excerpt", "650 vs. 1,000 chars\nQuery-centered window\n0 silent prompt cuts", "#FFF4E8", "#C36228"),
        ("4. Cited Draft", "Qwen3-4B (temp = 0)\n1-4 atomic claims\nAuto ID validation", "#E8F6F3", "#177D72"),
        ("5. Claim Checking", "OFF: ID check only\nON: S / C / I audit\nDrops C & I claims", "#FCECEB", "#C3423F"),
        ("6. Dual Blind Audit", "GPT-6: all 2,372 outs\nGemini: 144 overlap\nHidden labels & IDs", "#F2EEF9", "#5B3E96"),
    ]

    xs = [0.2 + i * 2.30 for i in range(6)]
    w, h, y0 = 2.04, 1.56, 2.48
    for i, ((title, body, bg, border), x) in enumerate(zip(stages, xs)):
        box = FancyBboxPatch((x, y0), w, h, boxstyle="round,pad=0.06,rounding_size=0.12",
                             facecolor=bg, edgecolor=border, linewidth=1.6)
        ax.add_patch(box)
        ax.text(x + w / 2, y0 + h - 0.28, title, ha="center", va="center",
                fontsize=10.2, fontweight="bold", color=border)
        ax.text(x + w / 2, y0 + 0.58, body, ha="center", va="center",
                fontsize=8.9, color="#202124", linespacing=1.35)
        if i < 5:
            arr = FancyArrowPatch((x + w + 0.04, y0 + h / 2), (xs[i + 1] - 0.04, y0 + h / 2),
                                  arrowstyle="-|>,head_length=6,head_width=4",
                                  color="#607085", linewidth=1.5)
            ax.add_patch(arr)

    callouts = [
        (0.20, 4.28, "Loss A: Retrieval Ranking Misses (RQ1)",
         "- Single-framework API terms: BM25@8 hits\n  62/69 (89.9%) vs. Dense 49/69 (71.0%)\n- Cross-framework concepts: Dense/RRF@8 hit\n  14/15 (93.3%), beating BM25 10/15 (66.7%)",
         "#F4F8FD", "#2F5F9A"),
        (4.84, 4.28, "Loss B: Short-Excerpt Clipping (RQ2)",
         "- 650-char window cuts BM25@8 visible gold\n  spans in half: 62/69 -> 33/69 (47.8%)\n- 1,000 chars restores 56/69 (81.2%) and lifts\n  regenerated full accuracy A by +9.9 pp*",
         "#FFF8F1", "#C36228"),
        (9.48, 4.26, "Loss C: Verification Trade-Off (RQ3/4)",
         "- Beats random deletion (+35.1 kept S claims),\n  lifting precision P (+2.5 pp) & refusal (49.1%)\n- Falsely drops 8.8% of supported claims without\n  re-retrieval, cutting coverage G by -5.1 pp*",
         "#FDF3F2", "#C3423F"),
    ]
    for cx, cw, ctitle, cbody, cbg, ccol in callouts:
        cbox = FancyBboxPatch((cx, 0.22), cw, 1.92, boxstyle="round,pad=0.06,rounding_size=0.10",
                              facecolor=cbg, edgecolor=ccol, linewidth=1.2, linestyle="--")
        ax.add_patch(cbox)
        ax.text(cx + 0.14, 1.88, ctitle, ha="left", va="center", fontsize=9.6, fontweight="bold", color=ccol)
        ax.text(cx + 0.14, 0.96, cbody, ha="left", va="center", fontsize=8.5, color="#202124", linespacing=1.38)

    save_both(fig, "fig1_architecture_funnel")


# ==============================================================================
# FIGURE 2: Retrieval vs Visibility, k x Budget Interaction, & Visibility Gain
# ==============================================================================
def plot_fig2():
    fig, axes = plt.subplots(1, 3, figsize=(14.8, 5.0))

    # Panel A
    ax = axes[0]
    ks = [3, 5, 8]
    ret_data = {
        "bm25":  ([47/69*100, 56/69*100, 62/69*100], [26/69*100, 30/69*100, 33/69*100], [42/69*100, 50/69*100, 56/69*100], "BM25", C_BM25),
        "rrf":   ([50/69*100, 54/69*100, 58/69*100], [28/69*100, 29/69*100, 31/69*100], [46/69*100, 50/69*100, 53/69*100], "Hybrid RRF", C_RRF),
        "dense": ([38/69*100, 48/69*100, 49/69*100], [18/69*100, 25/69*100, 26/68*100], [35/69*100, 43/68*100, 45/69*100], "Dense", C_DENSE),
    }
    for m, (hit, v650, v1000, label, col) in ret_data.items():
        ax.plot(ks, hit, linestyle=":", marker="^", markersize=5, linewidth=1.5, color=col, alpha=0.65)
        ax.plot(ks, v650, linestyle="--", marker="o", markersize=5.5, linewidth=1.8, color=col, alpha=0.8)
        ax.plot(ks, v1000, linestyle="-", marker="s", markersize=6, linewidth=2.4, color=col, label=label)
    ax.plot([], [], linestyle=":", color="#444", label="Retrieved chunk")
    ax.plot([], [], linestyle="--", color="#444", label="650-char visible")
    ax.plot([], [], linestyle="-", linewidth=2.4, color="#444", label="1,000-char visible")
    ax.set_title("(a) Retrieved vs. Visible Gold Coverage", pad=10, fontsize=11.2)
    ax.set_xlabel("Top-k Retrieved Chunks")
    ax.set_ylabel("Gold Evidence Coverage (%) | Denom = 69")
    ax.set_xticks(ks)
    ax.set_ylim(18, 96)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.17), fontsize=8.2, frameon=False, ncol=3)

    # Panel B
    ax = axes[1]
    for m, label, col in [("bm25", "BM25", C_BM25), ("rrf", "RRF", C_RRF), ("dense", "Dense", C_DENSE)]:
        a650 = [float(by_cfg[("single", m, k, 650, "OFF")]["A"]) * 100 for k in ks]
        a1000 = [float(by_cfg[("single", m, k, 1000, "OFF")]["A"]) * 100 for k in ks]
        ax.plot(ks, a650, linestyle="--", marker="o", markersize=5.5, linewidth=1.8, color=col, alpha=0.82, label=f"{label} 650c")
        ax.plot(ks, a1000, linestyle="-", marker="s", markersize=6.2, linewidth=2.4, color=col, label=f"{label} 1000c")
    ax.annotate("BM25 5x1000 (64.6%)\nbeats 8x650 (58.3%)\nwith 12% fewer tokens",
                xy=(5, 64.6), xytext=(3.12, 74.0),
                arrowprops=dict(arrowstyle="->", color=C_BM25, lw=1.2),
                fontsize=8.2, color=C_BM25, fontweight="bold",
                bbox=dict(boxstyle="round,pad=0.28", facecolor="#F0F6FC", edgecolor=C_BM25, lw=0.9))
    ax.set_title("(b) Top-k x Budget on Full Accuracy A (OFF)", pad=10, fontsize=11.2)
    ax.set_xlabel("Top-k Retrieved Chunks")
    ax.set_ylabel("Full Accuracy A (%) | 48 Answerable Qs")
    ax.set_xticks(ks)
    ax.set_ylim(33, 86)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.17), fontsize=8.2, frameon=False, ncol=3)

    # Panel C
    ax = axes[2]
    cats = ["Newly Complete\n(Miss->Full, n=138)", "Always Complete\n(Full->Full, n=138)", "Still Incomplete\n(Miss->Miss, n=149)"]
    v_650 = [56.5, 82.6, 20.1]
    v_1000 = [81.9, 87.0, 20.8]
    xpos = [0, 1, 2]
    w = 0.37
    b1 = ax.bar([p - w/2 - 0.015 for p in xpos], v_650, width=w, color=C_OFF, label="650-char budget (OFF)")
    b2 = ax.bar([p + w/2 + 0.015 for p in xpos], v_1000, width=w, color=C_ON, label="1,000-char budget (OFF)")
    for bar in b1:
        ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 1.5, f"{bar.get_height():.1f}%",
                ha="center", va="bottom", fontsize=8.0, color="#354358")
    for bar, diff in zip(b2, ["+25.4", "+4.3", "+0.7"]):
        ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 2.0, f"{bar.get_height():.1f}%\n({diff})",
                ha="center", va="bottom", fontsize=7.9, fontweight="bold", color=C_ON)
    ax.set_title("(c) Accuracy by Evidence Completion Group", pad=10, fontsize=11.2)
    ax.set_xticks(xpos, cats, fontsize=8.5)
    ax.set_ylabel("Full Accuracy A (%) | Paired Q x Method x k")
    ax.set_ylim(0, 104)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.17), fontsize=8.4, frameon=False, ncol=2)

    fig.suptitle("Figure 2 | Joint Impact of Retriever, Top-k, and Excerpt Window on Evidence Visibility and Accuracy",
                 fontsize=13.8, fontweight="bold", x=0.04, y=0.98, ha="left")
    fig.subplots_adjust(wspace=0.28, top=0.83, bottom=0.22)
    save_both(fig, "fig2_retrieval_visibility")


# ==============================================================================
# FIGURE 3: Forest Plot of 15 Pre-Specified Primary Comparisons (95% CI + Holm)
# ==============================================================================
def plot_fig3():
    fig, axes = plt.subplots(1, 3, figsize=(14.6, 4.7), sharey=True)
    contrasts = ["RRF - BM25", "RRF - Dense", "k=8 - k=3", "1000 - 650", "ON - OFF"]
    c_labels = [
        "Hybrid vs. Lexical\n(RRF - BM25)",
        "Hybrid vs. Vector\n(RRF - Dense)",
        "More Chunks\n(k=8 - k=3)",
        "Wider Window\n(1000 - 650 chars)",
        "Semantic Check\n(ON - OFF)",
    ]
    metrics_info = [
        ("A", "Full Accuracy Shift dA (pp)"),
        ("P", "Citation Precision Shift dP (pp)"),
        ("G", "Grounded Fact Coverage Shift dG (pp)"),
    ]
    lookup = {(r["contrast"], r["metric"]): r for r in primary_15}
    ys = list(reversed(range(len(contrasts))))

    for ax, (m_key, m_title) in zip(axes, metrics_info):
        ax.axvline(0, color="#607085", linestyle="--", linewidth=1.2, zorder=1)
        ax.grid(True, axis="x", alpha=0.25)
        ax.grid(False, axis="y")
        for y, c_key in zip(ys, contrasts):
            r = lookup[(c_key, m_key)]
            diff = float(r["diff_pp"])
            lo = float(r["ci_lo_pp"])
            hi = float(r["ci_hi_pp"])
            ph = float(r["p_holm"])
            if ph < 0.05:
                col = C_POS if diff > 0 else C_NEG
                star = "**" if ph < 0.01 else "*"
            else:
                col = C_NEU
                star = ""
            ax.errorbar(diff, y, xerr=[[diff - lo], [hi - diff]], fmt="o", color=col,
                        ecolor=col, elinewidth=2.3, capsize=4.5, markersize=7.5, zorder=3)
            label_txt = f"{diff:+.1f} pp{star} [{lo:+.1f}, {hi:+.1f}]"
            ax.text(diff, y + 0.24, label_txt, ha="center", va="bottom",
                    fontsize=8.2, fontweight="bold" if star else "normal", color=col,
                    bbox=dict(boxstyle="round,pad=0.12", facecolor="white", edgecolor="none", alpha=0.82))
        ax.set_title(m_title, pad=10, fontsize=11.1)
        ax.set_xlabel("Paired Percentage-Point Difference (pp)")
        ax.set_xlim(-14, 24)
        ax.set_ylim(-0.55, len(contrasts) - 0.15)

    axes[0].set_yticks(ys, c_labels, fontsize=9.5)
    fig.suptitle("Figure 3 | Effect Sizes and 95% Stratified Bootstrap CIs Across 15 Pre-Specified Primary Comparisons",
                 fontsize=13.8, fontweight="bold", x=0.04, y=0.99, ha="left")
    fig.text(0.04, 0.90, "Unit: 48 single-framework answerable questions (10,000 stratified resamples, seed 5704)  |  * p_Holm < 0.05, ** p_Holm < 0.01 across 15 tests",
             fontsize=9.3, color="#526175")
    fig.subplots_adjust(wspace=0.12, top=0.80)
    save_both(fig, "fig3_primary_forest")


# ==============================================================================
# FIGURE 4: Verification Trade-Off, Counterfactual Random Deletion, & RQ4
# ==============================================================================
def plot_fig4():
    fig, axes = plt.subplots(1, 3, figsize=(14.8, 5.0))

    # Panel A
    ax = axes[0]
    m_names = ["Full Acc. A\n(48 Ans. Qs)", "Cite Prec. P\n(Pooled Pairs)", "Fact Cov. G\n(48 Ans. Qs)", "Strict Refusal\n(12 Unans. Qs)"]
    ans_off = [r for r in summary_rows if r["scope"] == "single" and r["verify"] == "OFF"]
    ans_on  = [r for r in summary_rows if r["scope"] == "single" and r["verify"] == "ON"]
    p_off = sum(int(r["valid_cites"]) for r in ans_off) / sum(int(r["total_cites"]) for r in ans_off) * 100
    p_on  = sum(int(r["valid_cites"]) for r in ans_on) / sum(int(r["total_cites"]) for r in ans_on) * 100
    off_vals = [56.84, p_off, 65.99, 45.37]
    on_vals  = [52.32, p_on,  61.06, 49.07]

    xpos = list(range(4))
    w = 0.36
    b1 = ax.bar([p - w/2 - 0.02 for p in xpos], off_vals, width=w, color=C_OFF, label="Check OFF (ID check only)")
    b2 = ax.bar([p + w/2 + 0.02 for p in xpos], on_vals,  width=w, color=C_ON,  label="Check ON (Semantic check)")
    for b in b1:
        ax.text(b.get_x() + b.get_width()/2, b.get_height() + 1.2, f"{b.get_height():.1f}%",
                ha="center", va="bottom", fontsize=7.8, color="#354358")
    for b, o in zip(b2, off_vals):
        d = b.get_height() - o
        col = C_POS if d > 0 else C_NEG
        ax.text(b.get_x() + b.get_width()/2, b.get_height() + 1.6, f"{b.get_height():.1f}%\n({d:+.1f})",
                ha="center", va="bottom", fontsize=7.8, fontweight="bold", color=col)
    ax.set_title("(a) Precision vs. Completeness Trade-Off", pad=10, fontsize=11.1)
    ax.set_xticks(xpos, m_names, fontsize=8.5)
    ax.set_ylabel("Percentage (%) | 1,078 Single-Fw Pairs")
    ax.set_ylim(0, 112)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.17), fontsize=8.3, frameon=False, ncol=2)

    # Panel B
    ax = axes[1]
    sel_rows = [r for r in ver_1186 if r["scope"] != "both" and int(r["selective"]) == 1]
    s_orig = sum(int(r["s_off"]) for r in sel_rows)
    s_rand = sum(float(r["exp_S"]) for r in sel_rows)
    s_act  = sum(int(r["kept_S"]) for r in sel_rows)
    u_orig = sum(int(r["u_off"]) for r in sel_rows)
    u_rand = sum(int(r["m_on"]) for r in sel_rows) - s_rand
    u_act  = sum(int(r["missed"]) for r in sel_rows)

    bars_x = [0, 1, 2]
    b_labels = ["Original Draft\n(OFF, 241 pairs)", "Equal-Size Random\n(Expected Baseline)", "Semantic Verifier\n(ON Actual Kept)"]
    s_vals = [s_orig, s_rand, s_act]
    u_vals = [u_orig, u_rand, u_act]
    ax.bar(bars_x, s_vals, width=0.58, color=C_POS, label="Kept Supported (S)")
    ax.bar(bars_x, u_vals, width=0.58, bottom=s_vals, color="#E8998D", label="Remaining Unsup. (C/I)")
    for x, sv, uv in zip(bars_x, s_vals, u_vals):
        ax.text(x, sv / 2, f"Supp.\n{sv:.1f}", ha="center", va="center", color="white", fontweight="bold", fontsize=8.8)
        ax.text(x, sv + uv / 2, f"Unsup.\n{uv:.1f}", ha="center", va="center", color="#5A1A18", fontweight="bold", fontsize=8.6)
    ax.annotate(f"Keeps +{s_act - s_rand:.1f} more\nsupported claims than\nrandom deletion",
                xy=(1.73, 210), xytext=(0.72, 535),
                arrowprops=dict(arrowstyle="->", color=C_POS, lw=1.4, connectionstyle="arc3,rad=-0.12"),
                fontsize=8.3, fontweight="bold", color=C_POS,
                bbox=dict(boxstyle="round,pad=0.28", facecolor="#E8F6F3", edgecolor=C_POS, lw=0.9))
    ax.set_title("(b) Verifier vs. Random Drop (241 Selective)", pad=10, fontsize=11.1)
    ax.set_xticks(bars_x, b_labels, fontsize=8.5)
    ax.set_ylabel("Total Claims (0 < m < n Subset)")
    ax.set_ylim(0, 710)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.17), fontsize=8.3, frameon=False, ncol=2)

    # Panel C
    ax = axes[2]
    strata = ["Incomplete Evidence\n(442 pairs, 168 dropped)", "Complete Evidence\n(420 pairs, 91 dropped)"]
    det_pct = [123 / 168 * 100, 16 / 91 * 100]
    fdel_pct = [45 / 168 * 100, 75 / 91 * 100]
    sx = [0, 1]
    ax.bar(sx, det_pct, width=0.64, color=C_POS, label="True Unsup. Removed")
    ax.bar(sx, fdel_pct, width=0.64, bottom=det_pct, color=C_NEG, label="Supported Falsely Dropped")
    ax.text(0, det_pct[0]/2, "123 Unsup.\nRemoved\n(73.2%)", ha="center", va="center", color="white", fontweight="bold", fontsize=8.7)
    ax.text(0, det_pct[0] + fdel_pct[0]/2, "45 False Drop\n(26.8%)", ha="center", va="center", color="white", fontweight="bold", fontsize=8.4)
    ax.text(1, det_pct[1]/2, "16 Unsup. (17.6%)", ha="center", va="center", color="white", fontweight="bold", fontsize=8.1)
    ax.text(1, det_pct[1] + fdel_pct[1]/2, "75 False Drops\n(82.4% of cuts!)\nG drops -7.1 pp", ha="center", va="center", color="white", fontweight="bold", fontsize=8.6)
    ax.set_xlim(-0.55, 1.55)
    ax.set_title("(c) What Gets Deleted by Evidence State", pad=10, fontsize=11.1)
    ax.set_xticks(sx, strata, fontsize=8.6)
    ax.set_ylabel("Share of Verifier-Deleted Claims (%)")
    ax.set_ylim(0, 108)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.17), fontsize=8.3, frameon=False, ncol=2)

    fig.suptitle("Figure 4 | Double-Edged Claim Verification: Selectivity vs. Random Drop and Evidence Sufficiency Split",
                 fontsize=13.8, fontweight="bold", x=0.04, y=0.98, ha="left")
    fig.subplots_adjust(wspace=0.28, top=0.83, bottom=0.22)
    save_both(fig, "fig4_verification_tradeoff")


# ==============================================================================
# FIGURE 5: Dual-Model Inter-Rater Agreement (Kappa) & Single vs Cross Reversal
# ==============================================================================
def plot_fig5():
    fig, axes = plt.subplots(1, 2, figsize=(13.8, 4.7))

    # Panel A
    ax = axes[0]
    dims = [
        "Strict Refusal\n(N=32 unans. outs)",
        "Valid Citation Pairs\n(N=368 cite pairs)",
        "Binary Claim Support\n(N=275, S vs. C/I)",
        "Answer Correctness\n(N=112, quad. wt.)",
        "Grounded Gold Facts\n(N=224 gold facts)",
        "3-Way Claim Labels\n(N=275, S / C / I)",
    ]
    raw_agree = [100.0, 94.84, 90.18, 84.82, 90.62, 88.36]
    kappas = [100.0, 78.92, 78.65, 78.61, 76.25, 75.77]
    ys = list(reversed(range(len(dims))))
    h = 0.35
    ax.grid(True, axis="x", alpha=0.25)
    ax.grid(False, axis="y")
    ax.axvline(60, color="#8C6D1F", linestyle="--", linewidth=1.2, label="kappa = 0.60 substantial")
    ax.barh([y + h/2 for y in ys], raw_agree, height=h, color="#8FB3D9", label="Raw Agreement (%)")
    ax.barh([y - h/2 for y in ys], kappas, height=h, color="#2F5F9A", label="Cohen's kappa (x100)")
    for y, r_val, k_val in zip(ys, raw_agree, kappas):
        ax.text(r_val + 1.0, y + h/2, f"{r_val:.1f}%", va="center", fontsize=8.3, color="#354358")
        ax.text(k_val + 1.0, y - h/2, f"k={k_val/100:.2f}", va="center", fontsize=8.3, fontweight="bold", color="#1F4E79")
    ax.set_yticks(ys, dims, fontsize=8.8)
    ax.set_xlim(0, 118)
    ax.set_xlabel("Agreement (%) / kappa x 100")
    ax.set_title("(a) Dual-Model Blind Agreement (GPT-6 vs. Gemini, N=144)", pad=10, fontsize=11.1)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.17), fontsize=8.3, frameon=False, ncol=3)

    # Panel B
    ax = axes[1]
    methods = [("bm25", "BM25 (Lexical)", C_BM25), ("dense", "Dense (Vector)", C_DENSE), ("rrf", "Hybrid RRF", C_RRF)]
    gx = [0, 1]
    w = 0.23
    shifts = [-w, 0, w]
    for (m, label, col), sh in zip(methods, shifts):
        s_a = float(by_cfg[("single", m, 8, 1000, "OFF")]["A"]) * 100
        c_a = float(by_cfg[("cross", m, 8, 1000, "OFF")]["A"]) * 100
        bars = ax.bar([x + sh for x in gx], [s_a, c_a], width=w - 0.02, color=col, label=label)
        for b, denom in zip(bars, [48, 6]):
            num = round(b.get_height() / 100 * denom)
            ax.text(b.get_x() + b.get_width()/2, b.get_height() + 1.6,
                    f"{b.get_height():.1f}%\n({num}/{denom})",
                    ha="center", va="bottom", fontsize=8.5, fontweight="bold", color=col)
    ax.set_xticks(gx, ["Single-Framework Main Study\n(Exact API Terms, N=48 Qs)", "Cross-Framework Study\n(Django + Flask Concepts, N=6 Qs)"], fontsize=9.2)
    ax.set_ylabel("Full Accuracy A (%) | k=8, 1,000 chars, OFF")
    ax.set_ylim(0, 116)
    ax.set_title("(b) Retriever Reversal Across Single vs. Cross Tasks", pad=10, fontsize=11.1)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.17), fontsize=8.5, frameon=False, ncol=3)

    fig.suptitle("Figure 5 | Dual-Model Blind Audit Reliability and Cross-Framework Retrieval Reversal",
                 fontsize=13.8, fontweight="bold", x=0.04, y=0.98, ha="left")
    fig.subplots_adjust(wspace=0.32, top=0.83, bottom=0.22)
    save_both(fig, "fig5_blind_agreement_cross")


if __name__ == "__main__":
    plot_fig1()
    plot_fig2()
    plot_fig3()
    plot_fig4()
    plot_fig5()
    print("ALL 5 ENGLISH FIGURES RENDERED SUCCESSFULLY!")
