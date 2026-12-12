from functools import lru_cache
from typing import Annotated

from dotenv import load_dotenv
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


# LiteLLM reads provider credentials from the process environment. Load .env
# before other application modules import or call it; keep existing env vars.
load_dotenv()


class Settings(BaseSettings):
    """Application settings loaded from the environment and the project .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_env: str = "development"
    groq_api_key: Annotated[SecretStr, Field(min_length=1)]
    llm_model: str = "groq/openai/gpt-oss-20b"
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    embedding_dimension: Annotated[int, Field(gt=0)] = 384
    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/runbookcopilot"
    qdrant_url: str = "http://localhost:6333"
    qdrant_collection: str = "runbook_chunks"
    redis_url: str = "redis://localhost:6379/0"
    max_upload_bytes: Annotated[int, Field(gt=0)] = 1_048_576


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Load and validate settings once, when the application starts."""

    return Settings()
