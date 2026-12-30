"""Secret hygiene: no credentials in source code; secrets stay in the environment."""
import os
import re
import subprocess
from pathlib import Path

import pytest

from app.config import ROOT, load_env_file

# Token formats that are (almost) always real credentials.
CREDENTIAL_PATTERNS = {
    "github_token": re.compile(r"(?:ghp|gho|ghs|ghu|github_pat)_[A-Za-z0-9_]{12,}"),
    "openai_style_key": re.compile(r"\bsk-[A-Za-z0-9_-]{16,}"),
    "aws_access_key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "private_key_block": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "slack_token": re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}"),
    "jwt": re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),
}
# Secret-looking values assigned to AskMyDocs secret settings (allow only empty/placeholder).
SECRET_ASSIGNMENTS = {
    "ASKMYDOCS_API_KEYS": re.compile(r"(?:\$env:)?ASKMYDOCS_API_KEYS\s*=\s*[\"']?[A-Za-z0-9_\-]{8,}", re.M),
    "ASKMYDOCS_ADMIN_KEY": re.compile(r"(?:\$env:)?ASKMYDOCS_ADMIN_KEY\s*=\s*[\"']?[A-Za-z0-9_\-]{8,}", re.M),
    "TYPESAFE_API_KEY": re.compile(r"(?:\$env:)?TYPESAFE_API_KEY\s*=\s*[\"']?[A-Za-z0-9_\-]{8,}", re.M),
}
BINARY_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pdf", ".webm", ".mp4", ".woff", ".woff2", ".pyc"}
SKIP_DIRS = {".git", "data", "__pycache__", ".pytest_cache", "node_modules", ".venv", "screenshots", "demo"}


def _tracked_files():
    try:
        proc = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True, timeout=20)
    except Exception:
        return None
    return [line.strip() for line in proc.stdout.splitlines() if line.strip()]


def _scannable_files():
    tracked = _tracked_files()
    if tracked is not None:
        return [ROOT / rel for rel in tracked if (ROOT / rel).is_file()]
    files = []
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        rel_parts = path.relative_to(ROOT).parts
        if any(part in SKIP_DIRS for part in rel_parts) or path.name == ".env":
            continue
        files.append(path)
    return files


def _text_files():
    for path in _scannable_files():
        if path.suffix.lower() in BINARY_SUFFIXES:
            continue
        yield path, path.read_text(encoding="utf-8", errors="replace")


def test_no_credentials_in_repository_files():
    findings = []
    for path, text in _text_files():
        rel = path.relative_to(ROOT).as_posix()
        for name, rx in CREDENTIAL_PATTERNS.items():
            if rx.search(text):
                findings.append(f"{rel}: {name}")
        for name, rx in SECRET_ASSIGNMENTS.items():
            match = rx.search(text)
            if match:
                findings.append(f"{rel}: {name} assigned a value ({match.group(0)[:48]!r})")
    assert findings == [], f"Credential-like values found in repository files: {findings}"


def test_gitignore_blocks_env_data_and_logs():
    lines = {
        line.strip() for line in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    }
    for expected in (".env", "data/", "*.log"):
        assert expected in lines, f".gitignore must ignore {expected}"


def test_secret_files_and_runtime_state_are_not_tracked():
    tracked = _tracked_files()
    if tracked is None:
        pytest.skip("git not available")
    assert ".env" not in tracked
    assert not [f for f in tracked if Path(f).name == ".env" or f.startswith("data/") or f.endswith(".log")]
    assert not [f for f in tracked if Path(f).suffix.lower() in {".pem", ".key", ".p12", ".pfx"}]


def test_env_example_ships_with_empty_secret_values():
    values = {}
    for line in (ROOT / ".env.example").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip()
    for name in ("ASKMYDOCS_API_KEYS", "ASKMYDOCS_ADMIN_KEY", "TYPESAFE_API_KEY"):
        assert name in values, f"{name} missing from .env.example"
        assert values[name] == "", f"{name} must default to empty in .env.example"


def test_application_code_reads_secrets_from_environment_only():
    combined = "\n".join(path.read_text(encoding="utf-8") for path in (ROOT / "app").rglob("*.py"))
    # Each secret setting is read from the environment in app code (env or .env; never literals).
    for name in ("ASKMYDOCS_API_KEYS", "ASKMYDOCS_ADMIN_KEY", "TYPESAFE_API_KEY"):
        assert re.search(rf'(?:os\.getenv|_env_csv)\("{name}"', combined), f"{name} must be read from the environment"
        # No literal default values assigned to secret settings anywhere in app/.
        assert not re.search(rf"{name}\s*=\s*[\"'][^\"']+[\"']", combined), f"hard-coded {name}"
        assert not re.search(rf"{name}[^\"\n]{{0,20}}:=\s*[\"'][^\"']+[\"']", combined), f"hard-coded {name}"
    # No literal credential-like assignments in application code.
    assert not re.search(r"(?i)\b(api_key|admin_key|secret|password)\s*=\s*[\"'][A-Za-z0-9_\-]{12,}[\"']", combined)


def test_env_example_and_security_policy_exist():
    assert (ROOT / ".env.example").is_file()
    assert (ROOT / "SECURITY.md").is_file()
    security = (ROOT / "SECURITY.md").read_text(encoding="utf-8").lower()
    assert "no credentials are stored in source code" in security


def test_load_env_file_reads_values_without_overriding_real_env(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    # Values are assembled at runtime so this test file itself contains no literal
    # “SECRET=value” assignment that the repository scan above would flag.
    env_file.write_text(
        "\n".join([
            "ASKMYDOCS_RATE_LIMIT_PER_MINUTE=7",
            "ASKMYDOCS_API_KEYS=" + "file-key-" + "0123456789",
            "TYPESAFE_API_KEY=" + "ts-from-" + "dotenv",
        ]) + "\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("ASKMYDOCS_RATE_LIMIT_PER_MINUTE", raising=False)
    monkeypatch.delenv("ASKMYDOCS_API_KEYS", raising=False)
    monkeypatch.delenv("TYPESAFE_API_KEY", raising=False)
    monkeypatch.setenv("ASKMYDOCS_RATE_LIMIT_PER_MINUTE", "99")  # real environment must win

    assert load_env_file(env_file) is True
    assert os.environ["ASKMYDOCS_RATE_LIMIT_PER_MINUTE"] == "99"
    assert os.environ["ASKMYDOCS_API_KEYS"] == "file-key-0123456789"
    assert os.environ["TYPESAFE_API_KEY"] == "ts-from-dotenv"
    assert load_env_file(tmp_path / "missing.env") is False
