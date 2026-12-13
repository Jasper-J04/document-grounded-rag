"use strict";

const studyQuestions = {
  method: {
    scope: "django", question: "In a Django template, how do I render the first item of a context list named items and the value at key title in a dictionary named page?",
  },
  top_k: {
    scope: "flask", question: "In the Flask logging guide, where does the automatically added handler write during a request and outside a request?",
  },
  checking: {
    scope: "django", question: "A Django page renders differently by User-Agent. How should the view tell caches about that without erasing an existing Vary entry, and where should UpdateCacheMiddleware be listed relative to middleware that also adds Vary values?",
  },
};

const methodSelects = [...document.querySelectorAll("[data-method-options]")];
for (const select of methodSelects) {
  for (const [value, label] of Object.entries(methodNames)) select.add(new Option(label, value));
}
for (const select of document.querySelectorAll("[data-k-options]")) {
  for (const k of [3, 5, 8]) select.add(new Option(String(k), String(k)));
}
$("compare-method-b").value = "rrf";
$("compare-k-b").value = "8";

function updateCompareControls() {
  const factor = $("compare-factor").value;
  $("compare-common-method").hidden = factor === "method";
  $("compare-common-k").hidden = factor === "top_k";
  $("compare-variants").hidden = factor === "checking";
  for (const side of ["a", "b"]) {
    $("compare-method-" + side + "-field").hidden = factor !== "method";
    $("compare-k-" + side + "-field").hidden = factor !== "top_k";
  }
  $("compare-verify-field").hidden = factor === "checking";
  $("compare-shared-draft").hidden = factor !== "checking";
  $("compare-feedback").hidden = true;
}

$("compare-factor").addEventListener("change", updateCompareControls);
$("compare-example").addEventListener("click", () => {
  const factor = $("compare-factor").value;
  const example = studyQuestions[factor];
  $("compare-scope").value = example.scope;
  $("compare-question").value = example.question;
  $("compare-k").value = "3";
  $("compare-k-a").value = "3";
  $("compare-k-b").value = "8";
  $("compare-method-a").value = "bm25";
  $("compare-method-b").value = [...$("compare-method-b").options].filter((option) => !option.disabled).at(-1).value;
  const dense = $("compare-method").querySelector('[value="dense"]');
  $("compare-method").value = factor === "top_k" && !dense.disabled ? "dense" : "bm25";
  $("compare-verify").checked = false;
  $("compare-feedback").hidden = true;
  $("compare-question").focus();
});

serviceStatus.then((data) => {
  if (!data) return;
  for (const select of methodSelects) {
    for (const option of select.options) option.disabled = !data.methods.includes(option.value);
    if (select.selectedOptions[0]?.disabled) select.value = data.methods[0];
  }
  $("compare-backend").querySelector('[value="hosted"]').disabled = !data.backends.hosted.configured;
  if (data.methods.length === 1 && $("compare-factor").value === "method") {
    $("compare-factor").value = "top_k";
    updateCompareControls();
  }
});

function comparisonRequests(factor) {
  const base = {
    question: $("compare-question").value.trim(), scope: $("compare-scope").value,
    backend: $("compare-backend").value, method: $("compare-method").value,
    top_k: Number($("compare-k").value), verify: $("compare-verify").checked,
  };
  const a = {...base};
  const b = {...base};
  if (factor === "method") {
    a.method = $("compare-method-a").value;
    b.method = $("compare-method-b").value;
  } else if (factor === "top_k") {
    a.top_k = Number($("compare-k-a").value);
    b.top_k = Number($("compare-k-b").value);
  } else {
    a.verify = false;
    b.verify = true;
  }
  return [a, b];
}

function newCompareRun(side, request, paired) {
  const element = $("compare-run-template").content.firstElementChild.cloneNode(true);
  element.id = "compare-run-" + side.toLowerCase();
  element.querySelector("h3").textContent = "Run " + side;
  const status = element.querySelector(".compare-run-state");
  status.setAttribute("aria-label", "Run " + side);
  status.textContent = "Waiting";
  const evidence = element.querySelector(".compare-evidence");
  evidence.open = !paired;
  const pipeline = createPipeline(element.querySelector(".pipeline"), request);
  $("compare-runs").append(element);
  return {element, status, evidence, pipeline, prefix: `run-${side}-evidence-`, passages: null, complete: false};
}

function showReference(reference) {
  if (!reference) return;
  const card = $("compare-reference");
  if (card.hidden) card.open = true;
  card.hidden = false;
  const label = reference.answerable ? "Annotated reference answer" : "Annotated evidence gap";
  $("compare-reference-label").textContent = `${label} · ${reference.question_id}`;
  $("compare-reference-answer").textContent = reference.answer;
}

function showCompareMeasures(run, event) {
  const measures = [["Passages / Top-k", `${run.passages.length} / ${event.settings.top_k}`]];
  const reference = event.reference;
  if (reference?.spans) {
    measures.push(["Reference spans retrieved", `${reference.retrieved_spans} / ${reference.spans}`]);
    if (reference.context_spans !== reference.retrieved_spans) {
      measures.push(["Reference spans in excerpts", `${reference.context_spans} / ${reference.spans}`]);
    }
  }
  if (event.answer) {
    const answer = event.answer;
    const cited = new Set(answer.claims.flatMap((claim) => claim.evidence_ids));
    measures.push(["Claims shown", answer.claims.length], ["Flagged claims", answer.issues.length], ["Passages cited", cited.size]);
    if (reference?.spans) measures.push(["Reference spans cited", `${reference.cited_spans} / ${reference.spans}`]);
    measures.push(["Answer ready", durationLabel(event.duration_ms)], ["Evidence check time", durationLabel(event.timings.verification_ms)]);
  }
  const list = run.element.querySelector(".compare-measures");
  list.replaceChildren(...measures.map(([name, value]) => {
    const metric = node("div");
    metric.append(node("dt", "", name), node("dd", "", String(value)));
    return metric;
  }));
  list.hidden = false;
}

function receiveCompareEvent(run, event) {
  run.pipeline(event);
  if (event.stage === "generation" && event.output?.draft) run.draft = event.output.draft;
  if (event.type === "stage" && event.status === "started") run.status.textContent = event.title + "…";
  if (event.type === "stage" && event.stage === "retrieval" && event.status === "complete") {
    run.passages = event.output;
    renderRunSettings(run.element.querySelector(".compare-run-settings"), event.settings, event.timings);
    showCompareMeasures(run, event);
    showReference(event.reference);
    run.evidence.hidden = false;
    run.evidence.querySelector("summary").textContent = `Ranked evidence · ${run.passages.length} passages`;
    renderPassages(run.evidence.querySelector(".compare-sources"), run.passages, event.settings.method, run.prefix);
    run.status.textContent = "Evidence retrieved";
  }
  if (event.type === "baseline" || event.type === "result") {
    run.answer = event.answer;
    const content = run.element.querySelector(".compare-run-answer");
    content.hidden = false;
    renderClaims(content, event.answer, run.prefix);
    showCompareMeasures(run, event);
    run.status.textContent = answerLabel(event.answer);
    run.status.dataset.state = event.answer.status;
    run.complete = true;
  }
  if (event.type === "error") {
    const content = run.element.querySelector(".compare-run-answer");
    content.hidden = false;
    content.replaceChildren(notice("Request failed", event.message, "error"));
    run.status.textContent = "Failed";
    run.status.dataset.state = "error";
  }
}

function showOverlap(a, b, paired) {
  if (!a.passages || !b.passages) return;
  const ids = new Set(a.passages.map((passage) => passage.id));
  const overlap = b.passages.filter((passage) => ids.has(passage.id)).length;
  const label = $("compare-overlap");
  label.hidden = false;
  if (!paired) {
    label.textContent = `${overlap} shared · ${a.passages.length - overlap} unique to A · ${b.passages.length - overlap} unique to B`;
  } else if (!a.passages.length) {
    label.textContent = "The shared retrieval returned no passages.";
  } else {
    label.textContent = a.complete ? "One retrieval and one generated draft. Run B applies the evidence check."
      : "Both runs share the same ranked evidence.";
  }
}

async function runComparison(event) {
  event.preventDefault();
  const controls = $("compare-controls");
  if (controls.disabled) return;
  const factor = $("compare-factor").value;
  const [requestA, requestB] = comparisonRequests(factor);
  const paired = factor === "checking";
  const feedback = $("compare-feedback");
  if (requestA.question.length < 3 || (!paired && requestA[factor] === requestB[factor])) {
    feedback.textContent = requestA.question.length < 3 ? "Enter a question of at least three characters." : "Choose a different setting for each run.";
    feedback.hidden = false;
    return;
  }
  feedback.hidden = true;
  controls.disabled = true;
  $("compare-submit").textContent = "Running…";
  $("compare-state").textContent = "Running";
  $("compare-ran-question").textContent = requestA.question;
  $("compare-reference").hidden = true;
  $("compare-overlap").hidden = true;
  $("compare-diff").hidden = true;
  $("compare-diff").replaceChildren();
  $("compare-runs").replaceChildren();
  $("compare-results").hidden = false;
  const a = newCompareRun("A", requestA, paired);
  const b = newCompareRun("B", requestB, paired);
  const receive = (run, payload) => {
    receiveCompareEvent(run, payload);
    if (payload.type === "result") {
      const target = paired ? $("compare-diff") : run.element.querySelector(".compare-run-diff");
      renderAnswerDiff(target, run.draft, run.answer, run.prefix, paired ? a.answer : null);
    }
    showOverlap(a, b, paired);
  };

  async function retrieveRun(run, request) {
    try {
      await streamAsk(request, (payload) => receive(run, payload));
    } catch (error) {
      receive(run, {type: "error", message: error.message});
    }
  }

  try {
    if (paired) {
      await streamAsk(requestB, (payload) => {
        if (payload.type === "baseline") {
          receive(a, payload);
        } else if (!a.complete && payload.type === "stage") {
          if (payload.stage === "retrieval" && payload.status === "complete") {
            receive(a, {...payload, settings: {...payload.settings, verify: false}});
          } else {
            receive(a, payload);
          }
          receive(b, payload);
        } else {
          if (!a.complete && payload.type === "error") receive(a, payload);
          receive(b, payload);
        }
      }, true);
    } else {
      await retrieveRun(a, requestA);
      await retrieveRun(b, requestB);
    }
  } catch (error) {
    if (!a.complete) receive(a, {type: "error", message: error.message});
    if (!b.complete) receive(b, {type: "error", message: error.message});
  } finally {
    $("compare-state").textContent = a.complete && b.complete ? "Complete" : a.complete || b.complete ? "Partially complete" : "Failed";
    $("compare-submit").textContent = "Run comparison";
    controls.disabled = false;
  }
}

$("compare-form").addEventListener("submit", runComparison);
