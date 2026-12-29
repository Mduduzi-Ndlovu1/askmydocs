"""Workspace document store with JSON-backed index persistence."""
import json
import time
from datetime import datetime, timezone
from pathlib import Path

from .config import SAMPLE_DOCS_DIR
from .ingest import ALLOWED_EXTENSIONS, chunk_text, document_title, extract_text, slugify
from .retrieval import HybridRetriever


class Workspace:
    def __init__(self, data_dir, sample_docs_dir=None, load_samples: bool = True):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.index_path = self.data_dir / "index.json"
        self.sample_docs_dir = Path(sample_docs_dir) if sample_docs_dir else Path(SAMPLE_DOCS_DIR)
        self.docs: list[dict] = []
        self.chunks: list[dict] = []
        self.retriever = HybridRetriever([])
        if self.index_path.exists():
            try:
                self._load()
            except Exception:
                self.docs, self.chunks = [], []
        if not self.docs and load_samples:
            self._ingest_samples()
        self._rebuild(save=False)

    # ------------------------------------------------------------------ persistence
    def _load(self):
        data = json.loads(self.index_path.read_text(encoding="utf-8"))
        self.docs = data.get("docs", [])
        self.chunks = data.get("chunks", [])

    def save(self):
        payload = {"version": 1, "saved_at": datetime.now(timezone.utc).isoformat(), "docs": self.docs, "chunks": self.chunks}
        tmp = self.index_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.index_path)

    def _rebuild(self, save: bool = True):
        self.retriever = HybridRetriever(self.chunks)
        if save:
            self.save()

    # ------------------------------------------------------------------ ingestion
    def _ingest_samples(self):
        if not self.sample_docs_dir.exists():
            return
        for path in sorted(self.sample_docs_dir.iterdir()):
            if path.is_file() and path.suffix.lower() in ALLOWED_EXTENSIONS:
                try:
                    self._add_document(path.name, extract_text(path.name, path.read_bytes()), save=False)
                except Exception:
                    continue

    def _add_document(self, filename: str, text: str, save: bool = True) -> dict:
        stem = slugify(Path(filename).stem)
        doc_id = stem
        i = 2
        existing = {d["doc_id"] for d in self.docs}
        while doc_id in existing:
            doc_id = f"{stem}-{i}"
            i += 1
        title = document_title(text, filename)
        raw_chunks = chunk_text(text)
        if not raw_chunks:
            raise ValueError("Document produced no chunks")
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        for c in raw_chunks:
            self.chunks.append({
                "chunk_id": f"{doc_id}-{c['ordinal']:03d}",
                "doc_id": doc_id,
                "doc_title": title,
                "filename": filename,
                "section": c["section"],
                "ordinal": c["ordinal"],
                "text": c["text"],
            })
        meta = {"doc_id": doc_id, "filename": filename, "title": title, "chars": len(text), "chunks": len(raw_chunks), "added_at": now}
        self.docs.append(meta)
        if save:
            self._rebuild(save=True)
        return meta

    def ingest_bytes(self, filename: str, data: bytes) -> dict:
        filename = Path(filename or "upload.txt").name
        if len(data) == 0:
            raise ValueError("Uploaded file is empty")
        text = extract_text(filename, data)
        meta = self._add_document(filename, text)
        self._rebuild(save=True)
        return meta

    def remove(self, doc_id: str) -> bool:
        if not any(d["doc_id"] == doc_id for d in self.docs):
            return False
        self.docs = [d for d in self.docs if d["doc_id"] != doc_id]
        self.chunks = [c for c in self.chunks if c["doc_id"] != doc_id]
        self._rebuild(save=True)
        return True

    def reset_to_samples(self) -> int:
        self.docs, self.chunks = [], []
        self._ingest_samples()
        self._rebuild(save=True)
        return len(self.docs)

    # ------------------------------------------------------------------ views
    def list_documents(self) -> list[dict]:
        return sorted(self.docs, key=lambda d: d["filename"].lower())

    def stats(self) -> dict:
        return {"documents": len(self.docs), "chunks": len(self.chunks), "indexed_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
