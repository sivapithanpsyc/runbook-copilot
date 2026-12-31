from functools import lru_cache
from typing import Annotated

from dotenv import load_dotenv
from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


# LiteLLM reads provider credentials from the process environment. Load .env
# before other application modules import or call it; keep existing env vars.
load_dotenv()


class ChunkingSettings(BaseSettings):
    """Chunking configuration, usable without requiring an LLM credential."""
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    chunk_size: Annotated[int, Field(gt=0)] = 1000
    chunk_overlap: Annotated[int, Field(ge=0)] = 100

    @model_validator(mode="after")
    def validate_chunk_overlap(self):
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("chunk_overlap must be smaller than chunk_size")
        return self


class Settings(ChunkingSettings):
    """Application settings loaded from the environment and the project .env file."""

    app_env: str = "development"
    groq_api_key: Annotated[SecretStr, Field(min_length=1)]
    llm_model: str = "groq/openai/gpt-oss-20b"
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    embedding_dimension: Annotated[int, Field(gt=0)] = 384
    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/runbookcopilot"
    qdrant_url: str = "http://localhost:6333"
    qdrant_collection: str = "runbook_chunks"
    top_k: Annotated[int, Field(gt=0)] = 5
    min_score: Annotated[float, Field(ge=-1.0, le=1.0)] = 0.5
    llm_timeout_seconds: Annotated[float, Field(gt=0, le=300)] = 30.0
    otel_sdk_disabled: bool = False
    langfuse_public_key: SecretStr | None = None
    langfuse_secret_key: SecretStr | None = None
    langfuse_base_url: str = "https://us.cloud.langfuse.com"
    langfuse_capture_io: bool = False
    redis_url: str = "redis://localhost:6379/0"
    cache_ttl_seconds: Annotated[int, Field(gt=0)] = 3600
    max_upload_bytes: Annotated[int, Field(gt=0)] = 1_048_576
    jwt_secret: Annotated[SecretStr, Field(min_length=32)] = SecretStr("development-only-change-this-jwt-secret")
    jwt_expire_minutes: Annotated[int, Field(gt=0)] = 60

    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "https://runbook-copilot-299o.onrender.com",
    ]

    @model_validator(mode="after")
    def validate_jwt_secret(self):
        if self.app_env.casefold() in {"production", "prod"} and self.jwt_secret.get_secret_value().startswith("development-only-"):
            raise ValueError("Production requires a custom JWT_SECRET")
        return self


@lru_cache(maxsize=1)
def get_chunking_settings() -> ChunkingSettings:
    """Load chunking settings without requiring service credentials."""

    return ChunkingSettings()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Load and validate settings once, when the application starts."""

    return Settings()
