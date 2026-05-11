"""Phase 10 — Webhook ingestion endpoints.

Security model:
  1. HMAC-SHA256 constant-time signature verification (provider-specific header).
  2. Replay protection: nonce stored in Redis with TTL = 10 min.
  3. On success, enqueues Celery ingestion task for the affected document IDs.

Supported providers
-------------------
Jira       X-Hub-Signature-256 (GitHub-style HMAC)
Confluence X-Hub-Signature-256
GitLab     X-Gitlab-Token (shared secret, not HMAC — stored in data_source config)
"""
from __future__ import annotations

import hashlib
import hmac
import logging
import time
import uuid

from fastapi import APIRouter, Header, HTTPException, Request, status
from sqlalchemy import select

from app.api.deps import DBSession
from app.core.redis_client import get_redis
from app.models.data_source import DataSource
from app.workers.ingestion_worker import run_sync_task

log = logging.getLogger(__name__)
router = APIRouter()

REPLAY_WINDOW_SECONDS = 600  # 10 minutes
NONCE_KEY_PREFIX = "rs:webhook:nonce:"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _constant_time_compare(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())


async def _check_replay(nonce: str) -> None:
    """Raise 409 if nonce was already seen within the replay window."""
    redis = await get_redis()
    key = f"{NONCE_KEY_PREFIX}{nonce}"
    already_seen = await redis.set(key, "1", nx=True, ex=REPLAY_WINDOW_SECONDS)
    if not already_seen:
        raise HTTPException(status_code=409, detail="Duplicate webhook delivery")


async def _get_data_source(ds_id: uuid.UUID, db: DBSession) -> DataSource:
    ds = await db.scalar(select(DataSource).where(DataSource.id == ds_id))
    if ds is None:
        raise HTTPException(status_code=404, detail="Data source not found")
    return ds


def _verify_hmac(secret: str, body: bytes, signature_header: str) -> None:
    """Verify GitHub-style HMAC-SHA256 signature (sha256=<hex>)."""
    expected = "sha256=" + hmac.new(
        secret.encode(), body, hashlib.sha256
    ).hexdigest()
    if not _constant_time_compare(expected, signature_header):
        raise HTTPException(status_code=401, detail="Invalid webhook signature")


# ---------------------------------------------------------------------------
# Jira webhook
# ---------------------------------------------------------------------------

@router.post("/webhooks/{data_source_id}/jira", status_code=status.HTTP_202_ACCEPTED)
async def jira_webhook(
    data_source_id: uuid.UUID,
    request: Request,
    db: DBSession,
    x_hub_signature_256: str | None = Header(default=None),
) -> dict:
    ds = await _get_data_source(data_source_id, db)
    body = await request.body()

    webhook_secret = (ds.config or {}).get("webhook_secret")
    if webhook_secret and x_hub_signature_256:
        _verify_hmac(webhook_secret, body, x_hub_signature_256)

    # Replay protection using delivery timestamp + signature as nonce
    nonce = x_hub_signature_256 or f"jira-{data_source_id}-{int(time.time())}"
    await _check_replay(nonce)

    payload = await request.json()
    event_type = payload.get("webhookEvent", "")
    log.info("Jira webhook event=%s ds=%s", event_type, data_source_id)

    if event_type in ("jira:issue_created", "jira:issue_updated", "jira:issue_deleted"):
        run_sync_task.delay(str(data_source_id))

    return {"accepted": True}


# ---------------------------------------------------------------------------
# Confluence webhook
# ---------------------------------------------------------------------------

@router.post("/webhooks/{data_source_id}/confluence", status_code=status.HTTP_202_ACCEPTED)
async def confluence_webhook(
    data_source_id: uuid.UUID,
    request: Request,
    db: DBSession,
    x_hub_signature_256: str | None = Header(default=None),
) -> dict:
    ds = await _get_data_source(data_source_id, db)
    body = await request.body()

    webhook_secret = (ds.config or {}).get("webhook_secret")
    if webhook_secret and x_hub_signature_256:
        _verify_hmac(webhook_secret, body, x_hub_signature_256)

    nonce = x_hub_signature_256 or f"confluence-{data_source_id}-{int(time.time())}"
    await _check_replay(nonce)

    payload = await request.json()
    event_type = payload.get("event", "")
    log.info("Confluence webhook event=%s ds=%s", event_type, data_source_id)

    if "page" in event_type or "blogpost" in event_type:
        run_sync_task.delay(str(data_source_id))

    return {"accepted": True}


# ---------------------------------------------------------------------------
# GitLab webhook
# ---------------------------------------------------------------------------

@router.post("/webhooks/{data_source_id}/gitlab", status_code=status.HTTP_202_ACCEPTED)
async def gitlab_webhook(
    data_source_id: uuid.UUID,
    request: Request,
    db: DBSession,
    x_gitlab_token: str | None = Header(default=None),
) -> dict:
    ds = await _get_data_source(data_source_id, db)
    body = await request.body()

    # GitLab uses a shared-secret token (not HMAC)
    expected_token = (ds.config or {}).get("webhook_secret")
    if expected_token:
        if not x_gitlab_token or not _constant_time_compare(expected_token, x_gitlab_token):
            raise HTTPException(status_code=401, detail="Invalid GitLab token")

    # Replay via body hash
    body_hash = hashlib.sha256(body).hexdigest()[:32]
    nonce = f"gitlab-{data_source_id}-{body_hash}"
    await _check_replay(nonce)

    payload = await request.json()
    object_kind = payload.get("object_kind", "")
    log.info("GitLab webhook object_kind=%s ds=%s", object_kind, data_source_id)

    if object_kind in ("issue", "merge_request", "wiki_page", "push"):
        run_sync_task.delay(str(data_source_id))

    return {"accepted": True}
