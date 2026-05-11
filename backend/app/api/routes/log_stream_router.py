"""Phase 12 — Log stream CRUD + Docker connection management.

Routes
------
GET    /api/log-streams                list
POST   /api/log-streams                create
GET    /api/log-streams/{id}           get
PUT    /api/log-streams/{id}           update
DELETE /api/log-streams/{id}           delete
POST   /api/log-streams/{id}/test      test Docker connection
POST   /api/log-streams/{id}/start     activate (is_active=True)
POST   /api/log-streams/{id}/stop      deactivate (is_active=False)
GET    /api/log-streams/{id}/entries   paginated log entries
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import select

from app.api.deps import CurrentWorkspace, DBSession
from app.models.log_stream import LogEntry, LogStream
from app.schemas.log_stream import (
    LogEntryOut,
    LogStreamCreate,
    LogStreamOut,
    LogStreamTestResult,
    LogStreamUpdate,
)

router = APIRouter()


async def _get_or_404(ls_id: uuid.UUID, workspace_id: uuid.UUID, db: DBSession) -> LogStream:
    ls = await db.scalar(
        select(LogStream).where(
            LogStream.id == ls_id,
            LogStream.workspace_id == workspace_id,
        )
    )
    if ls is None:
        raise HTTPException(status_code=404, detail="Log stream not found")
    return ls


@router.get("", response_model=list[LogStreamOut])
async def list_log_streams(
    workspace_and_membership: CurrentWorkspace,
    db: DBSession,
) -> list[LogStreamOut]:
    workspace, _ = workspace_and_membership
    rows = await db.scalars(
        select(LogStream)
        .where(LogStream.workspace_id == workspace.id)
        .order_by(LogStream.created_at.desc())
    )
    return [LogStreamOut.model_validate(ls) for ls in rows.all()]


@router.post("", response_model=LogStreamOut, status_code=status.HTTP_201_CREATED)
async def create_log_stream(
    payload: LogStreamCreate,
    workspace_and_membership: CurrentWorkspace,
    db: DBSession,
) -> LogStreamOut:
    workspace, _ = workspace_and_membership
    ls = LogStream(
        workspace_id=workspace.id,
        name=payload.name,
        container_name=payload.container_name,
        docker_host=payload.docker_host,
        log_levels=payload.log_levels,
        keyword_filters=payload.keyword_filters,
        retention_hours=payload.retention_hours,
    )
    db.add(ls)
    await db.commit()
    await db.refresh(ls)
    return LogStreamOut.model_validate(ls)


@router.get("/{log_stream_id}", response_model=LogStreamOut)
async def get_log_stream(
    log_stream_id: uuid.UUID,
    workspace_and_membership: CurrentWorkspace,
    db: DBSession,
) -> LogStreamOut:
    workspace, _ = workspace_and_membership
    ls = await _get_or_404(log_stream_id, workspace.id, db)
    return LogStreamOut.model_validate(ls)


@router.put("/{log_stream_id}", response_model=LogStreamOut)
async def update_log_stream(
    log_stream_id: uuid.UUID,
    payload: LogStreamUpdate,
    workspace_and_membership: CurrentWorkspace,
    db: DBSession,
) -> LogStreamOut:
    workspace, _ = workspace_and_membership
    ls = await _get_or_404(log_stream_id, workspace.id, db)
    for field, val in payload.model_dump(exclude_none=True).items():
        setattr(ls, field, val)
    await db.commit()
    await db.refresh(ls)
    return LogStreamOut.model_validate(ls)


@router.delete("/{log_stream_id}")
async def delete_log_stream(
    log_stream_id: uuid.UUID,
    workspace_and_membership: CurrentWorkspace,
    db: DBSession,
) -> dict:
    workspace, _ = workspace_and_membership
    ls = await _get_or_404(log_stream_id, workspace.id, db)
    await db.delete(ls)
    await db.commit()
    return {"deleted": True}


@router.post("/{log_stream_id}/test", response_model=LogStreamTestResult)
async def test_log_stream(
    log_stream_id: uuid.UUID,
    workspace_and_membership: CurrentWorkspace,
    db: DBSession,
) -> LogStreamTestResult:
    """Attempt to connect to Docker and return a log sample."""
    workspace, _ = workspace_and_membership
    ls = await _get_or_404(log_stream_id, workspace.id, db)
    try:
        import docker  # type: ignore[import-untyped]
        client = docker.DockerClient(base_url=ls.docker_host)
        if ls.container_name:
            try:
                container = client.containers.get(ls.container_name)
                status_str = container.status
                sample = container.logs(tail=3, timestamps=True).decode(errors="replace")
                return LogStreamTestResult(
                    ok=True,
                    message=f"Connected. Container '{ls.container_name}' is {status_str}.",
                    container_status=status_str,
                    recent_log_sample=sample[:500] if sample else None,
                )
            except docker.errors.NotFound:
                return LogStreamTestResult(
                    ok=False,
                    message=f"Container '{ls.container_name}' not found.",
                )
        else:
            containers = client.containers.list()
            return LogStreamTestResult(
                ok=True,
                message=f"Docker connected. {len(containers)} running container(s).",
            )
    except Exception as exc:
        return LogStreamTestResult(ok=False, message=str(exc))


@router.post("/{log_stream_id}/start", response_model=LogStreamOut)
async def start_log_stream(
    log_stream_id: uuid.UUID,
    workspace_and_membership: CurrentWorkspace,
    db: DBSession,
) -> LogStreamOut:
    workspace, _ = workspace_and_membership
    ls = await _get_or_404(log_stream_id, workspace.id, db)
    ls.is_active = True
    await db.commit()
    await db.refresh(ls)
    # Kick off the Celery worker
    try:
        from app.workers.docker_log_worker import run_docker_log_ingestion
        run_docker_log_ingestion.delay(str(log_stream_id))
    except Exception:
        pass
    return LogStreamOut.model_validate(ls)


@router.post("/{log_stream_id}/stop", response_model=LogStreamOut)
async def stop_log_stream(
    log_stream_id: uuid.UUID,
    workspace_and_membership: CurrentWorkspace,
    db: DBSession,
) -> LogStreamOut:
    workspace, _ = workspace_and_membership
    ls = await _get_or_404(log_stream_id, workspace.id, db)
    ls.is_active = False
    await db.commit()
    await db.refresh(ls)
    return LogStreamOut.model_validate(ls)


@router.get("/{log_stream_id}/entries", response_model=list[LogEntryOut])
async def list_log_entries(
    log_stream_id: uuid.UUID,
    workspace_and_membership: CurrentWorkspace,
    db: DBSession,
    limit: int = Query(default=50, le=200),
    offset: int = Query(default=0, ge=0),
    level: str | None = Query(default=None),
) -> list[LogEntryOut]:
    workspace, _ = workspace_and_membership
    await _get_or_404(log_stream_id, workspace.id, db)

    q = (
        select(LogEntry)
        .where(
            LogEntry.log_stream_id == log_stream_id,
            LogEntry.workspace_id == workspace.id,
        )
        .order_by(LogEntry.timestamp.desc())
        .limit(limit)
        .offset(offset)
    )
    if level:
        q = q.where(LogEntry.level == level.upper())

    rows = await db.scalars(q)
    return [
        LogEntryOut(
            id=e.id,
            log_stream_id=e.log_stream_id,
            timestamp=e.timestamp,
            level=e.level,
            message=e.message,
            error_type=e.error_type,
            stack_trace=e.stack_trace,
            created_at=e.created_at,
        )
        for e in rows.all()
    ]
