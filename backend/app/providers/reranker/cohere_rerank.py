"""Cohere Rerank 3.5 — paid reranker."""

from __future__ import annotations

import cohere

from app.providers.reranker.base import RankedDoc, RerankerProvider


class CohereReranker(RerankerProvider):
    def __init__(self, api_key: str, model: str = "rerank-v3.5") -> None:
        self._client = cohere.AsyncClientV2(api_key=api_key)
        self._model = model

    @property
    def name(self) -> str:
        return "cohere"

    async def health_check(self) -> bool:
        try:
            results = await self.rerank("test", ["test document"], top_k=1)
            return len(results) == 1
        except Exception:
            return False

    async def rerank(
        self,
        query: str,
        documents: list[str],
        top_k: int = 10,
    ) -> list[RankedDoc]:
        if not documents:
            return []
        r = await self._client.rerank(
            model=self._model,
            query=query,
            documents=documents,
            top_n=min(top_k, len(documents)),
        )
        return [RankedDoc(index=res.index, score=res.relevance_score) for res in r.results]
