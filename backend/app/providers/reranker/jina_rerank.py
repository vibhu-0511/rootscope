"""Jina Reranker v2 — paid reranker."""

from __future__ import annotations

import httpx

from app.providers.reranker.base import RankedDoc, RerankerProvider

_API_URL = "https://api.jina.ai/v1/rerank"


class JinaReranker(RerankerProvider):
    def __init__(self, api_key: str, model: str = "jina-reranker-v2-base-multilingual") -> None:
        self._api_key = api_key
        self._model = model

    @property
    def name(self) -> str:
        return "jina"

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
        payload = {
            "model": self._model,
            "query": query,
            "documents": documents,
            "top_n": min(top_k, len(documents)),
        }
        headers = {"Authorization": f"Bearer {self._api_key}"}
        async with httpx.AsyncClient(timeout=30) as client:
            r = await client.post(_API_URL, json=payload, headers=headers)
            r.raise_for_status()
            data = r.json()
        return [
            RankedDoc(index=res["index"], score=res["relevance_score"])
            for res in data["results"]
        ]
