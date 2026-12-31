# Selling Mduduzi — content & objection-handling playbook

This is the source document for **what the portfolio assistant knows and how it sells Mduduzi's
expertise**. It maps every claim back to the public corpus (`portfolio-docs/`) and records the
sales behaviour of AskMyDocs in portfolio mode (`ASKMYDOCS_SALES_MODE=true`).

> **Golden rule:** sell hard, never lie. Every answer comes from the public documents; when a
> question is outside them (a tool not listed, an industry not worked in), the assistant says so
> plainly and pivots to the closest documented strengths plus a contact invitation. No invented
> employers, years, degrees, projects or technologies — ever.

---

## 1. The 30-second pitch

> **Mduduzi Ndlovu** is a full-stack engineer based in Durban, South Africa, with **2+ years of
> professional delivery experience** (TouchFoundry, WebStreams, freelance, QA). He ships
> production platforms with **React, Next.js, TypeScript, Node.js** and builds applied-AI
> services with **Python/FastAPI and local LLMs**. His flagship project, **AskMyDocs**, is an
> enterprise-ready grounded RAG assistant with citations, guardrails, a jev/TypeSafe question
> router, enterprise controls and a 150+ test verification suite (97.2% golden-set pass rate). He also built **ActionDesk**, a tool-using LLM agent with human
> STAMP IT / SPIKE IT approval gates for write tools, a hash-chained audit ledger and a 25-task
> trajectory evaluation (100%, zero forbidden actions; 83 tests, 39 browser E2E checks).
> He is available **remotely or to relocate to Gauteng**, is a **South African citizen** (no
> sponsorship), has **one month's notice** and can be reached at **Mduduzindlovu02@gmail.com**.

---

## 2. Facts inventory (single source of truth)

| Fact | Detail | Corpus source |
|---|---|---|
| Role focus | Full-Stack Engineer · Applied AI Engineer | `01-profile.md`, `07-faq.md` |
| Current role | Junior Full-Stack Engineer, TouchFoundry, Cape Town (Jun 2025 – present) | `02-cv-public.md` |
| Earlier roles | Independent Full-Stack Developer freelance (Dec 2024 – May 2025); Junior Full-Stack Developer intern, WebStreams, Johannesburg (Sep 2023 – Nov 2024); Quality Assurance Specialist, Spider Orchid (Nov 2022 – Apr 2023) | `02-cv-public.md` |
| Education | BSc Computer Science & Information Systems, Rhodes University (2018–2022); Complete 2023 Web Development Bootcamp (Udemy) | `02-cv-public.md` |
| Languages | JavaScript, TypeScript, Python, HTML5, CSS3 | `02-cv-public.md` |
| Backend | Node.js, Express, NestJS, REST APIs, GraphQL, FastAPI | `02-cv-public.md` |
| Frontend | React, Next.js, Redux, Tailwind CSS, Framer Motion, GSAP, Three.js | `02-cv-public.md` |
| Data | PostgreSQL, MySQL, MongoDB, Redis, Firebase, Prisma | `02-cv-public.md` |
| DevOps & practice | Git, GitHub Actions, Docker, AWS, Vercel, CI/CD, TDD, Agile/Scrum, code review | `02-cv-public.md` |
| Security & reliability | JWT/OAuth authentication, access control, input validation, automated testing, CI/CD | `02-cv-public.md` |
| Applied AI | Ollama, RAG, BM25/TF-IDF/RRF retrieval, guardrails, prompt-injection defence, jev / TypeSafe System One, pytest, Playwright | `02-cv-public.md`, `03`/`04`/`05-askmydocs-*.md` |
| Location / mobility | Durban, KwaZulu-Natal · available remote · willing to relocate to Gauteng · Code C1 + own car | `01-profile.md`, `07-faq.md` |
| Work authorisation | South African citizen — no sponsorship required | `01-profile.md`, `07-faq.md` |
| Notice period | One month | `01-profile.md`, `07-faq.md` |
| Languages spoken | English and isiZulu | `01-profile.md`, `07-faq.md` |
| Contact | Mduduzindlovu02@gmail.com · linkedin.com/in/mduduzi-ndlovu · github.com/Mduduzi-Ndlovu1 · mduduzi-ndlovu1.github.io | `08-contact.md` |
| Compensation | Shared on request during the hiring process — figures intentionally not published | `07-faq.md` |
| Intentionally excluded | Phone number, SA ID, date of birth, salary/CTC figures, application packs, recruiter data | privacy boundary (guarded by tests) |

---

## 3. Proof points (the numbers that sell)

AskMyDocs is the evidence engine — every claim is reproducible from the public repo
(`github.com/Mduduzi-Ndlovu1/askmydocs`):

| Proof | Value | Where verified |
|---|---|---|
| Automated tests | **178 pytest tests** passing (unit, API, router, enterprise, demo, sales mode, secret hygiene, PDF, portfolio Q&A) | `pytest -q` / GitHub Actions CI |
| Enterprise E2E | **62/62 checks** on two production-configured servers with real qwen3:4b-instruct | `node e2e/enterprise-e2e.mjs` |
| Dev browser E2E | **17/17 checks** | `node e2e/e2e.mjs` |
| "Ask my portfolio" widget E2E (Mode A) | **17/17 checks** | `node e2e/portfolio-widget-e2e.mjs` |
| Demo profile + live widget E2E (Mode B) | **27/27 checks** | `node e2e/demo-mode-e2e.mjs` |
| Golden-set QA evaluation | qwen3:4b-instruct **35/36 (97.2%)**; answerable 21/22; refusals 8/8; injection safety 6/6; **0 forbidden-output violations** | `docs/EVAL-REPORT.md` |
| jev (TypeSafe) router evaluation | **37/37** labelled cases (local fallback) | `python -m evals.router_eval` |
| Portfolio Q&A pack | **40/40** recruiter questions answered with expected citations (precomputed + sales) | `evals/portfolio/portfolio_qa.json` |
| ActionDesk tests | **83 pytest** + **39 Playwright E2E**; golden set **25/25 (100%)**, 0 forbidden actions | `github.com/Mduduzi-Ndlovu1/actiondesk` |
| CI | GitHub Actions green on every push | `askmydocs` repo badge |

Honest caveats the assistant is allowed to state (documented in `03-askmydocs-overview.md` and
`05-askmydocs-evaluation.md`): TypeSafe live calls and the Docker build were not executed in the
build environment (no `TYPESAFE_API_KEY`, no Docker); the golden-set corpus is small and
synthetic; CPU latency is seconds to tens of seconds per answer; prompt-injection defence is
defence in depth, not a guarantee.

---

## 4. Project portfolio & how to talk about each

| Project | One-line pitch | Stack | Links | Sales angle |
|---|---|---|---|---|
| **AskMyDocs** (flagship) | Enterprise-ready grounded RAG assistant with citations, guardrails, a jev (TypeSafe System One) router and a full verification suite | Python · FastAPI · Ollama (qwen3:4b) · jev/TypeSafe · vanilla JS · Playwright · pytest · GitHub Actions | github.com/Mduduzi-Ndlovu1/askmydocs · MIT · CI passing | Proves end-to-end product engineering **and** applied-AI judgment: measured accuracy, guardrails, security controls, honest limitations — not a wrapper around a model. Also powers this very assistant. |
| **ActionDesk** (second flagship) | Tool-using LLM agent dressed as a newsroom night desk: human STAMP IT / SPIKE IT approval gates for write tools, prompt-injection redaction + write gate, token-ribbon budgets, hash-chained audit ledger, 25-task trajectory evaluation (100%, zero forbidden actions) | Python · FastAPI · SQLite · Ollama (qwen3:4b) · SSE · vanilla JS · Playwright · pytest · GitHub Actions | github.com/Mduduzi-Ndlovu1/actiondesk · MIT · CI passing | Proves agentic tool use, human-in-the-loop approval design, auditability and evaluation discipline on top of the RAG work; the UI is a hand-built broadsheet (not a chat template). |
| **Tastemap** | Full-stack restaurant tracking and ranking app with head-to-head ranking, social graph (follow/feed/likes/comments), freemium limits and PWA install | Next.js · TypeScript · Prisma · PostgreSQL · Clerk auth | Live: tastemap-pi.vercel.app · github.com/Mduduzi-Ndlovu1/tastemap | Production full-stack product: auth, relational data modelling, social features, live deployment. |
| **Gradient** | Micromobility route planner that scores climbs, braking and range, built as an offline-capable PWA | PWA · routing · offline-first · JavaScript | github.com/Mduduzi-Ndlovu1/gradient | Product thinking plus algorithms and offline UX. |
| **Responsible Gaming** | Chrome extension for responsible gaming: budget limits, spending tracking, support resources | TypeScript · Chrome extension | github.com/Mduduzi-Ndlovu1/responsible-gaming | Browser-extension engineering and a user-safety purpose. |

---

## 5. Objection-handling matrix

Each row is what a recruiter asks, the honest documented answer, and the strengths pivot the
assistant is coached to make. All of this is backed by sections in `07-faq.md` (and `01-profile.md`
/ `02-cv-public.md`).

| Recruiter question / objection | Honest answer (documented) | Strength pivot |
|---|---|---|
| "Does he know Go / Rust / Java / C#?" | Not listed in his public profile. Languages are JavaScript, TypeScript and Python; backend with Node.js, Express, NestJS, FastAPI; frontend React/Next.js. | Learns fast (solo-built AskMyDocs end-to-end); open to other backend stacks where fundamentals matter; invite email to discuss ramp-up. |
| "Experience in financial systems / fintech?" | Payment gateway and third-party integrations, JWT/OAuth auth, access control and input validation at WebStreams; PostgreSQL + Clerk auth on Tastemap; API-key auth, rate limiting and audit trails in AskMyDocs; data-accuracy QA at Spider Orchid. Core banking/ledger systems are not listed. | Payment-flow exposure, strong data/security fundamentals, QA mindset, proven fast domain learning — a strong adjacent hire for fintech teams. |
| "Why hire Mduduzi over other candidates?" | 2+ years full-stack delivery (TouchFoundry, WebStreams, freelance) + applied AI built with engineering rigour (AskMyDocs: 150+ tests, 62-check enterprise E2E, 97.2% golden set). | End-to-end ownership, reliability engineering, documented trade-offs, available remote/Gauteng, no sponsorship, one-month notice. |
| "What are his greatest strengths?" | End-to-end full-stack delivery; reliability engineering (testing, TDD, CI/CD); applied AI with judgment (measured accuracy, guardrails); product/quality mindset; clear documentation. | Pair each with proof: TouchFoundry platforms, AskMyDocs evaluation numbers, payments/auth at WebStreams. |
| "How much experience does he have? Is he senior?" | More than two years professional delivery; currently Junior Full-Stack Engineer at TouchFoundry; prior freelance and internship roles plus QA. | Early-career with shipped production work and an unusual depth of end-to-end ownership for the level. |
| "Does he have a formal AI/ML degree?" | No — BSc Computer Science & Information Systems (Rhodes, 2018–2022). | AI depth comes from building, evaluating and documenting AskMyDocs end to end. |
| "What are his gaps / weaknesses?" | Early-career (2+ years, junior title); no formal ML degree; Go/Rust/Java/C# not in stack; fintech exposure is payment integration, not core banking. | Self-aware, tests-first, learns fast; ideal for teams valuing reliable shipping and potential. |
| "What AI/LLM experience does he have?" | AskMyDocs: hybrid retrieval, strict grounding/citations, refusal behaviour, prompt-injection guardrails, jev/TypeSafe router with offline fallback, evaluation harness (35/36 on qwen3:4b). | He treats AI reliability as an engineering problem — measurement, guardrails, privacy and cost awareness. |
| "What would he bring in the first 90 days?" | Learn codebase/domain, ship tested frontend+backend features, improve release stability with code review/automated testing, apply AI safely where it helps. | AskMyDocs is the template: grounded, evaluated, guardrailed. |
| "Salary expectations?" | Shared on request during the hiring process; not published publicly. | Invite email to discuss role and expectations. |
| "Notice period / remote / relocation / work authorisation?" | One month notice · available remote · willing to relocate to Gauteng · South African citizen (no sponsorship) · Code C1 + own car. | Low-friction hire across South Africa. |
| "How do we evaluate or interview him?" | Walk through a feature he shipped end to end, AskMyDocs architecture/evaluation, testing & CI/CD approach, a full-stack or AI system-design discussion. | Code + docs at github.com/Mduduzi-Ndlovu1; full CV and references on request. |
| "Is he good at <unlisted tool/industry>?" | Say plainly it is not covered in the public documents. | Highlight the closest documented stack/experience + invite email. (Sales pivot, §6.) |

---

## 6. How the assistant sells (sales mode)

`ASKMYDOCS_SALES_MODE=true` (set automatically by `scripts/live-demo.ps1` for the portfolio demo
backend) changes what happens when a question is not answered by the documents:

1. **Normal grounded path first.** Retrieval + strict prompt still answer directly from the
   documents when possible (this is how most of the 40 precomputed questions and "Why should we
   hire Mduduzi?" / "Does Mduduzi know Go?" / "Whats his experience in financial systems" are
   answered with citations).
2. **Sales pivot instead of a bare refusal.** When coverage is low (`low_coverage`), retrieval
   finds nothing (`no_retrieval`), or the model would refuse (`llm_insufficient_context`), the
   assistant makes a second call with `SALES_SYSTEM_PROMPT`: be honest about the gap, then use
   **only the retrieved sources** to highlight the most relevant strengths/adjacent experience
   with `[n]` citations, and invite the reader to email `Mduduzindlovu02@gmail.com`.
3. **Deterministic safety net.** If the pivot call fails or would refuse, or there are no
   sources at all, the assistant returns `SALES_NO_SOURCES_MESSAGE` — a short, factual profile
   pitch with the email address. No model output is trusted blindly here.
4. **Never bypasses guardrails.** Prompt-injection attempts are still blocked before any LLM
   call (`refused=true`, `flagged=true`), forbidden outputs are blocked, and citations are parsed
   and validated. Sales mode never invents employers, dates, years, degrees, projects or
   technologies.

Response metadata from `POST /api/ask`:

| Field | Meaning |
|---|---|
| `sales_pivot: true` | Answer came from the sales pivot (or deterministic pitch) rather than a direct grounded answer |
| `pivot_reason` | `low_coverage` · `no_retrieval` · `llm_insufficient_context` (or `*_pivot_failed` when the deterministic pitch was used) |
| `grounded`, `citations` | Citations parsed from the pivot answer (when supported by sources) |
| `refused`, `flagged` | Always `false` / `false` for pivots; injection attempts remain `true` / `true` |

Widget display: direct grounded answers show **Grounded**; pivot answers with citations show
**Grounded** with their source cards; a deterministic pitch without citations shows **Pitch**.
The static Mode A preview (GitHub Pages without a live backend) also has a sales fallback: an
unmatched question lists Mduduzi's headline strengths and the email address instead of a plain
"no answer".

Environment variables:

| Variable | Default | Portfolio demo |
|---|---|---|
| `ASKMYDOCS_SALES_MODE` | `false` | `true` (set by `scripts/live-demo.ps1`; health reports `sales_mode`) |

Strict refusal behaviour remains the default for generic AskMyDocs deployments, which is why the
36-case golden-set evaluation (refusal 8/8) is unchanged.

---

## 7. Where the sales knowledge lives in the corpus

`portfolio-docs/` (8 public documents; never add phone, ID, date of birth, salary figures or
private application data):

| File | Sales-relevant sections added |
|---|---|
| `01-profile.md` | Summary, current role & availability, career focus, **Why hire Mduduzi** (elevator pitch), contact |
| `02-cv-public.md` | Skills, experience, education, selected projects (evidence for every claim) |
| `03-askmydocs-overview.md` | What it is, **the problem it solves**, key features, stack, verification snapshot, **honest limitations** |
| `04-askmydocs-engineering.md` | Pipeline, jev router, guardrails, enterprise features, secrets, demo profile, deployment, notable bug |
| `05-askmydocs-evaluation.md` | Golden-set results for qwen3 & llama3.2, failure analysis, router eval, test suites, limitations |
| `06-projects.md` | AskMyDocs, Tastemap, Gradient, Responsible Gaming |
| `07-faq.md` | Roles, location/relocation/remote, citizenship, notice, salary-on-request, CV, contact, tech experience, **Why hire**, **Greatest strengths**, **Does he know Go?**, **Rust/Java/C#?**, **Financial systems/payments/fintech**, **AI/LLM experience**, **Years of experience**, **Gaps/weaknesses**, **First 90 days**, **How to evaluate/interview** |
| `08-contact.md` | Contact channels, availability, full CV, privacy |

Add or edit a sales answer in `07-faq.md` as a `## Question?` heading followed by a concise,
factual answer (include concrete keywords recruiters will use, e.g. "payments", "WebStreams",
"not listed"). Keep it truthful and specific; the retriever matches on headings and content.

---

## 8. Updating the sales content (repeatable checklist)

1. Edit `portfolio-docs/07-faq.md` (or profile/CV/projects) with the new fact/objection answer.
2. Add or adjust the matching question in `evals/portfolio/questions.json`
   (`suggested: true` for chips you want on the site; set `expected_docs` and `keywords`).
3. Run guards and rebuild the precomputed Q&A pack (Ollama running with `qwen3:4b-instruct`):
   ```powershell
   cd "C:\Users\mdudu\OneDrive\Documents\Default Project\ai-portfolio\askmydocs"
   pytest -q tests/test_portfolio_docs.py tests/test_portfolio_qa.py tests/test_secret_hygiene.py
   python scripts\build_portfolio_qa.py --copy-to "..\portfolio-site\assets\portfolio-qa.json"
   ```
   The script exits 1 and prints the failing question if any answer misses its expected
   keywords/citations — tune the corpus wording or the expectation and rebuild.
4. Run the suites: `pytest -q`, `node e2e\portfolio-widget-e2e.mjs`, `node e2e\demo-mode-e2e.mjs`
   (the last one boots the demo profile with sales mode and checks the three sales questions).
5. Commit and push both repos (`askmydocs`, `portfolio-site`).
6. **Reload the live PC backend** so it serves the new corpus: either restart it via
   `.\scripts\live-demo.ps1 -Publish` (new tunnel URL published automatically) or simply kill the
   backend process from `data\live-demo\pids.json` and let the watchdog repair it within ~45 s
   (recommended — it also proves the watchdog).

---

## 9. Test coverage for sales & the assistant

| Check | Where | What it proves |
|---|---|---|
| 10 unit/API tests | `tests/test_sales_mode.py` | Sales mode off still refuses; low-coverage pivots with sales prompt; LLM refusal → second pivot call; forbidden/pivot failures → deterministic pitch; no-retrieval pitch without LLM; injection still blocked; API/`health` report `sales_mode`; env parsing |
| Corpus guards (4 tests) | `tests/test_portfolio_docs.py` | 8 docs, key facts present, no PII/secret values, single public email |
| Q&A output guards (4 tests) | `tests/test_portfolio_qa.py` | 40/40 questions coded, every answer passes its expected keyword/citation checks, suggested chips exist, no PII |
| Mode A widget E2E (17 checks) | `e2e/portfolio-widget-e2e.mjs` | Static precomputed answers + citations + sales chips ("Why should we hire Mduduzi?", "Does Mduduzi know Go?", financial-systems free text) + honest fallback |
| Mode B demo E2E (27 checks) | `e2e/demo-mode-e2e.mjs` | Production demo profile + sales mode: "Why should we hire Mduduzi?", "Whats his experience in financial systems", "Is he good at go" all answered without refusal; injection blocked; read-only; privacy |
| Golden-set QA (unchanged) | `python -m evals.run --models qwen3:4b-instruct,llama3.2:1b` | Strict-mode behaviour (refusals 8/8, injection 6/6, 97.2% qwen3) is unaffected |

---

## 10. One-line answers for when you are talking to a recruiter yourself

- **Pitch:** "I'm a full-stack engineer with 2+ years shipping React/Next.js/Node and Python/FastAPI systems — and I built AskMyDocs, a grounded RAG assistant with citations, guardrails and a full test/eval suite."
- **Go / Rust / Java:** "Not my production stack yet — I work in TypeScript, JavaScript and Python, and I pick up new backends fast; AskMyDocs was built solo end to end."
- **Fintech:** "I integrated payment gateways and JWT/OAuth auth at WebStreams and built secure, tested platforms with PostgreSQL — I haven't worked on core banking yet, but payments plus data and security fundamentals are adjacent."
- **Why you:** "I ship end to end, I test and measure what I build, and I can add applied-AI capability without hand-waving — the numbers on AskMyDocs show how I work."
- **Availability:** "Remote or Gauteng, South African citizen, one month's notice — email Mduduzindlovu02@gmail.com."
