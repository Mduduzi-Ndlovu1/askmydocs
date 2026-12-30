"""FastAPI application: enterprise REST API + static web UI."""
from __future__ import annotations

import logging
import re
import time
import uuid
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.responses import Response

from . import __version__, config
from .config import Settings
from .jev_router import build_router
from .llm import LLMError, OllamaClient
from .rag import answer_question
from .security import (
    AuditLog,
    JsonlLog,
    Metrics,
    RateLimiter,
    apply_security_headers,
    authenticate_api_request,
    clean_label,
    clean_text,
    configure_logging,
    extract_api_key,
    key_fingerprint,
    log_json,
    resolve_client_ip,
    sanitize_request_id,
    sha256_text,
    utc_now,
)
from .store import Workspace

ROOT = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT / "web"

PUBLIC_API_PATHS = {"/api/health", "/api/ready"}
# Visitor endpoints that are public (per-IP rate limited) when ASKMYDOCS_DEMO_MODE=true.
# Mutating handlers (upload/delete/reset) return 403 in demo mode.
DEMO_PUBLIC_PATHS = {"/api/ask", "/api/route", "/api/feedback", "/api/documents", "/api/reset"}
KNOWN_API_PATHS = {
    "/api/health", "/api/ready", "/api/documents", "/api/reset",
    "/api/ask", "/api/route", "/api/feedback", "/api/metrics", "/api/audit",
}
MAX_FILENAME_CHARS = 120

OPENAPI_TAGS = [
    {"name": "system", "description": "Liveness, readiness and capability discovery (public)."},
    {"name": "documents", "description": "Workspace document management. Requires an API key when auth is enabled."},
    {"name": "qa", "description": "Grounded question answering and jev question routing."},
    {"name": "feedback", "description": "Answer feedback capture (questions are hashed, never stored raw)."},
    {"name": "admin", "description": "Metrics and audit trail (admin key required when configured)."},
]

OPENAPI_DESCRIPTION = (
    "AskMyDocs answers questions strictly from indexed documents with numbered citations, "
    "refusal on unsupported questions and layered prompt-injection guardrails.\n\n"
    "**Authentication** — when `ASKMYDOCS_API_KEYS` is configured, send `X-API-Key: <key>` or "
    "`Authorization: Bearer <key>` on every `/api/*` route except `/api/health` and `/api/ready`. "
    "`/api/metrics` and `/api/audit` require the admin key (`ASKMYDOCS_ADMIN_KEY`, defaulting to the "
    "first API key) via `X-Admin-Key` or `X-API-Key`.\n\n"
    "**Rate limiting** — non-public `/api/*` routes are limited per key/IP "
    "(`ASKMYDOCS_RATE_LIMIT_PER_MINUTE`) with `X-RateLimit-*` headers and HTTP 429 + `Retry-After`."
)

ACCESS_LOGGER = logging.getLogger("askmydocs.access")
APP_LOGGER = logging.getLogger("askmydocs.app")


class AskRequest(BaseModel):
    question: str = Field(min_length=2, max_length=config.MAX_QUESTION_CHARS, examples=["What does the Growth plan cost per agent per month on annual billing?"])
    model: str | None = Field(default=None, max_length=100)
    top_k: int | None = Field(default=None, ge=1, le=10)


class FeedbackRequest(BaseModel):
    rating: Literal["up", "down"]
    question: str | None = Field(default=None, max_length=config.MAX_QUESTION_CHARS)
    intent: str | None = Field(default=None, max_length=40)
    model: str | None = Field(default=None, max_length=80)
    request_id: str | None = Field(default=None, max_length=80)
    comment: str | None = Field(default=None, max_length=500)


def sanitize_filename(name: str | None) -> str:
    """Strip paths, control characters and excess length from an uploaded filename."""
    raw = (name or "upload.txt").replace("\x00", "")
    raw = raw.replace("\\", "/").split("/")[-1]
    raw = re.sub(r"[\x00-\x1f\x7f]", "", raw).strip().strip(".")
    if not raw:
        raw = "upload.txt"
    if len(raw) > MAX_FILENAME_CHARS:
        stem, dot, ext = raw.rpartition(".")
        if dot and ext and len(ext) <= 8:
            keep = MAX_FILENAME_CHARS - len(ext) - 1
            raw = (stem[:keep] or "upload") + "." + ext
        else:
            raw = raw[:MAX_FILENAME_CHARS]
    return raw


def rate_limit_key(request: Request, settings) -> str:
    provided = extract_api_key(request.headers) or (request.headers.get("x-admin-key") or "").strip()
    if provided:
        return "key:" + key_fingerprint(provided)
    return "ip:" + resolve_client_ip(request, settings.trust_proxy_headers)


def metrics_route_template(request: Request, path: str) -> str:
    if not path.startswith("/api/"):
        return path if path in ("/", "/index.html") else "/static"
    route = request.scope.get("route")
    template = getattr(route, "path", None)
    if isinstance(template, str) and template.startswith("/api/"):
        return template
    # Auth / rate-limit responses are produced before routing; map known paths explicitly
    # so metrics keep a low-cardinality, meaningful route label.
    if path.startswith("/api/documents/") and len(path) > len("/api/documents/"):
        return "/api/documents/{doc_id}"
    if path in KNOWN_API_PATHS:
        return path
    return "/api/unmatched"


def create_app(data_dir=None, llm=None, sample_docs_dir=None, load_samples: bool = True,
               settings: Settings | None = None, router=None) -> FastAPI:
    settings = settings or Settings.from_env()
    if data_dir is not None:
        settings = replace(settings, data_dir=Path(data_dir), log_dir=Path(data_dir) / "logs")
    if sample_docs_dir is not None:
        settings = replace(settings, sample_docs_dir=Path(sample_docs_dir))
    if settings.demo_mode and sample_docs_dir is None:
        # The public demo always serves the read-only portfolio corpus.
        settings = replace(settings, sample_docs_dir=Path(settings.demo_docs_dir))
    if settings.log_dir is None:
        settings = replace(settings, log_dir=settings.data_dir / "logs")

    configure_logging(settings.log_level)
    warnings = settings.validate()
    for warning in warnings:
        log_json(APP_LOGGER, "config_warning", message=warning)

    workspace = Workspace(settings.data_dir, settings.sample_docs_dir, load_samples=load_samples)
    if settings.demo_mode:
        # Never serve a stale index: refresh the public corpus on every startup.
        workspace.reset_to_samples()
    client = llm or OllamaClient(settings.ollama_url, settings.default_model, settings.llm_timeout)
    question_router = router or build_router(settings)
    metrics = Metrics()
    audit = AuditLog(settings.effective_log_dir / "audit.jsonl", max_bytes=settings.audit_max_bytes)
    feedback_log = JsonlLog(settings.effective_log_dir / "feedback.jsonl", max_bytes=settings.audit_max_bytes)
    rate_limiter = RateLimiter(settings.rate_limit_per_minute, 60.0)
    Path(settings.effective_log_dir).mkdir(parents=True, exist_ok=True)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        log_json(APP_LOGGER, "startup", version=__version__, environment=settings.environment,
                 auth_enabled=settings.auth_enabled, rate_limit_per_minute=settings.rate_limit_per_minute,
                 router_engine=question_router.engine, documents=len(workspace.docs), chunks=len(workspace.chunks))
        yield
        log_json(APP_LOGGER, "shutdown", version=__version__)

    app = FastAPI(
        title="AskMyDocs",
        version=__version__,
        description=OPENAPI_DESCRIPTION,
        openapi_tags=OPENAPI_TAGS,
        lifespan=lifespan,
        contact={"name": "AskMyDocs"},
        license_info={"name": "MIT License", "url": "https://opensource.org/licenses/MIT"},
    )
    app.state.settings = settings
    app.state.workspace = workspace
    app.state.llm = client
    app.state.router = question_router
    app.state.metrics = metrics
    app.state.audit = audit
    app.state.feedback_log = feedback_log
    app.state.rate_limiter = rate_limiter

    # ------------------------------------------------------------------ middleware
    @app.middleware("http")
    async def enterprise_middleware(request: Request, call_next):
        started = time.perf_counter()
        path = request.url.path
        method = request.method
        request_id = sanitize_request_id(request.headers.get("x-request-id")) or uuid.uuid4().hex
        request.state.request_id = request_id
        request.state.actor = "anonymous"

        is_api = path.startswith("/api/")
        public_api = path in PUBLIC_API_PATHS
        rate_headers: dict[str, str] = {}
        response: Response | None = None

        if is_api and not public_api and method != "OPTIONS":
            # 1. Rate limit first so brute-force auth attempts and expensive calls are bounded.
            allowed, remaining, reset_after = rate_limiter.check(rate_limit_key(request, settings))
            limit = rate_limiter.limit
            if not allowed:
                metrics.inc("security.rate_limited")
                response = JSONResponse(
                    {"detail": "Rate limit exceeded. Retry later.", "request_id": request_id,
                     "retry_after_seconds": reset_after},
                    status_code=429,
                    headers={
                        "Retry-After": str(reset_after),
                        "X-RateLimit-Limit": str(limit),
                        "X-RateLimit-Remaining": "0",
                        "X-RateLimit-Reset": str(reset_after),
                    },
                )
            else:
                rate_headers = {
                    "X-RateLimit-Limit": str(limit),
                    "X-RateLimit-Remaining": str(remaining),
                    "X-RateLimit-Reset": str(reset_after),
                }
                demo_public = settings.demo_mode and (
                    path in DEMO_PUBLIC_PATHS or path.startswith("/api/documents/")
                )
                if demo_public:
                    # Public read-only demo: visitor endpoints are open and per-IP rate limited.
                    request.state.actor = "demo-visitor"
                else:
                    actor, error_status, error_detail = authenticate_api_request(request, settings)
                    if error_status is not None:
                        metrics.inc("security.auth_failures")
                        headers = {"WWW-Authenticate": "Bearer"} if error_status == 401 else None
                        response = JSONResponse(
                            {"detail": error_detail, "request_id": request_id},
                            status_code=error_status, headers=headers,
                        )
                    else:
                        request.state.actor = actor or "anonymous"

        if response is None:
            response = await call_next(request)

        duration_ms = round((time.perf_counter() - started) * 1000, 2)
        actor = getattr(request.state, "actor", "anonymous")
        is_https = request.url.scheme == "https" or request.headers.get("x-forwarded-proto", "").lower() == "https"

        response.headers["X-Request-ID"] = request_id
        response.headers["X-Process-Time-Ms"] = f"{duration_ms:.2f}"
        for name, value in rate_headers.items():
            if name not in response.headers:
                response.headers[name] = value
        apply_security_headers(response.headers, path, is_https=is_https)

        route_template = metrics_route_template(request, path)
        metrics.record_request(method, route_template, response.status_code, duration_ms)
        log_json(
            ACCESS_LOGGER, "request", request_id=request_id, method=method, path=path,
            route=route_template, status=response.status_code, duration_ms=duration_ms,
            actor=actor, client=resolve_client_ip(request, settings.trust_proxy_headers),
        )
        return response

    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(settings.cors_origins),
            allow_credentials=False,
            allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type", "X-API-Key", "X-Admin-Key", "X-Request-ID"],
            expose_headers=["X-Request-ID", "X-Process-Time-Ms", "X-RateLimit-Limit",
                            "X-RateLimit-Remaining", "X-RateLimit-Reset", "Retry-After"],
            max_age=600,
        )

    # ------------------------------------------------------------------ error handlers
    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException):
        return JSONResponse(
            {"detail": exc.detail, "request_id": getattr(request.state, "request_id", None)},
            status_code=exc.status_code,
            headers=getattr(exc, "headers", None),
        )

    # ------------------------------------------------------------------ system routes
    @app.get("/api/health", tags=["system"], summary="Liveness and capability discovery",
             openapi_extra={"security": []})
    def health():
        models = client.list_models() if hasattr(client, "list_models") else []
        return {
            "status": "ok",
            "service": "askmydocs",
            "version": __version__,
            "environment": settings.environment,
            "ollama_url": settings.ollama_url,
            "default_model": getattr(client, "default_model", settings.default_model),
            "models": models,
            "ollama_available": bool(models),
            "documents": len(workspace.docs),
            "chunks": len(workspace.chunks),
            "auth_enabled": settings.auth_enabled,
            "auth_mode": "demo" if settings.demo_mode else ("api_key" if settings.auth_enabled else "open"),
            "demo_mode": settings.demo_mode,
            "sales_mode": settings.sales_mode,
            "rate_limit_per_minute": settings.rate_limit_per_minute,
            "router": question_router.info(),
            "features": {"feedback": True, "audit": True, "metrics": True, "jev_router": True,
                         "openapi_docs": True, "demo_mode": settings.demo_mode},
        }

    @app.get("/api/ready", tags=["system"], summary="Readiness probe (200 when able to answer)",
             openapi_extra={"security": []})
    def ready():
        if hasattr(client, "list_models"):
            llm_ok = bool(client.list_models())
        elif hasattr(client, "is_available"):
            llm_ok = bool(client.is_available())
        else:
            llm_ok = False
        checks = {
            "workspace_loaded": bool(workspace.docs) and bool(workspace.chunks),
            "retriever_ready": bool(getattr(workspace.retriever, "chunks", None)),
            "llm_available": llm_ok,
            "router_ready": question_router is not None,
        }
        ok = all(checks.values())
        return JSONResponse(
            {"status": "ready" if ok else "not_ready", "version": __version__, "checks": checks,
             "documents": len(workspace.docs), "chunks": len(workspace.chunks),
             "router_engine": question_router.engine},
            status_code=200 if ok else 503,
        )

    # ------------------------------------------------------------------ documents
    @app.get("/api/documents", tags=["documents"], summary="List indexed documents")
    def list_documents():
        return {"documents": workspace.list_documents(), "stats": workspace.stats()}

    @app.post("/api/documents", status_code=201, tags=["documents"], summary="Upload a document (.md, .txt, .pdf)")
    async def upload_document(request: Request, file: UploadFile = File(...)):
        actor = getattr(request.state, "actor", "anonymous")
        request_id = getattr(request.state, "request_id", None)
        if settings.demo_mode:
            raise HTTPException(status_code=403, detail="Uploads are disabled in the public demo.")
        filename = sanitize_filename(file.filename)
        if len(workspace.docs) >= settings.max_documents:
            metrics.inc("documents.upload_rejected")
            audit.record("document_upload", actor, request_id, outcome="rejected", filename=filename, reason="max_documents")
            raise HTTPException(status_code=409, detail=f"Document limit reached ({settings.max_documents})")
        data = await file.read(settings.max_upload_bytes + 1)
        if len(data) > settings.max_upload_bytes:
            metrics.inc("documents.upload_rejected")
            audit.record("document_upload", actor, request_id, outcome="rejected", filename=filename, reason="too_large")
            raise HTTPException(status_code=413, detail=f"File too large (max {max(1, settings.max_upload_bytes // (1024 * 1024))} MB)")
        try:
            meta = workspace.ingest_bytes(filename, data)
        except ValueError as exc:
            metrics.inc("documents.upload_rejected")
            audit.record("document_upload", actor, request_id, outcome="rejected", filename=filename, reason=str(exc)[:120])
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        metrics.inc("documents.uploaded")
        audit.record("document_upload", actor, request_id, document_id=meta["doc_id"],
                     filename=meta["filename"], chunks=meta["chunks"])
        return {"document": meta, "stats": workspace.stats()}

    @app.delete("/api/documents/{doc_id}", tags=["documents"], summary="Remove a document and re-index")
    def delete_document(doc_id: str, request: Request):
        actor = getattr(request.state, "actor", "anonymous")
        request_id = getattr(request.state, "request_id", None)
        if settings.demo_mode:
            raise HTTPException(status_code=403, detail="Document changes are disabled in the public demo.")
        if not workspace.remove(doc_id):
            raise HTTPException(status_code=404, detail="Document not found")
        metrics.inc("documents.deleted")
        audit.record("document_delete", actor, request_id, document_id=doc_id)
        return {"deleted": doc_id, "stats": workspace.stats()}

    @app.post("/api/reset", tags=["documents"], summary="Restore the bundled sample documents")
    def reset_documents(request: Request):
        actor = getattr(request.state, "actor", "anonymous")
        request_id = getattr(request.state, "request_id", None)
        if settings.demo_mode:
            raise HTTPException(status_code=403, detail="Resetting the workspace is disabled in the public demo.")
        count = workspace.reset_to_samples()
        metrics.inc("documents.resets")
        audit.record("documents_reset", actor, request_id, documents=count)
        return {"documents": count, "stats": workspace.stats()}

    # ------------------------------------------------------------------ qa
    @app.post("/api/route", tags=["qa"], summary="Classify a question with the jev router (no LLM call)")
    def route_question(payload: AskRequest, request: Request):
        actor = getattr(request.state, "actor", "anonymous")
        request_id = getattr(request.state, "request_id", None)
        started = time.perf_counter()
        decision = question_router.route(payload.question)
        route_meta = decision.to_dict()
        metrics.record_route(decision.intent, decision.engine)
        audit.record("route", actor, request_id, intent=decision.intent, engine=decision.engine,
                     confidence=decision.confidence, question_sha256=sha256_text(payload.question)[:16])
        log_json(APP_LOGGER, "route", request_id=request_id, actor=actor, **{
            "intent": decision.intent, "engine": decision.engine, "confidence": decision.confidence,
            "latency_ms": round((time.perf_counter() - started) * 1000, 2),
        })
        return {**route_meta, "request_id": request_id, "question_sha256": sha256_text(payload.question)[:16]}

    @app.post("/api/ask", tags=["qa"], summary="Ask a grounded question (cited or refused)")
    def ask(payload: AskRequest, request: Request):
        actor = getattr(request.state, "actor", "anonymous")
        request_id = getattr(request.state, "request_id", None)
        question_hash = sha256_text(payload.question)[:16]
        try:
            result = answer_question(
                payload.question,
                workspace.retriever,
                client,
                model=payload.model,
                top_k=payload.top_k or settings.top_k,
                documents=workspace.list_documents(),
                router=question_router,
                sales_fallback=settings.sales_mode,
            )
        except LLMError as exc:
            metrics.inc("llm.errors")
            metrics.inc("ask.errors")
            audit.record("ask", actor, request_id, outcome="error", question_sha256=question_hash,
                         question_chars=len(payload.question), error=str(exc)[:160])
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        route = result.get("route") or {}
        intent = str(route.get("intent") or ("prompt_injection" if result.get("flagged") else "knowledge"))
        engine = str(route.get("engine") or "unknown")
        result["request_id"] = request_id
        metrics.record_ask(intent, engine, bool(result.get("refused")), bool(result.get("grounded")),
                           bool(result.get("flagged")), float(result.get("latency_ms") or 0.0))
        audit.record("ask", actor, request_id, intent=intent, engine=engine,
                     confidence=route.get("confidence"), refused=bool(result.get("refused")),
                     grounded=bool(result.get("grounded")), flagged=bool(result.get("flagged")),
                     meta=bool(result.get("meta")), model=result.get("model"),
                     latency_ms=result.get("latency_ms"), question_sha256=question_hash,
                     question_chars=len(payload.question))
        log_json(
            APP_LOGGER, "ask", request_id=request_id, actor=actor, intent=intent, engine=engine,
            route_confidence=route.get("confidence"), refused=bool(result.get("refused")),
            grounded=bool(result.get("grounded")), flagged=bool(result.get("flagged")),
            meta=bool(result.get("meta")), model=result.get("model"), latency_ms=result.get("latency_ms"),
            llm_latency_ms=result.get("llm_latency_ms"), retrieved_count=result.get("retrieved_count"),
            question_chars=len(payload.question), question_sha256=question_hash,
        )
        return JSONResponse(result)

    # ------------------------------------------------------------------ feedback
    @app.post("/api/feedback", status_code=201, tags=["feedback"], summary="Record answer feedback")
    def submit_feedback(payload: FeedbackRequest, request: Request):
        actor = getattr(request.state, "actor", "anonymous")
        request_id = getattr(request.state, "request_id", None)
        entry = {
            "timestamp": utc_now(),
            "feedback_id": uuid.uuid4().hex[:12],
            "rating": payload.rating,
            "actor": actor,
            "request_id": payload.request_id or request_id,
            "intent": clean_label(payload.intent),
            "model": clean_label(payload.model, 80),
            "question_sha256": sha256_text(payload.question)[:16] if payload.question else None,
            "comment": clean_text(payload.comment, 500),
        }
        feedback_log.append(entry)
        metrics.record_feedback(payload.rating)
        audit.record("feedback", actor, request_id, feedback_id=entry["feedback_id"], rating=payload.rating)
        return {"ok": True, "feedback": {k: entry[k] for k in ("feedback_id", "rating", "timestamp")}}

    # ------------------------------------------------------------------ admin
    @app.get("/api/metrics", tags=["admin"], summary="Service metrics snapshot (admin key required)",
             openapi_extra={"security": [{"AdminKey": []}, {"ApiKeyAuth": []}, {"BearerAuth": []}]})
    def get_metrics():
        return {
            "service": "askmydocs",
            "version": __version__,
            "environment": settings.environment,
            "timestamp": utc_now(),
            "metrics": metrics.snapshot(workspace_stats=workspace.stats()),
            "router": question_router.info(),
        }

    @app.get("/api/audit", tags=["admin"], summary="Recent privacy-preserving audit entries (admin key required)",
             openapi_extra={"security": [{"AdminKey": []}, {"ApiKeyAuth": []}, {"BearerAuth": []}]})
    def get_audit(limit: int = Query(default=50, ge=1, le=500)):
        entries = audit.recent(limit=limit)
        return {"count": len(entries), "entries": entries, "log": "audit.jsonl"}

    # ------------------------------------------------------------------ OpenAPI security scheme
    def custom_openapi():
        if app.openapi_schema:
            return app.openapi_schema
        schema = get_openapi(
            title=app.title, version=app.version, description=app.description,
            routes=app.routes, tags=OPENAPI_TAGS,
            contact=app.contact, license_info=app.license_info,
        )
        components = schema.setdefault("components", {})
        components.setdefault("securitySchemes", {}).update({
            "ApiKeyAuth": {"type": "apiKey", "in": "header", "name": "X-API-Key",
                           "description": "Workspace API key configured via ASKMYDOCS_API_KEYS."},
            "BearerAuth": {"type": "http", "scheme": "bearer",
                           "description": "The same API key sent as Authorization: Bearer <key>."},
            "AdminKey": {"type": "apiKey", "in": "header", "name": "X-Admin-Key",
                         "description": "Admin key (ASKMYDOCS_ADMIN_KEY; defaults to the first API key)."},
        })
        schema["security"] = [{"ApiKeyAuth": []}, {"BearerAuth": []}]
        app.openapi_schema = schema
        return schema

    app.openapi = custom_openapi  # type: ignore[method-assign]

    if WEB_DIR.exists():
        app.mount("/", StaticFiles(directory=str(WEB_DIR), html=True), name="web")
    return app


app = create_app()
