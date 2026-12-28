import asyncio
import json
import random
import re
import time
from typing import Optional, Tuple, Type, TypeVar

from pydantic import BaseModel, ValidationError

from app.ai.exceptions import AIError, AIValidationError
from app.ai.providers.base import LLMProvider
from app.ai.types import (
    AIChatRequest,
    AIChatResponse,
    AIEmbedRequest,
    AIEmbedResponse,
)

T = TypeVar("T", bound=BaseModel)

_FENCED_JSON_RE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.DOTALL | re.IGNORECASE)


def extract_json_payload(raw_text: str) -> str:
    """Handle raw JSON or markdown-fenced ```json blocks defensively."""
    stripped = (raw_text or "").strip()
    match = _FENCED_JSON_RE.search(stripped)
    if match:
        return match.group(1).strip()
    return stripped


class ResilientAIClient:
    """
    Wraps any LLMProvider with:
    - bounded retries + exponential backoff with jitter on retryable failures only
    - strict Pydantic schema validation for structured outputs
    - consistent end-to-end latency measurement
    """

    def __init__(
        self,
        provider: LLMProvider,
        *,
        max_retries: int = 2,
        base_backoff_seconds: float = 0.25,
    ) -> None:
        self._provider = provider
        self._max_retries = max(0, max_retries)
        self._base_backoff_seconds = base_backoff_seconds

    async def _sleep_backoff(self, attempt: int) -> None:
        delay = self._base_backoff_seconds * (2**attempt) + random.uniform(0, 0.1)
        await asyncio.sleep(delay)

    async def generate(self, request: AIChatRequest) -> AIChatResponse:
        started = time.perf_counter()
        last_exc: Optional[AIError] = None

        for attempt in range(self._max_retries + 1):
            try:
                response = await self._provider.generate(request)
                response.latency_ms = max(
                    response.latency_ms,
                    int((time.perf_counter() - started) * 1000),
                )
                return response
            except AIError as exc:
                last_exc = exc
                if not exc.retryable or attempt >= self._max_retries:
                    raise
                await self._sleep_backoff(attempt)

        assert last_exc is not None
        raise last_exc

    async def generate_structured(
        self,
        request: AIChatRequest,
        response_model: Type[T],
    ) -> Tuple[T, AIChatResponse]:
        schema_request = request.model_copy(
            update={
                "json_mode": True,
                "response_schema": response_model.model_json_schema(),
            }
        )
        response = await self.generate(schema_request)
        raw_json = extract_json_payload(response.content)
        try:
            data = json.loads(raw_json)
            parsed = response_model.model_validate(data)
        except (json.JSONDecodeError, ValidationError) as exc:
            raise AIValidationError(
                f"AI output failed {response_model.__name__} validation: {exc}"
            ) from exc
        return parsed, response

    async def embed(self, request: AIEmbedRequest) -> AIEmbedResponse:
        started = time.perf_counter()
        last_exc: Optional[AIError] = None

        for attempt in range(self._max_retries + 1):
            try:
                response = await self._provider.embed(request)
                response.latency_ms = max(
                    response.latency_ms,
                    int((time.perf_counter() - started) * 1000),
                )
                return response
            except AIError as exc:
                last_exc = exc
                if not exc.retryable or attempt >= self._max_retries:
                    raise
                await self._sleep_backoff(attempt)

        assert last_exc is not None
        raise last_exc
