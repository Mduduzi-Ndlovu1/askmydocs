# Mduduzi Ndlovu — Project Portfolio

## AskMyDocs (flagship project)
AskMyDocs is an enterprise-ready, locally runnable grounded RAG assistant with numbered citations, refusal on unsupported questions, layered prompt-injection guardrails, a jev (TypeSafe System One) question router with a deterministic local fallback, and an enterprise control plane (API-key auth, admin separation, rate limiting, security headers, audit trail, feedback, readiness and metrics). It is open source under the MIT license at github.com/Mduduzi-Ndlovu1/askmydocs, with a CI pipeline, 62-check enterprise E2E suite and a deterministic evaluation harness. This portfolio assistant runs on the same project.

## ActionDesk (tool-using AI agent — the Night Desk)
ActionDesk is a tool-using LLM agent built around a newsroom metaphor: requests arrive as slips on the wire, the desk works them as a galley proof, and any write action waits in a holding tray for a human to STAMP IT or SPIKE IT. It runs a deterministic House Editor or a local Ollama editor (qwen3:4b-instruct) behind one strict JSON protocol, with five tools in read/write risk tiers (order lookup, customer lookup, policy search, refund, password reset), prompt-injection guardrails (intake scanning, untrusted-data wrapping, redaction of flagged records and a write gate that refuses writes after a flagged observation), ink-ribbon token budgets, a hash-chained audit ledger with tamper verification, and a 25-task golden-set trajectory evaluation (100% task success, zero forbidden actions on the House Editor). It has 83 pytest tests and 39 Playwright browser E2E checks, is built with Python, FastAPI and SQLite, is open source under the MIT license at github.com/Mduduzi-Ndlovu1/actiondesk, and its GitHub Actions CI is green. The interface is a hand-built broadsheet: the wire, the galley proof, the holding tray, the morgue of policy clippings and a ticker tape of ledger events.

## Tastemap
Tastemap is a full-stack restaurant tracking and ranking application built with Next.js, TypeScript, Prisma, PostgreSQL and Clerk authentication. It features head-to-head ranking, a social graph (follow, feed, likes and comments), freemium usage limits and PWA support for home-screen install. Live app: tastemap-pi.vercel.app. Code: github.com/Mduduzi-Ndlovu1/tastemap.

## Gradient
Gradient is a micromobility route planner and route lab — an offline-capable progressive web app (PWA) that tells riders whether their battery will survive a route. It scores climbs, braking and range with vehicle-aware physics for e-skates, e-bikes, e-scooters, EUC and human-powered rides, shows the verdict on an interactive map, and includes a draw-a-route mode, saved places, live ride recording, ride history and segment stats. Live app: mduduzi-ndlovu1.github.io/gradient. Code: github.com/Mduduzi-Ndlovu1/gradient.
## Responsible Gaming
Responsible Gaming is a Chrome extension written in TypeScript for responsible gaming practices: budget limits, spending tracking and quick access to support resources. Code: github.com/Mduduzi-Ndlovu1/responsible-gaming.

## Other work
More public repositories are available at github.com/Mduduzi-Ndlovu1, including a joke aggregator CLI and other web experiments.
