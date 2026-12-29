import json
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.routes.chat import router as chat_router
from app.api.dependencies import get_current_identity
from app.graph.workflow import build_chat_graph
from app.db.models import Base, Message, Tenant
from app.services.generation import FALLBACK_ANSWER, GenerationProviderError
from app.services.conversation import save_exchange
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
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    app.state.session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    with app.state.session_factory.begin() as session:
        session.add(Tenant(id="acme", name="Acme"))
    app.state.chat_graph = build_chat_graph(
        app.state.retrieval_service,
        app.state.settings,
        min_score=app.state.retrieval_service.min_score,
    )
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

    monkeypatch.setattr("app.graph.workflow.stream_answer", fake_stream_answer)
    with caplog.at_level("INFO", logger="runbookcopilot"):
        response = client.post(
            "/chat/stream",
            json={"question": "How do I roll back?"},
        )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["x-accel-buffering"] == "no"
    events = parse_sse(response.text)
    assert [name for name, _ in events] == [
        "token", "token", "token", "citation", "done"
    ]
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
    assert "graph.complete path=guardrail>retrieve>assess>respond" in caplog.text
    assert app.state.retrieval_service.search_calls == [
        ("How do I roll back?", "acme")
    ]
    assert app.state.answer_cache.set_calls == [
        (
            "acme",
            "How do I roll back?",
            {
                "answer": token_text,
                "citations": [citation],
            },
        )
    ]
    with app.state.session_factory() as session:
        stored = session.scalars(
            select(Message).order_by(Message.id)
        ).all()
    assert [(message.role, message.text) for message in stored] == [
        ("user", "How do I roll back?"),
        ("assistant", token_text),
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

    monkeypatch.setattr("app.graph.workflow.stream_answer", unexpected_stream)
    response = client.post("/chat/stream", json={"question": question})

    assert response.status_code == 200
    events = parse_sse(response.text)
    assert [name for name, _ in events] == ["token", "citation", "done"]
    assert events[0] == ("token", {"text": "Restore the previous release."})
    assert events[1] == ("citation", citation)
    assert events[2][1]["request_id"] == "-"
    assert events[2][1]["session_id"]
    assert app.state.retrieval_service.search_calls == []
    assert app.state.answer_cache.set_calls == []
    with app.state.session_factory() as session:
        stored = session.scalars(select(Message).order_by(Message.id)).all()
    assert [(message.role, message.text) for message in stored] == [
        ("user", question),
        ("assistant", "Restore the previous release."),
    ]


def test_stream_follow_up_loads_history_and_skips_context_free_cache(monkeypatch):
    client, app = make_client([make_hit()])
    session_id = "conversation-1"
    # Seed an earlier exchange, then leave a context-free answer in Redis.
    from app.services.conversation import save_exchange

    save_exchange(
        app.state.session_factory,
        "acme",
        session_id,
        "How do I deploy?",
        "Use the deployment checklist.",
    )
    app.state.answer_cache.values[("acme", "What next?")] = {
        "answer": "Stale answer without history.",
        "citations": [],
    }
    captured = {}

    async def fake_stream_answer(question, hits, **kwargs):
        captured.update(kwargs)
        yield "Continue with the health check [deploy.md#3]."

    monkeypatch.setattr("app.graph.workflow.stream_answer", fake_stream_answer)
    response = client.post(
        "/chat/stream",
        json={"question": "What next?", "session_id": session_id},
    )

    assert response.status_code == 200
    assert captured["history"] == [
        {"role": "user", "content": "How do I deploy?"},
        {"role": "assistant", "content": "Use the deployment checklist."},
    ]
    assert app.state.retrieval_service.search_calls == [("What next?", "acme")]
    assert "Stale answer without history." not in response.text


def test_stream_low_relevance_returns_fallback_without_calling_llm(monkeypatch):
    client, _ = make_client([make_hit(score=0.2)])

    async def unexpected_stream(*args, **kwargs):
        pytest.fail("LLM must not be called for low-relevance retrieval")
        yield "unreachable"

    monkeypatch.setattr("app.graph.workflow.stream_answer", unexpected_stream)
    response = client.post("/chat/stream", json={"question": "Unrelated question"})

    assert response.status_code == 200
    events = parse_sse(response.text)
    assert events[0] == ("token", {"text": FALLBACK_ANSWER})
    assert events[1][0] == "done"
    assert events[1][1]["request_id"] == "-"
    assert events[1][1]["session_id"]


def test_stream_midstream_provider_failure_emits_error_without_done(monkeypatch):
    client, _ = make_client([make_hit()])

    async def partial_failure(*args, **kwargs):
        yield "Partial answer"
        raise GenerationProviderError("provider failed")

    monkeypatch.setattr("app.graph.workflow.stream_answer", partial_failure)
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


def test_conversation_endpoints_return_history_only_for_authenticated_tenant():
    client, app = make_client([])
    with app.state.session_factory.begin() as session:
        session.add(Tenant(id="globex", name="Globex"))
    save_exchange(app.state.session_factory, "acme", "session-a", "Deploy?", "Use the runbook.")
    save_exchange(app.state.session_factory, "globex", "session-b", "Private?", "Private answer.")

    listing = client.get("/chat/sessions")
    assert listing.status_code == 200
    assert [item["session_id"] for item in listing.json()] == ["session-a"]
    assert listing.json()[0]["title"] == "Deploy?"

    transcript = client.get("/chat/sessions/session-a")
    assert transcript.json() == {
        "session_id": "session-a",
        "messages": [
            {"role": "user", "content": "Deploy?"},
            {"role": "assistant", "content": "Use the runbook."},
        ],
    }
    assert client.get("/chat/sessions/session-b").status_code == 404

class FakeAnswerCache:
    def __init__(self):
        self.values = {}
        self.set_calls = []

    async def get(self, tenant_id, question, document_ids=None):
        return self.values.get((tenant_id, question))

    async def set(self, tenant_id, question, value, document_ids=None):
        self.set_calls.append((tenant_id, question, value))
        self.values[(tenant_id, question)] = value

    async def invalidate_tenant(self, tenant_id, reason):
        self.values = {
            key: value
            for key, value in self.values.items()
            if key[0] != tenant_id
        }
