"""Semantic query cache backed by Redis Stack vector search.

Cache hit criteria: cosine similarity ≥ SIMILARITY_THRESHOLD (0.92) AND
same workspace_id.  Answers are JSON-serialised AgentResponse payloads.
TTL: 7 days (sliding on hit).
"""
from __future__ import annotations

import json
import logging
import struct
import time
import uuid
from typing import Any

from app.core.redis_client import get_redis

log = logging.getLogger(__name__)

CACHE_INDEX = "rs:semcache:idx"
CACHE_KEY_PREFIX = "rs:semcache:"
CACHE_TTL = 86_400 * 7  # 7 days
SIMILARITY_THRESHOLD = 0.92
VECTOR_DIM = 384  # sentence-transformers all-MiniLM-L6-v2


# ---------------------------------------------------------------------------
# Index bootstrap
# ---------------------------------------------------------------------------

async def ensure_cache_index() -> None:
    """Create the RediSearch vector index if it does not exist."""
    try:
        redis = await get_redis()
        await redis.execute_command("FT.INFO", CACHE_INDEX)
    except Exception:
        try:
            redis = await get_redis()
            await redis.execute_command(
                "FT.CREATE", CACHE_INDEX,
                "ON", "HASH",
                "PREFIX", "1", CACHE_KEY_PREFIX,
                "SCHEMA",
                "workspace_id", "TAG",
                "query_text", "TEXT",
                "embedding", "VECTOR", "FLAT", "6",
                "TYPE", "FLOAT32",
                "DIM", str(VECTOR_DIM),
                "DISTANCE_METRIC", "COSINE",
            )
            log.info("Created semantic cache index: %s", CACHE_INDEX)
        except Exception as exc:
            log.warning("Could not create cache index (Redis Stack not available?): %s", exc)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def _pack_vector(vec: list[float]) -> bytes:
    """Pack list[float] → little-endian float32 bytes for Redis."""
    return struct.pack(f"{len(vec)}f", *vec)


async def get_cached(
    query_embedding: list[float],
    workspace_id: str,
) -> dict[str, Any] | None:
    """Return cached payload if a similar query exists, else None."""
    try:
        redis = await get_redis()
        vec_bytes = _pack_vector(query_embedding)
        # KNN search — return top-1 within workspace
        results = await redis.execute_command(
            "FT.SEARCH", CACHE_INDEX,
            f"(@workspace_id:{{ws_{workspace_id.replace('-', '_')}}})"
            f"=>[KNN 1 @embedding $vec AS score]",
            "PARAMS", "2", "vec", vec_bytes,
            "RETURN", "2", "payload", "score",
            "SORTBY", "score",
            "DIALECT", "2",
        )
        # results: [count, key, [field, val, …], …]
        count = results[0] if results else 0
        if count == 0:
            return None
        fields = dict(zip(results[2][::2], results[2][1::2]))
        score = float(fields.get(b"score", b"1.0"))
        similarity = 1.0 - score  # COSINE distance → similarity
        if similarity < SIMILARITY_THRESHOLD:
            return None
        raw = fields.get(b"payload")
        if not raw:
            return None
        # Refresh TTL
        key = results[1].decode() if isinstance(results[1], bytes) else results[1]
        await redis.expire(key, CACHE_TTL)
        return json.loads(raw)
    except Exception as exc:
        log.debug("Cache lookup error (non-fatal): %s", exc)
        return None


async def set_cached(
    query_embedding: list[float],
    workspace_id: str,
    query_text: str,
    payload: dict[str, Any],
) -> None:
    """Store a query result in the semantic cache."""
    try:
        redis = await get_redis()
        key = f"{CACHE_KEY_PREFIX}{uuid.uuid4()}"
        safe_ws = workspace_id.replace("-", "_")
        await redis.hset(key, mapping={
            "workspace_id": f"ws_{safe_ws}",
            "query_text": query_text,
            "payload": json.dumps(payload),
            "embedding": _pack_vector(query_embedding),
            "cached_at": str(int(time.time())),
        })
        await redis.expire(key, CACHE_TTL)
    except Exception as exc:
        log.debug("Cache store error (non-fatal): %s", exc)


async def invalidate_workspace(workspace_id: str) -> int:
    """Delete all cache entries for a workspace (call after re-ingestion)."""
    try:
        redis = await get_redis()
        safe_ws = workspace_id.replace("-", "_")
        results = await redis.execute_command(
            "FT.SEARCH", CACHE_INDEX,
            f"@workspace_id:{{ws_{safe_ws}}}",
            "RETURN", "0",
            "LIMIT", "0", "1000",
        )
        keys = results[1::2]  # odd positions are keys
        if keys:
            await redis.delete(*keys)
        return len(keys)
    except Exception as exc:
        log.debug("Cache invalidation error (non-fatal): %s", exc)
        return 0
