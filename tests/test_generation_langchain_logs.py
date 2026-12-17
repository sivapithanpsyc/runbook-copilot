from types import SimpleNamespace

import pytest

from app.services.generation import stream_answer
from app.services.retrieval import SearchHit


def _hit():
    return SearchHit(
        point_id="point-1",
        score=0.9,
        tenant_id="acme",
        document_id="doc-1",
        chunk_index=3,
        source_name="deploy.md",
        header_path="Deploy > Rollback",
        text="Private retrieved text.",
    )


class _MockChatModel:
    def __init__(self, chunks):
        self.chunks = chunks

    async def astream(self, messages):
        for chunk in self.chunks:
            yield chunk


@pytest.mark.asyncio
async def test_stream_logs_first_token_and_marks_missing_usage_unavailable(
    monkeypatch, caplog
):
    model = _MockChatModel(
        [
            SimpleNamespace(content="", usage_metadata=None, response_metadata={}),
            SimpleNamespace(content="Answer", usage_metadata=None, response_metadata={}),
        ]
    )
    monkeypatch.setattr("app.services.generation._chat_model", lambda *args: model)

    with caplog.at_level("INFO", logger="runbookcopilot"):
        tokens = [
            token
            async for token in stream_answer(
                "Private question text",
                [_hit()],
                model="groq/test-model",
                timeout_seconds=2,
            )
        ]

    assert tokens == ["Answer"]
    assert "llm.first_token model=groq/test-model ttft_ms=" in caplog.text
    assert "llm.done model=groq/test-model completion_tokens=unavailable llm_ms=" in caplog.text
    assert "Private question text" not in caplog.text
    assert "Private retrieved text." not in caplog.text


@pytest.mark.asyncio
async def test_stream_logs_provider_reported_completion_tokens(monkeypatch, caplog):
    model = _MockChatModel(
        [
            SimpleNamespace(
                content="Answer",
                usage_metadata={"input_tokens": 12, "output_tokens": 4},
                response_metadata={},
            )
        ]
    )
    monkeypatch.setattr("app.services.generation._chat_model", lambda *args: model)

    with caplog.at_level("INFO", logger="runbookcopilot"):
        tokens = [
            token
            async for token in stream_answer(
                "Question",
                [_hit()],
                model="groq/test-model",
                timeout_seconds=2,
            )
        ]

    assert tokens == ["Answer"]
    assert "llm.done model=groq/test-model completion_tokens=4 llm_ms=" in caplog.text


@pytest.mark.asyncio
async def test_stream_without_text_logs_missing_first_token(monkeypatch, caplog):
    model = _MockChatModel(
        [SimpleNamespace(content="", usage_metadata=None, response_metadata={})]
    )
    monkeypatch.setattr("app.services.generation._chat_model", lambda *args: model)

    with caplog.at_level("INFO", logger="runbookcopilot"):
        tokens = [
            token
            async for token in stream_answer(
                "Question",
                [_hit()],
                model="groq/test-model",
                timeout_seconds=2,
            )
        ]

    assert tokens == []
    assert "llm.first_token model=groq/test-model ttft_ms=none" in caplog.text
    assert "llm.done model=groq/test-model completion_tokens=unavailable llm_ms=" in caplog.text
