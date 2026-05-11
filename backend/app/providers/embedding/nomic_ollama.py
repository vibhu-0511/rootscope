"""Nomic embed-text via Ollama — free alternative to BGE-M3.

768-dim. Lower quality but no HuggingFace download required.
Pull model: docker exec ollama ollama pull nomic-embed-text:v1.5
"""

from __future__ import annotations

import httpx

from app.providers.embedding.base import EmbeddingProvider, EmbeddingResult


class NomicOllamaProvider(EmbeddingProvider):
    def __init__(self, base_url: str, model: str = "nomic-embed-text:v1.5") -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model

    @property
    def name(self) -> str:
        return "nomic_ollama"

    @property
    def dim(self) -> int:
        return 768

    async def health_check(self) -> bool:
        try:
            result = await self.embed("health check")
            return len(result.dense) > 0
        except Exception:
            return False

    async def embed(self, text: str) -> EmbeddingResult:
        results = await self.embed_batch([text])
        return results[0]

    async def embed_batch(self, texts: list[str]) -> list[EmbeddingResult]:
        results = []
        async with httpx.AsyncClient(timeout=60) as client:
            for text in texts:
                r = await client.post(
                    f"{self._base_url}/api/embeddings",
                    json={"model": self._model, "prompt": text},
                )
                r.raise_for_status()
                vec = r.json()["embedding"]
                results.append(EmbeddingResult(dense=vec, dim=len(vec)))
        return results
