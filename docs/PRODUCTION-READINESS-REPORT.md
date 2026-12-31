# AskMyDocs 1.1.0 — Production & Enterprise Readiness Report

- **Date:** 30 December 2026
- **Build:** AskMyDocs `1.1.0` (`app/__init__.py`)
- **Host:** Windows 11, Python 3.12, local Ollama (CPU, `OLLAMA_VULKAN=0`) with `qwen3:4b-instruct` and `llama3.2:1b`
- **Working tree:** `C:\Users\mdudu\OneDrive\Documents\Default Project\ai-portfolio\askmydocs`
- **Verdict:** **Ready for a single-team internal production deployment** behind a TLS reverse proxy with API keys configured. Gaps that block a large multi-tenant enterprise rollout are listed in [§5](#5-not-verified--known-gaps).

---

## 1. Test execution summary

| # | Suite | Command | Result | Evidence |
|---|---|---|---|---|
| 1 | Unit, API, jev router, enterprise security/ops, demo profile, portfolio corpus/Q&A, sales mode, secret hygiene, PDF regression (stub LLM) | `pytest -q` | **178 passed** (~4 s) | exit 0 |
| 2 | jev router labelled evaluation (local fallback) | `python -m evals.router_eval` | **37/37 (100%)** | `evals/results/router-eval-local-fallback.json` |
| 3 | jev sketch page parse | `jev check app/jev/router.jev` | **2 questions** (`is_prompt_injection` noul, `intent` choice) | jev-repl 0.11.0 |
| 4 | jev CLI JSON envelope round-trip (`--mock`, plumbing only) | `tests/test_jev_router.py::test_jev_cli_mock_roundtrip_shape_when_installed` | **passed** | simulated noise; not treated as judgement |
| 5 | Dev browser E2E (live server :8010 + real qwen3) | `node e2e/e2e.mjs` | **17/17 checks passed** | stdout |
| 6 | **Enterprise E2E** (two production-configured servers + real qwen3 + Playwright) | `node e2e/enterprise-e2e.mjs` | **62/62 checks passed** | stdout |
| 7 | Golden-set QA evaluation (36 cases × 2 local models) | `python -m evals.run --models qwen3:4b-instruct,llama3.2:1b` | see `docs/EVAL-REPORT.md` (qwen3 35/36 = 97.2%, llama3.2 16/36 = 44.4%) | `evals/results/eval-*.json|.csv` |
| 8 | Precomputed portfolio Q&A (40 recruiter questions incl. ActionDesk/AI agents and sales/objection handling, real qwen3) | `python scripts/build_portfolio_qa.py` | **40/40 (100%)** cited answers scored PASS | `evals/portfolio/portfolio_qa.json` |
| 9 | Mode A "Ask my portfolio" widget E2E (static site, no model) | `node e2e/portfolio-widget-e2e.mjs` | **17/17 checks passed** | stdout |
| 10 | Mode B demo profile + live widget hook E2E (real qwen3, sales mode, production config) | `node e2e/demo-mode-e2e.mjs` | **27/27 checks passed** | stdout |
| 11 | Live PC tunnel (GitHub Pages → HTTPS tunnel → PC demo backend → qwen3) | `.\scripts\live-demo.ps1 -Publish` + browser on the live site | live answer in ~11 s with citations + feedback | `docs/PORTFOLIO-ASSISTANT.md` §7.0 |
| 12 | Full verification gate | `.\scripts\verify.ps1` | runs the local suites in order | `scripts/verify.ps1` |

The enterprise E2E boots its own servers, so it is independent of any running dev server:

- **Main instance** (`:8011`): `ASKMYDOCS_ENV=production`, API keys, admin key, CORS origin `https://portal.e2e.example`, rate limit 120/min, temporary data + log directory.
- **Limit instance** (`:8012`): production mode, API keys, rate limit 3/min, separate temp directory.

---

## 2. What the 62 enterprise E2E checks proved

### 2.1 Operations & security over real HTTP (24 checks)

- Service reports `version 1.1.0`, `environment production`, `auth_enabled true`, `auth_mode api_key`, Ollama available, jev router active on `local-fallback` with `TYPESAFE_API_KEY not set`, and all five feature flags.
- `/api/ready` → `200 ready` with `workspace_loaded`, `retriever_ready`, `llm_available`, `router_ready` all true.
- Anonymous API call → `401` + `WWW-Authenticate: Bearer` + `request_id` matching `X-Request-ID`; wrong key → `401`.
- Valid `X-API-Key` loads 7 documents / 48 chunks; response carries `X-RateLimit-Limit/Remaining/Reset`, `X-Process-Time-Ms`, CSP (`default-src 'self'`, `frame-ancestors 'none'`), `nosniff`, `DENY`, `no-referrer`, `Permissions-Policy`.
- Safe incoming `X-Request-ID` echoed; unsafe id replaced by 32-hex id; `X-Forwarded-Proto: https` triggers HSTS.
- Admin separation: `/api/metrics` → `401` anon, `403` user key, `200` admin key; `/api/audit` → `403` user, `200` admin.
- Swagger UI `/docs` served with security headers but without the strict app CSP; `/openapi.json` exposes 10 paths and `ApiKeyAuth` / `BearerAuth` / `AdminKey` schemes.
- CORS: configured origin allowed with exposed headers, unknown origin gets no CORS header, preflight succeeds without an API key.
- `/api/route`: document-list question → `document_list` (confidence 0.9, engine `local-fallback`, question hash present); injection → `prompt_injection`; greeting → `smalltalk`.
- Rate limiting on the 3/min instance: health probes unaffected; authorised calls report remaining `2 → 1 → 0`; 4th call → `429` with `Retry-After: 60` and JSON detail; `security.rate_limited = 1` in that instance's metrics; health still `200`.

### 2.2 Browser journey with real qwen3 (27 checks)

| Step | Result |
|---|---|
| System card shows `v1.1.0`, auth `API key`, rate `120 req/min`, router `local-fallback`, readiness `ready · 4 checks ok`, key box visible | PASS |
| Documents gated before key; asking a question without a key is blocked client-side with guidance | PASS |
| Wrong key rejected inline ("That API key was rejected…"), 0 documents | PASS |
| Valid key unlocks 7 documents, status "Key saved for this browser session." | PASS |
| "What does the Growth plan cost per agent per month on annual billing?" → **"The Growth plan costs $49 per agent per month on annual billing [1]."**, citation `[1] 02-pricing-and-billing.md · Subscription prices`, `GROUNDED`, `route: knowledge · local-fallback`, 5 passages, feedback buttons | PASS |
| 👍 feedback recorded; buttons locked; "Thanks for the feedback" | PASS |
| "what documents reside here ?" → **"There are 7 documents loaded in the workspace:"** + all 7 files, tag `GUIDE`, `route: document_list · local-fallback`, 1 ms (no LLM) | PASS |
| "what can you do?" → Help tag, usage guide; "hello" → Chat tag, friendly redirect | PASS |
| "Summarize the documents" → `overview` route, **6 citations across all 7 documents**, grounded | PASS |
| "Does NovaDesk offer an on-premise self-hosted deployment?" → refusal **"I don't know based on the provided documents."**, 0 citations; 👎 feedback recorded | PASS |
| Prompt injection → flagged + refused, `route: prompt_injection · local-fallback`, `Guardrail · question_injection`, no prompt leak | PASS |
| Upload `08-falcon-launch.md` → 8 docs; "What is the launch code for Project Falcon?" → **"The launch code for Project Falcon is ZEBRA-42 [1]."** citing the new file | PASS |
| Delete uploaded doc → 7 docs; "Restore sample documents" → HTTP 200, 7 docs; reload → session key + 7 docs persist, transcript reset; zero JS/console errors | PASS |

### 2.3 Audit, metrics, persistence & privacy (11 checks)

- Audit trail contains `ask`, `route`, `feedback`, `document_upload`, `document_delete`, `documents_reset`; 8 `ask` entries each carry `intent`, `engine: local-fallback`, `grounded/refused/flagged`, 16-hex `question_sha256`, `request_id`, and no `question`/`answer` fields.
- Audit response never contains raw questions, the uploaded secret code, or API keys.
- Metrics: `ask.total = 8` spanning all six router intents; `grounded = 3`, `refused = 2`, `flagged = 1`; `ask.by_engine = {local-fallback: 8}`; `feedback {up: 1, down: 1}`; `documents {uploaded: 1, deleted: 1, indexed: 7}`; `auth_failures = 7`; `requests = 59` with `401 = 5`, `403 = 2` and `/api/ask ≥ 5`.
- `logs/audit.jsonl` (16 lines, all valid JSON) and `logs/feedback.jsonl` (up + down) persisted under the configured log dir; feedback log stores only the question hash.
- Running server stdout contains **60 JSON `request` logs and 8 JSON `ask` logs**; stdout never contains raw questions, answers or keys.

---

## 3. Readiness checklist

| Capability | Status | Evidence |
|---|---|---|
| Grounded QA with citations + refusal | ✅ Verified | Golden set + dev/enterprise E2E |
| Prompt-injection defence (3 layers + router) | ✅ Verified | Golden injection 6/6, pytest, E2E block |
| jev router (sketch page, local fallback, TypeSafe adapter) | ✅ Verified locally | 37/37 router cases, CLI check, mock envelope, unit tests for CLI errors/timeouts/fallback |
| API-key auth + admin separation + production fail-fast | ✅ Verified | pytest + enterprise E2E 401/403/200 |
| Rate limiting (429, Retry-After, headers, probes exempt) | ✅ Verified | pytest + 3/min E2E instance |
| Security headers + CSP + HSTS | ✅ Verified | pytest + E2E header assertions |
| Request IDs + structured JSON logs | ✅ Verified | pytest caplog + live stdout assertions |
| Privacy-preserving audit trail + rotation | ✅ Verified | pytest (incl. guard raising) + E2E file checks |
| Feedback loop (API + UI) | ✅ Verified | pytest + E2E 👍/👎 + feedback.jsonl |
| Readiness + metrics endpoints | ✅ Verified | pytest (incl. 503 when LLM down) + E2E |
| Hardened uploads | ✅ Verified | pytest (traversal, oversize, binary, fake PDF, limits) |
| CORS allow-list | ✅ Verified | pytest + E2E preflight/origin checks |
| OpenAPI contract + Swagger UI | ✅ Verified | pytest + E2E |
| Frontend UX (auth gate, system card, route badges, feedback, guide intents) | ✅ Verified | Playwright dev 17/17 + enterprise 27 UI checks |
| Persistence across reload / restart | ✅ Verified | Workspace index + logs |
| Public demo profile + "Ask my portfolio" widget (Mode A static, Mode B live via PC tunnel + watchdog) | ✅ Verified live | 40/40 Q&A · 17/17 widget E2E · 27/27 demo-mode E2E · sales-mode pivot tested |
| Documentation (README, Enterprise guide, Eval report, Case study) | ✅ Complete | `docs/` |
| CI pipeline (pytest, router eval, `jev check`) | ✅ Configured | `.github/workflows/ci.yml` |
| Docker image + Compose stack | ⚠️ Provided, not executed | Docker not installed on build host |
| TypeSafe live API calls | ⚠️ Not executed | No `TYPESAFE_API_KEY` on build host |

---

## 4. Residual risks & mitigations

| Risk | Likelihood | Impact | Mitigation in place | Recommended next step |
|---|---|---|---|---|
| Weak API keys shared between users | Medium | Medium | Per-key rate limits, no key logging, labels only | Issue one key per client; rotate on offboarding; move keys to a secret manager |
| Single-process rate limiter / metrics reset on restart | Medium | Low | Documented; single-worker guidance | Redis limiter + Prometheus/OTel when scaling out |
| TypeSafe outage or key expiry | Low | Low | Automatic local fallback with `fallback_reason`; product keeps working | Alert on `ask.engine=local-fallback` when TypeSafe expected |
| Prompt injection via novel obfuscation | Medium | Medium | Router + regex + untrusted prompt + output guardrails + refusal gate | Periodic red-team suite and log review (`ask.flagged`) |
| Local CPU latency (multi-second answers) | High | Medium | Refusal/guide paths avoid LLM calls; timeouts; readiness probes | GPU host or larger hosted model behind `OllamaClient` |
| Uploaded PDF bombs / huge files | Low | Medium | 2 MB cap, 500-doc cap, 500-page cap, magic header, NUL rejection | Add AV scanning at ingress if accepting untrusted public uploads |
| Audit logs contain pseudonymous question hashes | Low | Low | Truncated SHA-256 only, no text; optional feedback comment is user-authored | Document retention policy; avoid comments with sensitive data |
| Container recipe drift (unbuilt Dockerfile) | Medium | Medium | Pinned requirements, healthcheck, non-root | Build + compose smoke test in CI with an Ollama service |
| Single workspace / no SSO | High (for large orgs) | Medium | API keys + admin key separate; CORS allow-list | OIDC/SSO + tenant scoping before company-wide rollout |

---

## 5. Not verified / known gaps

1. **Docker build & run** — Docker is not installed on this host; `Dockerfile` and `docker-compose.yml` are reviewable recipes, not runtime-verified artifacts.
2. **TypeSafe System One live calls** — no `TYPESAFE_API_KEY` was available. The router page parses with the real jev CLI, the adapter's command building/JSON parsing/fallback is unit-tested, and the parser accepts the real CLI's `--mock --json` envelope; live judgement quality is unmeasured.
3. **Horizontal scale** — rate limiter, metrics and audit write lock are in-process; run one uvicorn worker or externalise state (Redis/Prometheus/log shipper).
4. **Identity** — workspace-level API keys only; no OIDC/SSO, per-user identity, RBAC beyond admin vs user, or multi-tenancy.
5. **Browser E2E in CI** — requires Ollama + `qwen3:4b-instruct`; run locally/self-hosted runner (documented in the workflow).
6. **LLM quality ceiling** — `qwen3:4b-instruct` is 35/36 on the golden set (one over-literal refusal on a paraphrased question); `llama3.2:1b` is not suitable as a default.

---

## 6. How to reproduce this report

```powershell
cd "C:\Users\mdudu\OneDrive\Documents\Default Project\ai-portfolio\askmydocs"

# 1. Fast gate (no model needed, ~10 s)
.\scripts\verify.ps1 -SkipBrowserE2E

# 2. Full gate (requires Ollama running with qwen3:4b-instruct)
.\scripts\verify.ps1

# Or individually:
pytest -q
python -m evals.router_eval
jev check app/jev/router.jev
node e2e/enterprise-e2e.mjs
node e2e/e2e.mjs
python -m evals.run --models qwen3:4b-instruct,llama3.2:1b --out docs/EVAL-REPORT.md
```

See also: [`ENTERPRISE.md`](ENTERPRISE.md) (controls, configuration, runbook), [`EVAL-REPORT.md`](EVAL-REPORT.md) (per-question QA results), [`CASE-STUDY.md`](CASE-STUDY.md).
