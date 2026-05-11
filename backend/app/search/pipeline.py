"""Full hybrid search pipeline: multi-query → vector + BM25 → RRF → rerank → parent retrieval."""

from __future__ import annotations

import asyncio

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.providers.embedding.factory import get_embedding_provider
from app.providers.reranker.factory import get_reranker_provider
from app.search.query_rewriter import expand_query, generate_hyde_document
from app.search.rrf import reciprocal_rank_fusion
from app.search.sparse_search import bm25_search
from app.search.vector_search import vector_search

log = structlog.get_logger(__name__)

_VECTOR_TOP_K = 20

# Singleton — model weights cached after first load, reuse across requests
_default_embedder = None


def _get_embedder(workspace_keys: dict):
    global _default_embedder
    if workspace_keys:
        return get_embedding_provider(workspace_keys=workspace_keys)
    if _default_embedder is None:
        _default_embedder = get_embedding_provider()
    return _default_embedder
_BM25_TOP_K = 20
_RERANK_TOP_K = 8


async def hybrid_search_pipeline(
    workspace_id: str,
    query: str,
    top_k: int = 8,
    workspace_keys: dict[str, str | None] | None = None,
    db: AsyncSession | None = None,
    source_types: list[str] | None = None,
) -> list[dict]:
    """Run full hybrid retrieval.

    1. Expand query (multi-query + HyDE)
    2. Vector search with each query expansion
    3. BM25 search with original + expansions
    4. RRF fusion
    5. Reranker
    6. Parent retrieval (swap child content → parent content for LLM)

    Returns top_k docs with keys: doc_id, content, title, source_url, source_type, score.
    """
    ws_keys = workspace_keys or {}
    embedding_provider = _get_embedder(ws_keys)

    # 1. Query expansion
    queries = await expand_query(query, ws_keys)

    # 2. HyDE: embed hypothetical document
    hyde_doc = await generate_hyde_document(query, ws_keys)
    if hyde_doc:
        queries_for_embed = [query, hyde_doc] + queries[1:]
    else:
        queries_for_embed = queries

    # 3. Embed all query variants in one batch + kick off BM25 concurrently
    bm25_tasks = [
        bm25_search(workspace_id, q, _BM25_TOP_K, source_types)
        for q in queries[:2]  # BM25 for original + first expansion
    ]

    batch_results, *bm25_results = await asyncio.gather(
        embedding_provider.embed_batch(queries_for_embed),
        *bm25_tasks,
        return_exceptions=True,
    )
    embed_results = batch_results if not isinstance(batch_results, Exception) else []

    # 4. Vector search for each embedding
    vector_results: list[list[dict]] = []
    if embed_results and db is not None:
        vs_tasks = [
            vector_search(db, workspace_id, er.dense, _VECTOR_TOP_K, source_types)
            for er in embed_results
            if er.dense
        ]
        vector_results = await asyncio.gather(*vs_tasks, return_exceptions=True)
        vector_results = [r for r in vector_results if not isinstance(r, Exception)]

    # 5. Build RRF payload
    payloads: dict[str, dict] = {}
    ranked_lists: list[list[str]] = []

    for vr in vector_results:
        if isinstance(vr, list):
            ranked_lists.append([d["doc_id"] for d in vr])
            for d in vr:
                payloads[d["doc_id"]] = d

    for br in bm25_results:
        if isinstance(br, list):
            ranked_lists.append([d["doc_id"] for d in br])
            for d in br:
                if d["doc_id"] not in payloads:
                    payloads[d["doc_id"]] = d

    if not ranked_lists:
        return []

    fused = reciprocal_rank_fusion(*ranked_lists, payloads=payloads)
    candidates = fused[: _RERANK_TOP_K * 2]  # pass 2x top_k to reranker

    # 6. Reranking
    try:
        reranker = get_reranker_provider(workspace_keys=ws_keys)
        docs_text = [payloads[c.doc_id].get("content", "") for c in candidates]
        ranked = await reranker.rerank(query, docs_text, top_k=top_k)
        results = [
            {**payloads[candidates[r.index].doc_id], "score": r.score}
            for r in ranked
            if r.index < len(candidates)
        ]
    except Exception as exc:
        log.warning("reranker.failed", error=str(exc))
        results = [payloads[c.doc_id] for c in candidates[:top_k]]

    # 7. Parent retrieval: swap child content for richer parent context
    if db is not None:
        results = await _fetch_parent_content(db, results)

    log.info("search.pipeline.done", query=query[:60], results=len(results))
    return results


async def _fetch_parent_content(db: AsyncSession, docs: list[dict]) -> list[dict]:
    """For docs that have a parent, return parent content (richer context for LLM)."""
    from app.models import Document

    enriched = []
    for doc in docs:
        try:
            import uuid as _uuid
            doc_id = doc["doc_id"]
            row = await db.scalar(
                select(Document).where(Document.id == _uuid.UUID(doc_id))
            )
            if row and row.parent_id:
                parent = await db.scalar(
                    select(Document).where(Document.id == row.parent_id)
                )
                if parent:
                    doc = {**doc, "content": parent.content, "parent_used": True}
        except Exception:
            pass
        enriched.append(doc)
    return enriched
