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

const state = { models: [], defaultModel: "", busy: false, docs: [] };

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

async function api(path, options = {}) {
  const res = await fetch(path, options);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || `Request failed (${res.status})`);
  return data;
}

function setHealth(ok, text, offline = false) {
  healthEl.classList.toggle("ok", !!ok);
  healthEl.classList.toggle("off", !!offline);
  healthTextEl.textContent = text;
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
  } catch (e) {
    setHealth(false, "Backend unreachable", true);
  }
}

function renderDocs() {
  docCountEl.textContent = state.docs.length;
  if (!state.docs.length) {
    docListEl.innerHTML = `<li class="muted small">No documents yet — upload one above.</li>`;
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
    docListEl.innerHTML = `<li class="muted small">${esc(e.message)}</li>`;
  }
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
  await loadDocs();
  await loadHealth();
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
  el.innerHTML = `<div class="bubble"><span class="loading"><span class="spinner"></span><span id="loadingLabel">Retrieving sources &amp; generating answer…</span></span></div>`;
  messagesEl.appendChild(el);
  scrollToBottom();
  const started = Date.now();
  const timer = setInterval(() => {
    const label = el.querySelector("#loadingLabel");
    if (label) label.textContent = `Retrieving sources & generating answer… ${((Date.now() - started) / 1000).toFixed(0)}s`;
  }, 1000);
  return { el, stop: () => clearInterval(timer) };
}

function renderAssistant(result) {
  hideWelcome();
  const el = document.createElement("div");
  el.className = "msg assistant";
  if (result.flagged) el.classList.add("blocked");
  else if (result.refused) el.classList.add("refused");
  el.dataset.role = "assistant";
  el.dataset.refused = String(!!result.refused);
  el.dataset.flagged = String(!!result.flagged);

  const tags = [];
  if (result.flagged) tags.push(`<span class="tag blocked">Guardrail · ${esc(result.injection_flag || "blocked")}</span>`);
  else if (result.refused) tags.push(`<span class="tag refused">Refused</span>`);
  else if (result.grounded) tags.push(`<span class="tag grounded">Grounded</span>`);
  if (result.citation_warning) tags.push(`<span class="tag warn">No citation</span>`);

  const metaBits = [];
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
    <div class="msg-meta">${tags.join(" ")}<span>${metaBits.join(" · ")}</span></div>`;
  messagesEl.appendChild(el);
  scrollToBottom();
  return el;
}

async function ask(question) {
  const q = (question || "").trim();
  if (!q || state.busy) return;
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
    renderAssistant(result);
  } catch (e) {
    loader.stop();
    loader.el.remove();
    addAssistantError(`Error: ${e.message}`);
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
    await loadDocs();
  } catch (err) {
    addAssistantError(`Could not remove document: ${err.message}`);
  }
});

$("#resetBtn").addEventListener("click", async () => {
  try {
    await api("/api/reset", { method: "POST" });
    await loadDocs();
  } catch (err) {
    addAssistantError(`Could not reset documents: ${err.message}`);
  }
});

(async function init() {
  await loadHealth();
  await loadDocs();
  inputEl.focus();
  // Expose minimal hooks for Playwright E2E without changing behaviour.
  window.__askmydocs = { ready: true };
})();
