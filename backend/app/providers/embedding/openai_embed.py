"""OpenAI embedding provider — text-embedding-3-large (3072→1024 truncation)."""

from __future__ import annotations

from openai import AsyncOpenAI

from app.providers.embedding.base import EmbeddingProvider, EmbeddingResult

_DIM = 1024  # Matryoshka truncation from 3072


class OpenAIEmbedProvider(EmbeddingProvider):
    def __init__(self, api_key: str, model: str = "text-embedding-3-large") -> None:
        self._client = AsyncOpenAI(api_key=api_key)
        self._model = model

    @property
    def name(self) -> str:
        return "openai"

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
        r = await self._client.embeddings.create(
            model=self._model,
            input=texts,
            dimensions=_DIM,  # Matryoshka truncation
        )
        return [EmbeddingResult(dense=d.embedding, dim=_DIM) for d in r.data]
