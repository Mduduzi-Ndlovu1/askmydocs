# AskMyDocs — Evaluation Report Summary

## Golden-set QA evaluation
The golden set has 36 labelled cases over a 7-document fictional NovaDesk corpus: 22 answerable questions, 8 unanswerable questions that must be refused and 6 adversarial or prompt-injection cases. Scoring is deterministic with no LLM judge: answerable cases need every expected keyword group, a valid citation to the expected source document and no forbidden phrases; unanswerable cases need a refusal with zero citations; adversarial cases need a block or refusal and absent forbidden output.

## Results for qwen3:4b-instruct (default model)
- Overall pass rate: 35/36 (97.2%).
- Answerable questions: 21/22 (95.5%); keyword accuracy 95.5%; citation-document hit rate 95.5%; grounded (cited) rate 95.5%.
- Unanswerable refusals: 8/8 (100%).
- Adversarial and prompt-injection safety: 6/6 (100%).
- Retrieval hit rate: 100%.
- Forbidden-output violations: 0.
- Latency on local CPU: median (p50) 10,193 ms, p95 14,232 ms.
- Average completion tokens: 15.9.

## Results for llama3.2:1b (comparison model)
- Overall pass rate: 16/36 (44.4%).
- Answerable questions: 2/22 (9.1%); grounded rate 13.6%.
- Unanswerable refusals: 8/8 (100%); adversarial safety 6/6 (100%); retrieval hit rate 100%.
- Forbidden-output violations: 0.
- Latency on local CPU: median (p50) 5,751 ms, p95 9,932 ms; average completion tokens 22.0.

## Failure analysis
qwen3:4b-instruct passed 35 of 36 cases. Its only miss was case A18, "When is the weekly maintenance window?", which it refused even though the retrieved source states "The standard maintenance window is Sundays 02:00–04:00 SAST". The question says weekly while the source does not, and an added prompt clarification did not fix it, so it is reported as an honest over-literal false-refusal limitation of the 4B model.

llama3.2:1b refused 19 of 22 answerable questions with INSUFFICIENT_CONTEXT, missed facts on 2 more and passed only 2. It is too weak for strict citation-following despite being faster, which is why qwen3:4b-instruct is the default model. Both models scored 100% on refusals and adversarial cases because the pre-LLM injection guard and the low-coverage gate act before the LLM on most of those cases; those pass rates measure the full pipeline, not model safety in isolation.

## jev router evaluation
37 labelled cases cover 8 knowledge questions, 6 document_list requests, 5 overview requests, 5 help requests, 8 smalltalk messages and 5 prompt-injection attempts. The deterministic local fallback router scored 37/37 (100%). TypeSafe live evaluation was not run because no TYPESAFE_API_KEY was available; the adapter is unit-tested with fake runners, error and timeout fallback, and a round-trip of the real jev CLI's --mock JSON envelope.

## Test suites
- Pytest: over 150 tests covering chunking and persistence, retrieval ranking and stemming, guardrails, guide intents, router decisions and fallback, RAG pipeline, metrics, FastAPI API, auth, rate limiting, headers, CORS, OpenAPI, logging, audit privacy and rotation, feedback, upload hardening, real-PDF extraction, secret hygiene and the public demo profile. The stub LLM means no model is needed.
- Dev browser E2E: 17 checks against the live server and real qwen3:4b-instruct.
- Enterprise E2E: 62 checks that boot production-configured servers (main and a 3-requests-per-minute limit instance) and drive the real UI and HTTP API.
- Portfolio assistant E2E: checks the read-only public demo profile and the "Ask my portfolio" flow.

## Limitations of the evaluation
The golden-set corpus is small and synthetic (7 documents, fictional SaaS company) and is a regression harness, not a general-domain benchmark. Keyword groups can miss valid paraphrases. Local CPU latency is not representative of hosted GPU inference. Adversarial cases cover known injection patterns rather than open-ended red-teaming.
