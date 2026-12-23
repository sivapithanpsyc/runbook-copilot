from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import jwt
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from app.api.dependencies import TenantIdentity, get_current_identity
from app.api.routes.auth import router as auth_router
from app.db.models import User
from app.db.session import initialize_database

SECRET = "unit-test-secret-that-is-at-least-32-characters"


def make_client():
    app = FastAPI()
    app.include_router(auth_router)
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    app.state.session_factory = initialize_database(engine)
    app.state.settings = SimpleNamespace(jwt_secret=SimpleNamespace(get_secret_value=lambda: SECRET), jwt_expire_minutes=60)

    @app.get("/protected")
    async def protected(identity: TenantIdentity = Depends(get_current_identity)):
        return {"tenant_id": identity[0], "role": identity[1]}

    return TestClient(app), app


def test_signup_signin_duplicates_invalid_credentials_and_protected_jwt():
    client, _ = make_client()
    details = {"full_name": "Ada Lovelace", "email": "Ada@example.com", "password": "correct-horse-1"}
    signup = client.post("/auth/signup", json=details)
    assert signup.status_code == 201
    data = signup.json()
    assert data["user"]["id"]
    assert data["user"]["tenant_id"]
    assert data["token_type"] == "bearer"
    assert client.post("/auth/signup", json=details).status_code == 409
    assert client.post("/auth/signin", json={"email": "ada@example.com", "password": "wrong-password"}).status_code == 401
    signed_in = client.post("/auth/signin", json={"email": "ADA@example.com", "password": details["password"]})
    assert signed_in.status_code == 200
    assert client.get("/protected").status_code == 401
    headers = {"Authorization": f"Bearer {signed_in.json()['access_token']}"}
    assert client.get("/protected", headers=headers).json() == {"tenant_id": data["user"]["tenant_id"], "role": "admin"}
    assert client.get("/protected", headers={"Authorization": "Bearer invalid"}).status_code == 401


def test_expired_jwt_is_rejected():
    client, app = make_client()
    user = client.post("/auth/signup", json={"full_name": "Test User", "email": "test@example.com", "password": "password-123"}).json()["user"]
    expired = jwt.encode({"sub": user["id"], "exp": datetime.now(timezone.utc) - timedelta(seconds=1)}, SECRET, algorithm="HS256")
    assert client.get("/protected", headers={"Authorization": f"Bearer {expired}"}).status_code == 401


def test_password_is_hashed_in_database():
    client, app = make_client()
    password = "password-123"
    client.post("/auth/signup", json={"full_name": "Test User", "email": "test@example.com", "password": password})
    with app.state.session_factory() as session:
        user = session.query(User).filter_by(email="test@example.com").one()
        assert user.password_hash != password
        assert user.password_hash.startswith("$2")


def test_admin_creates_member_in_same_tenant_and_member_must_change_password():
    client, _ = make_client()
    admin = client.post("/auth/signup", json={"full_name": "Workspace Admin", "email": "admin@example.com", "password": "admin-password-1"}).json()
    admin_headers = {"Authorization": f"Bearer {admin['access_token']}"}
    created = client.post("/auth/members", headers=admin_headers, json={"full_name": "New Member", "email": "member@example.com", "password": "temporary-123"})
    assert created.status_code == 201
    assert created.json()["tenant_id"] == admin["user"]["tenant_id"]
    assert created.json()["role"] == "member"

    member = client.post("/auth/signin", json={"email": "member@example.com", "password": "temporary-123"}).json()
    assert member["user"]["must_change_password"] is True
    member_headers = {"Authorization": f"Bearer {member['access_token']}"}
    assert client.get("/protected", headers=member_headers).status_code == 403
    assert client.post("/auth/members", headers=member_headers, json={"full_name": "Another", "email": "another@example.com", "password": "temporary-123"}).status_code == 403
    changed = client.post("/auth/change-password", headers=member_headers, json={"current_password": "temporary-123", "new_password": "private-password-2"})
    assert changed.status_code == 200
    member = client.post("/auth/signin", json={"email": "member@example.com", "password": "private-password-2"}).json()
    assert member["user"]["must_change_password"] is False
    assert client.get("/protected", headers={"Authorization": f"Bearer {member['access_token']}"}).json() == {"tenant_id": admin["user"]["tenant_id"], "role": "member"}
