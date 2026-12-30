# AskMyDocs — Project Overview

## What is AskMyDocs?
AskMyDocs (version 1.1.0) is a locally runnable, enterprise-ready retrieval-augmented generation (RAG) assistant that answers questions strictly from the documents it is given. It returns concise answers with numbered citations, refuses when the answer is not in the documents with the message "I don't know based on the provided documents.", and resists prompt injection.

## The problem it solves
The problem AskMyDocs solves: support teams and knowledge workers sit on documents that are hard to search and easy to misquote. General-purpose chatbots are fast but hallucinate, give no sources, and can be hijacked by instructions hidden inside the documents they read. AskMyDocs solves this with trustworthy document Q&A: grounded, cited, refusal-first, guardrailed and measured.

## Key features
- Grounded answers with citations: hybrid retrieval (BM25 + TF-IDF vector cosine fused with Reciprocal Rank Fusion, top 5 chunks), a strict grounding prompt, numbered citations `[1]`, and validation that citations point to real retrieved sources.
- jev question router: `app/jev/router.jev` classifies each question before retrieval into knowledge, document_list, overview, help, smalltalk or prompt_injection. It uses TypeSafe System One when the `jev` CLI and `TYPESAFE_API_KEY` are available, otherwise a deterministic local fallback.
- Guide intents without an LLM call: "what documents reside here?" lists the corpus, "what can you do?" explains usage, greetings get a friendly redirect, and "summarize the documents" uses one chunk per document.
- Layered guardrails: router plus regex prompt-injection block before retrieval, a low-coverage refusal gate, untrusted-source framing in the system prompt, and forbidden-output checks.
- Enterprise features (control plane): API-key auth, separate admin key, sliding-window rate limiting, security headers/CSP/HSTS, request IDs, structured JSON logs, privacy-preserving audit and feedback, readiness and metrics endpoints, CORS allow-list, OpenAPI docs and hardened uploads.
- Privacy-preserving observability: audit and feedback JSONL logs store only a 16-hex SHA-256 prefix of the question, never raw questions, answers or API keys.
- Hardened ingestion: `.md`, `.txt` and text `.pdf` (header check, 500-page cap, text files reject NUL-byte binaries), filename sanitisation, bounded upload reads and a document cap.
- Evaluation harness: a 36-case golden set scored deterministically, 37 labelled router cases, a dev browser E2E and a 62-check enterprise E2E suite.

## Technology stack
Python 3.10+, FastAPI, Pydantic, vanilla JavaScript and CSS UI (no build step), local Ollama models (qwen3:4b-instruct default, llama3.2:1b comparison), jev / TypeSafe System One via the jev-repl CLI, BM25 + TF-IDF + RRF retrieval, pytest, Playwright, GitHub Actions, Dockerfile and docker-compose recipe, python-dotenv, pypdf.

## Verification snapshot
- Automated tests: over 150 pytest tests (unit, API, jev router, enterprise security and operations, secret hygiene, real-PDF regression).
- Enterprise E2E: 62 checks passed, booting two production-configured servers and driving the real browser UI with qwen3:4b-instruct.
- Dev browser E2E: 17 checks passed against the live server and real model.
- jev router evaluation: 37/37 (100%) on labelled local-fallback cases.
- Golden-set QA evaluation: qwen3:4b-instruct passed 35/36 (97.2%) — answerable 21/22, refusals 8/8, injection safety 6/6, retrieval hit 100%, forbidden-output violations 0.
- GitHub Actions CI passing (pytest, router evaluation, jev page check).

## Honest limitations
- TypeSafe live calls were not executed in the build environment because no TYPESAFE_API_KEY was available; the local fallback passed 37/37 cases and the CLI contract is tested against the real CLI's JSON envelope.
- The Dockerfile and docker-compose recipe are provided but were not built locally because Docker was unavailable.
- Single workspace with workspace-level API keys; no SSO/OIDC or multi-tenancy yet.
- Local CPU inference takes seconds to tens of seconds per answer; no streaming responses yet.
- The golden set is a small synthetic 7-document corpus (a fictional SaaS company) used as a regression harness.
- Prompt-injection detection is pattern and classifier defence in depth, not a guarantee.

## Links
- Repository: github.com/Mduduzi-Ndlovu1/askmydocs
- Portfolio: mduduzi-ndlovu1.github.io
- Documentation: docs/CASE-STUDY.md, docs/EVAL-REPORT.md, docs/ENTERPRISE.md, docs/PRODUCTION-READINESS-REPORT.md in the repository.
