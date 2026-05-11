"""Phase 8 — Query trace log endpoint.

GET /api/traces   returns paginated QueryTrace records for the current workspace.
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from app.api.deps import CurrentWorkspace, DBSession
from app.models.query_trace import QueryTrace

router = APIRouter()


class TraceOut(BaseModel):
    model_config = ConfigDict(from_attributes=False)

    id: uuid.UUID
    query: str
    answer: str | None
    latency_ms: int | None
    llm_tokens_in: int | None
    llm_tokens_out: int | None
    llm_tokens_cached: int | None
    citation_count: int | None
    faithfulness_score: float | None
    cache_hit: bool
    created_at: str
    langfuse_trace_id: str | None


@router.get("", response_model=list[TraceOut])
async def list_traces(
    workspace_and_membership: CurrentWorkspace,
    db: DBSession,
    limit: int = Query(default=20, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[TraceOut]:
    workspace, _ = workspace_and_membership
    rows = await db.scalars(
        select(QueryTrace)
        .where(QueryTrace.workspace_id == workspace.id)
        .order_by(QueryTrace.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return [
        TraceOut(
            id=t.id,
            query=t.query_text,
            answer=t.final_response,
            latency_ms=t.total_latency_ms,
            llm_tokens_in=t.llm_tokens_input,
            llm_tokens_out=t.llm_tokens_output,
            llm_tokens_cached=t.llm_tokens_cached,
            citation_count=t.citation_count,
            faithfulness_score=t.faithfulness_score,
            cache_hit=bool(t.cache_hit),
            created_at=t.created_at.isoformat(),
            langfuse_trace_id=t.langfuse_trace_id,
        )
        for t in rows.all()
    ]
