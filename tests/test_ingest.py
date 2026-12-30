import pytest

from app.ingest import chunk_text, extract_text, slugify
from app.store import Workspace


def test_slugify_basic():
    assert slugify("01 Product Overview!.md") == "01-product-overview-md"
    assert slugify("") == "document"


def test_extract_text_txt_and_validation():
    assert extract_text("notes.txt", b"hello world") == "hello world"
    with pytest.raises(ValueError):
        extract_text("virus.exe", b"MZ")
    with pytest.raises(ValueError):
        extract_text("empty.txt", b"   \n ")
    with pytest.raises(ValueError):
        extract_text("broken.pdf", b"not a real pdf")


def _minimal_pdf(text: str) -> bytes:
    """Build a tiny valid single-page PDF containing binary bytes (NULs) like real PDFs."""
    content = f"BT /F1 18 Tf 72 720 Td ({text}) Tj ET".encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n" + content + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3 \x00\x01\x02 binary comment\n")
    offsets = []
    for number, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref_pos = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode() + b"0000000000 65535 f \n"
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode()
    return bytes(out)


def test_extract_text_reads_real_text_pdf_with_binary_bytes():
    data = _minimal_pdf("Hello AskMyDocs PDF")
    assert b"\x00" in data[:4096], "fixture must contain NUL bytes like real PDFs"
    text = extract_text("report.pdf", data)
    assert "Hello AskMyDocs PDF" in text
    assert chunk_text(text)


def test_extract_text_rejects_broken_pdf_with_header():
    with pytest.raises(ValueError, match="Could not read PDF"):
        extract_text("broken.pdf", b"%PDF-1.4\nthis is not really a pdf")


def test_chunk_text_sections_and_ordinals():
    text = "# Doc Title\n\n## First Section\nAlpha content here.\n\n## Second Section\nBeta content here."
    chunks = chunk_text(text)
    assert len(chunks) == 2
    assert chunks[0]["section"] == "First Section"
    assert chunks[1]["section"] == "Second Section"
    assert [c["ordinal"] for c in chunks] == [0, 1]
    assert "First Section" in chunks[0]["text"]
    assert "Alpha content here." in chunks[0]["text"]


def test_chunk_text_long_section_is_split():
    long_text = "# Title\n\n## Big\n" + ("This is a sentence about NovaDesk billing policy. " * 80)
    chunks = chunk_text(long_text, max_chars=900, overlap=120)
    assert len(chunks) > 2
    assert all(len(c["text"]) <= 1100 for c in chunks)
    assert all(c["section"] == "Big" for c in chunks)


def test_workspace_ingest_and_remove(tmp_path):
    ws = Workspace(data_dir=tmp_path, load_samples=False)
    assert ws.docs == [] and ws.chunks == []
    meta = ws.ingest_bytes("widgets.md", b"# Widgets\n\n## Pricing\nWidgets cost $5 each.\n\n## Support\nEmail help@widgets.example.")
    assert meta["filename"] == "widgets.md"
    assert meta["chunks"] >= 2
    assert ws.stats()["documents"] == 1
    assert ws.retriever.search("widgets cost")["results"][0]["filename"] == "widgets.md"

    meta2 = ws.ingest_bytes("widgets.md", b"# Widgets 2\n\nAnother doc.")
    assert meta2["doc_id"] != meta["doc_id"]

    assert ws.remove(meta["doc_id"]) is True
    assert ws.remove(meta["doc_id"]) is False
    assert len(ws.docs) == 1

    # persistence round-trip
    ws2 = Workspace(data_dir=tmp_path, load_samples=False)
    assert len(ws2.docs) == 1
    assert ws2.docs[0]["filename"] == "widgets.md"


def test_sample_corpus_loads(sample_ws):
    docs = sample_ws.list_documents()
    filenames = [d["filename"] for d in docs]
    assert len(docs) == 7
    assert "01-product-overview.md" in filenames
    assert "07-customer-feedback-q4.md" in filenames
    assert len(sample_ws.chunks) > 20
