"""Hybrid search endpoint."""

from __future__ import annotations

from typing import Any

import structlog
from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.api.deps import CurrentWorkspace, DBSession

log = structlog.get_logger(__name__)
router = APIRouter()


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=1000)
    top_k: int = Field(default=8, ge=1, le=50)
    source_types: list[str] | None = None


class SearchResult(BaseModel):
    doc_id: str
    title: str
    content: str
    source_url: str | None
    source_type: str
    score: float


class SearchResponse(BaseModel):
    query: str
    results: list[SearchResult]
    total: int


@router.post("", response_model=SearchResponse)
async def search(
    payload: SearchRequest,
    workspace_and_membership: CurrentWorkspace,
    db: DBSession,
) -> SearchResponse:
    workspace, _ = workspace_and_membership

    from app.search.pipeline import hybrid_search_pipeline

    results = await hybrid_search_pipeline(
        workspace_id=str(workspace.id),
        query=payload.query,
        top_k=payload.top_k,
        db=db,
        source_types=payload.source_types,
    )

    return SearchResponse(
        query=payload.query,
        results=[
            SearchResult(
                doc_id=r["doc_id"],
                title=r.get("title", ""),
                content=r["content"][:500],  # truncate for API response
                source_url=r.get("source_url"),
                source_type=r.get("source_type", ""),
                score=r.get("score", 0.0),
            )
            for r in results
        ],
        total=len(results),
    )
