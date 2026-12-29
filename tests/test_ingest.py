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
