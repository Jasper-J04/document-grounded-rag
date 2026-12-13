"use strict";

function renderAnswerDiff(target, draft, result, prefix, baseline = null) {
  target.replaceChildren();
  target.hidden = !draft;
  if (!draft) return;

  const sources = new Set(result.evidence.map((source) => source.evidence_id));
  const checkable = (claim) => claim.evidence_ids.length && claim.evidence_ids.every((id) => sources.has(id));
  const checked = result.verify && draft.claims.some(checkable);
  const before = baseline || draft;
  const kept = result.claims.length;
  const existing = new Set(baseline?.issues.map((issue) => issue.claim_id));
  const flagged = result.issues.filter((issue) => !existing.has(issue.claim_id)).length;
  const details = node("details", "answer-diff");
  const summary = node("summary");
  let counts = `${draft.claims.length} drafted → ${kept} kept`;
  if (baseline) counts = `Run A ${baseline.claims.length} → Run B ${kept}`;
  if (!result.verify) counts = `Checking off · ${kept} shown`;
  else if (!checked) counts = "Checking skipped";
  if (flagged) counts += ` · ${flagged} ${baseline ? "newly flagged" : "flagged"}`;
  if (existing.size) counts += ` · ${existing.size} already flagged`;
  if (!draft.claims.length) counts = "No claims to check";
  summary.append(node("strong", "", "Answer Diff"), node("span", result.issues.length ? "diff-alert" : "", counts));
  details.append(summary);

  const headings = node("div", "diff-headings");
  headings.append(
    node("span", "", baseline ? "Run A · Unchecked" : "Generated draft"),
    node("span", "", (baseline ? "Run B · " : "") + (checked ? "After checking" : "After citation validation")),
  );
  const rows = node("dl");
  const verdicts = new Map([...result.claims, ...result.issues].map((claim) => [claim.claim_id, claim]));
  const labels = {
    supported: "Kept · Supported", conflicting: "Flagged · Conflicting",
    insufficient_evidence: "Flagged · Insufficient evidence", unverified: "Shown · Unverified",
  };
  // Pipeline.present assigns IDs in draft order, then separates shown and flagged claims.
  for (const [index, claim] of draft.claims.entries()) {
    const id = `C${index + 1}`;
    const verdict = verdicts.get(id);
    const row = node("div", "diff-row");
    row.dataset.status = verdict.status;
    const original = node("dt");
    original.append(node("span", "diff-id", id), claim.text);
    for (const ref of new Set(claim.evidence_ids)) {
      original.append(sources.has(ref) ? evidenceButton(ref, prefix) : node("span", "diff-invalid", `[${ref}] Invalid citation`));
    }
    if (!claim.evidence_ids.length) original.append(node("span", "diff-invalid", "No citation"));
    if (existing.has(id)) original.append(node("p", "diff-alert", "Already flagged in Run A"));
    const outcome = node("dd");
    outcome.append(node("strong", "diff-verdict", labels[verdict.status]));
    if (verdict.reason) outcome.append(node("p", "diff-reason", verdict.reason));
    row.append(original, outcome);
    rows.append(row);
  }
  if (before.missing_information || result.missing_information) {
    const row = node("div", "diff-row");
    const original = node("dt");
    original.append(node("strong", "", "Missing information"), node("p", "", before.missing_information || "None"));
    const unchanged = before.missing_information === result.missing_information;
    row.append(original, node("dd", "", unchanged ? "Unchanged" : result.missing_information || "None"));
    rows.append(row);
  }
  details.append(headings, rows);
  target.append(details);
}
