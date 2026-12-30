# AskMyDocs — Applied AI case study

## Problem
Support teams and knowledge workers sit on documents (policies, product guides, API docs) that are hard to search and easy to misquote. Asking a general-purpose chatbot is fast but it hallucinates, gives no sources, and can be hijacked by instructions hidden in the documents it reads. A useful internal assistant needs to answer **only from the approved corpus**, **show its sources**, **say "I don't know"** when the answer is absent, **resist prompt injection**, and — for a company to actually deploy it — expose **authentication, rate limits, audit trails, metrics, feedback and a clean operations story**.

## What I built
**AskMyDocs v1.1** is a locally-run, enterprise-ready RAG assistant plus evaluation and test harnesses:

- **FastAPI backend + browser UI** for uploading `.md`/`.txt`/`.pdf` documents, managing the corpus, choosing a local model, and asking questions with numbered citation cards, guardrail badges and 👍/👎 feedback.
- **jev (TypeSafe System One) question router** (`app/jev/router.jev`) that classifies every question before retrieval into `knowledge`, `document_list`, `overview`, `help`, `smalltalk` or `prompt_injection`. When `TYPESAFE_API_KEY` and the `jev` CLI are present it calls `jev run app/jev/router.jev --state "<question>" --json`; otherwise a deterministic local classifier with the same answer shape takes over, so the product works offline and never depends on an external vendor being reachable.
- **Guide intents handled without an LLM call**: "what documents reside here?" lists the corpus, "what can you do?" explains usage, greetings get a friendly redirect, and "summarize the documents" feeds one chunk per document to the model (with a document-list fallback).
- **Hybrid retrieval** (BM25 + TF-IDF vector cosine fused with Reciprocal Rank Fusion, top-5) over heading-aware chunks; light stemming for query-term coverage.
- **Grounded generation** via local Ollama (`qwen3:4b-instruct` default, `llama3.2:1b` comparison) with a strict prompt: use only the numbered sources, cite with `[n]`, reply `INSUFFICIENT_CONTEXT` if unsupported.
- **Layered guardrails**: (1) router + regex block of prompt-injection / system-prompt extraction before retrieval; (2) untrusted-data framing in the system prompt; (3) output checks for forbidden content plus citation validation and grounding flags.
- **Enterprise control plane**: API keys (`X-API-Key` / Bearer) with constant-time comparison and production fail-fast, separate admin key for `/api/metrics` and `/api/audit`, sliding-window rate limiting (`429` + `Retry-After` + `X-RateLimit-*`), strict security headers/CSP + HSTS, `X-Request-ID` tracing, structured JSON logs, privacy-preserving JSONL audit trail and feedback log (questions hashed, never stored raw), `/api/ready` readiness, `/api/metrics`, CORS allow-list, OpenAPI security schemes, hardened uploads (bounded reads, filename sanitisation, extension whitelist, binary + PDF header/page checks, document caps), non-root Dockerfile + compose recipe.
- **Sales-mode portfolio assistant**: `ASKMYDOCS_SALES_MODE=true` frames direct answers warmly and, when a question is not covered (e.g. Go or financial systems), answers honestly with "not listed/not covered" + the closest documented strengths + a contact invitation (or a deterministic profile pitch). The public corpus adds why-hire, strengths, Go/Rust/Java/C#, payments/fintech, AI/LLM experience, years of experience, gaps, first-90-days and interview guidance (`docs/SALES-PLAYBOOK.md`).
- **Evaluation harnesses**: 36 golden QA cases (22 answerable, 8 unanswerable, 6 adversarial) scored deterministically over two local models, plus 37 labelled router cases scored by `evals/router_eval.py`.
- **Tests**: **178 pytest** tests (unit, API, router with fake TypeSafe runner + `jev --mock` envelope, enterprise security/ops, public read-only demo profile, sales mode, portfolio corpus/Q&A guards, secret hygiene, real-PDF regression), a **17-check dev Playwright E2E**, and a **62-check enterprise E2E** that boots production-configured servers and tests everything through HTTP and the live browser with the real model. PDF ingestion was verified with a real CV PDF (3,662 chars → 5 chunks).

## Architecture in one paragraph
A request first passes through middleware: CORS, request ID + timer, rate limit (per key/IP, before auth), then API-key auth and admin authorisation for `/api/*` routes. The jev router classifies the question. `prompt_injection` is blocked immediately; `help`, `smalltalk` and `document_list` are answered directly; `overview` gathers the first chunk of every document; `knowledge` runs the hybrid retriever (BM25 + TF-IDF, RRF, top-5) and a coverage gate that refuses low-evidence questions before any model call. Remaining questions are sent to Ollama `/api/chat` at temperature 0 with numbered sources marked untrusted. Post-generation checks map `INSUFFICIENT_CONTEXT` and refusals to the standard refusal, block forbidden output, parse and validate citations, and return a structured result with `route` metadata, timings, token counts and a `request_id`. The middleware adds security/rate headers and writes a JSON access log plus metrics; handlers write audit entries and feedback without raw question/answer text.

## Results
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

**Failure analysis:** `qwen3:4b-instruct` missed only A18 ("weekly maintenance window") by refusing even though the source gives the Sundays 02:00–04:00 SAST window; the strict grounding prompt makes it over-literal when the question wording ("weekly") differs from the document ("standard maintenance window"). `llama3.2:1b` is too weak for strict citation-following (19/22 answerable questions wrongly refused, 1 missed a key fact, 2 passed) but is faster. Both models passed all refusal and adversarial cases because the pre-LLM injection guard and coverage gate handled most of them.

**Router evaluation (local fallback):** 37/37 (100%) across 8 knowledge, 6 document_list, 5 overview, 5 help, 8 smalltalk and 5 prompt-injection cases. TypeSafe live evaluation was not run because no `TYPESAFE_API_KEY` was available in this environment; the adapter contract is tested against the verified `jev` CLI JSON shape and a `--mock` round-trip. Simulated mock answers are never reported as judgement.

## What was verified end-to-end
- `pytest -q` → **178 passed** in ~4 s: chunking/persistence (incl. real-PDF with binary bytes), secret hygiene (no credentials in repo, env-only secret reads), retrieval ranking/stemming, injection patterns, citation parsing, refusal/forbidden-output handling, RAG with stub LLM, guide intents (help, document list, overview, small talk), router decisions for 37 labelled cases, TypeSafe command building/parsing/fallback on CLI errors/timeouts/bad JSON, RAG router integration, metrics scoring, API, upload hardening, auth (401/403, header styles, admin fallback), rate limiting (429/Retry-After/excluded probes), security headers/HSTS/request IDs, CORS preflight, OpenAPI, structured logs, audit privacy/rotation, feedback validation/storage, config validation/production fail-fast.
- `python -m evals.router_eval` → **37/37**; `jev check app/jev/router.jev` → `2 questions: is_prompt_injection (noul), intent (choice)`; `jev run ... --mock --json` envelope round-trips through the parser.
- `node e2e/e2e.mjs` → **17/17** against the dev server + real `qwen3:4b-instruct`: grounded `$49` answer with citation, route metadata + system card, refusal, "what documents reside here?" guide listing 7 docs, help, small talk, injection blocked via router, upload/remove, persistence.
- `node e2e/enterprise-e2e.mjs` → **62/62** against two real servers booted in `ASKMYDOCS_ENV=production` (main + 3 req/min limit instance) with real qwen3: health/readiness/feature flags, 401/403 auth & admin separation, security + rate + HSTS + request-ID headers, OpenAPI, CORS allowed/denied/preflight, `/api/route` (document_list, prompt_injection, smalltalk), rate limit `2→1→0` then `429` + `Retry-After`, UI system card, documents gated behind key, question blocked without key, wrong key rejected inline, valid key unlocks 7 docs, `$49` answer + citation + `route: knowledge · local-fallback`, 👍 feedback, doc-list/help/smalltalk guide answers, overview answered with 6 citations from all 7 docs, refusal + 👎 feedback, injection blocked, upload → answer `ZEBRA-42 [1]` with citation to the new file → delete → reset → reload persistence, zero JS/console errors, audit actions + privacy, metrics by intent/engine/outcome/feedback/documents/security, persisted `audit.jsonl`/`feedback.jsonl`, and structured stdout logs with no raw questions, answers or keys.
- PDF smoke test: a real text PDF extracted (3,662 chars → 5 chunks) and indexed as an 8th document.

## What I would do next
1. Run `python -m evals.router_eval --engine typesafe` with a real `TYPESAFE_API_KEY` and compare TypeSafe vs the local rules on the 37 labelled cases, then tune the threshold.
2. Build the Docker image in CI and add a compose smoke test (currently unverified locally because Docker is absent).
3. Add OIDC/SSO + per-user identities, Redis-backed rate limiting/metrics for multiple workers, and external log/metrics export (OpenTelemetry/Prometheus).
4. Swap TF-IDF vectors for neural embeddings behind the `HybridRetriever` interface and add an LLM-as-judge rubric score alongside the deterministic keyword checks.
5. Expand the red-team suite (indirect/obfuscated injection, multi-turn) and add an LLM-as-judge rubric alongside the deterministic keyword checks.
6. Add streaming responses and a pgvector-backed index for larger corpora.
