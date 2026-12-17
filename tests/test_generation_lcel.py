from langchain_core.language_models.fake_chat_models import FakeListChatModel

import pytest

from app.services.generation import make_streaming_chain, stream_answer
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
        text="Restore the previous release.",
    )


@pytest.mark.asyncio
async def test_lcel_prompt_model_parser_chain_streams_text(monkeypatch, caplog):
    model = FakeListChatModel(responses=["Streamed answer"])
    monkeypatch.setattr("app.services.generation._chat_model", lambda *args: model)
    chain = make_streaming_chain("groq/test-model", 2)

    with caplog.at_level("INFO", logger="runbookcopilot"):
        tokens = [
            token
            async for token in stream_answer(
                "How do I roll back?",
                [_hit()],
                model="groq/test-model",
                timeout_seconds=2,
                chain=chain,
            )
        ]

    assert "".join(tokens) == "Streamed answer"
    assert len(tokens) > 1
    assert "llm.first_token model=groq/test-model ttft_ms=" in caplog.text
    assert "llm.done model=groq/test-model completion_tokens=unavailable llm_ms=" in caplog.text
