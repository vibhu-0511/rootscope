"""Celery task: nightly issue clustering (Phase 16)."""
from __future__ import annotations

import asyncio

import structlog

from app.celery_app import celery_app

log = structlog.get_logger(__name__)


@celery_app.task(
    name="app.workers.cluster_worker.run_all_workspace_clusters",
    bind=True,
    max_retries=2,
)
def run_all_workspace_clusters(self) -> None:
    """Cluster issues for every workspace that has Jira documents."""
    asyncio.run(_async_run_all())


@celery_app.task(name="app.workers.cluster_worker.run_workspace_cluster")
def run_workspace_cluster(workspace_id: str) -> None:
    """Cluster a single workspace (on-demand from API)."""
    asyncio.run(_cluster_workspace(workspace_id))


# ── async internals ──────────────────────────────────────────────────────────


async def _async_run_all() -> None:
    from sqlalchemy import select, distinct
    from app.db.postgres import SessionLocal
    from app.models import Document

    async with SessionLocal() as db:
        result = await db.execute(
            select(distinct(Document.workspace_id)).where(
                Document.source_type == "jira",
                Document.embedding.isnot(None),
            )
        )
        workspace_ids = [str(row[0]) for row in result.all()]

    for wid in workspace_ids:
        try:
            await _cluster_workspace(wid)
        except Exception as exc:
            log.error("cluster_worker.failed", workspace_id=wid, error=str(exc))


async def _cluster_workspace(workspace_id: str) -> None:
    from app.db.postgres import SessionLocal
    from app.services.clustering_service import run_clustering

    async with SessionLocal() as db:
        result = await run_clustering(workspace_id, db)

    log.info(
        "cluster_worker.done",
        workspace_id=workspace_id,
        num_clusters=result["num_clusters"],
        num_noise=result["num_noise_points"],
    )
