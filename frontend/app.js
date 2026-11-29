"use strict";

// The frontend knows nothing about prompts, policies, or backend speech implementation details.
// Everything shown comes from the backend API.

const $ = (id) => document.getElementById(id);

const state = {
  modules: [],
  module: null,
  items: [],
  session: null,
  busy: false,
  aiProviders: [],
  selectedAiProvider: "ollama",
  allowProviderSelection: true,
  speaking: {
    tab: "listen_repeat",
    lessons: [],
    lesson: null,
    session: null,
    busy: false,
    lastTtsPayload: null,
    recorder: null,
    audioChunks: [],
    recTimer: null,
    recStartMs: 0,
    recOwner: null,
  },
};

/* ---------- helpers ---------- */
async function api(path, options = {}) {
  let resp;
  const isForm = options.body instanceof FormData;
  const headers = isForm ? (options.headers || {}) : { "Content-Type": "application/json", ...(options.headers || {}) };
  const body = isForm ? options.body : (options.body ? JSON.stringify(options.body) : undefined);

  try {
    resp = await fetch(path, { ...options, headers, body });
  } catch (e) {
    throw new Error("Cannot reach the server. Is it running?");
  }
  if (resp.status === 204) return null;
  let data = null;
  try { data = await resp.json(); } catch (e) { /* non-JSON body */ }
  if (!resp.ok) {
    let msg = data && data.detail;
    if (Array.isArray(msg)) msg = msg.map((d) => d.msg).join("; ");
    const err = new Error(msg || `Request failed (${resp.status})`);
    err.status = resp.status;
    throw err;
  }
  return data;
}

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === "class") node.className = v;
    else if (k === "text") node.textContent = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else node.setAttribute(k, v);
  }
  for (const c of children) if (c !== null && c !== undefined && c !== false) node.append(c);
  return node;
}

function showBanner(msg) {
  const b = $("banner");
  b.textContent = msg;
  b.classList.toggle("hidden", !msg);
}

function showView(name) {
  for (const v of ["home", "pick", "session", "speaking"]) {
    $("view-" + v).classList.toggle("hidden", v !== name);
  }
}

/* Safe rendering of model output: only text nodes; supports ``` fences and `inline code`. */
function renderRich(container, text) {
  container.textContent = "";
  const parts = String(text).split(/```[^\n]*\n?/);
  parts.forEach((part, i) => {
    if (i % 2 === 1) {
      container.append(el("pre", {}, el("code", { text: part.replace(/\n$/, "") })));
      return;
    }
    part.split(/\n{2,}/).forEach((para) => {
      if (!para.trim()) return;
      const p = el("p");
      para.trim().split(/(`[^`\n]+`)/).forEach((seg) => {
        if (seg.length > 2 && seg.startsWith("`") && seg.endsWith("`")) p.append(el("code", { text: seg.slice(1, -1) }));
        else {
          const lines = seg.split("\n");
          lines.forEach((ln, j) => { if (j) p.append(document.createElement("br")); p.append(document.createTextNode(ln)); });
        }
      });
      container.append(p);
    });
  });
}

function formatDuration(ms) {
  const totalSec = Math.max(0, Math.floor(ms / 1000));
  const mins = String(Math.floor(totalSec / 60)).padStart(2, "0");
  const secs = String(totalSec % 60).padStart(2, "0");
  return `${mins}:${secs}`;
}

/* ---------- health ---------- */
async function checkHealth() {
  const pill = $("status-pill");
  const spPill = $("speech-pill");
  try {
    const h = await api("/api/health");
    pill.classList.remove("hidden");
    pill.textContent = h.ai_available ? "AI ready" : "AI unavailable";
    pill.classList.toggle("bad", !h.ai_available);
    showBanner(h.ai_available ? "" : h.message);
  } catch (e) {
    pill.classList.add("hidden");
    showBanner(e.message);
  }

  try {
    const sh = await api("/api/speech/health");
    spPill.classList.remove("hidden");
    const ok = sh.stt.model_available && sh.tts.model_available;
    spPill.textContent = `Speech: ${sh.stt.provider} / ${sh.tts.provider}`;
    spPill.classList.toggle("bad", !ok);
  } catch (e) {
    spPill.classList.add("hidden");
  }
}

/* ---------- home & AI providers ---------- */
function selectedProviderObj() {
  return state.aiProviders.find((p) => p.id === state.selectedAiProvider) || null;
}

function selectedProviderLabel() {
  const p = selectedProviderObj();
  return p ? p.label : state.selectedAiProvider;
}

function updateProviderWarning() {
  const warn = $("ai-provider-warning");
  const p = selectedProviderObj();
  if (!p || p.available) {
    warn.textContent = "";
    warn.classList.add("hidden");
    return;
  }
  warn.textContent =
    `Selected provider (${p.label}) is currently unavailable: ${p.message} ` +
    "LLM turns will fail rather than falling back to another provider. (Listen & Repeat still works offline.)";
  warn.classList.remove("hidden");
}

function renderAiProviders() {
  const list = $("ai-provider-list");
  list.textContent = "";
  if (!state.aiProviders.length) {
    list.append(el("p", { class: "muted small", text: "Unable to load AI providers." }));
    return;
  }
  for (const p of state.aiProviders) {
    const selected = p.id === state.selectedAiProvider;
    const badgeCls = p.available ? "solved" : (p.configured ? "bad" : "unsolved");
    const badgeText = p.available ? "Available" : (p.configured ? "Unavailable" : "Not configured");
    const disabled = !p.enabled || (!state.allowProviderSelection && !selected);

    list.append(el("button", {
      type: "button",
      role: "radio",
      "aria-checked": selected ? "true" : "false",
      class: "provider-card" + (selected ? " selected" : ""),
      disabled,
      onclick: () => {
        state.selectedAiProvider = p.id;
        renderAiProviders();
      },
    },
    el("div", { class: "provider-card-head" },
      el("span", { class: "provider-title-wrap" },
        el("span", { text: selected ? "●" : "○" }),
        el("span", { text: p.label })),
      el("span", { class: "provider-kind", text: p.kind === "cloud" ? "Cloud" : "Local" })),
    el("div", { class: "provider-card-head" },
      el("span", { class: `state-badge ${badgeCls}`, style: "margin-top:0;", text: badgeText }),
      p.default ? el("span", { class: "muted small", text: "Default" }) : null),
    el("span", { class: "small muted", text: p.message })));
  }
  updateProviderWarning();
}

async function loadAiProviders() {
  try {
    const data = await api("/api/ai/providers");
    state.aiProviders = data.providers || [];
    state.allowProviderSelection = Boolean(data.allow_provider_selection);
    const validCurrent = state.aiProviders.some((p) => p.id === state.selectedAiProvider && p.enabled);
    if (!validCurrent || !state.allowProviderSelection) {
      state.selectedAiProvider = data.default_provider || "ollama";
    }
    renderAiProviders();
  } catch (e) {
    state.aiProviders = [];
    renderAiProviders();
  }
}

function kindLabel(kind) {
  if (kind === "interview") return "Interview";
  if (kind === "speaking") return "Speaking";
  return "Tutor";
}

async function loadModules() {
  const list = $("module-list");
  list.textContent = "";
  try {
    state.modules = await api("/api/modules");
  } catch (e) {
    list.append(el("p", { class: "muted", text: e.message }));
    return;
  }
  for (const m of state.modules) {
    list.append(el("button", { class: "card", onclick: () => selectModule(m) },
      el("span", { class: "tag", text: kindLabel(m.kind) }),
      el("h3", { text: m.name }),
      el("p", { text: m.description })));
  }
}

async function selectModule(module) {
  state.module = module;
  if (module.kind === "speaking") {
    await openSpeakingModule(module);
    return;
  }
  try {
    const res = await api(`/api/modules/${encodeURIComponent(module.id)}/items`);
    state.items = res.items;
  } catch (e) { showBanner(e.message); return; }
  if (module.allow_item_switching) { await startSession(state.items[0].id); return; }
  $("pick-title").textContent = module.name;
  $("pick-desc").textContent = module.description;
  const pickPill = $("pick-provider-pill");
  pickPill.textContent = `AI: ${selectedProviderLabel()}`;
  pickPill.classList.remove("hidden");
  const list = $("item-list");
  list.textContent = "";
  for (const it of state.items) {
    list.append(el("button", { class: "card", onclick: () => startSession(it.id) },
      it.difficulty ? el("span", { class: "tag", text: it.difficulty }) : null,
      el("h3", { text: it.title || it.topic || it.id }),
      el("p", { text: it.statement ? it.statement.slice(0, 110) : (it.question || "") })));
  }
  showView("pick");
}

/* ---------- Coding Tutor & Interview session ---------- */
async function startSession(itemId) {
  try {
    state.session = await api("/api/sessions", {
      method: "POST",
      body: { module_id: state.module.id, item_id: itemId, ai_provider: state.selectedAiProvider },
    });
  } catch (e) { showBanner(e.message); return; }
  showBanner("");
  $("session-title").textContent = state.module.name;
  const sessPill = $("session-provider-pill");
  sessPill.textContent = `AI: ${state.session.ai_provider_label || selectedProviderLabel()}`;
  sessPill.classList.remove("hidden");
  $("solved-box").classList.toggle("hidden", !state.module.has_solved_flag);
  $("next").classList.toggle("hidden", !state.module.allow_item_switching);
  $("retry").classList.add("hidden");
  $("send").textContent = state.module.kind === "interview" ? "Submit answer" : "Send";
  $("input").placeholder = state.module.kind === "interview" ? "Type your answer…" : "Ask a question or share your attempt…";
  renderItem();
  renderSolved();
  renderMessages();
  renderEvaluation(null);
  showView("session");
  $("input").focus();
}

function currentItem() { return state.items.find((i) => i.id === state.session.item_id); }

function renderItem() {
  const it = currentItem() || {};
  const body = $("item-body");
  body.textContent = "";
  $("item-title").textContent = it.title || it.topic || "";
  if (it.difficulty) body.append(el("span", { class: "tag muted", text: it.difficulty }));
  if (it.question) body.append(el("p", { class: "question-text", text: it.question }));
  if (it.statement) body.append(el("p", { text: it.statement }));
  const section = (label, node) => { body.append(el("h4", { text: label }), node); };
  if (it.input_output) section("Input / Output", el("pre", { text: it.input_output }));
  const list = (arr) => el("ul", {}, ...arr.map((x) => el("li", { text: x })));
  if (Array.isArray(it.constraints)) section("Constraints", list(it.constraints));
  if (Array.isArray(it.examples)) {
    section("Examples", el("div", {}, ...it.examples.map((ex) =>
      el("pre", { text: `Input: ${ex.input}\nOutput: ${ex.output}` }))));
  }
  if (Array.isArray(it.learning_objectives)) section("Learning objectives", list(it.learning_objectives));
}

function renderSolved() {
  if (!state.module.has_solved_flag) return;
  const solved = state.session.solved;
  $("solved-toggle").checked = solved;
  const badge = $("solved-state");
  badge.textContent = solved ? "State: SOLVED" : "State: NOT SOLVED";
  badge.className = "state-badge " + (solved ? "solved" : "unsolved");
}

function addMessage(role, text) {
  const box = $("messages");
  const empty = box.querySelector(".empty");
  if (empty) empty.remove();
  const m = el("div", { class: "msg " + role });
  if (role === "assistant") renderRich(m, text); else m.textContent = text;
  box.append(m);
  box.scrollTop = box.scrollHeight;
  return m;
}

function renderMessages() {
  const box = $("messages");
  box.textContent = "";
  if (!state.session.messages.length) {
    box.append(el("div", { class: "empty", text: state.module.kind === "interview" ? "Read the question and submit your answer." : "Start the conversation below." }));
  }
  for (const m of state.session.messages) addMessage(m.role, m.content);
}

function renderEvaluation(ev) {
  const box = $("evaluation");
  box.textContent = "";
  $("retry").classList.add("hidden");
  if (!ev) { box.className = "evaluation hidden"; return; }
  box.className = "evaluation " + (ev.accepted ? "accepted" : "rejected");
  const list = (title, arr) => arr.length ? [el("h4", { text: title }), el("ul", {}, ...arr.map((x) => el("li", { text: x })))] : [];
  box.append(
    el("div", { class: "eval-head" },
      el("span", { class: "score", text: `${ev.score}/100` }),
      el("span", { class: "verdict " + (ev.accepted ? "ok" : "bad"), text: ev.accepted ? "Accepted" : "Not accepted" }),
      el("span", { class: "muted small", text: `Pass mark ${ev.threshold} · Attempt ${ev.attempt}` })),
    ...(ev.reasoning_summary ? [el("p", { text: ev.reasoning_summary })] : []),
    ...list("Correct concepts", ev.correct_concepts),
    ...list("Missing concepts", ev.missing_concepts),
    ...list("Incorrect statements", ev.incorrect_concepts),
    el("h4", { text: "Feedback" }), el("p", { text: ev.feedback }),
    ...(ev.suggested_improvement ? [el("h4", { text: "Suggested improvement" }), el("p", { text: ev.suggested_improvement })] : []));
  if (ev.can_retry) $("retry").classList.remove("hidden");
}

function setBusy(busy) {
  state.busy = busy;
  for (const id of ["send", "clear", "next", "retry", "solved-toggle", "input"]) $(id).disabled = busy;
  $("loading").classList.toggle("hidden", !busy);
}

async function sendMessage(ev) {
  ev.preventDefault();
  if (state.busy) return;
  const text = $("input").value.trim();
  if (!text) return;
  setBusy(true);
  showBanner("");
  const userNode = addMessage("user", text);
  $("input").value = "";
  try {
    const body = { message: text };
    if (state.module.has_solved_flag) body.solved = state.session.solved;
    const res = await api(`/api/sessions/${state.session.session_id}/chat`, { method: "POST", body });
    if (res.evaluation) { renderEvaluation(res.evaluation); addMessage("assistant", res.reply); }
    else addMessage("assistant", res.reply);
  } catch (e) {
    showBanner(e.message);
    if (e.status === 404) { addMessage("system", "Session lost. Return to the module list to start again."); }
    else { $("input").value = text; userNode.remove(); }
  } finally {
    setBusy(false);
    $("input").focus();
  }
}

async function toggleSolved() {
  if (state.busy) return;
  const wanted = $("solved-toggle").checked;
  setBusy(true);
  try {
    state.session = await api(`/api/sessions/${state.session.session_id}/state`, { method: "PATCH", body: { solved: wanted } });
    addMessage("system", wanted ? "Problem marked as SOLVED. The tutor may now discuss the full solution." : "Problem marked as NOT SOLVED. The tutor will guide without giving the solution.");
  } catch (e) {
    showBanner(e.message);
    $("solved-toggle").checked = state.session.solved;
  } finally {
    setBusy(false);
    renderSolved();
  }
}

async function clearConversation() {
  if (state.busy) return;
  setBusy(true);
  try {
    state.session = await api(`/api/sessions/${state.session.session_id}/clear`, { method: "POST" });
    renderMessages();
    renderEvaluation(null);
  } catch (e) { showBanner(e.message); }
  finally { setBusy(false); }
}

async function nextQuestion() {
  if (state.busy) return;
  const idx = state.items.findIndex((i) => i.id === state.session.item_id);
  const next = state.items[(idx + 1) % state.items.length];
  setBusy(true);
  try {
    state.session = await api(`/api/sessions/${state.session.session_id}/state`, { method: "PATCH", body: { item_id: next.id } });
    renderItem(); renderMessages(); renderEvaluation(null);
  } catch (e) { showBanner(e.message); }
  finally { setBusy(false); }
}

function retryQuestion() {
  renderEvaluation(null);
  $("input").focus();
}

async function leaveSession() {
  if (state.session) {
    try { await api(`/api/sessions/${state.session.session_id}`, { method: "DELETE" }); } catch (e) { /* already gone */ }
  }
  state.session = null;
  showBanner("");
  showView("home");
  checkHealth();
  loadAiProviders();
}

/* ---------- shared audio playback & MediaRecorder ---------- */
function playTtsPayload(tts, audioEl) {
  if (!tts) return;
  if (tts.mode === "browser") {
    if ("speechSynthesis" in window) {
      window.speechSynthesis.cancel();
      const utter = new SpeechSynthesisUtterance(tts.text || "");
      utter.lang = tts.language || "en-US";
      utter.rate = tts.rate || 0.9;
      window.speechSynthesis.speak(utter);
    } else {
      showBanner("Browser speech synthesis is not supported here.");
    }
    return;
  }
  if (tts.mode === "audio" && tts.audio_url && audioEl) {
    audioEl.src = tts.audio_url;
    audioEl.classList.remove("hidden");
    audioEl.play().catch(() => { /* autoplay may require user gesture; controls are visible */ });
  }
}

function _resetRecordingButtons() {
  for (const [rec, stop, ind] of [
    ["lr-record", "lr-stop", "lr-rec-indicator"],
    ["conv-rec-btn", "conv-stop-btn", "conv-rec-indicator"],
    ["diag-stt-rec", "diag-stt-stop", "diag-stt-indicator"],
  ]) {
    if ($(rec)) $(rec).classList.remove("hidden");
    if ($(stop)) $(stop).classList.add("hidden");
    if ($(ind)) $(ind).classList.add("hidden");
  }
}

function stopActiveRecording(discard = false) {
  const sp = state.speaking;
  if (sp.recTimer) {
    clearInterval(sp.recTimer);
    sp.recTimer = null;
  }
  if (sp.recorder) {
    const rec = sp.recorder;
    sp.recorder = null;
    sp.recOwner = null;
    if (discard) rec.onstop = null;
    if (rec.state !== "inactive") {
      try { rec.stop(); } catch (e) { /* ignore */ }
    }
    if (rec.stream) {
      rec.stream.getTracks().forEach((t) => t.stop());
    }
    if (discard) _resetRecordingButtons();
  }
}

async function startRecording(owner, { onStart, onTick, onFinish }) {
  if (state.speaking.recorder) return;
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || typeof MediaRecorder === "undefined") {
    showBanner("Microphone recording is not supported by this browser.");
    return;
  }
  showBanner("");
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch (e) {
    if (e.name === "NotAllowedError" || e.name === "PermissionDeniedError") {
      showBanner("Microphone permission was denied. Allow microphone access and try again.");
    } else if (e.name === "NotFoundError") {
      showBanner("No microphone device was detected.");
    } else {
      showBanner(`Could not access microphone: ${e.message || e.name}`);
    }
    return;
  }

  const preferred = ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus", "audio/ogg"];
  const mimeType = preferred.find((t) => MediaRecorder.isTypeSupported(t)) || "";
  const recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);

  const sp = state.speaking;
  sp.recorder = recorder;
  sp.recOwner = owner;
  sp.audioChunks = [];
  sp.recStartMs = Date.now();

  recorder.ondataavailable = (ev) => {
    if (ev.data && ev.data.size > 0) sp.audioChunks.push(ev.data);
  };
  recorder.onstop = () => {
    const durationMs = Date.now() - sp.recStartMs;
    if (sp.recTimer) { clearInterval(sp.recTimer); sp.recTimer = null; }
    stream.getTracks().forEach((t) => t.stop());
    sp.recorder = null;
    sp.recOwner = null;
    const blobType = recorder.mimeType || "audio/webm";
    const blob = new Blob(sp.audioChunks, { type: blobType });
    sp.audioChunks = [];
    onFinish(blob, durationMs);
  };

  recorder.start();
  if (onStart) onStart();
  onTick(0);
  sp.recTimer = setInterval(() => onTick(Date.now() - sp.recStartMs), 250);
}

/* ---------- English Speaking Tutor ---------- */
async function closeSpeakingSession() {
  stopActiveRecording(true);
  if ("speechSynthesis" in window) window.speechSynthesis.cancel();
  if (state.speaking.session) {
    try { await api(`/api/speaking/sessions/${state.speaking.session.session_id}`, { method: "DELETE" }); } catch (e) { /* gone */ }
  }
  state.speaking.session = null;
  state.speaking.lesson = null;
  state.speaking.lastTtsPayload = null;
}

function updateSpeakingProviderPill(sess = null) {
  const pill = $("speaking-provider-pill");
  const label = sess ? (sess.ai_provider_label || sess.ai_provider) : selectedProviderLabel();
  pill.textContent = `AI: ${label}`;
  pill.classList.remove("hidden");
}

async function openSpeakingModule(module, initialTab = "listen_repeat") {
  await closeSpeakingSession();
  showBanner("");
  $("speaking-title").textContent = module ? module.name : "English Speaking Tutor";
  updateSpeakingProviderPill(null);
  try {
    const res = await api("/api/modules/english_speaking_tutor/lessons");
    state.speaking.lessons = res.lessons || [];
  } catch (e) {
    state.speaking.lessons = [];
    if (initialTab !== "diagnostics") showBanner(e.message);
  }
  showView("speaking");
  await switchSpeakingTab(initialTab);
}

async function switchSpeakingTab(tab) {
  stopActiveRecording(true);
  state.speaking.tab = tab;
  document.querySelectorAll("#view-speaking .tab").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.tab === tab);
  });

  $("sp-tab-listen_repeat").classList.toggle("hidden", tab !== "listen_repeat");
  $("sp-tab-conversation").classList.toggle("hidden", tab !== "guided_conversation" && tab !== "roleplay_assessment");
  $("sp-tab-diagnostics").classList.toggle("hidden", tab !== "diagnostics");

  if (tab === "listen_repeat") {
    renderListenRepeatLessons();
  } else if (tab === "guided_conversation" || tab === "roleplay_assessment") {
    renderConversationScenarios(tab);
  } else if (tab === "diagnostics") {
    await refreshDiagnostics();
  }
}

/* --- Listen & Repeat --- */
function renderListenRepeatLessons() {
  const list = $("lr-lesson-list");
  list.textContent = "";
  const lessons = state.speaking.lessons.filter((l) => l.mode === "listen_repeat");
  if (!lessons.length) {
    list.append(el("p", { class: "muted small", text: "No listen-and-repeat lessons loaded." }));
    return;
  }
  for (const lesson of lessons) {
    const active = state.speaking.lesson && state.speaking.lesson.id === lesson.id;
    list.append(el("button", {
      type: "button",
      class: "lesson-btn" + (active ? " active" : ""),
      onclick: () => startListenRepeatLesson(lesson.id),
    },
    el("span", { class: "lesson-title", text: lesson.title }),
    el("span", { class: "lesson-sub", text: `${lesson.level || "beginner"} · ${(lesson.sentences || []).length} sentences` })));
  }
  if (!state.speaking.session || state.speaking.session.mode !== "listen_repeat") {
    $("lr-empty").classList.remove("hidden");
    $("lr-stage").classList.add("hidden");
    $("lr-progress-box").classList.add("hidden");
  }
}

async function startListenRepeatLesson(lessonId) {
  await closeSpeakingSession();
  showBanner("");
  try {
    const sess = await api("/api/speaking/sessions", {
      method: "POST",
      body: { lesson_id: lessonId, ai_provider: state.selectedAiProvider },
    });
    state.speaking.session = sess;
    state.speaking.lesson = sess.lesson;
    updateSpeakingProviderPill(sess);
    renderListenRepeatLessons();
    renderListenRepeatStage();
  } catch (e) { showBanner(e.message); }
}

function renderListenRepeatStage() {
  const sess = state.speaking.session;
  if (!sess || sess.mode !== "listen_repeat") return;
  const sentences = sess.lesson.sentences || [];
  const idx = sess.sentence_index;
  const current = sentences[idx];

  $("lr-empty").classList.add("hidden");
  $("lr-stage").classList.remove("hidden");
  $("lr-progress-box").classList.remove("hidden");
  $("lr-lesson-meta").textContent = `${sess.lesson.title} · ${sess.lesson.level || "beginner"}`;
  $("lr-counter").textContent = `Sentence ${idx + 1} of ${sentences.length}`;
  $("lr-sentence-box").textContent = current ? current.text : "";

  // Progress sidebar
  const doneCount = (sess.completed_sentences || []).length;
  $("lr-progress-label").textContent = `${doneCount}/${sentences.length} matched`;
  $("lr-progress-bar").style.width = sentences.length ? `${Math.round((doneCount / sentences.length) * 100)}%` : "0%";
  const badge = $("lr-completed-badge");
  badge.textContent = sess.completed ? "Lesson complete" : "In progress";
  badge.className = "state-badge " + (sess.completed ? "solved" : "unsolved");

  const dots = $("lr-sentence-dots");
  dots.textContent = "";
  sentences.forEach((s, i) => {
    const done = (sess.completed_sentences || []).includes(s.id);
    dots.append(el("button", {
      type: "button",
      class: "dot-btn" + (i === idx ? " active" : "") + (done ? " done" : ""),
      text: String(i + 1),
      onclick: () => jumpListenRepeatSentence(i),
    }));
  });

  $("lr-prev").disabled = idx <= 0;
  $("lr-next").disabled = idx >= sentences.length - 1;
  $("lr-replay").disabled = !state.speaking.lastTtsPayload;
  renderRepeatFeedback(sess.last_repeat_feedback);
}

function renderRepeatFeedback(fb) {
  const box = $("lr-feedback");
  box.textContent = "";
  if (!fb) {
    box.className = "repeat-feedback hidden";
    $("lr-retry").classList.add("hidden");
    return;
  }
  box.className = `repeat-feedback ${fb.status}`;
  $("lr-retry").classList.remove("hidden");

  const badgeCls = fb.status === "correct" ? "solved" : (fb.status === "almost_correct" ? "unsolved" : "bad");
  const chips = (fb.word_diff || []).map((d) => {
    if (d.op === "equal") return el("span", { class: "chip equal", text: d.word });
    if (d.op === "missing") return el("span", { class: "chip missing", text: `missing: ${d.word}` });
    if (d.op === "extra") return el("span", { class: "chip extra", text: `extra: ${d.word}` });
    return el("span", { class: "chip substituted", text: `${d.expected} -> ${d.actual}` });
  });

  const extraNodes = [];
  if (fb.missing_words && fb.missing_words.length) {
    extraNodes.push(el("p", { class: "small" }, el("strong", { text: "Missing words: " }), document.createTextNode(fb.missing_words.join(", "))));
  }
  if (fb.extra_words && fb.extra_words.length) {
    extraNodes.push(el("p", { class: "small" }, el("strong", { text: "Extra words: " }), document.createTextNode(fb.extra_words.join(", "))));
  }
  if (fb.substituted_words && fb.substituted_words.length) {
    const subs = fb.substituted_words.map((s) => `${s.expected} -> ${s.actual}`).join(", ");
    extraNodes.push(el("p", { class: "small" }, el("strong", { text: "Substituted words: " }), document.createTextNode(subs)));
  }

  box.append(
    el("div", { class: "eval-head" },
      el("span", { class: `state-badge ${badgeCls}`, text: fb.status_label }),
      el("span", { class: "score", text: `${fb.similarity_percent}%` }),
      el("span", { class: "muted small", text: `Transcript word match · ${fb.stt_provider} (${fb.stt_model}) · ${fb.processing_time_ms} ms` })),
    el("p", { text: fb.feedback }),
    el("div", { class: "transcript-box" },
      el("span", { class: "small muted", text: "Recognized transcript: " }),
      el("strong", { text: fb.recognized_transcript || "(no speech recognized)" })),
    el("div", { class: "diff-chips" }, ...chips),
    ...extraNodes,
    el("p", { class: "muted small", text: fb.disclaimer })
  );
}

function setListenRepeatBusy(busy, label = "Processing…") {
  state.speaking.busy = busy;
  $("lr-loading-text").textContent = label;
  $("lr-loading").classList.toggle("hidden", !busy);
  for (const id of ["lr-play", "lr-replay", "lr-record", "lr-prev", "lr-next", "lr-retry"]) {
    if ($(id)) $(id).disabled = busy;
  }
  if (!busy && state.speaking.session) {
    const sess = state.speaking.session;
    $("lr-prev").disabled = sess.sentence_index <= 0;
    $("lr-next").disabled = sess.sentence_index >= (sess.lesson.sentences || []).length - 1;
    $("lr-replay").disabled = !state.speaking.lastTtsPayload;
  }
}

async function playCurrentSentence() {
  const sess = state.speaking.session;
  if (!sess || state.speaking.busy) return;
  const current = (sess.lesson.sentences || [])[sess.sentence_index];
  if (!current) return;
  showBanner("");
  setListenRepeatBusy(true, "Generating audio…");
  try {
    const tts = await api("/api/speech/synthesize", { method: "POST", body: { text: current.text } });
    state.speaking.lastTtsPayload = tts;
    playTtsPayload(tts, $("lr-audio"));
  } catch (e) {
    showBanner(e.message);
  } finally {
    setListenRepeatBusy(false);
  }
}

function replayCurrentSentence() {
  if (state.speaking.lastTtsPayload) {
    playTtsPayload(state.speaking.lastTtsPayload, $("lr-audio"));
  }
}

async function jumpListenRepeatSentence(index) {
  const sess = state.speaking.session;
  if (!sess || state.speaking.busy) return;
  showBanner("");
  state.speaking.lastTtsPayload = null;
  $("lr-audio").classList.add("hidden");
  $("lr-duration-note").classList.add("hidden");
  try {
    state.speaking.session = await api(`/api/speaking/sessions/${sess.session_id}`, {
      method: "PATCH",
      body: { sentence_index: index },
    });
    renderListenRepeatStage();
  } catch (e) { showBanner(e.message); }
}

async function stepListenRepeatSentence(action) {
  const sess = state.speaking.session;
  if (!sess || state.speaking.busy) return;
  showBanner("");
  state.speaking.lastTtsPayload = null;
  $("lr-audio").classList.add("hidden");
  $("lr-duration-note").classList.add("hidden");
  try {
    state.speaking.session = await api(`/api/speaking/sessions/${sess.session_id}`, {
      method: "PATCH",
      body: { action },
    });
    renderListenRepeatStage();
  } catch (e) { showBanner(e.message); }
}

function triggerListenRepeatRecord() {
  if (state.speaking.busy || !state.speaking.session) return;
  startRecording("lr", {
    onStart: () => {
      $("lr-record").classList.add("hidden");
      $("lr-stop").classList.remove("hidden");
      $("lr-rec-indicator").classList.remove("hidden");
      $("lr-duration-note").classList.add("hidden");
    },
    onTick: (ms) => { $("lr-rec-text").textContent = `Recording… ${formatDuration(ms)}`; },
    onFinish: async (blob, durationMs) => {
      $("lr-record").classList.remove("hidden");
      $("lr-stop").classList.add("hidden");
      $("lr-rec-indicator").classList.add("hidden");
      $("lr-duration-note").textContent = `Recorded duration: ${formatDuration(durationMs)}`;
      $("lr-duration-note").classList.remove("hidden");
      await uploadRepeatRecording(blob);
    },
  });
}

async function uploadRepeatRecording(blob) {
  const sess = state.speaking.session;
  if (!sess) return;
  const current = (sess.lesson.sentences || [])[sess.sentence_index];
  const form = new FormData();
  form.append("audio", blob, "recording.webm");
  if (current && current.id) form.append("sentence_id", current.id);

  setListenRepeatBusy(true, "Transcribing and checking…");
  try {
    const res = await api(`/api/speaking/sessions/${sess.session_id}/repeat`, { method: "POST", body: form });
    state.speaking.session = res.session;
    renderListenRepeatStage();
  } catch (e) {
    showBanner(e.message);
  } finally {
    setListenRepeatBusy(false);
  }
}

/* --- Guided Conversation & Roleplay Assessment --- */
function renderConversationScenarios(mode) {
  const isRoleplay = mode === "roleplay_assessment";
  $("conv-sidebar-title").textContent = isRoleplay ? "Roleplay Scenarios" : "Conversation Scenarios";
  const list = $("conv-scenario-list");
  list.textContent = "";

  const scenarios = state.speaking.lessons.filter((l) => l.mode === mode);
  for (const sc of scenarios) {
    const active = state.speaking.lesson && state.speaking.lesson.id === sc.id;
    list.append(el("button", {
      type: "button",
      class: "lesson-btn" + (active ? " active" : ""),
      onclick: () => startConversationScenario(sc.id),
    },
    el("span", { class: "lesson-title", text: sc.title }),
    el("span", { class: "lesson-sub", text: `${sc.level || "beginner"} · ${sc.character || ""}` })));
  }

  if (!state.speaking.session || state.speaking.session.mode !== mode) {
    $("conv-empty").classList.remove("hidden");
    $("conv-stage").classList.add("hidden");
    $("conv-meta").classList.add("hidden");
    $("conv-actions-side").classList.add("hidden");
  }
}

async function startConversationScenario(lessonId) {
  await closeSpeakingSession();
  showBanner("");
  try {
    const sess = await api("/api/speaking/sessions", {
      method: "POST",
      body: { lesson_id: lessonId, ai_provider: state.selectedAiProvider },
    });
    state.speaking.session = sess;
    state.speaking.lesson = sess.lesson;
    updateSpeakingProviderPill(sess);
    renderConversationScenarios(sess.mode);
    renderConversationStage();
  } catch (e) { showBanner(e.message); }
}

function renderConversationStage() {
  const sess = state.speaking.session;
  if (!sess) return;
  const sc = sess.lesson;
  const isRoleplay = sess.mode === "roleplay_assessment";

  $("conv-empty").classList.add("hidden");
  $("conv-stage").classList.remove("hidden");
  $("conv-meta").classList.remove("hidden");
  $("conv-actions-side").classList.remove("hidden");
  $("conv-assess-btn").classList.toggle("hidden", !isRoleplay);

  const meta = $("conv-meta");
  meta.textContent = "";
  if (sc.character) meta.append(el("h4", { text: "Character" }), el("p", { text: sc.character }));
  if (sc.situation) meta.append(el("h4", { text: "Situation" }), el("p", { text: sc.situation }));
  if (Array.isArray(sc.objectives) && sc.objectives.length) {
    meta.append(el("h4", { text: "Objectives" }), el("ul", {}, ...sc.objectives.map((o) => el("li", { text: o }))));
  }
  if (Array.isArray(sc.hints) && sc.hints.length) {
    meta.append(el("h4", { text: "Useful phrases" }), el("ul", {}, ...sc.hints.map((h) => el("li", { text: h }))));
  }

  const box = $("conv-messages");
  box.textContent = "";
  for (const m of sess.messages || []) {
    appendConversationBubble(m.role, m.content);
  }
  renderRoleplayAssessment(sess.last_assessment);
}

function appendConversationBubble(role, text, extras = {}) {
  const box = $("conv-messages");
  const node = el("div", { class: "msg " + role });
  if (extras.user_transcript) {
    node.append(el("div", { class: "small", text: "Spoken (transcribed):" }));
  }
  node.append(el("p", { text }));

  if (extras.correction) {
    node.append(el("div", { class: "msg-note" },
      el("strong", { text: "Correction: " }), document.createTextNode(extras.correction)));
  }
  if (extras.explanation) {
    node.append(el("div", { class: "msg-note" },
      el("strong", { text: "Tip: " }), document.createTextNode(extras.explanation)));
  }
  if (extras.hint) {
    node.append(el("div", { class: "msg-note" },
      el("strong", { text: "Hint: " }), document.createTextNode(extras.hint)));
  }

  if (role === "assistant") {
    node.append(el("div", { class: "msg-actions" },
      el("button", {
        type: "button",
        class: "btn-mini",
        text: "Play audio",
        onclick: () => playArbitraryText(text, $("conv-audio")),
      })));
  }
  box.append(node);
  box.scrollTop = box.scrollHeight;
}

async function playArbitraryText(text, audioEl) {
  try {
    const tts = await api("/api/speech/synthesize", { method: "POST", body: { text } });
    playTtsPayload(tts, audioEl);
  } catch (e) { showBanner(e.message); }
}

function renderRoleplayAssessment(ass) {
  const box = $("conv-assessment");
  box.textContent = "";
  if (!ass) { box.className = "evaluation hidden"; return; }
  box.className = "evaluation " + (ass.passed ? "accepted" : "rejected");

  const breakdownGrid = el("div", { class: "rubric-grid" },
    ...Object.entries(ass.breakdown || {}).map(([k, v]) =>
      el("div", { class: "rubric-item" },
        el("strong", { text: k.replace(/_/g, " ") + ": " }),
        document.createTextNode(`${v}/100`))));

  const list = (title, arr) => arr && arr.length
    ? [el("h4", { text: title }), el("ul", {}, ...arr.map((x) => el("li", { text: x })))]
    : [];

  box.append(
    el("div", { class: "eval-head" },
      el("span", { class: "score", text: `${ass.score}/100` }),
      el("span", { class: "verdict " + (ass.passed ? "ok" : "bad"), text: ass.passed ? "Passed" : "Keep practicing" }),
      el("span", { class: "muted small", text: `Pass mark ${ass.threshold}` })),
    el("p", { text: ass.summary || "" }),
    el("h4", { text: "Breakdown" }),
    breakdownGrid,
    ...list("Mistakes identified", ass.mistakes),
    ...list("Corrected sentences", ass.corrected_sentences),
    ...list("Better alternatives", ass.better_alternatives),
    ...list("Useful vocabulary", ass.useful_vocabulary),
    ...list("Suggestions for future practice", ass.practice_suggestions),
    el("p", { class: "muted small", text: ass.disclaimer || "" })
  );
}

function setConvBusy(busy, label = "Thinking…") {
  state.speaking.busy = busy;
  $("conv-loading-text").textContent = label;
  $("conv-loading").classList.toggle("hidden", !busy);
  for (const id of ["conv-send", "conv-reset", "conv-hint-btn", "conv-assess-btn", "conv-rec-btn", "conv-input"]) {
    if ($(id)) $(id).disabled = busy;
  }
}

async function submitConversationTurn({ text = "", blob = null, hint = false }) {
  const sess = state.speaking.session;
  if (!sess || state.speaking.busy) return;
  const form = new FormData();
  if (text) form.append("message", text);
  if (blob) form.append("audio", blob, "voice.webm");
  form.append("hint", hint ? "true" : "false");
  form.append("synthesize_reply", $("conv-autoplay").checked ? "true" : "false");

  showBanner("");
  setConvBusy(true, blob ? "Transcribing & replying…" : "Replying…");
  try {
    const res = await api(`/api/speaking/sessions/${sess.session_id}/conversation`, { method: "POST", body: form });
    state.speaking.session = res.session;
    appendConversationBubble("user", res.user_message, { user_transcript: res.user_transcript });
    appendConversationBubble("assistant", res.reply, {
      correction: res.correction,
      explanation: res.explanation,
      hint: res.hint,
    });
    if (res.tts) playTtsPayload(res.tts, $("conv-audio"));
    else if (res.tts_error) showBanner(`Reply text ready, but TTS failed: ${res.tts_error}`);
  } catch (e) {
    showBanner(e.message);
  } finally {
    setConvBusy(false);
    $("conv-input").focus();
  }
}

function triggerConvRecord() {
  if (state.speaking.busy || !state.speaking.session) return;
  startRecording("conv", {
    onStart: () => {
      $("conv-rec-btn").classList.add("hidden");
      $("conv-stop-btn").classList.remove("hidden");
      $("conv-rec-indicator").classList.remove("hidden");
    },
    onTick: (ms) => { $("conv-rec-text").textContent = formatDuration(ms); },
    onFinish: async (blob) => {
      $("conv-rec-btn").classList.remove("hidden");
      $("conv-stop-btn").classList.add("hidden");
      $("conv-rec-indicator").classList.add("hidden");
      await submitConversationTurn({ blob });
    },
  });
}

async function assessRoleplay() {
  const sess = state.speaking.session;
  if (!sess || state.speaking.busy) return;
  showBanner("");
  setConvBusy(true, "Evaluating roleplay…");
  try {
    const res = await api(`/api/speaking/sessions/${sess.session_id}/assess`, { method: "POST", body: new FormData() });
    state.speaking.session = res.session;
    renderRoleplayAssessment(res);
  } catch (e) {
    showBanner(e.message);
  } finally {
    setConvBusy(false);
  }
}

async function resetScenario() {
  const sess = state.speaking.session;
  if (!sess || state.speaking.busy) return;
  showBanner("");
  try {
    state.speaking.session = await api(`/api/speaking/sessions/${sess.session_id}`, {
      method: "PATCH",
      body: { action: "reset" },
    });
    $("conv-audio").classList.add("hidden");
    renderConversationStage();
  } catch (e) { showBanner(e.message); }
}

/* --- Speech Diagnostics --- */
async function refreshDiagnostics() {
  const container = $("diag-status");
  container.textContent = "Loading…";
  try {
    const [health, provs] = await Promise.all([api("/api/speech/health"), api("/api/speech/providers")]);
    container.textContent = "";

    const renderProviderCard = (title, h, extra) => {
      const ok = h.dependency_available && h.model_available;
      return el("div", { class: "diag-card" },
        el("div", { class: "sp-stage-head" },
          el("strong", { text: `${title}: ${h.provider} (${h.model_or_voice})` }),
          el("span", { class: "state-badge " + (ok ? "solved" : "bad"), text: ok ? (h.loaded ? "Loaded" : "Ready") : "Unavailable" })),
        el("p", { class: "small muted", text: extra }),
        h.error ? el("p", { class: "small", style: "color: var(--bad);", text: h.error }) : null);
    };

    const sttStorage = provs.storage && provs.storage.stt ? provs.storage.stt : {};
    const ttsStorage = provs.storage && provs.storage.tts ? provs.storage.tts : {};
    const sttInfo = `Available: ${(provs.available_stt || []).join(", ")} · Disk: ${(sttStorage[health.stt.provider] || {}).size_mb || 0} MB`;
    const ttsInfo = `Available: ${(provs.available_tts || []).join(", ")} · Disk: ${(ttsStorage[health.tts.provider] || {}).size_mb || 0} MB`;

    container.append(
      renderProviderCard("Active STT", health.stt, sttInfo),
      renderProviderCard("Active TTS", health.tts, ttsInfo),
      el("p", {
        class: "small muted",
        style: "margin-top: 10px;",
        text: `System tools -> ffmpeg: ${health.ffmpeg_available ? "installed" : "missing"} · espeak-ng binary: ${health.espeak_ng_available ? "installed" : "missing (espeakng-loader bundled in .venv)"}`,
      })
    );
  } catch (e) {
    container.textContent = e.message;
  }
}

async function runDiagTts() {
  const text = $("diag-tts-text").value.trim();
  if (!text) return;
  const speed = parseFloat($("diag-tts-speed").value || "1.0");
  showBanner("");
  $("diag-tts-run").disabled = true;
  $("diag-tts-loading").classList.remove("hidden");
  $("diag-tts-meta").textContent = "";
  try {
    const tts = await api("/api/speech/synthesize", { method: "POST", body: { text, speed } });
    $("diag-tts-meta").textContent = `Provider: ${tts.provider} (${tts.voice || ""}) · mode=${tts.mode} · cached=${tts.cached} · ${tts.processing_time_ms} ms`;
    playTtsPayload(tts, $("diag-tts-audio"));
  } catch (e) {
    showBanner(e.message);
  } finally {
    $("diag-tts-run").disabled = false;
    $("diag-tts-loading").classList.add("hidden");
  }
}

function triggerDiagSttRecord() {
  startRecording("diag", {
    onStart: () => {
      $("diag-stt-rec").classList.add("hidden");
      $("diag-stt-stop").classList.remove("hidden");
      $("diag-stt-indicator").classList.remove("hidden");
      $("diag-stt-result").classList.add("hidden");
    },
    onTick: (ms) => { $("diag-stt-rec-text").textContent = `Recording… ${formatDuration(ms)}`; },
    onFinish: async (blob) => {
      $("diag-stt-rec").classList.remove("hidden");
      $("diag-stt-stop").classList.add("hidden");
      $("diag-stt-indicator").classList.add("hidden");
      $("diag-stt-loading").classList.remove("hidden");
      try {
        const form = new FormData();
        form.append("audio", blob, "diag.webm");
        const res = await api("/api/speech/transcribe", { method: "POST", body: form });
        const out = $("diag-stt-result");
        out.textContent = "";
        out.classList.remove("hidden");
        out.append(
          el("p", {}, el("strong", { text: "Transcript: " }), document.createTextNode(res.text || "(empty)")),
          el("p", { class: "small muted", text: `Provider: ${res.provider} (${res.model}) · Duration: ${res.duration ?? "?"}s · Processing: ${res.processing_time_ms} ms` })
        );
      } catch (e) {
        showBanner(e.message);
      } finally {
        $("diag-stt-loading").classList.add("hidden");
      }
    },
  });
}

/* ---------- init ---------- */
$("chat-form").addEventListener("submit", sendMessage);
$("input").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("chat-form").requestSubmit(); } });
$("solved-toggle").addEventListener("change", toggleSolved);
$("clear").addEventListener("click", clearConversation);
$("next").addEventListener("click", nextQuestion);
$("retry").addEventListener("click", retryQuestion);
$("session-back").addEventListener("click", leaveSession);
$("pick-back").addEventListener("click", () => showView("home"));
$("home-link").addEventListener("click", (e) => {
  e.preventDefault();
  if (state.session) leaveSession();
  else { closeSpeakingSession(); showBanner(""); showView("home"); checkHealth(); loadAiProviders(); }
});
$("ai-refresh").addEventListener("click", () => { checkHealth(); loadAiProviders(); });
$("open-diagnostics-btn").addEventListener("click", async () => {
  if (state.session) await leaveSession();
  const speakingMod = state.modules.find((m) => m.kind === "speaking") || null;
  await openSpeakingModule(speakingMod, "diagnostics");
});

// Speaking tutor events
$("speaking-back").addEventListener("click", async () => {
  await closeSpeakingSession();
  showBanner("");
  showView("home");
  checkHealth();
  loadAiProviders();
});
document.querySelectorAll("#view-speaking .tab").forEach((btn) => {
  btn.addEventListener("click", () => switchSpeakingTab(btn.dataset.tab));
});
$("lr-play").addEventListener("click", playCurrentSentence);
$("lr-replay").addEventListener("click", replayCurrentSentence);
$("lr-record").addEventListener("click", triggerListenRepeatRecord);
$("lr-stop").addEventListener("click", () => stopActiveRecording(false));
$("lr-retry").addEventListener("click", triggerListenRepeatRecord);
$("lr-prev").addEventListener("click", () => stepListenRepeatSentence("prev"));
$("lr-next").addEventListener("click", () => stepListenRepeatSentence("next"));

$("conv-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const txt = $("conv-input").value.trim();
  if (!txt || state.speaking.busy) return;
  $("conv-input").value = "";
  submitConversationTurn({ text: txt });
});
$("conv-input").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("conv-form").requestSubmit(); }
});
$("conv-hint-btn").addEventListener("click", () => submitConversationTurn({ hint: true }));
$("conv-assess-btn").addEventListener("click", assessRoleplay);
$("conv-reset").addEventListener("click", resetScenario);
$("conv-rec-btn").addEventListener("click", triggerConvRecord);
$("conv-stop-btn").addEventListener("click", () => stopActiveRecording(false));

$("diag-refresh").addEventListener("click", refreshDiagnostics);
$("diag-tts-run").addEventListener("click", runDiagTts);
$("diag-stt-rec").addEventListener("click", triggerDiagSttRecord);
$("diag-stt-stop").addEventListener("click", () => stopActiveRecording(false));

checkHealth();
loadAiProviders();
loadModules();
