"""Contextual Retrieval enricher — LLM generates a short prefix per chunk.

Based on: https://www.anthropic.com/news/contextual-retrieval
Each chunk gets a 1-2 sentence context prefix that situates it within the
parent document. We cache by content_hash so re-runs are free.

Cost note: ~800 cached input tokens + ~100 output tokens per chunk.
With Anthropic prompt caching, cache hits cost ~10% of regular price.
"""

from __future__ import annotations

import hashlib

import structlog

from app.providers.llm.factory import get_llm_provider

log = structlog.get_logger(__name__)

_SYSTEM_PROMPT = (
    "You are a concise technical writer. Given a document and a specific chunk from it, "
    "write 1-2 sentences that situate the chunk within the document's overall context. "
    "Be specific about what the chunk covers. Do not repeat the chunk content."
)

_USER_TEMPLATE = """\
<document>
{document_content}
</document>

<chunk>
{chunk_content}
</chunk>

Write a short contextual prefix (1-2 sentences) for this chunk that helps with retrieval:"""


def _content_key(document_content: str, chunk_content: str) -> str:
    return hashlib.sha256(
        f"{document_content[:500]}||{chunk_content[:200]}".encode()
    ).hexdigest()[:32]


async def enrich_chunk(
    document_content: str,
    chunk_content: str,
    workspace_keys: dict[str, str | None] | None = None,
    *,
    cache: dict[str, str] | None = None,
) -> str:
    """Generate contextual prefix for a chunk.

    Args:
        document_content: full parent document text (truncated to 8k chars for cost)
        chunk_content: the specific chunk being enriched
        workspace_keys: optional per-workspace API keys
        cache: in-memory cache {key: prefix} — populated by caller across batch

    Returns:
        prefix string (1-2 sentences)
    """
    cache_key = _content_key(document_content, chunk_content)
    if cache is not None and cache_key in cache:
        return cache[cache_key]

    llm = get_llm_provider(workspace_keys=workspace_keys)

    # Truncate document to ~8k chars to keep prompt cost low
    doc_excerpt = document_content[:8000]
    if len(document_content) > 8000:
        doc_excerpt += "\n[… document truncated …]"

    from app.providers.llm.base import Message

    messages = [
        Message(
            role="user",
            content=_USER_TEMPLATE.format(
                document_content=doc_excerpt,
                chunk_content=chunk_content[:2000],
            ),
        )
    ]

    try:
        resp = await llm.complete(
            messages=messages,
            system=_SYSTEM_PROMPT,
            max_tokens=150,
            temperature=0.0,
        )
        prefix = resp.content.strip()
    except Exception as exc:
        log.warning("contextual_enricher.failed", error=str(exc))
        prefix = ""

    if cache is not None:
        cache[cache_key] = prefix

    return prefix


async def enrich_batch(
    document_content: str,
    chunks: list[str],
    workspace_keys: dict[str, str | None] | None = None,
) -> list[str]:
    """Enrich multiple chunks from the same document.

    Uses a shared in-memory cache for deduplication within the batch.
    """
    import asyncio

    cache: dict[str, str] = {}
    tasks = [
        enrich_chunk(document_content, chunk, workspace_keys, cache=cache)
        for chunk in chunks
    ]
    return await asyncio.gather(*tasks)
