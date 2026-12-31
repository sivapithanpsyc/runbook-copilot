"""Langfuse trace context helpers for existing OpenTelemetry spans."""

import hashlib
from contextlib import nullcontext
from typing import Any

from app.config import Settings


def chat_trace_context(
    settings: Settings,
    *,
    tenant_id: str,
    session_id: str | None,
    request_id: str | None,
    route: str,
) -> Any:
    """Attach safe, filterable Langfuse attributes to active OTel spans."""

    public_key_setting = getattr(settings, "langfuse_public_key", None)
    secret_key_setting = getattr(settings, "langfuse_secret_key", None)
    public_key = (
        public_key_setting.get_secret_value().strip()
        if public_key_setting
        else ""
    )
    secret_key = (
        secret_key_setting.get_secret_value().strip()
        if secret_key_setting
        else ""
    )
    if not public_key or not secret_key:
        return nullcontext()

    try:
        from langfuse import propagate_attributes
    except ImportError:
        return nullcontext()

    tenant_hash = hashlib.sha256(tenant_id.encode("utf-8")).hexdigest()[:16]
    metadata = {"route": route}
    if request_id:
        metadata["request_id"] = request_id

    return propagate_attributes(
        trace_name="runbook-copilot-chat",
        user_id=f"tenant-{tenant_hash}",
        session_id=session_id,
        tags=["runbook-copilot", route],
        metadata=metadata,
    )
