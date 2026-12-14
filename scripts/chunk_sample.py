import logging
import numpy as np
from pathlib import Path

from app.logging_config import configure_logging
from app.services.chunking import chunk_markdown
from app.config import get_chunking_settings, get_settings
from app.services.embeddings import get_embedding_service


def main() -> None:
    logger = configure_logging()

    sample_path = Path(__file__).resolve().parents[1] / "samples" / "deploy.md"
    chunk_settings = get_chunking_settings()
    app_settings = get_settings()

    chunks = chunk_markdown(
        sample_path.read_text(encoding="utf-8"),
        source_name=sample_path.name,
        chunk_size=chunk_settings.chunk_size,
        chunk_overlap=chunk_settings.chunk_overlap,
    )

    embedding_service = get_embedding_service(
        app_settings.embedding_model,
        app_settings.embedding_dimension,
    )
    chunk_vectors = embedding_service.embed_texts([chunk.text for chunk in chunks])

    related_question = "How do I roll back a deployment?"
    unrelated_question = "How do I bake sourdough bread?"

    def best_score(question: str) -> float:
        query_vector = embedding_service.embed_query(question)
        return max(
            cosine_similarity(query_vector, chunk_vector)
            for chunk_vector in chunk_vectors
        )

    related_score = best_score(related_question)
    unrelated_score = best_score(unrelated_question)

    logger.info(
        "embeddings.similarity related_score=%.4f unrelated_score=%.4f",
        related_score,
        unrelated_score,
    )
    assert related_score > unrelated_score, (
        "Expected the related question to score higher than the unrelated one"
    )

def cosine_similarity(left: list[float], right: list[float]) -> float:
    left_vector = np.asarray(left)
    right_vector = np.asarray(right)
    denominator = np.linalg.norm(left_vector) * np.linalg.norm(right_vector)
    return float(np.dot(left_vector, right_vector) / denominator)


if __name__ == "__main__":
    main()
