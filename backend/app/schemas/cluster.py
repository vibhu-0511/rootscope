"""Pydantic schemas for issue clustering (Phase 16)."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class ClusterSummary(BaseModel):
    cluster_id: int
    label: str
    size: int
    top_issues: list[str]       # Jira keys or titles
    avg_priority: str | None
    first_seen: datetime | None
    last_seen: datetime | None


class ClusterRunOut(BaseModel):
    id: str
    workspace_id: str
    ran_at: datetime
    num_clusters: int
    num_noise_points: int
    clusters: list[ClusterSummary]

    model_config = {"from_attributes": True}


class ClusterRunListOut(BaseModel):
    runs: list[ClusterRunOut]
    total: int
