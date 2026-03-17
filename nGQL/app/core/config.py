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
<<<<<<< HEAD
    frontend_origin: str = Field(default="http://127.0.0.1:3000", alias="FRONTEND_ORIGIN")
    cors_allowed_origins: str = Field(
        default="http://127.0.0.1:3000,http://localhost:3000",
        alias="CORS_ALLOWED_ORIGINS",
    )
    api_internal_origin: str = Field(default="http://nGQL:8001", alias="API_INTERNAL_ORIGIN")
=======
    jwt_secret: str = Field(default="dev-jpip-change-this-secret", alias="JWT_SECRET")
    jwt_allow_legacy_unsigned_dev: bool = Field(default=False, alias="JWT_ALLOW_LEGACY_UNSIGNED_DEV")
>>>>>>> origin/khaled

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
    nebula_passage_scan_limit: Annotated[int, Field(ge=100)] = Field(
        default=40000, alias="NEBULA_PASSAGE_SCAN_LIMIT"
    )

    # ── Google / Gemini ──────────────────────────────────────────────────
    google_api_key: str = Field(default="", alias="GOOGLE_API_KEY")
    gemini_model: str = Field(default="gemini-2.5-flash", alias="GEMINI_MODEL")
    gemini_embedding_model_candidates: str = Field(
        default="models/gemini-embedding-001,gemini-embedding-001,models/text-embedding-004,text-embedding-004",
        alias="GEMINI_EMBEDDING_MODEL_CANDIDATES",
    )
    gemini_quota_safe_mode: bool = Field(default=True, alias="GEMINI_QUOTA_SAFE_MODE")
    gemini_force_tools_first: bool = Field(default=True, alias="GEMINI_FORCE_TOOLS_FIRST")
    gemini_enable_fallback_models: bool = Field(default=False, alias="GEMINI_ENABLE_FALLBACK_MODELS")
    gemini_max_retries: Annotated[int, Field(ge=0)] = Field(default=0, alias="GEMINI_MAX_RETRIES")
    api_min_interval_seconds: Annotated[float, Field(ge=0.0)] = Field(
        default=4.0, alias="API_MIN_INTERVAL_SECONDS"
    )
    llm_request_timeout_seconds: Annotated[float, Field(gt=0.0)] = Field(
        default=6.0, alias="LLM_REQUEST_TIMEOUT_SECONDS"
    )
    llm_stream_first_chunk_timeout_seconds: Annotated[float, Field(gt=0.0)] = Field(
        default=4.5, alias="LLM_STREAM_FIRST_CHUNK_TIMEOUT_SECONDS"
    )
    query_embedding_timeout_seconds: Annotated[float, Field(gt=0.0)] = Field(
        default=1.5, alias="QUERY_EMBEDDING_TIMEOUT_SECONDS"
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
<<<<<<< HEAD
    background_embed_batch_size: Annotated[int, Field(ge=1)] = Field(
        default=8, alias="BACKGROUND_EMBED_BATCH_SIZE"
    )
    background_embed_min_interval_seconds: Annotated[float, Field(ge=0.0)] = Field(
        default=2.0, alias="BACKGROUND_EMBED_MIN_INTERVAL_SECONDS"
    )
    embedding_job_poll_seconds: Annotated[float, Field(ge=0.1)] = Field(
        default=3.0, alias="EMBEDDING_JOB_POLL_SECONDS"
    )
    embedding_job_batch_timeout_seconds: Annotated[float, Field(gt=0.0)] = Field(
        default=10.0, alias="EMBEDDING_JOB_BATCH_TIMEOUT_SECONDS"
    )
    embedding_job_max_retries: Annotated[int, Field(ge=1)] = Field(
        default=5, alias="EMBEDDING_JOB_MAX_RETRIES"
    )
    passage_max_words: Annotated[int, Field(ge=50)] = Field(default=220, alias="PASSAGE_MAX_WORDS")
    passage_word_overlap: Annotated[int, Field(ge=0)] = Field(default=40, alias="PASSAGE_WORD_OVERLAP")

    # ── Auth ─────────────────────────────────────────────────────────────
    jwt_secret: str = Field(default="change-me-local-only", alias="JWT_SECRET")
    access_token_ttl_seconds: Annotated[int, Field(ge=60)] = Field(
        default=900, alias="ACCESS_TOKEN_TTL_SECONDS"
    )
    refresh_token_ttl_seconds: Annotated[int, Field(ge=300)] = Field(
        default=604800, alias="REFRESH_TOKEN_TTL_SECONDS"
    )
    auth_refresh_cookie_name: str = Field(default="regtech_rt", alias="AUTH_REFRESH_COOKIE_NAME")
    auth_cookie_secure: bool = Field(default=False, alias="AUTH_COOKIE_SECURE")

    # ── Bootstrap ────────────────────────────────────────────────────────
    bootstrap_dataset: str = Field(default="sample", alias="BOOTSTRAP_DATASET")
    bootstrap_max_documents: Annotated[int, Field(ge=0)] = Field(
        default=0, alias="BOOTSTRAP_MAX_DOCUMENTS"
    )
    obligation_pilot_doc_slug_allowlist: str = Field(
        default="",
        alias="OBLIGATION_PILOT_DOC_SLUG_ALLOWLIST",
    )
    obligation_pilot_topic_keywords: str = Field(
        default="تجاري,التجارة,الشركات,commercial,companies,business",
        alias="OBLIGATION_PILOT_TOPIC_KEYWORDS",
=======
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
>>>>>>> origin/khaled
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
<<<<<<< HEAD
    def postgres_sync_dsn(self) -> str:
        return (
            f"postgresql://{self.db_user}:{self.db_password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}"
        )

    @property
    def allowed_cors_origins(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.cors_allowed_origins.split(",")
            if origin.strip()
        ]

    @property
    def embedding_model_candidates(self) -> list[str]:
        return [
            item.strip()
            for item in self.gemini_embedding_model_candidates.split(",")
            if item.strip()
        ]
=======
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
>>>>>>> origin/khaled


settings = Settings()
