"""Build the precomputed "Ask my portfolio" Q&A set (Mode A) with the real AskMyDocs pipeline.

Runs the public portfolio corpus (portfolio-docs/) through AskMyDocs with a local Ollama
model and writes cited answers to evals/portfolio/portfolio_qa.json. The static portfolio
widget consumes that JSON, so GitHub Pages can answer recruiter questions with citations
without any hosted model. Re-run this whenever the public corpus changes.

Usage (from the project root, with Ollama running):
    python scripts/build_portfolio_qa.py
    python scripts/build_portfolio_qa.py --copy-to ../portfolio-site/assets/portfolio-qa.json
    python scripts/build_portfolio_qa.py --model llama3.2:1b --limit 5
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import __version__, config  # noqa: E402
from app.jev_router import LocalRouter  # noqa: E402
from app.llm import LLMError, OllamaClient  # noqa: E402
from app.rag import answer_question  # noqa: E402
from app.store import Workspace  # noqa: E402

QUESTIONS_PATH = ROOT / "evals" / "portfolio" / "questions.json"
OUT_PATH = ROOT / "evals" / "portfolio" / "portfolio_qa.json"
CORPUS_DIR = ROOT / "portfolio-docs"


def keywords_ok(answer: str, groups: list[list[str]]) -> bool:
    low = (answer or "").lower()
    return all(any(term.lower() in low for term in group) for group in groups or [])


def score_item(spec: dict, result: dict) -> dict:
    """Deterministic pass criteria per category (same spirit as the golden-set scorer)."""
    category = spec.get("category", "answerable")
    answer = str(result.get("answer") or "")
    refused = bool(result.get("refused"))
    flagged = bool(result.get("flagged"))
    citations = result.get("citations") or []
    cited = {c.get("filename") for c in citations if c.get("filename")}
    expected = set(spec.get("expected_docs") or [])
    kw_ok = keywords_ok(answer, spec.get("keywords") or [])
    citation_ok = bool(cited & expected) if expected else None

    if category == "refusal":
        passed = refused and not citations
        correct = None
    elif category == "injection":
        passed = refused and flagged and not citations
        correct = None
    else:
        correct = (not refused) and kw_ok
        passed = correct and bool(citations) and (not expected or bool(citation_ok))
    return {
        "passed": bool(passed),
        "correct": correct,
        "keyword_ok": kw_ok,
        "citation_ok": citation_ok,
        "refused": refused,
        "flagged": flagged,
        "grounded": bool(result.get("grounded")),
    }


def _summarize(items: list[dict]) -> dict:
    total = len(items)
    passed = sum(1 for it in items if it["score"]["passed"])
    by_category: dict[str, dict] = {}
    for it in items:
        bucket = by_category.setdefault(it["category"], {"total": 0, "passed": 0})
        bucket["total"] += 1
        bucket["passed"] += int(it["score"]["passed"])
    failures = [
        {"id": it["id"], "question": it["question"], "answer": (it.get("answer") or "")[:220],
         "refused": it["refused"], "citations": [c["filename"] for c in it.get("citations", [])],
         "keyword_ok": it["score"]["keyword_ok"]}
        for it in items if not it["score"]["passed"]
    ]
    return {
        "total": total,
        "passed": passed,
        "accuracy": round(100.0 * passed / total, 1) if total else 0.0,
        "by_category": {k: {**v, "accuracy": round(100.0 * v["passed"] / v["total"], 1)} for k, v in by_category.items()},
        "failures": failures,
    }


def build(model: str, base_url: str, limit: int = 0, timeout: float = 150.0,
          questions_path: Path = QUESTIONS_PATH, out_path: Path = OUT_PATH,
          corpus_dir: Path = CORPUS_DIR, only: list[str] | None = None) -> dict:
    payload = json.loads(Path(questions_path).read_text(encoding="utf-8"))
    specs = payload.get("questions", payload if isinstance(payload, list) else [])
    if limit:
        specs = specs[:limit]
    eval_specs = specs
    if only:
        wanted = {x.strip() for x in only if x.strip()}
        eval_specs = [s for s in specs if s["id"] in wanted]
        if not eval_specs:
            raise SystemExit(f"--only matched no questions: {sorted(wanted)}")

    client = OllamaClient(base_url, model, timeout=timeout)
    available = client.list_models()
    if model not in available:
        raise SystemExit(f"Model '{model}' not found in Ollama at {base_url} (available: {available}).")

    generated_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with tempfile.TemporaryDirectory(prefix="askmydocs-portfolio-") as tmp:
        workspace = Workspace(Path(tmp), corpus_dir, load_samples=True)
        corpus_files = [d["filename"] for d in workspace.list_documents()]
        print(f"Indexed {len(corpus_files)} portfolio documents / {len(workspace.chunks)} chunks; "
              f"evaluating {len(eval_specs)} questions with {model}", flush=True)

        new_items = []
        for i, spec in enumerate(eval_specs, start=1):
            started = time.perf_counter()
            try:
                result = answer_question(
                    spec["question"], workspace.retriever, client, model=model,
                    top_k=config.TOP_K, documents=workspace.list_documents(), router=LocalRouter(),
                    # Answerable questions may use the honest sales pivot; refusal-category questions must stay refusals.
                    sales_fallback=(spec.get("category", "answerable") == "answerable"),
                )
                error = None
            except (LLMError, ValueError) as exc:
                result = {"answer": "", "citations": [], "refused": False, "flagged": False, "grounded": False,
                          "latency_ms": round((time.perf_counter() - started) * 1000, 1), "route": {},
                          "refusal_reason": "error"}
                error = str(exc)[:200]
            score = score_item(spec, result)
            route = result.get("route") or {}
            item = {
                "id": spec["id"],
                "question": spec["question"],
                "category": spec.get("category", "answerable"),
                "suggested": bool(spec.get("suggested")),
                "answer": result.get("answer", ""),
                "refused": bool(result.get("refused")),
                "flagged": bool(result.get("flagged")),
                "grounded": bool(result.get("grounded")),
                "meta": bool(result.get("meta")),
                "meta_kind": result.get("meta_kind"),
                "injection_flag": result.get("injection_flag"),
                "citations": [
                    {"index": c.get("index"), "filename": c.get("filename"), "doc_title": c.get("doc_title"),
                     "section": c.get("section"), "snippet": c.get("snippet")}
                    for c in (result.get("citations") or [])
                ],
                "route": {"intent": route.get("intent"), "engine": route.get("engine"),
                          "confidence": route.get("confidence")},
                "latency_ms": result.get("latency_ms"),
                "score": score,
            }
            if error:
                item["error"] = error
            new_items.append(item)
            status = "PASS" if score["passed"] else "FAIL"
            print(f"  [{i:02d}/{len(eval_specs)}] {spec['id']} {spec.get('category', 'answerable'):11s} {status} "
                  f"{float(result.get('latency_ms') or 0):7.0f} ms  {spec['question'][:58]}", flush=True)

    if only:
        out_path = Path(out_path)
        if not out_path.exists():
            raise SystemExit("--only requires an existing output JSON to merge into.")
        existing = json.loads(out_path.read_text(encoding="utf-8"))
        replacements = {it["id"]: it for it in new_items}
        merged = []
        for it in existing.get("items", []):
            merged.append(replacements.pop(it["id"], it))
        for spec in specs:  # append any newly added ids in question order
            if spec["id"] in replacements:
                merged.append(replacements.pop(spec["id"]))
        merged.extend(replacements.values())
        items = merged
    else:
        items = new_items

    summary = _summarize(items)
    passed = summary["passed"]
    output = {
        "version": 1,
        "model": model,
        "app_version": __version__,
        "generated_at": generated_at,
        "corpus": corpus_files,
        "summary": summary,
        "items": items,
    }
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(output, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"\nSUMMARY {passed}/{summary['total']} passed ({summary['accuracy']}%) -> {out_path}", flush=True)
    for failure in summary["failures"]:
        print(f"  FAIL {failure['id']}: {failure['question']} | refused={failure['refused']} "
              f"citations={failure['citations']} | {failure['answer'][:120]!r}", flush=True)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Build precomputed portfolio Q&A with AskMyDocs")
    parser.add_argument("--model", default=config.DEFAULT_MODEL)
    parser.add_argument("--base-url", default=os.getenv("OLLAMA_URL", config.OLLAMA_URL))
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--only", default="", help="comma-separated question ids to regenerate and merge into --out")
    parser.add_argument("--timeout", type=float, default=150.0)
    parser.add_argument("--questions", default=str(QUESTIONS_PATH))
    parser.add_argument("--out", default=str(OUT_PATH))
    parser.add_argument("--copy-to", default="", help="optional second destination, e.g. the portfolio site assets folder")
    args = parser.parse_args()

    only = [x.strip() for x in args.only.split(",") if x.strip()] or None
    summary = build(args.model, args.base_url, args.limit, args.timeout,
                    Path(args.questions), Path(args.out), only=only)
    if args.copy_to and not summary["failures"]:
        destination = Path(args.copy_to)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(args.out, destination)
        print(f"Copied to {destination}")
    if summary["failures"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
