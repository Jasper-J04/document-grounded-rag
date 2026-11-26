"""Render the saved experiment tables as publication-ready PNG figures."""

from datetime import datetime
import csv
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


OUTPUT = Path(__file__).resolve().parents[1]
FIGURES = OUTPUT / "figures"
METHODS = {"bm25": ("BM25", "#2F5F9A"), "dense": ("Dense", "#C36228"), "rrf": ("Hybrid RRF", "#177D72")}
UNCHECKED = "#A5BED6"
CHECKED = "#2F5F9A"

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 10, "axes.spines.right": False,
    "axes.spines.top": False, "axes.titleweight": "semibold", "axes.labelcolor": "#354358",
    "text.color": "#14233B", "axes.axisbelow": True,
    "axes.grid": True, "grid.alpha": .22, "grid.linewidth": .6, "axes.grid.axis": "y",
    "figure.facecolor": "white", "savefig.facecolor": "white",
})


def finish(fig, filename, title, caption):
    fig.suptitle(title, fontsize=17, fontweight="bold", x=.045, y=.96, ha="left")
    fig.text(.045, .88, caption, fontsize=10.5, color="#526175")
    fig.subplots_adjust(left=.065, bottom=.19, right=.98, top=.78, wspace=.31)
    fig.savefig(FIGURES / filename, dpi=180, bbox_inches="tight", pad_inches=.22)
    plt.close(fig)


def retrieval_figure(rows):
    fig, panels = plt.subplots(1, 3, figsize=(13.3, 4.1))
    for panel, (field, title, unit, scale) in zip(panels, (
        ("retrieval_recall", "Full retrieved passages", "Gold span coverage (%)", 100),
        ("context_recall", "Excerpts sent to the model", "Gold span coverage (%)", 100),
        ("p50_ms", "Median retrieval time", "Milliseconds · log scale", 1),
    )):
        for method, (label, color) in METHODS.items():
            group = [row for row in rows if row["method"] == method]
            panel.plot([row["top_k"] for row in group], [row[field] * scale for row in group],
                       label=label, marker="o", markersize=5.5, linewidth=2.25, color=color)
        panel.set_title(title, pad=10)
        panel.set(xlabel="Retained passages (Top-k)", ylabel=unit, xticks=[3, 5, 8])
        if scale == 100:
            panel.set_ylim(0, 100)
        else:
            panel.set_yscale("log")
    fig.legend(*panels[0].get_legend_handles_labels(), loc="lower center", ncol=3, frameon=False)
    finish(fig, "retrieval.png", "Retrieval quality and context retention",
           "60 questions per setting · 69 marked evidence spans across 48 answerable questions")


def paired_bars(rows, panels):
    settings = list(dict.fromkeys((row["method"], row["top_k"]) for row in rows))
    all_rows = {(row["method"], row["top_k"], row["view"]): row for row in rows}
    for panel, (title, axis, value) in panels:
        panel.set_title(title, pad=10)
        positions = list(range(len(settings)))
        for view, shift, color, label in (("unchecked", -.19, UNCHECKED, "Check off"),
                                           ("checked", .19, CHECKED, "Check on")):
            values = [value(all_rows[(*setting, view)]) for setting in settings]
            panel.bar([position + shift for position in positions], values, .36, color=color, label=label)
        panel.set_ylabel(axis)
        labels = [f"{METHODS[method][0].removeprefix('Hybrid ')}\nk={k}" for method, k in settings]
        panel.set_xticks(positions, labels)


def qa_figure(rows):
    fig, panels = plt.subplots(1, 3, figsize=(13.3, 4.5))
    paired_bars(rows, zip(panels, (
        ("Answerable questions with a claim", "Coverage (%)", lambda r: r["answerable_show_n"] / r["answerable_n"] * 100),
        ("Insufficient questions without a claim", "Strict abstention (%)", lambda r: r["insufficient_no_claim_n"] / r["insufficient_n"] * 100),
        ("Answer-ready latency", "Median seconds", lambda r: r["e2e_p50_ms"] / 1000),
    )))
    for panel in panels[:2]:
        panel.set_ylim(0, 105)
    fig.legend(*panels[0].get_legend_handles_labels(), loc="lower center", ncol=2, frameon=False)
    finish(fig, "checking.png", "The cost and coverage of evidence checking",
           "60 questions per configuration · both conditions use one draft and the same passages")


def review_figure(rows):
    fig, panels = plt.subplots(1, 3, figsize=(13.3, 4.5))
    paired_bars(rows, zip(panels, (
        ("Complete and correct answers", "Reviewed responses (%)", lambda r: r["accuracy"] * 100),
        ("Claims with full evidence support", "Displayed claims (%)", lambda r: r["supported_claim_rate"] * 100),
        ("Citations that contribute evidence", "Claim–citation pairs (%)", lambda r: r["citation_precision"] * 100),
    )))
    for panel in panels:
        panel.set_ylim(0, 105)
    fig.legend(*panels[0].get_legend_handles_labels(), loc="lower center", ncol=2, frameon=False)
    finish(fig, "source-review.png", "Correctness and citation quality on the source review",
           "24 stratified questions per configuration · single Codex review of the original excerpts")


def nine_settings_figure(rows):
    values = {(row["method"], row["top_k"], row["view"]): row for row in rows}
    fig, panels = plt.subplots(1, 3, figsize=(12.6, 4.4))
    top_k = (3, 5, 8)
    tables = (
        ("Correct · check off", "accuracy", "unchecked"),
        ("Correct · check on", "accuracy", "checked"),
        ("Fully supported · check on", "supported_claim_rate", "checked"),
    )
    for panel, (title, field, view) in zip(panels, tables):
        matrix = [[values[method, k, view][field] for k in top_k] for method in METHODS]
        panel.grid(False)
        panel.imshow([[number if number is not None else float("nan") for number in row] for row in matrix],
                     vmin=0, vmax=1, cmap="Blues")
        panel.set_title(title, pad=10)
        panel.set_xticks(range(3), [f"k={k}" for k in top_k])
        panel.set_yticks(range(3), [label for label, _ in METHODS.values()])
        for y, row in enumerate(matrix):
            for x, number in enumerate(row):
                panel.text(x, y, "—" if number is None else f"{number:.0%}",
                           ha="center", va="center", color="white" if (number or 0) > .62 else "#14233B")
    finish(fig, "all-nine.png", "All three retrieval methods in the same QA sample",
           "12 stratified questions per setting · accuracy is per question and support is per shown claim")


def resources_figure(rows):
    fig, panels = plt.subplots(1, 2, figsize=(12, 4.0))
    start = datetime.fromisoformat(rows[0]["utc"])
    hours = [(datetime.fromisoformat(row["utc"]) - start).total_seconds() / 3600 for row in rows]
    memory, cases = panels
    memory.plot(hours, [int(row["generator_rss_kib"]) / 1024**2 for row in rows], color=CHECKED, label="Qwen RSS")
    memory.plot(hours, [int(row["cgroup_bytes"]) / 1024**3 for row in rows], color="#C36228", label="cgroup charge")
    memory.set(title="Memory during execution", ylabel="GiB", xlabel="Hours since sampling began")
    memory.legend(loc="best", frameon=False)
    for group, color in zip(("formal", "pilot", "supplement"), (CHECKED, "#C36228", "#177D72")):
        cases.plot(hours, [int(row[f"{group}_completed"]) for row in rows], label=group.title(), color=color)
    cases.set(title="Completed QA pairs", ylabel="Atomic checkpoints", xlabel="Hours since sampling began")
    cases.legend(loc="best", frameon=False)
    finish(fig, "resources.png", "Cloud execution profile", "One CPU-only machine · 30-second samples")


def main():
    figures = OUTPUT / "figures"
    figures.mkdir(exist_ok=True)
    overview = json.loads((OUTPUT / "metrics" / "overview.json").read_text())
    retrieval_figure(overview["formal_retrieval"])
    qa_figure(overview["formal_qa"])
    review = json.loads((OUTPUT / "review" / "review-configs.json").read_text())
    review_figure([row for row in review if row["cohort"] == "formal24"])
    nine_settings_figure([row for row in review if row["cohort"] == "all_nine_12"])
    with (OUTPUT / "logs" / "resources.csv").open(newline="") as source:
        resources_figure(list(csv.DictReader(source)))


if __name__ == "__main__":
    main()
