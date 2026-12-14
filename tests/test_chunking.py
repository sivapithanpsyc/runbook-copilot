import logging

import pytest

from app.config import ChunkingSettings, get_chunking_settings
from app.services.chunking import chunk_markdown


def test_chunk_markdown_keeps_nested_header_paths_and_source_name():
    markdown = """# Deploy
Introduction.
## Rollback
Restore the previous release.
### Step 3
Check the service health.
"""

    chunks = chunk_markdown(markdown, "deploy.md", chunk_size=100, chunk_overlap=10)

    assert [chunk.header_path for chunk in chunks] == [
        "Deploy",
        "Deploy > Rollback",
        "Deploy > Rollback > Step 3",
    ]
    assert [chunk.chunk_index for chunk in chunks] == [0, 1, 2]
    assert all(chunk.source_name == "deploy.md" for chunk in chunks)


def test_long_section_respects_size_and_keeps_overlap():
    body = "0123456789" * 12
    chunks = chunk_markdown(
        f"## Large section\n{body}",
        "long.md",
        chunk_size=30,
        chunk_overlap=10,
    )

    assert len(chunks) > 1
    assert all(len(chunk.text) <= 30 for chunk in chunks)
    assert chunks[0].text[-10:] == chunks[1].text[:10]


def test_empty_or_whitespace_markdown_returns_no_chunks():
    assert chunk_markdown("", "empty.md", chunk_size=40, chunk_overlap=5) == []
    assert chunk_markdown(" \n\t ", "empty.md", chunk_size=40, chunk_overlap=5) == []


def test_headings_inside_fenced_code_are_not_sections():
    markdown = """# Operations
Example:
```markdown
## This is code, not a section
```
Continue the operations instructions.
"""

    chunks = chunk_markdown(markdown, "ops.md", chunk_size=100, chunk_overlap=10)

    assert len(chunks) == 1
    assert chunks[0].header_path == "Operations"
    assert "## This is code, not a section" in chunks[0].text


def test_chunk_count_changes_with_configured_chunk_size(monkeypatch):
    text = "# Guide\n" + ("abcdefghij" * 20)
    monkeypatch.setenv("CHUNK_SIZE", "40")
    monkeypatch.setenv("CHUNK_OVERLAP", "5")
    get_chunking_settings.cache_clear()
    small_chunks = chunk_markdown(text, "guide.md")

    monkeypatch.setenv("CHUNK_SIZE", "80")
    get_chunking_settings.cache_clear()
    large_chunks = chunk_markdown(text, "guide.md")

    assert len(small_chunks) > len(large_chunks)


def test_config_rejects_overlap_at_least_chunk_size():
    with pytest.raises(ValueError, match="chunk_overlap must be smaller"):
        ChunkingSettings(chunk_size=20, chunk_overlap=20)


def test_summary_log_reports_section_and_chunk_metrics(caplog):
    with caplog.at_level(logging.INFO, logger="runbookcopilot"):
        chunk_markdown("# Guide\nSome instructions.", "guide.md", chunk_size=50, chunk_overlap=5)

    assert "chunking.done" in caplog.text
    assert "sections=1" in caplog.text
    assert "chunks=1" in caplog.text
    assert "avg_chars=" in caplog.text
    assert "max_chars=" in caplog.text
