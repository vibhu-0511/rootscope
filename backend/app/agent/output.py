"""Structured output schema + citation validator for the LangGraph agent."""

from __future__ import annotations

import re

from pydantic import BaseModel

from app.agent.state import Citation, RetrievedDoc


class AgentResponse(BaseModel):
    """Final structured response returned by POST /api/query."""

    answer: str
    citations: list[Citation]
    faithfulness_ok: bool
    model_used: str
    tokens_input: int = 0
    tokens_output: int = 0
    tokens_cached: int = 0
    estimated_cost_usd: float = 0.0


def extract_citations(
    response_text: str,
    retrieved_docs: list[RetrievedDoc],
) -> tuple[str, list[Citation]]:
    """Extract [n] citation markers from response and map to actual documents.

    Removes unresolvable citation markers and returns cleaned text + citations list.
    """
    citation_map: dict[int, Citation] = {}

    # Match [1], [2], … markers
    markers = sorted(set(int(m) for m in re.findall(r"\[(\d+)\]", response_text)))

    for marker in markers:
        idx = marker - 1  # 1-indexed to 0-indexed
        if 0 <= idx < len(retrieved_docs):
            doc = retrieved_docs[idx]
            citation_map[marker] = Citation(
                doc_id=doc["doc_id"],
                title=doc.get("title", ""),
                source_url=doc.get("source_url"),
                excerpt=doc["content"][:200] + "…" if len(doc["content"]) > 200 else doc["content"],
            )

    # Remove markers that couldn't be resolved
    valid_markers = set(citation_map.keys())
    cleaned = re.sub(
        r"\[(\d+)\]",
        lambda m: f"[{m.group(1)}]" if int(m.group(1)) in valid_markers else "",
        response_text,
    ).strip()

    return cleaned, list(citation_map.values())


def validate_citations(
    response_text: str,
    retrieved_docs: list[RetrievedDoc],
) -> bool:
    """Check that every citation marker in the response resolves to a real doc."""
    markers = [int(m) for m in re.findall(r"\[(\d+)\]", response_text)]
    if not markers:
        return True  # no citations = vacuously valid
    return all(1 <= m <= len(retrieved_docs) for m in markers)
