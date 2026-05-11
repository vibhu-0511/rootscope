"""Data source CRUD, test-connection, and sync-trigger endpoints."""

from __future__ import annotations

import secrets
import uuid

import httpx
import structlog
from fastapi import APIRouter, HTTPException, Request, status
from sqlalchemy import select

from app.api.deps import CurrentWorkspace, DBSession
from app.core.security import get_cipher
from app.models import DataSource, SyncState
from app.models.enums import WorkspaceRole
from app.schemas.data_source import (
    DataSourceCreate,
    DataSourceOut,
    DataSourceUpdate,
    SyncStatusOut,
    TestConnectionResult,
)

log = structlog.get_logger(__name__)
router = APIRouter()


def _require_admin(membership) -> None:
    if membership.role not in (WorkspaceRole.OWNER.value, WorkspaceRole.ADMIN.value):
        raise HTTPException(status_code=403, detail="OWNER or ADMIN role required")


def _ds_to_out(ds: DataSource, request: Request) -> DataSourceOut:
    webhook_url = str(request.base_url).rstrip("/") + f"/api/webhooks/{ds.id}"
    return DataSourceOut(
        id=ds.id,
        workspace_id=ds.workspace_id,
        source_type=ds.source_type,
        name=ds.name,
        config=ds.config,
        webhook_url=webhook_url,
        is_active=ds.is_active,
        last_sync_at=ds.last_sync_at,
        last_sync_status=ds.last_sync_status,
        error_message=ds.error_message,
        created_at=ds.created_at,
    )


# ── CRUD ──────────────────────────────────────────────────────────────────────

@router.get("", response_model=list[DataSourceOut])
async def list_data_sources(
    request: Request,
    workspace_and_membership: CurrentWorkspace,
    db: DBSession,
) -> list[DataSourceOut]:
    workspace, _ = workspace_and_membership
    rows = await db.execute(
        select(DataSource)
        .where(DataSource.workspace_id == workspace.id)
        .order_by(DataSource.created_at.asc())
    )
    return [_ds_to_out(ds, request) for ds in rows.scalars().all()]


@router.post("", response_model=DataSourceOut, status_code=status.HTTP_201_CREATED)
async def create_data_source(
    request: Request,
    payload: DataSourceCreate,
    workspace_and_membership: CurrentWorkspace,
    db: DBSession,
) -> DataSourceOut:
    workspace, membership = workspace_and_membership
    _require_admin(membership)

    cipher = get_cipher()
    encrypted = cipher.encrypt(str(payload.credentials))
    webhook_secret = secrets.token_hex(32)

    ds = DataSource(
        workspace_id=workspace.id,
        source_type=payload.source_type,
        name=payload.name,
        config=payload.config,
        credentials_encrypted=encrypted,
        webhook_secret=webhook_secret,
    )
    db.add(ds)
    await db.flush()

    db.add(SyncState(data_source_id=ds.id))
    await db.commit()
    await db.refresh(ds)

    log.info("data_source.created", ds_id=str(ds.id), type=ds.source_type)
    return _ds_to_out(ds, request)


@router.get("/{ds_id}", response_model=DataSourceOut)
async def get_data_source(
    ds_id: uuid.UUID,
    request: Request,
    workspace_and_membership: CurrentWorkspace,
    db: DBSession,
) -> DataSourceOut:
    workspace, _ = workspace_and_membership
    ds = await db.scalar(
        select(DataSource).where(
            DataSource.id == ds_id, DataSource.workspace_id == workspace.id
        )
    )
    if ds is None:
        raise HTTPException(status_code=404, detail="Data source not found")
    return _ds_to_out(ds, request)


@router.patch("/{ds_id}", response_model=DataSourceOut)
async def update_data_source(
    ds_id: uuid.UUID,
    payload: DataSourceUpdate,
    request: Request,
    workspace_and_membership: CurrentWorkspace,
    db: DBSession,
) -> DataSourceOut:
    workspace, membership = workspace_and_membership
    _require_admin(membership)

    ds = await db.scalar(
        select(DataSource).where(
            DataSource.id == ds_id, DataSource.workspace_id == workspace.id
        )
    )
    if ds is None:
        raise HTTPException(status_code=404, detail="Data source not found")

    if payload.name is not None:
        ds.name = payload.name
    if payload.config is not None:
        ds.config = payload.config
    if payload.credentials is not None:
        ds.credentials_encrypted = get_cipher().encrypt(str(payload.credentials))
    if payload.is_active is not None:
        ds.is_active = payload.is_active

    await db.commit()
    await db.refresh(ds)
    return _ds_to_out(ds, request)


@router.delete("/{ds_id}")
async def delete_data_source(
    ds_id: uuid.UUID,
    workspace_and_membership: CurrentWorkspace,
    db: DBSession,
) -> dict:
    workspace, membership = workspace_and_membership
    _require_admin(membership)

    ds = await db.scalar(
        select(DataSource).where(
            DataSource.id == ds_id, DataSource.workspace_id == workspace.id
        )
    )
    if ds is None:
        raise HTTPException(status_code=404, detail="Data source not found")

    await db.delete(ds)
    await db.commit()
    return {"deleted": True}


# ── Test connection ───────────────────────────────────────────────────────────

@router.post("/{ds_id}/test", response_model=TestConnectionResult)
async def test_connection(
    ds_id: uuid.UUID,
    workspace_and_membership: CurrentWorkspace,
    db: DBSession,
) -> TestConnectionResult:
    workspace, _ = workspace_and_membership
    ds = await db.scalar(
        select(DataSource).where(
            DataSource.id == ds_id, DataSource.workspace_id == workspace.id
        )
    )
    if ds is None:
        raise HTTPException(status_code=404, detail="Data source not found")

    try:
        credentials = eval(get_cipher().decrypt(ds.credentials_encrypted))  # dict stored as str
    except Exception:
        return TestConnectionResult(ok=False, message="Failed to decrypt credentials")

    ok, message = await _test_connection(ds.source_type, ds.config, credentials)
    return TestConnectionResult(ok=ok, message=message)


async def _test_connection(source_type: str, config: dict, credentials: dict) -> tuple[bool, str]:
    from app.ingestion.fetchers.confluence import ConfluenceFetcher
    from app.ingestion.fetchers.gitlab import GitLabFetcher
    from app.ingestion.fetchers.jira import JiraFetcher

    fetchers = {"jira": JiraFetcher, "confluence": ConfluenceFetcher, "gitlab": GitLabFetcher}
    fetcher_cls = fetchers.get(source_type)
    if not fetcher_cls:
        return False, f"Unknown source type: {source_type}"
    return await fetcher_cls().test_connection(config, credentials)


# ── Sync ──────────────────────────────────────────────────────────────────────

@router.post("/{ds_id}/sync", response_model=SyncStatusOut, status_code=status.HTTP_202_ACCEPTED)
async def trigger_sync(
    ds_id: uuid.UUID,
    workspace_and_membership: CurrentWorkspace,
    db: DBSession,
) -> SyncStatusOut:
    workspace, membership = workspace_and_membership
    _require_admin(membership)

    ds = await db.scalar(
        select(DataSource).where(
            DataSource.id == ds_id, DataSource.workspace_id == workspace.id
        )
    )
    if ds is None:
        raise HTTPException(status_code=404, detail="Data source not found")

    sync = await db.scalar(
        select(SyncState).where(SyncState.data_source_id == ds_id)
    )
    if sync and sync.last_sync_status == "running":
        return SyncStatusOut(
            data_source_id=ds_id,
            status="running",
            documents_synced=sync.documents_synced,
            last_sync_at=sync.last_synced_at,
        )

    # Enqueue Celery task (import here to avoid circular at module load)
    from app.workers.ingestion_worker import run_sync_task
    run_sync_task.delay(str(ds_id))

    return SyncStatusOut(data_source_id=ds_id, status="pending")


@router.get("/{ds_id}/sync-status", response_model=SyncStatusOut)
async def get_sync_status(
    ds_id: uuid.UUID,
    workspace_and_membership: CurrentWorkspace,
    db: DBSession,
) -> SyncStatusOut:
    workspace, _ = workspace_and_membership
    ds = await db.scalar(
        select(DataSource).where(
            DataSource.id == ds_id, DataSource.workspace_id == workspace.id
        )
    )
    if ds is None:
        raise HTTPException(status_code=404, detail="Data source not found")

    sync = await db.scalar(select(SyncState).where(SyncState.data_source_id == ds_id))
    return SyncStatusOut(
        data_source_id=ds_id,
        status=sync.last_sync_status or "idle" if sync else "idle",
        documents_synced=sync.documents_synced if sync else 0,
        last_sync_at=sync.last_synced_at if sync else None,
        error_message=sync.error_message if sync else None,
    )
