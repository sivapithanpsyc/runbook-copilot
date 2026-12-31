"""Non-streaming grounded chat endpoint."""

import asyncio
import json
import logging
import time
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from opentelemetry import trace
from pydantic import BaseModel, Field, field_validator
from starlette.concurrency import run_in_threadpool
from starlette.responses import StreamingResponse

from app.api.dependencies import TenantIdentity, get_current_identity
from app.logging_config import request_id_var
from app.metrics import cache_lookups
from app.services.generation import (
    FALLBACK_ANSWER,
    GenerationProviderError,
    GenerationRateLimitError,
    GenerationTimeoutError,
    generate_answer,
)
from app.services.conversation import (
    list_conversations,
    load_conversation,
    load_history,
    save_exchange,
)
from app.services.observability import chat_trace_context


router = APIRouter()
logger = logging.getLogger("runbookcopilot")
tracer = trace.get_tracer(__name__)


def _sse(event: str, payload: dict[str, str]) -> str:
    return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    session_id: str | None = Field(default=None, min_length=1, max_length=64)
    document_ids: list[str] | None = Field(default=None)

    @field_validator("question")
    @classmethod
    def question_must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("question must not be blank")
        return value.strip()


class ChatResponse(BaseModel):
    answer: str


class ConversationSummary(BaseModel):
    session_id: str
    title: str
    updated_at: str
    message_count: int


class ConversationMessage(BaseModel):
    role: str
    content: str


class ConversationResponse(BaseModel):
    session_id: str
    messages: list[ConversationMessage]


@router.get("/chat/sessions", response_model=list[ConversationSummary])
async def get_conversations(
    request: Request,
    identity: TenantIdentity = Depends(get_current_identity),
) -> list[ConversationSummary]:
    session_factory = getattr(request.app.state, "session_factory", None)
    if session_factory is None:
        return []
    conversations = await run_in_threadpool(list_conversations, session_factory, identity[0])
    return [
        ConversationSummary(
            **{**conversation, "updated_at": conversation["updated_at"].isoformat()}
        )
        for conversation in conversations
    ]


@router.get("/chat/sessions/{session_id}", response_model=ConversationResponse)
async def get_conversation(
    session_id: str,
    request: Request,
    identity: TenantIdentity = Depends(get_current_identity),
) -> ConversationResponse:
    session_factory = getattr(request.app.state, "session_factory", None)
    if session_factory is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    messages = await run_in_threadpool(
        load_conversation, session_factory, identity[0], session_id
    )
    if not messages:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return ConversationResponse(session_id=session_id, messages=messages)


@router.post("/chat", response_model=ChatResponse)
async def chat(
    request: Request,
    body: ChatRequest,
    identity: TenantIdentity = Depends(get_current_identity),
) -> ChatResponse:
    retrieval = request.app.state.retrieval_service
    settings = request.app.state.settings
    with chat_trace_context(
        settings,
        tenant_id=identity[0],
        session_id=body.session_id,
        request_id=request_id_var.get(),
        route="chat",
    ):
        with tracer.start_as_current_span("rag.retrieve") as span:
            hits = await run_in_threadpool(
                retrieval.search,
                body.question,
                tenant_id=identity[0],
                document_ids=body.document_ids,
            )
            span.set_attribute("retrieval.hits", len(hits))

    top_score = hits[0].score if hits else None
    if top_score is None:
        logger.warning(
            "answer.fallback reason=no_hits min_score=%.4f",
            retrieval.min_score,
        )
        return ChatResponse(answer=FALLBACK_ANSWER)
    if top_score < retrieval.min_score:
        logger.warning(
            "answer.fallback reason=low_relevance top_score=%.4f min_score=%.4f",
            top_score,
            retrieval.min_score,
        )
        return ChatResponse(answer=FALLBACK_ANSWER)

    try:
        with chat_trace_context(
            settings,
            tenant_id=identity[0],
            session_id=body.session_id,
            request_id=request_id_var.get(),
            route="chat",
        ):
            with tracer.start_as_current_span("llm.chat") as span:
                span.set_attribute("gen_ai.operation.name", "chat")
                span.set_attribute("gen_ai.provider.name", settings.llm_model.split("/", 1)[0])
                span.set_attribute("gen_ai.request.model", settings.llm_model)
                answer = await generate_answer(
                    body.question,
                    hits,
                    model=settings.llm_model,
                    timeout_seconds=settings.llm_timeout_seconds,
                    capture_io=getattr(settings, "langfuse_capture_io", False),
                )
    except GenerationTimeoutError as exc:
        raise HTTPException(
            status_code=504,
            detail="The language model request timed out. Please retry.",
        ) from exc
    except GenerationRateLimitError as exc:
        raise HTTPException(
            status_code=503,
            detail="The language model provider is rate limiting requests. Please retry shortly.",
        ) from exc
    except GenerationProviderError as exc:
        raise HTTPException(
            status_code=502,
            detail="The language model request failed. Please retry later.",
        ) from exc

    return ChatResponse(answer=answer)


@router.post("/chat/stream")
async def chat_stream(
    request: Request,
    body: ChatRequest,
    identity: TenantIdentity = Depends(get_current_identity),
) -> StreamingResponse:
    session_id = body.session_id or uuid4().hex
    request_started = time.perf_counter()
    req_id = request_id_var.get()
    settings = request.app.state.settings
    session_factory = getattr(request.app.state, "session_factory", None)
    history = (
        await run_in_threadpool(
            load_history, session_factory, identity[0], session_id
        )
        if session_factory is not None
        else []
    )
    # Cached answers have no conversation context, so only use them on a new session.
    cached = None
    if not history:
        with chat_trace_context(
            settings,
            tenant_id=identity[0],
            session_id=session_id,
            request_id=req_id,
            route="chat_stream",
        ):
            with tracer.start_as_current_span("cache.lookup") as span:
                cached = await request.app.state.answer_cache.get(
                    identity[0], body.question, body.document_ids
                )
                span.set_attribute("cache.hit", cached is not None)

    if not history:
        cache_lookups.add(1, {"result": "hit" if cached is not None else "miss"})

    if cached is not None:
        async def replay_cached_answer():
            yield _sse("token", {"text": cached["answer"]})
            for citation in cached["citations"]:
                yield _sse("citation", citation)
            if session_factory is not None:
                await run_in_threadpool(
                    save_exchange,
                    session_factory,
                    identity[0],
                    session_id,
                    body.question,
                    cached["answer"],
                )
            yield _sse(
                "done",
                {"request_id": req_id, "session_id": session_id},
            )

        return StreamingResponse(
            replay_cached_answer(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    async def event_stream():
        context_token = request_id_var.set(req_id)
        final_state = {}
        answer_sent = False
        logger.info("stream.start")

        try:
            initial_state = {
                "question": body.question,
                "tenant_id": identity[0],
                "session_id": session_id,
                "history": history,
                "document_ids": body.document_ids
            }
            try:
                with chat_trace_context(
                    settings,
                    tenant_id=identity[0],
                    session_id=session_id,
                    request_id=req_id,
                    route="chat_stream",
                ):
                    async for mode, chunk in request.app.state.chat_graph.astream(
                        initial_state,
                        stream_mode=["custom", "values"],
                    ):
                        if mode == "custom" and chunk.get("type") == "token":
                            yield _sse("token", {"text": chunk["text"]})
                            answer_sent = True
                        elif mode == "values":
                            final_state = chunk
            except (
                GenerationTimeoutError,
                GenerationRateLimitError,
                GenerationProviderError,
            ) as exc:
                if isinstance(exc, GenerationTimeoutError):
                    message = "The language model request timed out. Please retry."
                elif isinstance(exc, GenerationRateLimitError):
                    message = "The language model provider is rate limiting requests. Please retry shortly."
                else:
                    message = "The language model request failed. Please retry later."
                logger.error("stream.error reason=%s", type(exc).__name__)
                yield _sse("error", {"message": message})
                return

            answer = final_state.get("answer", FALLBACK_ANSWER)
            if not answer_sent:
                yield _sse("token", {"text": answer})

            citations = final_state.get("citations", [])
            for citation in citations:
                yield _sse("citation", citation)

            if final_state.get("decision") == "respond":
                await request.app.state.answer_cache.set(
                    identity[0],
                    body.question,
                    {"answer": answer, "citations": citations},
                    body.document_ids,
                )

            if session_factory is not None:
                await run_in_threadpool(
                    save_exchange,
                    session_factory,
                    identity[0],
                    session_id,
                    body.question,
                    answer,
                )

            logger.info(
                "graph.complete path=%s total_ms=%.2f citations=%d",
                final_state.get("path", "unknown"),
                (time.perf_counter() - request_started) * 1000,
                len(citations),
            )
            yield _sse(
                "done",
                {"request_id": req_id, "session_id": session_id},
            )
        except asyncio.CancelledError:
            logger.info("stream.client_disconnected")
            raise
        finally:
            request_id_var.reset(context_token)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
