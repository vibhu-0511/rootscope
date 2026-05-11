"""Reciprocal Rank Fusion — combines ranked lists from vector + keyword search.

Formula: score(d) = Σ 1 / (k + rank_i(d))   k=60 (Cormack et al. 2009)
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ScoredDoc:
    doc_id: str
    score: float = 0.0
    rank: int = 0
    payload: dict = field(default_factory=dict)  # full doc row / hit


def reciprocal_rank_fusion(
    *ranked_lists: list[str],
    k: int = 60,
    payloads: dict[str, dict] | None = None,
) -> list[ScoredDoc]:
    """Merge N ranked lists of doc_ids using RRF.

    Args:
        *ranked_lists: each is an ordered list of doc_id strings (best first)
        k: RRF constant (60 standard)
        payloads: optional {doc_id: metadata_dict} to attach to results

    Returns:
        List of ScoredDoc sorted by descending RRF score.
    """
    payloads = payloads or {}
    scores: dict[str, float] = {}
    for ranked in ranked_lists:
        for rank, doc_id in enumerate(ranked, start=1):
            scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (k + rank)

    sorted_ids = sorted(scores, key=lambda d: scores[d], reverse=True)
    return [
        ScoredDoc(
            doc_id=doc_id,
            score=scores[doc_id],
            rank=i + 1,
            payload=payloads.get(doc_id, {}),
        )
        for i, doc_id in enumerate(sorted_ids)
    ]
