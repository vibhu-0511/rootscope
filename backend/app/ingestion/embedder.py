"""Batched embedder — calls configured provider, caches by content_hash."""

from __future__ import annotations

import asyncio
import hashlib

import structlog

from app.providers.embedding.factory import get_embedding_provider

log = structlog.get_logger(__name__)

_BATCH_SIZE = 32


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


async def embed_texts(
    texts: list[str],
    workspace_keys: dict[str, str | None] | None = None,
    cache: dict[str, tuple[list[float], dict[int, float] | None]] | None = None,
) -> list[tuple[list[float], dict[int, float] | None]]:
    """Embed a list of texts, returning (dense, sparse) tuples.

    Args:
        texts: list of text strings to embed
        workspace_keys: per-workspace provider API keys
        cache: optional {sha256: (dense, sparse)} — populated in place

    Returns:
        list of (dense_vector, sparse_weights_or_None) in same order as input
    """
    cache = cache if cache is not None else {}
    provider = get_embedding_provider(workspace_keys=workspace_keys)

    # Deduplicate: find which texts need embedding
    hashes = [_hash(t) for t in texts]
    uncached_indices = [i for i, h in enumerate(hashes) if h not in cache]
    uncached_texts = [texts[i] for i in uncached_indices]

    if uncached_texts:
        # Process in batches
        results = []
        for start in range(0, len(uncached_texts), _BATCH_SIZE):
            batch = uncached_texts[start : start + _BATCH_SIZE]
            try:
                batch_results = await provider.embed_batch(batch)
                results.extend(batch_results)
            except Exception as exc:
                log.error("embedder.batch_failed", error=str(exc), batch_size=len(batch))
                # Fill with empty embeddings to avoid cascading failure
                from app.providers.embedding.base import EmbeddingResult
                results.extend([EmbeddingResult(dense=[], sparse=None, dim=0)] * len(batch))

        # Store in cache
        for idx, result in zip(uncached_indices, results):
            h = hashes[idx]
            cache[h] = (result.dense, result.sparse)

    return [(cache[h][0], cache[h][1]) for h in hashes]
