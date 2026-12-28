from typing import Protocol, runtime_checkable

from app.ai.types import (
    AIChatRequest,
    AIChatResponse,
    AIEmbedRequest,
    AIEmbedResponse,
)


@runtime_checkable
class LLMProvider(Protocol):
    """Contract implemented by every AI backend adapter (Gemini, Mock, OpenAI, etc.)."""

    name: str

    async def generate(self, request: AIChatRequest) -> AIChatResponse:
        ...

    async def embed(self, request: AIEmbedRequest) -> AIEmbedResponse:
        ...
