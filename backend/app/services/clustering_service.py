"""Issue clustering via HDBSCAN on Jira document embeddings (Phase 16)."""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

import structlog
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Document, IssueCluster, IssueClusterMember

log = structlog.get_logger(__name__)

_MIN_CLUSTER_SIZE = 3
_MIN_SAMPLES = 2


async def run_clustering(workspace_id: str, db: AsyncSession) -> dict[str, Any]:
    """
    Cluster Jira issue embeddings with HDBSCAN.
    Persists IssueCluster / IssueClusterMember rows, returns summary dict.
    Gracefully degrades when hdbscan not installed.
    """
    try:
        import hdbscan  # type: ignore
        import numpy as np  # noqa: PLC0415 — lazy import alongside hdbscan
    except ImportError:
        log.warning("clustering.hdbscan_missing", workspace_id=workspace_id)
        return {"num_clusters": 0, "num_noise_points": 0, "clusters": []}

    # Pull Jira docs with embeddings
    result = await db.execute(
        select(Document).where(
            Document.workspace_id == workspace_id,
            Document.source_type == "jira",
            Document.embedding.isnot(None),
        )
    )
    docs = result.scalars().all()

    if len(docs) < _MIN_CLUSTER_SIZE * 2:
        log.info("clustering.too_few_docs", workspace_id=workspace_id, count=len(docs))
        return {"num_clusters": 0, "num_noise_points": len(docs), "clusters": []}

    vectors = []
    for doc in docs:
        emb = doc.embedding
        if isinstance(emb, str):
            emb = json.loads(emb)
        vectors.append(emb)

    X = np.array(vectors, dtype=np.float32)

    clusterer = hdbscan.HDBSCAN(
        min_cluster_size=_MIN_CLUSTER_SIZE,
        min_samples=_MIN_SAMPLES,
        metric="euclidean",
        cluster_selection_method="eom",
    )
    labels = clusterer.fit_predict(X)
    probabilities = getattr(clusterer, "probabilities_", np.ones(len(labels)))

    unique_labels = sorted(set(labels))
    num_noise = int((labels == -1).sum())
    cluster_ids = [c for c in unique_labels if c != -1]

    # Delete old clusters for this workspace
    await db.execute(
        delete(IssueCluster).where(IssueCluster.workspace_id == workspace_id)
    )
    await db.flush()

    summaries = []
    for cid in cluster_ids:
        mask = labels == cid
        cluster_docs = [docs[i] for i in range(len(docs)) if mask[i]]
        cluster_probs = [float(probabilities[i]) for i in range(len(docs)) if mask[i]]
        avg_sim = float(np.mean(cluster_probs)) if cluster_probs else 0.0

        # Representative doc = highest probability member
        best_idx = int(np.argmax(cluster_probs)) if cluster_probs else 0
        rep_doc = cluster_docs[best_idx]

        top_issues = []
        for d in cluster_docs[:5]:
            meta = d.metadata_ or {}
            key = meta.get("jira_key") or meta.get("key") or d.title or str(d.id)
            top_issues.append(str(key))

        priorities = [
            (d.metadata_ or {}).get("priority")
            for d in cluster_docs
            if (d.metadata_ or {}).get("priority")
        ]

        cluster_label = await _generate_label(workspace_id, top_issues, db)

        ic = IssueCluster(
            id=uuid.uuid4(),
            workspace_id=workspace_id,
            cluster_label=cluster_label,
            representative_doc_id=rep_doc.id,
            member_count=len(cluster_docs),
            avg_similarity=avg_sim,
            last_updated=datetime.now(timezone.utc),
        )
        db.add(ic)
        await db.flush()  # get ic.id

        for doc_obj, prob in zip(cluster_docs, cluster_probs):
            db.add(
                IssueClusterMember(
                    cluster_id=ic.id,
                    document_id=doc_obj.id,
                    similarity_to_centroid=prob,
                )
            )

        summaries.append(
            {
                "cluster_id": cid,
                "label": cluster_label,
                "size": len(cluster_docs),
                "top_issues": top_issues,
                "avg_priority": _mode(priorities) if priorities else None,
                "first_seen": min(
                    (d.created_at for d in cluster_docs if d.created_at), default=None
                ),
                "last_seen": max(
                    (d.created_at for d in cluster_docs if d.created_at), default=None
                ),
            }
        )

    await db.commit()
    return {
        "num_clusters": len(cluster_ids),
        "num_noise_points": num_noise,
        "clusters": summaries,
    }


async def _generate_label(
    workspace_id: str,
    top_issues: list[str],
    db: AsyncSession,
) -> str:
    """Ask LLM for a 3-6 word cluster label; fallback to generic."""
    try:
        from sqlalchemy import select as sel
        from app.models import Workspace
        from app.core.providers import get_llm_provider

        ws = await db.scalar(sel(Workspace).where(Workspace.id == workspace_id))
        if not ws:
            return "Recurring issues"

        llm = await get_llm_provider(ws)
        issues_str = ", ".join(top_issues)
        prompt = (
            f"Jira issues in same cluster: {issues_str}. "
            "Give ONE short phrase (3-6 words) naming the recurring problem theme. "
            "No explanation, no trailing punctuation."
        )
        resp = await llm.agenerate([[{"role": "user", "content": prompt}]])
        return resp.generations[0][0].text.strip()
    except Exception:
        return f"Cluster ({len(top_issues)} issues)"


def _mode(items: list[str]) -> str:
    from collections import Counter
    return Counter(items).most_common(1)[0][0]
