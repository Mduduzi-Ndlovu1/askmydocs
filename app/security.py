"""Enterprise security and observability primitives.

Pure-Python, dependency-free helpers used by the FastAPI app:
  * API-key authentication (constant-time comparison, key labels only)
  * sliding-window rate limiter (thread-safe)
  * request-id sanitisation, security headers
  * JSONL audit / feedback logs with privacy guards
  * in-process metrics (counters + bounded latency samples)
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import secrets
import sys
import threading
import time
from collections import Counter, deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Time / hashing helpers
# ---------------------------------------------------------------------------


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def sha256_text(value: str) -> str:
    return hashlib.sha256((value or "").encode("utf-8")).hexdigest()


def key_fingerprint(key: str) -> str:
    return hashlib.sha256((key or "").encode("utf-8")).hexdigest()[:12]


def constant_time_equals(a: str | None, b: str | None) -> bool:
    if not a or not b:
        return False
    return secrets.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{8,64}$")


def sanitize_request_id(value: str | None) -> str | None:
    value = (value or "").strip()
    return value if _REQUEST_ID_RE.match(value) else None


def clean_text(value: str | None, max_chars: int = 500) -> str | None:
    if value is None:
        return None
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", str(value)).strip()
    return cleaned[:max_chars] or None


def clean_label(value: str | None, max_chars: int = 40) -> str | None:
    cleaned = re.sub(r"[^A-Za-z0-9_.:-]", "", str(value or ""))[:max_chars]
    return cleaned or None


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------


def extract_api_key(headers) -> str | None:
    """API key from ``X-API-Key`` or ``Authorization: Bearer <key>``."""
    key = (headers.get("x-api-key") or "").strip()
    if key:
        return key
    auth = (headers.get("authorization") or "").strip()
    if auth.lower().startswith("bearer "):
        token = auth[7:].strip()
        return token or None
    return None


def extract_admin_key(headers, settings) -> str | None:
    return (headers.get("x-admin-key") or "").strip() or extract_api_key(headers)


def _sanitize_ip(value: str | None) -> str | None:
    """Return a clean IP address from a header value, or None if it does not look like one."""
    candidate = (value or "").strip()
    if not candidate:
        return None
    candidate = candidate.split(",")[0].strip()  # first entry of X-Forwarded-For
    if candidate.startswith("[") and "]" in candidate:  # [ipv6]:port
        candidate = candidate[1:candidate.index("]")]
    elif candidate.count(":") == 1 and "." in candidate:  # 1.2.3.4:5678
        candidate = candidate.split(":")[0]
    return candidate if re.fullmatch(r"[0-9A-Fa-f:.]{3,45}", candidate) else None


def resolve_client_ip(request, trust_proxy_headers: bool = False) -> str:
    """Client IP used for rate-limit buckets and access logs.

    Proxy headers are trusted only when ASKMYDOCS_TRUST_PROXY_HEADERS=true (for example
    behind a local cloudflared tunnel or nginx on 127.0.0.1). Cloudflare's
    CF-Connecting-IP is preferred, then the first X-Forwarded-For entry; anything that is
    not a plausible IP is ignored and the socket address is used.
    """
    if trust_proxy_headers:
        headers = request.headers
        ip = _sanitize_ip(headers.get("cf-connecting-ip")) or _sanitize_ip(headers.get("x-forwarded-for"))
        if ip:
            return ip
    return request.client.host if request.client else "unknown"


def match_api_key(provided: str, settings) -> str | None:
    """Return an actor label for a valid key, else None. Never returns the key itself."""
    admin = settings.admin_key_resolved
    if admin and constant_time_equals(provided, admin):
        return "admin"
    for index, key in enumerate(settings.api_keys, start=1):
        if constant_time_equals(provided, key):
            return f"api-key-{index}"
    return None


def is_admin_path(path: str) -> bool:
    return path == "/api/metrics" or path == "/api/audit" or path.startswith("/api/audit/")


def authenticate_api_request(request, settings) -> tuple[str | None, int | None, str | None]:
    """Authenticate + authorise an /api request.

    Returns ``(actor_label, error_status, error_detail)``. ``error_status`` is None
    when the request is allowed. When API keys are not configured the API is open
    (local development mode) unless an admin key is explicitly required.
    """
    actor = "anonymous"
    admin_route = is_admin_path(request.url.path)
    admin_key = settings.admin_key_resolved
    admin_candidate = (request.headers.get("x-admin-key") or "").strip() if admin_route else ""
    provided = extract_api_key(request.headers)

    if settings.auth_enabled:
        if not provided:
            # The admin key on its own is accepted on admin endpoints.
            if admin_route and admin_candidate and admin_key and constant_time_equals(admin_candidate, admin_key):
                return "admin", None, None
            return None, 401, "Missing API key. Send X-API-Key or Authorization: Bearer <key>."
        label = match_api_key(provided, settings)
        if label is None:
            return None, 401, "Invalid API key."
        actor = label

    if admin_route and admin_key is not None:
        candidate = extract_admin_key(request.headers, settings)
        if not candidate:
            return None, 401, "Admin key required. Send X-Admin-Key (or X-API-Key / Bearer with the admin key)."
        if not constant_time_equals(candidate, admin_key):
            return None, 403, "Admin key required for this endpoint."
        actor = "admin"
    return actor, None, None


# ---------------------------------------------------------------------------
# Rate limiting
# ---------------------------------------------------------------------------


class RateLimiter:
    """Thread-safe sliding-window limiter keyed by API-key fingerprint or client IP."""

    def __init__(self, limit: int, window_seconds: float = 60.0):
        self.limit = max(1, int(limit))
        self.window = float(window_seconds)
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def check(self, key: str) -> tuple[bool, int, int]:
        """Return ``(allowed, remaining, retry_after_seconds)``."""
        now = time.monotonic()
        with self._lock:
            bucket = self._hits.setdefault(key, deque())
            cutoff = now - self.window
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self.limit:
                retry_after = max(1, int(self.window - (now - bucket[0])) + 1)
                return False, 0, retry_after
            bucket.append(now)
            remaining = self.limit - len(bucket)
            reset = max(1, int(self.window - (now - bucket[0])) + 1)
            return True, remaining, reset

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


# ---------------------------------------------------------------------------
# JSONL logs (audit trail + feedback)
# ---------------------------------------------------------------------------

# Fields that must never be written to the audit log (privacy / secret hygiene).
_FORBIDDEN_AUDIT_KEYS = {
    "question", "answer", "comment", "prompt", "api_key", "key", "authorization",
    "password", "token", "document_text", "text",
}


class JsonlLog:
    """Append-only JSON Lines log with size-based rotation and thread safety."""

    def __init__(self, path, max_bytes: int = 5 * 1024 * 1024):
        self.path = Path(path)
        self.max_bytes = max_bytes
        self._lock = threading.Lock()

    def append(self, entry: dict) -> dict:
        line = json.dumps(entry, ensure_ascii=False, separators=(",", ":"))
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            try:
                if self.path.exists() and self.path.stat().st_size + len(line) + 1 > self.max_bytes:
                    rotated = self.path.with_suffix(self.path.suffix + ".1")
                    if rotated.exists():
                        rotated.unlink()
                    self.path.replace(rotated)
            except OSError:
                pass
            with open(self.path, "a", encoding="utf-8", newline="\n") as fh:
                fh.write(line + "\n")
        return entry

    def recent(self, limit: int = 50) -> list[dict]:
        if not self.path.exists():
            return []
        limit = max(1, min(int(limit), 500))
        entries: list[dict] = []
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                for raw in fh:
                    raw = raw.strip()
                    if not raw:
                        continue
                    try:
                        entries.append(json.loads(raw))
                    except json.JSONDecodeError:
                        continue
        except OSError:
            return []
        return list(reversed(entries[-limit:]))


class AuditLog(JsonlLog):
    """Privacy-aware audit trail. Raw questions/answers/comments are rejected."""

    def record(self, action: str, actor: str = "anonymous", request_id: str | None = None,
               outcome: str = "ok", **metadata: Any) -> dict:
        for key in metadata:
            if key.lower() in _FORBIDDEN_AUDIT_KEYS:
                raise ValueError(f"Audit metadata may not contain raw field '{key}'")
        entry = {
            "timestamp": utc_now(),
            "action": action,
            "actor": actor or "anonymous",
            "request_id": request_id,
            "outcome": outcome,
        }
        entry.update(metadata)
        return self.append(entry)


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    k = (len(ordered) - 1) * pct
    lo = int(k)
    hi = min(lo + 1, len(ordered) - 1)
    frac = k - lo
    return round(ordered[lo] * (1 - frac) + ordered[hi] * frac, 1)


class Metrics:
    """In-process counters and bounded latency samples (no external dependencies)."""

    def __init__(self, max_samples: int = 1000):
        self._lock = threading.Lock()
        self.started_at = time.time()
        self._counters: Counter = Counter()
        self._request_latencies: deque[float] = deque(maxlen=max_samples)
        self._ask_latencies: deque[float] = deque(maxlen=max_samples)

    def inc(self, name: str, amount: int = 1) -> None:
        with self._lock:
            self._counters[name] += amount

    def record_request(self, method: str, route: str, status: int, duration_ms: float) -> None:
        with self._lock:
            self._counters["requests_total"] += 1
            self._counters[f"requests.status.{status}"] += 1
            self._counters[f"requests.method.{method}"] += 1
            self._counters[f"requests.route.{route}"] += 1
            self._request_latencies.append(float(duration_ms))

    def record_ask(self, intent: str, engine: str, refused: bool, grounded: bool,
                   flagged: bool, latency_ms: float) -> None:
        with self._lock:
            self._counters["ask.total"] += 1
            self._counters[f"ask.intent.{intent}"] += 1
            self._counters[f"ask.engine.{engine}"] += 1
            if refused:
                self._counters["ask.refused"] += 1
            if grounded:
                self._counters["ask.grounded"] += 1
            if flagged:
                self._counters["ask.flagged"] += 1
            self._ask_latencies.append(float(latency_ms))

    def record_route(self, intent: str, engine: str) -> None:
        with self._lock:
            self._counters["route.total"] += 1
            self._counters[f"route.intent.{intent}"] += 1
            self._counters[f"route.engine.{engine}"] += 1

    def record_feedback(self, rating: str) -> None:
        with self._lock:
            self._counters["feedback.total"] += 1
            self._counters[f"feedback.{rating}"] += 1

    def snapshot(self, workspace_stats: dict | None = None) -> dict:
        with self._lock:
            counters = dict(self._counters)
            req_lat = list(self._request_latencies)
            ask_lat = list(self._ask_latencies)
            uptime = time.time() - self.started_at

        def group(prefix: str) -> dict[str, int]:
            start = prefix + "."
            return {key[len(start):]: value for key, value in counters.items() if key.startswith(start)}

        def latency(values: list[float]) -> dict:
            return {
                "samples": len(values),
                "p50": _percentile(values, 0.50),
                "p95": _percentile(values, 0.95),
                "max": round(max(values), 1) if values else 0.0,
            }

        stats = workspace_stats or {}
        return {
            "uptime_seconds": round(uptime, 1),
            "requests": {
                "total": counters.get("requests_total", 0),
                "by_status": group("requests.status"),
                "by_method": group("requests.method"),
                "by_route": group("requests.route"),
                "latency_ms": latency(req_lat),
            },
            "ask": {
                "total": counters.get("ask.total", 0),
                "refused": counters.get("ask.refused", 0),
                "grounded": counters.get("ask.grounded", 0),
                "flagged": counters.get("ask.flagged", 0),
                "errors": counters.get("ask.errors", 0),
                "by_intent": group("ask.intent"),
                "by_engine": group("ask.engine"),
                "latency_ms": latency(ask_lat),
            },
            "route": {
                "total": counters.get("route.total", 0),
                "by_intent": group("route.intent"),
                "by_engine": group("route.engine"),
            },
            "documents": {
                "indexed": stats.get("documents", 0),
                "chunks": stats.get("chunks", 0),
                "uploaded": counters.get("documents.uploaded", 0),
                "upload_rejected": counters.get("documents.upload_rejected", 0),
                "deleted": counters.get("documents.deleted", 0),
                "resets": counters.get("documents.resets", 0),
            },
            "feedback": {
                "up": counters.get("feedback.up", 0),
                "down": counters.get("feedback.down", 0),
                "total": counters.get("feedback.total", 0),
            },
            "security": {
                "rate_limited": counters.get("security.rate_limited", 0),
                "auth_failures": counters.get("security.auth_failures", 0),
            },
            "llm": {"errors": counters.get("llm.errors", 0)},
        }


# ---------------------------------------------------------------------------
# Logging + headers
# ---------------------------------------------------------------------------

SECURITY_HEADERS: dict[str, str] = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "geolocation=(), microphone=(), camera=()",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
        "connect-src 'self'; font-src 'self'; object-src 'none'; frame-ancestors 'none'; "
        "base-uri 'self'; form-action 'self'"
    ),
}
# Swagger UI / ReDoc load assets from a CDN and use inline bootstrap scripts, so the
# strict app CSP is not applied to the interactive documentation routes.
DOC_PATHS = ("/docs", "/redoc")


def apply_security_headers(headers, path: str, is_https: bool = False) -> None:
    for name, value in SECURITY_HEADERS.items():
        if name == "Content-Security-Policy" and (path in DOC_PATHS or path == "/openapi.json"):
            continue
        headers[name] = value
    if is_https:
        headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"


def configure_logging(level: str = "INFO") -> logging.Logger:
    """Configure the ``askmydocs`` logger tree to emit one-line JSON to stdout."""
    logger = logging.getLogger("askmydocs")
    logger.setLevel(getattr(logging, str(level).upper(), logging.INFO))
    if not any(getattr(handler, "_askmydocs", False) for handler in logger.handlers):
        handler = logging.StreamHandler(sys.stdout)
        handler._askmydocs = True  # type: ignore[attr-defined]
        handler.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(handler)
    logger.propagate = True  # lets pytest caplog capture records without changing output
    return logger


def log_json(logger: logging.Logger, event: str, **fields: Any) -> None:
    logger.info(json.dumps({"event": event, **fields}, ensure_ascii=False, separators=(",", ":")))
