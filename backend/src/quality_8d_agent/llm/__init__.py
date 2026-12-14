"""LLM and embedding client abstractions."""

from .client import (
    LLMClientProtocol,
    LLMResponse,
    OpenAICompatibleClient,
    ScriptedLLMClient,
    ToolCallRequest,
    create_llm_client,
)
from .embeddings import (
    DashScopeEmbeddingClient,
    EmbeddingClientProtocol,
    create_embedding_client,
)

__all__ = [
    "DashScopeEmbeddingClient",
    "EmbeddingClientProtocol",
    "LLMClientProtocol",
    "LLMResponse",
    "OpenAICompatibleClient",
    "ScriptedLLMClient",
    "ToolCallRequest",
    "create_embedding_client",
    "create_llm_client",
]
