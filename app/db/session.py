"""Database engine, session factory, and idempotent tenant seeding."""

from collections.abc import Iterable
from hashlib import sha256

from sqlalchemy import Engine, create_engine, delete
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import APIKey, Base, Tenant


def hash_api_key(api_key: str) -> str:
    """Return a non-reversible SHA-256 digest for API-key lookup."""

    return sha256(api_key.encode("utf-8")).hexdigest()


def make_engine(database_url: str) -> Engine:
    return create_engine(database_url, pool_pre_ping=True)


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False)


def initialize_database(
    engine: Engine,
    seeded_keys: Iterable[tuple[str, str, str]],
) -> sessionmaker[Session]:
    """Create tables and ensure the configured tenant keys exist."""

    Base.metadata.create_all(engine)
    factory = make_session_factory(engine)
    with factory.begin() as session:
        for tenant_id, name in (("acme", "Acme"), ("globex", "Globex")):
            if session.get(Tenant, tenant_id) is None:
                session.add(Tenant(id=tenant_id, name=name))
        session.flush()

        for api_key, tenant_id, role in seeded_keys:
            digest = hash_api_key(api_key)
            existing = session.get(APIKey, digest)
            if existing is not None and (existing.tenant_id, existing.role) != (tenant_id, role):
                raise ValueError("A configured API key is already assigned to another identity")
            if existing is None:
                session.add(APIKey(key_hash=digest, tenant_id=tenant_id, role=role))
            session.execute(
                delete(APIKey).where(
                    APIKey.tenant_id == tenant_id,
                    APIKey.role == role,
                    APIKey.key_hash != digest,
                )
            )
    return factory
