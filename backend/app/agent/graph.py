"""LangGraph StateGraph — RootScope debugging agent.

Graph flow:
  START → rewrite_query → retrieve → generate → validate → END
                                          ↑ retry (max 2×)    ↓ bad citations
                                          └──────────────────←┘
"""

from __future__ import annotations

import structlog
from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph

from app.agent.output import extract_citations, validate_citations
from app.agent.state import AgentState, RetrievedDoc
from app.providers.llm.base import Message
from app.providers.llm.factory import get_llm_provider

log = structlog.get_logger(__name__)

_SYSTEM_PROMPT = """\
You are RootScope, an expert AI debugging assistant for software engineering teams.
You help diagnose production issues by reasoning over Jira tickets, Confluence docs,
GitLab issues/MRs, and application logs.

Rules:
1. Answer ONLY from the provided context documents.
2. Cite every claim using [N] notation where N is the document index (1-based).
3. If the context is insufficient, say so clearly — do not hallucinate.
4. Be concise but complete. Use markdown formatting.
5. Structure your response: root cause → evidence → fix recommendation (when applicable).
"""

_GENERATE_TEMPLATE = """\
User query: {query}

Context documents:
{context}

Conversation history (if any):
{history}

Answer the query using ONLY the context documents above. Cite sources as [1], [2], etc.
"""


async def _rewrite_query_node(state: AgentState) -> dict:
    from app.search.query_rewriter import expand_query

    queries = await expand_query(state["query"])
    return {"rewritten_queries": queries}


async def _retrieve_node(state: AgentState, db=None, workspace_keys=None) -> dict:
    from app.search.pipeline import hybrid_search_pipeline

    ws_keys = workspace_keys or {}
    query = state["query"]

    results = await hybrid_search_pipeline(
        workspace_id=state["workspace_id"],
        query=query,
        top_k=8,
        workspace_keys=ws_keys,
        db=db,
    )

    retrieved: list[RetrievedDoc] = [
        RetrievedDoc(
            doc_id=r["doc_id"],
            content=r["content"],
            title=r.get("title", ""),
            source_url=r.get("source_url"),
            score=r.get("score", 0.0),
            source_type=r.get("source_type", ""),
        )
        for r in results
    ]
    return {"retrieved_docs": retrieved, "reranked_docs": retrieved}


async def _generate_node(state: AgentState, workspace_keys=None) -> dict:
    ws_keys = workspace_keys or {}
    llm = get_llm_provider(workspace_keys=ws_keys)
    docs = state.get("reranked_docs") or state.get("retrieved_docs", [])

    context_parts = []
    for i, doc in enumerate(docs, start=1):
        prefix = f"[{i}] {doc['title'] or 'Document'} ({doc.get('source_type', '')})"
        context_parts.append(f"{prefix}\n{doc['content'][:1500]}")
    context = "\n\n---\n\n".join(context_parts) if context_parts else "No documents retrieved."

    history_parts = []
    for msg in state.get("conversation_history", [])[-6:]:  # last 3 turns
        history_parts.append(f"{msg['role'].capitalize()}: {msg['content'][:400]}")
    history = "\n".join(history_parts) if history_parts else "None."

    user_content = _GENERATE_TEMPLATE.format(
        query=state["query"],
        context=context,
        history=history,
    )

    messages = [
        Message(role="system", content=_SYSTEM_PROMPT),
        Message(role="user", content=user_content),
    ]

    try:
        resp = await llm.complete(
            messages=messages,
            max_tokens=1500,
            temperature=0.1,
        )
        draft = resp.content
        model_used = resp.model
        ti, to, tc = resp.tokens_input, resp.tokens_output, resp.tokens_cached
        cost = resp.estimated_cost_usd
    except Exception as exc:
        log.error("agent.generate_failed", error=str(exc))
        draft = "I was unable to generate a response due to an internal error."
        model_used, ti, to, tc, cost = "unknown", 0, 0, 0, 0.0

    return {
        "draft_response": draft,
        "tool_calls_log": [{"node": "generate", "model": model_used, "tokens_out": to}],
        "_model_used": model_used,
        "_ti": ti, "_to": to, "_tc": tc, "_cost": cost,
    }


def _validate_node(state: AgentState) -> dict:
    draft = state.get("draft_response", "")
    docs = state.get("reranked_docs") or state.get("retrieved_docs", [])
    ok = validate_citations(draft, docs)

    cleaned, citations = extract_citations(draft, docs)
    return {
        "faithfulness_ok": ok,
        "citations": citations,
        "final_response": cleaned,
        "retry_count": state.get("retry_count", 0) + (0 if ok else 1),
    }


def _should_retry(state: AgentState) -> str:
    if not state.get("faithfulness_ok", True) and state.get("retry_count", 0) < 2:
        return "generate"
    return END


def build_agent_graph(
    db=None,
    workspace_keys: dict[str, str | None] | None = None,
) -> StateGraph:
    """Build and compile the LangGraph StateGraph."""
    ws_keys = workspace_keys or {}

    # Bind DB + workspace_keys into node functions via closures
    async def retrieve(state: AgentState) -> dict:
        return await _retrieve_node(state, db=db, workspace_keys=ws_keys)

    async def generate(state: AgentState) -> dict:
        return await _generate_node(state, workspace_keys=ws_keys)

    graph = StateGraph(AgentState)
    graph.add_node("rewrite_query", _rewrite_query_node)
    graph.add_node("retrieve", retrieve)
    graph.add_node("generate", generate)
    graph.add_node("validate", _validate_node)

    graph.add_edge(START, "rewrite_query")
    graph.add_edge("rewrite_query", "retrieve")
    graph.add_edge("retrieve", "generate")
    graph.add_edge("generate", "validate")
    graph.add_conditional_edges("validate", _should_retry, {"generate": "generate", END: END})

    return graph.compile()
