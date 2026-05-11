"""Dense vector search via pgvector cosine similarity."""

from __future__ import annotations

import uuid

import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

log = structlog.get_logger(__name__)


async def vector_search(
    db: AsyncSession,
    workspace_id: str,
    query_embedding: list[float],
    top_k: int = 20,
    source_types: list[str] | None = None,
) -> list[dict]:
    """Return top_k docs ordered by cosine similarity.

    Returns list of dicts with keys: doc_id, content, title, source_url,
    source_type, score (0‒1, higher = more similar).
    """
    embedding_str = "[" + ",".join(str(v) for v in query_embedding) + "]"

    type_filter = ""
    if source_types:
        quoted = ", ".join(f"'{t}'" for t in source_types)
        type_filter = f"AND source_type IN ({quoted})"

    sql = text(
        f"""
        SELECT
            id::text            AS doc_id,
            content,
            title,
            source_url,
            source_type,
            parent_id::text     AS parent_id,
            contextual_prefix,
            1 - (embedding <=> CAST(:embedding AS vector)) AS score
        FROM documents
        WHERE workspace_id = CAST(:workspace_id AS uuid)
          AND embedding IS NOT NULL
          {type_filter}
        ORDER BY embedding <=> CAST(:embedding AS vector)
        LIMIT :top_k
        """
    )

    result = await db.execute(
        sql,
        {
            "embedding": embedding_str,
            "workspace_id": workspace_id,
            "top_k": top_k,
        },
    )
    rows = result.mappings().all()
    log.debug("vector_search.done", hits=len(rows), workspace=workspace_id)
    return [dict(row) for row in rows]
