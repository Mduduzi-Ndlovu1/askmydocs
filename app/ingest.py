"""Document text extraction and markdown-aware chunking."""
import io
import re
from pathlib import Path

ALLOWED_EXTENSIONS = {".md", ".txt", ".pdf"}
MAX_CHARS = 900
OVERLAP_CHARS = 120
MAX_PDF_PAGES = 500

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")


def slugify(value: str) -> str:
    value = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return value[:60] or "document"


def extract_text(filename: str, data: bytes) -> str:
    """Extract plain text from .md/.txt/.pdf bytes."""
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError(f"Unsupported file type '{ext or '(none)'}'. Allowed: .md, .txt, .pdf")
    if not isinstance(data, (bytes, bytearray)) or len(data) == 0:
        raise ValueError("Uploaded file is empty")
    if ext == ".pdf":
        if b"%PDF-" not in bytes(data[:1024]):
            raise ValueError("File is not a valid PDF (missing %PDF header)")
        try:
            from pypdf import PdfReader
        except ImportError as exc:  # pragma: no cover
            raise ValueError("PDF support requires the pypdf package") from exc
        try:
            reader = PdfReader(io.BytesIO(data))
            if len(reader.pages) > MAX_PDF_PAGES:
                raise ValueError(f"PDF has too many pages (max {MAX_PDF_PAGES})")
            text = "\n\n".join((page.extract_text() or "") for page in reader.pages)
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError(f"Could not read PDF: {exc}") from exc
    else:
        # Never treat binary payloads renamed to .md/.txt as documents. (PDFs are binary
        # by design and are handled by pypdf above, so this check only applies to text.)
        if b"\x00" in bytes(data[:4096]):
            raise ValueError("File looks binary (contains NUL bytes). Upload a text .md/.txt file or a real .pdf")
        text = data.decode("utf-8", errors="replace")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if not text:
        raise ValueError("Document contains no extractable text")
    return text


def _split_long(text: str, max_chars: int, overlap: int) -> list[str]:
    """Split an oversized block on sentence/word boundaries with overlap."""
    text = text.strip()
    if len(text) <= max_chars:
        return [text] if text else []
    parts = re.split(r"(?<=[.!?])\s+|\n+", text)
    chunks, current = [], ""
    for part in parts:
        part = part.strip()
        if not part:
            continue
        if len(current) + len(part) + 1 <= max_chars:
            current = f"{current} {part}".strip()
            continue
        if current:
            chunks.append(current)
            tail = current[-overlap:] if overlap and len(current) > overlap else ""
            current = (tail + " " + part).strip() if tail else part
            # If a single part is still too long, hard-wrap it.
            while len(current) > max_chars:
                chunks.append(current[:max_chars].strip())
                current = current[max_chars - overlap:].strip() if overlap else current[max_chars:].strip()
        else:
            current = part
            while len(current) > max_chars:
                chunks.append(current[:max_chars].strip())
                current = current[max_chars - overlap:].strip() if overlap else current[max_chars:].strip()
    if current:
        chunks.append(current)
    return [c.strip() for c in chunks if c.strip()]


def _sections(text: str) -> list[tuple[str, str]]:
    """Split markdown text into (section_title, body) pairs using headings."""
    sections: list[tuple[str, str]] = []
    title = ""
    buf: list[str] = []
    for line in text.split("\n"):
        m = _HEADING_RE.match(line)
        if m:
            if any(x.strip() for x in buf) or title:
                body = "\n".join(buf).strip()
                if body:
                    sections.append((title, body))
            title = m.group(2).strip()
            buf = []
        else:
            buf.append(line)
    body = "\n".join(buf).strip()
    if body:
        sections.append((title, body))
    if not sections and text.strip():
        sections = [("", text.strip())]
    return sections


def chunk_text(text: str, max_chars: int = MAX_CHARS, overlap: int = OVERLAP_CHARS) -> list[dict]:
    """Return chunks: [{section, ordinal, text}]. Headings become section labels."""
    chunks: list[dict] = []
    ordinal = 0
    for section, body in _sections(text):
        # Merge heading line into the body so the chunk is self-describing.
        prefix = f"{section}\n" if section else ""
        blocks = re.split(r"\n{2,}", body)
        current = ""
        pieces: list[str] = []
        for block in blocks:
            block = block.strip()
            if not block:
                continue
            candidate = f"{current}\n\n{block}".strip() if current else block
            if len(candidate) + len(prefix) <= max_chars:
                current = candidate
            else:
                if current:
                    pieces.append(current)
                current = block
        if current:
            pieces.append(current)
        for piece in pieces:
            for sub in _split_long(piece, max(200, max_chars - len(prefix)), overlap):
                full = f"{prefix}{sub}".strip()
                chunks.append({"section": section, "ordinal": ordinal, "text": full})
                ordinal += 1
    return chunks


def document_title(text: str, filename: str) -> str:
    for line in text.split("\n"):
        m = _HEADING_RE.match(line.strip())
        if m and len(m.group(1)) == 1:
            return m.group(2).strip()
    return Path(filename).stem.replace("-", " ").replace("_", " ").title()
