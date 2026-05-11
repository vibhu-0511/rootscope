"""POST /api/query — run the LangGraph agent and return structured answer."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

import structlog
from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.agent.output import AgentResponse
from app.agent.state import Citation
from app.api.deps import CurrentUser, CurrentWorkspace, DBSession

log = structlog.get_logger(__name__)
router = APIRouter()


class QueryRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    conversation_history: list[dict[str, str]] = Field(default_factory=list)
    conversation_id: uuid.UUID | None = None


@router.post("", response_model=AgentResponse)
async def run_query(
    payload: QueryRequest,
    workspace_and_membership: CurrentWorkspace,
    user: CurrentUser,
    db: DBSession,
) -> AgentResponse:
    workspace, _ = workspace_and_membership
    workspace_id = str(workspace.id)

    # Resolve workspace-level provider keys (Phase 2 stores them encrypted)
    ws_keys: dict[str, str | None] = {}

    from app.agent.graph import build_agent_graph

    graph = build_agent_graph(db=db, workspace_keys=ws_keys)

    start_state = {
        "query": payload.query,
        "workspace_id": workspace_id,
        "conversation_history": payload.conversation_history,
        "rewritten_queries": [],
        "retrieved_docs": [],
        "reranked_docs": [],
        "draft_response": "",
        "citations": [],
        "final_response": "",
        "faithfulness_ok": True,
        "retry_count": 0,
        "tool_calls_log": [],
    }

    t_start = datetime.now(timezone.utc)

    try:
        final_state = await graph.ainvoke(start_state)
    except Exception as exc:
        log.error("query.agent_failed", workspace=workspace_id, error=str(exc))
        return AgentResponse(
            answer="I encountered an error while processing your query. Please try again.",
            citations=[],
            faithfulness_ok=False,
            model_used="unknown",
        )

    latency_ms = int((datetime.now(timezone.utc) - t_start).total_seconds() * 1000)

    # Log trace asynchronously (non-blocking, own session)
    _log_trace_bg(
        workspace_id=workspace_id,
        user_id=str(user.id),
        query=payload.query,
        response=final_state.get("final_response", ""),
        latency_ms=latency_ms,
        tool_calls_log=final_state.get("tool_calls_log", []),
    )

    log.info("query.done", workspace=workspace_id, latency_ms=latency_ms)

    # Extract LLM cost metadata from tool_calls_log
    gen_log = next(
        (t for t in reversed(final_state.get("tool_calls_log", [])) if t.get("node") == "generate"),
        {},
    )

    return AgentResponse(
        answer=final_state.get("final_response", ""),
        citations=final_state.get("citations", []),
        faithfulness_ok=final_state.get("faithfulness_ok", True),
        model_used=gen_log.get("model", "unknown"),
        tokens_output=gen_log.get("tokens_out", 0),
    )


def _log_trace_bg(*, workspace_id, user_id, query, response, latency_ms, tool_calls_log):
    """Fire-and-forget trace logging using its own DB session.

    Uses a fresh SessionLocal (not the request session) to avoid
    IllegalStateChangeError when FastAPI closes the request session.
    """
    import asyncio

    async def _log():
        try:
            from app.models.query_trace import QueryTrace
            from app.db.postgres import SessionLocal
            import uuid as _uuid

            async with SessionLocal() as new_db:
                trace = QueryTrace(
                    workspace_id=_uuid.UUID(workspace_id),
                    user_id=_uuid.UUID(user_id),
                    query_text=query,
                    final_response=response,
                    total_latency_ms=latency_ms,
                    steps=tool_calls_log,
                )
                new_db.add(trace)
                await new_db.commit()
        except Exception as exc:
            log.warning("trace_log.failed", error=str(exc))

    asyncio.create_task(_log())
