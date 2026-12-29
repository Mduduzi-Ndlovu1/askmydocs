"""FastAPI application: REST API + static web UI."""
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import config
from .llm import LLMError, OllamaClient
from .rag import answer_question
from .store import Workspace

ROOT = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT / "web"


class AskRequest(BaseModel):
    question: str = Field(min_length=2, max_length=config.MAX_QUESTION_CHARS)
    model: str | None = None
    top_k: int | None = Field(default=None, ge=1, le=10)


def create_app(data_dir=None, llm=None, sample_docs_dir=None, load_samples: bool = True) -> FastAPI:
    app = FastAPI(title="AskMyDocs", version="1.0.0", description="Grounded RAG answers with citations and guardrails")
    workspace = Workspace(data_dir or config.DATA_DIR, sample_docs_dir or config.SAMPLE_DOCS_DIR, load_samples=load_samples)
    client = llm or OllamaClient(config.OLLAMA_URL, config.DEFAULT_MODEL, config.LLM_TIMEOUT)
    app.state.workspace = workspace
    app.state.llm = client

    @app.get("/api/health")
    def health():
        models = client.list_models() if hasattr(client, "list_models") else []
        return {
            "status": "ok",
            "ollama_url": config.OLLAMA_URL,
            "default_model": getattr(client, "default_model", config.DEFAULT_MODEL),
            "models": models,
            "ollama_available": bool(models),
            "documents": len(workspace.docs),
            "chunks": len(workspace.chunks),
        }

    @app.get("/api/documents")
    def list_documents():
        return {"documents": workspace.list_documents(), "stats": workspace.stats()}

    @app.post("/api/documents", status_code=201)
    async def upload_document(file: UploadFile = File(...)):
        data = await file.read()
        if len(data) > config.MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail=f"File too large (max {config.MAX_UPLOAD_BYTES // (1024 * 1024)} MB)")
        try:
            meta = workspace.ingest_bytes(file.filename or "upload.txt", data)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"document": meta, "stats": workspace.stats()}

    @app.delete("/api/documents/{doc_id}")
    def delete_document(doc_id: str):
        if not workspace.remove(doc_id):
            raise HTTPException(status_code=404, detail="Document not found")
        return {"deleted": doc_id, "stats": workspace.stats()}

    @app.post("/api/reset")
    def reset_documents():
        count = workspace.reset_to_samples()
        return {"documents": count, "stats": workspace.stats()}

    @app.post("/api/ask")
    def ask(payload: AskRequest):
        try:
            result = answer_question(
                payload.question,
                workspace.retriever,
                client,
                model=payload.model,
                top_k=payload.top_k or config.TOP_K,
            )
        except LLMError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return JSONResponse(result)

    if WEB_DIR.exists():
        app.mount("/", StaticFiles(directory=str(WEB_DIR), html=True), name="web")
    return app


app = create_app()
