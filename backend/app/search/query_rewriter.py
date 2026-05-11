"""Query rewriting: multi-query expansion + HyDE.

Multi-query: generate 3 alternative phrasings of the user query.
HyDE: generate a hypothetical answer document, then embed it.
Both improve recall for sparse queries.
"""

from __future__ import annotations

import structlog

from app.providers.llm.base import Message
from app.providers.llm.factory import get_llm_provider

log = structlog.get_logger(__name__)

_MULTI_QUERY_SYSTEM = (
    "You are a search query expert. Given a user question, generate 3 alternative "
    "search queries that would retrieve relevant documents. Be concise. "
    "Output only the 3 queries, one per line, no numbering or explanation."
)

_HYDE_SYSTEM = (
    "You are a technical expert. Given a question, write a short 2-3 sentence "
    "hypothetical document that would perfectly answer the question. "
    "Be specific and use technical terminology."
)


async def expand_query(
    query: str,
    workspace_keys: dict[str, str | None] | None = None,
) -> list[str]:
    """Generate up to 3 alternative query phrasings.

    Returns original query + alternatives (total ≤4).
    Falls back to [original] on any error.
    """
    try:
        llm = get_llm_provider(workspace_keys=workspace_keys)
        resp = await llm.complete(
            messages=[Message(role="user", content=query)],
            system=_MULTI_QUERY_SYSTEM,
            max_tokens=200,
            temperature=0.3,
        )
        alternatives = [
            line.strip()
            for line in resp.content.strip().splitlines()
            if line.strip() and line.strip() != query
        ][:3]
        return [query] + alternatives
    except Exception as exc:
        log.warning("query_rewriter.multi_query_failed", error=str(exc))
        return [query]


async def generate_hyde_document(
    query: str,
    workspace_keys: dict[str, str | None] | None = None,
) -> str | None:
    """Generate a hypothetical document for HyDE embedding.

    Returns None on failure (caller should skip HyDE and use original query).
    """
    try:
        llm = get_llm_provider(workspace_keys=workspace_keys)
        resp = await llm.complete(
            messages=[Message(role="user", content=f"Question: {query}")],
            system=_HYDE_SYSTEM,
            max_tokens=300,
            temperature=0.5,
        )
        return resp.content.strip()
    except Exception as exc:
        log.warning("query_rewriter.hyde_failed", error=str(exc))
        return None
