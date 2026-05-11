"""LangGraph agent state definition."""

from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict


class RetrievedDoc(TypedDict):
    doc_id: str
    content: str
    title: str
    source_url: str | None
    score: float
    source_type: str


class Citation(TypedDict):
    doc_id: str
    title: str
    source_url: str | None
    excerpt: str


class AgentState(TypedDict):
    # Input
    query: str
    workspace_id: str
    conversation_history: list[dict[str, str]]  # [{role, content}, …]

    # Retrieval
    rewritten_queries: list[str]               # multi-query expansions
    retrieved_docs: list[RetrievedDoc]
    reranked_docs: list[RetrievedDoc]

    # Generation
    draft_response: str
    citations: list[Citation]
    final_response: str

    # Control
    faithfulness_ok: bool
    retry_count: int
    tool_calls_log: Annotated[list[dict[str, Any]], operator.add]  # append-only log
