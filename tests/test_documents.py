from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient
from qdrant_client import QdrantClient, models
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from app.api.dependencies import require_admin
from app.api.routes.documents import router as documents_router
from app.db.session import initialize_database
from app.services.chunking import Chunk
from app.services.retrieval import RetrievalService

class FakeEmbeddingService:
    def embed_texts(self, texts):
        return [[0.0, 1.0, 0.0, 0.0] for _ in texts]


class FakeRetrievalService:
    def __init__(self):
        self.upserts = []
        self.deletes = []

    def upsert_chunks(self, chunks, vectors, *, tenant_id, document_id):
        self.upserts.append((chunks, vectors, tenant_id, document_id))
        return len(chunks)

    def delete_document(self, document_id, *, tenant_id):
        self.deletes.append((document_id, tenant_id))
        return 2


def make_test_client(max_upload_bytes=128):
    app = FastAPI()
    app.include_router(documents_router)
    app.dependency_overrides[require_admin] = lambda: ("acme", "admin")
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    app.state.session_factory = initialize_database(
        engine,
        [("test-acme-admin-key", "acme", "admin")],
    )
    app.state.settings = SimpleNamespace(
        max_upload_bytes=max_upload_bytes,
        chunk_size=64,
        chunk_overlap=8,
    )
    app.state.embedding_service = FakeEmbeddingService()
    app.state.answer_cache = FakeAnswerCache()
    app.state.retrieval_service = FakeRetrievalService()
    return TestClient(app), app


def test_upload_lists_and_deletes_document():
    client, app = make_test_client()

    upload_response = client.post(
        "/documents",
        files={"file": ("deploy.md", b"# Deploy\nRestore the previous release.", "text/markdown")},
    )

    assert upload_response.status_code == 201
    result = upload_response.json()
    assert result["chunks"] == 1
    document_id = result["document_id"]
    stored_chunks, stored_vectors, tenant_id, stored_id = app.state.retrieval_service.upserts[0]
    assert stored_chunks[0].header_path == "Deploy"
    assert len(stored_vectors) == 1
    assert (tenant_id, stored_id) == ("acme", document_id)

    list_response = client.get("/documents")
    assert list_response.status_code == 200
    assert list_response.json() == [
        {"document_id": document_id, "filename": "deploy.md", "chunks": 1}
    ]

    delete_response = client.delete(f"/documents/{document_id}")
    assert delete_response.status_code == 200
    assert delete_response.json() == {"document_id": document_id, "points_removed": 2}
    assert app.state.retrieval_service.deletes == [(document_id, "acme")]
    assert client.get("/documents").json() == []
    assert client.delete(f"/documents/{document_id}").status_code == 404


def test_non_markdown_upload_is_rejected():
    client, app = make_test_client()

    response = client.post(
        "/documents",
        files={"file": ("notes.pdf", b"not markdown", "application/pdf")},
    )

    assert response.status_code == 415
    assert response.json()["detail"] == "Only .md files are accepted"
    assert app.state.retrieval_service.upserts == []


def test_oversized_upload_is_rejected():
    client, app = make_test_client(max_upload_bytes=8)

    response = client.post(
        "/documents",
        files={"file": ("large.md", b"# Deploy\ncontent", "text/markdown")},
    )

    assert response.status_code == 413
    assert "8-byte upload limit" in response.json()["detail"]
    assert app.state.retrieval_service.upserts == []


def test_invalid_utf8_and_empty_markdown_are_rejected():
    client, app = make_test_client()

    invalid_utf8 = client.post(
        "/documents",
        files={"file": ("bad.md", b"\xff\xfe", "text/markdown")},
    )
    empty = client.post(
        "/documents",
        files={"file": ("empty.md", b"", "text/markdown")},
    )
    no_section_content = client.post(
        "/documents",
        files={"file": ("heading.md", b"# Heading only", "text/markdown")},
    )

    assert invalid_utf8.status_code == 400
    assert invalid_utf8.json()["detail"] == "The file must use UTF-8 encoding"
    assert empty.status_code == 400
    assert no_section_content.status_code == 400
    assert app.state.retrieval_service.upserts == []


def test_qdrant_delete_is_scoped_to_tenant_and_document():
    client = QdrantClient(":memory:")
    collection = "document-delete-test"
    client.create_collection(
        collection_name=collection,
        vectors_config=models.VectorParams(size=4, distance=models.Distance.COSINE),
    )
    service = RetrievalService(
        client=client,
        collection_name=collection,
        vector_size=4,
        embedding_service=SimpleNamespace(dimension=4),
    )
    chunks = [
        Chunk(0, "first", "Deploy", "deploy.md"),
        Chunk(1, "second", "Deploy", "deploy.md"),
    ]
    vectors = [[0.0, 1.0, 0.0, 0.0] for _ in chunks]

    try:
        service.upsert_chunks(chunks, vectors, tenant_id="demo", document_id="doc-1")
        service.upsert_chunks(chunks, vectors, tenant_id="other", document_id="doc-1")

        removed = service.delete_document("doc-1", tenant_id="demo")

        assert removed == 2
        assert client.count(
            collection_name=collection,
            count_filter=models.Filter(
                must=[models.FieldCondition(key="tenant_id", match=models.MatchValue(value="demo"))]
            ),
            exact=True,
        ).count == 0
        assert client.count(
            collection_name=collection,
            count_filter=models.Filter(
                must=[models.FieldCondition(key="tenant_id", match=models.MatchValue(value="other"))]
            ),
            exact=True,
        ).count == 2
    finally:
        client.close()

class FakeAnswerCache:
    async def get(self, tenant_id, question):
        return None

    async def set(self, tenant_id, question, value):
        pass

    async def invalidate_tenant(self, tenant_id, reason):
        pass