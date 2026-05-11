"""Celery ingestion worker — fetches, chunks, enriches, embeds, stores."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone

import structlog

from app.celery_app import celery_app

log = structlog.get_logger(__name__)


@celery_app.task(
    name="ingestion.run_sync",
    bind=True,
    max_retries=3,
    default_retry_delay=60,
    soft_time_limit=3600,
)
def run_sync_task(self, data_source_id: str) -> dict:
    """Full sync for one data source.

    Runs inside an asyncio event loop (Celery is sync; we bridge with asyncio.run).
    """
    try:
        return asyncio.run(_async_sync(data_source_id))
    except Exception as exc:
        log.error("ingestion_worker.failed", ds_id=data_source_id, error=str(exc))
        raise self.retry(exc=exc)


async def _async_sync(data_source_id: str) -> dict:
    from sqlalchemy import select

    from app.db.postgres import SessionLocal
    from app.ingestion.fetchers.confluence import ConfluenceFetcher
    from app.ingestion.fetchers.gitlab import GitLabFetcher
    from app.ingestion.fetchers.jira import JiraFetcher
    from app.ingestion.pipeline import run_ingestion_pipeline
    from app.models import DataSource, SyncState
    from app.core.security import get_cipher

    fetchers = {
        "jira": JiraFetcher,
        "confluence": ConfluenceFetcher,
        "gitlab": GitLabFetcher,
    }

    async with SessionLocal() as db:
        import uuid

        ds = await db.scalar(
            select(DataSource).where(DataSource.id == uuid.UUID(data_source_id))
        )
        if ds is None:
            return {"error": "DataSource not found"}

        # Mark as running
        sync = await db.scalar(
            select(SyncState).where(SyncState.data_source_id == ds.id)
        )
        if sync is None:
            sync = SyncState(data_source_id=ds.id)
            db.add(sync)
        sync.last_sync_status = "running"
        await db.commit()

        try:
            cipher = get_cipher()
            credentials = eval(cipher.decrypt(ds.credentials_encrypted))

            fetcher_cls = fetchers.get(ds.source_type)
            if not fetcher_cls:
                raise ValueError(f"No fetcher for source_type={ds.source_type}")

            log.info("ingestion.fetch_start", ds_id=data_source_id, type=ds.source_type)
            raw_docs = await fetcher_cls().fetch_all(ds.config, credentials)
            log.info("ingestion.fetch_done", count=len(raw_docs))

            stored = await run_ingestion_pipeline(db, ds, raw_docs)

            # Update sync state
            sync.last_sync_status = "success"
            sync.documents_synced = stored
            sync.last_synced_at = datetime.now(timezone.utc)
            sync.error_message = None
            ds.last_sync_at = sync.last_synced_at
            ds.last_sync_status = "success"
            ds.error_message = None
            await db.commit()

            log.info("ingestion.sync_done", ds_id=data_source_id, stored=stored)
            return {"status": "success", "documents_synced": stored}

        except Exception as exc:
            log.error("ingestion.sync_failed", ds_id=data_source_id, error=str(exc))
            sync.last_sync_status = "failure"
            sync.error_message = str(exc)[:500]
            ds.last_sync_status = "failure"
            ds.error_message = str(exc)[:500]
            await db.commit()
            raise
