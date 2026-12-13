"use strict";

const $ = (id) => document.getElementById(id);
const tabs = ["ask", "compare", "experiments", "debug"];
const stages = {request: "Request", embedding: "Embedding", retrieval: "Retrieval", generation: "Generation", verification: "Verification"};
const methodNames = {bm25: "BM25", dense: "Dense", rrf: "Hybrid RRF"};
const scoreNames = {bm25: "BM25", dense: "Cosine", rrf: "RRF"};
const manualNames = {django: "Django", flask: "Flask"};
const state = {events: [], selected: -1, follow: true, busy: false};

function node(tag, className, text) {
  const item = document.createElement(tag);
  if (className) item.className = className;
  if (text !== undefined) item.textContent = text;
  return item;
}

function selectTab(name, focus = false) {
  for (const tab of tabs) {
    const current = tab === name;
    $(tab + "-tab").setAttribute("aria-selected", String(current));
    $(tab + "-tab").tabIndex = current ? 0 : -1;
    $(tab + "-panel").hidden = !current;
  }
  if (focus) $(name + "-tab").focus();
  if (name === "experiments") loadExperiments();
}

for (const [index, tab] of tabs.entries()) {
  $(tab + "-tab").addEventListener("click", () => selectTab(tab));
  $(tab + "-tab").addEventListener("keydown", (event) => {
    if (["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) {
      event.preventDefault();
      const next = event.key === "Home" ? 0 : event.key === "End" ? tabs.length - 1
        : (index + (event.key === "ArrowRight" ? 1 : -1) + tabs.length) % tabs.length;
      selectTab(tabs[next], true);
    }
  });
}

function setAnswerState(text, status) {
  $("answer-panel").hidden = false;
  $("answer-state").textContent = text;
  $("answer-state").dataset.state = status;
}

function evidenceButton(id, prefix) {
  const button = node("button", "citation", "[" + id + "]");
  button.type = "button";
  button.setAttribute("aria-label", "Show evidence " + id);
  button.addEventListener("click", () => {
    const item = $(prefix + id);
    if (!item) return;
    const group = item.closest(".compare-evidence");
    if (group) group.open = true;
    item.open = true;
    item.scrollIntoView({block: "nearest", behavior: "smooth"});
    item.querySelector("summary").focus({preventScroll: true});
  });
  return button;
}

function renderPassages(target, sources, method, prefix) {
  target.replaceChildren();
  if (!sources.length) {
    target.append(node("p", "empty-copy", "No passages for this request."));
    return;
  }
  for (const source of sources) {
    const item = node("details", "source");
    item.id = prefix + source.evidence_id;
    const summary = node("summary");
    const path = source.path.split("/docs/").at(-1);
    summary.append(
      node("span", "source-id", source.evidence_id),
      node("span", "source-title", source.section),
      node("span", "source-meta", `${manualNames[source.framework]} ${source.version} · ${path} · L${source.start_line}–${source.end_line}`),
      node("span", "source-meta source-score", `Rank ${source.rank} · ${scoreNames[method] || "Ranker"} score ${source.score.toFixed(6)}`),
    );
    const excerpt = node("pre", "excerpt", source.text);
    excerpt.tabIndex = 0;
    const link = node("a", "source-link", "Open " + path);
    link.href = source.source_url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    item.append(summary, excerpt, inspectorButton(source, method), link);
    if (source.retrieved_start_line !== undefined) {
      item.append(node("p", "source-meta", `Full retrieved span L${source.retrieved_start_line}–${source.retrieved_end_line}`));
    }
    target.append(item);
  }
}

function durationLabel(ms) {
  return ms >= 1000 ? `${(ms / 1000).toFixed(2)} s` : `${ms.toFixed(2)} ms`;
}

function renderRunSettings(target, settings, timings) {
  target.hidden = !settings;
  if (!settings) return;
  const collections = Object.entries(settings.collections).map(([manual, version]) => `${manualNames[manual]} ${version}`);
  const parameters = node("dl", "run-parameters");
  for (const [label, value] of [
    ["Method", methodNames[settings.method]], ["Top-k", String(settings.top_k)],
    ["Evidence check", settings.verify ? "On" : "Off"], ["Manual", collections.join(" + ")],
  ]) {
    const field = node("div");
    field.append(node("dt", "", label), node("dd", "", value));
    parameters.append(field);
  }
  const details = [`Search & excerpts ${durationLabel(timings.retrieval_ms)}`, `Candidate cap ${settings.candidate_limit} per ranker / manual`];
  if (settings.embedding_model) details.push(`Embedding ${durationLabel(timings.embedding_ms)} · ${settings.embedding_model}`);
  if (settings.rrf_constant !== null) details.push(`RRF offset ${settings.rrf_constant}`);
  const metadata = node("ul", "ranker-details");
  for (const detail of details) metadata.append(node("li", "", detail));
  target.replaceChildren(parameters, metadata);
}

function renderSources(sources, settings = null, timings = null) {
  $("source-count").textContent = sources.length + (sources.length === 1 ? " passage" : " passages");
  renderRunSettings($("retrieval-settings"), settings, timings);
  renderPassages($("sources"), sources, settings?.method, "evidence-");
}

function notice(title, text, style = "") {
  const box = node("div", "notice " + style);
  box.append(node("strong", "", title), node("p", "", text));
  return box;
}

function answerLabel(result) {
  if (result.status === "insufficient_evidence") return "Insufficient evidence";
  if (result.status === "partial") return "Partial answer";
  return result.verify ? "Evidence checked" : "Unchecked draft";
}

function renderClaims(content, result, prefix) {
  content.replaceChildren();
  for (const claim of result.claims) {
    const line = node("p", "claim");
    line.append(node("span", "", claim.text), ...claim.evidence_ids.map((id) => evidenceButton(id, prefix)));
    content.append(line);
  }
  if (result.missing_information) {
    content.append(notice(result.claims.length ? "What’s missing" : "The excerpts don’t establish an answer", result.missing_information));
  }
  for (const issue of result.issues) {
    const title = issue.status === "conflicting" ? "Conflicting claim" : "Unsupported claim";
    const box = notice(title, issue.text, issue.status);
    if (issue.reason) box.append(node("p", "", issue.reason));
    box.append(...issue.evidence_ids.map((id) => evidenceButton(id, prefix)));
    content.append(box);
  }
}

function renderAnswer(event) {
  const answer = event.answer;
  setAnswerState(`${answerLabel(answer)} · ${durationLabel(event.duration_ms)}`, answer.status);
  renderClaims($("answer-content"), answer, "evidence-");
  // Keep any passages the reader has opened during generation in place.
  const draft = state.events.find((item) => item.stage === "generation" && item.output?.draft)?.output.draft;
  renderAnswerDiff($("answer-diff"), draft, answer, "evidence-");
}

function inspectEvent(index) {
  state.follow = false;
  $("follow").hidden = false;
  selectTab("debug");
  selectEvent(index);
  $("trace-list").children[index].focus();
}

createPipeline($("ask-pipeline"), null, inspectEvent);
createPipeline($("debug-pipeline"), null, inspectEvent);

function selectEvent(index) {
  state.selected = index;
  const event = state.events[index];
  $("payload").textContent = JSON.stringify(event, null, 2);
  $("payload").scrollTop = 0;
  $("trace-list").querySelectorAll("button").forEach((button, position) => {
    button.setAttribute("aria-current", String(index === position));
  });
}

function addEvent(event) {
  const index = state.events.push(event) - 1;
  const line = node("button", "trace-line");
  line.type = "button";
  line.dataset.status = event.status;
  const body = node("span");
  const title = node("span", "trace-title", event.title);
  const label = (stages[event.stage] || event.stage) + " / " + event.status;
  body.append(title, node("span", "trace-meta", label));
  const delay = Number.isFinite(event.duration_ms) ? Math.round(event.duration_ms) + " ms" : "—";
  line.append(node("span", "status-dot"), body, node("span", "trace-ms", delay));
  line.addEventListener("click", () => inspectEvent(index));
  $("trace-list").append(line);
  $("event-count").hidden = false;
  $("event-count").textContent = String(state.events.length);
  if (state.follow) selectEvent(index);
  if (event.stage === "retrieval" && event.status === "complete") {
    renderSources(event.output, event.settings, event.timings);
    if (event.output.length) $("answer-content").textContent = "You can inspect the passages while the answer is being prepared.";
  }
  if (event.status === "started") setAnswerState(event.title + "…", "loading");
}

function clearTrace() {
  state.events = [];
  state.selected = -1;
  state.follow = true;
  $("trace-list").replaceChildren();
  $("payload").textContent = "Waiting for the first service event…";
  $("trace-state").textContent = "Running";
  $("event-count").hidden = true;
  $("follow").hidden = true;
}

$("follow").addEventListener("click", () => {
  state.follow = true;
  $("follow").hidden = true;
  if (state.events.length) selectEvent(state.events.length - 1);
});

function displayError(message) {
  setAnswerState("Request failed", "error");
  $("trace-state").textContent = "Failed";
  $("answer-content").replaceChildren(notice("Couldn’t complete the request", message, "error"));
}

async function streamAsk(request, receive, compareChecking = false) {
  const response = await fetch(compareChecking ? "/api/ask?compare_checking=true" : "/api/ask", {
    method: "POST", headers: {"Content-Type": "application/json", "Accept": "text/event-stream"},
    body: JSON.stringify(request),
  });
  if (!response.ok || !response.body) throw new Error("Check your question and the API connection, then retry.");
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let finished = false;
  while (true) {
    const {done, value} = await reader.read();
    buffer += decoder.decode(value, {stream: !done});
    const frames = buffer.split("\n\n");
    buffer = frames.pop();
    for (const frame of frames) {
      if (!frame.startsWith("data: ")) continue;
      const payload = JSON.parse(frame.slice(6));
      receive(payload);
      if (payload.type === "result" || payload.type === "error") finished = true;
    }
    if (done) break;
  }
  if (!finished) throw new Error("The connection closed before the answer arrived.");
}

async function ask(event) {
  event.preventDefault();
  if (state.busy || $("question").value.trim().length < 3) return;
  const request = {
    question: $("question").value.trim(), scope: $("scope").value,
    method: $("method").value, top_k: Number($("top-k").value),
    backend: $("backend").value, verify: $("verify").checked,
  };
  state.busy = true;
  $("submit").disabled = true;
  $("submit").textContent = "Working…";
  $("examples").hidden = true;
  $("answer-diff").hidden = true;
  $("answer-diff").replaceChildren();
  $("answer-content").replaceChildren(node("p", "", "Waiting for the services to respond."));
  setAnswerState("Starting request…", "loading");
  clearTrace();
  renderSources([]);
  $("sources").firstChild.textContent = "Waiting for retrieval…";
  const pipeline = createPipeline($("ask-pipeline"), request, inspectEvent);
  const debug = createPipeline($("debug-pipeline"), request, inspectEvent);
  function receive(payload) {
    pipeline(payload, state.events.length);
    debug(payload, state.events.length);
    if (payload.type === "stage") addEvent(payload);
    if (payload.type === "result") {
      renderAnswer(payload);
      $("trace-state").textContent = "Complete";
    }
    if (payload.type === "error") {
      if ($("retrieval-settings").hidden) $("sources").firstChild.textContent = "Retrieval did not complete.";
      displayError(payload.message);
    }
  }
  try {
    await streamAsk(request, receive);
  } catch (error) {
    receive({type: "error", message: error.message || "Please retry the request."});
  } finally {
    state.busy = false;
    $("submit").disabled = false;
    $("submit").textContent = "Ask with evidence";
  }
}

$("question-form").addEventListener("submit", ask);
$("question").addEventListener("keydown", (event) => {
  if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
    event.preventDefault();
    $("question-form").requestSubmit();
  }
});
$("examples").querySelectorAll("button").forEach((button) => {
  button.addEventListener("click", () => {
    $("question").value = button.dataset.question;
    $("scope").value = button.dataset.scope;
    $("question").focus();
  });
});

async function loadStatus() {
  const status = $("service-status");
  try {
    const response = await fetch("/api/status");
    if (!response.ok) throw new Error();
    const data = await response.json();
    status.dataset.state = data.backends.local.ready ? "ready" : "offline";
    status.lastElementChild.textContent = data.backends.local.ready ? "Local CPU ready" : "Local model offline";
    status.title = data.backends.local.model;
    for (const option of $("method").options) option.disabled = !data.methods.includes(option.value);
    const hosted = $("backend").querySelector('[value="hosted"]');
    hosted.disabled = !data.backends.hosted.configured;
    if (hosted.disabled) hosted.textContent = "Hosted API · setup needed";
    return data;
  } catch {
    status.dataset.state = "offline";
    status.lastElementChild.textContent = "Service unavailable";
    return null;
  }
}

const serviceStatus = loadStatus();
