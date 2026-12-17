from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.models import Base, Message, Tenant
from app.services.conversation import (
    list_conversations,
    load_conversation,
    load_history,
    save_exchange,
)


def make_factory():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory.begin() as session:
        session.add_all(
            [Tenant(id="acme", name="Acme"), Tenant(id="globex", name="Globex")]
        )
    return engine, factory


def test_save_and_load_history_is_chronological_and_tenant_scoped():
    engine, factory = make_factory()
    try:
        save_exchange(factory, "acme", "session-a", "Deploy?", "Use the runbook.")
        save_exchange(factory, "globex", "session-a", "Secret?", "Other tenant.")
        save_exchange(factory, "acme", "session-b", "Other session?", "Separate.")

        assert load_history(factory, "acme", "session-a") == [
            {"role": "user", "content": "Deploy?"},
            {"role": "assistant", "content": "Use the runbook."},
        ]
    finally:
        engine.dispose()


def test_load_history_returns_only_latest_requested_turns():
    engine, factory = make_factory()
    try:
        for number in range(3):
            save_exchange(
                factory, "acme", "session-a", f"Question {number}", f"Answer {number}"
            )

        assert load_history(factory, "acme", "session-a", max_turns=2) == [
            {"role": "user", "content": "Question 1"},
            {"role": "assistant", "content": "Answer 1"},
            {"role": "user", "content": "Question 2"},
            {"role": "assistant", "content": "Answer 2"},
        ]
    finally:
        engine.dispose()


def test_conversation_listing_and_transcript_are_tenant_scoped():
    engine, factory = make_factory()
    try:
        save_exchange(factory, "acme", "session-a", "Deploy?", "Use the runbook.")
        save_exchange(factory, "acme", "session-b", "Rollback?", "Restore release.")
        save_exchange(factory, "globex", "private", "Secret?", "Private answer.")

        conversations = list_conversations(factory, "acme")
        assert {item["session_id"] for item in conversations} == {"session-a", "session-b"}
        assert load_conversation(factory, "acme", "session-a") == [
            {"role": "user", "content": "Deploy?"},
            {"role": "assistant", "content": "Use the runbook."},
        ]
        assert load_conversation(factory, "acme", "private") == []
    finally:
        engine.dispose()
