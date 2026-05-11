"""Embedding provider abstract base class."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class EmbeddingResult:
    dense: list[float]                      # primary dense vector
    sparse: dict[int, float] | None = None  # BGE-M3 sparse (token-id → weight)
    dim: int = 0

    def __post_init__(self) -> None:
        if not self.dim:
            self.dim = len(self.dense)


class EmbeddingProvider(ABC):
    @property
    @abstractmethod
    def name(self) -> str: ...

    @property
    @abstractmethod
    def dim(self) -> int: ...

    @abstractmethod
    async def health_check(self) -> bool: ...

    @abstractmethod
    async def embed(self, text: str) -> EmbeddingResult: ...

    @abstractmethod
    async def embed_batch(self, texts: list[str]) -> list[EmbeddingResult]: ...
