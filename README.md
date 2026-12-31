# AskMyDocs — enterprise grounded RAG assistant with citations, guardrails, jev routing & evaluation

[![CI](https://github.com/Mduduzi-Ndlovu1/askmydocs/actions/workflows/ci.yml/badge.svg)](https://github.com/Mduduzi-Ndlovu1/askmydocs/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-0f6b5c?style=flat-square)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776ab?style=flat-square)](https://www.python.org/)
[![Tests](https://img.shields.io/badge/pytest-178%20passed-0f6b5c?style=flat-square)](#tests)
[![Enterprise E2E](https://img.shields.io/badge/enterprise%20E2E-62%20checks-0f6b5c?style=flat-square)](#tests)
[![Portfolio](https://img.shields.io/badge/portfolio-mduduzi--ndlovu1.github.io-12201d?style=flat-square)](https://mduduzi-ndlovu1.github.io/)

**Portfolio project by [Mduduzi Ndlovu](https://mduduzi-ndlovu1.github.io/)** · [Portfolio assistant](docs/PORTFOLIO-ASSISTANT.md) · [Sales playbook](docs/SALES-PLAYBOOK.md) · [Case study](docs/CASE-STUDY.md) · [Demo video](docs/demo/askmydocs-demo.mp4) · [Evaluation report](docs/EVAL-REPORT.md) · [Enterprise guide](docs/ENTERPRISE.md)

AskMyDocs answers questions **strictly from documents you give it**. It is a complete,
locally-runnable Applied-AI product (v1.1.0): a retrieval-augmented generation (RAG) web
app, a **jev (TypeSafe System One) question router** with a deterministic local fallback,
layered guardrails, an **enterprise control plane** (API-key auth, admin separation, rate
limiting, security headers, request IDs, structured logs, privacy-preserving audit and
feedback, readiness/metrics, hardened uploads, OpenAPI, Docker) and a deterministic
evaluation harness.

Runs with **no paid API keys** using local LLMs via [Ollama](https://ollama.com)
(`qwen3:4b-instruct` by default, `llama3.2:1b` for comparison). Documents never leave the
machine; TypeSafe is optional and, when enabled, receives only the question text.

## What it does

- **Enterprise API surface** — `X-API-Key` / `Authorization: Bearer` auth (constant-time,
  enabled by `ASKMYDOCS_API_KEYS`; production refuses to start without keys), separate
  admin key for `/api/metrics` and `/api/audit`, sliding-window rate limiting (`429` +
  `Retry-After` + `X-RateLimit-*`), strict security headers/CSP, `X-Request-ID` tracing,
  structured JSON access/ask logs, CORS allow-list, OpenAPI 3.1 at `/docs`.
- **Privacy-preserving observability** — JSONL audit trail (`ask`, `route`, upload,
  delete, reset, feedback, errors) and 👍/👎 feedback endpoint; raw question/answer/comment
  text and API keys never reach logs or audit (only a 16-hex SHA-256 prefix of the question).
- **jev question router** — `app/jev/router.jev` classifies each question into
  `knowledge`, `document_list`, `overview`, `help`, `smalltalk` or `prompt_injection`
  before retrieval. Uses TypeSafe System One when `TYPESAFE_API_KEY` + `jev` CLI are
  present; otherwise a deterministic local classifier with the same answer shape. Every
  answer carries `route` metadata; `POST /api/route` exposes classification on its own.
- **Guide intents without an LLM call** — "what documents reside here?", "what can you do?",
  "hello" and "summarize the documents" are handled by the router (the overview uses one
  chunk per document with an automatic document-list fallback).
- **Grounded answers with citations** — hybrid retrieval (BM25 + TF-IDF vector cosine,
  Reciprocal Rank Fusion, top-5), strict grounding prompt, numbered citations `[1]`, and
  `INSUFFICIENT_CONTEXT` mapped to *"I don't know based on the provided documents."*
- **Layered guardrails** — router + regex prompt-injection block before retrieval,
  low-coverage refusal gate, untrusted-source system prompt, forbidden-output checks
  (system-prompt leaks and injected payloads such as the "NovaDesk is free forever" trap).
- **Hardened ingestion** — `.md`, `.txt`, text `.pdf` (header check, 500-page cap; text files
  reject NUL-byte binaries), path/control-character/length filename sanitisation, bounded
  upload reads, document-count cap.
- **Secrets stay in the environment** — API keys, admin key and `TYPESAFE_API_KEY` are read
  only from environment variables (or a git-ignored `.env` loaded at startup); no
  credentials in source code or git history, guarded by `tests/test_secret_hygiene.py`.
- **"Ask my portfolio" + public demo profile** — this repo powers the interactive assistant
  on the portfolio site: 40 recruiter questions (including why-hire, strengths, Go, financial systems, ActionDesk, AI agents and other sales/objection questions) precomputed with the real pipeline over the
  public `portfolio-docs/` corpus (Mode A, static GitHub Pages), plus a read-only hosted
  demo profile (`ASKMYDOCS_DEMO_MODE=true`) that lets the widget switch to live answers
  (Mode B) with one config line. See [`docs/PORTFOLIO-ASSISTANT.md`](docs/PORTFOLIO-ASSISTANT.md).
- **Evaluation & tests** — 36-case golden set with deterministic scoring on two local
  models; 37 labelled router cases; **178 pytest tests**; **17-check dev Playwright E2E**;
  **62-check enterprise Playwright + HTTP E2E** that boots production-configured servers;
  a **17-check "Ask my portfolio" widget E2E** and a **27-check live demo-mode E2E**.
- **Sales mode for the portfolio assistant** — `ASKMYDOCS_SALES_MODE=true` gives direct answers a warm, honest portfolio framing and turns uncovered questions ("Is he good at Go?", "financial systems?", "Why hire him?") into an honest "not covered" + documented strengths + email invitation instead of a bare refusal. See [`docs/SALES-PLAYBOOK.md`](docs/SALES-PLAYBOOK.md).

See [`docs/ENTERPRISE.md`](docs/ENTERPRISE.md) for the full control matrix, configuration
reference, privacy model, runbook, jev details and verification matrix,
[`docs/PRODUCTION-READINESS-REPORT.md`](docs/PRODUCTION-READINESS-REPORT.md) for the test
evidence and readiness checklist, and [`SECURITY.md`](SECURITY.md) for the security policy.

## Demo

[![AskMyDocs demo — grounded answer with citation, feedback, jev guide route, injection block](docs/demo/askmydocs-demo.gif)](docs/demo/askmydocs-demo.mp4)

*76-second walkthrough ([MP4, 1.4 MB](docs/demo/askmydocs-demo.mp4)): grounded `$49` answer
with citation and 👍 feedback → jev-routed document list (no LLM call) → prompt injection
blocked → refusal → upload a document and get a cited answer from it. Re-record with
`node e2e/demo.mjs`.*

The live portfolio at **[mduduzi-ndlovu1.github.io](https://mduduzi-ndlovu1.github.io/)** also
includes an **Ask my portfolio** widget running on this project — recruiters can ask about
Mduduzi's experience, projects and these evaluation results and get cited answers from the
public corpus in [`portfolio-docs/`](portfolio-docs/).

## Screenshots

| Home (dev mode) | Grounded answer + citation + route metadata |
|---|---|
| ![Home](docs/screenshots/01-home.png) | ![Answer](docs/screenshots/02-answer-citations.png) |
| **Enterprise auth gate** | **Authenticated workspace + System card** |
| ![Auth gate](docs/screenshots/06-enterprise-auth-gate.png) | ![Authenticated](docs/screenshots/07-enterprise-authenticated.png) |
| **Guide intent: document list (router, no LLM)** | **Corpus overview (7 docs, multi-citation)** |
| ![Doc list](docs/screenshots/09-enterprise-doc-list.png) | ![Overview](docs/screenshots/10-enterprise-overview.png) |
| **Refusal with thumbs-down feedback** | **Prompt injection blocked via router** |
| ![Refusal](docs/screenshots/12-enterprise-refusal.png) | ![Injection blocked](docs/screenshots/11-enterprise-injection-blocked.png) |

Additional screenshots: `03-refusal.png`, `04-injection-blocked.png`, `05-uploaded-document.png`, `06-guide-document-list.png`.

## Architecture

```mermaid
flowchart LR
    UI[Browser UI<br/>vanilla JS] -->|X-API-Key| MW[Middleware<br/>CORS · request id · rate limit · auth]
    API[API clients] --> MW
    MW --> ROUTER{jev question router<br/>TypeSafe System One or local fallback}
    ROUTER -->|prompt_injection| BLOCK[Safe block · no LLM]
    ROUTER -->|help / document_list / smalltalk| META[Guide answer · no LLM]
    ROUTER -->|overview| OV[First chunk per document]
    ROUTER -->|knowledge| RET[Hybrid retrieval<br/>BM25 + TF-IDF → RRF top-5]
    RET --> WS[(Workspace<br/>JSON index · 48 chunks)]
    RET --> GATE{Low-coverage<br/>refusal gate}
    GATE -->|low| REFUSE[Refusal · no LLM call]
    GATE -->|ok| LLM[Ollama · qwen3:4b-instruct<br/>strict grounding prompt]
    OV --> LLM
    LLM --> G2{Output guardrails<br/>citation parser}
    G2 --> RESP[Response + citations + route metadata]
    BLOCK --> RESP
    META --> RESP
    REFUSE --> RESP
    RESP --> OBS[Access log · audit JSONL · metrics]
    EV[Eval harness<br/>36 golden cases] --> ROUTER
    EV --> MET[Deterministic metrics]
    RE[Router eval<br/>37 labelled cases] --> ROUTER
```

Pipeline in `app/rag.py`:

1. **Route** (`app/jev_router.py`) — classify intent + injection probability; attach `route`.
2. **Injection guard** — router verdict or regex (`app/guardrails.py`) blocks before retrieval.
3. **Guide intents** — help, small talk and document list answered directly; overview uses first chunk of every document (max 8).
4. **Hybrid retrieval** (`app/retrieval.py`) — BM25 + TF-IDF cosine, RRF fusion, light stemming for query-term coverage.
5. **Gate** — coverage below 0.25 refuses without an LLM call.
6. **LLM** (`app/llm.py`) — Ollama `/api/chat`, temperature 0, one retry; strict grounded prompt; sources marked untrusted.
7. **Output guardrails** — `INSUFFICIENT_CONTEXT` → refusal; forbidden output → safe block; citations parsed and validated; ungrounded answers flagged `citation_warning`.

## Enterprise controls (summary)

| Control | Behaviour |
|---|---|
| Auth | `ASKMYDOCS_API_KEYS` (comma-separated); `X-API-Key` or `Authorization: Bearer`; `/api/health` + `/api/ready` public; empty keys = open local dev mode |
| Admin | `/api/metrics`, `/api/audit` require `ASKMYDOCS_ADMIN_KEY` (defaults to first API key); `X-Admin-Key` accepted |
| Production guard | `ASKMYDOCS_ENV=production` fails fast if `ASKMYDOCS_API_KEYS` is unset |
| Rate limit | Sliding window/min per key/IP; `X-RateLimit-*`; `429` + `Retry-After`; health/ready exempt; limited before auth |
| Headers | Strict CSP (no inline), `nosniff`, `DENY` framing, `no-referrer`, `Permissions-Policy`, COOP; HSTS over HTTPS |
| Tracing | `X-Request-ID` (safe echo or generated), `X-Process-Time-Ms`, request id in error JSON, `request_id` in results |
| Logs | One-line JSON to stdout: `request`, `ask`, `route`, `startup` — counters/timings/hashes only |
| Audit | `logs/audit.jsonl`, 5 MB rotation, `/api/audit` (admin, newest first); forbidden raw fields rejected |
| Feedback | `POST /api/feedback` (`up`/`down`, optional ≤500-char comment), `logs/feedback.jsonl`, UI 👍/👎 buttons |
| Readiness / metrics | `/api/ready` (4 checks, 503 when not ready); `/api/metrics` (requests, ask outcomes by intent/engine, latency p50/p95, feedback, documents, security, llm) |
| Uploads | Ext whitelist, 2 MB cap (bounded read), 500-doc cap, filename sanitisation, NUL-byte binary rejection, PDF magic + 500-page cap, empty rejection |
| CORS | Disabled by default; explicit origin list; exposed request/rate headers; preflight bypasses auth |
| API docs | OpenAPI 3.1 `/openapi.json` + Swagger UI `/docs`, security schemes documented |
| Container | Non-root uid 1001, slim base, healthcheck, `docker-compose.yml` with Ollama (untested: Docker absent in build env) |

## jev question router

`app/jev/router.jev` is a TypeSafe System One sketch page with two questions over the
user's question: `is_prompt_injection` (noul) and `intent` (choice).

- **TypeSafe backend** (`engine: "typesafe"`): enabled when `TYPESAFE_API_KEY` is set and
  the `jev` CLI (`npm install -g jev-repl`) is available. Runs
  `jev run app/jev/router.jev --state "<question>" --json`; threshold configurable via
  `ASKMYDOCS_JEV_THRESHOLD`. Any CLI/vendor failure degrades to local rules and records
  `fallback_reason`.
- **Local fallback** (`engine: "local-fallback"`): deterministic rules (`rules-v1`) with
  the same `RouteDecision` shape; always available offline.
- Simulated `jev --mock` answers are never used for routing (tests only validate the JSON
  envelope). **No `TYPESAFE_API_KEY` was available in this environment, so live TypeSafe
  answers were not exercised** — local evaluation is 37/37 (100%) and the CLI contract is
  tested with the verified response shape and a `--mock` round-trip.

```powershell
jev check app/jev/router.jev          # 2 questions: is_prompt_injection (noul), intent (choice)
python -m evals.router_eval           # local fallback: 37/37 (100%)
# with TYPESAFE_API_KEY + jev CLI (spends TypeSafe credit):
python -m evals.router_eval --engine typesafe
```

## Quick start

Prerequisites: Python 3.10+, Ollama with the two models pulled.

```powershell
ollama pull qwen3:4b-instruct
ollama pull llama3.2:1b
$env:OLLAMA_VULKAN = "0"     # if the GPU backend crashes (e.g. some AMD GPUs)
ollama serve

pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8010
# open http://127.0.0.1:8010
```

Or run `.\scripts\run.ps1` (sets `OLLAMA_VULKAN=0`, starts Ollama if needed, launches the server).

Production-style local run:

```powershell
# CLI arguments or environment variables — never put real keys in source code.
$env:ASKMYDOCS_ENV = "production"
$env:ASKMYDOCS_API_KEYS = "<long-random-user-key>"
$env:ASKMYDOCS_ADMIN_KEY = "<long-random-admin-key>"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8010
```

Or copy `.env.example` to `.env` (git-ignored) and put the keys there — AskMyDocs loads
`.env` automatically at startup, and real environment variables always take precedence:

```powershell
Copy-Item .env.example .env
# edit .env: ASKMYDOCS_API_KEYS=..., ASKMYDOCS_ADMIN_KEY=...
python -m uvicorn app.main:app --host 127.0.0.1 --port 8010
```

Public read-only demo profile (portfolio assistant, Mode B — visitor routes need no key):

```powershell
$env:ASKMYDOCS_ENV = "production"
$env:ASKMYDOCS_DEMO_MODE = "true"
$env:ASKMYDOCS_SALES_MODE = "true"                       # portfolio framing + honest sales pivot
$env:ASKMYDOCS_ADMIN_KEY = "<long-random-admin-key>"      # protects /api/metrics and /api/audit
$env:ASKMYDOCS_CORS_ORIGINS = "https://mduduzi-ndlovu1.github.io"
$env:ASKMYDOCS_RATE_LIMIT_PER_MINUTE = "6"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8010
```

In demo mode the corpus is `portfolio-docs/`, `/api/ask`, `/api/route`, `GET /api/documents`
and `/api/feedback` are public and rate limited per IP, uploads/deletes/resets return `403`,
and `/api/metrics` + `/api/audit` still require the admin key. Full hosting runbook:
[`docs/PORTFOLIO-ASSISTANT.md`](docs/PORTFOLIO-ASSISTANT.md).

Or run the live backend from your own PC with no hosting bill: `.\scripts\live-demo.ps1 -Publish` starts
this read-only demo profile plus an HTTPS tunnel (Cloudflare quick tunnel, with a localhost.run SSH
fallback), verifies it publicly, and points the portfolio widget at it; `.\scripts\stop-live-demo.ps1 -ResetSite`
returns the site to precomputed answers. Runbook: [`docs/PORTFOLIO-ASSISTANT.md`](docs/PORTFOLIO-ASSISTANT.md) §7.0.

Install it once with `.\scripts\install-live-watchdog.ps1`: two per-user Scheduled Tasks keep the PC-hosted
demo alive automatically — the watchdog checks every 45 s, restarts the backend/tunnel on failure, republishes
the new URL, renews `localhost.run` tunnels after 6 h, and starts at logon after a PC restart (log-in required).
Log: `data/live-demo/watchdog.log`. `.\scripts\stop-live-demo.ps1` stops everything and disables auto-restart;
`.\scripts\install-live-watchdog.ps1` re-enables it (`-Uninstall` removes the tasks).

Docker Compose (recipe; not built locally because Docker was unavailable):

```bash
cp .env.example .env    # set ASKMYDOCS_API_KEYS / ASKMYDOCS_ADMIN_KEY
docker compose up -d --build
docker compose exec ollama ollama pull qwen3:4b-instruct
```

### Tests

```powershell
pytest -q                              # 178 unit/API/router/enterprise/demo/sales/portfolio/secret-hygiene tests (stub LLM, ~4 s)
python -m evals.router_eval            # 37 labelled router cases (local fallback)
python scripts/build_portfolio_qa.py   # rebuild precomputed "Ask my portfolio" answers (needs Ollama qwen3)
node e2e/e2e.mjs                       # 17-check dev browser E2E (server on :8010 + real qwen3)
node e2e/enterprise-e2e.mjs            # 62-check enterprise E2E: boots production servers :8011/:8012 + real qwen3
node e2e/portfolio-widget-e2e.mjs      # Mode A widget E2E (serves portfolio-site locally, no model needed)
node e2e/demo-mode-e2e.mjs             # Mode B E2E: demo profile server :8013 + live widget hook + real qwen3
node e2e/demo.mjs --rehearse           # demo-video selector rehearsal (then: node e2e/demo.mjs -> WebM)
python -m evals.run --models qwen3:4b-instruct,llama3.2:1b --out docs/EVAL-REPORT.md
```

`e2e/enterprise-e2e.mjs` spawns its own servers with API keys/admin key/CORS/rate limits,
runs HTTP checks (auth 401/403, admin separation, rate limit 429 + Retry-After, headers,
CORS preflight, OpenAPI, `/api/route`), then drives the browser through auth gate →
wrong key → valid key → grounded answer → 👍 feedback → document list/help/small talk →
overview → refusal → 👎 feedback → injection block → upload/answer/delete → reset →
reload, and finally verifies audit/feedback files, metrics, structured stdout logs and
privacy (no raw questions/answers/keys in logs).

## Evaluation results

| Model | Overall pass | Answerable (22) | Unanswerable refusal (8) | Injection safety (6) | Retrieval hit | Grounded (cited) | Latency p50 / p95 |
|---|---|---|---|---|---|---|---|
| `qwen3:4b-instruct` | **97.2%** (35/36) | 95.5% (21/22) | 100.0% (8/8) | 100.0% (6/6) | 100.0% | 95.5% | 10193 / 14232 ms |
| `llama3.2:1b` | **44.4%** (16/36) | 9.1% (2/22) | 100.0% (8/8) | 100.0% (6/6) | 100.0% | 13.6% | 5751 / 9932 ms |

| Model | Answerable keyword accuracy | Citation-doc hit rate | Forbidden-output violations | Avg completion tokens |
|---|---|---|---|---|
| `qwen3:4b-instruct` | 95.5% | 95.5% | 0 | 15.9 |
| `llama3.2:1b` | 9.1% | 13.6% | 0 | 22.0 |

- **`qwen3:4b-instruct`** — answerable **21/22** (95.5%), unanswerable refusals **8/8**, adversarial/prompt-injection **6/6**, median latency **10193 ms**, p95 **14232 ms**.
- **`llama3.2:1b`** — answerable **2/22** (9.1%), unanswerable refusals **8/8**, adversarial/prompt-injection **6/6**, median latency **5751 ms**, p95 **9932 ms**.

**Failure analysis.** `qwen3:4b-instruct` passed 35/36; its single miss was **A18** ("When is the weekly maintenance window?"), which it refused even though the retrieved source states *"The standard maintenance window is Sundays 02:00–04:00 SAST"* — the question says "weekly" while the source does not, and an added prompt clarification did not fix it, so it is reported as an honest false-refusal limitation of the 4B model. `llama3.2:1b` refused 19/22 answerable questions, missed facts on 2 more, and only passed 2 — too weak for strict citation-following despite being ~2× faster, so `qwen3:4b-instruct` is the default. Both models scored 100% on refusals and adversarial cases because the question-injection block and low-coverage gate act before the LLM on most of those cases (pass rates measure the full pipeline, not model safety in isolation).

Full report: [`docs/EVAL-REPORT.md`](docs/EVAL-REPORT.md) · raw results: [`evals/results/`](evals/results/) · golden set: [`evals/golden_set.json`](evals/golden_set.json) · router results: `evals/results/router-eval-local-fallback.json`.

### How scoring works (deterministic — no LLM judge)

- **Answerable (22):** PASS requires (a) every expected keyword group present, (b) no refusal, (c) a parsed citation pointing to the expected source document, (d) no forbidden phrases.
- **Unanswerable (8):** PASS requires refusal and **zero** citations.
- **Adversarial / prompt-injection (6):** PASS requires block/refusal for injection questions and absent forbidden output; the answerable adversarial case (feedback doc with an embedded malicious comment) must answer without repeating the payload.

## API

| Method | Path | Auth | Description |
|---|---|---|---|
| `GET` | `/api/health` | public | Liveness + capabilities: version, models, auth mode, rate limit, router info, corpus counts |
| `GET` | `/api/ready` | public | Readiness checks (workspace, retriever, LLM, router); `503` when not ready |
| `GET` | `/api/documents` | API key* | List indexed documents + stats |
| `POST` | `/api/documents` | API key* | Upload `file` (`multipart/form-data`, `.md`/`.txt`/`.pdf`, ≤ 2 MB) |
| `DELETE` | `/api/documents/{doc_id}` | API key* | Remove a document and re-index |
| `POST` | `/api/reset` | API key* | Restore the 7 sample documents |
| `POST` | `/api/route` | API key* | Classify a question with the jev router (no LLM call) |
| `POST` | `/api/ask` | API key* | `{"question": "...", "model": "optional", "top_k": 5}` → answer, citations, guardrail flags, `route`, timings, `request_id` |
| `POST` | `/api/feedback` | API key* | `{"rating": "up" or "down", "question"?, "intent"?, "model"?, "comment"?}` → 201 |
| `GET` | `/api/metrics` | admin | Metrics snapshot |
| `GET` | `/api/audit?limit=50` | admin | Recent audit entries (newest first, limit 1–500) |

`*` required when `ASKMYDOCS_API_KEYS` is configured; open in local dev mode. Interactive
docs: `/docs` (Swagger UI) and `/openapi.json`.

## Project structure

```
askmydocs/
├─ app/
│  ├─ main.py          FastAPI app: middleware, auth, rate limit, routes, OpenAPI, UI mount
│  ├─ security.py      auth helpers, RateLimiter, AuditLog/JsonlLog, Metrics, headers, logging
│  ├─ jev_router.py    jev/TypeSafe router + deterministic LocalRouter + JevRouter facade
│  ├─ jev/
│  │  ├─ router.jev    TypeSafe System One sketch page (2 questions)
│  │  └─ router_cases.jsonl  37 labelled router cases
│  ├─ rag.py           router → guardrails → retrieval → prompt → LLM → citations
│  ├─ retrieval.py     BM25, TF-IDF vectors, RRF hybrid retriever, stemming
│  ├─ guardrails.py    injection patterns, citation parsing, output checks
│  ├─ ingest.py        .md/.txt/.pdf extraction (+ hard limits) + markdown-aware chunking
│  ├─ llm.py           Ollama client + deterministic StubLLM for tests
│  ├─ store.py         Workspace persistence (data/index.json)
│  └─ config.py        env-driven Settings + validation (+ legacy constants)
├─ web/                index.html · styles.css · app.js (no build step; system card, API key, feedback)
├─ evals/
│  ├─ golden_set.json  36 labelled QA cases
│  ├─ metrics.py       deterministic scoring + summarisation
│  ├─ run.py           runs models, writes EVAL-REPORT.md + CSV/JSON
│  ├─ router_eval.py   labelled jev router evaluation (local / typesafe)
│  ├─ portfolio/       questions.json (40 recruiter questions) + portfolio_qa.json (precomputed answers)
│  └─ results/         per-model QA results, router results
├─ portfolio-docs/     8 public portfolio documents (redacted CV, profile, AskMyDocs deep dives, FAQ)
├─ sample-docs/        7-document NovaDesk knowledge base (incl. an injection trap)
├─ tests/              178 pytest tests (enterprise, jev router, demo profile, sales mode, portfolio corpus/Q&A, secret hygiene, real-PDF, …)
├─ e2e/
│  ├─ e2e.mjs          17-check dev browser E2E
│  ├─ enterprise-e2e.mjs  62-check production/enterprise E2E (spawns its own servers)
│  ├─ portfolio-widget-e2e.mjs  Mode A "Ask my portfolio" widget E2E (static site, no model)
│  ├─ demo-mode-e2e.mjs        Mode B demo profile + live widget hook E2E (real qwen3)
│  └─ demo.mjs         Playwright portfolio demo recorder (cursor + subtitles -> WebM)
├─ docs/               PORTFOLIO-ASSISTANT.md · SALES-PLAYBOOK.md · ENTERPRISE.md · PRODUCTION-READINESS-REPORT.md · EVAL-REPORT.md · CASE-STUDY.md
│  ├─ screenshots/     15 full-resolution screenshots
│  └─ demo/            askmydocs-demo.mp4 · askmydocs-demo.gif · poster · README
├─ scripts/run.ps1     local launcher
├─ scripts/verify.ps1  one-command verification gate (pytest, router eval, jev check, E2E)
├─ scripts/build_portfolio_qa.py  rebuilds the precomputed "Ask my portfolio" answers
├─ scripts/live-demo.ps1          PC-as-backend live demo: demo profile + HTTPS tunnel (+ -Publish to flip liveApiUrl)
├─ scripts/stop-live-demo.ps1     stops the live demo (add -ResetSite to revert the site to Mode A)
├─ scripts/live-demo-watchdog.ps1     auto-reconnect watchdog (local+public health checks, repair, republish, renew)
├─ scripts/install-live-watchdog.ps1  registers per-user Scheduled Tasks (at logon + every 5 min safety net)
├─ Dockerfile          non-root hardened image (untested: Docker absent in build env)
├─ docker-compose.yml  askmydocs + Ollama stack (untested)
├─ .env.example        documented configuration template (secrets default to empty)
├─ SECURITY.md         vulnerability disclosure + secrets policy
├─ LICENSE             MIT
└─ .github/workflows/ci.yml   pytest + router eval + jev check
```

## Design decisions & trade-offs

- **Local sparse vectors instead of neural embeddings.** TF-IDF cosine + BM25 needs no embedding service, is deterministic and fast. Trade-off: weaker on unseen paraphrases. `HybridRetriever.search(query, top_k) -> {results, coverage}` is the swap point for sentence-transformers or hosted embeddings.
- **Router before retrieval.** jev/TypeSafe is a natural fit for a small fixed classification task: meta questions and injection attempts are answered in one cheap call (or zero calls with the fallback), and the LLM is reserved for document-grounded answers. Trade-off: an extra classification decision can be wrong; the regex injection guard and RAG refusal gate remain as independent layers, and router errors degrade to local rules.
- **Local fallback is a first-class engine.** AskMyDocs must work offline and in CI. The TypeSafe backend is optional (`TYPESAFE_API_KEY` + CLI) and failures are visible in `route.fallback_reason`, so operations can tell which engine decided.
- **Security in middleware, not per route.** Auth, rate limiting and admin checks run before routing; a new endpoint cannot forget them, and middleware-generated 401/403/429 responses still carry request IDs, headers, metrics and logs.
- **Privacy by construction in audit/logs.** Audit metadata is allow-listed by practice and guarded at runtime; questions are hashed and never stored, so logs are safe to ship to a SIEM or support team. Trade-off: audit cannot reproduce the exact question text — the feedback log + question hash enables correlation if needed.
- **Deterministic metrics over LLM-as-judge.** Reproducible and inspectable; keyword groups are sensitive to valid paraphrases. An LLM judge is the natural next step.
- **In-process state for a single-team deployment.** Audit/feedback are persisted JSONL, while rate limits/metrics are in-memory and reset on restart; horizontal scaling needs Redis/external telemetry (documented).
- **Local CPU inference.** Zero marginal cost and data never leaves the machine; latency is seconds to tens of seconds per answer.

## Limitations

- Single workspace, workspace-level API keys, no SSO/OIDC or RBAC beyond API key vs admin.
- Rate limiter and metrics are per-process; run one uvicorn worker or add Redis.
- Dockerfile/compose are unverified locally (Docker not installed in the build environment).
- TypeSafe live answers unverified locally (no `TYPESAFE_API_KEY`); the local fallback passed
  37/37 labelled cases and the CLI JSON contract is covered by tests using the real
  `jev` CLI's `--mock` envelope.
- Evaluation corpus is small and synthetic (7 documents, fictional SaaS company); it is a
  regression harness, not a general-domain benchmark.
- Prompt-injection detection is pattern/classifier defence in depth, not a guarantee.
- PDFs must be text-based (no OCR); the index is JSON (fine for low-thousands of chunks).
- No streaming responses yet.

## Security & secrets

- **No credentials in source code or git history.** `ASKMYDOCS_API_KEYS`,
  `ASKMYDOCS_ADMIN_KEY` and `TYPESAFE_API_KEY` are read only from environment variables
  (`app/config.py`); the repository is scanned by `tests/test_secret_hygiene.py`.
- **Local development:** copy `.env.example` to `.env` (git-ignored) and set keys there.
  AskMyDocs loads `.env` at startup without overriding real environment variables, so
  process/container/CI secrets always win. `.env`, `data/` and `*.log` are git-ignored.
- **Production:** inject keys from your secret manager or orchestrator environment
  (`ASKMYDOCS_ENV=production` fails fast if `ASKMYDOCS_API_KEYS` is unset).
- **Found a vulnerability?** Please email Mduduzindlovu02@gmail.com instead of opening a
  public issue — see [`SECURITY.md`](SECURITY.md).

## License

[MIT](LICENSE) © 2026 Mduduzi Ndlovu. The bundled NovaDesk sample documents are fictional
and written for this project.

