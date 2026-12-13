"use strict";

const pipelineIcons = {
  embedding: "M12 3L2 8l10 5 10-5z M2 12l10 5 10-5 M2 16l10 5 10-5",
  retrieval: "M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0 M15 15l6 6",
  generation: "M12 5H4v15h15v-8 M10 14l1-4 8-8 3 3-8 8z M17 4l3 3",
  verification: "M12 2L4 5v6c0 5 4 9 8 11 4-2 8-6 8-11V5z M8 12l3 3 5-6",
};

function pipelineIcon(path) {
  const icon = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  icon.setAttribute("viewBox", "0 0 24 24");
  icon.setAttribute("aria-hidden", "true");
  const shape = document.createElementNS(icon.namespaceURI, "path");
  shape.setAttribute("d", path);
  icon.append(shape);
  return icon;
}

// Each view follows one request. Only service events advance the stages.
function createPipeline(target, settings, inspect) {
  const list = node("ol", "pipeline-steps");
  list.setAttribute("aria-label", "Pipeline stages");
  const status = node("span", "pipeline-status", settings ? "Waiting" : "Idle");
  status.setAttribute("role", "status");
  target.replaceChildren();
  if (inspect) {
    const heading = node("div", "pipeline-heading");
    heading.append(node("h2", "", "Pipeline"), status);
    target.append(heading);
  }
  target.append(list);

  const steps = {};
  for (const [stage, path] of Object.entries(pipelineIcons)) {
    const step = node("li");
    step.dataset.stage = stage;
    const action = node(inspect ? "button" : "div", "pipeline-step");
    if (inspect) {
      action.type = "button";
      action.disabled = true;
    }
    const symbol = node("span", "pipeline-icon");
    symbol.append(pipelineIcon(path));
    const detail = node("span", "pipeline-detail");
    action.append(symbol, node("span", "pipeline-label", stages[stage]), detail);
    step.append(action);
    list.append(step);
    steps[stage] = {step, action, detail};
    const skip = stage === "embedding" && settings?.method === "bm25";
    const off = stage === "verification" && settings?.verify === false;
    step.dataset.status = skip || off ? "skipped" : "pending";
    detail.textContent = skip ? "Skipped" : off ? "Off" : "Waiting";
    if (skip) action.title = "BM25 does not require query embedding.";
  }

  let clock;
  return (event, index) => {
    clearInterval(clock);
    if (event.type === "error") {
      status.textContent = "Failed";
      for (const {step, detail} of Object.values(steps)) {
        if (step.dataset.status === "started") {
          step.dataset.status = "error";
          detail.textContent = "Interrupted";
        } else if (step.dataset.status === "pending") {
          step.dataset.status = "stopped";
          detail.textContent = "Not run";
        }
      }
      return;
    }
    if (event.type === "result" || event.type === "baseline") {
      status.textContent = "Complete · " + durationLabel(event.duration_ms);
      return;
    }
    const stage = steps[event.stage];
    if (!stage) return;
    const {step, action, detail} = stage;
    step.dataset.status = event.status;
    action.title = event.title;
    if (inspect) {
      action.disabled = false;
      action.title += " · View Debug event";
      action.onclick = () => inspect(index);
    }
    if (event.status === "started") {
      status.textContent = stages[event.stage] + " in progress";
      detail.textContent = "Running";
      const start = performance.now();
      clock = setInterval(() => {
        detail.textContent = Math.floor((performance.now() - start) / 1000) + " s…";
      }, 1000);
    } else if (event.status === "complete") {
      detail.textContent = durationLabel(event.duration_ms);
      action.setAttribute("aria-label", stages[event.stage] + " complete in " + detail.textContent);
    } else {
      detail.textContent = event.status === "error" ? "Failed" : "Skipped";
    }
  };
}
