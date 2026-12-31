# Ask my portfolio — AskMyDocs as the interface to Mduduzi's portfolio

> **What this is:** the portfolio site (https://mduduzi-ndlovu1.github.io/) has an
> **"Ask my portfolio"** widget powered by AskMyDocs. Visitors ask recruiter-style
> questions about Mduduzi's experience, projects, AskMyDocs itself, evaluation results and
> availability, and every answer cites the public source document it came from.
>
> **What this document is:** the operating manual. Read the [runbook](#8-runbook-for-future-you--an-ai-agent)
> to refresh content, re-record the demo, or flip on the live hosted backend ("Mode B")
> without re-deriving anything.

---

## 1. Two modes, one widget

| | **Mode A — static preview (live today)** | **Mode B — live hosted demo (flip-on switch)** |
|---|---|---|
| Backend needed | None — pure GitHub Pages | AskMyDocs demo server (VM, Hugging Face Space, or Cloudflare Worker in front) |
| Answers | Precomputed by running the real AskMyDocs pipeline (qwen3:4b-instruct) over `portfolio-docs/` | Generated live per question by a local Ollama model |
| Questions | Curated set in `evals/portfolio/questions.json` (40 questions) + in-browser matching for free text | Any question the model can answer from the corpus |
| Citations | Source cards link to `portfolio-docs/<file>` on GitHub | Same, live |
| Cost / risk | $0, no abuse surface | Hosting cost + rate limiting + abuse monitoring |
| Fallback | — | Widget automatically falls back to Mode A if the backend is down/slow |

The switch is **one line** in `portfolio-site/assets/portfolio-config.js`:

```js
window.ASKMYDOCS_CONFIG = {
  liveApiUrl: "",   // <-- Mode A. Set to "https://your-demo-host" to enable Mode B.
  ...
};
```

No API keys ever go in the static site. Mode B's demo backend exposes only read-only,
per-IP rate-limited visitor endpoints (`ASKMYDOCS_DEMO_MODE=true`); admin endpoints stay
protected by `ASKMYDOCS_ADMIN_KEY`.

---

## 2. Architecture

```mermaid
flowchart LR
    subgraph Public["GitHub Pages (portfolio-site)"]
      W[Ask my portfolio widget]
      Q[(assets/portfolio-qa.json<br/>Mode A answers)]
      C[assets/portfolio-config.js<br/>liveApiUrl]
    end
    subgraph Corpus["askmydocs/portfolio-docs (public corpus)"]
      D1[01-profile] --- D2[02-cv-public] --- D3[03-askmydocs-overview]
      D4[04-askmydocs-engineering] --- D5[05-askmydocs-evaluation]
      D6[06-projects] --- D7[07-faq] --- D8[08-contact]
    end
    W -->|read| Q
    W -->|read| C
    W -->|"Mode A: in-browser match + citations"| Q
    W -->|"Mode B: POST /api/ask (CORS)"| API
    BUILD[scripts/build_portfolio_qa.py<br/>real AskMyDocs + qwen3:4b] -->|reads| Corpus
    BUILD -->|writes| Q
    API[AskMyDocs demo server<br/>ASKMYDOCS_DEMO_MODE=true<br/>corpus = portfolio-docs] -->|reads| Corpus
    API -->|JSON answer + citations + route| W
```

**Request flow in Mode B:** widget → `POST {liveApiUrl}/api/ask {question}` → middleware
(rate limit per IP → demo bypass for visitor routes) → jev router (injection block / guide
intents / knowledge) → hybrid retrieval → optional Ollama call → citations + `route` →
widget renders answer, source cards and feedback buttons. If anything fails or times out
(60 s), the widget renders the precomputed Mode A answer with a notice.

---

## 3. File map

| Path | Repo | Purpose |
|---|---|---|
| `portfolio-docs/*.md` | askmydocs | **Public corpus** (8 documents). Everything here is public via citations. |
| `evals/portfolio/questions.json` | askmydocs | 40 curated recruiter questions with categories, expected docs, keyword groups, `suggested` flags |
| `scripts/build_portfolio_qa.py` | askmydocs | Runs the real pipeline → `evals/portfolio/portfolio_qa.json`; scores each answer |
| `evals/portfolio/portfolio_qa.json` | askmydocs | Canonical Mode A output (40 cited answers + summary) |
| `tests/test_demo_mode.py` | askmydocs | 8 tests for the read-only demo profile |
| `tests/test_portfolio_docs.py` | askmydocs | Corpus completeness + **PII/secret guards** |
| `tests/test_portfolio_qa.py` | askmydocs | Q&A output quality + PII guards + scorer unit tests |
| `e2e/portfolio-widget-e2e.mjs` | askmydocs | Mode A browser E2E (serves portfolio-site locally, no Ollama needed) |
| `e2e/demo-mode-e2e.mjs` | askmydocs | Mode B E2E: boots production demo server + live widget with real qwen3 + fallback path |
| `docs/SALES-PLAYBOOK.md` | askmydocs | Sales content dossier: facts, proof points, projects, objection-handling matrix, sales-mode behaviour |
| `tests/test_sales_mode.py` | askmydocs | 10 unit/API tests for the sales pivot, framing, deterministic fallback and injection safety |
| `docs/PORTFOLIO-ASSISTANT.md` | askmydocs | This runbook |
| `assets/portfolio-qa.json` | portfolio-site | Copy of the Q&A JSON served by the widget |
| `assets/portfolio-widget.js` | portfolio-site | Widget: matching, rendering, citations, live call, fallback, feedback |
| `assets/portfolio-config.js` | portfolio-site | **The Mode B switch** (`liveApiUrl`) + source link base |
| `index.html` (`#ask` section) | portfolio-site | "Ask my portfolio" UI |

---

## 4. The public corpus (`portfolio-docs/`)

| File | Content |
|---|---|
| `01-profile.md` | Summary, current role, availability, notice, location/relocation, work authorisation, languages, contact |
| `02-cv-public.md` | Redacted CV: summary, competencies, technical skills, all four roles, education, selected projects |
| `03-askmydocs-overview.md` | AskMyDocs: what it is, problem it solves, key features, stack, verification snapshot, honest limitations |
| `04-askmydocs-engineering.md` | Pipeline, retrieval/chunking, grounding, jev router, guardrail layers, enterprise features, secrets policy, demo profile, deployment, notable PDF bug |
| `05-askmydocs-evaluation.md` | Golden-set methodology, qwen3 & llama3.2 results, failure analysis, router eval, test suites, evaluation limits |
| `06-projects.md` | AskMyDocs, Tastemap, Gradient, Responsible Gaming |
| `07-faq.md` | Recruiter FAQ (roles, location, citizenship, notice, salary handling, tech experience, AI degree, contact…) + AskMyDocs FAQ |
| `08-contact.md` | Contact channels, availability, full CV on request, privacy note |

**Privacy boundary — non-negotiable**

- The public corpus must **never** contain: SA ID number, date of birth, phone number,
  salary/CTC figures, application packs, recruiter names/emails, company research, private
  notes, or credentials.
- `tests/test_portfolio_docs.py` and `tests/test_portfolio_qa.py` scan for those patterns
  and for a single allowed contact email (`Mduduzindlovu02@gmail.com`).
- Compensation is handled explicitly: *"Mduduzi's salary expectations are shared on request
  during the hiring process…"* — a legitimate answer with a citation to `07-faq.md`.
- The **private** workspace (application packs, JDs, interview notes) stays on the local
  AskMyDocs instance; never publish it or add it to `portfolio-docs/`.

---

## 5. Mode A — precomputed answers (live now)

**Build / rebuild** (needs Ollama running with `qwen3:4b-instruct`; ~5–6 minutes on CPU):

```powershell
cd "C:\Users\mdudu\OneDrive\Documents\Default Project\ai-portfolio\askmydocs"
python scripts\build_portfolio_qa.py --copy-to "..\portfolio-site\assets\portfolio-qa.json"
```

- Reads `portfolio-docs/` + `evals/portfolio/questions.json`, runs `answer_question` with
  `LocalRouter` and `qwen3:4b-instruct` (the same pipeline as the app), scores each answer
  deterministically (answerable = keyword groups + citation to expected doc; refusal =
  refused with no citations; injection = flagged + refused).
- Writes `evals/portfolio/portfolio_qa.json`; copies to the portfolio site only when all
  items pass. Prints per-question PASS/FAIL and a summary. Exit code 1 if anything fails.
- Useful flags: `--model llama3.2:1b`, `--limit 5` (quick smoke), `--out other.json`.
- With only the standard library/venv: `pip install -r requirements.txt` (already includes
  `requests`, `pypdf`, `python-dotenv`).

**Latest build:** 40/40 (100%) — answerable 38/38 (including why-hire, strengths, Go/other stacks,
financial systems & payments, ActionDesk, AI agents & human-in-the-loop approvals, AI/LLM experience,
years of experience, gaps, salary-on-request, evaluation results 35/36, enterprise features, secrets
policy), refusal 1/1 (out-of-scope question),
injection 1/1 (blocked pre-LLM). Generated with `qwen3:4b-instruct`, local fallback router, with
the sales framing enabled for answerable questions.

**How the widget matches free text:** tokenises the question, applies a small synonym map
(`shipped→built`, `pay→salary`, `relocating→relocate`, …), strips stopwords, computes an
IDF-weighted score against each precomputed question (question tokens weighted 2.4×, answer
+ citation tokens 1.0×), accepts exact normalised matches immediately and otherwise
requires a score ≥ 0.75. No match → honest fallback message with the contact email. This is
lexical, not an LLM: Mode A is a preview, not open-ended.

---

## 6. Mode B — live hosted demo profile

`ASKMYDOCS_DEMO_MODE=true` turns AskMyDocs into a safe public demo:

| Behaviour | Detail |
|---|---|
| Corpus | Always `ASKMYDOCS_DEMO_DOCS` (default `portfolio-docs/`), re-ingested on every startup so a stale index is never served |
| Public visitor routes (no key, per-IP rate limited) | `POST /api/ask`, `POST /api/route`, `GET /api/documents`, `POST /api/feedback` (+ `GET /api/health`, `/api/ready` always public) |
| Blocked mutations | `POST /api/documents`, `DELETE /api/documents/{id}`, `POST /api/reset` → HTTP **403** "disabled in the public demo" |
| Admin protection | `/api/metrics` and `/api/audit` still require `ASKMYDOCS_ADMIN_KEY`; in `ASKMYDOCS_ENV=production` the demo profile **refuses to start** without an admin key (or API keys) |
| Rate limit | `ASKMYDOCS_RATE_LIMIT_PER_MINUTE` per IP/key (recommend **6/minute** for a public demo); health/ready exempt |
| CORS | `ASKMYDOCS_CORS_ORIGINS=https://mduduzi-ndlovu1.github.io` (plus local origins for tests) |
| Sales mode | `ASKMYDOCS_SALES_MODE=true` (set by `live-demo.ps1`): direct answers framed warmly; uncovered questions pivot honestly to documented strengths + email; see §6b |
| Audit / feedback | Actor `demo-visitor`; questions hashed (16-hex SHA-256); raw questions/answers/keys never logged |
| Health | `demo_mode: true`, `auth_mode: "demo"` |
| Router | jev / TypeSafe if `TYPESAFE_API_KEY` + CLI exist, otherwise deterministic `local-fallback` |
| UI note | The API is the integration point (the portfolio widget is the UI); opening the backend root still works but mutations are read-only |

**Tests**

```powershell
pytest -q tests/test_demo_mode.py      # 8 fast tests, no model needed
node e2e/demo-mode-e2e.mjs             # boots the real demo server + live widget (needs Ollama qwen3:4b)
```

`e2e/demo-mode-e2e.mjs` starts a production demo server on an isolated port (`:8014` by
default, so it never collides with the live PC backend on `:8013`), serves a temporary copy
of the portfolio site on `:8022` with `liveApiUrl` pointed at it, verifies public asks with
real qwen3, injection block, guide intent, 403 mutations, admin protection, CORS, audit
privacy, the live widget answer with feedback, **and** the fallback path when the backend
is unreachable.

---

## 6b. Sales mode — selling Mduduzi's expertise

The portfolio backend runs with `ASKMYDOCS_SALES_MODE=true` (set by `scripts/live-demo.ps1`).
The content and objection-handling playbook lives in
[`SALES-PLAYBOOK.md`](SALES-PLAYBOOK.md); this section describes the behaviour.

**What changes when sales mode is on**

1. **Warm, honest framing on direct answers.** `answer_question(..., sales_fallback=True)` appends
   `SALES_FRAMING` to the strict grounding prompt: be warm/confident, connect the answer to
   Mduduzi's strongest relevant documented experience, and invite the reader to email
   `Mduduzindlovu02@gmail.com`. Facts and `[n]` citations remain mandatory; the model is told never
   to invent anything outside the sources.
2. **Sales pivot instead of bare refusal.** When a question is not answered directly —
   `low_coverage`, `no_retrieval`, or the model returns `INSUFFICIENT_CONTEXT` — the assistant
   makes one extra call with `SALES_SYSTEM_PROMPT` / `build_sales_pivot_messages`: say plainly the
   topic is not covered/not listed, then use **only the retrieved sources** to highlight the most
   relevant strengths or adjacent experience with `[n]` citations, and invite email contact.
3. **Deterministic safety net.** If the pivot call fails, refuses, or returns forbidden output —
   or there are no sources at all — the assistant returns `SALES_NO_SOURCES_MESSAGE`: a short,
   factual profile pitch with the email address. No model output is trusted blindly here.
4. **Guardrails are unchanged.** Prompt injection is still blocked before any LLM call; forbidden
   outputs are blocked; citations are parsed/validated; `sales_mode` never invents employers,
   dates, years, degrees, projects or technologies. Gaps are admitted (e.g. "Go is not listed in
   his documented stack — his languages are JavaScript, TypeScript and Python…").

**Response fields** (`POST /api/ask`):

| Field | Meaning |
|---|---|
| `sales_pivot: true` | Answer came from the pivot (or deterministic pitch) rather than a direct grounded answer |
| `pivot_reason` | `low_coverage` · `no_retrieval` · `llm_insufficient_context` (or `*_pivot_failed` for the deterministic pitch) |
| `grounded` / `citations` | Citations parsed from the pivot answer (when supported by sources) |
| `refused` / `flagged` | `false` for sales pivots; injections remain `true`/`true` |

**UI:** grounded direct answers show **Grounded**; pivot answers with citations show **Grounded**
with source cards; a deterministic pitch without citations shows **Pitch**; the static Mode A
preview has a matching sales fallback for unmatched questions (headline strengths + email).

**Default for generic deployments stays strict** (`ASKMYDOCS_SALES_MODE=false`), so the 36-case
golden-set evaluation (refusal 8/8, injection 6/6, 97.2%) is unchanged. `GET /api/health`
reports `sales_mode`.

**Sales content in the corpus (`portfolio-docs/`)** — still 8 docs, no PII:

- `01-profile.md`: added **Why hire Mduduzi** elevator pitch.
- `07-faq.md`: added **Why should we hire Mduduzi?**, **What are Mduduzi's greatest strengths?**,
  **Does Mduduzi know Go?**, **Does Mduduzi know Rust, Java or C#?**, **What is Mduduzi's
  experience with financial systems, payments or fintech?**, **What is Mduduzi's experience with
  AI and LLMs?**, **How much professional experience does Mduduzi have?**, **What are Mduduzi's
  gaps or weaknesses?**, **What would Mduduzi bring in his first 90 days?**, **How should we
  evaluate or interview Mduduzi?**; updated the "outside the knowledge base" answer to describe
  the honest pivot.
- `evals/portfolio/questions.json`: 40 recruiter questions (31 original + 7 sales/objection
  questions + 2 ActionDesk/AI-agent questions, 4 new suggested chips: "Why should we hire Mduduzi?", "What are Mduduzi's greatest
  strengths?", "Does Mduduzi know Go?", "What is Mduduzi's experience with financial systems or
  payments?"). Precomputed answers are built with the sales framing enabled for answerable
  questions; the refusal-category question (favourite programming language) still stays a
  refusal, and the injection case stays blocked.

---

## 7. Hosting options for Mode B

Never expose Ollama (`:11434`) publicly. The demo backend needs **no API key for visitors**;
only the admin key (kept in the host's secret manager) is required.

### 7.0 Your own PC + HTTPS tunnel (zero account) — the quickest way to go live

GitHub Pages is HTTPS, so it cannot call `http://<your-PC>:8010` directly (mixed content + home NAT). The packaged scripts solve this with an outbound HTTPS tunnel — no router ports are opened, and only AskMyDocs (never Ollama) is exposed:

```powershell
cd "C:\Users\mdudu\OneDrive\Documents\Default Project\ai-portfolio\askmydocs"
.\scripts\live-demo.ps1 -Publish
```

What it does:

1. Ensures Ollama is running (CPU mode if needed) and starts AskMyDocs in **read-only public demo mode** on `127.0.0.1:8013` with the `portfolio-docs/` corpus, CORS for the portfolio origin, trusted-proxy header handling for per-visitor rate limiting, and a generated admin key stored in `data/live-demo/admin.key`.
2. Opens a free HTTPS tunnel: **Cloudflare quick tunnel** (`cloudflared`, downloaded to `tools/` on first run; per-visitor rate-limit buckets via `CF-Connecting-IP`) with automatic fallback to a **localhost.run SSH tunnel** (no account, uses `ssh.exe`; localhost.run does not forward client IPs, so the rate limit applies to one shared bucket and defaults to 20/min). Force one with `-Provider cloudflared` or `-Provider ssh`.
3. Verifies the public URL answers `/api/health` **before** using it, then (with `-Publish`) writes it into `portfolio-site/assets/portfolio-config.js` (`liveApiUrl`), commits and pushes — GitHub Pages redeploys in ~30–60 s.

While it runs, visitors to https://mduduzi-ndlovu1.github.io/ get **live qwen3 answers from your PC** with citations and 👍/👎 feedback; the widget badge shows “live demo connected”. If the PC sleeps, the tunnel dies or you stop the scripts, the widget automatically falls back to the precomputed Mode A answers.

Stop / go back to static answers:

```powershell
.\scripts\stop-live-demo.ps1                # stop backend + tunnel
.\scripts\stop-live-demo.ps1 -ResetSite     # also set liveApiUrl back to "" and push
```

**Important caveats**

- Quick-tunnel / localhost.run URLs are **ephemeral**: they change every time you restart the tunnel. Re-run `live-demo.ps1 -Publish` after a restart (and keep the PC awake while live) or the site falls back to precomputed answers.
- Cloudflare quick-tunnel DNS registration can occasionally be slow or flaky (a new hostname may return NXDOMAIN for a few minutes); the script retries and verifies reachability before publishing, then falls back to localhost.run.
- Rate limiting is per visitor IP with Cloudflare tunnels (`ASKMYDOCS_TRUST_PROXY_HEADERS=true` trusts `CF-Connecting-IP` / `X-Forwarded-For`); with localhost.run all visitors share one bucket.
- `ASKMYDOCS_TRUST_PROXY_HEADERS=true` must only be used behind a trusted local tunnel/proxy — never expose the uvicorn port directly with it enabled.
- For a **permanent** URL (no re-publishing after a restart) use a named Cloudflare Tunnel on your own domain, Tailscale Funnel, or deploy to a VM/Space (§7.1–7.2).
- At the time of writing the site is live through this PC tunnel (`liveApiUrl` in `portfolio-site/assets/portfolio-config.js` holds the active URL); `stop-live-demo.ps1 -ResetSite` reverts to Mode A.

**Automatic watchdog — survives disconnects and PC restarts**

Install once (per-user Scheduled Tasks, no admin needed — same pattern as the hourly job task):

```powershell
.\scripts\install-live-watchdog.ps1
```

It registers two hidden tasks and starts the watchdog immediately:

| Task | Trigger | What it does |
|---|---|---|
| `AskMyDocsLiveDemoWatchdog` | At logon (current user, +20 s delay) | Runs the watchdog loop (`data/live-demo/watchdog.log`) |
| `AskMyDocsLiveDemoWatchdog-Check` | Every 5 minutes | Runs the same loop; a named mutex makes it a no-op if the loop is alive and revives it if it died |

Each cycle (every 45 s, `-IntervalSeconds`) the watchdog:

1. Checks the local demo backend (`http://127.0.0.1:8013/api/ready`) and the public tunnel (`<publicUrl>/api/health`, with one retry).
2. On failure (tunnel dropped, backend died, network was offline at login) it runs `live-demo.ps1 -Publish -Provider <last working>`: restarts the backend + tunnel, verifies the new public URL, and pushes the new `liveApiUrl` to the portfolio site so GitHub Pages follows automatically. Failures are logged and retried every cycle.
3. If everything is healthy but the site's `liveApiUrl` differs from the working URL, it runs `live-demo.ps1 -PublishOnly`.
4. Proactively renews ephemeral `localhost.run` SSH tunnels after 6 hours (`-RenewHours`).

**PC restart:** after you log in, the logon task starts the watchdog; its first cycle sees no backend/tunnel, starts them, and republishes the new tunnel URL. If Wi-Fi/network is not ready yet, it simply retries each cycle until it succeeds. **Requires a logged-in user session** (it does not run at the Windows login screen) and working git credentials (Credential Manager) for the site push; keep the PC awake while live.

**Tested scenarios** (all verified on this PC): simulated tunnel kill → detected next cycle → reconnected and republished in ~16 s, logged `REPAIRED`; `stop-live-demo.ps1` → all processes stopped, `watchdog.disabled` marker written, `watchdog -Once` is a no-op; `install-live-watchdog.ps1` again → watchdog saw the missing backend, restarted everything and published a new URL; the 5-minute safety task fired while the loop was alive and exited immediately (`Another watchdog instance is already running`); the live page was verified through a repaired tunnel (`live demo connected`, citations, `live · qwen3:4b-instruct`).

Manage:

```powershell
Get-Content data\live-demo\watchdog.log -Tail 20            # activity / repairs
Get-ScheduledTask -TaskName 'AskMyDocsLiveDemoWatchdog*' | Select TaskName,State
.\scripts\stop-live-demo.ps1                               # stop demo + watchdog; disables auto-restart (marker)
.\scripts\install-live-watchdog.ps1                        # re-enable + start watchdog
.\scripts\install-live-watchdog.ps1 -Uninstall             # remove tasks + disable watchdog
```

`stop-live-demo.ps1 -ResetSite` additionally reverts the site to Mode A (precomputed answers).

### 7.1 Small VM (recommended: predictable CPU, ~$5–10/month, 4 GB RAM)

```bash
git clone https://github.com/Mduduzi-Ndlovu1/askmydocs.git && cd askmydocs
python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt
curl -fsSL https://ollama.com/install.sh | sh
ollama pull qwen3:4b-instruct

export ASKMYDOCS_ENV=production
export ASKMYDOCS_DEMO_MODE=true
export ASKMYDOCS_DEMO_DOCS=/opt/askmydocs/portfolio-docs
export ASKMYDOCS_ADMIN_KEY='<long-random-admin-key>'      # keep secret
export ASKMYDOCS_CORS_ORIGINS='https://mduduzi-ndlovu1.github.io'
export ASKMYDOCS_RATE_LIMIT_PER_MINUTE=6
export ASKMYDOCS_MODEL=qwen3:4b-instruct
export ASKMYDOCS_DATA_DIR=/var/lib/askmydocs
export OLLAMA_VULKAN=0                                    # only if the GPU backend crashes

python -m uvicorn app.main:app --host 127.0.0.1 --port 8010 --workers 1 \
  --proxy-headers --forwarded-allow-ips='127.0.0.1'
```

Put nginx/Caddy in front for TLS (`demo.example.com` → `127.0.0.1:8010`) so per-IP rate
limiting sees real client IPs (uvicorn only trusts `X-Forwarded-For` from the allowed proxy).
Single worker only: rate limiter, metrics and audit rotation are in-process.

Docker alternative (recipe unverified in the build environment):
`docker compose up -d --build`, add the DEMO env vars, `docker compose exec ollama ollama pull qwen3:4b-instruct`.

### 7.2 Hugging Face Space (Docker SDK)

Create a Docker Space pointing at this repo and set **Variables/secrets**: `ASKMYDOCS_ENV=production`,
`ASKMYDOCS_DEMO_MODE=true`, `ASKMYDOCS_ADMIN_KEY` (secret), `ASKMYDOCS_CORS_ORIGINS=https://mduduzi-ndlovu1.github.io`,
`ASKMYDOCS_RATE_LIMIT_PER_MINUTE=6`, `ASKMYDOCS_PORT=7860`, `OLLAMA_URL=http://127.0.0.1:11434`,
`ASKMYDOCS_DATA_DIR=/tmp/askmydocs`. Start Ollama inside the container (e.g. a `start.sh` that
runs `ollama serve & ollama pull qwen3:4b-instruct && uvicorn app.main:app --host 0.0.0.0 --port 7860`)
or point `OLLAMA_URL` at an external model endpoint. Expect cold starts and slower CPU answers;
the widget's 60 s timeout plus Mode A fallback covers this.

### 7.3 Cloudflare Worker in front (nice if you already use Workers)

Put a Worker between the static site and the backend so the backend can keep API keys **and**
per-IP limits at the edge. Example (`wrangler` project; bind secrets with `wrangler secret put`):

```js
export default {
  async fetch(request, env) {
    const cors = {
      "Access-Control-Allow-Origin": "https://mduduzi-ndlovu1.github.io",
      "Access-Control-Allow-Methods": "POST, OPTIONS",
      "Access-Control-Allow-Headers": "Content-Type",
    };
    if (request.method === "OPTIONS") return new Response(null, { headers: cors });
    if (request.method !== "POST") return new Response("Method not allowed", { status: 405, headers: cors });
    const res = await fetch(env.ASKMYDOCS_URL + "/api/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-API-Key": env.ASKMYDOCS_KEY,
                 "CF-Connecting-IP": request.headers.get("CF-Connecting-IP") || "" },
      body: await request.text(),
    });
    const headers = new Headers(res.headers);
    Object.entries(cors).forEach(([k, v]) => headers.set(k, v));
    return new Response(res.body, { status: res.status, headers });
  },
};
```

Then the backend does **not** need demo mode: run it with `ASKMYDOCS_API_KEYS=<worker key>`
(visitor endpoints require that key, which only the Worker holds) and set the widget's
`liveApiUrl` to the Worker URL. Use edge rate limiting / Turnstile on the Worker for extra
protection. The widget sends only `{question}`; `/api/feedback` would need a Worker route
too if you want thumbs feedback in this setup (otherwise hide it by keeping the Worker POST
path only `/api/ask`; the widget shows feedback buttons only when a live answer returns a
`request_id`, and a failed click degrades quietly to "Feedback unavailable").

---

## 8. Runbook for future-you (or an AI agent)

> Copy-paste prompt for a future agent: *"Open `askmydocs/docs/PORTFOLIO-ASSISTANT.md` and
> follow the relevant runbook section — [refresh content / enable Mode B at URL X / disable
> Mode B]. Repos: `ai-portfolio/askmydocs` and `ai-portfolio/portfolio-site`."*

### 8.1 Refresh the public content (CV, projects, AskMyDocs docs, FAQ)

1. Edit files in `askmydocs/portfolio-docs/` (keep the privacy boundary in §4 — no phone, ID,
   DOB, salary numbers, application packs).
2. If you added new facts, update `askmydocs/evals/portfolio/questions.json` (expected docs,
   keyword groups, `suggested` flags). Keep ≥ 8 suggested answers.
3. Run the fast guards + the rebuild:
   ```powershell
   cd "C:\Users\mdudu\OneDrive\Documents\Default Project\ai-portfolio\askmydocs"
   $env:PYTHONIOENCODING = "utf-8"
   pytest -q tests/test_portfolio_docs.py tests/test_portfolio_qa.py tests/test_secret_hygiene.py
   python scripts\build_portfolio_qa.py --copy-to "..\portfolio-site\assets\portfolio-qa.json"
   ```
   The script exits 1 and prints failing answers if any question misses its expectation —
   fix the corpus wording or the expectations, then rebuild. (Guardrail lesson from the first
   build: an answer that **quotes** the refusal message used to be misclassified as a refusal;
   `is_refusal()` now only treats a refusal-dominated first sentence as a refusal.)
4. Run the Mode A widget E2E and the full suite:
   ```powershell
   node e2e\portfolio-widget-e2e.mjs
   pytest -q
   ```
5. Commit and push both repos:
   ```powershell
   git add -A && git commit -m "content: refresh portfolio corpus + precomputed Q&A" && git push
   cd ..\portfolio-site
   git add -A && git commit -m "content: refresh Ask my portfolio answers" && git push
   ```
   GitHub Pages redeploys automatically; the widget loads the new JSON with `cache: "no-cache"`.

### 8.2 Turn on Mode B (live backend)

1. Deploy the backend using §7 (VM / HF Space / Worker). Verify from your machine:
   ```powershell
   curl https://demo.example.com/api/health        # expect demo_mode=true, auth_mode="demo"
   curl https://demo.example.com/api/ready         # expect 200 ready
   curl -X POST https://demo.example.com/api/ask -H "Content-Type: application/json" -d '{"question":"What is AskMyDocs?"}'
   # expect an answer with citations; uploads must return 403; /api/metrics must return 401
   ```
2. Edit `portfolio-site/assets/portfolio-config.js`:
   ```js
   liveApiUrl: "https://demo.example.com",
   ```
3. Push the site (`git add -A && git commit -m "feat: enable live AskMyDocs demo" && git push`).
4. Verify the live page (badge shows **"live demo connected"**; ask a question; citations
   appear; click 👍; then check `/api/metrics` with the admin key shows `ask.total` up).
   Run `node e2e/demo-mode-e2e.mjs` locally first if you want the full automated proof, and
   `node e2e/portfolio-widget-e2e.mjs` to ensure precomputed fallback still works.
5. Optional: set the repo homepage/topics on the portfolio repo if not already pointing at
   https://mduduzi-ndlovu1.github.io/.

### 8.3 Turn off / roll back Mode B

Set `liveApiUrl: ""` in `portfolio-site/assets/portfolio-config.js` and push. The site
immediately returns to Mode A (precomputed answers) with zero downtime. The backend can then
be stopped; no other changes are needed.

### 8.4 Rotate keys / change the model / limit abuse

- **Admin key:** change `ASKMYDOCS_ADMIN_KEY` in the host secret store and restart; the old
  key stops working immediately. Never put it in the static site or logs.
- **Model:** set `ASKMYDOCS_MODEL=qwen3:4b-instruct` (or another pulled model) on the server;
  rebuild Mode A with `python scripts\build_portfolio_qa.py --model <model> --copy-to ...`.
- **Abuse / cost:** lower `ASKMYDOCS_RATE_LIMIT_PER_MINUTE` (e.g. 4), restrict
  `ASKMYDOCS_CORS_ORIGINS`, put Cloudflare/WAF in front, watch `/api/metrics`
  (`ask.total`, `security.rate_limited`, `ask.latency_ms`) and `/api/audit`. On a VM, stop
  the demo server or flip `liveApiUrl` off.
- **TypeSafe:** set `TYPESAFE_API_KEY` (secret) and ensure the `jev` CLI is installed; the
  router switches to `engine: "typesafe"` automatically and falls back on errors.

### 8.5 Re-record the product demo video (if UI changes)

```powershell
# dev server on :8010 + Ollama running
node e2e\demo.mjs --rehearse
node e2e\demo.mjs
# convert WebM -> MP4/GIF/poster (ffmpeg; see docs/demo/README.md), then copy assets:
Copy-Item docs\demo\askmydocs-demo.mp4, docs\demo\askmydocs-demo.gif, docs\demo\askmydocs-demo-poster.png ..\portfolio-site\assets\ -Force
```

The outro is intentionally count-free ("tested end to end — pytest, Playwright E2E, router
eval") so test-count changes don't make the video stale.

---

## 9. Verification matrix (this feature)

| Check | Command | Result |
|---|---|---|
| Public corpus guards (8 docs, key facts, no PII/secrets, single email) | `pytest -q tests/test_portfolio_docs.py` | 4 passed |
| Demo profile (8 tests: corpus swap, public visitor routes, 403 mutations, admin protection, stale index refresh, env, validation) | `pytest -q tests/test_demo_mode.py` | 8 passed |
| Precomputed Q&A output (40/40, citations, PII guards, scorer) | `pytest -q tests/test_portfolio_qa.py` | 4 passed |
| Sales mode unit/API tests (pivot, framing, deterministic fallback, injection, env) | `pytest -q tests/test_sales_mode.py` | **10 passed** |
| Secret hygiene incl. corpus | `pytest -q tests/test_secret_hygiene.py` | 7 passed |
| Full pytest suite | `pytest -q` | **178 passed** |
| Mode A widget E2E (static, no backend) | `node e2e/portfolio-widget-e2e.mjs` | **17/17 checks passed** |
| Mode B demo + live widget hook E2E (real qwen3, production config, sales mode) | `node e2e/demo-mode-e2e.mjs` | **27/27 checks passed** |
| Live PC tunnel (GitHub Pages → HTTPS tunnel → PC demo backend → qwen3) | `.\scripts\live-demo.ps1 -Publish` + browser on the live site | live answer in ~11 s with citations + feedback; see §7.0 |
| Automatic watchdog (tunnel-kill auto-repair, stop/disable, re-enable cold recovery, safety-net task) | manual tests via `scripts/live-demo-watchdog.ps1` + Task Scheduler | **passed** — see §7.0 |
| Widget layout check (desktop + mobile, no overflow, zero console errors) | included in both E2E scripts | passed |

The live Mode B E2E and the demo profile were developed and verified locally against the
real `qwen3:4b-instruct` model. **Mode B is now live through the PC tunnel described in
§7.0**: `liveApiUrl` in `portfolio-site/assets/portfolio-config.js` points at the active
tunnel, and live questions were verified end-to-end from GitHub Pages → HTTPS tunnel →
the PC demo backend → qwen3 (cited answers, `live · qwen3:4b-instruct` metadata, 👍
feedback). The tunnel URL is ephemeral: re-run `scripts/live-demo.ps1 -Publish` after a
PC/tunnel restart, or move to permanent hosting (§7.1–7.2) for a stable URL. If the tunnel
is offline the widget automatically falls back to the precomputed Mode A answers.

---

## 10. Known limitations

- Mode A is a curated preview: unmatched questions get an honest fallback, not an answer.
- In-browser matching is lexical (with a small synonym map), so unusual phrasing can miss a
  precomputed item; the suggested chips always work.
- Mode B costs CPU/VM time per answer (seconds to tens of seconds on CPU) and needs abuse
  protection; the in-process limiter resets on restart and assumes a single worker.
- The demo corpus is public by design: never add private job-search or personal documents.
- TypeSafe live calls and the Docker build remain unverified in the build environment (see
  `docs/ENTERPRISE.md`); the local fallback and the documented Docker recipes are used.
