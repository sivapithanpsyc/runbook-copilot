import json
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routes.chat import router as chat_router
from app.api.dependencies import get_current_identity
from app.services.generation import GenerationProviderError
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

    def search(self, question, *, tenant_id):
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
    app.state.answer_cache = FakeAnswerCache()
    return TestClient(app), app


def parse_sse(body):
    events = []
    for block in body.strip().split("\n\n"):
        lines = block.splitlines()
        event_name = next(line[7:] for line in lines if line.startswith("event: "))
        data = json.loads(next(line[6:] for line in lines if line.startswith("data: ")))
        events.append((event_name, data))
    return events


def test_stream_sends_tokens_then_only_retrieved_citations_then_done(monkeypatch, caplog):
    client, app = make_client([make_hit()])

    async def fake_stream_answer(*args, **kwargs):
        yield "Rollback "
        yield "[deploy.md"
        yield "#3]"
        yield " with [ghost.md#99]."

    monkeypatch.setattr("app.api.routes.chat.stream_answer", fake_stream_answer)
    with caplog.at_level("WARNING", logger="runbookcopilot"):
        response = client.post(
            "/chat/stream",
            json={"question": "How do I roll back?"},
        )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["x-accel-buffering"] == "no"
    events = parse_sse(response.text)
    assert [name for name, _ in events] == ["token", "token", "token", "citation", "done"]
    token_text = "".join(data["text"] for name, data in events if name == "token")
    assert "[deploy.md#3]" in token_text
    assert "ghost.md#99" not in token_text
    citation = next(data for name, data in events if name == "citation")
    assert citation == {
        "document_id": "doc-1",
        "source": "deploy.md",
        "chunk_id": "deploy.md#3",
        "header_path": "Deploy > Rollback",
    }
    assert "citation.invalid" in caplog.text
    assert app.state.retrieval_service.search_calls == [
        ("How do I roll back?", "acme")
    ]


def test_stream_replays_cached_answer_without_searching_or_calling_llm(monkeypatch):
    client, app = make_client([make_hit()])
    question = "How do I roll back?"
    citation = {
        "document_id": "doc-1",
        "source": "deploy.md",
        "chunk_id": "deploy.md#3",
        "header_path": "Deploy > Rollback",
    }
    app.state.answer_cache.values[("acme", question)] = {
        "answer": "Restore the previous release.",
        "citations": [citation],
    }

    async def unexpected_stream(*args, **kwargs):
        pytest.fail("LLM must not be called for a cache hit")
        yield "unreachable"

    monkeypatch.setattr("app.api.routes.chat.stream_answer", unexpected_stream)
    response = client.post("/chat/stream", json={"question": question})

    assert response.status_code == 200
    assert parse_sse(response.text) == [
        ("token", {"text": "Restore the previous release."}),
        ("citation", citation),
        ("done", {"request_id": "-"}),
    ]
    assert app.state.retrieval_service.search_calls == []
    assert app.state.answer_cache.set_calls == []


def test_stream_low_relevance_returns_fallback_without_calling_llm(monkeypatch):
    client, _ = make_client([make_hit(score=0.2)])

    async def unexpected_stream(*args, **kwargs):
        pytest.fail("LLM must not be called for low-relevance retrieval")
        yield "unreachable"

    monkeypatch.setattr("app.api.routes.chat.stream_answer", unexpected_stream)
    response = client.post("/chat/stream", json={"question": "Unrelated question"})

    assert response.status_code == 200
    assert parse_sse(response.text) == [
        ("token", {"text": "I don't know"}),
        ("done", {"request_id": "-"}),
    ]


def test_stream_midstream_provider_failure_emits_error_without_done(monkeypatch):
    client, _ = make_client([make_hit()])

    async def partial_failure(*args, **kwargs):
        yield "Partial answer"
        raise GenerationProviderError("provider failed")

    monkeypatch.setattr("app.api.routes.chat.stream_answer", partial_failure)
    response = client.post("/chat/stream", json={"question": "How do I roll back?"})

    assert response.status_code == 200
    events = parse_sse(response.text)
    assert [name for name, _ in events] == ["token", "error"]
    assert "failed" in events[-1][1]["message"]


def test_stream_rejects_questions_over_max_length():
    client, app = make_client([make_hit()])

    response = client.post("/chat/stream", json={"question": "q" * 4001})

    assert response.status_code == 422
    assert app.state.retrieval_service.search_calls == []

class FakeAnswerCache:
    def __init__(self):
        self.values = {}
        self.set_calls = []

    async def get(self, tenant_id, question):
        return self.values.get((tenant_id, question))

    async def set(self, tenant_id, question, value):
        self.set_calls.append((tenant_id, question, value))
        self.values[(tenant_id, question)] = value

    async def invalidate_tenant(self, tenant_id, reason):
        self.values = {
            key: value
            for key, value in self.values.items()
            if key[0] != tenant_id
        }
