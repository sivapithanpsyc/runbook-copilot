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
    redis_url: str = "redis://localhost:6379/0"
    cache_ttl_seconds: Annotated[int, Field(gt=0)] = 3600
    max_upload_bytes: Annotated[int, Field(gt=0)] = 1_048_576
    acme_admin_api_key: SecretStr = SecretStr("dev-only-acme-admin-key-change-me")
    acme_member_api_key: SecretStr = SecretStr("dev-only-acme-member-key-change-me")
    globex_admin_api_key: SecretStr = SecretStr("dev-only-globex-admin-key-change-me")
    globex_member_api_key: SecretStr = SecretStr("dev-only-globex-member-key-change-me")

    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "https://pharmacies-brakes-limitation-doe.trycloudflare.com ",
    ]

    @model_validator(mode="after")
    def validate_api_keys(self):
        values = [
            self.acme_admin_api_key.get_secret_value(),
            self.acme_member_api_key.get_secret_value(),
            self.globex_admin_api_key.get_secret_value(),
            self.globex_member_api_key.get_secret_value(),
        ]
        if any(len(value) < 16 for value in values):
            raise ValueError("Each tenant API key must be at least 16 characters")
        if len(set(values)) != len(values):
            raise ValueError("Tenant API keys must all be different")
        if self.app_env.casefold() in {"production", "prod"} and any(
            value.startswith("dev-only-") for value in values
        ):
            raise ValueError("Production requires custom tenant API keys")
        return self


@lru_cache(maxsize=1)
def get_chunking_settings() -> ChunkingSettings:
    """Load chunking settings without requiring service credentials."""

    return ChunkingSettings()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Load and validate settings once, when the application starts."""

    return Settings()
