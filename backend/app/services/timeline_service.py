"""Phase 14 — Incident timeline aggregation.

Builds a chronological timeline of events related to an incident from:
  - Jira issues (creation, status changes, comments)
  - GitLab commits, MRs, pipeline runs
  - Confluence pages (creation/update)
  - Docker log entries (ERROR/FATAL events)

Returns list[TimelineEvent] sorted by timestamp.
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

log = logging.getLogger(__name__)

EVENT_ICONS = {
    "jira_issue": "🎫",
    "jira_comment": "💬",
    "gitlab_commit": "📦",
    "gitlab_mr": "🔀",
    "gitlab_pipeline": "⚙️",
    "confluence_page": "📄",
    "log_error": "🔴",
    "log_warn": "🟡",
}


@dataclass
class TimelineEvent:
    timestamp: datetime
    event_type: str          # jira_issue | gitlab_commit | log_error | …
    title: str
    description: str
    source_url: str | None = None
    actor: str | None = None
    severity: str = "info"   # info | warn | error | critical
    metadata: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "timestamp": self.timestamp.isoformat(),
            "event_type": self.event_type,
            "icon": EVENT_ICONS.get(self.event_type, "•"),
            "title": self.title,
            "description": self.description[:300],
            "source_url": self.source_url,
            "actor": self.actor,
            "severity": self.severity,
        }


async def build_incident_timeline(
    workspace_id: str,
    ticket_id: str,
    *,
    db: Any = None,
    limit_per_source: int = 10,
) -> list[TimelineEvent]:
    """Aggregate events from all sources related to ticket_id."""
    events: list[TimelineEvent] = []

    # ── Jira docs ─────────────────────────────────────────────────────────────
    try:
        events.extend(await _jira_events(workspace_id, ticket_id, db, limit_per_source))
    except Exception as exc:
        log.debug("Timeline: Jira fetch failed: %s", exc)

    # ── GitLab docs ───────────────────────────────────────────────────────────
    try:
        events.extend(await _gitlab_events(workspace_id, ticket_id, db, limit_per_source))
    except Exception as exc:
        log.debug("Timeline: GitLab fetch failed: %s", exc)

    # ── Confluence docs ───────────────────────────────────────────────────────
    try:
        events.extend(await _confluence_events(workspace_id, ticket_id, db, limit_per_source))
    except Exception as exc:
        log.debug("Timeline: Confluence fetch failed: %s", exc)

    # ── Log entries ───────────────────────────────────────────────────────────
    try:
        events.extend(await _log_events(workspace_id, ticket_id, db, limit_per_source))
    except Exception as exc:
        log.debug("Timeline: log events failed: %s", exc)

    events.sort(key=lambda e: e.timestamp)
    return events


# ─── Source-specific collectors ──────────────────────────────────────────────

async def _jira_events(
    workspace_id: str, ticket_id: str, db: Any, limit: int
) -> list[TimelineEvent]:
    if db is None:
        return []
    from sqlalchemy import select
    from app.models.document import Document

    rows = await db.scalars(
        select(Document)
        .where(
            Document.workspace_id == workspace_id,
            Document.source_type == "jira",
            Document.title.ilike(f"%{ticket_id}%"),
        )
        .limit(limit)
    )
    events = []
    for doc in rows.all():
        meta = doc.metadata_ or {}
        ts_str = meta.get("created") or meta.get("updated") or doc.ingested_at.isoformat()
        try:
            ts = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
        except Exception:
            ts = datetime.now(timezone.utc)

        events.append(TimelineEvent(
            timestamp=ts,
            event_type="jira_issue",
            title=doc.title or ticket_id,
            description=doc.content[:200],
            source_url=doc.source_url,
            actor=meta.get("reporter") or meta.get("assignee"),
            severity="error" if "BLOCKER" in str(meta.get("priority", "")).upper() else "info",
        ))
    return events


async def _gitlab_events(
    workspace_id: str, ticket_id: str, db: Any, limit: int
) -> list[TimelineEvent]:
    if db is None:
        return []
    from sqlalchemy import select
    from app.models.document import Document

    rows = await db.scalars(
        select(Document)
        .where(
            Document.workspace_id == workspace_id,
            Document.source_type == "gitlab",
            Document.content.ilike(f"%{ticket_id}%"),
        )
        .limit(limit)
    )
    events = []
    for doc in rows.all():
        meta = doc.metadata_ or {}
        ts_str = meta.get("created_at") or meta.get("merged_at") or doc.ingested_at.isoformat()
        try:
            ts = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
        except Exception:
            ts = datetime.now(timezone.utc)

        kind = meta.get("type", "commit")
        event_type = "gitlab_mr" if "merge" in kind else "gitlab_commit"
        events.append(TimelineEvent(
            timestamp=ts,
            event_type=event_type,
            title=doc.title or f"GitLab {kind}",
            description=doc.content[:200],
            source_url=doc.source_url,
            actor=meta.get("author") or meta.get("author_name"),
        ))
    return events


async def _confluence_events(
    workspace_id: str, ticket_id: str, db: Any, limit: int
) -> list[TimelineEvent]:
    if db is None:
        return []
    from sqlalchemy import select
    from app.models.document import Document

    rows = await db.scalars(
        select(Document)
        .where(
            Document.workspace_id == workspace_id,
            Document.source_type == "confluence",
            Document.content.ilike(f"%{ticket_id}%"),
        )
        .limit(limit)
    )
    events = []
    for doc in rows.all():
        meta = doc.metadata_ or {}
        ts_str = meta.get("lastModified") or doc.ingested_at.isoformat()
        try:
            ts = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
        except Exception:
            ts = datetime.now(timezone.utc)

        events.append(TimelineEvent(
            timestamp=ts,
            event_type="confluence_page",
            title=doc.title or "Confluence page",
            description=doc.content[:200],
            source_url=doc.source_url,
            actor=meta.get("author"),
        ))
    return events


async def _log_events(
    workspace_id: str, ticket_id: str, db: Any, limit: int
) -> list[TimelineEvent]:
    """Pull ERROR log entries whose message mentions ticket_id."""
    if db is None:
        return []
    from sqlalchemy import select
    from app.models.log_stream import LogEntry

    rows = await db.scalars(
        select(LogEntry)
        .where(
            LogEntry.workspace_id == workspace_id,
            LogEntry.level.in_(["ERROR", "FATAL", "CRITICAL"]),
            LogEntry.message.ilike(f"%{ticket_id}%"),
        )
        .order_by(LogEntry.timestamp.desc())
        .limit(limit)
    )
    events = []
    for entry in rows.all():
        events.append(TimelineEvent(
            timestamp=entry.timestamp.replace(tzinfo=timezone.utc)
            if entry.timestamp.tzinfo is None
            else entry.timestamp,
            event_type="log_error",
            title=f"[{entry.level}] {entry.error_type or 'Error'}",
            description=entry.message[:300],
            severity="critical" if entry.level in ("FATAL", "CRITICAL") else "error",
        ))
    return events


def format_timeline_text(events: list[TimelineEvent]) -> str:
    """Format timeline as plain text for LLM context."""
    if not events:
        return "No timeline events found."
    lines = [f"Incident Timeline ({len(events)} events):"]
    for e in events:
        ts = e.timestamp.strftime("%Y-%m-%d %H:%M UTC")
        icon = EVENT_ICONS.get(e.event_type, "•")
        actor_str = f" [{e.actor}]" if e.actor else ""
        lines.append(f"\n{icon} {ts}{actor_str}")
        lines.append(f"   {e.title}")
        if e.description:
            lines.append(f"   {e.description[:150]}")
    return "\n".join(lines)
