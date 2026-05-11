"""Phase 12 — Docker log ingestion Celery worker.

Tails logs from a configured container, parses each line, embeds errors,
and stores in `log_entries`.  Stops when the LogStream is marked inactive.

Parse strategy:
  1. Try JSON log (Docker json-file driver)
  2. Fall back to regex for common formats: ISO timestamp + level + message
  3. Detect stack traces (Python/Java/JS/Go patterns)
  4. Detect error_type from exception class / panic patterns
"""
from __future__ import annotations

import asyncio
import logging
import re
import uuid
from datetime import datetime, timezone

from app.celery_app import celery_app

log = logging.getLogger(__name__)

# Patterns for level detection in plain-text logs
_LEVEL_RE = re.compile(
    r"\b(ERROR|FATAL|CRITICAL|WARN(?:ING)?|INFO|DEBUG)\b", re.IGNORECASE
)
# ISO-8601 timestamp prefix
_TS_RE = re.compile(
    r"^(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?)\s*"
)
# Exception / error type  e.g. "ValueError:", "java.lang.NullPointerException", "panic:"
_ERR_TYPE_RE = re.compile(
    r"(?:^|\s)([\w.]+(?:Error|Exception|Panic|Fatal|panic))\b", re.IGNORECASE
)
# Stack trace lines
_STACK_RE = re.compile(
    r"^\s+(?:at\s+|File\s+\"|goroutine\s+\d+\s+\[)"
)
# Max log lines to buffer before DB flush
BATCH_SIZE = 50
# How many seconds to tail (refreshed each loop if still active)
TAIL_SECONDS = 30


def _parse_line(raw: str) -> dict:
    """Parse a single log line into structured fields."""
    import json as _json

    raw = raw.strip()
    ts: datetime | None = None
    level: str | None = None
    message = raw

    # Try JSON
    try:
        obj = _json.loads(raw)
        message = obj.get("log") or obj.get("message") or obj.get("msg") or raw
        level = obj.get("level") or obj.get("severity")
        ts_str = obj.get("time") or obj.get("timestamp") or obj.get("ts")
        if ts_str:
            ts = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
    except Exception:
        # Plain text
        ts_m = _TS_RE.match(raw)
        if ts_m:
            try:
                ts = datetime.fromisoformat(ts_m.group(1).replace("Z", "+00:00"))
            except ValueError:
                pass
            message = raw[ts_m.end():]

        lv_m = _LEVEL_RE.search(message[:50])
        if lv_m:
            level = lv_m.group(1).upper()
            if level == "WARNING":
                level = "WARN"

    if ts is None:
        ts = datetime.now(timezone.utc)

    # Error type
    error_type: str | None = None
    et_m = _ERR_TYPE_RE.search(message)
    if et_m:
        error_type = et_m.group(1)

    return {
        "timestamp": ts,
        "level": level,
        "message": message[:4000],
        "raw_log": raw[:4000],
        "error_type": error_type,
    }


def _collect_stack_trace(lines: list[str], start: int) -> tuple[str | None, int]:
    """Collect stack-trace continuation lines after an error line."""
    trace_lines = []
    i = start
    while i < len(lines) and _STACK_RE.match(lines[i]):
        trace_lines.append(lines[i].strip())
        i += 1
    return ("\n".join(trace_lines) if trace_lines else None), i


async def _run_ingestion(log_stream_id: str) -> None:
    from app.db.postgres import AsyncSessionLocal
    from app.models.log_stream import LogEntry, LogStream
    from app.providers.embedding.factory import EmbeddingProviderFactory
    from sqlalchemy import select

    try:
        import docker  # type: ignore[import-untyped]
    except ImportError:
        log.error("docker-py not installed; run: pip install docker")
        return

    async with AsyncSessionLocal() as db:
        ls = await db.scalar(
            select(LogStream).where(LogStream.id == uuid.UUID(log_stream_id))
        )
        if ls is None or not ls.is_active:
            return

        container_name = ls.container_name
        if not container_name:
            log.warning("log_stream %s has no container_name set", log_stream_id)
            return

        try:
            client = docker.DockerClient(base_url=ls.docker_host)
            container = client.containers.get(container_name)
        except Exception as exc:
            log.error("Docker connect failed for log_stream %s: %s", log_stream_id, exc)
            return

        # Tail last TAIL_SECONDS worth of logs
        raw_bytes = container.logs(
            tail=500,
            timestamps=True,
            since=int(datetime.now(timezone.utc).timestamp()) - TAIL_SECONDS,
        )
        raw_text: str = raw_bytes.decode(errors="replace") if isinstance(raw_bytes, bytes) else raw_bytes
        raw_lines = [l for l in raw_text.splitlines() if l.strip()]

        # Filter by configured log levels and keywords
        allowed_levels = {lv.upper() for lv in (ls.log_levels or ["ERROR", "WARN"])}
        keyword_filters = [kw.lower() for kw in (ls.keyword_filters or [])]

        entries_to_store: list[dict] = []
        i = 0
        while i < len(raw_lines):
            parsed = _parse_line(raw_lines[i])

            # Level filter
            if parsed["level"] and allowed_levels and parsed["level"] not in allowed_levels:
                i += 1
                continue

            # Keyword filter (if any filters set, at least one must match)
            if keyword_filters:
                msg_lower = parsed["message"].lower()
                if not any(kw in msg_lower for kw in keyword_filters):
                    i += 1
                    continue

            # Collect stack trace
            stack, i = _collect_stack_trace(raw_lines, i + 1)
            parsed["stack_trace"] = stack

            entries_to_store.append(parsed)

        if not entries_to_store:
            return

        # Embed error messages in batch (only ERROR lines worth embedding)
        error_texts = [
            e["message"] for e in entries_to_store if e.get("level") in ("ERROR", "FATAL", "CRITICAL")
        ]
        embeddings: list[list[float]] = []
        if error_texts:
            try:
                provider = EmbeddingProviderFactory.get(
                    workspace_id=str(ls.workspace_id),
                )
                embeddings = await provider.embed(error_texts)
            except Exception as exc:
                log.warning("Embedding failed for log entries: %s", exc)
                embeddings = [None] * len(error_texts)  # type: ignore[list-item]

        embed_idx = 0
        for entry in entries_to_store:
            emb = None
            if entry.get("level") in ("ERROR", "FATAL", "CRITICAL") and embeddings:
                emb = embeddings[embed_idx] if embed_idx < len(embeddings) else None
                embed_idx += 1

            db.add(
                LogEntry(
                    workspace_id=ls.workspace_id,
                    log_stream_id=ls.id,
                    timestamp=entry["timestamp"],
                    level=entry["level"],
                    message=entry["message"],
                    raw_log=entry["raw_log"],
                    embedding=emb,
                    error_type=entry["error_type"],
                    stack_trace=entry["stack_trace"],
                )
            )

        ls.last_ingested_at = datetime.now(timezone.utc)
        ls.error_count = (ls.error_count or 0) + sum(
            1 for e in entries_to_store if e.get("level") in ("ERROR", "FATAL", "CRITICAL")
        )
        await db.commit()
        log.info(
            "log_stream %s: ingested %d entries (%d errors)",
            log_stream_id,
            len(entries_to_store),
            embed_idx,
        )


@celery_app.task(name="app.workers.docker_log_worker.run_docker_log_ingestion", bind=True, max_retries=3)
def run_docker_log_ingestion(self, log_stream_id: str) -> None:
    """Celery task: tail Docker container logs and ingest into log_entries."""
    try:
        asyncio.run(_run_ingestion(log_stream_id))
    except Exception as exc:
        log.exception("docker_log_ingestion failed for %s", log_stream_id)
        raise self.retry(exc=exc, countdown=60)
