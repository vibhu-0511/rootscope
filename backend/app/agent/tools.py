"""LangGraph tool definitions — all tools callable by the agent."""

from __future__ import annotations

from typing import Any

import structlog
from langchain_core.tools import tool

log = structlog.get_logger(__name__)

# Tools receive workspace_id injected at graph-build time via closure.
# This avoids passing workspace context through every tool call.


def make_tools(
    workspace_id: str,
    workspace_keys: dict[str, str | None] | None = None,
) -> list[Any]:
    """Build and return the tool list for a specific workspace context."""
    ws_keys = workspace_keys or {}

    @tool
    async def hybrid_search(query: str, top_k: int = 8) -> list[dict]:
        """Search knowledge base using hybrid dense+sparse retrieval with reranking.

        Args:
            query: the search query
            top_k: number of results to return (default 8)
        """
        from app.search.pipeline import hybrid_search_pipeline

        results = await hybrid_search_pipeline(
            workspace_id=workspace_id,
            query=query,
            top_k=top_k,
            workspace_keys=ws_keys,
        )
        log.debug("tool.hybrid_search", query=query[:60], hits=len(results))
        return results

    @tool
    async def keyword_search(query: str, source_type: str | None = None, top_k: int = 8) -> list[dict]:
        """Search knowledge base with BM25 keyword matching.

        Args:
            query: keyword query
            source_type: optional filter — 'jira', 'confluence', or 'gitlab'
            top_k: number of results
        """
        from app.search.sparse_search import bm25_search

        source_types = [source_type] if source_type else None
        results = await bm25_search(
            workspace_id=workspace_id,
            query=query,
            top_k=top_k,
            source_types=source_types,
        )
        log.debug("tool.keyword_search", query=query[:60], hits=len(results))
        return results

    @tool
    async def get_code_context(file_path: str, line_number: int | None = None) -> str:
        """Retrieve source code with tree-sitter expansion from GitLab.

        Fetches the file from the workspace's GitLab data source, expands to the
        enclosing function/class around the target line using tree-sitter, and
        returns the annotated snippet with line numbers.

        Args:
            file_path: repository file path (e.g. 'src/auth/handler.py')
            line_number: specific line to focus on; expands to enclosing function
        """
        from app.services.code_context_service import get_code_context as _get
        from app.db.postgres import AsyncSessionLocal

        async with AsyncSessionLocal() as db:
            result = await _get(
                workspace_id=workspace_id,
                file_path=file_path,
                line_number=line_number,
                db=db,
            )

        snippet = result.get("snippet", "")
        if not snippet or result.get("source") == "fallback":
            # Fallback: BM25 search over indexed GitLab docs
            from app.search.sparse_search import bm25_search
            query = f"code {file_path}" + (f" line {line_number}" if line_number else "")
            hits = await bm25_search(workspace_id=workspace_id, query=query, top_k=3, source_types=["gitlab"])
            if not hits:
                return f"No code context found for {file_path}"
            return "\n\n".join(h["content"][:800] for h in hits)

        return (
            f"```{result['language']}\n"
            f"# {file_path}  (lines {result['start_line']}–{result['end_line']})\n"
            f"{snippet}\n"
            f"```"
        )

    @tool
    async def build_timeline(jira_ticket_id: str) -> str:
        """Build a chronological incident timeline aggregated from all sources.

        Fetches events from Jira, GitLab, Confluence, and Docker logs that
        mention the ticket ID, merges them, sorts chronologically, and returns
        a formatted text timeline with timestamps and actors.

        Args:
            jira_ticket_id: Jira issue key (e.g. 'PROJ-123')
        """
        from app.services.timeline_service import build_incident_timeline, format_timeline_text
        from app.db.postgres import AsyncSessionLocal

        async with AsyncSessionLocal() as db:
            events = await build_incident_timeline(
                workspace_id=workspace_id,
                ticket_id=jira_ticket_id,
                db=db,
            )

        if not events:
            return f"No timeline events found for {jira_ticket_id}."

        return format_timeline_text(events)

    @tool
    async def search_logs(
        query: str,
        log_stream_name: str | None = None,
        level: str | None = None,
        top_k: int = 10,
    ) -> list[dict]:
        """Search Docker container log entries using vector similarity.

        Args:
            query: error message or keyword to search for
            log_stream_name: optional container/stream name filter
            level: optional log level filter — 'ERROR', 'WARN', 'INFO'
            top_k: number of results
        """
        from sqlalchemy import select, text as sa_text
        from app.db.postgres import AsyncSessionLocal
        from app.models.log_stream import LogEntry, LogStream
        from app.providers.embedding.factory import EmbeddingProviderFactory

        try:
            provider = EmbeddingProviderFactory.get(workspace_id=workspace_id)
            q_emb = (await provider.embed([query]))[0]
        except Exception:
            # Fallback: keyword search on message column
            async with AsyncSessionLocal() as db:
                q = (
                    select(LogEntry)
                    .join(LogStream, LogStream.id == LogEntry.log_stream_id)
                    .where(
                        LogEntry.workspace_id == workspace_id,
                        LogEntry.message.ilike(f"%{query}%"),
                    )
                    .order_by(LogEntry.timestamp.desc())
                    .limit(top_k)
                )
                rows = await db.scalars(q)
                return [
                    {
                        "timestamp": str(e.timestamp),
                        "level": e.level,
                        "message": e.message,
                        "error_type": e.error_type,
                        "stack_trace": e.stack_trace,
                    }
                    for e in rows.all()
                ]

        async with AsyncSessionLocal() as db:
            # Vector KNN via pgvector
            raw_sql = sa_text("""
                SELECT le.id, le.timestamp, le.level, le.message, le.error_type,
                       le.stack_trace, le.log_stream_id,
                       1 - (le.embedding <=> CAST(:vec AS vector)) AS similarity
                FROM log_entries le
                JOIN log_streams ls ON ls.id = le.log_stream_id
                WHERE le.workspace_id = CAST(:wid AS uuid)
                  AND le.embedding IS NOT NULL
                  {level_filter}
                  {stream_filter}
                ORDER BY le.embedding <=> CAST(:vec AS vector)
                LIMIT :k
            """.format(
                level_filter="AND le.level = :level" if level else "",
                stream_filter="AND ls.name = :stream_name" if log_stream_name else "",
            ))
            params: dict = {
                "vec": f"[{','.join(str(x) for x in q_emb)}]",
                "wid": workspace_id,
                "k": top_k,
            }
            if level:
                params["level"] = level.upper()
            if log_stream_name:
                params["stream_name"] = log_stream_name

            result = await db.execute(raw_sql, params)
            rows = result.fetchall()
            return [
                {
                    "timestamp": str(r.timestamp),
                    "level": r.level,
                    "message": r.message,
                    "error_type": r.error_type,
                    "stack_trace": r.stack_trace,
                    "similarity": round(float(r.similarity), 4),
                }
                for r in rows
            ]

    return [hybrid_search, keyword_search, get_code_context, build_timeline, search_logs]
