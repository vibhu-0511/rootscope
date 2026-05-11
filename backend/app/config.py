from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # ── Database ────────────────────────────────────────────────────────────
    postgres_url: str = Field(
        default="postgresql+asyncpg://rootscope:rootscope@postgres:5432/rootscope",
        alias="POSTGRES_URL",
    )
    postgres_sync_url: str = Field(
        default="postgresql+psycopg://rootscope:rootscope@postgres:5432/rootscope",
        alias="POSTGRES_SYNC_URL",
    )

    # ── OpenSearch (replaces Elasticsearch) ─────────────────────────────────
    opensearch_url: str = Field(default="http://opensearch:9200", alias="OPENSEARCH_URL")

    # ── Redis ───────────────────────────────────────────────────────────────
    redis_url: str = Field(default="redis://redis:6379/0", alias="REDIS_URL")
    celery_broker_url: str = Field(default="redis://redis:6379/1", alias="CELERY_BROKER_URL")
    celery_result_backend: str = Field(
        default="redis://redis:6379/2", alias="CELERY_RESULT_BACKEND"
    )

    # ── Crypto / JWT ─────────────────────────────────────────────────────────
    fernet_key: str = Field(default="", alias="FERNET_KEY")
    jwt_secret: str = Field(default="dev-secret-change-me", alias="JWT_SECRET")
    jwt_access_expiry_minutes: int = Field(default=15, alias="JWT_ACCESS_EXPIRY_MINUTES")
    jwt_refresh_expiry_days: int = Field(default=30, alias="JWT_REFRESH_EXPIRY_DAYS")
    jwt_algorithm: str = "HS256"

    # ── Cookie ───────────────────────────────────────────────────────────────
    cookie_secure: bool = Field(default=False, alias="COOKIE_SECURE")
    cookie_samesite: Literal["lax", "strict", "none"] = Field(
        default="lax", alias="COOKIE_SAMESITE"
    )

    # ── LLM providers ────────────────────────────────────────────────────────
    openai_api_key: str = Field(default="", alias="OPENAI_API_KEY")
    anthropic_api_key: str = Field(default="", alias="ANTHROPIC_API_KEY")
    groq_api_key: str = Field(default="", alias="GROQ_API_KEY")

    # ── Embedding providers ──────────────────────────────────────────────────
    voyage_api_key: str = Field(default="", alias="VOYAGE_API_KEY")

    # ── Reranker providers ───────────────────────────────────────────────────
    cohere_api_key: str = Field(default="", alias="COHERE_API_KEY")
    jina_api_key: str = Field(default="", alias="JINA_API_KEY")

    # ── Ollama ───────────────────────────────────────────────────────────────
    ollama_base_url: str = Field(default="http://ollama:11434", alias="OLLAMA_BASE_URL")
    ollama_llm_model: str = Field(default="llama3.2:3b", alias="OLLAMA_LLM_MODEL")
    ollama_embed_model: str = Field(
        default="nomic-embed-text:v1.5", alias="OLLAMA_EMBED_MODEL"
    )

    # ── Local models (HuggingFace) ───────────────────────────────────────────
    bge_m3_model: str = Field(default="BAAI/bge-m3", alias="BGE_M3_MODEL")
    bge_reranker_model: str = Field(
        default="BAAI/bge-reranker-v2-m3", alias="BGE_RERANKER_MODEL"
    )

    # ── Provider defaults ────────────────────────────────────────────────────
    default_llm_provider: str = Field(default="ollama", alias="DEFAULT_LLM_PROVIDER")
    default_embedding_provider: str = Field(
        default="bge_m3", alias="DEFAULT_EMBEDDING_PROVIDER"
    )
    default_reranker_provider: str = Field(
        default="bge_reranker", alias="DEFAULT_RERANKER_PROVIDER"
    )
    default_embedding_dim: int = Field(default=1024, alias="DEFAULT_EMBEDDING_DIM")

    # ── Observability ────────────────────────────────────────────────────────
    langfuse_host: str = Field(default="http://langfuse:3000", alias="LANGFUSE_HOST")
    langfuse_public_key: str = Field(default="", alias="LANGFUSE_PUBLIC_KEY")
    langfuse_secret_key: str = Field(default="", alias="LANGFUSE_SECRET_KEY")
    otel_endpoint: str = Field(default="", alias="OTEL_ENDPOINT")
    sentry_dsn: str = Field(default="", alias="SENTRY_DSN")

    # ── Rate limiting ─────────────────────────────────────────────────────────
    rate_limit_queries_per_hour: int = Field(
        default=100, alias="RATE_LIMIT_QUERIES_PER_HOUR"
    )

    # ── OAuth ─────────────────────────────────────────────────────────────────
    google_client_id: str = Field(default="", alias="GOOGLE_CLIENT_ID")
    google_client_secret: str = Field(default="", alias="GOOGLE_CLIENT_SECRET")
    github_client_id: str = Field(default="", alias="GITHUB_CLIENT_ID")
    github_client_secret: str = Field(default="", alias="GITHUB_CLIENT_SECRET")

    # ── Docker ────────────────────────────────────────────────────────────────
    docker_host: str = Field(default="unix:///var/run/docker.sock", alias="DOCKER_HOST")

    # ── Slack ─────────────────────────────────────────────────────────────────
    slack_signing_secret: str = Field(default="", alias="SLACK_SIGNING_SECRET")
    slack_bot_token: str = Field(default="", alias="SLACK_BOT_TOKEN")

    # ── Defaults ──────────────────────────────────────────────────────────────
    fresh_threshold_minutes: int = 30
    stale_threshold_minutes: int = 1440


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
