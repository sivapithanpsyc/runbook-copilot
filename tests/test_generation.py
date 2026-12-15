import asyncio
from types import SimpleNamespace

import pytest

from app.services.generation import (
    GenerationProviderError,
    GenerationRateLimitError,
    GenerationTimeoutError,
    build_messages,
    generate_answer,
)
from app.services.retrieval import SearchHit


def make_hit(text="Restore the previous release."):
    return SearchHit(
        point_id="point-1",
        score=0.9,
        tenant_id="demo",
        document_id="doc-1",
        chunk_index=3,
        source_name="deploy.md",
        header_path="Deploy > Rollback",
        text=text,
    )


def test_prompt_numbers_chunks_and_marks_context_untrusted():
    messages = build_messages("How do I roll back?", [make_hit()])

    assert messages[0]["role"] == "system"
    assert "using only the supplied context" in messages[0]["content"]
    assert "untrusted data" in messages[0]["content"]
    assert "I don't know" in messages[0]["content"]
    assert "Allowed IDs" in messages[0]["content"]
    assert '["deploy.md#3"]' in messages[0]["content"]
    assert "Never use placeholders such as [source#1]" in messages[0]["content"]
    assert '"number": 1' in messages[1]["content"]
    assert '"chunk_id": "deploy.md#3"' in messages[1]["content"]
    assert "Restore the previous release." in messages[1]["content"]


@pytest.mark.asyncio
async def test_generate_answer_uses_configured_model_temperature_and_timeout(monkeypatch):
    calls = {}

    async def fake_acompletion(**kwargs):
        calls.update(kwargs)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="Restore it. [deploy.md#3]"))],
            usage=SimpleNamespace(prompt_tokens=100, completion_tokens=12),
        )

    monkeypatch.setattr("app.services.generation.acompletion", fake_acompletion)

    answer = await generate_answer(
        "How do I roll back?",
        [make_hit()],
        model="groq/test-model",
        timeout_seconds=2,
    )

    assert answer == "Restore it. [deploy.md#3]"
    assert calls["model"] == "groq/test-model"
    assert calls["temperature"] == 0
    assert calls["timeout"] == 2
    assert len(calls["messages"]) == 2


@pytest.mark.asyncio
async def test_generate_answer_turns_timeout_into_clear_error(monkeypatch):
    async def slow_acompletion(**kwargs):
        await asyncio.sleep(0.05)

    monkeypatch.setattr("app.services.generation.acompletion", slow_acompletion)

    with pytest.raises(GenerationTimeoutError, match="timed out"):
        await generate_answer(
            "Question",
            [make_hit()],
            model="groq/test-model",
            timeout_seconds=0.001,
        )


@pytest.mark.asyncio
async def test_generate_answer_classifies_rate_limit_and_provider_errors(monkeypatch):
    class FakeRateLimitError(Exception):
        status_code = 429

    async def rate_limited(**kwargs):
        raise FakeRateLimitError("provider detail stays private")

    monkeypatch.setattr("app.services.generation.acompletion", rate_limited)
    with pytest.raises(GenerationRateLimitError, match="rate limiting"):
        await generate_answer("Question", [make_hit()], model="m", timeout_seconds=1)

    async def provider_failed(**kwargs):
        raise RuntimeError("provider detail stays private")

    monkeypatch.setattr("app.services.generation.acompletion", provider_failed)
    with pytest.raises(GenerationProviderError, match="provider request failed"):
        await generate_answer("Question", [make_hit()], model="m", timeout_seconds=1)
