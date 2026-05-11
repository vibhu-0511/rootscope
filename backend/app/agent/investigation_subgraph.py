"""LangGraph subgraph: structured investigation step execution (Phase 19).

Each investigation_step is a sub-query run through the main retrieval pipeline.
Results accumulate into a final structured report.

Usage:
    from app.agent.investigation_subgraph import run_investigation
    report = await run_investigation(steps, parameters, workspace_id, db)
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, TypedDict

import structlog
from langgraph.graph import END, StateGraph

log = structlog.get_logger(__name__)

_PARAM_RE = re.compile(r"\{\{(\w+)\}\}")


# ─── State ────────────────────────────────────────────────────────────────────

class InvestigationState(TypedDict):
    steps: list[str]
    parameters: dict[str, str]
    workspace_id: str
    current_step_idx: int
    step_results: list[dict[str, Any]]   # {step, query, answer, citations}
    done: bool


# ─── Nodes ────────────────────────────────────────────────────────────────────

async def execute_step(state: InvestigationState) -> InvestigationState:
    """Run one investigation step through the retrieval agent."""
    idx = state["current_step_idx"]
    step_template = state["steps"][idx]
    query = _substitute(step_template, state["parameters"])

    log.info(
        "investigation.step",
        idx=idx,
        total=len(state["steps"]),
        query=query[:80],
    )

    try:
        from app.db.postgres import SessionLocal
        from app.agent.graph import build_agent_graph as build_graph
        from app.agent.state import AgentState

        async with SessionLocal() as db:
            graph = build_graph(state["workspace_id"], {})
            agent_state: AgentState = {
                "query": query,
                "rewritten_queries": [],
                "retrieved_docs": [],
                "answer": "",
                "citations": [],
                "retry_count": 0,
                "conversation_history": [],
                "workspace_id": state["workspace_id"],
            }
            result = await graph.ainvoke(agent_state)

        step_result = {
            "step": step_template,
            "query": query,
            "answer": result.get("answer", "No answer found."),
            "citations": result.get("citations", []),
        }
    except Exception as exc:
        log.warning("investigation.step_failed", idx=idx, error=str(exc))
        step_result = {
            "step": step_template,
            "query": query,
            "answer": f"Error: {exc}",
            "citations": [],
        }

    return {
        **state,
        "step_results": state["step_results"] + [step_result],
        "current_step_idx": idx + 1,
    }


def check_done(state: InvestigationState) -> str:
    if state["current_step_idx"] >= len(state["steps"]):
        return "done"
    return "continue"


# ─── Graph builder ────────────────────────────────────────────────────────────

def _build_investigation_graph() -> Any:
    g = StateGraph(InvestigationState)
    g.add_node("execute_step", execute_step)
    g.set_entry_point("execute_step")
    g.add_conditional_edges(
        "execute_step",
        check_done,
        {"continue": "execute_step", "done": END},
    )
    return g.compile()


_graph = None


def _get_graph():
    global _graph
    if _graph is None:
        _graph = _build_investigation_graph()
    return _graph


# ─── Public API ───────────────────────────────────────────────────────────────

@dataclass
class InvestigationReport:
    steps: list[dict[str, Any]] = field(default_factory=list)

    def to_markdown(self) -> str:
        """Render investigation steps as a markdown report."""
        parts = ["# Investigation Report\n"]
        for i, s in enumerate(self.steps, 1):
            parts.append(f"## Step {i}: {s['step']}\n")
            parts.append(s["answer"])
            if s.get("citations"):
                parts.append("\n**Sources:**")
                for c in s["citations"][:3]:
                    title = c.get("title", "Source")
                    url = c.get("url", "")
                    parts.append(f"- [{title}]({url})" if url else f"- {title}")
            parts.append("")
        return "\n".join(parts)

    def to_dict(self) -> dict[str, Any]:
        return {"steps": self.steps, "report": self.to_markdown()}


async def run_investigation(
    steps: list[str],
    parameters: dict[str, str],
    workspace_id: str,
) -> InvestigationReport:
    """
    Execute all investigation steps sequentially via LangGraph subgraph.
    Returns an InvestigationReport with per-step answers and a markdown summary.
    """
    if not steps:
        return InvestigationReport()

    graph = _get_graph()
    initial: InvestigationState = {
        "steps": steps,
        "parameters": parameters,
        "workspace_id": workspace_id,
        "current_step_idx": 0,
        "step_results": [],
        "done": False,
    }

    final = await graph.ainvoke(initial)
    return InvestigationReport(steps=final["step_results"])


# ─── Helpers ─────────────────────────────────────────────────────────────────

def _substitute(template: str, params: dict[str, str]) -> str:
    return _PARAM_RE.sub(lambda m: params.get(m.group(1), m.group(0)), template)
