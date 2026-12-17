"""Tenant-scoped persistence helpers for chat conversation history."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import Message


def load_history(
    session_factory: sessionmaker[Session],
    tenant_id: str,
    session_id: str,
    *,
    max_turns: int = 5,
) -> list[dict[str, str]]:
    """Load up to the latest N user/assistant exchanges in chronological order."""

    if max_turns < 1:
        raise ValueError("max_turns must be at least 1")

    with session_factory() as session:
        messages = session.scalars(
            select(Message)
            .where(
                Message.tenant_id == tenant_id,
                Message.session_id == session_id,
            )
            .order_by(Message.created_at.desc(), Message.id.desc())
            .limit(max_turns * 2)
        ).all()

    return [
        {"role": message.role, "content": message.text}
        for message in reversed(messages)
    ]


def list_conversations(
    session_factory: sessionmaker[Session], tenant_id: str
) -> list[dict[str, object]]:
    """Return conversation summaries for one tenant, newest activity first."""

    with session_factory() as session:
        rows = session.execute(
            select(
                Message.session_id,
                func.max(Message.created_at).label("updated_at"),
                func.count(Message.id).label("message_count"),
            )
            .where(Message.tenant_id == tenant_id)
            .group_by(Message.session_id)
            .order_by(func.max(Message.created_at).desc(), Message.session_id)
        ).all()
        summaries = []
        for session_id, updated_at, message_count in rows:
            first_question = session.scalar(
                select(Message.text)
                .where(
                    Message.tenant_id == tenant_id,
                    Message.session_id == session_id,
                    Message.role == "user",
                )
                .order_by(Message.created_at, Message.id)
                .limit(1)
            )
            summaries.append({
                "session_id": session_id,
                "title": first_question or "New conversation",
                "updated_at": updated_at,
                "message_count": message_count,
            })
    return summaries


def load_conversation(
    session_factory: sessionmaker[Session], tenant_id: str, session_id: str
) -> list[dict[str, str]]:
    """Load every message for a conversation in chronological order."""

    with session_factory() as session:
        messages = session.scalars(
            select(Message)
            .where(Message.tenant_id == tenant_id, Message.session_id == session_id)
            .order_by(Message.created_at, Message.id)
        ).all()
    return [{"role": message.role, "content": message.text} for message in messages]


def save_exchange(
    session_factory: sessionmaker[Session],
    tenant_id: str,
    session_id: str,
    question: str,
    answer: str,
) -> None:
    """Persist a complete user/assistant exchange in one database transaction."""

    with session_factory.begin() as session:
        session.add_all(
            [
                Message(
                    tenant_id=tenant_id,
                    session_id=session_id,
                    role="user",
                    text=question,
                ),
                Message(
                    tenant_id=tenant_id,
                    session_id=session_id,
                    role="assistant",
                    text=answer,
                ),
            ]
        )
