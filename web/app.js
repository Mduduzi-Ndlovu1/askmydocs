/* AskMyDocs frontend — vanilla JS, no build step. */
const $ = (sel) => document.querySelector(sel);
const messagesEl = $("#messages");
const welcomeEl = $("#welcome");
const inputEl = $("#questionInput");
const sendBtn = $("#sendBtn");
const modelSelect = $("#modelSelect");
const docListEl = $("#docList");
const docCountEl = $("#docCount");
const healthEl = $("#health");
const healthTextEl = $("#healthText");
const apiKeyInput = $("#apiKeyInput");
const keyBoxEl = $("#keyBox");
const keyStatusEl = $("#keyStatus");

const KEY_STORAGE = "askmydocs_api_key";
const META_LABELS = { help: "Help", document_list: "Guide", smalltalk: "Chat" };

const state = { models: [], defaultModel: "", busy: false, docs: [], apiKey: "", authEnabled: false };

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function formatAnswer(text) {
  return esc(text).replace(/\[(\d+(?:\s*,\s*\d+)*)\]/g, '<span class="cite-ref">[$1]</span>');
}

function autosize() {
  inputEl.style.height = "auto";
  inputEl.style.height = Math.min(inputEl.scrollHeight, 140) + "px";
}

function readStoredKey() {
  try { return sessionStorage.getItem(KEY_STORAGE) || ""; } catch { return ""; }
}

function storeKey(value) {
  try {
    if (value) sessionStorage.setItem(KEY_STORAGE, value);
    else sessionStorage.removeItem(KEY_STORAGE);
  } catch { /* sessionStorage unavailable — keep key in memory only */ }
}

async function api(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (state.apiKey) headers["X-API-Key"] = state.apiKey;
  const res = await fetch(path, { ...options, headers });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new Error(data.detail || `Request failed (${res.status})`);
    err.status = res.status;
    throw err;
  }
  return data;
}

function setHealth(ok, text, offline = false) {
  healthEl.classList.toggle("ok", !!ok);
  healthEl.classList.toggle("off", !!offline);
  healthTextEl.textContent = text;
}

function updateKeyUi() {
  if (!state.authEnabled) {
    keyBoxEl.hidden = true;
    return;
  }
  keyBoxEl.hidden = false;
  if (state.apiKey) {
    keyStatusEl.textContent = "Key saved for this browser session.";
    keyStatusEl.classList.remove("key-error");
  } else {
    keyStatusEl.textContent = "Enter an API key to load documents and ask questions.";
    keyStatusEl.classList.remove("key-error");
  }
}

async function loadReadiness() {
  const el = $("#sysReady");
  try {
    const res = await fetch("/api/ready");
    const data = await res.json().catch(() => ({}));
    el.textContent = res.ok ? `ready · ${(data.checks && Object.keys(data.checks).length) || 0} checks ok` : `not ready (${data.status || res.status})`;
    el.classList.toggle("ready-ok", res.ok);
    el.classList.toggle("ready-off", !res.ok);
  } catch {
    el.textContent = "readiness unknown";
  }
}

function renderSystemCard(h) {
  $("#versionBadge").textContent = `v${h.version || "?"}`;
  const router = h.router || {};
  const routerLabel = router.engine || "unknown";
  $("#sysRouter").textContent = router.typesafe_configured ? `${routerLabel} (TypeSafe)` : routerLabel;
  $("#sysRouter").title = router.typesafe_configured
    ? "TypeSafe System One via jev CLI with local fallback"
    : `jev router sketch page (app/jev/router.jev); deterministic local rules — ${router.typesafe_unavailable_reason || "TypeSafe not configured"}`;
  $("#sysAuth").textContent = h.auth_enabled ? "API key" : "Open (dev mode)";
  $("#sysRate").textContent = `${h.rate_limit_per_minute || "?"} req/min`;
  $("#sysCorpus").textContent = `${h.documents ?? 0} docs · ${h.chunks ?? 0} chunks`;
  state.authEnabled = !!h.auth_enabled;
  updateKeyUi();
}

async function loadHealth() {
  try {
    const h = await api("/api/health");
    state.models = h.models || [];
    state.defaultModel = h.default_model || state.models[0] || "";
    modelSelect.innerHTML = state.models.length
      ? state.models.map((m) => `<option value="${esc(m)}" ${m === state.defaultModel ? "selected" : ""}>${esc(m)}</option>`).join("")
      : `<option value="${esc(state.defaultModel)}">${esc(state.defaultModel || "no model")}</option>`;
    if (h.ollama_available) setHealth(true, `Local model ready · ${state.defaultModel}`);
    else setHealth(false, "Ollama offline — start `ollama serve` with OLLAMA_VULKAN=0", true);
    renderSystemCard(h);
  } catch (e) {
    setHealth(false, "Backend unreachable", true);
  }
}

function renderDocs() {
  docCountEl.textContent = state.docs.length;
  if (!state.docs.length) {
    docListEl.innerHTML = `<li class="muted small">${state.authEnabled && !state.apiKey ? "Enter an API key above to load the workspace documents." : "No documents yet — upload one above."}</li>`;
    return;
  }
  docListEl.innerHTML = state.docs
    .map((d) => `
      <li class="doc-item">
        <div>
          <div class="doc-name">${esc(d.filename)}</div>
          <div class="doc-meta">${esc(d.chunks)} chunks · ${Math.max(1, Math.round(d.chars / 1000))}k chars</div>
        </div>
        <button class="doc-remove" title="Remove document" data-doc="${esc(d.doc_id)}" type="button">✕</button>
      </li>`)
    .join("");
}

async function loadDocs() {
  try {
    const data = await api("/api/documents");
    state.docs = data.documents || [];
    renderDocs();
  } catch (e) {
    state.docs = [];
    docCountEl.textContent = "0";
    if (e.status === 401) {
      docListEl.innerHTML = `<li class="muted small key-error">API key required — enter a valid key in the System card.</li>`;
      if (state.authEnabled) {
        keyStatusEl.textContent = state.apiKey ? "That API key was rejected. Check it and save again." : "Enter an API key to load documents and ask questions.";
        keyStatusEl.classList.add("key-error");
      }
    } else {
      docListEl.innerHTML = `<li class="muted small">${esc(e.message)}</li>`;
    }
  }
}

async function refreshWorkspace() {
  await loadHealth();
  await loadDocs();
  await loadReadiness();
}

async function uploadFiles(files) {
  for (const file of files) {
    const fd = new FormData();
    fd.append("file", file);
    try {
      setHealth(true, `Indexing ${file.name}…`);
      await api("/api/documents", { method: "POST", body: fd });
    } catch (e) {
      addAssistantError(`Could not upload ${file.name}: ${e.message}`);
    }
  }
  await refreshWorkspace();
}

function scrollToBottom() {
  messagesEl.scrollTop = messagesEl.scrollHeight;
}

function hideWelcome() {
  if (welcomeEl) welcomeEl.style.display = "none";
}

function addUserMessage(text) {
  hideWelcome();
  const el = document.createElement("div");
  el.className = "msg user";
  el.innerHTML = `<div class="bubble">${esc(text)}</div>`;
  messagesEl.appendChild(el);
  scrollToBottom();
}

function addAssistantError(text) {
  hideWelcome();
  const el = document.createElement("div");
  el.className = "msg assistant blocked";
  el.innerHTML = `<div class="bubble">${esc(text)}</div>`;
  messagesEl.appendChild(el);
  scrollToBottom();
}

function loadingNode() {
  const el = document.createElement("div");
  el.className = "msg assistant";
  el.innerHTML = `<div class="bubble"><span class="loading"><span class="spinner"></span><span class="loading-label">Routing &amp; retrieving sources…</span></span></div>`;
  messagesEl.appendChild(el);
  scrollToBottom();
  const started = Date.now();
  const label = el.querySelector(".loading-label");
  const timer = setInterval(() => {
    if (label) label.textContent = `Retrieving sources & generating answer… ${((Date.now() - started) / 1000).toFixed(0)}s`;
  }, 1000);
  return { el, stop: () => clearInterval(timer) };
}

function renderAssistant(result, question) {
  hideWelcome();
  const el = document.createElement("div");
  el.className = "msg assistant";
  if (result.flagged) el.classList.add("blocked");
  else if (result.refused) el.classList.add("refused");
  el.dataset.role = "assistant";
  el.dataset.refused = String(!!result.refused);
  el.dataset.flagged = String(!!result.flagged);
  el.dataset.metaKind = result.meta ? (result.meta_kind || "meta") : "";
  el.dataset.intent = (result.route && result.route.intent) || "";
  el.dataset.engine = (result.route && result.route.engine) || "";

  const tags = [];
  if (result.meta) tags.push(`<span class="tag grounded">${esc(META_LABELS[result.meta_kind] || "Guide")}</span>`);
  if (result.sales_pivot && !result.grounded) tags.push(`<span class="tag grounded">Pitch</span>`);
  if (result.flagged) tags.push(`<span class="tag blocked">Guardrail · ${esc(result.injection_flag || "blocked")}</span>`);
  else if (result.refused) tags.push(`<span class="tag refused">Refused</span>`);
  else if (result.grounded) tags.push(`<span class="tag grounded">Grounded</span>`);
  if (result.citation_warning) tags.push(`<span class="tag warn">No citation</span>`);

  const metaBits = [];
  if (result.route && result.route.intent) metaBits.push(`route: ${esc(result.route.intent)} · ${esc(result.route.engine || "?")}`);
  if (result.model) metaBits.push(esc(result.model));
  if (typeof result.latency_ms === "number") metaBits.push(`${Math.round(result.latency_ms)} ms`);
  if (result.retrieved_count) metaBits.push(`${result.retrieved_count} passages retrieved`);
  if (result.completion_tokens) metaBits.push(`${result.completion_tokens} tokens`);

  let citationsHtml = "";
  if (result.citations && result.citations.length) {
    citationsHtml = `<div class="citations">${result.citations
      .map((c) => `
        <div class="citation">
          <div class="c-head">[${c.index}] ${esc(c.filename || c.doc_title)}${c.section ? ` <span class="c-sec">· ${esc(c.section)}</span>` : ""}</div>
          <div class="c-snippet">${esc(c.snippet)}</div>
          <div class="c-score">retrieval score ${Number(c.score || 0).toFixed(3)}</div>
        </div>`)
      .join("")}</div>`;
  }

  el.innerHTML = `
    <div class="bubble">${formatAnswer(result.answer)}</div>
    ${citationsHtml}
    <div class="msg-meta">${tags.join(" ")}<span>${metaBits.join(" · ")}</span><span class="feedback"><button class="fb-btn" type="button" data-rating="up" title="Helpful answer" aria-label="Helpful answer">👍</button><button class="fb-btn" type="button" data-rating="down" title="Not helpful" aria-label="Unhelpful answer">👎</button></span></div>`;

  el._feedback = {
    question,
    intent: (result.route && result.route.intent) || result.meta_kind || "knowledge",
    model: result.model || "",
    request_id: result.request_id || "",
  };
  messagesEl.appendChild(el);
  scrollToBottom();
  return el;
}

async function submitFeedback(btn) {
  const message = btn.closest(".msg.assistant");
  const container = btn.closest(".feedback");
  const payload = message && message._feedback;
  if (!container || !payload || container.dataset.sent) return;
  const rating = btn.dataset.rating;
  const buttons = [...container.querySelectorAll(".fb-btn")];
  buttons.forEach((b) => { b.disabled = true; });
  btn.classList.add("selected");
  try {
    await api("/api/feedback", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        rating,
        question: payload.question,
        intent: payload.intent,
        model: payload.model,
        request_id: payload.request_id,
      }),
    });
    container.dataset.sent = rating;
    const note = document.createElement("span");
    note.className = "fb-thanks";
    note.textContent = "Thanks for the feedback";
    container.appendChild(note);
  } catch (e) {
    buttons.forEach((b) => { b.disabled = false; });
    btn.classList.remove("selected");
    const note = document.createElement("span");
    note.className = "fb-thanks key-error";
    note.textContent = `Feedback failed: ${e.message}`;
    container.appendChild(note);
  }
}

async function ask(question) {
  const q = (question || "").trim();
  if (!q || state.busy) return;
  if (state.authEnabled && !state.apiKey) {
    addAssistantError("API key required — enter your key in the System card on the left, then ask again.");
    return;
  }
  state.busy = true;
  sendBtn.disabled = true;
  addUserMessage(q);
  inputEl.value = "";
  autosize();
  const loader = loadingNode();
  try {
    const result = await api("/api/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: q, model: modelSelect.value || undefined }),
    });
    loader.stop();
    loader.el.remove();
    renderAssistant(result, q);
  } catch (e) {
    loader.stop();
    loader.el.remove();
    if (e.status === 401) addAssistantError("API key missing or invalid — enter a valid key in the System card on the left.");
    else if (e.status === 429) addAssistantError("Rate limit exceeded — wait a moment and try again.");
    else addAssistantError(`Error: ${e.message}`);
  } finally {
    state.busy = false;
    sendBtn.disabled = false;
    inputEl.focus();
  }
}

$("#composer").addEventListener("submit", (e) => {
  e.preventDefault();
  ask(inputEl.value);
});

inputEl.addEventListener("input", autosize);
inputEl.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    ask(inputEl.value);
  }
});

$("#examples").addEventListener("click", (e) => {
  const btn = e.target.closest(".example");
  if (!btn) return;
  inputEl.value = btn.textContent.trim();
  autosize();
  ask(inputEl.value);
});

$("#fileInput").addEventListener("change", (e) => {
  if (e.target.files && e.target.files.length) uploadFiles([...e.target.files]);
  e.target.value = "";
});

const dz = $("#dropzone");
["dragenter", "dragover"].forEach((ev) => dz.addEventListener(ev, (e) => { e.preventDefault(); dz.classList.add("drag"); }));
["dragleave", "drop"].forEach((ev) => dz.addEventListener(ev, (e) => { e.preventDefault(); dz.classList.remove("drag"); }));
dz.addEventListener("drop", (e) => {
  if (e.dataTransfer && e.dataTransfer.files.length) uploadFiles([...e.dataTransfer.files]);
});

docListEl.addEventListener("click", async (e) => {
  const btn = e.target.closest(".doc-remove");
  if (!btn) return;
  const docId = btn.dataset.doc;
  try {
    await api(`/api/documents/${encodeURIComponent(docId)}`, { method: "DELETE" });
    await refreshWorkspace();
  } catch (err) {
    addAssistantError(`Could not remove document: ${err.message}`);
  }
});

$("#resetBtn").addEventListener("click", async () => {
  try {
    await api("/api/reset", { method: "POST" });
    await refreshWorkspace();
  } catch (err) {
    addAssistantError(`Could not reset documents: ${err.message}`);
  }
});

messagesEl.addEventListener("click", (e) => {
  const btn = e.target.closest(".fb-btn");
  if (btn) submitFeedback(btn);
});

async function saveApiKey() {
  const value = (apiKeyInput.value || "").trim();
  state.apiKey = value;
  storeKey(value);
  apiKeyInput.value = "";
  updateKeyUi();
  if (value) {
    keyStatusEl.textContent = "Checking key…";
    await refreshWorkspace();
    if (!keyStatusEl.classList.contains("key-error")) keyStatusEl.textContent = "Key saved for this browser session.";
  } else {
    await refreshWorkspace();
  }
}

$("#saveKeyBtn").addEventListener("click", saveApiKey);
apiKeyInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter") { e.preventDefault(); saveApiKey(); }
});

(async function init() {
  state.apiKey = readStoredKey();
  await loadHealth();
  await loadDocs();
  await loadReadiness();
  inputEl.focus();
  // Expose minimal hooks for Playwright E2E without changing behaviour.
  window.__askmydocs = { ready: true };
})();
