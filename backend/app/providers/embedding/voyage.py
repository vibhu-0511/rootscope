"""Voyage AI embedding provider — voyage-3-large (1024-dim)."""

from __future__ import annotations

import httpx

from app.providers.embedding.base import EmbeddingProvider, EmbeddingResult

_API_URL = "https://api.voyageai.com/v1/embeddings"
_DIM = 1024


class VoyageProvider(EmbeddingProvider):
    def __init__(self, api_key: str, model: str = "voyage-3-large") -> None:
        self._api_key = api_key
        self._model = model

    @property
    def name(self) -> str:
        return "voyage"

    @property
    def dim(self) -> int:
        return _DIM

    async def health_check(self) -> bool:
        try:
            result = await self.embed("health check")
            return len(result.dense) == _DIM
        except Exception:
            return False

    async def embed(self, text: str) -> EmbeddingResult:
        results = await self.embed_batch([text])
        return results[0]

    async def embed_batch(self, texts: list[str]) -> list[EmbeddingResult]:
        headers = {"Authorization": f"Bearer {self._api_key}"}
        payload = {"model": self._model, "input": texts, "output_dimension": _DIM}
        async with httpx.AsyncClient(timeout=60) as client:
            r = await client.post(_API_URL, json=payload, headers=headers)
            r.raise_for_status()
            data = r.json()
        return [EmbeddingResult(dense=d["embedding"], dim=_DIM) for d in data["data"]]
