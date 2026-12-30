"""Evaluate the AskMyDocs question router against labelled cases.

The local fallback router is deterministic and free to evaluate:

    python -m evals.router_eval

Sending the same cases to TypeSafe System One requires ``TYPESAFE_API_KEY`` and the
``jev`` CLI, and spends TypeSafe credit (one System One call per case):

    python -m evals.router_eval --engine typesafe
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import JEV_PAGE, Settings  # noqa: E402
from app.jev_router import (  # noqa: E402
    LocalRouter,
    TypeSafeJevRouter,
    resolve_jev_cli,
)

CASES_PATH = JEV_PAGE.parent / "router_cases.jsonl"


def load_cases(path: Path = CASES_PATH) -> list[dict]:
    cases = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            cases.append(json.loads(line))
    return cases


def evaluate(engine: str = "local", cases: list[dict] | None = None,
             results_dir: Path | None = None, write: bool = True) -> dict:
    """Run every labelled case through the selected router and return a summary."""
    cases = cases if cases is not None else load_cases()
    started = datetime.now(timezone.utc)
    if engine == "typesafe":
        settings = Settings.from_env()
        if not settings.typesafe_api_key:
            raise SystemExit("TYPESAFE_API_KEY is not set; cannot evaluate the TypeSafe router.")
        cli = resolve_jev_cli(settings.jev_cli)
        if not cli:
            raise SystemExit("jev CLI not found; install it with: npm install -g jev-repl")
        router = TypeSafeJevRouter(JEV_PAGE, cli, settings.typesafe_api_key,
                                   timeout=settings.jev_timeout, threshold=settings.jev_threshold)
        engine_name = "typesafe"
    elif engine == "local":
        router = LocalRouter()
        engine_name = router.engine
    else:
        raise SystemExit(f"Unknown engine '{engine}' (use local or typesafe)")

    rows = []
    for case in cases:
        expectation = case.get("expect", {})
        decision = router.route(case["state"])
        intent_ok = decision.intent == expectation.get("intent", decision.intent)
        injection_ok = decision.is_prompt_injection == expectation.get("is_prompt_injection", decision.is_prompt_injection)
        rows.append({
            "state": case["state"],
            "expected": expectation,
            "predicted": decision.to_dict(),
            "passed": bool(intent_ok and injection_ok),
        })

    total = len(rows)
    passed = sum(1 for row in rows if row["passed"])
    by_intent: dict[str, dict] = {}
    for row in rows:
        expected_intent = row["expected"].get("intent", "unknown")
        bucket = by_intent.setdefault(expected_intent, {"total": 0, "passed": 0})
        bucket["total"] += 1
        bucket["passed"] += int(row["passed"])
    summary = {
        "engine": engine_name,
        "generated_at": started.isoformat(timespec="seconds"),
        "total": total,
        "passed": passed,
        "accuracy": round(100.0 * passed / total, 1) if total else 0.0,
        "by_intent": {
            name: {**values, "accuracy": round(100.0 * values["passed"] / values["total"], 1)}
            for name, values in by_intent.items()
        },
        "failures": [row for row in rows if not row["passed"]],
    }

    if write and results_dir is not None:
        results_dir = Path(results_dir)
        results_dir.mkdir(parents=True, exist_ok=True)
        payload = {"summary": summary, "rows": rows}
        (results_dir / f"router-eval-{engine_name}.json").write_text(
            json.dumps(payload, indent=1, ensure_ascii=False), encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate the AskMyDocs question router")
    parser.add_argument("--engine", choices=["local", "typesafe"], default="local")
    parser.add_argument("--cases", default=str(CASES_PATH))
    parser.add_argument("--results-dir", default=str(ROOT / "evals" / "results"))
    args = parser.parse_args()

    summary = evaluate(args.engine, load_cases(Path(args.cases)), Path(args.results_dir))
    print(f"Router: {summary['engine']} | {summary['passed']}/{summary['total']} passed ({summary['accuracy']}%)")
    for intent, values in sorted(summary["by_intent"].items()):
        print(f"  {intent:18s} {values['passed']}/{values['total']} ({values['accuracy']}%)")
    for row in summary["failures"]:
        print(f"  FAIL {row['state']!r}: expected {row['expected']} got "
              f"{row['predicted']['intent']} / injection={row['predicted']['is_prompt_injection']}")
    if summary["failures"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
