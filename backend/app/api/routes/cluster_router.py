"""Issue clustering API endpoints (Phase 16)."""
from __future__ import annotations

from datetime import datetime

import structlog
from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import CurrentUser, CurrentWorkspace, DBSession
from app.models import IssueCluster, IssueClusterMember, Document
from app.schemas.cluster import ClusterSummary, ClusterRunOut, ClusterRunListOut

log = structlog.get_logger(__name__)
router = APIRouter()


@router.get("", response_model=ClusterRunListOut)
async def list_clusters(
    workspace_and_member: CurrentWorkspace,
    db: DBSession,
    limit: int = Query(20, ge=1, le=100),
):
    """Return current issue clusters for the workspace."""
    workspace, _ = workspace_and_member
    result = await db.execute(
        select(IssueCluster)
        .where(IssueCluster.workspace_id == workspace.id)
        .order_by(desc(IssueCluster.member_count))
        .limit(limit)
    )
    clusters = result.scalars().all()

    summaries = []
    for c in clusters:
        top_issues = await _top_issue_keys(c.id, db)
        summaries.append(
            ClusterSummary(
                cluster_id=0,  # internal ordering not stored
                label=c.cluster_label or "Unlabelled cluster",
                size=c.member_count or 0,
                top_issues=top_issues,
                avg_priority=None,
                first_seen=None,
                last_seen=c.last_updated,
            )
        )

    # Wrap as a synthetic "run" representing current state
    run = ClusterRunOut(
        id="current",
        workspace_id=str(workspace.id),
        ran_at=clusters[0].last_updated if clusters else datetime.utcnow(),
        num_clusters=len(clusters),
        num_noise_points=0,
        clusters=summaries,
    )
    return ClusterRunListOut(runs=[run], total=len(summaries))


@router.post("/trigger", status_code=202)
async def trigger_cluster_run(workspace_and_member: CurrentWorkspace):
    """Enqueue on-demand cluster run for this workspace."""
    workspace, _ = workspace_and_member
    from app.workers.cluster_worker import run_workspace_cluster
    run_workspace_cluster.delay(str(workspace.id))
    return {"status": "queued"}


# ── helpers ──────────────────────────────────────────────────────────────────


async def _top_issue_keys(cluster_id, db: AsyncSession, n: int = 5) -> list[str]:
    """Return up to n Jira issue keys for members of this cluster."""
    result = await db.execute(
        select(Document.title, Document.metadata_)
        .join(IssueClusterMember, IssueClusterMember.document_id == Document.id)
        .where(IssueClusterMember.cluster_id == cluster_id)
        .order_by(desc(IssueClusterMember.similarity_to_centroid))
        .limit(n)
    )
    keys = []
    for title, meta in result.all():
        m = meta or {}
        keys.append(m.get("jira_key") or m.get("key") or title or "—")
    return keys
