import logging
import time
from contextlib import asynccontextmanager
from urllib.parse import urlsplit, urlunsplit
from uuid import uuid4
from redis.asyncio import Redis
from redis.exceptions import RedisError
from app.graph.workflow import build_chat_graph
from fastapi.middleware.cors import CORSMiddleware
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor

from fastapi import FastAPI
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.api.routes.documents import router as documents_router
from app.api.routes.chat import router as chat_router
from app.api.routes.auth import router as auth_router
from app.config import get_settings
from app.db.session import initialize_database, make_engine
from app.logging_config import configure_logging, request_id_var
from app.services.embeddings import get_embedding_service
from app.services.retrieval import get_retrieval_service
from app.services.cache import AnswerCache
from app.telemetry import setup_telemetry

logger = logging.getLogger("runbookcopilot")


class RequestLoggingMiddleware:
    """ASGI middleware that keeps request context through streamed responses."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        req_id = uuid4().hex[:12]
        token = request_id_var.set(req_id)
        scope.setdefault("state", {})["request_id"] = req_id
        started_at = time.perf_counter()
        status_code = 500
        logger.info("request.start route=%s", scope.get("path", ""))

        async def send_with_request_id(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                headers = list(message.get("headers", []))
                if not any(name.lower() == b"x-request-id" for name, _ in headers):
                    headers.append((b"x-request-id", req_id.encode("ascii")))
                message = {**message, "headers": headers}
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        finally:
            took_ms = (time.perf_counter() - started_at) * 1000
            logger.info("request.done status=%d took_ms=%.2f", status_code, took_ms)
            request_id_var.reset(token)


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
    app.state.settings = settings
    database_engine = make_engine(settings.database_url)
    if not settings.otel_sdk_disabled:
        SQLAlchemyInstrumentor().instrument(engine=database_engine)
    app.state.db_engine = database_engine
    app.state.session_factory = initialize_database(database_engine)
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
    app.state.chat_graph = build_chat_graph(
        retrieval_service,
        settings,
        min_score=settings.min_score,
    )
    app.state.redis = Redis.from_url(settings.redis_url, decode_responses=True)
    app.state.answer_cache = AnswerCache(
        app.state.redis,
        settings.cache_ttl_seconds,
    )
    try:
        await app.state.redis.ping()
    except RedisError as exc:
        logger.warning("cache.unavailable error=%s", type(exc).__name__)
    try:
        yield
    finally:
        retrieval_service.close()
        get_retrieval_service.cache_clear()
        database_engine.dispose()
        await app.state.redis.aclose()
        telemetry_runtime = getattr(app.state, "telemetry_runtime", None)
        if telemetry_runtime is not None:
            try:
                telemetry_runtime.shutdown()
            except Exception as exc:
                logger.warning("telemetry.shutdown_failed error_type=%s", type(exc).__name__)
        logger.info("app.shutdown")


app = FastAPI(title="RunbookCopilot", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["Authorization", "Content-Type", "ngrok-skip-browser-warning"],
)
app.add_middleware(RequestLoggingMiddleware)
app.include_router(documents_router)
app.include_router(chat_router)
app.include_router(auth_router)
app.state.telemetry_runtime = setup_telemetry(app, get_settings())


@app.get("/health")
async def health_check() -> dict[str, str]:
    return {"status": "ok", "service": "runbook-copilot"}
