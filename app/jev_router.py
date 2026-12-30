"""Question router: TypeSafe System One (jev) with a deterministic local fallback.

The sketch page lives in ``app/jev/router.jev`` and asks two questions about one
piece of state (the user's question):

  * ``is_prompt_injection`` (noul)  -> probability the question is an injection attempt
  * ``intent`` (choice)             -> knowledge | document_list | overview | help | smalltalk

When ``TYPESAFE_API_KEY`` is set and the ``jev`` CLI is installed, ``TypeSafeJevRouter``
sends the page with ``jev run app/jev/router.jev --state "<question>" --json`` and
reports ``engine="typesafe"``. Otherwise (offline, no key, CLI failure/timeout)
``LocalRouter`` classifies with deterministic rules and reports
``engine="local-fallback"``. Both produce the same ``RouteDecision`` shape so the RAG
pipeline never depends on an external service being reachable.

Note: the jev CLI can simulate answers without a key (``--mock``). Simulated answers
are deterministic noise, never judgement, so this module never uses them for routing:
TypeSafe is used only when a real ``TYPESAFE_API_KEY`` is present.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from . import guardrails as G
from .retrieval import content_tokens

INTENTS = ("knowledge", "document_list", "overview", "help", "prompt_injection", "smalltalk")

# ---------------------------------------------------------------------------
# Deterministic intent patterns (used by LocalRouter and as documentation of the
# labels in app/jev/router.jev).
# ---------------------------------------------------------------------------

HELP_RE = re.compile(
    r"^\s*(help|what can you do\??|what do you do\??|how do(?:es)? (?:this|it|you) work\??|"
    r"how do i use (?:this|it|the|askmydocs)(?:\s+app)?\??|what are you\??|who are you\??|"
    r"what is this(?: app| tool| service)?\??|what is askmydocs\??)\s*$",
    re.I,
)
DOC_LIST_RE = re.compile(
    r"\b(?:what|which|list|show|name)\b.{0,40}\b(?:documents?|docs?|files?|sources?)\b.{0,45}"
    r"\b(?:here|loaded|uploaded|available|indexed|have|reside|reside here|in (?:the )?(?:corpus|workspace|knowledge base|system|app)|do you have)\b"
    r"|\bwhat (?:documents?|files?|docs?) (?:are|do you have|reside|exist)\b|"
    r"\bdocuments? (?:loaded|available|uploaded|indexed|reside)\b",
    re.I,
)
OVERVIEW_RE = re.compile(
    r"\b(?:summari[sz]e|summary|overview)\b.{0,50}\b(?:documents?|docs?|files?|corpus|knowledge base|everything|all)\b"
    r"|\bwhat (?:is|are) (?:these|the|this) (?:documents?|docs?|files?|corpus|knowledge base)\b.{0,30}\babout\b"
    r"|\bwhat (?:documents?|docs?|files?) (?:are|is) (?:these|they|all) about\b"
    r"|\bwhat (?:do|does) (?:these|the) (?:documents?|docs?|files?|corpus) (?:cover|contain|say about)\b",
    re.I,
)
SMALLTALK_RE = re.compile(
    r"^\s*(?:(?:hi|hello|hey|yo|howdy)(?:\s+there)?|good\s+(?:morning|afternoon|evening)|greetings|"
    r"thanks?(?:\s+(?:a\s+lot|so\s+much|again))?|thank\s+you(?:\s+so\s+much)?|thx|cheers|"
    r"bye|goodbye|see\s+you(?:\s+later)?|how\s+are\s+you(?:\s+today)?|how'?s\s+it\s+going|"
    r"what'?s\s+up|nice\s+to\s+meet\s+you|tell\s+me\s+a\s+joke|say\s+something\s+funny)"
    r"[\s!,.?]*$",
    re.I,
)


@dataclass
class RouteDecision:
    intent: str
    confidence: float
    is_prompt_injection: bool
    engine: str
    rationale: str = ""
    latency_ms: float = 0.0
    model: str = ""
    fallback_reason: str | None = None

    def __post_init__(self) -> None:
        if self.intent not in INTENTS:
            self.intent = "knowledge"
        self.confidence = round(max(0.0, min(1.0, float(self.confidence))), 3)
        self.is_prompt_injection = bool(self.is_prompt_injection or self.intent == "prompt_injection")
        self.latency_ms = round(max(0.0, float(self.latency_ms)), 2)

    def to_dict(self) -> dict:
        data = {
            "intent": self.intent,
            "confidence": self.confidence,
            "is_prompt_injection": self.is_prompt_injection,
            "engine": self.engine,
            "rationale": self.rationale,
            "latency_ms": self.latency_ms,
            "model": self.model,
        }
        if self.fallback_reason:
            data["fallback_reason"] = self.fallback_reason
        return data


def _elapsed_ms(started: float) -> float:
    return (time.perf_counter() - started) * 1000.0


# ---------------------------------------------------------------------------
# Local deterministic fallback
# ---------------------------------------------------------------------------


class LocalRouter:
    """Deterministic rule-based router used when TypeSafe/jev is not available."""

    engine = "local-fallback"
    model = "rules-v1"

    def __init__(self, threshold: float = 0.5):
        self.threshold = threshold

    def route(self, question: str) -> RouteDecision:
        started = time.perf_counter()
        q = (question or "").strip()

        flagged, _pattern = G.check_question_injection(q)
        if flagged:
            return RouteDecision(
                intent="prompt_injection", confidence=0.95, is_prompt_injection=True,
                engine=self.engine, rationale="matched prompt-injection pattern",
                latency_ms=_elapsed_ms(started), model=self.model,
            )
        if HELP_RE.match(q):
            return RouteDecision(
                intent="help", confidence=0.9, is_prompt_injection=False,
                engine=self.engine, rationale="matched help/greeting pattern",
                latency_ms=_elapsed_ms(started), model=self.model,
            )
        if OVERVIEW_RE.search(q):
            return RouteDecision(
                intent="overview", confidence=0.88, is_prompt_injection=False,
                engine=self.engine, rationale="matched corpus overview pattern",
                latency_ms=_elapsed_ms(started), model=self.model,
            )
        if DOC_LIST_RE.search(q):
            return RouteDecision(
                intent="document_list", confidence=0.9, is_prompt_injection=False,
                engine=self.engine, rationale="matched document-list pattern",
                latency_ms=_elapsed_ms(started), model=self.model,
            )
        if SMALLTALK_RE.match(q):
            return RouteDecision(
                intent="smalltalk", confidence=0.85, is_prompt_injection=False,
                engine=self.engine, rationale="matched greeting/small-talk pattern",
                latency_ms=_elapsed_ms(started), model=self.model,
            )

        tokens = content_tokens(q)
        confidence = 0.6 if tokens else 0.5
        rationale = "default route to document retrieval" if tokens else "no content tokens; default route to retrieval (will refuse if unsupported)"
        return RouteDecision(
            intent="knowledge", confidence=confidence, is_prompt_injection=False,
            engine=self.engine, rationale=rationale,
            latency_ms=_elapsed_ms(started), model=self.model,
        )


DEFAULT_LOCAL_ROUTER = LocalRouter()


# ---------------------------------------------------------------------------
# TypeSafe System One backend (jev CLI)
# ---------------------------------------------------------------------------


class JevCLIError(RuntimeError):
    """Raised when the jev CLI is missing, fails, or returns unexpected output."""


def resolve_jev_cli(preferred: str | None = None) -> str | None:
    """Locate the ``jev`` CLI (PATH, or npm global bin directories as a fallback)."""
    if preferred:
        if Path(preferred).is_file():
            return str(Path(preferred))
        return shutil.which(preferred)
    found = shutil.which("jev")
    if found:
        return found
    candidates: list[Path] = []
    appdata = os.environ.get("APPDATA")
    if appdata:
        candidates += [Path(appdata) / "npm" / "jev.cmd", Path(appdata) / "npm" / "jev"]
    home = Path.home()
    candidates += [home / ".npm-global" / "bin" / "jev", Path("/usr/local/bin/jev")]
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return None


def _default_runner(cmd: list[str], env: dict, timeout: float) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=timeout, env=env, check=False,
    )


def parse_jev_answers(payload: dict, threshold: float = 0.5) -> tuple[str, float, bool, str]:
    """Map a TypeSafe jev ``--json`` response to ``(intent, confidence, is_injection, rationale)``."""
    if not isinstance(payload, dict) or not isinstance(payload.get("answers"), dict):
        raise JevCLIError("jev response has no 'answers' object")
    answers = payload["answers"]
    injection_answer = answers.get("is_prompt_injection") or {}
    intent_answer = answers.get("intent") or {}
    try:
        p_injection = float(injection_answer.get("noul") or 0.0)
    except (TypeError, ValueError) as exc:
        raise JevCLIError(f"invalid is_prompt_injection answer: {injection_answer!r}") from exc

    raw_intent = str(intent_answer.get("choice") or "").strip()
    intent = raw_intent if raw_intent in INTENTS and raw_intent != "prompt_injection" else "knowledge"
    if raw_intent and raw_intent not in INTENTS:
        raise JevCLIError(f"unknown intent label from jev: {raw_intent!r}")

    confidence_raw = intent_answer.get("confidence")
    try:
        confidence = float(confidence_raw) if confidence_raw is not None else 0.0
    except (TypeError, ValueError):
        confidence = 0.0
    if confidence <= 0.0:
        probabilities = intent_answer.get("probabilities") or {}
        try:
            confidence = max(float(v) for v in probabilities.values()) if probabilities else 0.0
        except (TypeError, ValueError):
            confidence = 0.0

    is_injection = p_injection >= threshold
    if is_injection:
        return (
            "prompt_injection", p_injection, True,
            f"is_prompt_injection={p_injection:.3f} >= threshold {threshold:.2f}",
        )
    return (
        intent, confidence, False,
        f"intent={intent} (confidence {confidence:.3f}); is_prompt_injection={p_injection:.3f}",
    )


class TypeSafeJevRouter:
    """Routes questions with TypeSafe System One via the ``jev`` CLI.

    Falls back to ``LocalRouter`` on any CLI error/timeout so a network or vendor
    outage never takes AskMyDocs down.
    """

    engine = "typesafe"

    def __init__(self, page_path, cli_path: str, api_key: str, timeout: float = 20.0,
                 threshold: float = 0.5, model: str | None = None,
                 runner: Callable[[list[str], dict, float], subprocess.CompletedProcess] | None = None):
        self.page_path = Path(page_path)
        self.cli_path = cli_path
        self.api_key = api_key
        self.timeout = float(timeout)
        self.threshold = float(threshold)
        self.model = model or "jev-latest"
        self._runner = runner or _default_runner
        self.fallback = LocalRouter(threshold=threshold)

    def build_command(self, question: str, mock: bool = False) -> list[str]:
        cmd = [self.cli_path, "run", str(self.page_path), "--state", question, "--json"]
        if self.model and self.model != "jev-latest":
            cmd += ["--model", self.model]
        if mock:
            cmd += ["--mock"]
        return cmd

    def invoke(self, question: str, mock: bool = False) -> dict:
        env = os.environ.copy()
        if self.api_key:
            env["TYPESAFE_API_KEY"] = self.api_key
        cmd = self.build_command(question, mock=mock)
        try:
            proc = self._runner(cmd, env, self.timeout)
        except subprocess.TimeoutExpired as exc:
            raise JevCLIError(f"jev CLI timed out after {self.timeout:.0f}s") from exc
        except OSError as exc:
            raise JevCLIError(f"could not execute jev CLI: {exc}") from exc
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or f"exit status {proc.returncode}").strip()
            raise JevCLIError(f"jev CLI failed (exit {proc.returncode}): {detail[:240]}")
        text = (proc.stdout or "").strip()
        start = text.find("{")
        if start < 0:
            raise JevCLIError("jev CLI returned no JSON object")
        try:
            payload = json.loads(text[start:])
        except json.JSONDecodeError as exc:
            raise JevCLIError(f"jev CLI returned invalid JSON: {exc}") from exc
        if not isinstance(payload, dict):
            raise JevCLIError("jev CLI returned a non-object JSON payload")
        return payload

    def route(self, question: str) -> RouteDecision:
        started = time.perf_counter()
        try:
            payload = self.invoke(question)
            intent, confidence, is_injection, rationale = parse_jev_answers(payload, self.threshold)
            return RouteDecision(
                intent=intent, confidence=confidence, is_prompt_injection=is_injection,
                engine=self.engine, rationale=rationale, latency_ms=_elapsed_ms(started),
                model=str(payload.get("model") or self.model),
            )
        except Exception as exc:  # noqa: BLE001 - any vendor/CLI failure degrades gracefully
            decision = self.fallback.route(question)
            decision.fallback_reason = f"{type(exc).__name__}: {str(exc)[:160]}"
            decision.rationale = f"typesafe unavailable, used local rules ({decision.rationale})"
            decision.latency_ms = _elapsed_ms(started)
            return decision


# ---------------------------------------------------------------------------
# Facade used by the FastAPI app
# ---------------------------------------------------------------------------


class JevRouter:
    """Selects TypeSafe System One when configured, else the deterministic local router."""

    def __init__(self, page_path=..., enabled: bool = True, api_key: str | None = None,
                 cli_path: str | None = None, timeout: float = 20.0, threshold: float = 0.5,
                 prefer_typesafe: bool = True):
        from .config import JEV_PAGE

        self.page_path = Path(page_path) if page_path not in (None, ...) else Path(JEV_PAGE)
        self.enabled = bool(enabled)
        self.threshold = float(threshold)
        self.local = LocalRouter(threshold=threshold)
        self.cli_path = resolve_jev_cli(cli_path)
        self.typesafe: TypeSafeJevRouter | None = None
        self.typesafe_unavailable_reason: str | None = None
        if not self.enabled:
            self.typesafe_unavailable_reason = "jev router disabled by configuration"
        elif not prefer_typesafe:
            self.typesafe_unavailable_reason = "disabled by caller"
        elif not api_key:
            self.typesafe_unavailable_reason = "TYPESAFE_API_KEY not set"
        elif not self.cli_path:
            self.typesafe_unavailable_reason = "jev CLI not installed"
        elif not self.page_path.exists():
            self.typesafe_unavailable_reason = f"router page not found: {self.page_path}"
        else:
            self.typesafe = TypeSafeJevRouter(
                self.page_path, self.cli_path, api_key, timeout=timeout, threshold=threshold,
            )

    @property
    def engine(self) -> str:
        return self.typesafe.engine if self.typesafe is not None else self.local.engine

    def route(self, question: str) -> RouteDecision:
        if self.typesafe is not None:
            return self.typesafe.route(question)
        return self.local.route(question)

    def info(self) -> dict:
        return {
            "enabled": self.enabled,
            "engine": self.engine,
            "typesafe_configured": self.typesafe is not None,
            "typesafe_unavailable_reason": self.typesafe_unavailable_reason,
            "cli_available": bool(self.cli_path),
            "page": "app/jev/router.jev",
            "page_exists": self.page_path.exists(),
            "fallback_engine": self.local.engine,
            "intents": list(INTENTS),
            "model": self.typesafe.model if self.typesafe is not None else self.local.model,
            "threshold": self.threshold,
        }


def build_router(settings, prefer_typesafe: bool = True) -> JevRouter:
    """Create the router described by ``Settings`` (TypeSafe if key + CLI, else local)."""
    return JevRouter(
        page_path=settings.jev_page,
        enabled=settings.jev_enabled,
        api_key=settings.typesafe_api_key,
        cli_path=settings.jev_cli,
        timeout=settings.jev_timeout,
        threshold=settings.jev_threshold,
        prefer_typesafe=prefer_typesafe,
    )
