"""Non-streaming grounded chat endpoint."""

import asyncio
import json
import logging
import re
import time

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator
from starlette.concurrency import run_in_threadpool
from starlette.responses import StreamingResponse

from app.api.dependencies import TenantIdentity, get_current_identity
from app.logging_config import request_id_var
from app.services.generation import (
    FALLBACK_ANSWER,
    GenerationProviderError,
    GenerationRateLimitError,
    GenerationTimeoutError,
    generate_answer,
    stream_answer,
)
from app.services.retrieval import SearchHit


router = APIRouter()
logger = logging.getLogger("runbookcopilot")
_CHUNK_CITATION_RE = re.compile(r"[^\[\]\r\n]+#\d+")


def _sse(event: str, payload: dict[str, str]) -> str:
    return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


class _CitationFilter:
    """Keep only inline chunk references that belong to the retrieved hits."""

    def __init__(self, hits: list[SearchHit]):
        self.hits = {
            f"{hit.source_name}#{hit.chunk_index}": hit
            for hit in hits
        }
        self.pending = ""
        self.cited_ids: list[str] = []

    def feed(self, text: str) -> str:
        value = self.pending + text
        self.pending = ""
        output: list[str] = []
        cursor = 0

        while cursor < len(value):
            opening = value.find("[", cursor)
            if opening < 0:
                output.append(value[cursor:])
                break
            output.append(value[cursor:opening])
            closing = value.find("]", opening + 1)
            if closing < 0:
                candidate = value[opening:]
                if len(candidate) > 256:
                    output.append(candidate[:-256])
                    self.pending = candidate[-256:]
                else:
                    self.pending = candidate
                break

            chunk_id = value[opening + 1 : closing]
            if _CHUNK_CITATION_RE.fullmatch(chunk_id):
                if chunk_id in self.hits:
                    output.append(value[opening : closing + 1])
                    if chunk_id not in self.cited_ids:
                        self.cited_ids.append(chunk_id)
                else:
                    logger.warning(
                        "citation.invalid chunk_id=%s reason=not_retrieved",
                        json.dumps(chunk_id, ensure_ascii=True),
                    )
            else:
                output.append(value[opening : closing + 1])
            cursor = closing + 1

        return "".join(output)

    def finish(self) -> str:
        pending = self.pending
        self.pending = ""
        return pending


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)

    @field_validator("question")
    @classmethod
    def question_must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("question must not be blank")
        return value.strip()


class ChatResponse(BaseModel):
    answer: str


@router.post("/chat", response_model=ChatResponse)
async def chat(
    request: Request,
    body: ChatRequest,
    identity: TenantIdentity = Depends(get_current_identity),
) -> ChatResponse:
    retrieval = request.app.state.retrieval_service
    settings = request.app.state.settings
    hits = await run_in_threadpool(
        retrieval.search,
        body.question,
        tenant_id=identity[0],
    )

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
        answer = await generate_answer(
            body.question,
            hits,
            model=settings.llm_model,
            timeout_seconds=settings.llm_timeout_seconds,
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
    request_started = time.perf_counter()
    req_id = request_id_var.get()
    cached = await request.app.state.answer_cache.get(identity[0], body.question)

    if cached is not None:
        async def replay_cached_answer():
            yield _sse("token", {"text": cached["answer"]})
            for citation in cached["citations"]:
                yield _sse("citation", citation)
            yield _sse("done", {"request_id": req_id})

        return StreamingResponse(
            replay_cached_answer(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )
    
    retrieval_started = time.perf_counter()
    retrieval = request.app.state.retrieval_service
    settings = request.app.state.settings
    hits = await run_in_threadpool(
        retrieval.search,
        body.question,
        tenant_id=identity[0],
    )
    retrieval_ms = (time.perf_counter() - retrieval_started) * 1000
    top_score = hits[0].score if hits else None
    if top_score is None:
        logger.warning("answer.fallback reason=no_hits min_score=%.4f", retrieval.min_score)
    elif top_score < retrieval.min_score:
        logger.warning(
            "answer.fallback reason=low_relevance top_score=%.4f min_score=%.4f",
            top_score,
            retrieval.min_score,
        )

    async def event_stream():
        context_token = request_id_var.set(req_id)
        citation_filter = _CitationFilter(hits)
        token_count = 0
        answer_parts: list[str] = []
        citations: list[dict[str, str]] = []
        first_token = False
        logger.info("stream.start")

        try:
            if top_score is None or top_score < retrieval.min_score:
                yield _sse("token", {"text": FALLBACK_ANSWER})
                logger.info(
                    "stream.done tokens=1 total_ms=%.2f citations=0",
                    (time.perf_counter() - request_started) * 1000,
                )
                yield _sse("done", {"request_id": req_id})
                return

            try:
                async for raw_text in stream_answer(
                    body.question,
                    hits,
                    model=settings.llm_model,
                    timeout_seconds=settings.llm_timeout_seconds,
                ):
                    if not raw_text:
                        continue
                    token_count += 1
                    if not first_token:
                        first_token = True
                        ttft_ms = (time.perf_counter() - request_started) * 1000
                        logger.info(
                            "llm.first_token ttft_ms=%.2f retrieval_ms=%.2f",
                            ttft_ms,
                            retrieval_ms,
                        )
                    text = citation_filter.feed(raw_text)
                    if text:
                        answer_parts.append(text)
                        yield _sse("token", {"text": text})
            except (GenerationTimeoutError, GenerationRateLimitError, GenerationProviderError) as exc:
                pending = citation_filter.finish()
                if pending:
                    yield _sse("token", {"text": pending})
                if isinstance(exc, GenerationTimeoutError):
                    message = "The language model request timed out. Please retry."
                elif isinstance(exc, GenerationRateLimitError):
                    message = "The language model provider is rate limiting requests. Please retry shortly."
                else:
                    message = "The language model request failed. Please retry later."
                logger.error("stream.error reason=%s", type(exc).__name__)
                yield _sse("error", {"message": message})
                return

            pending = citation_filter.finish()
            if pending:
                answer_parts.append(pending)
                yield _sse("token", {"text": pending})

            for chunk_id in citation_filter.cited_ids:
                hit = citation_filter.hits[chunk_id]
                citation = {
                    "document_id": hit.document_id,
                    "source": hit.source_name,
                    "chunk_id": chunk_id,
                    "header_path": hit.header_path,
                }
                citations.append(citation)
                yield _sse("citation", citation)
                
            await request.app.state.answer_cache.set(
                identity[0],
                body.question,
                {"answer": "".join(answer_parts), "citations": citations},
            )
            logger.info(
                "stream.done tokens=%d total_ms=%.2f citations=%d",
                token_count,
                (time.perf_counter() - request_started) * 1000,
                len(citation_filter.cited_ids),
            )
            yield _sse("done", {"request_id": req_id})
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
