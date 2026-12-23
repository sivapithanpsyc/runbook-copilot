"""Signup and signin endpoints."""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import bcrypt
import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.dependencies import TenantIdentity, get_authenticated_user, require_admin
from app.db.models import Tenant, User

router = APIRouter(prefix="/auth", tags=["auth"])


class SignupRequest(BaseModel):
    full_name: str = Field(min_length=1, max_length=255)
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)


class SigninRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=72)


class MemberCreateRequest(SignupRequest):
    pass

class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=72)
    new_password: str = Field(min_length=8, max_length=72)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    full_name: str
    email: str
    tenant_id: str


def _response(user: User, request: Request) -> dict:
    settings = request.app.state.settings
    expires = datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_expire_minutes)
    token = jwt.encode({"sub": str(user.id), "exp": expires}, settings.jwt_secret.get_secret_value(), algorithm="HS256")
    return {"access_token": token, "token_type": "bearer", "expires_at": expires.isoformat(), "user": {"id": str(user.id), "full_name": user.full_name, "email": user.email, "tenant_id": user.tenant_id, "role": user.role, "must_change_password": user.must_change_password}}


@router.post("/signup", status_code=status.HTTP_201_CREATED)
def signup(body: SignupRequest, request: Request) -> dict:
    email = str(body.email).strip().casefold()
    factory = request.app.state.session_factory
    try:
        with factory.begin() as session:
            if session.scalar(select(User.id).where(User.email == email)) is not None:
                raise HTTPException(status_code=409, detail="An account with this email already exists")
            tenant_id = str(uuid4())
            tenant = Tenant(id=tenant_id, name=f"{body.full_name.strip()}'s workspace"[:128])
            user = User(id=uuid4(), full_name=body.full_name.strip(), email=email,
                        password_hash=bcrypt.hashpw(body.password.encode(), bcrypt.gensalt()).decode(),
                        tenant_id=tenant_id, role="admin")
            session.add_all([tenant, user])
            session.flush()
    except IntegrityError:
        raise HTTPException(status_code=409, detail="An account with this email already exists") from None
    return _response(user, request)


@router.post("/signin")
def signin(body: SigninRequest, request: Request) -> dict:
    email = str(body.email).strip().casefold()
    with request.app.state.session_factory() as session:
        user = session.scalar(select(User).where(User.email == email))
        if user is None or not bcrypt.checkpw(body.password.encode(), user.password_hash.encode()):
            raise HTTPException(status_code=401, detail="Invalid email or password")
        # Detached fields are safe because the session factory uses expire_on_commit=False.
        return _response(user, request)


@router.post("/members", status_code=status.HTTP_201_CREATED)
def create_member(
    body: MemberCreateRequest,
    request: Request,
    identity: TenantIdentity = Depends(require_admin),
) -> dict:
    email = str(body.email).strip().casefold()
    try:
        with request.app.state.session_factory.begin() as session:
            if session.scalar(select(User.id).where(User.email == email)) is not None:
                raise HTTPException(status_code=409, detail="An account with this email already exists")
            user = User(
                id=uuid4(), full_name=body.full_name.strip(), email=email,
                password_hash=bcrypt.hashpw(body.password.encode(), bcrypt.gensalt()).decode(),
                tenant_id=identity[0], role="member", must_change_password=True,
            )
            session.add(user)
            session.flush()
    except IntegrityError:
        raise HTTPException(status_code=409, detail="An account with this email already exists") from None
    return {"id": str(user.id), "full_name": user.full_name, "email": user.email, "role": user.role, "tenant_id": user.tenant_id}


@router.post("/change-password")
def change_password(
    request: Request,
    body: ChangePasswordRequest,
    user: User = Depends(get_authenticated_user),
) -> dict:
    if not bcrypt.checkpw(body.current_password.encode(), user.password_hash.encode()):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    with request.app.state.session_factory.begin() as session:
        current = session.get(User, user.id)
        if current is None:
            raise HTTPException(status_code=401, detail="User account is unavailable")
        current.password_hash = bcrypt.hashpw(body.new_password.encode(), bcrypt.gensalt()).decode()
        current.must_change_password = False
    return {"status": "password_changed"}
