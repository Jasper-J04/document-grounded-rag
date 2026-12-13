"use strict";

function inspectorButton(source, method) {
  const button = node("button", "text-button inspect-evidence", "Inspect context");
  button.type = "button";
  button.setAttribute("aria-haspopup", "dialog");
  button.addEventListener("click", () => inspectEvidence(source, method));
  return button;
}

function contextPane(id, title, passage, excerpt) {
  const pane = node("section", "context-pane");
  pane.id = id;
  const heading = node("div", "context-heading");
  const link = node("a", "", `L${passage.start_line}–${passage.end_line} ↗`);
  link.href = passage.source_url;
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  link.setAttribute("aria-label", `Open ${title} on GitHub, lines ${passage.start_line}–${passage.end_line}`);
  heading.append(node("h3", "", title), link);
  const text = node("pre", "context-lines");
  text.tabIndex = 0;
  text.setAttribute("role", "region");
  text.setAttribute("aria-label", title);
  passage.text.split("\n").forEach((line, i) => {
    const number = passage.start_line + i;
    const row = node("span", "inspector-line", line);
    row.dataset.line = number;
    if (excerpt) row.dataset.included = number >= excerpt.start_line && number <= excerpt.end_line;
    text.append(row);
  });
  pane.append(heading, text);
  return pane;
}

async function inspectEvidence(source, method) {
  const dialog = node("dialog");
  dialog.id = "evidence-inspector";
  dialog.setAttribute("aria-labelledby", "inspector-title");
  const header = node("div", "panel-heading");
  const title = node("h2", "", "Evidence Inspector");
  title.id = "inspector-title";
  const close = node("button", "text-button", "Close");
  close.type = "button";
  close.addEventListener("click", () => dialog.close());
  header.append(title, close);
  const meta = node("div", "inspector-meta");
  meta.append(
    node("span", "source-id", source.evidence_id),
    node("strong", "", `${manualNames[source.framework]} ${source.version} · ${source.section}`),
    node("p", "", `Rank ${source.rank} · ${scoreNames[method]} score ${source.score.toFixed(6)} · Passage ${source.id}`),
    node("code", "", source.path),
  );
  const status = node("p", "inspector-status", "Loading the original passage…");
  status.setAttribute("role", "status");
  const panes = node("div", "inspector-panes");
  panes.append(contextPane("model-excerpt", "Model excerpt", source));
  dialog.append(header, meta, status, panes);
  dialog.addEventListener("close", () => dialog.remove(), {once: true});
  document.body.append(dialog);
  dialog.showModal();

  try {
    const response = await fetch("/api/evidence/" + encodeURIComponent(source.id));
    if (!response.ok) throw new Error();
    const original = await response.json();
    const start = source.start_line - original.start_line;
    const count = source.end_line - source.start_line + 1;
    const lines = original.text.split("\n");
    if (original.id !== source.id || start < 0 || lines.slice(start, start + count).join("\n") !== source.text) {
      status.textContent = "The indexed passage no longer matches this excerpt. Run the question again.";
      return;
    }
    status.textContent = count === lines.length
      ? "The model excerpt includes the entire retrieved passage."
      : `${count} of ${lines.length} lines included · ${lines.length - count} omitted. Highlighted lines match the model excerpt.`;
    const pane = contextPane("retrieved-passage", "Retrieved passage", original, source);
    panes.append(pane);
    const text = pane.querySelector("pre");
    if (start) text.scrollTop = text.children[start - 1].offsetTop;
  } catch {
    status.textContent = "Couldn't load the original passage. Use the excerpt’s line link to view the source on GitHub.";
  }
}
