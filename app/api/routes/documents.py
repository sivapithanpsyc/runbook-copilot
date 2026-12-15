"""Markdown document upload, listing, and deletion endpoints."""

import json
import logging
import time
from pathlib import PurePosixPath
from uuid import uuid4

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from app.services.chunking import chunk_markdown


router = APIRouter()
logger = logging.getLogger("runbookcopilot")
_DEMO_TENANT_ID = "demo"


class DocumentSummary(BaseModel):
    document_id: str
    filename: str
    chunks: int


class DocumentUploadResponse(BaseModel):
    document_id: str
    chunks: int


class DocumentDeleteResponse(BaseModel):
    document_id: str
    points_removed: int


def _safe_filename(filename: str | None) -> str:
    # Browser clients may send either slash style, regardless of server OS.
    return PurePosixPath((filename or "").replace("\\", "/")).name.strip()


def _reject_upload(reason: str, filename: str, status_code: int, detail: str) -> None:
    logger.warning(
        "upload.rejected reason=%s filename=%s",
        reason,
        json.dumps(filename, ensure_ascii=True),
    )
    raise HTTPException(status_code=status_code, detail=detail)


@router.post("/documents", response_model=DocumentUploadResponse, status_code=201)
async def upload_document(
    request: Request,
    file: UploadFile = File(...),
) -> DocumentUploadResponse:
    filename = _safe_filename(file.filename)
    if not filename:
        _reject_upload("missing_filename", "", 400, "A Markdown filename is required")
    if PurePosixPath(filename).suffix.lower() != ".md":
        _reject_upload("not_markdown", filename, 415, "Only .md files are accepted")

    settings = request.app.state.settings
    content = await file.read(settings.max_upload_bytes + 1)
    await file.close()
    observed_size = file.size if file.size is not None else len(content)
    logger.info(
        "upload.received filename=%s bytes=%d",
        json.dumps(filename, ensure_ascii=True),
        observed_size,
    )

    if len(content) > settings.max_upload_bytes:
        _reject_upload(
            "too_large",
            filename,
            413,
            f"File exceeds the {settings.max_upload_bytes}-byte upload limit",
        )
    if not content:
        _reject_upload("empty_file", filename, 400, "The Markdown file is empty")

    try:
        markdown = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        _reject_upload("invalid_encoding", filename, 400, "The file must use UTF-8 encoding")
    if not markdown.strip():
        _reject_upload("empty_file", filename, 400, "The Markdown file is empty")

    logger.info(
        "upload.validated encoding=utf-8 filename=%s",
        json.dumps(filename, ensure_ascii=True),
    )

    document_id = str(uuid4())
    started_at = time.perf_counter()

    chunk_started = time.perf_counter()
    chunks = chunk_markdown(
        markdown,
        source_name=filename,
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
    )
    chunking_ms = (time.perf_counter() - chunk_started) * 1000
    if not chunks:
        _reject_upload(
            "no_chunks",
            filename,
            400,
            "The Markdown file has no section content to index",
        )

    embedding_started = time.perf_counter()
    vectors = await run_in_threadpool(
        request.app.state.embedding_service.embed_texts,
        [chunk.text for chunk in chunks],
    )
    embed_ms = (time.perf_counter() - embedding_started) * 1000

    upsert_started = time.perf_counter()
    stored_points = await run_in_threadpool(
        request.app.state.retrieval_service.upsert_chunks,
        chunks,
        vectors,
        tenant_id=_DEMO_TENANT_ID,
        document_id=document_id,
    )
    upsert_ms = (time.perf_counter() - upsert_started) * 1000
    if stored_points != len(chunks):
        logger.error(
            "ingest.incomplete document_id=%s chunks=%d points=%d",
            document_id,
            len(chunks),
            stored_points,
        )
        raise HTTPException(status_code=500, detail="The document was not fully indexed")

    summary = DocumentSummary(
        document_id=document_id,
        filename=filename,
        chunks=len(chunks),
    )
    request.app.state.documents[document_id] = summary

    total_ms = (time.perf_counter() - started_at) * 1000
    logger.info(
        "ingest.done document_id=%s chunks=%d chunking_ms=%.2f embed_ms=%.2f "
        "upsert_ms=%.2f total_ms=%.2f",
        document_id,
        len(chunks),
        chunking_ms,
        embed_ms,
        upsert_ms,
        total_ms,
    )
    return DocumentUploadResponse(document_id=document_id, chunks=len(chunks))


@router.get("/documents", response_model=list[DocumentSummary])
async def list_documents(request: Request) -> list[DocumentSummary]:
    return sorted(
        request.app.state.documents.values(),
        key=lambda document: (document.filename.casefold(), document.document_id),
    )


@router.delete(
    "/documents/{document_id}",
    response_model=DocumentDeleteResponse,
)
async def delete_document(request: Request, document_id: str) -> DocumentDeleteResponse:
    if document_id not in request.app.state.documents:
        raise HTTPException(status_code=404, detail="Document not found")

    points_removed = await run_in_threadpool(
        request.app.state.retrieval_service.delete_document,
        document_id,
        tenant_id=_DEMO_TENANT_ID,
    )
    del request.app.state.documents[document_id]
    logger.info(
        "document.deleted document_id=%s points_removed=%d",
        document_id,
        points_removed,
    )
    return DocumentDeleteResponse(
        document_id=document_id,
        points_removed=points_removed,
    )
