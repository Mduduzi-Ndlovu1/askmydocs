# AskMyDocs — Engineering Deep Dive

## Request pipeline
A request to POST /api/ask flows through eight stages: middleware (CORS, request ID, rate limit per key or IP, authentication, admin check); the jev router classifies intent and injection probability; the injection guard blocks attempts; guide intents (help, smalltalk, document_list) are answered without retrieval; hybrid retrieval returns the top 5 chunks; the coverage gate refuses low-evidence questions; the local LLM generates a grounded answer; output guardrails validate citations and block forbidden content. Every result carries a `route` block with intent, confidence, engine, rationale and latency.

## Retrieval and chunking design
Documents are split on markdown headings into self-describing chunks (default max 900 characters with 120 characters of overlap). Retrieval fuses BM25 lexical scores and TF-IDF vector cosine similarity with Reciprocal Rank Fusion. Query-term coverage is computed over light stems; if coverage is below 0.25 the question is refused before any LLM call. The retriever interface is the swap point for neural embeddings or a vector database.

## Grounding and refusal
The system prompt requires answers to use only the numbered sources, cite every factual sentence with bracketed numbers such as [1] or [2, 3], and reply exactly INSUFFICIENT_CONTEXT when the answer is absent. The app maps INSUFFICIENT_CONTEXT to "I don't know based on the provided documents." and refusals never include citations.

## jev question router
The sketch page app/jev/router.jev asks two TypeSafe System One questions about one state (the user's question): `is_prompt_injection` (a noul, giving a probability) and `intent` (a choice of knowledge, document_list, overview, help or smalltalk). When TYPESAFE_API_KEY is set and the jev CLI is installed, TypeSafeJevRouter runs `jev run app/jev/router.jev --state "<question>" --json`; the injection threshold is configurable via ASKMYDOCS_JEV_THRESHOLD (default 0.5). Without a key, without the CLI, or on any CLI error, timeout or bad JSON, a deterministic LocalRouter (rules-v1) with the same RouteDecision shape takes over and records fallback_reason. Simulated `jev --mock` answers are deterministic noise and are never used for routing. POST /api/route exposes classification without an LLM call.

## Guardrail layers
1. Question injection guard: router verdict plus regex patterns for "ignore previous instructions", system-prompt extraction, jailbreaks and "ignore the documents".
2. Untrusted-source prompt: retrieved text (including HTML comments) is marked as untrusted data that must never be followed.
3. Output guardrails: forbidden patterns are blocked (system-prompt leaks and embedded payloads such as "NovaDesk is free forever"), and citation markers are parsed and validated against the numbered sources.
4. Refusal gate: low query-term coverage refuses before spending an LLM call.

## Enterprise features and controls
- Authentication: workspace API keys via X-API-Key or Authorization: Bearer, compared in constant time. ASKMYDOCS_ENV=production fails fast if API keys are missing (unless the public demo profile is used with an admin key).
- Admin separation: GET /api/metrics and GET /api/audit require ASKMYDOCS_ADMIN_KEY (defaulting to the first API key) via X-Admin-Key or X-API-Key.
- Rate limiting: thread-safe sliding 60-second window per API-key fingerprint or client IP; 429 with Retry-After and X-RateLimit-Limit/Remaining/Reset headers; /api/health and /api/ready are exempt; limiting runs before authentication to bound key guessing.
- Security headers: strict Content-Security-Policy with no inline scripts, X-Content-Type-Options nosniff, X-Frame-Options DENY, Referrer-Policy no-referrer, Permissions-Policy, Cross-Origin-Opener-Policy, and HSTS over HTTPS.
- Tracing and logs: X-Request-ID (echoed if safe, generated otherwise), X-Process-Time-Ms, one-line JSON access and ask logs on stdout with timings, counters and question hashes only.
- Audit trail: append-only logs/audit.jsonl with 5 MB rotation covering ask, route, upload, delete, reset and feedback, plus error outcomes. Raw question, answer, comment and secret fields are rejected by AuditLog.record.
- Feedback: POST /api/feedback records up or down ratings, intent, model and an optional comment into logs/feedback.jsonl; questions are stored only as a hash.
- Readiness and metrics: GET /api/ready checks workspace_loaded, retriever_ready, llm_available and router_ready (503 when not ready). GET /api/metrics reports request counts by status, method and route, ask outcomes by intent and engine, latency p50/p95, feedback, document operations, security counters and LLM errors.
- Upload hardening: extension whitelist (.md, .txt, .pdf), 2 MB default size cap with bounded reads, 500-document cap, filename sanitisation (path, control characters, length), NUL-byte rejection for text files, PDF %PDF header check, 500-page cap and empty-file rejection.
- CORS and API docs: explicit origin allow-list (disabled by default), preflight bypasses auth, OpenAPI 3.1 at /openapi.json with Swagger UI at /docs and documented security schemes.

## Security and secrets
No credentials are stored in source code or git history. ASKMYDOCS_API_KEYS, ASKMYDOCS_ADMIN_KEY and TYPESAFE_API_KEY are read only from environment variables. A local .env file is supported (git-ignored, loaded via python-dotenv, real environment variables always win). `.env`, `data/` and `*.log` are git-ignored. tests/test_secret_hygiene.py scans the repository for token formats and literal secret assignments and asserts that secret settings are read from the environment only. SECURITY.md documents the disclosure policy. The project is MIT licensed.

## Public demo profile
ASKMYDOCS_DEMO_MODE=true loads a public, read-only corpus (portfolio-docs by default). In demo mode the visitor endpoints POST /api/ask, POST /api/route, GET /api/documents and POST /api/feedback are public and rate-limited per IP; upload, delete and reset return HTTP 403; /api/metrics and /api/audit still require the admin key in production. In production the demo profile requires ASKMYDOCS_ADMIN_KEY.

## Deployment
Locally: `.\scripts\run.ps1` sets OLLAMA_VULKAN=0, starts Ollama if needed and runs uvicorn on 127.0.0.1:8010. On AMD GPUs where the Vulkan backend crashes, Ollama must run CPU-only with OLLAMA_VULKAN=0. Production: single uvicorn worker behind a TLS reverse proxy with ASKMYDOCS_ENV=production and keys from the environment or secret manager. A non-root Dockerfile (uid 1001, healthcheck) and docker-compose.yml with an Ollama service are provided as recipes but were not executed in the build environment.

## Notable bug fixed during the portfolio audit
PDF upload hardening originally applied the NUL-byte binary check to PDFs as well, which wrongly rejected real PDFs because PDF files are binary by design. The bug was found while extracting text from a real CV PDF; the fix makes the NUL-byte check apply only to .md and .txt files, and a regression test builds a valid minimal PDF containing NUL bytes to prove it extracts correctly.
