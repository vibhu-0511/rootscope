"""OpenSearch sparse + BM25 search.

Index structure:
  - `content`: full-text BM25 index
  - `sparse_embedding`: rank_features field for BGE-M3 sparse token weights
  - `workspace_id`: keyword filter for tenant isolation
"""

from __future__ import annotations

import structlog

from app.db.opensearch import get_opensearch

log = structlog.get_logger(__name__)

INDEX_NAME = "rootscope_documents"

_INDEX_MAPPING = {
    "mappings": {
        "properties": {
            "doc_id": {"type": "keyword"},
            "workspace_id": {"type": "keyword"},
            "content": {"type": "text", "analyzer": "english"},
            "title": {"type": "text", "analyzer": "english"},
            "source_type": {"type": "keyword"},
            "source_url": {"type": "keyword", "index": False},
            "contextual_prefix": {"type": "text"},
            "sparse_embedding": {"type": "rank_features"},
            "metadata": {"type": "object", "enabled": False},
        }
    },
    "settings": {
        "number_of_shards": 1,
        "number_of_replicas": 0,
    },
}


async def ensure_index() -> None:
    """Create the OpenSearch index if it does not exist."""
    os_client = get_opensearch()
    exists = await os_client.indices.exists(index=INDEX_NAME)
    if not exists:
        await os_client.indices.create(index=INDEX_NAME, body=_INDEX_MAPPING)
        log.info("opensearch.index_created", index=INDEX_NAME)


async def index_document(
    doc_id: str,
    workspace_id: str,
    content: str,
    title: str,
    source_type: str,
    source_url: str | None = None,
    contextual_prefix: str | None = None,
    sparse_embedding: dict[int, float] | None = None,
    metadata: dict | None = None,
) -> None:
    """Upsert one document into OpenSearch."""
    os_client = get_opensearch()
    body: dict = {
        "doc_id": doc_id,
        "workspace_id": workspace_id,
        "content": (contextual_prefix + "\n\n" + content) if contextual_prefix else content,
        "title": title or "",
        "source_type": source_type,
        "source_url": source_url or "",
        "contextual_prefix": contextual_prefix or "",
        "metadata": metadata or {},
    }
    if sparse_embedding:
        # OpenSearch rank_features expects {token_str: weight}
        body["sparse_embedding"] = {str(k): float(v) for k, v in sparse_embedding.items()}

    await os_client.index(index=INDEX_NAME, id=doc_id, body=body)


async def bm25_search(
    workspace_id: str,
    query: str,
    top_k: int = 20,
    source_types: list[str] | None = None,
) -> list[dict]:
    """BM25 multi-match search across title + content."""
    os_client = get_opensearch()

    must: list[dict] = [
        {"term": {"workspace_id": workspace_id}},
        {
            "multi_match": {
                "query": query,
                "fields": ["title^2", "content", "contextual_prefix"],
                "type": "best_fields",
                "fuzziness": "AUTO",
            }
        },
    ]
    if source_types:
        must.append({"terms": {"source_type": source_types}})

    body = {"query": {"bool": {"must": must}}, "size": top_k}

    try:
        resp = await os_client.search(index=INDEX_NAME, body=body)
    except Exception as exc:
        log.warning("bm25_search.failed", error=str(exc))
        return []

    hits = resp.get("hits", {}).get("hits", [])
    log.debug("bm25_search.done", hits=len(hits), workspace=workspace_id)
    return [
        {
            "doc_id": h["_source"].get("doc_id", h["_id"]),
            "content": h["_source"].get("content", ""),
            "title": h["_source"].get("title", ""),
            "source_url": h["_source"].get("source_url"),
            "source_type": h["_source"].get("source_type", ""),
            "score": h["_score"],
        }
        for h in hits
    ]


async def delete_document(doc_id: str) -> None:
    os_client = get_opensearch()
    try:
        await os_client.delete(index=INDEX_NAME, id=doc_id, ignore=[404])
    except Exception as exc:
        log.warning("opensearch.delete_failed", doc_id=doc_id, error=str(exc))
