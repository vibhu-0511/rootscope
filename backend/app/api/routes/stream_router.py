"""Phase 7 — SSE streaming endpoint.

Streams LangGraph agent steps as Server-Sent Events so the frontend can show
Think → Retrieve → Generate progress in real time.

Event types:
  step   — agent node entered  {node, status}
  token  — text chunk (if provider supports token streaming)
  done   — final AgentResponse payload
  error  — error message
"""
from __future__ import annotations

import asyncio
import json
import logging
import uuid
from typing import AsyncGenerator

from fastapi import APIRouter
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from app.agent.graph import build_agent_graph as build_graph
from app.agent.state import AgentState
from app.api.deps import CurrentUser, CurrentWorkspace, DBSession

log = logging.getLogger(__name__)
router = APIRouter()


class StreamRequest(BaseModel):
    query: str
    conversation_id: uuid.UUID | None = None
    conversation_history: list[dict] = []


async def _event_stream(
    request: StreamRequest,
    workspace_id: uuid.UUID,
    workspace_keys: dict,
    db=None,
) -> AsyncGenerator[dict, None]:
    """Yield SSE events from the LangGraph astream run."""

    async def _send(event: str, data: dict) -> dict:
        return {"event": event, "data": json.dumps(data)}

    try:
        graph = build_graph(db=db, workspace_keys=workspace_keys)

        initial_state: AgentState = {
            "query": request.query,
            "workspace_id": str(workspace_id),
            "conversation_history": request.conversation_history,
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

        # Stream node-level events (astream_events is LangGraph ≥ 0.1)
        async for event in graph.astream(initial_state, stream_mode="updates"):
            for node_name, node_output in event.items():
                if node_name == "__end__":
                    continue

                node_display = {
                    "rewrite_query": "Expanding query",
                    "retrieve": "Searching knowledge base",
                    "generate": "Generating answer",
                    "validate": "Validating citations",
                }.get(node_name, node_name.replace("_", " ").title())

                yield await _send("step", {"node": node_name, "label": node_display, "status": "running"})
                await asyncio.sleep(0)  # allow flush

                # If generate/validate node, emit done event with final answer
                if node_name in ("generate", "validate") and node_output.get("final_response"):
                    yield await _send("step", {"node": node_name, "label": node_display, "status": "done"})

                    # Emit done with full payload
                    yield await _send("done", {
                        "answer": node_output.get("final_response", ""),
                        "citations": [
                            {
                                "doc_id": str(c.get("doc_id", "")),
                                "title": c.get("title", ""),
                                "source_url": c.get("source_url"),
                                "excerpt": c.get("excerpt", ""),
                            }
                            for c in node_output.get("citations", [])
                        ],
                    })
                else:
                    yield await _send("step", {"node": node_name, "label": node_display, "status": "done"})

    except asyncio.CancelledError:
        log.debug("SSE stream cancelled by client disconnect")
    except Exception as exc:
        log.exception("SSE stream error")
        yield {"event": "error", "data": json.dumps({"message": str(exc)})}


@router.post("/stream")
async def stream_query(
    request: StreamRequest,
    workspace_and_membership: CurrentWorkspace,
    user: CurrentUser,
    db: DBSession,
) -> EventSourceResponse:
    """SSE endpoint — streams agent execution steps + final answer."""
    workspace, _ = workspace_and_membership

    # Collect workspace provider keys (decrypt if needed)
    workspace_keys: dict = {}
    for attr in ("llm_api_key_encrypted", "embedding_api_key_encrypted", "reranker_api_key_encrypted"):
        val = getattr(workspace, attr, None)
        if val:
            workspace_keys[attr.replace("_encrypted", "")] = val

    return EventSourceResponse(
        _event_stream(request, workspace.id, workspace_keys, db=db),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
