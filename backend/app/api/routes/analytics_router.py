"""Phase 15 — Analytics + evaluation dashboard endpoints.

GET /api/analytics/overview       summary stats (7d / 30d)
GET /api/analytics/timeseries     daily query volume + latency + faithfulness
GET /api/analytics/providers      per-LLM-provider breakdown
GET /api/analytics/eval-runs      list evaluation runs
POST /api/analytics/eval-runs     trigger a new async eval run
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select, text

from app.api.deps import CurrentWorkspace, DBSession
from app.models.eval_run import EvaluationRun
from app.models.query_trace import QueryTrace

router = APIRouter()


# ─── Schemas ──────────────────────────────────────────────────────────────────

class OverviewOut(BaseModel):
    period_days: int
    total_queries: int
    avg_latency_ms: float | None
    cache_hit_rate: float | None
    avg_faithfulness: float | None
    total_tokens_in: int
    total_tokens_out: int
    total_tokens_cached: int


class TimeseriesPoint(BaseModel):
    date: str       # YYYY-MM-DD
    query_count: int
    avg_latency_ms: float | None
    avg_faithfulness: float | None
    cache_hits: int


class ProviderStat(BaseModel):
    provider: str
    query_count: int
    avg_latency_ms: float | None
    avg_faithfulness: float | None


class EvalRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    eval_dataset_version: str | None
    total_queries: int | None
    recall_at_1: float | None
    recall_at_5: float | None
    recall_at_10: float | None
    mrr: float | None
    avg_faithfulness: float | None
    created_at: datetime


class EvalRunTrigger(BaseModel):
    categories: list[str] | None = None


# ─── Helpers ──────────────────────────────────────────────────────────────────

def _since(days: int) -> datetime:
    return datetime.now(timezone.utc) - timedelta(days=days)


# ─── Routes ───────────────────────────────────────────────────────────────────

@router.get("/overview", response_model=OverviewOut)
async def analytics_overview(
    workspace_and_membership: CurrentWorkspace,
    db: DBSession,
    days: int = Query(default=30, ge=1, le=365),
) -> OverviewOut:
    workspace, _ = workspace_and_membership
    since = _since(days)

    result = await db.execute(
        select(
            func.count(QueryTrace.id).label("total"),
            func.avg(QueryTrace.total_latency_ms).label("avg_latency"),
            func.avg(QueryTrace.faithfulness_score).label("avg_faith"),
            func.sum(QueryTrace.llm_tokens_input).label("tok_in"),
            func.sum(QueryTrace.llm_tokens_output).label("tok_out"),
            func.sum(QueryTrace.llm_tokens_cached).label("tok_cached"),
            func.sum(
                text("CASE WHEN cache_hit THEN 1 ELSE 0 END")
            ).label("cache_hits"),
        ).where(
            QueryTrace.workspace_id == workspace.id,
            QueryTrace.created_at >= since,
        )
    )
    row = result.one()

    total = row.total or 0
    cache_rate = (row.cache_hits / total) if total > 0 else None

    return OverviewOut(
        period_days=days,
        total_queries=total,
        avg_latency_ms=float(row.avg_latency) if row.avg_latency else None,
        cache_hit_rate=cache_rate,
        avg_faithfulness=float(row.avg_faith) if row.avg_faith else None,
        total_tokens_in=int(row.tok_in or 0),
        total_tokens_out=int(row.tok_out or 0),
        total_tokens_cached=int(row.tok_cached or 0),
    )


@router.get("/timeseries", response_model=list[TimeseriesPoint])
async def analytics_timeseries(
    workspace_and_membership: CurrentWorkspace,
    db: DBSession,
    days: int = Query(default=30, ge=1, le=90),
) -> list[TimeseriesPoint]:
    workspace, _ = workspace_and_membership
    since = _since(days)

    result = await db.execute(
        select(
            func.date_trunc("day", QueryTrace.created_at).label("day"),
            func.count(QueryTrace.id).label("cnt"),
            func.avg(QueryTrace.total_latency_ms).label("avg_lat"),
            func.avg(QueryTrace.faithfulness_score).label("avg_faith"),
            func.sum(
                text("CASE WHEN cache_hit THEN 1 ELSE 0 END")
            ).label("hits"),
        )
        .where(
            QueryTrace.workspace_id == workspace.id,
            QueryTrace.created_at >= since,
        )
        .group_by(text("day"))
        .order_by(text("day"))
    )

    return [
        TimeseriesPoint(
            date=row.day.strftime("%Y-%m-%d"),
            query_count=row.cnt,
            avg_latency_ms=float(row.avg_lat) if row.avg_lat else None,
            avg_faithfulness=float(row.avg_faith) if row.avg_faith else None,
            cache_hits=int(row.hits or 0),
        )
        for row in result.all()
    ]


@router.get("/eval-runs", response_model=list[EvalRunOut])
async def list_eval_runs(
    workspace_and_membership: CurrentWorkspace,
    db: DBSession,
    limit: int = Query(default=20, le=100),
) -> list[EvalRunOut]:
    workspace, _ = workspace_and_membership
    rows = await db.scalars(
        select(EvaluationRun)
        .where(EvaluationRun.workspace_id == workspace.id)
        .order_by(EvaluationRun.created_at.desc())
        .limit(limit)
    )
    return [EvalRunOut.model_validate(r) for r in rows.all()]


@router.post("/eval-runs", status_code=status.HTTP_202_ACCEPTED)
async def trigger_eval_run(
    payload: EvalRunTrigger,
    workspace_and_membership: CurrentWorkspace,
) -> dict:
    """Enqueue an async evaluation run via Celery."""
    workspace, _ = workspace_and_membership
    try:
        from app.workers.eval_worker import run_weekly_eval
        task = run_weekly_eval.delay(str(workspace.id))
        return {"task_id": task.id, "status": "queued"}
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Could not enqueue eval: {exc}") from exc
