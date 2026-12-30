"""Runtime configuration (environment-driven, no secrets required for local use)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_env_file(path=None, override: bool = False) -> bool:
    """Load ``KEY=VALUE`` pairs from a ``.env`` file into ``os.environ``.

    Real environment variables win by default (``override=False``), so process,
    container and CI secrets are never replaced by a local file. Returns True when the
    file existed and was loaded. Credentials belong in the environment (or this
    git-ignored ``.env`` file) — never in source code.
    """
    env_path = Path(path) if path is not None else ROOT / ".env"
    if not env_path.is_file():
        return False
    try:
        from dotenv import load_dotenv
    except ImportError:  # pragma: no cover - python-dotenv is pinned in requirements.txt
        return False
    load_dotenv(env_path, override=override)
    return True


# Load a local, git-ignored .env at import time (if present); real env vars take precedence.
load_env_file()


def _env_int(name: str, default: int) -> int:
    raw = (os.getenv(name) or "").strip()
    try:
        return int(raw) if raw else default
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    raw = (os.getenv(name) or "").strip()
    try:
        return float(raw) if raw else default
    except ValueError:
        return default


def _env_bool(name: str, default: bool) -> bool:
    raw = (os.getenv(name) or "").strip().lower()
    if not raw:
        return default
    return raw not in ("0", "false", "no", "off")


def _env_csv(name: str) -> tuple[str, ...]:
    raw = os.getenv(name) or ""
    return tuple(part.strip() for part in raw.split(",") if part.strip())


# ---------------------------------------------------------------------------
# Module-level defaults (kept for backwards compatibility with scripts/evals).
# ---------------------------------------------------------------------------
DATA_DIR = Path(os.getenv("ASKMYDOCS_DATA_DIR", str(ROOT / "data")))
SAMPLE_DOCS_DIR = Path(os.getenv("ASKMYDOCS_SAMPLE_DOCS", str(ROOT / "sample-docs")))
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
DEFAULT_MODEL = os.getenv("ASKMYDOCS_MODEL", "qwen3:4b-instruct")
ALT_MODEL = os.getenv("ASKMYDOCS_ALT_MODEL", "llama3.2:1b")
TOP_K = _env_int("ASKMYDOCS_TOP_K", 5)
MAX_UPLOAD_BYTES = _env_int("ASKMYDOCS_MAX_UPLOAD_BYTES", 2 * 1024 * 1024)
LLM_TIMEOUT = _env_float("ASKMYDOCS_LLM_TIMEOUT", 150.0)
MAX_QUESTION_CHARS = 1000
HOST = os.getenv("ASKMYDOCS_HOST", "127.0.0.1")
PORT = _env_int("ASKMYDOCS_PORT", 8010)
JEV_PAGE = ROOT / "app" / "jev" / "router.jev"


@dataclass(frozen=True)
class Settings:
    """Resolved application settings. Build with ``Settings.from_env()``."""

    data_dir: Path = DATA_DIR
    sample_docs_dir: Path = SAMPLE_DOCS_DIR
    ollama_url: str = OLLAMA_URL
    default_model: str = DEFAULT_MODEL
    alt_model: str = ALT_MODEL
    top_k: int = TOP_K
    max_upload_bytes: int = MAX_UPLOAD_BYTES
    max_documents: int = 500
    llm_timeout: float = LLM_TIMEOUT
    host: str = HOST
    port: int = PORT
    max_question_chars: int = MAX_QUESTION_CHARS
    # Enterprise / security
    api_keys: tuple[str, ...] = ()
    admin_key: str | None = None
    rate_limit_per_minute: int = 120
    cors_origins: tuple[str, ...] = ()
    trust_proxy_headers: bool = False
    environment: str = "development"
    log_level: str = "INFO"
    log_dir: Path | None = None
    # jev router
    jev_enabled: bool = True
    jev_page: Path = JEV_PAGE
    jev_timeout: float = 20.0
    jev_threshold: float = 0.5
    jev_cli: str | None = None
    typesafe_api_key: str | None = None
    # public demo profile (read-only portfolio corpus)
    demo_mode: bool = False
    demo_docs_dir: Path = ROOT / "portfolio-docs"
    # sales pivot: honest "not covered" + documented strengths + contact instead of bare refusal
    sales_mode: bool = False
    # housekeeping
    audit_max_bytes: int = 5 * 1024 * 1024

    @classmethod
    def from_env(cls) -> "Settings":
        data_dir = Path(os.getenv("ASKMYDOCS_DATA_DIR", str(ROOT / "data")))
        log_dir_raw = (os.getenv("ASKMYDOCS_LOG_DIR") or "").strip()
        log_dir = Path(log_dir_raw) if log_dir_raw else data_dir / "logs"
        return cls(
            data_dir=data_dir,
            sample_docs_dir=Path(os.getenv("ASKMYDOCS_SAMPLE_DOCS", str(ROOT / "sample-docs"))),
            ollama_url=os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/"),
            default_model=os.getenv("ASKMYDOCS_MODEL", "qwen3:4b-instruct"),
            alt_model=os.getenv("ASKMYDOCS_ALT_MODEL", "llama3.2:1b"),
            top_k=_env_int("ASKMYDOCS_TOP_K", 5),
            max_upload_bytes=_env_int("ASKMYDOCS_MAX_UPLOAD_BYTES", 2 * 1024 * 1024),
            max_documents=_env_int("ASKMYDOCS_MAX_DOCUMENTS", 500),
            llm_timeout=_env_float("ASKMYDOCS_LLM_TIMEOUT", 150.0),
            host=os.getenv("ASKMYDOCS_HOST", "127.0.0.1"),
            port=_env_int("ASKMYDOCS_PORT", 8010),
            max_question_chars=_env_int("ASKMYDOCS_MAX_QUESTION_CHARS", MAX_QUESTION_CHARS),
            api_keys=_env_csv("ASKMYDOCS_API_KEYS"),
            admin_key=(os.getenv("ASKMYDOCS_ADMIN_KEY") or "").strip() or None,
            rate_limit_per_minute=_env_int("ASKMYDOCS_RATE_LIMIT_PER_MINUTE", 120),
            cors_origins=_env_csv("ASKMYDOCS_CORS_ORIGINS"),
            trust_proxy_headers=_env_bool("ASKMYDOCS_TRUST_PROXY_HEADERS", False),
            environment=(os.getenv("ASKMYDOCS_ENV") or "development").strip().lower(),
            log_level=(os.getenv("ASKMYDOCS_LOG_LEVEL") or "INFO").strip().upper(),
            log_dir=log_dir,
            jev_enabled=_env_bool("ASKMYDOCS_JEV_ENABLED", True),
            jev_page=Path(os.getenv("ASKMYDOCS_JEV_PAGE", str(JEV_PAGE))),
            jev_timeout=_env_float("ASKMYDOCS_JEV_TIMEOUT", 20.0),
            jev_threshold=_env_float("ASKMYDOCS_JEV_THRESHOLD", 0.5),
            jev_cli=(os.getenv("ASKMYDOCS_JEV_CLI") or "").strip() or None,
            typesafe_api_key=(os.getenv("TYPESAFE_API_KEY") or "").strip() or None,
            demo_mode=_env_bool("ASKMYDOCS_DEMO_MODE", False),
            demo_docs_dir=Path(os.getenv("ASKMYDOCS_DEMO_DOCS", str(ROOT / "portfolio-docs"))),
            sales_mode=_env_bool("ASKMYDOCS_SALES_MODE", False),
        )

    # ------------------------------------------------------------------ helpers
    @property
    def auth_enabled(self) -> bool:
        return bool(self.api_keys)

    @property
    def admin_key_resolved(self) -> str | None:
        """Admin key if set, otherwise the first API key, otherwise None (open dev mode)."""
        if self.admin_key:
            return self.admin_key
        return self.api_keys[0] if self.api_keys else None

    @property
    def effective_log_dir(self) -> Path:
        return Path(self.log_dir) if self.log_dir else self.data_dir / "logs"

    def validate(self) -> list[str]:
        """Check configuration sanity. Returns human-readable warnings; raises on fatal errors."""
        problems: list[str] = []
        warnings: list[str] = []
        if self.top_k < 1 or self.top_k > 20:
            problems.append("ASKMYDOCS_TOP_K must be between 1 and 20")
        if self.max_upload_bytes < 1024:
            problems.append("ASKMYDOCS_MAX_UPLOAD_BYTES must be at least 1024")
        if self.max_documents < 1:
            problems.append("ASKMYDOCS_MAX_DOCUMENTS must be >= 1")
        if self.rate_limit_per_minute < 1:
            problems.append("ASKMYDOCS_RATE_LIMIT_PER_MINUTE must be >= 1")
        if not (0.0 < self.jev_threshold < 1.0):
            problems.append("ASKMYDOCS_JEV_THRESHOLD must be between 0 and 1")
        if self.jev_timeout <= 0:
            problems.append("ASKMYDOCS_JEV_TIMEOUT must be > 0")
        if any(len(k) < 8 for k in self.api_keys):
            warnings.append("One or more ASKMYDOCS_API_KEYS are shorter than 8 characters; use long random keys.")
        if self.admin_key and any(k == self.admin_key for k in self.api_keys):
            warnings.append("ASKMYDOCS_ADMIN_KEY duplicates an API key; use a separate admin key.")
        if self.environment in ("production", "prod"):
            if self.demo_mode:
                # Public demo: visitor endpoints are public, but admin endpoints still need a key.
                if not self.api_keys and not self.admin_key:
                    problems.append("ASKMYDOCS_DEMO_MODE in production requires ASKMYDOCS_ADMIN_KEY (or ASKMYDOCS_API_KEYS)")
            elif not self.api_keys:
                problems.append("ASKMYDOCS_API_KEYS must be set when ASKMYDOCS_ENV=production")
            if not self.admin_key and not self.demo_mode:
                warnings.append("ASKMYDOCS_ADMIN_KEY is not set; the first API key will also act as the admin key.")
        if self.demo_mode and not Path(self.demo_docs_dir).is_dir():
            problems.append(f"ASKMYDOCS_DEMO_DOCS directory not found: {self.demo_docs_dir}")
        if problems:
            raise ValueError("Invalid AskMyDocs configuration: " + "; ".join(problems))
        return warnings
