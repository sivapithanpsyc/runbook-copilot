import json
import logging
import re
from dataclasses import dataclass

from app.config import get_chunking_settings


logger = logging.getLogger("runbookcopilot")
_HEADER_RE = re.compile(r"^(#{1,3})[ \t]+(.+?)[ \t]*#*[ \t]*$")
_FENCE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_FENCE_CLOSE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})[ \t]*$")


@dataclass(frozen=True, slots=True)
class Chunk:
    chunk_index: int
    text: str
    header_path: str
    source_name: str


@dataclass(frozen=True, slots=True)
class _Section:
    header_path: str
    text: str


def _parse_sections(markdown: str) -> list[_Section]:
    if not markdown.strip():
        return []

    sections: list[_Section] = []
    header_stack: list[tuple[int, str]] = []
    body_lines: list[str] = []
    current_path = ""
    fence_char: str | None = None
    fence_size = 0

    def finish_section() -> None:
        body = "\n".join(body_lines).strip()
        if not current_path and not body:
            return
        sections.append(_Section(header_path=current_path, text=body))

    for line in markdown.splitlines():
        fence_match = _FENCE_RE.match(line)
        if fence_char is not None:
            body_lines.append(line)
            close_match = _FENCE_CLOSE_RE.match(line)
            if close_match:
                marker = close_match.group(1)
                if marker[0] == fence_char and len(marker) >= fence_size:
                    fence_char = None
                    fence_size = 0
            continue

        if fence_match:
            marker = fence_match.group(1)
            fence_char = marker[0]
            fence_size = len(marker)
            body_lines.append(line)
            continue

        header_match = _HEADER_RE.match(line)
        if not header_match:
            body_lines.append(line)
            continue

        finish_section()
        body_lines = []
        level = len(header_match.group(1))
        title = header_match.group(2).strip()
        while header_stack and header_stack[-1][0] >= level:
            header_stack.pop()
        header_stack.append((level, title))
        current_path = " > ".join(name for _, name in header_stack)

    finish_section()
    return sections


def _split_text(text: str, chunk_size: int, chunk_overlap: int) -> list[str]:
    text = text.strip()
    if not text:
        return []
    if len(text) <= chunk_size:
        return [text]

    chunks: list[str] = []
    start = 0
    while start < len(text):
        limit = min(start + chunk_size, len(text))
        end = limit

        if limit < len(text):
            # Prefer a nearby whitespace boundary, but don't make tiny chunks
            # when a long word or an unbroken string fills the window.
            boundary = max(
                text.rfind(" ", start + 1, limit),
                text.rfind("\n", start + 1, limit),
                text.rfind("\t", start + 1, limit),
            )
            if boundary >= start + chunk_size // 2:
                end = boundary

        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= len(text):
            break

        next_start = max(start + 1, end - chunk_overlap)
        while next_start < len(text) and text[next_start].isspace():
            next_start += 1
        start = next_start

    return chunks


def chunk_markdown(
    text: str,
    source_name: str,
    *,
    chunk_size: int | None = None,
    chunk_overlap: int | None = None,
) -> list[Chunk]:
    """Split Markdown at heading sections and then by character size.

    Headers through level three define section paths. Long section bodies are
    split into bounded chunks with a character overlap. Empty input returns an
    empty list. Optional sizing arguments make the chunker straightforward to
    test; omitted values come from the validated application config.
    """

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

    sections = _parse_sections(text)
    chunks: list[Chunk] = []
    for section in sections:
        for piece in _split_text(section.text, chunk_size, chunk_overlap):
            chunks.append(
                Chunk(
                    chunk_index=len(chunks),
                    text=piece,
                    header_path=section.header_path,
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
