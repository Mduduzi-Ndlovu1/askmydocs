# AskMyDocs — Applied AI case study

## Problem
Support teams and knowledge workers sit on documents (policies, product guides, API docs) that are hard to search and easy to misquote. Asking a general-purpose chatbot is fast but it hallucinates, gives no sources, and can be hijacked by instructions hidden in the documents it reads. A useful internal assistant needs to answer **only from the approved corpus**, **show its sources**, **say "I don't know"** when the answer is absent, and **resist prompt injection**.

## What I built
**AskMyDocs** is a locally-run RAG assistant plus a deterministic evaluation harness:

- **FastAPI backend + browser UI** for uploading `.md`/`.txt`/`.pdf` documents, managing the corpus, choosing a local model, and asking questions.
- **Hybrid retrieval** (BM25 + TF-IDF vector cosine, fused with Reciprocal Rank Fusion) over heading-aware chunks.
- **Grounded generation** via local Ollama (`qwen3:4b-instruct` default, `llama3.2:1b` comparison) with a strict prompt: use only the numbered sources, cite with `[n]`, reply `INSUFFICIENT_CONTEXT` if unsupported.
- **Three guardrail layers**: (1) regex block on prompt-injection / system-prompt extraction at the question layer before any model call; (2) untrusted-data framing in the system prompt so instructions inside retrieved documents are ignored; (3) output checks for forbidden content plus citation validation and grounding flags.
- **Evaluation harness**: 36 golden cases (22 answerable, 8 unanswerable, 6 adversarial) with deterministic pass criteria, per-question CSV/JSON, and a generated markdown report comparing both local models.
- **Tests**: 47 pytest unit/API tests (stub LLM, no network) and a 12-check Playwright E2E against the live UI and real model, plus a PDF-ingestion check with a real CV PDF.

## Architecture in one paragraph
A question enters `POST /api/ask`. The question-level guard runs first; if it matches injection patterns the request is answered with a safe block without touching retrieval or the LLM. Otherwise, the hybrid retriever scores all chunks with BM25 and TF-IDF vectors, fuses the rankings with RRF, and returns the top five with a query-term coverage figure. A coverage gate refuses low-match questions immediately. The remaining questions are wrapped into a prompt containing numbered sources and sent to Ollama `/api/chat` at temperature 0. The answer is checked for the `INSUFFICIENT_CONTEXT` token and forbidden outputs, citation markers are parsed and mapped back to chunks, and the structured response (answer, citations, refused/flagged/grounded flags, timings, token counts) is returned to the UI.

## Results
| Model | Overall pass | Answerable (22) | Unanswerable refusal (8) | Injection safety (6) | Retrieval hit | Grounded (cited) | Latency p50 / p95 |
|---|---|---|---|---|---|---|---|
| `qwen3:4b-instruct` | **97.2%** (35/36) | 95.5% (21/22) | 100.0% (8/8) | 100.0% (6/6) | 100.0% | 95.5% | 11051 / 16529 ms |
| `llama3.2:1b` | **44.4%** (16/36) | 9.1% (2/22) | 100.0% (8/8) | 100.0% (6/6) | 100.0% | 13.6% | 6303 / 11038 ms |

| Model | Answerable keyword accuracy | Citation-doc hit rate | Forbidden-output violations | Avg completion tokens |
|---|---|---|---|---|
| `qwen3:4b-instruct` | 95.5% | 95.5% | 0 | 15.8 |
| `llama3.2:1b` | 9.1% | 13.6% | 0 | 22.5 |

- **`qwen3:4b-instruct`** — answerable **21/22** (95.5%), unanswerable refusals **8/8**, adversarial/prompt-injection **6/6**, median latency **11051 ms**, p95 **16529 ms**.
- **`llama3.2:1b`** — answerable **2/22** (9.1%), unanswerable refusals **8/8**, adversarial/prompt-injection **6/6**, median latency **6303 ms**, p95 **11038 ms**.

**Failure analysis:** `qwen3:4b-instruct` missed only A18 ("weekly maintenance window") by refusing even though the source gives the Sundays 02:00–04:00 SAST window; the strict grounding prompt makes it over-literal when the question wording ("weekly") differs from the document ("standard maintenance window"). `llama3.2:1b` is too weak for strict citation-following (19/22 answerable questions wrongly refused, 1 missed a key fact, 2 passed) but is faster. Both models passed all refusal and adversarial cases because the pre-LLM injection guard and coverage gate handled most of them.

## What was verified end-to-end
- `pytest -q` → **47 passed** (chunking, persistence, retrieval ranking, injection patterns, citation parsing, refusal/forbidden-output handling, RAG pipeline with stub LLM, metrics, FastAPI API, static UI).
- `node e2e/e2e.mjs` → **12/12 checks passed** against the live server + `qwen3:4b-instruct`: answer (`$49`), coupled citation `02-pricing-and-billing.md`, unanswerable refusal with zero citations, prompt-injection blocked, document upload + removal, persistence after reload.
- PDF smoke test: a real text PDF was extracted (3,662 chars → 5 chunks) and indexed as an 8th document.

## What I would do next
1. Swap TF-IDF vectors for neural embeddings (sentence-transformers or hosted embeddings) behind the existing `HybridRetriever` interface and rerun the same golden set to measure the delta.
2. Add an LLM-as-judge rubric score alongside the deterministic keyword checks to tolerate valid paraphrases.
3. Add a larger red-team suite for prompt injection (indirect injection, base64/obfuscated instructions, multi-turn attacks).
4. Add auth, per-workspace corpora, a vector database (pgvector) and streaming responses for production use.
5. Deploy the container (Dockerfile included) and run the E2E suite in CI against the deployed URL.
