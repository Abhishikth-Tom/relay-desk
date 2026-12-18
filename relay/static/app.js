"use strict";

const ui = Object.fromEntries(
  ["reset", "employee", "conversation", "welcome", "sources", "trace", "feedback", "composer", "question", "mic", "send"]
    .map(id => [id, document.getElementById(id)]),
);

let busy = false;
let recorder = null;
let recordingTimer = null;
let recordingStream = null;
let activePlayer = null;
let activeEmployee = "E102";
let latestResult = null;
let audioUrls = [];

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

async function api(path, body, contentType = "application/json") {
  const response = await fetch(path, body === undefined ? {} : {
    method: "POST",
    headers: {"Content-Type": contentType},
    body: contentType === "application/json" ? JSON.stringify(body) : body,
  });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(typeof error.detail === "string" ? error.detail : "Request failed. Try again.");
  }
  return response.json();
}

function showFeedback(text = "") {
  ui.feedback.hidden = !text;
  ui.feedback.textContent = text;
}

function setBusy(value) {
  busy = value;
  ui.send.disabled = value || Boolean(recorder);
  ui.employee.disabled = value || Boolean(recorder);
  ui.reset.disabled = value || Boolean(recorder);
  ui.mic.disabled = value;
  for (const button of document.querySelectorAll(".preset")) button.disabled = value || Boolean(recorder);
}

function scrollToLatest() {
  ui.conversation.scrollTop = ui.conversation.scrollHeight;
}

function message(role, label, text) {
  ui.welcome.hidden = true;
  const article = element("article", undefined, "message " + role);
  article.append(element("div", label, "message-label"), element("p", text, "bubble"));
  ui.conversation.append(article);
  scrollToLatest();
  return article;
}

function showEvidence(data) {
  latestResult = data;
  ui.sources.replaceChildren();
  ui.trace.replaceChildren();
  if (!data?.citations.length) {
    ui.sources.append(element("p", data ? "This turn used no policy passages." :
      "Cited passages appear here after a policy question.", "empty"));
  }
  for (const citation of data?.citations ?? []) {
    const details = element("details", undefined, "source");
    details.dataset.sourceId = citation.id;
    details.append(element("summary", citation.title + " §" + citation.section),
      element("p", citation.excerpt), element("small", "Revision " + citation.revision));
    ui.sources.append(details);
  }
  if (!data?.trace.length) ui.trace.append(element("p", "The latest turn’s checks and tool calls appear here.", "empty"));
  for (const entry of data?.trace ?? []) {
    const row = element("div", undefined, "trace-step");
    row.append(element("strong", entry.name), element("span", entry.detail));
    ui.trace.append(row);
  }
}

function appendCitations(article, data) {
  if (!data.citations.length) return;
  const strip = element("div", undefined, "cite-strip");
  for (const citation of data.citations) {
    const source = element("button", citation.title + " §" + citation.section.split(" ")[0]);
    source.type = "button";
    source.addEventListener("click", () => {
      if (latestResult !== data) showEvidence(data);
      const panel = Array.from(ui.sources.children).find(node => node.dataset.sourceId === citation.id);
      panel.open = true;
      panel.scrollIntoView({block: "nearest", behavior: "smooth"});
      panel.querySelector("summary").focus({preventScroll: true});
    });
    strip.append(source);
  }
  article.append(strip);
}

function appendTicket(article, draft) {
  const card = element("div", undefined, "ticket");
  const confirm = element("button", "Confirm ticket");
  const dismiss = element("button", "Dismiss", "dismiss");
  const result = element("p", undefined, "ticket-result");
  result.hidden = true;
  result.setAttribute("role", "status");
  confirm.type = dismiss.type = "button";
  card.append(element("strong", draft.queue + " · Ticket preview"), element("p", draft.summary), confirm, dismiss, result);
  dismiss.addEventListener("click", () => card.remove());
  confirm.addEventListener("click", async () => {
    confirm.disabled = dismiss.disabled = true;
    result.hidden = false;
    result.textContent = "Creating ticket…";
    try {
      const receipt = await api("/api/tickets/confirm", {token: draft.token});
      result.textContent = "Created " + receipt.reference + " in the " + receipt.queue + " queue.";
      confirm.remove();
      dismiss.remove();
    } catch (error) {
      result.textContent = error.message;
      confirm.disabled = dismiss.disabled = false;
    }
    scrollToLatest();
  });
  article.append(card);
}

function playVoice(article, data) {
  activePlayer?.pause();
  if (data.audio) {
    const bytes = Uint8Array.from(atob(data.audio), char => char.charCodeAt(0));
    const url = URL.createObjectURL(new Blob([bytes], {type: "audio/wav"}));
    audioUrls.push(url);
    const audio = element("audio", undefined, "audio");
    audio.src = url;
    audio.controls = true;
    audio.setAttribute("aria-label", "Spoken Relay answer");
    article.append(audio);
    activePlayer = audio;
    audio.play().catch(() => showFeedback("Press play to hear the answer."));
  } else if ("speechSynthesis" in window) {
    const replay = element("button", "Play answer", "replay");
    replay.type = "button";
    replay.addEventListener("click", () => {
      speechSynthesis.cancel();
      speechSynthesis.speak(new SpeechSynthesisUtterance(data.answer));
    });
    article.append(replay);
    showFeedback("Local audio wasn’t available. Press Play answer to use your browser voice.");
  }
}

function showResult(data, voice = false) {
  message("user", voice ? "You · Voice transcript" : "You", data.transcript ?? data.input);
  const article = message("assistant", "✦ Relay", data.answer);
  appendCitations(article, data);
  if (data.draft) appendTicket(article, data.draft);
  if (voice) playVoice(article, data);
  showEvidence(data);
  scrollToLatest();
}

async function ask(text) {
  if (!text.trim() || busy || recorder) return;
  showFeedback("Checking your question…");
  activePlayer?.pause();
  setBusy(true);
  try {
    const data = await api("/api/ask", {question: text});
    ui.question.value = "";
    sizeInput();
    showFeedback();
    showResult(data);
  } catch (error) {
    showFeedback(error.message);
  } finally {
    setBusy(false);
  }
}

function sizeInput() {
  ui.question.rows = Math.min(5, Math.max(1, Math.ceil(ui.question.value.length / 86),
    ui.question.value.split("\n").length));
}

async function record() {
  if (busy) return;
  if (recorder && recorder.state === "recording") {
    recorder.stop();
    return;
  }
  if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
    showFeedback("Microphone recording needs localhost or HTTPS in a supported browser.");
    return;
  }

  setBusy(true);
  showFeedback("Requesting microphone access…");
  activePlayer?.pause();
  try {
    recordingStream = await navigator.mediaDevices.getUserMedia({audio: true});
    recorder = new MediaRecorder(recordingStream);
    const chunks = [];
    recorder.addEventListener("dataavailable", event => {
      if (event.data.size) chunks.push(event.data);
    });
    recorder.addEventListener("error", () => {
      clearTimeout(recordingTimer);
      recordingStream?.getTracks().forEach(track => track.stop());
      recorder = null;
      ui.mic.classList.remove("recording");
      ui.mic.setAttribute("aria-label", "Record voice question");
      setBusy(false);
      showFeedback("Recording failed. Try again or type your question.");
    }, {once: true});
    recorder.addEventListener("stop", async event => {
      clearTimeout(recordingTimer);
      const contentType = event.target.mimeType || "audio/webm";
      const audio = new Blob(chunks, {type: contentType});
      recordingStream?.getTracks().forEach(track => track.stop());
      if (!recorder) return;
      recorder = null;
      ui.mic.classList.remove("recording");
      ui.mic.setAttribute("aria-label", "Record voice question");
      setBusy(true);
      showFeedback("Transcribing and checking your question…");
      try {
        const data = await api("/api/voice", audio, contentType);
        showFeedback();
        showResult(data, true);
      } catch (error) {
        showFeedback(error.message);
      } finally {
        setBusy(false);
      }
    }, {once: true});
    recorder.start();
    recordingTimer = setTimeout(() => { if (recorder?.state === "recording") recorder.stop(); }, 25000);
    ui.mic.classList.add("recording");
    ui.mic.setAttribute("aria-label", "Stop recording");
    setBusy(false);
    showFeedback("Listening. Press the microphone again when you’re done.");
  } catch {
    recordingStream?.getTracks().forEach(track => track.stop());
    recorder = null;
    setBusy(false);
    showFeedback("Microphone access is unavailable. Allow it in your browser or type your question.");
  }
}

function reset() {
  activePlayer?.pause();
  activePlayer = null;
  for (const url of audioUrls) URL.revokeObjectURL(url);
  audioUrls = [];
  ui.conversation.replaceChildren(ui.welcome);
  ui.welcome.hidden = false;
  ui.question.value = "";
  sizeInput();
  showEvidence(null);
  showFeedback();
}

ui.composer.addEventListener("submit", event => {
  event.preventDefault();
  void ask(ui.question.value);
});
ui.question.addEventListener("input", sizeInput);
ui.question.addEventListener("keydown", event => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    ui.composer.requestSubmit();
  }
});
ui.reset.addEventListener("click", reset);
ui.mic.addEventListener("click", () => void record());
for (const button of document.querySelectorAll(".preset")) {
  button.addEventListener("click", () => void ask(button.dataset.prompt));
}
ui.employee.addEventListener("change", async () => {
  setBusy(true);
  try {
    const session = await api("/api/demo/session", {employee: ui.employee.value});
    activeEmployee = session.employee;
    reset();
  } catch (error) {
    ui.employee.value = activeEmployee;
    showFeedback(error.message);
  } finally {
    setBusy(false);
  }
});
setBusy(true);
api("/api/session")
  .then(session => { ui.employee.value = activeEmployee = session.employee; })
  .catch(error => showFeedback(error.message))
  .finally(() => setBusy(false));
