"""Optional DashScope embedding client with bounded in-memory caching and offline fallback."""

from __future__ import annotations

import threading
from collections import OrderedDict
from typing import Protocol

import openai

from ..config import Settings


class EmbeddingClientProtocol(Protocol):
    """Protocol for embedding vectors used in hybrid retrieval."""

    def embed(self, text: str) -> list[float]: ...


class DashScopeEmbeddingClient:
    """OpenAI-compatible embedding client (text-embedding-v3) with graceful degradation."""

    def __init__(
        self,
        api_key: str,
        base_url: str = "https://dashscope.aliyuncs.com/compatible-mode/v1",
        model: str = "text-embedding-v3",
        timeout: float = 30.0,
        max_cache_size: int = 2048,
    ) -> None:
        if not api_key or not api_key.strip():
            raise ValueError("API key is required for DashScopeEmbeddingClient")
        self._api_key = api_key.strip()
        self.base_url = base_url
        self.model = model
        self.timeout = timeout
        self._max_cache_size = max(1, int(max_cache_size))
        self._cache: OrderedDict[str, list[float]] = OrderedDict()
        self._lock = threading.RLock()
        self._client = openai.OpenAI(
            api_key=self._api_key,
            base_url=self.base_url,
            timeout=self.timeout,
        )

    def __repr__(self) -> str:
        return (
            f"DashScopeEmbeddingClient(base_url={self.base_url!r}, "
            f"model={self.model!r}, timeout={self.timeout!r})"
        )

    def embed(self, text: str) -> list[float]:
        normalized = text.strip()
        if not normalized:
            return []
        with self._lock:
            cached = self._cache.get(normalized)
            if cached is not None:
                self._cache.move_to_end(normalized)
                return list(cached)

        try:
            resp = self._client.embeddings.create(model=self.model, input=normalized)
            vec = list(resp.data[0].embedding)
        except Exception:
            return []

        with self._lock:
            self._cache[normalized] = vec
            self._cache.move_to_end(normalized)
            while len(self._cache) > self._max_cache_size:
                self._cache.popitem(last=False)
        return list(vec)


def create_embedding_client(settings: Settings) -> EmbeddingClientProtocol | None:
    """Return DashScopeEmbeddingClient only if settings.enable_embeddings and API key exist; else None."""
    if not settings.enable_embeddings:
        return None
    api_key = settings.resolve_api_key()
    if not api_key:
        return None
    return DashScopeEmbeddingClient(
        api_key=api_key,
        base_url=settings.llm_base_url,
        model=settings.embedding_model,
        timeout=min(settings.request_timeout_seconds, 30.0),
    )
