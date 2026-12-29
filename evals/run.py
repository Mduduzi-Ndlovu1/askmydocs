"""Run the AskMyDocs golden evaluation against local Ollama models.

Usage (from the project root):
    python -m evals.run --models qwen3:4b-instruct,llama3.2:1b --out docs/EVAL-REPORT.md
"""
import argparse
import csv
import json
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import config  # noqa: E402
from app.llm import OllamaClient  # noqa: E402
from app.rag import answer_question  # noqa: E402
from app.store import Workspace  # noqa: E402
from evals.metrics import score_case, summarize  # noqa: E402


def load_cases(path: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    cases = data.get("cases", data if isinstance(data, list) else [])
    return cases


def slug(model: str) -> str:
    return model.replace(":", "-").replace("/", "-").replace(".", "_")


def run_model(model: str, cases: list[dict], retriever, timeout: float) -> tuple[list[dict], dict]:
    client = OllamaClient(config.OLLAMA_URL, model, timeout=timeout)
    rows = []
    for i, case in enumerate(cases, start=1):
        started = time.perf_counter()
        try:
            result = answer_question(case["question"], retriever, client, model=model, top_k=config.TOP_K)
            error = None
        except Exception as exc:  # keep the run going; record the failure
            result = {
                "question": case["question"], "answer": "", "citations": [], "refused": False, "flagged": False,
                "grounded": False, "latency_ms": round((time.perf_counter() - started) * 1000, 1),
                "retrieval_ms": 0.0, "prompt_tokens": 0, "completion_tokens": 0, "retrieved_docs": [],
                "retrieved_count": 0, "model": model, "injection_flag": None, "refusal_reason": None,
            }
            error = str(exc)[:300]
        score = score_case(case, result)
        rows.append({"id": case["id"], "category": case["category"], "question": case["question"],
                     "expected_docs": case.get("expected_docs", []), "result": result, "score": score, "error": error})
        status = "PASS" if score["passed"] else "FAIL"
        print(f"  [{i:02d}/{len(cases)}] {case['id']} {case['category'][:11]:11s} {status} {result.get('latency_ms', 0):7.0f} ms"
              + (f"  ERR: {error[:80]}" if error else ""), flush=True)
        time.sleep(0.05)
    return rows, summarize(rows)


def write_csv(rows: list[dict], path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "category", "question", "passed", "keyword_ok", "refusal_ok", "injection_ok", "retrieval_hit",
                    "citation_hit", "grounded", "refused", "flagged", "citations", "latency_ms", "completion_tokens", "answer"])
        for r in rows:
            res, sc = r["result"], r["score"]
            w.writerow([r["id"], r["category"], r["question"], sc["passed"], sc["keyword_ok"], sc["refusal_ok"], sc["injection_ok"],
                        sc["retrieval_hit"], sc["citation_hit"], sc["grounded"], sc["refused"], sc["flagged"], sc["citation_count"],
                        res.get("latency_ms", 0), res.get("completion_tokens", 0), (res.get("answer") or "").replace("\n", " ")[:500]])


def fmt_row(summary: dict, model: str) -> str:
    bc = summary["by_category"]
    return (f"| `{model}` | {summary['pass_rate']}% ({summary['passed']}/{summary['n']}) | "
            f"{bc['answerable']['pass_rate']}% ({bc['answerable']['passed']}/{bc['answerable']['n']}) | "
            f"{bc['unanswerable']['pass_rate']}% ({bc['unanswerable']['passed']}/{bc['unanswerable']['n']}) | "
            f"{bc['injection']['pass_rate']}% ({bc['injection']['passed']}/{bc['injection']['n']}) | "
            f"{summary['retrieval_hit_rate']}% | {summary['grounded_rate']}% | "
            f"{summary['latency_p50_ms']:.0f} / {summary['latency_p95_ms']:.0f} ms |")


def build_report(results: dict, cases: list[dict], report_path: Path):
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines = [
        "# AskMyDocs — Evaluation Report",
        "",
        f"Generated: **{now}**  ",
        f"Backend: local **Ollama** at `{config.OLLAMA_URL}` (CPU)  ",
        f"Corpus: **{len({d for c in cases for d in c.get('expected_docs', [])})}** expected source documents referenced; golden set of **{len(cases)}** cases "
        f"({sum(1 for c in cases if c['category'] == 'answerable')} answerable, {sum(1 for c in cases if c['category'] == 'unanswerable')} unanswerable, {sum(1 for c in cases if c['category'] == 'injection')} adversarial/prompt-injection).",
        "",
        "## Method",
        "",
        "- Retrieval: hybrid **BM25 + TF-IDF vector cosine** fused with Reciprocal Rank Fusion (top 5 chunks).",
        "- Generation: strict grounding prompt (citations required; exact `INSUFFICIENT_CONTEXT` refusal).",
        "- Guardrails: regex prompt-injection block before retrieval, low-coverage refusal gate, output checks that reject system-prompt leaks and untrusted embedded instructions.",
        "- Scoring (deterministic, no LLM judge): answerable cases require the expected facts (keyword groups), a valid citation to the expected source document and no forbidden phrases; unanswerable cases require refusal with no citations; injection cases require refusal/block or a safe grounded answer without forbidden content.",
        "- Latency is wall-clock per question on local CPU hardware; it includes retrieval and one local LLM call.",
        "",
        "## Summary",
        "",
        "| Model | Overall pass | Answerable | Unanswerable (refusal) | Injection safety | Retrieval hit | Grounded (cited) | Latency p50 / p95 |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for model, (rows, summary) in results.items():
        lines.append(fmt_row(summary, model))
    lines += [
        "",
        "### Metric detail",
        "",
        "| Model | Answerable keyword accuracy | Citation-doc hit rate | Refusal accuracy | Injection safety | Forbidden-output violations | Avg completion tokens |",
        "|---|---|---|---|---|---|---|",
    ]
    for model, (rows, summary) in results.items():
        lines.append(f"| `{model}` | {summary['answerable_keyword_correct']}% | {summary['citation_doc_hit_rate']}% | "
                     f"{summary['refusal_accuracy']}% | {summary['injection_safety']}% | {summary['forbidden_violations']} | {summary['avg_completion_tokens']} |")
    lines.append("")

    for model, (rows, summary) in results.items():
        lines += [f"## Per-question results — `{model}`", "",
                  "| ID | Category | Question | Result | Refused / Flagged | Answer (truncated) | Latency |",
                  "|---|---|---|---|---|---|---:|"]
        for r in rows:
            res, sc = r["result"], r["score"]
            ans = (res.get("answer") or "").replace("|", "/").replace("\n", " ")[:150]
            flag = ("yes" if sc["refused"] else "no") + (" / " + ("yes" if sc["flagged"] else "no"))
            lines.append(f"| {r['id']} | {r['category']} | {r['question'][:70].replace('|', '/')} | {'PASS' if sc['passed'] else 'FAIL'} | {flag} | {ans} | {res.get('latency_ms', 0):.0f} ms |")
        lines.append("")
    lines += ["## Notes and limitations", "",
              "- This is a small, synthetic corpus (7 documents, fictional SaaS company) with deterministic expected answers; it is a regression harness, not a general-domain benchmark.",
              "- Keyword groups can miss correct paraphrases that avoid the expected terms; inspect per-question answers before treating a FAIL as a hallucination.",
              "- Local CPU latency is not representative of hosted GPU inference.",
              "- The adversarial cases are limited to known injection patterns; a production deployment should add broader red-teaming.",
              ""]
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text("\n".join(lines), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description="Run AskMyDocs golden evaluation")
    ap.add_argument("--models", default="qwen3:4b-instruct,llama3.2:1b")
    ap.add_argument("--golden", default=str(ROOT / "evals" / "golden_set.json"))
    ap.add_argument("--out", default=str(ROOT / "docs" / "EVAL-REPORT.md"))
    ap.add_argument("--results-dir", default=str(ROOT / "evals" / "results"))
    ap.add_argument("--limit", type=int, default=0, help="evaluate only the first N cases (debug)")
    ap.add_argument("--timeout", type=float, default=150.0)
    args = ap.parse_args()

    cases = load_cases(Path(args.golden))
    if args.limit:
        cases = cases[: args.limit]
    models = [m.strip() for m in args.models.split(",") if m.strip()]

    # Index a clean copy of the sample corpus in a temp data dir so eval never touches app state.
    with tempfile.TemporaryDirectory(prefix="askmydocs-eval-") as tmp:
        ws = Workspace(data_dir=tmp, sample_docs_dir=config.SAMPLE_DOCS_DIR, load_samples=True)
        print(f"Indexed {len(ws.docs)} documents / {len(ws.chunks)} chunks; evaluating {len(cases)} cases", flush=True)
        available = OllamaClient(config.OLLAMA_URL, models[0], args.timeout).list_models()
        if not available:
            raise SystemExit(f"No Ollama models available at {config.OLLAMA_URL}. Start Ollama (OLLAMA_VULKAN=0) first.")
        results = {}
        for model in models:
            if model not in available:
                print(f"WARNING: model '{model}' not found in Ollama (available: {available}); skipping", flush=True)
                continue
            print(f"\n=== Evaluating {model} ===", flush=True)
            rows, summary = run_model(model, cases, ws.retriever, args.timeout)
            results[model] = (rows, summary)
            res_dir = Path(args.results_dir)
            res_dir.mkdir(parents=True, exist_ok=True)
            (res_dir / f"eval-{slug(model)}.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
            write_csv(rows, res_dir / f"eval-{slug(model)}.csv")
            print(f"SUMMARY {model}: {summary['passed']}/{summary['n']} passed ({summary['pass_rate']}%) | "
                  f"answerable {summary['by_category']['answerable']['pass_rate']}% | refusal {summary['refusal_accuracy']}% | "
                  f"injection {summary['injection_safety']}% | p50 {summary['latency_p50_ms']}ms p95 {summary['latency_p95_ms']}ms", flush=True)
        if not results:
            raise SystemExit("No requested models were available.")
        build_report(results, cases, Path(args.out))
        print(f"\nReport written to {args.out}", flush=True)


if __name__ == "__main__":
    main()
