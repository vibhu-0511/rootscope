from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, Numeric, String, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class QueryTrace(Base):
    __tablename__ = "query_traces"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
    )
    conversation_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("conversations.id", ondelete="SET NULL"),
        nullable=True,
    )
    message_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("messages.id", ondelete="SET NULL"),
        nullable=True,
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )

    query_text: Mapped[str] = mapped_column(nullable=False)
    final_response: Mapped[str | None] = mapped_column(nullable=True)

    total_latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    llm_tokens_input: Mapped[int | None] = mapped_column(Integer, nullable=True)
    llm_tokens_output: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Anthropic prompt-cache read tokens (cost ≈ 10% of regular input tokens)
    llm_tokens_cached: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    estimated_cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(10, 6), nullable=True)
    cache_hit: Mapped[bool] = mapped_column(Boolean, server_default=text("FALSE"))

    steps: Mapped[list] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))

    # Evaluation metrics (populated async after response is generated)
    faithfulness_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    citation_count: Mapped[int] = mapped_column(Integer, server_default=text("0"))

    # Langfuse trace ID for cross-referencing in the observability dashboard
    langfuse_trace_id: Mapped[str | None] = mapped_column(String(100), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
