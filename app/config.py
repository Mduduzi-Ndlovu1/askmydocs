"""Runtime configuration (environment-driven, no secrets required)."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.getenv("ASKMYDOCS_DATA_DIR", str(ROOT / "data")))
SAMPLE_DOCS_DIR = Path(os.getenv("ASKMYDOCS_SAMPLE_DOCS", str(ROOT / "sample-docs")))
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
DEFAULT_MODEL = os.getenv("ASKMYDOCS_MODEL", "qwen3:4b-instruct")
ALT_MODEL = os.getenv("ASKMYDOCS_ALT_MODEL", "llama3.2:1b")
TOP_K = int(os.getenv("ASKMYDOCS_TOP_K", "5"))
MAX_UPLOAD_BYTES = int(os.getenv("ASKMYDOCS_MAX_UPLOAD_BYTES", str(2 * 1024 * 1024)))
LLM_TIMEOUT = float(os.getenv("ASKMYDOCS_LLM_TIMEOUT", "150"))
MAX_QUESTION_CHARS = 1000
HOST = os.getenv("ASKMYDOCS_HOST", "127.0.0.1")
PORT = int(os.getenv("ASKMYDOCS_PORT", "8010"))
