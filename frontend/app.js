"use strict";

// The frontend knows nothing about specific modules, prompts, policies or models.
// Everything shown comes from the backend API.

const $ = (id) => document.getElementById(id);
const state = { modules: [], module: null, items: [], session: null, busy: false };

/* ---------- helpers ---------- */
async function api(path, options = {}) {
  let resp;
  try {
    resp = await fetch(path, {
      headers: { "Content-Type": "application/json" },
      ...options,
      body: options.body ? JSON.stringify(options.body) : undefined,
    });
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
  for (const c of children) if (c) node.append(c);
  return node;
}

function showBanner(msg) { const b = $("banner"); b.textContent = msg; b.classList.toggle("hidden", !msg); }
function showView(name) {
  for (const v of ["home", "pick", "session"]) $("view-" + v).classList.toggle("hidden", v !== name);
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

/* ---------- health ---------- */
async function checkHealth() {
  const pill = $("status-pill");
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
}

/* ---------- home ---------- */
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
      el("span", { class: "tag", text: m.kind === "interview" ? "Interview" : "Tutor" }),
      el("h3", { text: m.name }),
      el("p", { text: m.description })));
  }
}

async function selectModule(module) {
  state.module = module;
  try {
    const res = await api(`/api/modules/${encodeURIComponent(module.id)}/items`);
    state.items = res.items;
  } catch (e) { showBanner(e.message); return; }
  if (module.allow_item_switching) { await startSession(state.items[0].id); return; }
  $("pick-title").textContent = module.name;
  $("pick-desc").textContent = module.description;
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

async function startSession(itemId) {
  try {
    state.session = await api("/api/sessions", { method: "POST", body: { module_id: state.module.id, item_id: itemId } });
  } catch (e) { showBanner(e.message); return; }
  showBanner("");
  $("session-title").textContent = state.module.name;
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

/* ---------- session rendering ---------- */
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

/* ---------- actions ---------- */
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
    else { $("input").value = text; userNode.remove(); } // let the user retry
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
$("home-link").addEventListener("click", (e) => { e.preventDefault(); if (state.session) leaveSession(); else showView("home"); });

checkHealth();
loadModules();
