"""Tenant-scoped persistence helpers for chat conversation history."""

from sqlalchemy import select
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
