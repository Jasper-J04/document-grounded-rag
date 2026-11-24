"use strict";

const $ = (id) => document.getElementById(id);
const form = $("chat-form");
const input = $("chat-message");
const transcript = $("chat-history");
const empty = $("chat-empty");
const feedback = $("chat-feedback");
const contextNote = $("chat-context");
const turns = [];
let active = null;

function controls() {
  $("chat-send").disabled = active !== null;
  $("chat-stop").hidden = active === null;
  $("chat-clear").disabled = !empty.hidden;
}

function showFeedback(message, state = "") {
  feedback.dataset.state = state;
  if (feedback.textContent !== message) feedback.textContent = message;
}

function modelStatus(ready, name = "") {
  const state = $("chat-model");
  state.dataset.state = ready ? "ready" : "offline";
  state.lastElementChild.textContent = ready ? name + " ready" : "Local model offline";
}

async function checkModel() {
  try {
    const response = await fetch("/api/chat/status", {cache: "no-store"});
    if (!response.ok) throw new Error();
    const status = await response.json();
    modelStatus(status.ready, status.model);
  } catch {
    modelStatus(false);
  }
}

function addMessage(role, text = "") {
  const entry = document.createElement("article");
  entry.className = "chat-entry";
  entry.dataset.role = role;
  const author = document.createElement("span");
  author.className = "chat-author";
  author.textContent = role === "user" ? "You" : "Local model";
  const body = document.createElement("p");
  body.className = "chat-text";
  body.textContent = text;
  entry.append(author, body);
  empty.hidden = true;
  transcript.append(entry);
  transcript.scrollTop = transcript.scrollHeight;
  return {author, body};
}

async function readEvents(response, receive) {
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    for (;;) {
      const {value, done} = await reader.read();
      buffer += decoder.decode(value, {stream: !done});
      const frames = buffer.split("\n\n");
      buffer = frames.pop();
      for (const frame of frames) {
        if (frame.startsWith("data: ")) receive(JSON.parse(frame.slice(6)));
      }
      if (done) return;
    }
  } finally {
    reader.releaseLock();
  }
}

async function send(event) {
  event.preventDefault();
  const message = input.value.trim();
  if (active || !message) return;
  const request = new AbortController();
  active = request;
  addMessage("user", message);
  const reply = addMessage("assistant");
  input.value = "";
  contextNote.hidden = true;
  showFeedback("Checking conversation context…");
  controls();
  let finished = false;
  let finishReason;
  try {
    const response = await fetch("/api/chat", {
      method: "POST", headers: {"Content-Type": "application/json"}, signal: request.signal,
      body: JSON.stringify({message, history: turns.slice(-512)}),
    });
    if (!response.ok) {
      const error = await response.json().catch(() => ({}));
      throw new Error(typeof error.detail === "string" ? error.detail : "The chat service could not accept this message.");
    }
    await readEvents(response, (item) => {
      if (active !== request || request.signal.aborted) return;
      if (item.type === "context") {
        modelStatus(true, item.model);
        contextNote.hidden = item.history_turns === turns.length;
        if (!contextNote.hidden) contextNote.textContent = `This reply uses the latest ${item.history_turns} of ${turns.length} earlier turns.`;
        showFeedback("Waiting for the model…");
      } else if (item.type === "delta") {
        const follow = transcript.scrollHeight - transcript.scrollTop - transcript.clientHeight < 36;
        reply.body.textContent += item.text;
        if (follow) transcript.scrollTop = transcript.scrollHeight;
        showFeedback("Generating…");
      } else if (item.type === "done") {
        finished = true;
        finishReason = item.finish_reason;
      } else if (item.type === "error") {
        throw new Error(item.message);
      }
    });
    if (active !== request) return;
    if (!finished) throw new Error("The connection closed before the reply finished.");
    turns.push({user: message, assistant: reply.body.textContent});
    showFeedback(finishReason === "length" ? "Reply reached its token limit." : "Reply complete.");
  } catch (error) {
    if (active !== request) return;
    if (request.signal.aborted) {
      reply.author.textContent = "Local model · stopped";
      showFeedback("Generation stopped.");
    } else {
      request.abort();
      reply.author.textContent = "Local model · error";
      showFeedback(error.message || "Could not reach the local model.", "error");
      if (!reply.body.textContent && !input.value) input.value = message;
      checkModel();
    }
  } finally {
    if (active === request) {
      active = null;
      controls();
    }
  }
}

form.addEventListener("submit", send);
input.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
    event.preventDefault();
    form.requestSubmit();
  }
});
$("chat-stop").addEventListener("click", () => active?.abort());
$("chat-clear").addEventListener("click", () => {
  active?.abort();
  active = null;
  turns.length = 0;
  empty.hidden = false;
  transcript.replaceChildren(empty);
  contextNote.hidden = true;
  input.value = "";
  showFeedback("");
  controls();
  input.focus();
});
checkModel();
