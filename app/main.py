import logging
import time
from contextlib import asynccontextmanager
from urllib.parse import urlsplit, urlunsplit
from uuid import uuid4

from fastapi import FastAPI, Request
from starlette.responses import Response

from app.config import get_settings
from app.logging_config import configure_logging, request_id_var
from app.services.embeddings import get_embedding_service
from app.services.retrieval import get_retrieval_service


def _safe_url(url: str) -> str:
    """Return a URL with any embedded username or password removed."""

    parsed = urlsplit(url)
    if parsed.hostname is None:
        return "<configured>"

    host = parsed.hostname
    if parsed.port is not None:
        host = f"{host}:{parsed.port}"
    return urlunsplit((parsed.scheme, host, parsed.path, "", ""))


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger = configure_logging()
    settings = get_settings()
    logger.info(
        "app.startup env=%s llm_model=%s embedding_model=%s dim=%d "
        "top_k=%d min_score=%.4f database_url=%s qdrant_url=%s redis_url=%s",
        settings.app_env,
        settings.llm_model,
        settings.embedding_model,
        settings.embedding_dimension,
        settings.top_k,
        settings.min_score,
        _safe_url(settings.database_url),
        _safe_url(settings.qdrant_url),
        _safe_url(settings.redis_url),
    )
    app.state.embedding_service = get_embedding_service(
        settings.embedding_model,
        settings.embedding_dimension,
    )
    retrieval_service = get_retrieval_service()
    retrieval_service.ensure_collection()
    app.state.retrieval_service = retrieval_service
    try:
        yield
    finally:
        retrieval_service.close()
        get_retrieval_service.cache_clear()
        logger.info("app.shutdown")


app = FastAPI(title="RunbookCopilot", version="0.1.0", lifespan=lifespan)
logger = logging.getLogger("runbookcopilot")


@app.middleware("http")
async def log_requests(request: Request, call_next) -> Response:
    req_id = uuid4().hex[:12]
    token = request_id_var.set(req_id)
    started_at = time.perf_counter()
    status_code = 500

    logger.info("request.start route=%s", request.url.path)
    try:
        response = await call_next(request)
        status_code = response.status_code
        response.headers["X-Request-ID"] = req_id
        return response
    finally:
        took_ms = round((time.perf_counter() - started_at) * 1000, 2)
        logger.info("request.done status=%d took_ms=%.2f", status_code, took_ms)
        request_id_var.reset(token)


@app.get("/health")
async def health_check() -> dict[str, str]:
    return {"status": "ok", "service": "runbook-copilot"}
