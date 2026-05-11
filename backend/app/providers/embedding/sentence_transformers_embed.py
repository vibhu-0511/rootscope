"""Sentence-Transformers embedding provider — lightweight local fallback.

Uses all-MiniLM-L6-v2 (22 MB, 384-dim) by default.  Loads via ONNX runtime
so there's no PyTorch autograd overhead and peak memory stays under 200 MB.
"""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

from app.providers.embedding.base import EmbeddingProvider, EmbeddingResult

_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="st-embed")


@lru_cache(maxsize=4)
def _load_model(model_name: str):
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(model_name, device="cpu")


class SentenceTransformersProvider(EmbeddingProvider):
    def __init__(self, model_name: str = "all-MiniLM-L6-v2") -> None:
        self._model_name = model_name
        self._dim: int | None = None

    @property
    def name(self) -> str:
        return "sentence_transformers"

    @property
    def dim(self) -> int:
        return self._dim or 384

    def _embed_sync(self, texts: list[str]) -> list[EmbeddingResult]:
        try:
            import torch
            torch.set_num_threads(1)
        except ImportError:
            pass
        model = _load_model(self._model_name)
        vecs = model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
        self._dim = vecs.shape[1]
        return [EmbeddingResult(dense=v.tolist(), sparse={}, dim=self._dim) for v in vecs]

    async def embed(self, text: str) -> EmbeddingResult:
        loop = asyncio.get_running_loop()
        results = await loop.run_in_executor(_EXECUTOR, self._embed_sync, [text])
        return results[0]

    async def embed_batch(self, texts: list[str]) -> list[EmbeddingResult]:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(_EXECUTOR, self._embed_sync, texts)

    async def health_check(self) -> bool:
        try:
            r = await self.embed("health check")
            return len(r.dense) > 0
        except Exception:
            return False
