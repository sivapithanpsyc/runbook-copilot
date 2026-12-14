import logging
from pathlib import Path

from app.config import get_chunking_settings
from app.logging_config import configure_logging
from app.services.chunking import chunk_markdown


def main() -> None:
    logger = configure_logging()
    logger.setLevel(logging.DEBUG)

    sample_path = Path(__file__).resolve().parents[1] / "samples" / "deploy.md"
    settings = get_chunking_settings()
    chunk_markdown(
        sample_path.read_text(encoding="utf-8"),
        source_name=sample_path.name,
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
    )


if __name__ == "__main__":
    main()
