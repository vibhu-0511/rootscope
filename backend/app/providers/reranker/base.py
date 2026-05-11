"""Reranker provider abstract base class."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class RankedDoc:
    index: int          # index into original candidate list
    score: float        # reranker relevance score (higher = more relevant)


class RerankerProvider(ABC):
    @property
    @abstractmethod
    def name(self) -> str: ...

    @abstractmethod
    async def health_check(self) -> bool: ...

    @abstractmethod
    async def rerank(
        self,
        query: str,
        documents: list[str],
        top_k: int = 10,
    ) -> list[RankedDoc]: ...
