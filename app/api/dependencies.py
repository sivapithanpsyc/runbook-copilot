"""JWT authentication and role dependencies."""

import logging
from typing import Annotated
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from app.db.models import User

logger = logging.getLogger("runbookcopilot")
TenantIdentity = tuple[str, str]
bearer = HTTPBearer(auto_error=False)


async def get_authenticated_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="A valid bearer token is required")
    settings = request.app.state.settings
    try:
        payload = jwt.decode(credentials.credentials, settings.jwt_secret.get_secret_value(), algorithms=["HS256"])
        user_id = UUID(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError, TypeError):
        raise HTTPException(status_code=401, detail="Invalid or expired access token") from None
    session_factory = getattr(request.app.state, "session_factory", None)
    if session_factory is None:
        raise HTTPException(status_code=503, detail="Authentication is temporarily unavailable")
    with session_factory() as session:
        user = session.get(User, user_id)
        if user is not None:
            session.expunge(user)
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid or expired access token")
    return user


async def get_current_identity(
    user: Annotated[User, Depends(get_authenticated_user)],
) -> TenantIdentity:
    if user.must_change_password:
        raise HTTPException(status_code=403, detail="Change your temporary password before continuing")
    return user.tenant_id, user.role


async def require_admin(
    identity: Annotated[TenantIdentity, Depends(get_current_identity)],
) -> TenantIdentity:
    if identity[1] != "admin":
        raise HTTPException(status_code=403, detail="Admin role required")
    return identity
