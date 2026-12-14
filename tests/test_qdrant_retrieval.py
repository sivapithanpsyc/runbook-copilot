from pathlib import Path
from uuid import uuid4
import pytest
from qdrant_client import QdrantClient, models

from qdrant_client import QdrantClient

from app.config import get_settings
from app.services import retrieval
from app.services.chunking import chunk_markdown
from app.services.embeddings import get_embedding_service
from app.services.retrieval import RetrievalService

def test_embedding_vectors_round_trip_through_qdrant():
    settings = get_settings()
    collection_name = f"test_runbook_chunks_{uuid4().hex}"

    embedding_service = get_embedding_service(
        settings.embedding_model,
        settings.embedding_dimension,
    )
    client = QdrantClient(url=settings.qdrant_url, timeout=5.0)
    retrieval = RetrievalService(
        client=client,
        collection_name=collection_name,
        vector_size=settings.embedding_dimension,
        embedding_service=embedding_service,
        top_k=settings.top_k,
        min_score=settings.min_score,
    )

    try:
        retrieval.ensure_collection()

        sample_path = Path(__file__).resolve().parents[1] / "samples" / "deploy.md"
        markdown = sample_path.read_text(encoding="utf-8")

        chunks = chunk_markdown(markdown, source_name=sample_path.name)
        vectors = embedding_service.embed_texts([chunk.text for chunk in chunks])

        assert len(vectors) == len(chunks)

        stored = retrieval.upsert_chunks(
            chunks,
            vectors,
            tenant_id="demo",
            document_id="deploy-test",
        )
        assert stored == len(chunks)

        question = "What are the rollback steps for a failed deployment?"
        hits = retrieval.search(question, tenant_id="demo", top_k=3)

        assert len(hits) == 3
        assert "Rollback" in hits[0].header_path

        two_hits = retrieval.search(
            question,
            tenant_id="demo",
            top_k=2,
    )
        assert len(two_hits) == 2

        other_tenant_hits = retrieval.search(
            question,
            tenant_id="other",
            top_k=3,
        )
        assert other_tenant_hits == []

        info = client.get_collection(collection_name)
        assert info.config.params.vectors.size == settings.embedding_dimension
    finally:
        if client.collection_exists(collection_name):
            client.delete_collection(collection_name)
        client.close()

def test_existing_collection_with_wrong_dimension_fails():
    settings = get_settings()
    collection_name = f"test_wrong_size_{uuid4().hex}"
    embedding_service = get_embedding_service(
        settings.embedding_model,
        settings.embedding_dimension,
    )
    client = QdrantClient(url=settings.qdrant_url, timeout=5.0)

    try:
        client.create_collection(
            collection_name=collection_name,
            vectors_config=models.VectorParams(
                size=settings.embedding_dimension - 1,
                distance=models.Distance.COSINE,
            ),
        )

        service = RetrievalService(
            client=client,
            collection_name=collection_name,
            vector_size=settings.embedding_dimension,
            embedding_service=embedding_service,
            top_k=settings.top_k,
            min_score=settings.min_score,
        )

        with pytest.raises(ValueError, match="has vector size"):
            service.ensure_collection()
    finally:
        if client.collection_exists(collection_name):
            client.delete_collection(collection_name)
        client.close()