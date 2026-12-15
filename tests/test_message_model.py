import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db.models import Base, Message, Tenant


def make_engine():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return engine


def test_message_table_has_tenant_session_time_index():
    assert Message.__tablename__ == "messages"
    assert set(Message.__table__.columns.keys()) == {
        "id",
        "tenant_id",
        "session_id",
        "role",
        "text",
        "created_at",
    }

    index = next(
        index
        for index in Message.__table__.indexes
        if index.name == "ix_messages_tenant_session_created_at"
    )
    assert list(index.columns.keys()) == ["tenant_id", "session_id", "created_at"]


def test_messages_are_retrieved_only_for_the_requested_tenant_and_session():
    engine = make_engine()
    try:
        with Session(engine) as session:
            session.add_all(
                [Tenant(id="acme", name="Acme"), Tenant(id="globex", name="Globex")]
            )
            session.flush()
            session.add_all(
                [
                    Message(
                        tenant_id="acme",
                        session_id="session-1",
                        role="user",
                        text="How do I deploy?",
                    ),
                    Message(
                        tenant_id="acme",
                        session_id="session-2",
                        role="assistant",
                        text="Other Acme session",
                    ),
                    Message(
                        tenant_id="globex",
                        session_id="session-1",
                        role="assistant",
                        text="Other tenant session",
                    ),
                ]
            )
            session.commit()

            messages = session.scalars(
                select(Message)
                .where(
                    Message.tenant_id == "acme",
                    Message.session_id == "session-1",
                )
                .order_by(Message.created_at, Message.id)
            ).all()

        assert [(message.role, message.text) for message in messages] == [
            ("user", "How do I deploy?")
        ]
    finally:
        engine.dispose()


def test_message_role_must_be_user_or_assistant():
    engine = make_engine()
    try:
        with Session(engine) as session:
            session.add(Tenant(id="acme", name="Acme"))
            session.commit()
            session.add(
                Message(
                    tenant_id="acme",
                    session_id="session-1",
                    role="system",
                    text="This role is not allowed",
                )
            )

            with pytest.raises(IntegrityError):
                session.commit()
    finally:
        engine.dispose()
