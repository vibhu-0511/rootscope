from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class Workspace(Base):
    __tablename__ = "workspaces"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    owner_email: Mapped[str] = mapped_column(String(255), nullable=False)

    # Legacy single key — kept for migration compatibility; new keys use per-provider columns
    openai_api_key_encrypted: Mapped[str | None] = mapped_column(nullable=True)
    # Per-provider encrypted API keys (stored at workspace level for bring-your-own-key)
    llm_api_key_encrypted: Mapped[str | None] = mapped_column(nullable=True)
    embedding_api_key_encrypted: Mapped[str | None] = mapped_column(nullable=True)

    # Provider selection (overrides system defaults for this workspace)
    llm_provider: Mapped[str] = mapped_column(
        String(50), nullable=False, server_default=text("'ollama'")
    )
    embedding_provider: Mapped[str] = mapped_column(
        String(50), nullable=False, server_default=text("'bge_m3'")
    )
    reranker_provider: Mapped[str] = mapped_column(
        String(50), nullable=False, server_default=text("'bge_reranker'")
    )
    embedding_dim: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("1024")
    )

    settings: Mapped[dict] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    members: Mapped[list[WorkspaceMember]] = relationship(
        back_populates="workspace", cascade="all, delete-orphan"
    )


class WorkspaceMember(Base):
    __tablename__ = "workspace_members"

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        primary_key=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    role: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'MEMBER'")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    workspace: Mapped[Workspace] = relationship(back_populates="members")
    user: Mapped["User"] = relationship(back_populates="memberships")  # noqa: F821
