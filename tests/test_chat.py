from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routes.chat import router as chat_router
from app.api.dependencies import get_current_identity
from app.services.generation import (
    FALLBACK_ANSWER,
    GenerationProviderError,
    GenerationRateLimitError,
    GenerationTimeoutError,
)
from app.services.retrieval import SearchHit


def make_hit(score=0.9):
    return SearchHit(
        point_id="point-1",
        score=score,
        tenant_id="demo",
        document_id="doc-1",
        chunk_index=3,
        source_name="deploy.md",
        header_path="Deploy > Rollback",
        text="Restore the previous release.",
    )


class FakeRetrieval:
    min_score = 0.5

    def __init__(self, hits):
        self.hits = hits
        self.search_calls = []

    def search(self, question, *, tenant_id, document_ids=None):
        self.search_calls.append((question, tenant_id))
        return self.hits


def make_client(hits):
    app = FastAPI()
    app.include_router(chat_router)
    app.dependency_overrides[get_current_identity] = lambda: ("acme", "member")
    app.state.settings = SimpleNamespace(
        llm_model="groq/test-model",
        llm_timeout_seconds=5.0,
    )
    app.state.retrieval_service = FakeRetrieval(hits)
    return TestClient(app), app


def test_chat_uses_retrieved_context_and_configured_generation(monkeypatch):
    client, app = make_client([make_hit()])
    calls = {}

    async def fake_generate(question, hits, *, model, timeout_seconds, capture_io=False):
        calls.update(question=question, hits=hits, model=model, timeout=timeout_seconds)
        return "Restore the previous release. [deploy.md#3]"

    monkeypatch.setattr("app.api.routes.chat.generate_answer", fake_generate)

    response = client.post("/chat", json={"question": "How do I roll back?"})

    assert response.status_code == 200
    assert response.json() == {"answer": "Restore the previous release. [deploy.md#3]"}
    assert app.state.retrieval_service.search_calls == [("How do I roll back?", "acme")]
    assert calls["model"] == "groq/test-model"
    assert calls["timeout"] == 5.0
    assert calls["hits"][0].header_path == "Deploy > Rollback"


@pytest.mark.parametrize("hits", [[], [make_hit(score=0.2)]])
def test_chat_falls_back_without_calling_llm_for_no_or_weak_hits(monkeypatch, hits):
    client, _ = make_client(hits)

    async def unexpected_generation(*args, **kwargs):
        pytest.fail("LLM must not be called when retrieval has no relevant hits")

    monkeypatch.setattr("app.api.routes.chat.generate_answer", unexpected_generation)

    response = client.post("/chat", json={"question": "Unrelated question"})

    assert response.status_code == 200
    assert response.json() == {"answer": FALLBACK_ANSWER}


@pytest.mark.parametrize(
    ("error", "status_code", "message"),
    [
        (GenerationTimeoutError("timed out"), 504, "timed out"),
        (GenerationRateLimitError("rate limited"), 503, "rate limiting"),
        (GenerationProviderError("failed"), 502, "request failed"),
    ],
)
def test_chat_returns_clear_provider_failures(monkeypatch, error, status_code, message):
    client, _ = make_client([make_hit()])

    async def fail_generation(*args, **kwargs):
        raise error

    monkeypatch.setattr("app.api.routes.chat.generate_answer", fail_generation)

    response = client.post("/chat", json={"question": "How do I roll back?"})

    assert response.status_code == status_code
    assert message in response.json()["detail"]


def test_chat_rejects_blank_question():
    client, _ = make_client([make_hit()])

    response = client.post("/chat", json={"question": "   "})

    assert response.status_code == 422
