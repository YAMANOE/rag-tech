"""
nGQL Backend — Central configuration via Pydantic BaseSettings.

Environment variables are loaded from the root .env in the project.
All fields are validated on startup; the app fails fast on misconfiguration.
"""
from __future__ import annotations

from pathlib import Path
from typing import Annotated

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_ENV_PATH = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    """Validated application settings — loaded from environment / .env."""

    model_config = SettingsConfigDict(
        env_file=str(ROOT_ENV_PATH),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ── Application ──────────────────────────────────────────────────────
    app_name: str = Field(default="RegTech nGQL Backend", alias="APP_NAME")
    app_env: str = Field(default="development", alias="APP_ENV")
    jwt_secret: str = Field(default="dev-jpip-change-this-secret", alias="JWT_SECRET")
    jwt_allow_legacy_unsigned_dev: bool = Field(default=False, alias="JWT_ALLOW_LEGACY_UNSIGNED_DEV")

    # ── PostgreSQL ───────────────────────────────────────────────────────
    db_host: str = Field(default="127.0.0.1", alias="DB_HOST")
    db_port: Annotated[int, Field(gt=0, le=65535)] = Field(default=5432, alias="DB_PORT")
    db_name: str = Field(default="regtech_authz", alias="DB_NAME")
    db_user: str = Field(default="regtech_admin", alias="DB_USER")
    db_password: str = Field(default="regtech_dev_password", alias="DB_PASSWORD")

    # ── NebulaGraph ──────────────────────────────────────────────────────
    nebula_host: str = Field(default="127.0.0.1", alias="NEBULA_HOST")
    nebula_port: Annotated[int, Field(gt=0, le=65535)] = Field(default=9669, alias="NEBULA_PORT")
    nebula_user: str = Field(default="root", alias="NEBULA_USER")
    nebula_password: str = Field(default="nebula", alias="NEBULA_PASSWORD")
    nebula_space: str = Field(default="regtech", alias="NEBULA_SPACE")
    nebula_storaged_host: str = Field(default="nebula-storaged", alias="NEBULA_STORAGED_HOST")
    nebula_storaged_port: Annotated[int, Field(gt=0, le=65535)] = Field(
        default=9779, alias="NEBULA_STORAGED_PORT"
    )
    nebula_section_embedding_dim: Annotated[int, Field(gt=0)] = Field(
        default=768, alias="NEBULA_SECTION_EMBEDDING_DIM"
    )
    nebula_section_scan_limit: Annotated[int, Field(ge=100)] = Field(
        default=20000, alias="NEBULA_SECTION_SCAN_LIMIT"
    )

    # ── Google / Gemini ──────────────────────────────────────────────────
    google_api_key: str = Field(default="", alias="GOOGLE_API_KEY")
    gemini_model: str = Field(default="gemini-2.5-flash", alias="GEMINI_MODEL")
    gemini_quota_safe_mode: bool = Field(default=True, alias="GEMINI_QUOTA_SAFE_MODE")
    gemini_force_tools_first: bool = Field(default=True, alias="GEMINI_FORCE_TOOLS_FIRST")
    gemini_enable_fallback_models: bool = Field(default=False, alias="GEMINI_ENABLE_FALLBACK_MODELS")
    gemini_max_retries: Annotated[int, Field(ge=0)] = Field(default=0, alias="GEMINI_MAX_RETRIES")
    api_min_interval_seconds: Annotated[float, Field(ge=0.0)] = Field(
        default=4.0, alias="API_MIN_INTERVAL_SECONDS"
    )
    disable_embeddings: bool = Field(default=False, alias="DISABLE_EMBEDDINGS")
    embedding_failure_backoff_seconds: Annotated[int, Field(ge=0)] = Field(
        default=3600, alias="EMBEDDING_FAILURE_BACKOFF_SECONDS"
    )
    ingestion_embedding_batch_size: Annotated[int, Field(ge=1)] = Field(
        default=4, alias="INGESTION_EMBEDDING_BATCH_SIZE"
    )
    ingestion_embedding_min_interval_seconds: Annotated[float, Field(ge=0.0)] = Field(
        default=5.0, alias="INGESTION_EMBEDDING_MIN_INTERVAL_SECONDS"
    )
    ingestion_embedding_retry_attempts: Annotated[int, Field(ge=0)] = Field(
        default=20, alias="INGESTION_EMBEDDING_RETRY_ATTEMPTS"
    )
    ingestion_embedding_retry_delay_seconds: Annotated[int, Field(ge=1)] = Field(
        default=30, alias="INGESTION_EMBEDDING_RETRY_DELAY_SECONDS"
    )
    ingestion_require_embeddings: bool = Field(default=True, alias="INGESTION_REQUIRE_EMBEDDINGS")
    redis_url: str = Field(default="redis://127.0.0.1:6379/0", alias="REDIS_URL")
    chat_cache_ttl_seconds: Annotated[int, Field(ge=0)] = Field(default=900, alias="CHAT_CACHE_TTL_SECONDS")
    celery_broker_url: str = Field(default="amqp://guest:guest@127.0.0.1:5672//", alias="CELERY_BROKER_URL")
    celery_result_backend: str = Field(default="redis://127.0.0.1:6379/1", alias="CELERY_RESULT_BACKEND")
    sensitive_doc_keywords: str = Field(
        default="سري,سريه,سريّة,sensitive,classified",
        alias="SENSITIVE_DOC_KEYWORDS",
    )
    draft_doc_keywords: str = Field(
        default="مسودة,مسوّدة,draft,مشروع",
        alias="DRAFT_DOC_KEYWORDS",
    )
    embedding_model_candidates: str = Field(
        default="models/gemini-embedding-001,gemini-embedding-001,models/text-embedding-004,text-embedding-004",
        alias="EMBEDDING_MODEL_CANDIDATES",
    )
    search_semantic_weight: Annotated[float, Field(ge=0.0)] = Field(
        default=0.8, alias="SEARCH_SEMANTIC_WEIGHT"
    )
    search_keyword_weight: Annotated[float, Field(ge=0.0)] = Field(
        default=0.2, alias="SEARCH_KEYWORD_WEIGHT"
    )

    # ── Validators ───────────────────────────────────────────────────────
    @field_validator("gemini_model", mode="before")
    @classmethod
    def _strip_model_name(cls, v: str) -> str:
        """Remove stray whitespace / quotes from the model name."""
        return str(v).strip().strip('"').strip("'")

    @field_validator("embedding_model_candidates", mode="before")
    @classmethod
    def _strip_embedding_candidates(cls, v: str) -> str:
        return str(v).strip()

    # ── Derived properties ───────────────────────────────────────────────
    @property
    def postgres_async_dsn(self) -> str:
        return (
            f"postgresql+asyncpg://{self.db_user}:{self.db_password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}"
        )

    @property
    def embedding_models(self) -> list[str]:
        models: list[str] = []
        for item in self.embedding_model_candidates.split(","):
            name = item.strip()
            if not name or name in models:
                continue
            models.append(name)
        return models

    @property
    def sensitive_keywords(self) -> list[str]:
        return [item.strip().lower() for item in self.sensitive_doc_keywords.split(",") if item.strip()]

    @property
    def draft_keywords(self) -> list[str]:
        return [item.strip().lower() for item in self.draft_doc_keywords.split(",") if item.strip()]


settings = Settings()
