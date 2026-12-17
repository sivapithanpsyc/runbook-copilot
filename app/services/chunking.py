import json
import logging
from dataclasses import dataclass
from typing import Any

from langchain_text_splitters import (
    MarkdownHeaderTextSplitter,
    RecursiveCharacterTextSplitter,
)

from app.config import get_chunking_settings


logger = logging.getLogger("runbookcopilot")

_HEADERS_TO_SPLIT_ON = [
    ("#", "Header 1"),
    ("##", "Header 2"),
    ("###", "Header 3"),
]


@dataclass(frozen=True, slots=True)
class Chunk:
    chunk_index: int
    text: str
    header_path: str
    source_name: str


def _header_path(metadata: dict[str, Any]) -> str:
    return " > ".join(
        metadata[key]
        for _, key in _HEADERS_TO_SPLIT_ON
        if metadata.get(key)
    )


def chunk_markdown(
    text: str,
    source_name: str,
    *,
    chunk_size: int | None = None,
    chunk_overlap: int | None = None,
) -> list[Chunk]:
    """Split Markdown by heading sections, then into character-bounded chunks."""

    settings = None
    if chunk_size is None or chunk_overlap is None:
        settings = get_chunking_settings()
    chunk_size = chunk_size if chunk_size is not None else settings.chunk_size
    chunk_overlap = (
        chunk_overlap if chunk_overlap is not None else settings.chunk_overlap
    )

    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than zero")
    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be between zero and chunk_size - 1")

    markdown_splitter = MarkdownHeaderTextSplitter(
        headers_to_split_on=_HEADERS_TO_SPLIT_ON,
        strip_headers=True,
    )
    sections = markdown_splitter.split_text(text) if text.strip() else []
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        length_function=len,
    )

    chunks: list[Chunk] = []
    for section in sections:
        header_path = _header_path(section.metadata)
        for piece in text_splitter.split_text(section.page_content):
            chunks.append(
                Chunk(
                    chunk_index=len(chunks),
                    text=piece,
                    header_path=header_path,
                    source_name=source_name,
                )
            )

    lengths = [len(chunk.text) for chunk in chunks]
    average_chars = round(sum(lengths) / len(lengths), 2) if lengths else 0
    logger.info(
        "chunking.done source=%s sections=%d chunks=%d avg_chars=%s "
        "max_chars=%d chunk_size=%d overlap=%d",
        json.dumps(source_name),
        len(sections),
        len(chunks),
        average_chars,
        max(lengths, default=0),
        chunk_size,
        chunk_overlap,
    )
    for chunk in chunks:
        logger.debug(
            "chunking.chunk idx=%d header_path=%s chars=%d",
            chunk.chunk_index,
            json.dumps(chunk.header_path),
            len(chunk.text),
        )

    return chunks
