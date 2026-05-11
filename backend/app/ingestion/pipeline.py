"""Ingestion orchestrator: fetch → chunk → enrich → embed → upsert."""

from __future__ import annotations

import asyncio
import hashlib
import uuid
from datetime import datetime, timezone

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ingestion.chunker import Chunk, chunk_document
from app.ingestion.contextual_enricher import enrich_batch
from app.ingestion.embedder import embed_texts
from app.ingestion.fetchers.base import RawDocument
from app.models import DataSource, Document, SyncState
from app.search.sparse_search import ensure_index, index_document

log = structlog.get_logger(__name__)


def _content_hash(content: str) -> str:
    return hashlib.sha256(content.encode()).hexdigest()


async def _upsert_document(
    db: AsyncSession,
    workspace_id: str,
    data_source_id: str,
    raw_doc: RawDocument,
    chunk: Chunk,
    parent_db_id: uuid.UUID | None,
    dense: list[float],
    sparse: dict[int, float] | None,
    contextual_prefix: str,
    embedding_model: str,
) -> uuid.UUID:
    """Insert or update a document row. Returns the doc UUID."""
    content_hash = _content_hash(chunk.content)

    existing = await db.scalar(
        select(Document).where(
            Document.workspace_id == uuid.UUID(workspace_id),
            Document.content_hash == content_hash,
        )
    )
    if existing is not None:
        # Update embedding if model changed
        existing.embedding = dense if dense else None
        existing.sparse_embedding = sparse
        existing.contextual_prefix = contextual_prefix
        return existing.id

    doc = Document(
        workspace_id=uuid.UUID(workspace_id),
        data_source_id=uuid.UUID(data_source_id),
        content=chunk.content,
        embedding=dense if dense else None,
        sparse_embedding=sparse,
        contextual_prefix=contextual_prefix,
        parent_id=parent_db_id,
        chunk_tokens=chunk.token_estimate,
        source_type=raw_doc.source_type,
        source_id=raw_doc.source_id,
        source_url=raw_doc.source_url,
        title=raw_doc.title,
        metadata_=raw_doc.metadata,
        content_hash=content_hash,
        chunk_index=chunk.chunk_index,
        total_chunks=1,
        source_updated_at=raw_doc.source_updated_at,
        embedding_model=embedding_model,
    )
    db.add(doc)
    await db.flush()
    return doc.id


async def run_ingestion_pipeline(
    db: AsyncSession,
    data_source: DataSource,
    raw_docs: list[RawDocument],
    workspace_keys: dict[str, str | None] | None = None,
) -> int:
    """Process raw documents: chunk → enrich → embed → store in Postgres + OpenSearch.

    Returns number of document chunks stored.
    """
    await ensure_index()

    workspace_id = str(data_source.workspace_id)
    data_source_id = str(data_source.id)
    ws_keys = workspace_keys or {}

    from app.providers.embedding.factory import get_embedding_provider
    embedding_model = get_embedding_provider(workspace_keys=ws_keys).name

    total_stored = 0
    embed_cache: dict[str, tuple] = {}

    for raw_doc in raw_docs:
        try:
            chunks = chunk_document(raw_doc.content, metadata=raw_doc.metadata)
            parent_chunks = [c for c in chunks if c.is_parent]
            child_chunks = [c for c in chunks if not c.is_parent]

            # Contextual enrichment (children only — cheaper + more useful)
            child_texts = [c.content for c in child_chunks]
            try:
                prefixes = await enrich_batch(raw_doc.content, child_texts, ws_keys)
            except Exception as exc:
                log.warning("pipeline.enrich_failed", error=str(exc))
                prefixes = [""] * len(child_texts)

            # Embed children (what gets searched)
            enriched_texts = [
                (prefix + "\n\n" + chunk.content).strip() if prefix else chunk.content
                for prefix, chunk in zip(prefixes, child_chunks)
            ]
            embeddings = await embed_texts(enriched_texts, ws_keys, embed_cache)

            # First pass: store parents to get their DB IDs
            parent_db_ids: list[uuid.UUID] = []
            for p_chunk in parent_chunks:
                parent_dense, parent_sparse = [], None
                p_id = await _upsert_document(
                    db, workspace_id, data_source_id, raw_doc,
                    p_chunk, None, parent_dense, parent_sparse, "",
                    embedding_model,
                )
                parent_db_ids.append(p_id)

            # Second pass: store children with parent reference + embeddings
            for i, (c_chunk, (dense, sparse), prefix) in enumerate(
                zip(child_chunks, embeddings, prefixes)
            ):
                p_db_id = (
                    parent_db_ids[c_chunk.parent_index]
                    if c_chunk.parent_index is not None and c_chunk.parent_index < len(parent_db_ids)
                    else None
                )
                doc_id = await _upsert_document(
                    db, workspace_id, data_source_id, raw_doc,
                    c_chunk, p_db_id, dense, sparse, prefix,
                    embedding_model,
                )

                # Index in OpenSearch for BM25
                await index_document(
                    doc_id=str(doc_id),
                    workspace_id=workspace_id,
                    content=c_chunk.content,
                    title=raw_doc.title,
                    source_type=raw_doc.source_type,
                    source_url=raw_doc.source_url,
                    contextual_prefix=prefix,
                    sparse_embedding=sparse,
                    metadata=raw_doc.metadata,
                )
                total_stored += 1

            await db.commit()

        except Exception as exc:
            log.error("pipeline.doc_failed", source_id=raw_doc.source_id, error=str(exc))
            await db.rollback()

    log.info("pipeline.complete", total_stored=total_stored)
    return total_stored
