"""LLM clients: Ollama (local) and a deterministic stub for tests."""
import re
import time
from dataclasses import dataclass

import requests

_THINK_RE = re.compile(r"<think>.*?</think>", re.S | re.I)


@dataclass
class LLMResult:
    content: str
    model: str
    latency_ms: float
    prompt_tokens: int = 0
    completion_tokens: int = 0


class LLMError(RuntimeError):
    pass


class OllamaClient:
    """Minimal Ollama /api/chat client with one retry on transient failure."""

    def __init__(self, base_url: str, default_model: str, timeout: float = 150.0):
        self.base_url = base_url.rstrip("/")
        self.default_model = default_model
        self.timeout = timeout

    def list_models(self) -> list[str]:
        try:
            r = requests.get(f"{self.base_url}/api/tags", timeout=5)
            r.raise_for_status()
            return [m.get("name", "") for m in r.json().get("models", []) if m.get("name")]
        except Exception:
            return []

    def is_available(self) -> bool:
        return bool(self.list_models())

    def chat(self, messages: list[dict], model: str | None = None, temperature: float = 0.0,
             num_predict: int = 220) -> LLMResult:
        model = model or self.default_model
        payload = {
            "model": model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": temperature, "num_predict": num_predict, "top_p": 0.9},
        }
        started = time.perf_counter()
        last_err = None
        for attempt in range(2):
            try:
                r = requests.post(f"{self.base_url}/api/chat", json=payload, timeout=self.timeout)
                if r.status_code >= 500:
                    raise LLMError(f"Ollama HTTP {r.status_code}: {r.text[:200]}")
                r.raise_for_status()
                data = r.json()
                content = ((data.get("message") or {}).get("content") or "")
                content = _THINK_RE.sub("", content).strip()
                return LLMResult(
                    content=content,
                    model=data.get("model", model),
                    latency_ms=round((time.perf_counter() - started) * 1000, 1),
                    prompt_tokens=int(data.get("prompt_eval_count") or 0),
                    completion_tokens=int(data.get("eval_count") or 0),
                )
            except Exception as exc:  # network/timeout -> retry once
                last_err = exc
                if attempt == 0:
                    time.sleep(0.5)
        raise LLMError(f"LLM call failed for model '{model}': {last_err}")


class StubLLM:
    """Deterministic LLM stand-in for unit/API tests (no network)."""

    def __init__(self, content: str = "Answer [1]"):
        self.content = content
        self.calls: list[dict] = []

    def list_models(self) -> list[str]:
        return ["stub-model"]

    def is_available(self) -> bool:
        return True

    def chat(self, messages: list[dict], model: str | None = None, temperature: float = 0.0,
             num_predict: int = 220) -> LLMResult:
        self.calls.append({"messages": messages, "model": model})
        return LLMResult(content=self.content, model=model or "stub-model", latency_ms=1.0,
                         prompt_tokens=10, completion_tokens=5)
