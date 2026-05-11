"""OpenSearch async client — replaces Elasticsearch for hybrid BM25 + vector search."""

from __future__ import annotations

import structlog
from opensearchpy import AsyncOpenSearch

from app.config import get_settings

log = structlog.get_logger(__name__)

_client: AsyncOpenSearch | None = None


def get_opensearch() -> AsyncOpenSearch:
    global _client
    if _client is None:
        settings = get_settings()
        _client = AsyncOpenSearch(
            hosts=[settings.opensearch_url],
            use_ssl=False,
            verify_certs=False,
            ssl_show_warn=False,
            timeout=2,
            max_retries=0,
            retry_on_timeout=False,
        )
        log.info("opensearch.client.created", url=settings.opensearch_url)
    return _client


async def close_opensearch() -> None:
    global _client
    if _client is not None:
        await _client.close()
        _client = None
        log.info("opensearch.client.closed")
