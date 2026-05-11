"""Embedding provider factory with free-tier fallback chain."""

from __future__ import annotations

import structlog

from app.config import get_settings
from app.providers.embedding.base import EmbeddingProvider

log = structlog.get_logger(__name__)


def get_embedding_provider(
    *,
    provider: str | None = None,
    model: str | None = None,
    workspace_keys: dict[str, str | None] | None = None,
) -> EmbeddingProvider:
    """Resolve embedding provider.

    Fallback: requested → OpenAI (if key) → Voyage (if key) → sentence-transformers local.
    """
    from app.providers.embedding.bge_m3 import BGEM3Provider
    from app.providers.embedding.nomic_ollama import NomicOllamaProvider
    from app.providers.embedding.openai_embed import OpenAIEmbedProvider
    from app.providers.embedding.sentence_transformers_embed import SentenceTransformersProvider
    from app.providers.embedding.voyage import VoyageProvider

    settings = get_settings()
    ws_keys = workspace_keys or {}
    effective = provider or settings.default_embedding_provider

    if effective == "openai":
        key = ws_keys.get("openai") or settings.openai_api_key
        if key:
            m = model or "text-embedding-3-large"
            log.debug("embedding.provider.resolved", provider="openai", model=m)
            return OpenAIEmbedProvider(api_key=key, model=m)

    if effective == "voyage":
        key = ws_keys.get("voyage") or settings.voyage_api_key
        if key:
            m = model or "voyage-3-large"
            log.debug("embedding.provider.resolved", provider="voyage", model=m)
            return VoyageProvider(api_key=key, model=m)

    if effective == "nomic_ollama":
        log.debug("embedding.provider.resolved", provider="nomic_ollama")
        return NomicOllamaProvider(base_url=settings.ollama_base_url)

    if effective == "bge_m3":
        bge_model = model or settings.bge_m3_model
        log.debug("embedding.provider.resolved", provider="bge_m3", model=bge_model)
        return BGEM3Provider(model_name=bge_model)

    # Default: sentence-transformers (lightweight, no OOM risk)
    st_model = model or "all-MiniLM-L6-v2"
    if effective != "sentence_transformers":
        log.warning("embedding.provider.fallback", from_=effective, to="sentence_transformers")
    else:
        log.debug("embedding.provider.resolved", provider="sentence_transformers", model=st_model)
    return SentenceTransformersProvider(model_name=st_model)
