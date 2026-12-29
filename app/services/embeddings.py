"""Local text embeddings backed by FastEmbed."""

import logging
import time
from functools import lru_cache

from fastembed import TextEmbedding
from opentelemetry import trace


logger = logging.getLogger("runbookcopilot")
tracer = trace.get_tracer(__name__)

class EmbeddingService:
    """Load one local model and reuse it for documents and queries."""

    def __init__(self, model_name: str, expected_dimension: int) -> None:
        started_at = time.perf_counter()
        self.model_name = model_name
        self.expected_dimension = expected_dimension
        self._model = TextEmbedding(model_name=model_name)
        self.dimension = self._model.embedding_size
        if self.dimension != expected_dimension:
            raise ValueError(
                f"Embedding model {model_name!r} returns {self.dimension} dimensions; "
                f"EMBEDDING_DIMENSION is {expected_dimension}"
            )
        load_ms = (time.perf_counter() - started_at) * 1000
        logger.info(
            "embeddings.model_loaded model=%s dim=%d load_ms=%.2f",
            model_name,
            self.dimension,
            load_ms,
        )

    @tracer.start_as_current_span("embed.texts")
    def embed_texts(self, texts: list[str], batch_size: int = 32) -> list[list[float]]:
        """Embed document chunks in batches and return ordinary Python vectors."""

        if not texts:
            return []
        started_at = time.perf_counter()
        vectors = [vector.tolist() for vector in self._model.embed(texts, batch_size=batch_size)]
        self._validate_vectors(vectors, expected_count=len(texts))
        took_ms = (time.perf_counter() - started_at) * 1000
        logger.info(
            "embeddings.done texts=%d batch_size=%d dim=%d took_ms=%.2f",
            len(texts),
            batch_size,
            self.dimension,
            took_ms,
        )
        return vectors

    @tracer.start_as_current_span("embed.query")
    def embed_query(self, text: str) -> list[float]:
        """Embed one search question using the same model as document chunks."""

        started_at = time.perf_counter()
        vectors = [vector.tolist() for vector in self._model.query_embed(text)]
        self._validate_vectors(vectors, expected_count=1)
        took_ms = (time.perf_counter() - started_at) * 1000
        logger.info(
            "embeddings.done texts=1 batch_size=1 dim=%d took_ms=%.2f",
            self.dimension,
            took_ms,
        )
        return vectors[0]

    def _validate_vectors(self, vectors: list[list[float]], expected_count: int) -> None:
        if len(vectors) != expected_count:
            raise RuntimeError(
                f"Embedding model returned {len(vectors)} vectors for {expected_count} texts"
            )
        if any(len(vector) != self.dimension for vector in vectors):
            raise RuntimeError(
                f"Embedding model returned a vector with the wrong dimension; expected {self.dimension}"
            )


@lru_cache(maxsize=1)
def get_embedding_service(model_name: str, expected_dimension: int) -> EmbeddingService:
    """Return the process-wide model instance; load it only once."""

    return EmbeddingService(model_name, expected_dimension)
