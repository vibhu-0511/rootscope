"""Reranker provider factory with free-tier fallback."""

from __future__ import annotations

import structlog

from app.config import get_settings
from app.providers.reranker.base import RerankerProvider

log = structlog.get_logger(__name__)


def get_reranker_provider(
    *,
    provider: str | None = None,
    model: str | None = None,
    workspace_keys: dict[str, str | None] | None = None,
) -> RerankerProvider:
    """Resolve reranker. Fallback chain: requested → Cohere → Jina → BGE-reranker (local)."""
    from app.providers.reranker.bge_reranker import BGERerankerProvider
    from app.providers.reranker.cohere_rerank import CohereReranker
    from app.providers.reranker.jina_rerank import JinaReranker

    settings = get_settings()
    ws_keys = workspace_keys or {}
    effective = provider or settings.default_reranker_provider

    if effective == "cohere":
        key = ws_keys.get("cohere") or settings.cohere_api_key
        if key:
            m = model or "rerank-v3.5"
            log.debug("reranker.provider.resolved", provider="cohere", model=m)
            return CohereReranker(api_key=key, model=m)

    if effective == "jina":
        key = ws_keys.get("jina") or settings.jina_api_key
        if key:
            m = model or "jina-reranker-v2-base-multilingual"
            log.debug("reranker.provider.resolved", provider="jina", model=m)
            return JinaReranker(api_key=key, model=m)

    # Default: BGE-reranker local (always free)
    bge_model = model or settings.bge_reranker_model
    if effective != "bge_reranker":
        log.warning("reranker.provider.fallback", from_=effective, to="bge_reranker")
    return BGERerankerProvider(model_name=bge_model)
