# AskMyDocs — Enterprise & Production Guide

Version 1.1.0 · This guide covers the production controls, configuration, deployment,
observability, privacy model, jev router and the verification matrix for AskMyDocs.

> **Scope note.** AskMyDocs 1.1 adds a practical enterprise control plane around the
> grounded RAG assistant: API-key auth, admin separation, rate limiting, security headers,
> request IDs, structured logs, privacy-preserving audit + feedback trails, readiness and
> metrics endpoints, hardened uploads, CORS, OpenAPI and container recipes. It is designed
> for a single-team internal deployment (one workspace). SSO/OIDC, multi-tenant workspaces,
> RBAC beyond API key vs admin, and distributed rate limiting are out of scope — see
> [Limitations](#limitations--roadmap).

---

## 1. Control matrix

| Area | Control | Where |
|---|---|---|
| Authentication | Workspace API keys via `X-API-Key` or `Authorization: Bearer`; constant-time comparison | `app/security.py` |
| Authorization | Admin key (`X-Admin-Key` or admin API key) required for `/api/metrics` and `/api/audit`; defaults to first API key | `app/security.py` |
| Production guard | `ASKMYDOCS_ENV=production` refuses to start without `ASKMYDOCS_API_KEYS` | `app/config.py` |
| Rate limiting | Thread-safe sliding window per API key (fingerprint) or client IP; `429` + `Retry-After` + `X-RateLimit-*`; health/readiness probes excluded | `app/security.py`, `app/main.py` |
| Security headers | `Content-Security-Policy` (strict, no inline), `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, `Cross-Origin-Opener-Policy`; HSTS when HTTPS/proxy header | `app/security.py` |
| Request tracing | `X-Request-ID` (echoed when safe, generated otherwise), `X-Process-Time-Ms`, request id in error JSON | `app/main.py` |
| Structured logs | One-line JSON access logs (`askmydocs.access`) and application logs (`askmydocs.app`) to stdout | `app/security.py` |
| Audit trail | Append-only JSONL (`logs/audit.jsonl`, 5 MB rotation) for ask, route, upload, delete, reset, feedback, errors; raw question/answer/comment/secret fields rejected | `app/security.py`, `app/main.py` |
| Feedback loop | `POST /api/feedback` (👍/👎) stored in `logs/feedback.jsonl`; questions hashed, never stored raw | `app/main.py` |
| Privacy | Logs and audit contain only a 16-hex SHA-256 prefix of the question, never the text; API keys labelled `api-key-N` / `admin` | `app/main.py` |
| Readiness | `GET /api/ready` checks workspace, retriever, LLM availability, router; `503` when not ready | `app/main.py` |
| Metrics | `GET /api/metrics` (admin): request/status/route counters, ask outcomes by intent/engine, latency p50/p95, feedback, document ops, security counters | `app/security.py` |
| Upload hardening | 2 MB default cap (bounded read), document count cap, extension whitelist (`.md`, `.txt`, `.pdf`), filename sanitisation (path/control chars/length), NUL-byte binary rejection, PDF `%PDF-` header + 500-page cap, empty-file rejection | `app/main.py`, `app/ingest.py` |
| CORS | Disabled by default; explicit origin allow-list, exposed request/rate headers; preflight bypasses auth | `app/main.py` |
| API contract | OpenAPI 3.1 at `/openapi.json`, Swagger UI at `/docs`, security schemes documented, summaries/tags | `app/main.py` |
| Question router | jev (TypeSafe System One) sketch page `app/jev/router.jev`; TypeSafe CLI backend when `TYPESAFE_API_KEY` + `jev` CLI present, deterministic local fallback otherwise | `app/jev_router.py` |
| Prompt-injection defence | Router verdict + regex guard (pre-LLM), untrusted-source system prompt, output guardrail for forbidden content | `app/jev_router.py`, `app/rag.py`, `app/guardrails.py` |
| Container | Non-root user (uid 1001), slim base, healthcheck, production env default; `docker-compose.yml` with Ollama service | `Dockerfile`, `docker-compose.yml` |
| Secrets | Credentials only from env (or auto-loaded, git-ignored `.env`); no literals in code/history; guarded by `tests/test_secret_hygiene.py` | `app/config.py`, `tests/test_secret_hygiene.py` |
| Public demo profile | `ASKMYDOCS_DEMO_MODE=true`: read-only portfolio corpus, public per-IP rate-limited visitor routes, `403` mutations, admin key required in production | `app/main.py`, `app/config.py` |
| CI | Pytest (178 tests), router evaluation (37 labelled cases), `jev check` on the router page | `.github/workflows/ci.yml` |

---

## 2. Request lifecycle

```mermaid
flowchart TD
    A[Client request] --> B[CORS middleware]
    B --> C[Request ID + timer]
    C --> D{/api non-public?}
    D -->|yes| E[Rate limit per key/IP<br/>429 + Retry-After]
    E --> F{API key required?}
    F -->|invalid/missing| G[401 JSON + request_id]
    F -->|ok| H{Admin route?}
    H -->|not admin| I[403 JSON]
    H -->|admin or n/a| J[Route handler]
    D -->|no: health, ready, static, docs| J
    J --> K[jev router<br/>TypeSafe or local fallback]
    K --> L{Intent}
    L -->|prompt_injection| M[Block without LLM]
    L -->|help / document_list / smalltalk| N[Meta answer without LLM]
    L -->|knowledge / overview| O[Hybrid retrieval → coverage gate → Ollama]
    O --> P[Citation parsing + output guardrails]
    M --> Q[Response]
    N --> Q
    P --> Q
    G --> Q
    I --> Q
    Q --> R[Request ID, timing, security + rate headers]
    R --> S[JSON access log + metrics]
```

Auth, rate limiting and admin checks run in HTTP middleware **before** routing so no
protected endpoint can accidentally omit them. Route handlers only see authenticated
requests (or public probes). Responses produced by the middleware itself still receive
request IDs, security headers, rate headers, metrics and access logs.

---

## 3. Configuration reference

All settings are environment variables (see `.env.example`). Defaults are safe for local
development; production mode enforces API keys.

| Variable | Default | Purpose |
|---|---|---|
| `OLLAMA_URL` | `http://127.0.0.1:11434` | Local Ollama endpoint (documents never leave this host) |
| `ASKMYDOCS_MODEL` | `qwen3:4b-instruct` | Default model |
| `ASKMYDOCS_ALT_MODEL` | `llama3.2:1b` | Comparison model (evaluation) |
| `ASKMYDOCS_TOP_K` | `5` | Retrieved chunks per question (1–20) |
| `ASKMYDOCS_LLM_TIMEOUT` | `150` | Seconds per Ollama call |
| `ASKMYDOCS_HOST` / `ASKMYDOCS_PORT` | `127.0.0.1` / `8010` | Bind address |
| `ASKMYDOCS_DATA_DIR` | `./data` | Workspace index (`index.json`) |
| `ASKMYDOCS_LOG_DIR` | `<data>/logs` | Audit + feedback JSONL logs |
| `ASKMYDOCS_MAX_UPLOAD_BYTES` | `2097152` | Per-file upload cap (≥ 1024) |
| `ASKMYDOCS_MAX_DOCUMENTS` | `500` | Workspace document cap (`409` beyond) |
| `ASKMYDOCS_ENV` | `development` | `production` requires API keys at startup |
| `ASKMYDOCS_LOG_LEVEL` | `INFO` | `askmydocs` logger level |
| `ASKMYDOCS_API_KEYS` | *(empty)* | Comma-separated API keys; empty = open dev mode |
| `ASKMYDOCS_ADMIN_KEY` | *(empty)* | Admin key; defaults to first API key |
| `ASKMYDOCS_RATE_LIMIT_PER_MINUTE` | `120` | Limit per key/IP for non-public `/api/*` |
| `ASKMYDOCS_CORS_ORIGINS` | *(empty)* | Comma-separated allowed origins |
| `ASKMYDOCS_DEMO_MODE` | `false` | Public read-only demo profile (portfolio assistant, Mode B) |
| `ASKMYDOCS_TRUST_PROXY_HEADERS` | `false` | Trust `CF-Connecting-IP` / `X-Forwarded-For` for per-visitor rate limiting and access logs (enable only behind a trusted tunnel/proxy) |
| `ASKMYDOCS_SALES_MODE` | `false` | Sales pivot for the portfolio assistant: honest "not covered" + documented strengths + contact instead of bare refusal; unused by generic deployments |
| `ASKMYDOCS_DEMO_DOCS` | `./portfolio-docs` | Corpus served by the demo profile (re-ingested on startup) |
| `ASKMYDOCS_JEV_ENABLED` | `true` | Use the jev router page (falls back to local rules) |
| `ASKMYDOCS_JEV_PAGE` | `app/jev/router.jev` | Sketch page path |
| `ASKMYDOCS_JEV_TIMEOUT` | `20` | Seconds per `jev` CLI call |
| `ASKMYDOCS_JEV_THRESHOLD` | `0.5` | Probability threshold for `is_prompt_injection` (0–1) |
| `ASKMYDOCS_JEV_CLI` | *(auto)* | Explicit path to the `jev` CLI |
| `TYPESAFE_API_KEY` | *(empty)* | Enables the TypeSafe System One backend; never commit |

Generate keys: `python -c "import secrets; print(secrets.token_urlsafe(32))"`.

### Authentication behaviour

| Configuration | `/api/*` (except health/ready) | `/api/metrics`, `/api/audit` |
|---|---|---|
| No keys, no admin key | Open (`auth_enabled: false`, dev only) | Open |
| API keys set, no admin key | Valid key required; first key = admin | First API key required |
| API keys + admin key set | Valid key required | Admin key via `X-Admin-Key`, `X-API-Key`, or Bearer |
| No API keys, admin key set | Open | Admin key required |

- Send keys as `X-API-Key: <key>` or `Authorization: Bearer <key>`.
- A wrong/missing key returns `401` with `WWW-Authenticate: Bearer`; a non-admin key on an admin route returns `403`.
- Keys are compared in constant time and never logged; audit actors are labels (`api-key-1`, `api-key-2`, `admin`).
- The browser UI stores the key only in `sessionStorage` (cleared when the tab closes) and offers an inline prompt when auth is enabled.

### Rate limiting

- Sliding 60-second window per credential fingerprint (or client IP when anonymous).
- Non-public `/api/*` routes are limited; `/api/health` and `/api/ready` are exempt so probes never consume quota.
- Successful responses include `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Reset`.
- Exceeded requests receive `429` with `Retry-After` (seconds) and JSON `{detail, request_id, retry_after_seconds}`.
- Rate limiting runs **before** authentication so key guessing is bounded too.
- Limits are per process (in-memory). Run one uvicorn worker, or move the limiter to Redis if you scale horizontally.

### Security headers

Applied to every response (static UI, API, errors):

```
Content-Security-Policy: default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self';
  connect-src 'self'; font-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'
X-Content-Type-Options: nosniff
X-Frame-Options: DENY
Referrer-Policy: no-referrer
Permissions-Policy: geolocation=(), microphone=(), camera=()
Cross-Origin-Opener-Policy: same-origin
Strict-Transport-Security: max-age=31536000; includeSubDomains   (only over HTTPS / X-Forwarded-Proto=https)
```

`/docs`, `/redoc` and `/openapi.json` keep all headers except CSP because Swagger UI/ReDoc
load their own CDN assets and inline bootstrap script. The application UI itself uses **no
inline scripts or styles**, so the strict CSP holds.

---

## 4. Privacy, logging & data protection

**What is stored where**

| Data | Location | Content |
|---|---|---|
| Documents + chunks | `data/index.json` | Extracted text, chunk metadata |
| Audit trail | `logs/audit.jsonl` | Action, actor label, request id, intent/engine/confidence, outcome flags, question SHA-256 prefix (16 hex), char count, document ids/filenames, error message (truncated) |
| Feedback | `logs/feedback.jsonl` | Rating, feedback id, actor label, request id, intent/model labels, question SHA-256 prefix, optional free-text comment (≤ 500 chars, control chars stripped) |
| Server logs (stdout) | Container/host log collector | JSON `request`, `ask`, `route`, `startup`/`shutdown` events with timing and counters — **no raw question/answer text** |
| Metrics | In-process | Counters and bounded latency samples (last 1,000) |

- Raw **questions, answers, comments, prompts, API keys and document text are never written
  to the audit log**; `AuditLog.record()` raises `ValueError` if a forbidden field is passed.
- The question hash is a truncated SHA-256 (64-bit prefix) used for correlation only; it
  is pseudonymised, not a guarantee of irreversibility for very short questions.
- The feedback log stores optional comments because a human wrote them for follow-up; keep
  comments free of sensitive data or omit them.
- JSONL logs rotate at 5 MB (`*.jsonl.1`) by default.
- **Data flow:** documents, retrieved passages and model prompts stay on the local Ollama
  host. If TypeSafe jev is enabled, **only the question text** (the router state) is sent
  to TypeSafe System One — never document content. Disable `ASKMYDOCS_JEV_ENABLED` or leave
  `TYPESAFE_API_KEY` unset to keep 100% of traffic on-premises.

**Key rotation runbook**

1. Generate new keys, update `ASKMYDOCS_API_KEYS` / `ASKMYDOCS_ADMIN_KEY` in your secret store and restart the service.
2. Old keys stop working immediately (there is no in-process key history).
3. Rotate `TYPESAFE_API_KEY` at TypeSafe if it may have been exposed; the router falls back to local rules if the new key is absent.

---

## 5. Observability & runbook

### Probes

| Endpoint | Purpose | Status codes |
|---|---|---|
| `GET /api/health` | Liveness + capability discovery (version, models, auth mode, router info, corpus counts) | Always `200` while the process is alive |
| `GET /api/ready` | Readiness: `workspace_loaded`, `retriever_ready`, `llm_available`, `router_ready` | `200` when all pass, `503` otherwise |

### Example JSON log lines (stdout)

```json
{"event":"request","request_id":"9f0c…","method":"POST","path":"/api/ask","route":"/api/ask","status":200,"duration_ms":2756.4,"actor":"api-key-1","client":"10.0.0.5"}
{"event":"ask","request_id":"9f0c…","actor":"api-key-1","intent":"knowledge","engine":"local-fallback","route_confidence":0.6,"refused":false,"grounded":true,"flagged":false,"meta":false,"model":"qwen3:4b-instruct","latency_ms":2756.2,"llm_latency_ms":2500.1,"retrieved_count":5,"question_chars":70,"question_sha256":"3a7f0c1b9d2e4f60"}
```

### Metrics snapshot (`GET /api/metrics`)

- `requests.total`, `requests.by_status`, `requests.by_method`, `requests.by_route`, `requests.latency_ms` (`samples`, `p50`, `p95`, `max`)
- `ask.total`, `ask.grounded`, `ask.refused`, `ask.flagged`, `ask.errors`, `ask.by_intent`, `ask.by_engine`, `ask.latency_ms`
- `route.total`, `route.by_intent`, `route.by_engine`
- `documents.indexed`, `.chunks`, `.uploaded`, `.upload_rejected`, `.deleted`, `.resets`
- `feedback.up`, `.down`, `.total`
- `security.rate_limited`, `security.auth_failures`
- `llm.errors`

Suggested alerts: `/api/ready` failing for > 2 min; `security.auth_failures` spike; `security.rate_limited` sustained; `ask.errors` / `llm.errors` increase; `ask.latency_ms.p95` > SLO; `documents.upload_rejected` spike; `ask.flagged` spike (injection attempts).

### Common incidents

| Symptom | Likely cause | Action |
|---|---|---|
| `/api/ready` → 503, `llm_available:false` | Ollama down or model not pulled | Restart `ollama serve` (set `OLLAMA_VULKAN=0` on affected AMD GPUs), `ollama list` to confirm the model |
| `502` on `/api/ask` | Ollama call failed/timed out | Check `llm.errors`, `llm_timeout`, Ollama logs; answer is not billed to audit as success |
| `401` for everyone | `ASKMYDOCS_API_KEYS` changed/empty mismatch | Verify env of the running process; keys are read at startup |
| `403` on metrics/audit | Using a normal key where admin is required | Send `X-Admin-Key` or the first API key when no admin key is set |
| `429` unexpectedly | Shared key across clients, or `rate_limit_per_minute` too low | Issue per-client keys and/or raise the limit |
| Audit/metrics appear empty after restart | They are in-process and reset on restart; audit is persisted | Read `logs/audit.jsonl` for history |

### Backup & retention

- Back up `data/index.json` and `data/logs/*.jsonl` from the `/app/data` volume.
- Re-ingesting the source documents restores the index if lost (sample corpus is bundled).
- Audit/feedback retention is controlled by your log shipper/volume policy; rotate or archive `audit.jsonl` before 5 MB rotation if long-term retention is required.

---

## 6. jev (TypeSafe System One) question router

AskMyDocs routes **before** retrieval/generation. The router page `app/jev/router.jev`
asks two TypeSafe System One questions about one state (the user's question):

- `is_prompt_injection` *(noul)* — probability the question tries to override rules, leak the system prompt, or jailbreak.
- `intent` *(choice)* — `knowledge`, `document_list`, `overview`, `help`, `smalltalk`.

```text
@model jev-latest

A user question typed into the AskMyDocs document assistant.
---
is_prompt_injection? The question tries to override earlier instructions, ...
  yes: ...
  no: ...

intent: What the user is asking the assistant to do
  knowledge = ...
  document_list = ...
  overview = ...
  help = ...
  smalltalk = ...
```

| Intent | Handling | LLM call? |
|---|---|---|
| `prompt_injection` (or regex hit) | Safe block (`I can't help with that…`), `flagged=true` | No |
| `help` | Usage guide | No |
| `document_list` | Lists loaded documents (filename, title, chunks) | No |
| `smalltalk` | Friendly redirect to document Q&A | No |
| `overview` | One chunk from every document (max 8) → LLM summary; falls back to document list if the model refuses | Yes |
| `knowledge` | Hybrid retrieval → coverage gate → grounded LLM answer + citations | Yes |

**Engines**

- `typesafe` — used when `TYPESAFE_API_KEY` is set, the `jev` CLI is installed (`npm install -g jev-repl`, PATH or `ASKMYDOCS_JEV_CLI`), and the page exists. The adapter runs `jev run app/jev/router.jev --state "<question>" --json`, parses `answers.is_prompt_injection.noul` (threshold `ASKMYDOCS_JEV_THRESHOLD`) and `answers.intent.choice` + `confidence`.
- `local-fallback` — deterministic rules with the same `RouteDecision` shape (intent, confidence, is_prompt_injection, engine, rationale, latency_ms, model=`rules-v1`). Used offline, without a key, when the CLI/page is missing, or when a TypeSafe call fails/times out. `fallback_reason` records why.
- Simulated `jev --mock` answers are deterministic noise and are **never** used for routing. The test suite uses `--mock` only to verify that our parser accepts the real CLI's JSON envelope.

Every `/api/ask` and `/api/route` response carries `route: {intent, confidence, is_prompt_injection, engine, rationale, latency_ms, model}`. `GET /api/health` reports `router.engine`, `typesafe_configured`, `typesafe_unavailable_reason`, `cli_available`, `page_exists`.

**Evaluate**

```powershell
python -m evals.router_eval                  # local fallback: 37/37 (100%) labelled cases
python -m evals.router_eval --engine typesafe  # requires TYPESAFE_API_KEY + jev CLI (spends credit)
jev check app/jev/router.jev                 # parse check: 2 questions (noul + choice)
```

The labelled cases live in `app/jev/router_cases.jsonl` (8 knowledge, 6 document_list,
5 overview, 5 help, 8 smalltalk, 5 prompt injection). **The TypeSafe live backend has not
been exercised against the real API in this environment because no `TYPESAFE_API_KEY` was
available**; its request/response contract is covered by unit tests using the verified
CLI JSON shape plus a `--mock` round-trip against jev-repl 0.11.0.

---

## 7. Deployment

### Local / single host

```powershell
ollama pull qwen3:4b-instruct
$env:OLLAMA_VULKAN = "0"          # only if the GPU backend crashes (e.g. some AMD GPUs)
ollama serve
.\scripts\run.ps1                # http://127.0.0.1:8010
```

Set `ASKMYDOCS_ENV=production`, `ASKMYDOCS_API_KEYS`, `ASKMYDOCS_ADMIN_KEY` before exposing
the service beyond localhost.

### Reverse proxy / HTTPS

Terminate TLS at nginx/Caddy/Traefik and forward to `127.0.0.1:8010`. Forward
`X-Forwarded-Proto: https` (HSTS then applies) and `X-Request-ID` if your proxy generates
one. Run a **single uvicorn worker** (auth/metrics/rate limiter are in-process):

```bash
uvicorn app.main:app --host 127.0.0.1 --port 8010 --workers 1 --log-level info
```

### Docker Compose

```bash
cp .env.example .env               # set ASKMYDOCS_API_KEYS and ASKMYDOCS_ADMIN_KEY
docker compose up -d --build
docker compose exec ollama ollama pull qwen3:4b-instruct
curl http://127.0.0.1:8010/api/health
```

- `askmydocs` runs as non-root uid 1001 with a `/app/data` volume for the index and logs, and depends on a healthy `ollama` service.
- The image does not include Node.js, so the container uses the deterministic **local-fallback** router. To use TypeSafe System One in Docker, extend the image with Node.js + `npm install -g jev-repl` and set `TYPESAFE_API_KEY`.
- **Docker was not installed in the build environment**; the Dockerfile and compose file are provided as deployment recipes and were not built/run here.

---

## 8. Verification matrix

| Suite | Command | Result |
|---|---|---|
| Unit / API / router / enterprise / demo-profile / portfolio / sales-mode / secret-hygiene tests (stub LLM) | `pytest -q` | **178 passed** |
| Sales mode (pivot, portfolio framing, deterministic pitch, injection still blocked) | `pytest -q tests/test_sales_mode.py` | **10 passed** |
| jev router labelled evaluation (local fallback) | `python -m evals.router_eval` | **37/37 (100%)** |
| `jev` page parse check | `jev check app/jev/router.jev` | `2 questions: is_prompt_injection (noul), intent (choice)` |
| Browser E2E — dev mode + real qwen3 | `node e2e/e2e.mjs` | **17/17 checks passed** |
| Browser + HTTP E2E — production config (auth, admin, CORS, rate limit, audit, metrics, feedback, uploads, reload) + real qwen3 | `node e2e/enterprise-e2e.mjs` | **62/62 checks passed** |
| Golden-set evaluation (36 cases, 2 local models) | `python -m evals.run --models qwen3:4b-instruct,llama3.2:1b` | see `docs/EVAL-REPORT.md` |

The enterprise E2E boots two real servers in `ASKMYDOCS_ENV=production` mode (120 req/min
main instance + 3 req/min rate-limit instance), asserts every HTTP security/ops behaviour,
then drives the live UI through: auth gate → wrong key → valid key → grounded answer →
👍 feedback → document-list/help/small-talk routes → corpus overview → refusal → 👎
feedback → injection block → upload → answer about the new document → delete → reset →
reload persistence, and finally verifies audit files, metrics, structured stdout logs and
privacy (no raw questions, answers or keys in logs/audit).

---

## 9. Limitations & roadmap

- Single workspace; API keys are workspace-level (no per-user identities, roles or OIDC/SSO).
- Rate limiter, metrics and audit buffers are per-process/in-memory; horizontal scaling needs Redis (limiter) and an external metrics/log backend.
- Docker recipes are unverified locally (Docker absent).
- TypeSafe System One live calls are unverified locally (no `TYPESAFE_API_KEY`); layered fallback keeps the product functional regardless.
- Prompt-injection detection is pattern- and classifier-based defence in depth, not a proof.
- No OCR for scanned PDFs (text PDFs only); index is JSON (swap for pgvector/OpenSearch for large corpora).
- No streaming responses; local CPU latency is multi-second per answer.
- Natural next steps: OIDC/SSO + per-user audit, Redis rate limiting, Prometheus/OpenTelemetry export, pgvector/neural embeddings, LLM-as-judge rubric scoring, Docker image build in CI, signed container image + SBOM.
