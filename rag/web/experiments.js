"use strict";

const retrievalMetrics = {
  evidence_recall: ["Evidence recall", "Share of annotated evidence spans covered by the full retrieved passages."],
  all_evidence_hit: ["All evidence found", "Share of answerable questions with every annotated span retrieved."],
  median_ms: ["Median latency", "Median search time, including query embedding where used."],
  p95_ms: ["P95 latency", "95th percentile of search time, including query embedding where used."],
};

const checkingMetrics = {
  median_ms: ["Median latency", "Median time from retrieval through the answer, including any claim checks."],
  p95_ms: ["P95 latency", "95th percentile of end-to-end answer time, including any claim checks."],
  cited_evidence_recall: ["Citation recall", "Share of annotated evidence spans covered by the cited excerpts."],
  answerable_coverage: ["Answer coverage", "Share of answerable questions with at least one claim shown."],
  correct_refusal: ["Correct refusals", "Share of insufficient-evidence questions with no claim shown."],
  shown_claims: ["Claims shown", "Total claims in the displayed answers across all questions."],
  flagged_claims: ["Claims flagged", "Total claims withheld, including those with invalid citations."],
};

function experimentSelect(id, title, options) {
  const label = node("label", "", title);
  const select = node("select");
  select.id = id;
  select.setAttribute("aria-label", title);
  for (const [value, name] of Object.entries(options)) select.add(new Option(name, value));
  label.append(select);
  return label;
}

function experimentChart(parent, id, title, metrics) {
  const card = node("section", "panel experiment-chart");
  const header = node("div", "panel-heading");
  const labels = Object.fromEntries(Object.entries(metrics).map(([key, [name]]) => [key, name]));
  const picker = experimentSelect(id + "-metric", title + " metric", labels);
  const select = picker.querySelector("select");
  const note = node("p", "experiment-note");
  const bars = node("div", "experiment-bars");
  header.append(node("h2", "", title), picker);
  card.append(header, note, bars);
  parent.append(card);

  return (rows, acrossBatches) => {
    const key = select.value;
    const times = key.endsWith("_ms");
    const ratios = !times && !key.endsWith("_claims");
    // Preserve the visual scale when switching batches for the same study and manual.
    const max = ratios ? 1 : Math.max(1, ...acrossBatches.map((row) => row[key]));
    note.textContent = rows.length ? metrics[key][1] : "No results for this selection.";
    bars.replaceChildren();
    let previousGroup;
    for (const row of rows) {
      const value = row[key];
      const bar = node("div", "experiment-bar");
      const method = methodNames[row.method];
      const group = row.setting ? method + " k=" + row.top_k : method;
      if (group !== previousGroup) bar.classList.add("group-start");
      previousGroup = group;
      const track = node("span", "experiment-track");
      const fill = node("span");
      fill.style.width = (100 * value / max) + "%";
      track.append(fill);
      bar.append(node("span", "", group));
      if (row.setting) {
        bar.dataset.setting = row.setting;
        bar.append(node("span", "experiment-setting", row.setting === "checked" ? "On" : "Off"));
      } else {
        bar.append(node("span", "experiment-k", "k=" + row.top_k));
      }
      let formatted = value;
      if (value === null) formatted = "N/A";
      else if (ratios) formatted = (value * 100).toFixed(2) + "%";
      else if (times) formatted = row.setting ? (value / 1000).toFixed(2) + " s" : value.toFixed(2) + " ms";
      bar.append(track, node("span", "experiment-value", formatted));
      bars.append(bar);
    }
  };
}

function showExperiments(panel, batches) {
  const filters = node("div", "panel settings experiment-filters");
  const names = Object.fromEntries(batches.map(({id}) => [
    id, id.slice(0, 10) + " · " + id[11].toUpperCase() + id.slice(12).replaceAll("-", " "),
  ]));
  filters.append(
    experimentSelect("experiment-batch", "Batch", names),
    experimentSelect("experiment-study", "Study", {formal: "Formal", pilot: "Pilot"}),
    experimentSelect("experiment-scope", "Manual", {all: "All manuals", ...manualNames}),
  );
  const stats = node("p", "experiment-stats");
  stats.setAttribute("role", "status");
  const charts = node("div", "experiment-charts");
  const retrieval = experimentChart(charts, "retrieval", "Retrieval", retrievalMetrics);
  const checking = experimentChart(charts, "checking", "Evidence checking", checkingMetrics);
  const source = node("p", "experiment-source");
  panel.append(filters, stats, charts, source);

  function update() {
    const {studies} = batches.find(({id}) => id === $("experiment-batch").value);
    const study = $("experiment-study");
    for (const option of study.options) option.disabled = !studies[option.value];
    if (!studies[study.value]) study.value = Object.keys(studies)[0];
    const summary = studies[study.value];
    const matches = (row) => row.scope === $("experiment-scope").value;
    const runs = summary.retrieval.filter(matches);
    const pairs = summary.paired.filter(matches);
    const searches = runs.reduce((total, row) => total + row.n, 0);
    const drafts = pairs.filter((row) => row.setting === "unchecked").reduce((total, row) => total + row.n, 0);
    stats.textContent = runs.length
      ? `${runs[0].n} questions per setting · ${runs[0].answerable_n} answerable · ${searches} retrieval runs · ${drafts} paired drafts`
      : "No questions for this selection.";
    const summaries = batches.map((batch) => batch.studies[study.value]).filter(Boolean);
    retrieval(runs, summaries.flatMap((item) => item.retrieval.filter(matches)));
    checking(pairs, summaries.flatMap((item) => item.paired.filter(matches)));
    source.textContent = "Source · output/" + summary.source;
  }

  panel.addEventListener("change", update);
  update();
}

async function loadExperiments() {
  const panel = $("experiments-panel");
  if (panel.childElementCount) return;
  const heading = node("div", "page-title");
  heading.append(node("h1", "", "Experiment results."),
    node("p", "", "Explore archived single-manual questions. Each draft was evaluated with evidence checking off and on."));
  const status = node("p", "empty-copy", "Loading experiment batches…");
  status.setAttribute("role", "status");
  panel.append(heading, status);
  try {
    const response = await fetch("/api/experiments");
    if (!response.ok) throw new Error();
    const {batches} = await response.json();
    if (batches.length) {
      showExperiments(panel, batches);
      status.remove();
      return;
    }
    status.textContent = "No archived experiment summaries are available.";
  } catch {
    status.textContent = "Couldn’t load the experiment summaries.";
  }
  const retry = node("button", "text-button", "Retry");
  retry.type = "button";
  retry.addEventListener("click", () => {
    panel.replaceChildren();
    loadExperiments();
  });
  status.append(retry);
}
