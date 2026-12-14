from pathlib import Path

from app.logging_config import configure_logging
from app.services.chunking import chunk_markdown
from app.services.retrieval import get_retrieval_service


def main() -> None:
    logger = configure_logging()
    sample_path = Path(__file__).resolve().parents[1] / "samples" / "deploy.md"
    markdown = sample_path.read_text(encoding="utf-8")
    chunks = chunk_markdown(markdown, source_name=sample_path.name)

    retrieval = get_retrieval_service()
    try:
        retrieval.ensure_collection()
        vectors = retrieval.embedding_service.embed_texts(
            [chunk.text for chunk in chunks]
        )

        stored = retrieval.upsert_chunks(
            chunks,
            vectors,
            tenant_id="demo",
            document_id="sample-deploy-demo",
        )
        logger.info(
            "sample.indexed source=%s tenant_id=demo chunks=%d points=%d",
            sample_path.name,
            len(chunks),
            stored,
        )

        questions = [
            "What are the rollback steps for a failed deployment?",
            "What should I check after a successful deployment?",
            "What should I update when a rollback was needed?",
        ]

        for question in questions:
            print(f"\nQuestion: {question}")
            hits = retrieval.search(question, tenant_id="demo", top_k=3)
            for rank, hit in enumerate(hits, start=1):
                print(f"{rank}. score={hit.score:.4f} | {hit.header_path}")

    finally:
        retrieval.close()
        get_retrieval_service.cache_clear()


if __name__ == "__main__":
    main()