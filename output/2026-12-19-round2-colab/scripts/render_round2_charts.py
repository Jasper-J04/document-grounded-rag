"""Deterministically render Round 2 publication figures (PNG + vector SVG) from archived CSV data."""
import csv
import os
from pathlib import Path

BATCH_DIR = Path(__file__).resolve().parents[1]
import tempfile
os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "mplcache_round2"))
Path(os.environ["MPLCONFIGDIR"]).mkdir(parents=True, exist_ok=True)

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

ANALYSIS = BATCH_DIR / "data" / "metrics"
FIG_DIR = BATCH_DIR / "figures"
FIG_DIR.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.sans-serif": ["Hiragino Sans GB", "Arial Unicode MS", "STHeiti", "DejaVu Sans"],
    "axes.unicode_minus": False,
    "font.size": 10.2,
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
# FIGURE 1: 6-Stage Architecture & Three Stage-Wise Evidence Bottlenecks
# ==============================================================================
def plot_fig1():
    fig, ax = plt.subplots(figsize=(13.8, 5.1))
    ax.set_xlim(0, 13.8)
    ax.set_ylim(0, 5.1)
    ax.axis("off")

    ax.text(0.2, 4.76, "图 1｜本地文档问答与逐条证据核验六阶段流程及三处证据损耗点",
            fontsize=15, fontweight="bold", color="#14233B")
    ax.text(0.2, 4.38, "固定双框架手册快照（1,350 切片） · 本地 Qwen3-4B Q4_K_M 与 Nomic Embed v1.5 · 全量 1,186 对真实配对与双模型独立盲审",
            fontsize=10, color="#526175")

    stages = [
        ("1. 固定语料快照", "Django 5.2.19\nFlask 3.1.3\n47 篇 / 1,350 切片", "#EBF2FA", "#2F5F9A"),
        ("2. 三路候选检索", "BM25 / Dense / RRF\nTop-k: 3, 5, 8\n保留文件路径与行号", "#EBF2FA", "#2F5F9A"),
        ("3. 窗口滑动摘录", "每段 650 vs 1,000 字\n按问题词重选行窗口\n禁止输入静默截断", "#FFF4E8", "#C36228"),
        ("4. 带引草稿生成", "Qwen3-4B (温度 0)\n1-4 条独立可查陈述\n自动拦截无效引文号", "#E8F6F3", "#177D72"),
        ("5. 逐条语义核验", "OFF: 仅校验编号\nON: 逐条判 S / C / I\n删除冲突与无据陈述", "#FCECEB", "#C3423F"),
        ("6. 双模型独立盲审", "GPT-6 审全量 2,372 份\nGemini 复审 144 份\n隐藏条件与重编引文", "#F2EEF9", "#5B3E96"),
    ]

    xs = [0.2 + i * 2.27 for i in range(6)]
    w, h, y0 = 2.00, 1.56, 2.40
    for i, ((title, body, bg, border), x) in enumerate(zip(stages, xs)):
        box = FancyBboxPatch((x, y0), w, h, boxstyle="round,pad=0.06,rounding_size=0.12",
                             facecolor=bg, edgecolor=border, linewidth=1.6)
        ax.add_patch(box)
        ax.text(x + w / 2, y0 + h - 0.28, title, ha="center", va="center",
                fontsize=10.5, fontweight="bold", color=border)
        ax.text(x + w / 2, y0 + 0.58, body, ha="center", va="center",
                fontsize=9.0, color="#202124", linespacing=1.36)
        if i < 5:
            arr = FancyArrowPatch((x + w + 0.04, y0 + h / 2), (xs[i + 1] - 0.04, y0 + h / 2),
                                  arrowstyle="-|>,head_length=6,head_width=4",
                                  color="#607085", linewidth=1.5)
            ax.add_patch(arr)

    callouts = [
        (0.20, 4.22, "损耗点 A：检索排序遗漏（RQ1）",
         "• 单框架术语题：BM25@8 命中 62/69 (89.9%)\n  高于纯向量 Dense 的 49/69 (71.0%)\n• 跨框架题：Dense/RRF@8 命中 14/15 (93.3%)\n  反超词法 BM25 的 10/15 (66.7%)",
         "#F4F8FD", "#2F5F9A"),
        (4.78, 4.22, "损耗点 B：短摘录行截断瓶颈（RQ2）",
         "• 650 字符窗口将 BM25@8 的可见证据\n  从 62/69 腰斩至 33/69 (47.8%)\n• 扩至 1,000 字符后恢复至 56/69 (81.2%)\n  真实重生成完全正确率显著提升 +9.9 pp",
         "#FFF8F1", "#C36228"),
        (9.36, 4.22, "损耗点 C：核验精度与完整性取舍（RQ3/4）",
         "• 语义核验挑错优于等量随机删除 (+35.1 条)\n  使引用精度 P 提升 +2.5 pp、拒答升至 49.1%\n• 但误删 8.8% 原本有据陈述，无法补回证据\n  导致有据事实覆盖 G 显著下降 -5.1 pp",
         "#FDF3F2", "#C3423F"),
    ]
    for cx, cw, ctitle, cbody, cbg, ccol in callouts:
        cbox = FancyBboxPatch((cx, 0.22), cw, 1.85, boxstyle="round,pad=0.06,rounding_size=0.10",
                              facecolor=cbg, edgecolor=ccol, linewidth=1.2, linestyle="--")
        ax.add_patch(cbox)
        ax.text(cx + 0.14, 1.80, ctitle, ha="left", va="center", fontsize=9.8, fontweight="bold", color=ccol)
        ax.text(cx + 0.14, 0.92, cbody, ha="left", va="center", fontsize=8.6, color="#202124", linespacing=1.42)

    save_both(fig, "fig1_architecture_funnel")

# ==============================================================================
# FIGURE 2: Retrieval vs Visibility, k x Budget Interaction, & Visibility Gain
# ==============================================================================
def plot_fig2():
    fig, axes = plt.subplots(1, 3, figsize=(14.6, 5.0))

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
    ax.plot([], [], linestyle=":", color="#444", label="完整切片命中")
    ax.plot([], [], linestyle="--", color="#444", label="650字摘录可见")
    ax.plot([], [], linestyle="-", linewidth=2.4, color="#444", label="1000字摘录可见")
    ax.set_title("(a) 检索命中 vs. 摘录可见覆盖率", pad=10, fontsize=11.4)
    ax.set_xlabel("检索保留片段数 Top-k")
    ax.set_ylabel("金标准证据覆盖率 (%) · 分母 69 段")
    ax.set_xticks(ks)
    ax.set_ylim(18, 96)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.17), fontsize=8.3, frameon=False, ncol=3)

    # Panel B
    ax = axes[1]
    for m, label, col in [("bm25", "BM25", C_BM25), ("rrf", "RRF", C_RRF), ("dense", "Dense", C_DENSE)]:
        a650 = [float(by_cfg[("single", m, k, 650, "OFF")]["A"]) * 100 for k in ks]
        a1000 = [float(by_cfg[("single", m, k, 1000, "OFF")]["A"]) * 100 for k in ks]
        ax.plot(ks, a650, linestyle="--", marker="o", markersize=5.5, linewidth=1.8, color=col, alpha=0.82, label=f"{label}·650字")
        ax.plot(ks, a1000, linestyle="-", marker="s", markersize=6.2, linewidth=2.4, color=col, label=f"{label}·1000字")
    ax.annotate("BM25 5×1000 (64.6%)\n高于 8×650 (58.3%)\n且提示词少 12%",
                xy=(5, 64.6), xytext=(3.15, 74.0),
                arrowprops=dict(arrowstyle="->", color=C_BM25, lw=1.2),
                fontsize=8.3, color=C_BM25, fontweight="bold",
                bbox=dict(boxstyle="round,pad=0.28", facecolor="#F0F6FC", edgecolor=C_BM25, lw=0.9))
    ax.set_title("(b) k × 预算对完全正确率 A 的影响 (OFF)", pad=10, fontsize=11.4)
    ax.set_xlabel("检索保留片段数 Top-k")
    ax.set_ylabel("完全正确率 A (%) · 单框架 48 题")
    ax.set_xticks(ks)
    ax.set_ylim(33, 86)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.17), fontsize=8.3, frameon=False, ncol=3)

    # Panel C
    ax = axes[2]
    cats = ["新补齐证据\n(缺→齐·138组)", "一直齐全\n(齐→齐·138组)", "仍缺证据\n(缺→缺·149组)"]
    v_650 = [56.5, 82.6, 20.1]
    v_1000 = [81.9, 87.0, 20.8]
    xpos = [0, 1, 2]
    w = 0.37
    b1 = ax.bar([p - w/2 - 0.015 for p in xpos], v_650, width=w, color=C_OFF, label="650 字符预算 (OFF)")
    b2 = ax.bar([p + w/2 + 0.015 for p in xpos], v_1000, width=w, color=C_ON, label="1,000 字符预算 (OFF)")
    for bar in b1:
        ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 1.5, f"{bar.get_height():.1f}%",
                ha="center", va="bottom", fontsize=8.0, color="#354358")
    for bar, diff in zip(b2, ["+25.4", "+4.3", "+0.7"]):
        ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 2.0, f"{bar.get_height():.1f}%\n({diff})",
                ha="center", va="bottom", fontsize=7.9, fontweight="bold", color=C_ON)
    ax.set_title("(c) 扩窗后按证据是否补齐分组的正确率", pad=10, fontsize=11.4)
    ax.set_xticks(xpos, cats, fontsize=8.8)
    ax.set_ylabel("完全正确率 A (%) · 配对题×方法×k")
    ax.set_ylim(0, 104)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.17), fontsize=8.5, frameon=False, ncol=2)

    fig.suptitle("图 2｜检索方法、片段数 k 与单段摘录长度对证据可见性及答案正确率的联合影响",
                 fontsize=14.5, fontweight="bold", x=0.04, y=0.98, ha="left")
    fig.subplots_adjust(wspace=0.28, top=0.83, bottom=0.22)
    save_both(fig, "fig2_retrieval_visibility")

# ==============================================================================
# FIGURE 3: Forest Plot of 15 Pre-Specified Primary Comparisons (95% CI + Holm)
# ==============================================================================
def plot_fig3():
    fig, axes = plt.subplots(1, 3, figsize=(14.4, 4.7), sharey=True)
    contrasts = ["RRF - BM25", "RRF - Dense", "k=8 - k=3", "1000 - 650", "ON - OFF"]
    c_labels = [
        "融合 vs 词法\n(RRF - BM25)",
        "融合 vs 向量\n(RRF - Dense)",
        "多取片段\n(k=8 - k=3)",
        "扩长摘录窗口\n(1000 - 650字)",
        "开启语义核验\n(ON - OFF)",
    ]
    metrics_info = [
        ("A", "完全正确率差值 ΔA (百分点 pp)"),
        ("P", "引用精度差值 ΔP (百分点 pp)"),
        ("G", "有据事实覆盖差值 ΔG (百分点 pp)"),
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
                    fontsize=8.3, fontweight="bold" if star else "normal", color=col,
                    bbox=dict(boxstyle="round,pad=0.12", facecolor="white", edgecolor="none", alpha=0.82))
        ax.set_title(m_title, pad=10, fontsize=11.3)
        ax.set_xlabel("配对百分点变化 (pp)")
        ax.set_xlim(-14, 24)
        ax.set_ylim(-0.55, len(contrasts) - 0.15)

    axes[0].set_yticks(ys, c_labels, fontsize=9.8)
    fig.suptitle("图 3｜15 项预先指定主比较的配对效应量与 95% 分层 Bootstrap 置信区间",
                 fontsize=14.5, fontweight="bold", x=0.04, y=0.99, ha="left")
    fig.text(0.04, 0.90, "单位：单框架 48 道可回答题（按题平均平衡因素，10,000 次分层重采样，种子 5704） · * 表示双侧置换检验经 15 项 Holm 校正后 p < 0.05，** 表示 p < 0.01",
             fontsize=9.5, color="#526175")
    fig.subplots_adjust(wspace=0.12, top=0.80)
    save_both(fig, "fig3_primary_forest")

# ==============================================================================
# FIGURE 4: Verification Trade-Off, Counterfactual Random Deletion, & RQ4
# ==============================================================================
def plot_fig4():
    fig, axes = plt.subplots(1, 3, figsize=(14.8, 5.0))

    # Panel A
    ax = axes[0]
    m_names = ["完全正确 A\n(48 可答题)", "引用精度 P\n(合并引文对)", "事实覆盖 G\n(48 可答题)", "严格拒答率\n(12 不可答题)"]
    ans_off = [r for r in summary_rows if r["scope"] == "single" and r["verify"] == "OFF"]
    ans_on  = [r for r in summary_rows if r["scope"] == "single" and r["verify"] == "ON"]
    p_off = sum(int(r["valid_cites"]) for r in ans_off) / sum(int(r["total_cites"]) for r in ans_off) * 100
    p_on  = sum(int(r["valid_cites"]) for r in ans_on) / sum(int(r["total_cites"]) for r in ans_on) * 100
    off_vals = [56.84, p_off, 65.99, 45.37]
    on_vals  = [52.32, p_on,  61.06, 49.07]

    xpos = list(range(4))
    w = 0.36
    b1 = ax.bar([p - w/2 for p in xpos], off_vals, width=w, color=C_OFF, label="核验关 (OFF · 仅查编号)")
    b2 = ax.bar([p + w/2 for p in xpos], on_vals,  width=w, color=C_ON,  label="核验开 (ON · 逐条语义核验)")
    for b in b1:
        ax.text(b.get_x() + b.get_width()/2, b.get_height() + 1.2, f"{b.get_height():.1f}%",
                ha="center", va="bottom", fontsize=8.2, color="#354358")
    for b, o in zip(b2, off_vals):
        d = b.get_height() - o
        col = C_POS if d > 0 else C_NEG
        ax.text(b.get_x() + b.get_width()/2, b.get_height() + 1.2, f"{b.get_height():.1f}%\n({d:+.1f})",
                ha="center", va="bottom", fontsize=8.1, fontweight="bold", color=col)
    ax.set_title("(a) 核验开关前后的精度-完整性权衡", pad=10, fontsize=11.3)
    ax.set_xticks(xpos, m_names, fontsize=8.7)
    ax.set_ylabel("百分比 (%) · 单框架 1,078 对")
    ax.set_ylim(0, 112)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.17), fontsize=8.4, frameon=False, ncol=2)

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
    b_labels = ["删前原始草稿\n(OFF · 241对)", "等量随机删除\n(反事实期望)", "语义核验保留\n(ON 实际结果)"]
    s_vals = [s_orig, s_rand, s_act]
    u_vals = [u_orig, u_rand, u_act]
    ax.bar(bars_x, s_vals, width=0.58, color=C_POS, label="保留有据陈述 (S)")
    ax.bar(bars_x, u_vals, width=0.58, bottom=s_vals, color="#E8998D", label="残留无据陈述 (C/I)")
    for x, sv, uv in zip(bars_x, s_vals, u_vals):
        ax.text(x, sv / 2, f"有据\n{sv:.1f}条", ha="center", va="center", color="white", fontweight="bold", fontsize=8.8)
        ax.text(x, sv + uv / 2, f"无据\n{uv:.1f}条", ha="center", va="center", color="#5A1A18", fontweight="bold", fontsize=8.6)
    ax.annotate(f"比等量随机删除多留\n+{s_act - s_rand:.1f} 条有据陈述",
                xy=(2, s_act + 10), xytext=(0.92, 540),
                arrowprops=dict(arrowstyle="->", color=C_POS, lw=1.4),
                fontsize=8.6, fontweight="bold", color=C_POS,
                bbox=dict(boxstyle="round,pad=0.28", facecolor="#E8F6F3", edgecolor=C_POS, lw=0.9))
    ax.set_title("(b) 语义核验 vs. 等量随机删除 (241 选择对)", pad=10, fontsize=11.3)
    ax.set_xticks(bars_x, b_labels, fontsize=8.8)
    ax.set_ylabel("累计陈述条数 (0 < m < n 子集)")
    ax.set_ylim(0, 710)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.17), fontsize=8.4, frameon=False, ncol=2)

    # Panel C
    ax = axes[2]
    strata = ["摘录证据不齐全\n(442 对 · 共删 168 条)", "摘录证据已齐全\n(420 对 · 共删 91 条)"]
    det_pct = [123 / 168 * 100, 16 / 91 * 100]
    fdel_pct = [45 / 168 * 100, 75 / 91 * 100]
    sx = [0, 1]
    ax.bar(sx, det_pct, width=0.64, color=C_POS, label="准确删掉无据陈述")
    ax.bar(sx, fdel_pct, width=0.64, bottom=det_pct, color=C_NEG, label="误删原本有据陈述")
    ax.text(0, det_pct[0]/2, "删错 123 条\n(73.2%)", ha="center", va="center", color="white", fontweight="bold", fontsize=8.8)
    ax.text(0, det_pct[0] + fdel_pct[0]/2, "误删 45 条\n(26.8%)", ha="center", va="center", color="white", fontweight="bold", fontsize=8.5)
    ax.text(1, det_pct[1]/2, "删错 16 条\n(17.6%)", ha="center", va="center", color="white", fontweight="bold", fontsize=8.2)
    ax.text(1, det_pct[1] + fdel_pct[1]/2, "误删 75 条\n(82.4%)\nG 降 7.1 pp", ha="center", va="center", color="white", fontweight="bold", fontsize=8.6)
    ax.set_xlim(-0.55, 1.55)
    ax.set_title("(c) 证据不齐 vs. 已齐时被删陈述的构成", pad=10, fontsize=11.3)
    ax.set_xticks(sx, strata, fontsize=8.9)
    ax.set_ylabel("核验被删陈述的构成比例 (%)")
    ax.set_ylim(0, 108)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.17), fontsize=8.4, frameon=False, ncol=2)

    fig.suptitle("图 4｜逐条语义核验的双刃剑效应：错误识别选择性、反事实对照与证据充分性分层",
                 fontsize=14.5, fontweight="bold", x=0.04, y=0.98, ha="left")
    fig.subplots_adjust(wspace=0.28, top=0.83, bottom=0.22)
    save_both(fig, "fig4_verification_tradeoff")

# ==============================================================================
# FIGURE 5: Dual-Model Inter-Rater Agreement (Kappa) & Single vs Cross Reversal
# ==============================================================================
def plot_fig5():
    fig, axes = plt.subplots(1, 2, figsize=(13.6, 4.7))

    # Panel A
    ax = axes[0]
    dims = [
        "严格拒答判定\n(N=32 不可答题)",
        "有效陈述-引文对\n(N=368 引文对)",
        "陈述有据二分类\n(N=275 条 · S vs C/I)",
        "答案正确性评分\n(N=112 · 二次加权)",
        "有据参考事实\n(N=224 项金标准)",
        "陈述三分类标签\n(N=275 条 · S/C/I)",
    ]
    raw_agree = [100.0, 94.84, 90.18, 84.82, 90.62, 88.36]
    kappas = [100.0, 78.92, 78.65, 78.61, 76.25, 75.77]
    ys = list(reversed(range(len(dims))))
    h = 0.35
    ax.grid(True, axis="x", alpha=0.25)
    ax.grid(False, axis="y")
    ax.axvline(60, color="#8C6D1F", linestyle="--", linewidth=1.2, label="κ = 0.60 高度一致门槛")
    ax.barh([y + h/2 for y in ys], raw_agree, height=h, color="#8FB3D9", label="原始一致率 (%)")
    ax.barh([y - h/2 for y in ys], kappas, height=h, color="#2F5F9A", label="Cohen's κ (×100)")
    for y, r_val, k_val in zip(ys, raw_agree, kappas):
        ax.text(r_val + 1.0, y + h/2, f"{r_val:.1f}%", va="center", fontsize=8.4, color="#354358")
        ax.text(k_val + 1.0, y - h/2, f"κ={k_val/100:.2f}", va="center", fontsize=8.4, fontweight="bold", color="#1F4E79")
    ax.set_yticks(ys, dims, fontsize=9.0)
    ax.set_xlim(0, 118)
    ax.set_xlabel("一致率 (%) / κ × 100")
    ax.set_title("(a) 双模型独立盲审一致性（GPT-6 vs. Gemini · 144 份交集）", pad=10, fontsize=11.4)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.17), fontsize=8.4, frameon=False, ncol=3)

    # Panel B
    ax = axes[1]
    methods = [("bm25", "BM25 (词法)", C_BM25), ("dense", "Dense (向量)", C_DENSE), ("rrf", "Hybrid RRF (融合)", C_RRF)]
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
                    ha="center", va="bottom", fontsize=8.6, fontweight="bold", color=col)
    ax.set_xticks(gx, ["单框架主实验\n(精确术语密集 · 分母 48 题)", "跨框架交叉实验\n(双框架语义对齐 · 分母 6 题)"], fontsize=9.6)
    ax.set_ylabel("完全正确率 A (%) · k=8, 1,000 字符, OFF")
    ax.set_ylim(0, 116)
    ax.set_title("(b) 单框架与跨框架下的检索方法优势反转", pad=10, fontsize=11.4)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.17), fontsize=8.6, frameon=False, ncol=3)

    fig.suptitle("图 5｜双模型盲审信度校验与单/跨框架检索表现对比",
                 fontsize=14.5, fontweight="bold", x=0.04, y=0.98, ha="left")
    fig.subplots_adjust(wspace=0.30, top=0.83, bottom=0.22)
    save_both(fig, "fig5_blind_agreement_cross")

if __name__ == "__main__":
    plot_fig1()
    plot_fig2()
    plot_fig3()
    plot_fig4()
    plot_fig5()
    print("ALL 5 REFINED FIGURES RENDERED SUCCESSFULLY!")
