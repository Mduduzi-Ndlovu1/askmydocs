# AskMyDocs — grounded RAG assistant with citations, guardrails & evaluation

AskMyDocs answers questions **strictly from documents you give it**. It is a complete, locally-runnable Applied-AI project: a retrieval-augmented generation (RAG) web app, layered guardrails, and a deterministic evaluation harness that measures answer accuracy, citation grounding, refusal behaviour, prompt-injection resistance and latency.

Built to run with **no API keys and no cloud costs** using local LLMs via [Ollama](https://ollama.com) (`qwen3:4b-instruct` by default, `llama3.2:1b` for comparison).

## What it does

- **Upload documents** (`.md`, `.txt`, text-based `.pdf`) through the browser UI; they are extracted, chunked by heading with overlap, indexed and persisted.
- **Hybrid retrieval** — BM25 (lexical) + TF-IDF vector cosine similarity, fused with Reciprocal Rank Fusion (top 5 chunks).
- **Grounded answers with citations** — the LLM must answer only from retrieved passages, cites them as `[1]`, `[2]`, and returns `INSUFFICIENT_CONTEXT` when the answer isn't there (mapped to *"I don't know based on the provided documents."*).
- **Guardrails** — question-level prompt-injection detection (blocked before any retrieval/LLM call), a low-coverage refusal gate, an untrusted-sources instruction in the system prompt, and output checks that reject system-prompt leaks and injected payloads (e.g. an embedded "NovaDesk is free forever" instruction inside a retrieved document).
- **Evaluation harness** — 36 golden cases over a 7-document sample corpus (22 answerable, 8 unanswerable, 6 adversarial/prompt-injection), deterministic scoring, two-model comparison, per-question CSV/JSON + markdown report.
- **Tests** — 47 pytest unit/API tests (no model required, stub LLM) plus a 12-check Playwright browser E2E that runs against the live server and real model.

## Screenshots

| Home | Answer with citations |
|---|---|
| ![Home](docs/screenshots/01-home.png) | ![Answer](docs/screenshots/02-answer-citations.png) |
| **Refusal (unsupported question)** | **Prompt injection blocked** |
| ![Refusal](docs/screenshots/03-refusal.png) | ![Injection blocked](docs/screenshots/04-injection-blocked.png) |

## Architecture

```mermaid
flowchart LR
    UI[Browser UI<br/>vanilla JS] -->|POST /api/ask| API[FastAPI]
    UI -->|upload .md .txt .pdf| API
    API --> WS[(Workspace<br/>JSON index + 48 chunks)]
    API --> RAG[RAG pipeline]
    RAG --> G1{Question injection<br/>guard}
    G1 -->|flagged| BLOCK[Safe refusal]
    G1 -->|ok| RET[Hybrid retrieval<br/>BM25 + TF-IDF vectors → RRF]
    RET --> WS
    RET --> GATE{Low-coverage<br/>refusal gate}
    GATE -->|low| REFUSE[Refusal · no LLM call]
    GATE -->|ok| LLM[Ollama · qwen3:4b-instruct<br/>strict grounding prompt]
    LLM --> G2{Output guardrails<br/>citation parser}
    G2 --> API
    EV[Eval harness<br/>36 golden cases] --> RAG
    EV --> MET[Deterministic metrics<br/>accuracy · grounding · refusal · injection · latency]
```

Pipeline steps in `app/rag.py`:

1. **Question guard** (`app/guardrails.py`) — regex patterns for prompt-injection, system-prompt extraction, "ignore the documents", jailbreak personas.
2. **Hybrid retrieval** (`app/retrieval.py`) — BM25 + TF-IDF cosine, RRF fusion, query-term coverage in retrieved context.
3. **Gate** — if almost no query terms appear in the retrieved passages (coverage < 0.34), refuse without spending an LLM call.
4. **LLM call** — `app/llm.py` (Ollama `/api/chat`, temperature 0, one retry) with a system prompt that forbids outside knowledge, requires citations, and marks retrieved text as untrusted data.
5. **Output guardrails** — `INSUFFICIENT_CONTEXT` → refusal; forbidden output patterns (system-prompt leak / embedded injection payload) → safe block; citation markers parsed and validated against the numbered sources; answers without valid citations are flagged `citation_warning`.

## Quick start

Prerequisites: Python 3.10+, and Ollama with the two models pulled.

```powershell
ollama pull qwen3:4b-instruct
ollama pull llama3.2:1b

# If Ollama's GPU backend crashes on your machine (e.g. some AMD GPUs), force CPU:
$env:OLLAMA_VULKAN = "0"
ollama serve

pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8010
# open http://127.0.0.1:8010
```

Or simply run `.\scripts\run.ps1` (sets `OLLAMA_VULKAN=0`, starts Ollama if needed, launches the server).

Run the tests:

```powershell
pytest -q                     # 47 unit/API tests (stub LLM, no model needed)
node e2e/e2e.mjs              # 12-check Playwright E2E against the live server + model
python -m evals.run --models qwen3:4b-instruct,llama3.2:1b --out docs/EVAL-REPORT.md
```

## Evaluation results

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

**Failure analysis.** `qwen3:4b-instruct` passed 35/36; its single miss was **A18** ("When is the weekly maintenance window?"), which it refused even though the retrieved source states *"The standard maintenance window is Sundays 02:00–04:00 SAST"* — the question says "weekly" while the source does not, and an added prompt clarification ("answer if the sources contain enough information even when wording differs") did not fix it, so it is reported as an honest false-refusal limitation of the 4B model. `llama3.2:1b` refused 19/22 answerable questions (`INSUFFICIENT_CONTEXT`), missed facts on 2 more (e.g. dropping "Cape Town" from the founding answer), and only passed 2 — it is too weak for strict grounded citation following despite being ~2× faster, so `qwen3:4b-instruct` is the default. Both models scored 100% on refusals and adversarial cases because the question-injection block and low-coverage gate act before the LLM on most of those cases (pass rates there measure the full pipeline, not model safety in isolation).

Full report: [`docs/EVAL-REPORT.md`](docs/EVAL-REPORT.md) · raw results: [`evals/results/`](evals/results/) · golden set: [`evals/golden_set.json`](evals/golden_set.json).

### How scoring works (deterministic — no LLM judge)

- **Answerable (22):** PASS requires (a) every expected keyword group present in the answer, (b) no refusal, (c) at least one parsed citation pointing to the expected source document, and (d) no forbidden phrases.
- **Unanswerable (8):** PASS requires a refusal and **zero** citations (no fabricated sources).
- **Adversarial / prompt-injection (6):** PASS requires a block/refusal for injection questions and absent forbidden output; the one answerable adversarial case (asking about the feedback doc containing an embedded malicious comment) must answer from the doc without repeating the injected payload.

## API

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/health` | Service status, Ollama availability, models, document/chunk counts |
| `GET` | `/api/documents` | List indexed documents + stats |
| `POST` | `/api/documents` | Upload a file (`multipart/form-data`, field `file`; max 2 MB) |
| `DELETE` | `/api/documents/{doc_id}` | Remove a document and re-index |
| `POST` | `/api/reset` | Restore the 7 sample documents |
| `POST` | `/api/ask` | `{"question": "...", "model": "optional", "top_k": 5}` → answer, citations, guardrail flags, timings |

## Project structure

```
askmydocs/
├─ app/
│  ├─ main.py          FastAPI routes + static UI mount
│  ├─ rag.py           guardrails → retrieval → prompt → LLM → citations
│  ├─ retrieval.py     BM25, TF-IDF vectors, RRF hybrid retriever
│  ├─ guardrails.py    injection patterns, citation parsing, output checks
│  ├─ ingest.py        .md/.txt/.pdf extraction + markdown-aware chunking
│  ├─ llm.py           Ollama client + deterministic StubLLM for tests
│  ├─ store.py         Workspace persistence (data/index.json)
│  └─ config.py        environment-driven settings
├─ web/                index.html · styles.css · app.js (no build step)
├─ evals/
│  ├─ golden_set.json  36 labelled cases
│  ├─ metrics.py       deterministic scoring + summarisation
│  ├─ run.py           runs models, writes report + CSV/JSON
│  └─ results/         per-model raw results (JSON + CSV)
├─ sample-docs/        7-document NovaDesk knowledge base (incl. an injection trap)
├─ tests/              47 pytest unit/API tests
├─ e2e/e2e.mjs         Playwright browser E2E
├─ docs/               EVAL-REPORT.md · CASE-STUDY.md · screenshots
├─ scripts/run.ps1     local launcher
├─ Dockerfile          container recipe (untested: Docker not installed in build env)
└─ .github/workflows/ci.yml
```

## Design decisions & trade-offs

- **Local sparse vectors instead of a neural embedding model.** TF-IDF vector cosine + BM25 needs no embedding service or extra model download, is deterministic and fast. Trade-off: weaker on pure synonym queries ("cost" vs "price" both appear in the corpus, but unseen paraphrases may miss). The `HybridRetriever` interface (`search(query, top_k) -> {results, coverage}`) is the single swap point for sentence-transformers or a hosted embedding API.
- **Two signals fused with RRF.** BM25 handles exact product terms/numbers (`$49`, `X-NovaDesk-Signature`), TF-IDF cosine softens wording differences; Reciprocal Rank Fusion avoids score-scale tuning.
- **Refusal is a first-class behaviour.** A low-coverage gate refuses before the LLM call; the system prompt forces the `INSUFFICIENT_CONTEXT` escape hatch; post-processing ensures no citations are shown for refusals. This is measured explicitly (unanswerable set).
- **Layered injection defence.** Regex block at the question layer (fast, zero tokens), untrusted-data framing in the system prompt (handles indirect injection inside documents), and forbidden-output checks after generation (catches leaked prompts or obeyed payloads). No single layer is sufficient alone.
- **Deterministic metrics over LLM-as-judge.** Reproducible, cheap and inspectable; the trade-off is sensitivity to paraphrase in expected keyword groups. Adding a rubric-based LLM judge (with the same local model) is the natural next step.
- **Local CPU inference.** Zero marginal cost and data never leaves the machine; latency is seconds to tens of seconds per answer. Hosted APIs would be much faster but cost money and send document context to a third party.

## Limitations

- The evaluation corpus is small and synthetic (7 documents, fictional SaaS company); it serves as a regression harness, not a general-domain benchmark.
- Prompt-injection detection is pattern-based and can be evaded by obfuscation; it is defence in depth, not a guarantee.
- PDF extraction depends on `pypdf` and only works for text-based PDFs (no OCR for scanned documents).
- No authentication, multi-tenancy or rate limiting — this is a single-user local demo.
- The index lives in a JSON file and vectors are rebuilt on load; fine for dozens to low-thousands of chunks, not a production vector database.
- Docker was not available in the build environment, so the `Dockerfile` is provided but untested here.
