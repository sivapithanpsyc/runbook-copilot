from typing import Literal, TypedDict

from app.services.retrieval import SearchHit


class ChatState(TypedDict, total=False):
    question: str
    tenant_id: str
    session_id: str
    document_ids: list[str] | None
    history: list[dict[str, str]]
    chunks: list[SearchHit]
    top_score: float | None
    decision: Literal["retrieve", "respond", "fallback", "refuse"]
    path: str
    answer: str
    citations: list[dict[str, str]]
