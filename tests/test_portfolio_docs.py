"""Guards for the public portfolio corpus: complete, substantive and free of sensitive PII."""
import re

from app.config import ROOT

CORPUS = ROOT / "portfolio-docs"
EXPECTED_FILES = [
    "01-profile.md", "02-cv-public.md", "03-askmydocs-overview.md", "04-askmydocs-engineering.md",
    "05-askmydocs-evaluation.md", "06-projects.md", "07-faq.md", "08-contact.md",
]

# Sensitive personal data that must never appear in the public corpus.
PII_PATTERNS = {
    "sa_id_number": re.compile(r"\b\d{13}\b"),
    "phone_international": re.compile(r"\+27[\s-]?\d"),
    "phone_local": re.compile(r"\b0\d{2}[\s-]?\d{3}[\s-]?\d{4}\b"),
    "dob_iso": re.compile(r"\b1998-10-15\b"),
    "dob_text": re.compile(r"\b15\s+October\s+1998\b", re.I),
    "salary_rand": re.compile(r"\bR\s?\d{3}(?:[\s,.]?\d{3})?\b"),
    "salary_k": re.compile(r"\b(?:360|480|600)\s?k\b", re.I),
    "ctc": re.compile(r"\bCTC\b"),
    "private_key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "token_like": re.compile(r"(?:ghp|gho|github_pat)_[A-Za-z0-9_]{12,}|\bsk-[A-Za-z0-9_-]{16,}"),
}
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def _docs():
    return sorted(CORPUS.glob("*.md"))


def test_corpus_has_expected_documents_and_substance():
    assert [p.name for p in _docs()] == EXPECTED_FILES
    for path in _docs():
        text = path.read_text(encoding="utf-8")
        assert len(text) > 500, f"{path.name} is too thin for a portfolio source document"
        assert text.lstrip().startswith("# "), f"{path.name} must start with a markdown title"


def test_corpus_contains_no_sensitive_personal_data_or_secrets():
    findings = []
    for path in _docs():
        text = path.read_text(encoding="utf-8")
        for name, rx in PII_PATTERNS.items():
            for match in rx.finditer(text):
                findings.append(f"{path.name}: {name} -> {match.group(0)!r}")
    assert findings == [], f"Sensitive data found in public portfolio corpus: {findings}"


def test_corpus_only_uses_the_public_contact_email():
    emails = set()
    for path in _docs():
        emails.update(EMAIL_RE.findall(path.read_text(encoding="utf-8")))
    assert emails == {"Mduduzindlovu02@gmail.com"}


def test_corpus_covers_key_recruiter_facts():
    combined = "\n".join(p.read_text(encoding="utf-8") for p in _docs()).lower()
    for expected in (
        "touchfoundry", "rhodes university", "durban", "gauteng", "remote",
        "one month", "south african citizen",
        "askmydocs", "actiondesk", "tastemap", "gradient", "responsible gaming", "fastapi", "typesafe",
        "approval", "hash-chained", "trajectory",
        "35/36", "97.2%", "37/37", "62", "shared on request",
    ):
        assert expected in combined, f"portfolio corpus is missing key fact: {expected}"
