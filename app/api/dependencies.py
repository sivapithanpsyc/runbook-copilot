"""API-key authentication and role dependencies."""

import logging
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy import select

from app.db.models import APIKey
from app.db.session import hash_api_key


logger = logging.getLogger("runbookcopilot")
TenantIdentity = tuple[str, str]


async def get_current_identity(
    request: Request,
    api_key: Annotated[str | None, Header(alias="X-API-Key")] = None,
) -> TenantIdentity:
    if not api_key:
        logger.warning("auth.failed reason=missing_key")
        raise HTTPException(status_code=401, detail="A valid X-API-Key header is required")

    session_factory = getattr(request.app.state, "session_factory", None)
    if session_factory is None:
        logger.error("auth.unavailable reason=database_not_initialized")
        raise HTTPException(status_code=503, detail="Authentication is temporarily unavailable")

    with session_factory() as session:
        identity_row = session.execute(
            select(APIKey.tenant_id, APIKey.role).where(
                APIKey.key_hash == hash_api_key(api_key)
            )
        ).one_or_none()

    if identity_row is None:
        logger.warning("auth.failed reason=unknown_key")
        raise HTTPException(status_code=401, detail="A valid X-API-Key header is required")

    tenant_id, role = identity_row
    logger.info("auth.ok tenant=%s role=%s", tenant_id, role)
    return tenant_id, role


async def require_admin(
    identity: Annotated[TenantIdentity, Depends(get_current_identity)],
) -> TenantIdentity:
    if identity[1] != "admin":
        logger.warning("auth.denied tenant=%s role=%s required=admin", *identity)
        raise HTTPException(status_code=403, detail="Admin role required")
    return identity
