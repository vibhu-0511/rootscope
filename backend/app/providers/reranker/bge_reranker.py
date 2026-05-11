"""BGE-reranker-v2-m3 — free local cross-encoder (~200ms for 30 docs on CPU).

Uses FlagEmbedding's FlagReranker. Model downloads ~1.1 GB on first use.
"""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

from app.providers.reranker.base import RankedDoc, RerankerProvider

_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="bge-reranker")


@lru_cache(maxsize=1)
def _load_reranker(model_name: str):  # type: ignore[return]
    from FlagEmbedding import FlagReranker  # type: ignore[import]
    return FlagReranker(model_name, use_fp16=True)


class BGERerankerProvider(RerankerProvider):
    def __init__(self, model_name: str = "BAAI/bge-reranker-v2-m3") -> None:
        self._model_name = model_name

    @property
    def name(self) -> str:
        return "bge_reranker"

    async def health_check(self) -> bool:
        try:
            results = await self.rerank("test", ["test document"], top_k=1)
            return len(results) == 1
        except Exception:
            return False

    def _score_sync(self, query: str, documents: list[str]) -> list[float]:
        reranker = _load_reranker(self._model_name)
        pairs = [[query, doc] for doc in documents]
        scores = reranker.compute_score(pairs, normalize=True)
        return scores if isinstance(scores, list) else [scores]

    async def rerank(
        self,
        query: str,
        documents: list[str],
        top_k: int = 10,
    ) -> list[RankedDoc]:
        if not documents:
            return []
        loop = asyncio.get_event_loop()
        scores = await loop.run_in_executor(_EXECUTOR, self._score_sync, query, documents)
        ranked = sorted(
            (RankedDoc(index=i, score=float(s)) for i, s in enumerate(scores)),
            key=lambda d: d.score,
            reverse=True,
        )
        return ranked[:top_k]
