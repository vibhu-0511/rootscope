from __future__ import annotations

import uuid
from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
    )
    data_source_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("data_sources.id", ondelete="CASCADE"),
        nullable=False,
    )

    # ── Content ───────────────────────────────────────────────────────────
    content: Mapped[str] = mapped_column(nullable=False)

    # ── Embeddings ─────────────────────────────────────────────────────────
    # Dense 384-dim (sentence-transformers all-MiniLM-L6-v2)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(384), nullable=True)
    # Sparse lexical weights {token_id: weight} from BGE-M3 for hybrid BM25-style retrieval
    sparse_embedding: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    # ── Contextual retrieval ───────────────────────────────────────────────
    # LLM-generated context prefix injected at ingestion time (Anthropic Contextual Retrieval)
    contextual_prefix: Mapped[str | None] = mapped_column(Text, nullable=True)

    # ── Parent-child chunking ──────────────────────────────────────────────
    # Small chunks (256 tok) are embedded; parent_id points to the 1024-tok parent
    # retrieved and sent to the LLM for richer context
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="SET NULL"),
        nullable=True,
    )
    chunk_tokens: Mapped[int] = mapped_column(Integer, server_default=text("0"))

    # ── Source metadata ────────────────────────────────────────────────────
    source_type: Mapped[str] = mapped_column(String(20), nullable=False)
    source_id: Mapped[str] = mapped_column(String(200), nullable=False)
    source_url: Mapped[str | None] = mapped_column(nullable=True)
    title: Mapped[str | None] = mapped_column(String(500), nullable=True)

    metadata_: Mapped[dict] = mapped_column(
        "metadata", JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)

    chunk_index: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    total_chunks: Mapped[int] = mapped_column(Integer, server_default=text("1"))
    boost_score: Mapped[float] = mapped_column(Float, server_default=text("1.0"))

    source_updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    embedding_model: Mapped[str] = mapped_column(
        String(100), server_default=text("'BAAI/bge-m3'")
    )
