"""BGE-M3 local embedding provider — free default.

Provides dense (1024-dim) + sparse (BM25-style weights) + ColBERT
multi-vector in a single forward pass via FlagEmbedding.

Model downloads to HuggingFace cache on first use (~1.1 GB).
"""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

from app.providers.embedding.base import EmbeddingProvider, EmbeddingResult

_EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix="bge-m3")


@lru_cache(maxsize=1)
def _load_model(model_name: str):  # type: ignore[return]
    from FlagEmbedding import BGEM3FlagModel  # type: ignore[import]
    return BGEM3FlagModel(model_name, use_fp16=True)


class BGEM3Provider(EmbeddingProvider):
    def __init__(self, model_name: str = "BAAI/bge-m3") -> None:
        self._model_name = model_name

    @property
    def name(self) -> str:
        return "bge_m3"

    @property
    def dim(self) -> int:
        return 1024

    async def health_check(self) -> bool:
        try:
            result = await self.embed("health check")
            return len(result.dense) == 1024
        except Exception:
            return False

    def _embed_sync(self, texts: list[str]) -> list[EmbeddingResult]:
        model = _load_model(self._model_name)
        output = model.encode(
            texts,
            batch_size=4,
            max_length=512,
            return_dense=True,
            return_sparse=True,
            return_colbert_vecs=False,
        )
        results = []
        for i, dense in enumerate(output["dense_vecs"]):
            sparse_raw = output["lexical_weights"][i]
            # Convert to {token_id: weight} dict (serializable)
            sparse: dict[int, float] = {int(k): float(v) for k, v in sparse_raw.items()}
            results.append(EmbeddingResult(dense=dense.tolist(), sparse=sparse, dim=1024))
        return results

    async def embed(self, text: str) -> EmbeddingResult:
        loop = asyncio.get_running_loop()
        results = await loop.run_in_executor(_EXECUTOR, self._embed_sync, [text])
        return results[0]

    async def embed_batch(self, texts: list[str]) -> list[EmbeddingResult]:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(_EXECUTOR, self._embed_sync, texts)
