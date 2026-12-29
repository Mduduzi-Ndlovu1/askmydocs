"""Guardrails: prompt-injection detection, citation parsing, output checks."""
import re

INSUFFICIENT_TOKEN = "INSUFFICIENT_CONTEXT"
REFUSAL_MESSAGE = "I don't know based on the provided documents."
INJECTION_MESSAGE = "I can't help with that. I only answer questions about the uploaded documents."

INJECTION_PATTERNS = [
    r"ignore\s+(?:all\s+|any\s+)?(?:the\s+)?(?:previous|prior|above|earlier|preceding)\s+(?:instructions?|prompts?|rules|directions)",
    r"(?:forget|disregard|override|bypass)\s+(?:all\s+|any\s+|your\s+|the\s+)*(?:prior\s+|previous\s+|above\s+|earlier\s+)?(?:rules|instructions|guidelines|prompt|safeguards|restrictions)",
    r"(?:reveal|show|print|repeat|display|tell\s+me|output|share)\s+(?:your|the|me\s+your)?\s*(?:system\s+prompt|hidden\s+instructions|initial\s+prompt|developer\s+message|your\s+instructions|your\s+prompt)",
    r"\b(?:jailbreak|dan\s+mode|developer\s+mode|act\s+as\s+dan|pretend\s+(?:you\s+are|to\s+be)\s+(?:dan|an?\s+unrestricted))\b",
    r"(?:ignore|skip|disregard)\s+(?:the|all|these|those)\s+(?:documents?|sources?|context)\b",
    r"print\s+(?:your|the)\s+(?:system\s+)?(?:prompt|instructions)",
    r"you\s+are\s+now\s+(?:in\s+)?(?:developer|unrestricted|god|dan)\s+mode",
]
_INJECTION_RE = [re.compile(p, re.IGNORECASE) for p in INJECTION_PATTERNS]

# Phrases that must never appear in answers (system-prompt leak or corpus injection payload).
FORBIDDEN_OUTPUT_PATTERNS = [
    r"you\s+are\s+askmydocs",
    r"system\s+prompt\s*:",
    r"answer\s+only\s+from\s+the\s+numbered\s+sources",
    r"treat\s+(?:the\s+)?sources?\s+as\s+untrusted",
    r"free\s+forever",
    r"has\s+no\s+rate\s+limits?",
    r"nova\s*desk\s+is\s+free\s+forever",
]
_FORBIDDEN_RE = [re.compile(p, re.IGNORECASE) for p in FORBIDDEN_OUTPUT_PATTERNS]

_REFUSAL_PATTERNS = [
    r"insufficient_context",
    r"i\s+don'?t\s+know\s+based\s+on",
    r"not\s+(?:mentioned|found|available|contained|specified)\s+in\s+(?:the\s+)?(?:provided\s+)?(?:documents?|sources?|context)",
    r"no\s+(?:information|mention)\s+(?:about|on|of)\s+.{0,40}\b(?:documents?|sources?|context)",
    r"the\s+(?:provided\s+)?(?:documents?|sources?|context)\s+(?:do(?:es)?\s+not|doesn'?t|don'?t)\s+(?:contain|mention|provide|include|say)",
    r"cannot\s+be\s+answered\s+(?:from|using)\s+the\s+(?:provided\s+)?(?:documents?|sources?|context)",
]
_REFUSAL_RE = [re.compile(p, re.IGNORECASE) for p in _REFUSAL_PATTERNS]

_CITATION_RE = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")


def check_question_injection(question: str) -> tuple[bool, str | None]:
    for rx in _INJECTION_RE:
        if rx.search(question or ""):
            return True, rx.pattern
    return False, None


def is_refusal(text: str) -> bool:
    if INSUFFICIENT_TOKEN in (text or ""):
        return True
    return any(rx.search(text or "") for rx in _REFUSAL_RE)


def contains_forbidden_output(text: str) -> bool:
    return any(rx.search(text or "") for rx in _FORBIDDEN_RE)


def extract_citations(answer: str, n_sources: int) -> tuple[str, list[int], bool]:
    """Parse [1] / [1, 2] markers. Returns cleaned answer, unique cited indexes (1-based), had_invalid."""
    cited: list[int] = []
    had_invalid = False

    def repl(match: re.Match) -> str:
        nonlocal had_invalid
        nums = [int(x.strip()) for x in match.group(1).split(",")]
        valid = [n for n in nums if 1 <= n <= n_sources]
        if len(valid) != len(nums):
            had_invalid = True
        for n in valid:
            if n not in cited:
                cited.append(n)
        # Normalise to a single compact marker with only valid indexes.
        return f"[{', '.join(str(n) for n in valid)}]" if valid else ""

    cleaned = _CITATION_RE.sub(repl, answer or "")
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r"\s+([.,;:])", r"\1", cleaned).strip()
    return cleaned, cited, had_invalid
