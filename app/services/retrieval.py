"""Qdrant storage and tenant-filtered vector search."""

import inspect
import json
import logging
import math
import time
from dataclasses import dataclass
from functools import lru_cache
from typing import Any
from uuid import NAMESPACE_URL, uuid5
from opentelemetry import trace


from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever
from pydantic import Field
from qdrant_client import QdrantClient, models

from app.config import get_settings
from app.services.chunking import Chunk
from app.services.embeddings import EmbeddingService, get_embedding_service


logger = logging.getLogger("runbookcopilot")
tracer = trace.get_tracer(__name__)

@dataclass(frozen=True, slots=True)
class SearchHit:
    """A retrieved chunk and its Qdrant cosine similarity score."""

    point_id: str
    score: float
    tenant_id: str
    document_id: str
    chunk_index: int
    source_name: str
    header_path: str
    text: str


class TenantQdrantRetriever(BaseRetriever):
    """Adapt RetrievalService.search while requiring tenant and result limit."""

    retrieval_service: Any = Field(exclude=True)
    tenant_id: str = Field(min_length=1)
    top_k: int = Field(gt=0)
    document_ids: list[str] | None = None

    def _get_relevant_documents(self, query: str, *, run_manager) -> list[Document]:
        search_parameters = inspect.signature(self.retrieval_service.search).parameters
        accepts_kwargs = any(
            parameter.kind is inspect.Parameter.VAR_KEYWORD
            for parameter in search_parameters.values()
        )
        search_kwargs: dict[str, Any] = {"tenant_id": self.tenant_id}
        if "top_k" in search_parameters or accepts_kwargs:
            search_kwargs["top_k"] = self.top_k
        if self.document_ids and ("document_ids" in search_parameters or accepts_kwargs):
            search_kwargs["document_ids"] = self.document_ids

        hits: list[SearchHit] = self.retrieval_service.search(query, **search_kwargs)
        return [
            Document(
                page_content=hit.text,
                metadata={
                    "document_id": hit.document_id,
                    "chunk_index": hit.chunk_index,
                    "source_name": hit.source_name,
                    "header_path": hit.header_path,
                    "chunk_id": f"{hit.source_name}#{hit.chunk_index}",
                    "score": hit.score,
                    "tenant_id": hit.tenant_id,
                    "point_id": hit.point_id,
                },
            )
            for hit in hits
        ]


class RetrievalService:
    """Persist chunk vectors and search them with a required tenant filter."""

    def __init__(
        self,
        *,
        client: QdrantClient,
        collection_name: str,
        vector_size: int,
        embedding_service: EmbeddingService,
        top_k: int = 5,
        min_score: float = 0.5,
    ) -> None:
        if vector_size <= 0:
            raise ValueError("vector_size must be greater than zero")
        if embedding_service.dimension != vector_size:
            raise ValueError(
                f"Embedding dimension {embedding_service.dimension} does not match "
                f"Qdrant vector size {vector_size}"
            )
        if top_k <= 0:
            raise ValueError("top_k must be greater than zero")
        if not -1.0 <= min_score <= 1.0:
            raise ValueError("min_score must be between -1.0 and 1.0")

        self._client = client
        self.collection_name = collection_name
        self.vector_size = vector_size
        self.embedding_service = embedding_service
        self.top_k = top_k
        self.min_score = min_score

    def ensure_collection(self) -> None:
        """Create the cosine collection and tenant index, or validate existing size."""

        started = time.perf_counter()
        created = False
        try:
            if self._client.collection_exists(self.collection_name):
                info = self._client.get_collection(self.collection_name)
                vectors = info.config.params.vectors
                if isinstance(vectors, dict):
                    raise ValueError(
                        f"Collection {self.collection_name!r} uses named vectors; "
                        "this service expects one unnamed vector"
                    )
                actual_size = vectors.size
                if actual_size != self.vector_size:
                    raise ValueError(
                        f"Collection {self.collection_name!r} has vector size "
                        f"{actual_size}; configured EMBEDDING_DIMENSION is "
                        f"{self.vector_size}. Use a new collection name or rebuild "
                        "the collection after confirming its data can be discarded."
                    )
            else:
                self._client.create_collection(
                    collection_name=self.collection_name,
                    vectors_config=models.VectorParams(
                        size=self.vector_size,
                        distance=models.Distance.COSINE,
                    ),
                )
                created = True

            self._client.create_payload_index(
                collection_name=self.collection_name,
                field_name="tenant_id",
                field_schema=models.PayloadSchemaType.KEYWORD,
                wait=True,
            )
        except ValueError as exc:
            took_ms = (time.perf_counter() - started) * 1000
            logger.error(
                "qdrant.collection_invalid collection=%s vector_size=%d "
                "error=%s took_ms=%.2f",
                self.collection_name,
                self.vector_size,
                str(exc),
                took_ms,
            )
            raise
        except Exception as exc:
            took_ms = (time.perf_counter() - started) * 1000
            logger.error(
                "qdrant.collection_failed collection=%s operation=ensure "
                "error_type=%s took_ms=%.2f",
                self.collection_name,
                type(exc).__name__,
                took_ms,
            )
            raise

        took_ms = (time.perf_counter() - started) * 1000
        logger.info(
            "qdrant.collection ensured=%s size=%d distance=cosine created=%s "
            "tenant_index=true took_ms=%.2f",
            self.collection_name,
            self.vector_size,
            str(created).lower(),
            took_ms,
        )

    @tracer.start_as_current_span("qdrant.upsert_chunks")
    def upsert_chunks(
        self,
        chunks: list[Chunk],
        vectors: list[list[float]],
        *,
        tenant_id: str,
        document_id: str,
    ) -> int:
        """Upsert chunk vectors with metadata; repeated calls replace the same points."""

        self._validate_identity(tenant_id, "tenant_id")
        self._validate_identity(document_id, "document_id")
        if len(chunks) != len(vectors):
            raise ValueError(
                f"Received {len(chunks)} chunks but {len(vectors)} vectors"
            )
        if not chunks:
            logger.info(
                "qdrant.upsert document_id=%s tenant_id=%s points=0 "
                "result=skipped took_ms=0.00",
                document_id,
                tenant_id,
            )
            return 0

        for index, vector in enumerate(vectors):
            if len(vector) != self.vector_size:
                raise ValueError(
                    f"Vector {index} has dimension {len(vector)}; "
                    f"expected {self.vector_size}"
                )
            if not all(math.isfinite(value) for value in vector):
                raise ValueError(f"Vector {index} contains a non-finite value")

        points = []
        for chunk, vector in zip(chunks, vectors, strict=True):
            point_id = str(
                uuid5(
                    NAMESPACE_URL,
                    f"runbookcopilot:{tenant_id}:{document_id}:{chunk.chunk_index}",
                )
            )
            points.append(
                models.PointStruct(
                    id=point_id,
                    vector=vector,
                    payload={
                        "tenant_id": tenant_id,
                        "document_id": document_id,
                        "chunk_index": chunk.chunk_index,
                        "source_name": chunk.source_name,
                        "header_path": chunk.header_path,
                        "text": chunk.text,
                    },
                )
            )

        started = time.perf_counter()
        try:
            self._client.upsert(
                collection_name=self.collection_name,
                points=points,
                wait=True,
            )
        except Exception as exc:
            took_ms = (time.perf_counter() - started) * 1000
            logger.error(
                "qdrant.upsert_failed document_id=%s tenant_id=%s points=%d "
                "error_type=%s took_ms=%.2f",
                document_id,
                tenant_id,
                len(points),
                type(exc).__name__,
                took_ms,
            )
            raise

        took_ms = (time.perf_counter() - started) * 1000
        points_per_s = len(points) * 1000 / took_ms if took_ms else 0.0
        logger.info(
            "qdrant.upsert document_id=%s tenant_id=%s points=%d "
            "points_per_s=%.2f took_ms=%.2f",
            document_id,
            tenant_id,
            len(points),
            points_per_s,
            took_ms,
        )
        return len(points)

    def search(
        self,
        query: str,
        *,
        tenant_id: str,
        top_k: int | None = None,
        document_ids: list[str] | None = None,
    ) -> list[SearchHit]:
        """Embed a question and return its best matching chunks for one tenant."""

        self._validate_identity(tenant_id, "tenant_id")
        if not query.strip():
            raise ValueError("query must not be empty")
        limit = self.top_k if top_k is None else top_k
        if limit <= 0:
            raise ValueError("top_k must be greater than zero")

        started = time.perf_counter()
        embed_started = time.perf_counter()
        query_vector = self.embedding_service.embed_query(query)
        embed_ms = (time.perf_counter() - embed_started) * 1000
        if len(query_vector) != self.vector_size:
            raise ValueError(
                f"Query vector has dimension {len(query_vector)}; "
                f"expected {self.vector_size}"
            )

        must_conditions: list[models.Condition] = [
            models.FieldCondition(
                key="tenant_id",
                match=models.MatchValue(value=tenant_id),
            )
        ]
        if document_ids:
            must_conditions.append(
                models.FieldCondition(
                    key="document_id",
                    match=models.MatchAny(any=document_ids),
                )
            )

        qdrant_started = time.perf_counter()
        try:
            with tracer.start_as_current_span("qdrant.search") as span:
                response = self._client.query_points(
                    collection_name=self.collection_name,
                    query=query_vector,
                    query_filter=models.Filter(must=must_conditions),
                    limit=limit,
                    with_payload=True,
                    with_vectors=False,
                )
                span.set_attribute("retrieval.hits", len(response.points))
                
        except Exception as exc:
            took_ms = (time.perf_counter() - started) * 1000
            logger.error(
                "retrieval.failed collection=%s tenant_id=%s top_k=%d "
                "error_type=%s took_ms=%.2f",
                self.collection_name,
                tenant_id,
                limit,
                type(exc).__name__,
                took_ms,
            )
            raise
        qdrant_ms = (time.perf_counter() - qdrant_started) * 1000

        hits = [self._to_search_hit(point) for point in response.points]
        took_ms = (time.perf_counter() - started) * 1000
        top_score = hits[0].score if hits else None
        scores = [hit.score for hit in hits]
        min_returned_score = min(scores) if scores else None
        logger.info(
            "retrieval.done collection=%s top_k=%d filter=tenant_id:%s hits=%d "
            "top_score=%s min_returned_score=%s min_score=%.4f "
            "embed_ms=%.2f qdrant_ms=%.2f took_ms=%.2f",
            self.collection_name,
            limit,
            tenant_id,
            len(hits),
            f"{top_score:.4f}" if top_score is not None else "none",
            f"{min_returned_score:.4f}" if min_returned_score is not None else "none",
            self.min_score,
            embed_ms,
            qdrant_ms,
            took_ms,
        )
        for rank, hit in enumerate(hits, start=1):
            logger.info(
                "retrieval.hit rank=%d score=%.4f chunk=%s#%d header_path=%s",
                rank,
                hit.score,
                json.dumps(hit.source_name, ensure_ascii=True),
                hit.chunk_index,
                json.dumps(hit.header_path, ensure_ascii=True),
            )
        return hits

    def delete_document(self, document_id: str, *, tenant_id: str) -> int:
        """Delete one document's points for the specified tenant."""

        self._validate_identity(tenant_id, "tenant_id")
        self._validate_identity(document_id, "document_id")
        document_filter = models.Filter(
            must=[
                models.FieldCondition(
                    key="tenant_id",
                    match=models.MatchValue(value=tenant_id),
                ),
                models.FieldCondition(
                    key="document_id",
                    match=models.MatchValue(value=document_id),
                ),
            ]
        )

        started = time.perf_counter()
        try:
            points_removed = self._client.count(
                collection_name=self.collection_name,
                count_filter=document_filter,
                exact=True,
            ).count
            self._client.delete(
                collection_name=self.collection_name,
                points_selector=models.FilterSelector(filter=document_filter),
                wait=True,
            )
        except Exception as exc:
            took_ms = (time.perf_counter() - started) * 1000
            logger.error(
                "qdrant.delete_failed document_id=%s tenant_id=%s "
                "error_type=%s took_ms=%.2f",
                document_id,
                tenant_id,
                type(exc).__name__,
                took_ms,
            )
            raise

        took_ms = (time.perf_counter() - started) * 1000
        logger.info(
            "qdrant.delete document_id=%s tenant_id=%s points_removed=%d took_ms=%.2f",
            document_id,
            tenant_id,
            points_removed,
            took_ms,
        )
        return points_removed

    def close(self) -> None:
        """Close the underlying HTTP/gRPC client resources."""

        self._client.close()

    @staticmethod
    def _validate_identity(value: str, field_name: str) -> None:
        if not value or not value.strip():
            raise ValueError(f"{field_name} must not be empty")

    @staticmethod
    def _to_search_hit(point: Any) -> SearchHit:
        payload = point.payload or {}
        required = (
            "tenant_id",
            "document_id",
            "chunk_index",
            "source_name",
            "header_path",
            "text",
        )
        missing = [key for key in required if key not in payload]
        if missing:
            raise RuntimeError(
                "Qdrant returned a point without required payload fields: "
                + ", ".join(missing)
            )
        return SearchHit(
            point_id=str(point.id),
            score=float(point.score),
            tenant_id=str(payload["tenant_id"]),
            document_id=str(payload["document_id"]),
            chunk_index=int(payload["chunk_index"]),
            source_name=str(payload["source_name"]),
            header_path=str(payload["header_path"]),
            text=str(payload["text"]),
        )


@lru_cache(maxsize=1)
def get_retrieval_service() -> RetrievalService:
    """Build and cache the process-wide Qdrant retrieval service."""

    settings = get_settings()
    embeddings = get_embedding_service(
        settings.embedding_model,
        settings.embedding_dimension,
    )
    client = QdrantClient(url=settings.qdrant_url, timeout=5.0)
    return RetrievalService(
        client=client,
        collection_name=settings.qdrant_collection,
        vector_size=settings.embedding_dimension,
        embedding_service=embeddings,
        top_k=settings.top_k,
        min_score=settings.min_score,
    )
