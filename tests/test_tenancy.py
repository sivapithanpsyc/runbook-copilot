from types import SimpleNamespace

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.pool import StaticPool

from app.api.dependencies import TenantIdentity, get_current_identity, require_admin
from app.api.routes.chat import router as chat_router
from app.api.routes.documents import router as documents_router
from app.db.models import APIKey
from app.db.session import hash_api_key, initialize_database
from app.services.retrieval import SearchHit


KEYS = [
    ("acme-admin-test-key-001", "acme", "admin"),
    ("acme-member-test-key-001", "acme", "member"),
    ("globex-admin-test-key-001", "globex", "admin"),
    ("globex-member-test-key-001", "globex", "member"),
]


class FakeEmbeddingService:
    def embed_texts(self, texts):
        return [[0.0, 1.0, 0.0, 0.0] for _ in texts]


class TenantAwareRetrieval:
    min_score = 0.5

    def __init__(self):
        self.documents = {}
        self.search_calls = []
        self.delete_calls = []

    def upsert_chunks(self, chunks, vectors, *, tenant_id, document_id):
        self.documents[document_id] = (tenant_id, chunks)
        return len(chunks)

    def search(self, question, *, tenant_id):
        self.search_calls.append((question, tenant_id))
        for document_id, (owner, chunks) in self.documents.items():
            if owner == tenant_id and chunks:
                return [
                    SearchHit(
                        point_id=f"{document_id}:0",
                        score=0.9,
                        tenant_id=owner,
                        document_id=document_id,
                        chunk_index=chunks[0].chunk_index,
                        source_name=chunks[0].source_name,
                        header_path=chunks[0].header_path,
                        text=chunks[0].text,
                    )
                ]
        return []

    def delete_document(self, document_id, *, tenant_id):
        self.delete_calls.append((document_id, tenant_id))
        owned = self.documents.get(document_id)
        if owned is None or owned[0] != tenant_id:
            return 0
        del self.documents[document_id]
        return len(owned[1])


class FakeAnswerCache:
    async def invalidate_tenant(self, tenant_id, reason):
        return None


def make_client():
    app = FastAPI()
    app.include_router(documents_router)
    app.include_router(chat_router)
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    app.state.db_engine = engine
    app.state.session_factory = initialize_database(engine, KEYS)
    app.state.settings = SimpleNamespace(
        max_upload_bytes=1024,
        chunk_size=128,
        chunk_overlap=16,
        llm_model="groq/test-model",
        llm_timeout_seconds=5.0,
    )
    app.state.embedding_service = FakeEmbeddingService()
    app.state.retrieval_service = TenantAwareRetrieval()
    app.state.answer_cache = FakeAnswerCache()

    @app.get("/test/identity")
    async def identity(value: TenantIdentity = Depends(get_current_identity)):
        return {"tenant_id": value[0], "role": value[1]}

    @app.get("/test/admin")
    async def admin(value: TenantIdentity = Depends(require_admin)):
        return {"tenant_id": value[0], "role": value[1]}

    return TestClient(app), app


def test_api_keys_are_seeded_as_hashes_and_authentication_returns_identity():
    client, app = make_client()
    with app.state.session_factory() as session:
        stored_hashes = set(session.scalars(select(APIKey.key_hash)).all())

    assert stored_hashes == {hash_api_key(api_key) for api_key, _, _ in KEYS}
    assert all(api_key not in stored_hashes for api_key, _, _ in KEYS)
    assert client.get("/test/identity").status_code == 401
    assert client.get("/test/identity", headers={"X-API-Key": "unknown-test-key"}).status_code == 401
    assert client.get(
        "/test/identity", headers={"X-API-Key": KEYS[1][0]}
    ).json() == {"tenant_id": "acme", "role": "member"}
    assert client.get(
        "/test/admin", headers={"X-API-Key": KEYS[1][0]}
    ).status_code == 403
    assert client.get(
        "/test/admin", headers={"X-API-Key": KEYS[0][0]}
    ).json() == {"tenant_id": "acme", "role": "admin"}


def test_reseeding_rotates_the_configured_key_and_revokes_the_old_one():
    client, app = make_client()
    rotated = [
        ("acme-admin-rotated-key-001", "acme", "admin"),
        *KEYS[1:],
    ]
    initialize_database(app.state.db_engine, rotated)

    assert client.get(
        "/test/identity", headers={"X-API-Key": KEYS[0][0]}
    ).status_code == 401
    assert client.get(
        "/test/identity", headers={"X-API-Key": rotated[0][0]}
    ).json() == {"tenant_id": "acme", "role": "admin"}


def test_tenants_cannot_list_search_or_delete_each_others_documents(monkeypatch):
    client, app = make_client()

    async def fake_generate(question, hits, *, model, timeout_seconds):
        return f"Found it. [{hits[0].source_name}#{hits[0].chunk_index}]"

    monkeypatch.setattr("app.api.routes.chat.generate_answer", fake_generate)
    acme_admin = {"X-API-Key": KEYS[0][0]}
    globex_admin = {"X-API-Key": KEYS[2][0]}
    globex_member = {"X-API-Key": KEYS[3][0]}

    uploaded = client.post(
        "/documents",
        headers=acme_admin,
        files={"file": ("private.md", b"# Private\nAcme-only runbook content.", "text/markdown")},
    )
    assert uploaded.status_code == 201
    document_id = uploaded.json()["document_id"]

    assert client.get("/documents", headers=globex_admin).json() == []
    assert client.delete(f"/documents/{document_id}", headers=globex_admin).status_code == 404
    assert app.state.retrieval_service.delete_calls == []

    acme_answer = client.post(
        "/chat", headers={"X-API-Key": KEYS[1][0]}, json={"question": "private runbook?"}
    )
    globex_answer = client.post(
        "/chat", headers=globex_member, json={"question": "private runbook?"}
    )
    assert acme_answer.status_code == 200
    assert acme_answer.json()["answer"].startswith("Found it.")
    assert globex_answer.status_code == 200
    assert globex_answer.json() == {"answer": "I don't know"}
    assert app.state.retrieval_service.search_calls == [
        ("private runbook?", "acme"),
        ("private runbook?", "globex"),
    ]

    assert client.post(
        "/documents",
        headers=globex_member,
        files={"file": ("member.md", b"# Member\nNot allowed.", "text/markdown")},
    ).status_code == 403
    deleted = client.delete(f"/documents/{document_id}", headers=acme_admin)
    assert deleted.status_code == 200
    assert app.state.retrieval_service.delete_calls == [(document_id, "acme")]

