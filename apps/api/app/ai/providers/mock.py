import hashlib
import json
import math
import time
from typing import Any, Callable, Dict, List, Optional

from app.ai.cost import estimate_text_tokens
from app.ai.types import (
    AIChatRequest,
    AIChatResponse,
    AIEmbedRequest,
    AIEmbedResponse,
    AIUsage,
)


def _mock_value_for_schema(schema: Dict[str, Any], root: Dict[str, Any]) -> Any:
    """Build deterministic placeholder data matching a Pydantic-generated JSON schema."""
    if "$ref" in schema:
        ref_name = schema["$ref"].split("/")[-1]
        defs = root.get("$defs", {})
        if ref_name in defs:
            return _mock_value_for_schema(defs[ref_name], root)

    if "anyOf" in schema:
        non_null = [s for s in schema["anyOf"] if s.get("type") != "null"]
        if non_null:
            return _mock_value_for_schema(non_null[0], root)
        return None

    schema_type = schema.get("type")
    if "enum" in schema and schema["enum"]:
        return schema["enum"][0]
    if schema_type == "object" or "properties" in schema:
        props = schema.get("properties", {})
        return {k: _mock_value_for_schema(v, root) for k, v in props.items()}
    if schema_type == "array":
        item_schema = schema.get("items", {"type": "string"})
        return [_mock_value_for_schema(item_schema, root)]
    if schema_type == "integer":
        return 1
    if schema_type == "number":
        return 1.0
    if schema_type == "boolean":
        return True
    return schema.get("default", "mock-value")


def deterministic_embedding(text: str, dimensions: int) -> List[float]:
    """
    Create a reproducible, unit-normalized embedding vector from text tokens using SHA-256
    hashing into buckets. Preserves lexical overlap for offline tests and semantic fallback demos.
    """
    vec = [0.0] * dimensions
    tokens = [t.strip(".,!?;:\"'()[]{}").lower() for t in (text or "").split()]
    tokens = [t for t in tokens if t] or ["empty"]

    for token in tokens:
        digest = hashlib.sha256(token.encode("utf-8")).digest()
        for i in range(0, 16, 4):
            idx = int.from_bytes(digest[i : i + 2], "big") % dimensions
            sign = 1.0 if (digest[i + 2] % 2 == 0) else -1.0
            vec[idx] += sign

    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 0.0:
        vec = [round(v / norm, 6) for v in vec]
    return vec


class MockProvider:
    """Zero-cost deterministic provider for CI, unit tests, and offline development."""

    name = "mock"

    def __init__(
        self,
        chat_responder: Optional[Callable[[AIChatRequest], str]] = None,
    ) -> None:
        self._chat_responder = chat_responder

    async def generate(self, request: AIChatRequest) -> AIChatResponse:
        started = time.perf_counter()
        prompt_text = " ".join(m.content for m in request.messages)
        if request.system_instruction:
            prompt_text = f"{request.system_instruction} {prompt_text}"

        if self._chat_responder:
            content = self._chat_responder(request)
        elif request.response_schema:
            sample = _mock_value_for_schema(request.response_schema, request.response_schema)
            content = json.dumps(sample)
        elif request.json_mode:
            content = json.dumps({"status": "ok", "provider": self.name, "model": request.model})
        else:
            last_user = next(
                (m.content for m in reversed(request.messages) if m.role == "user"), ""
            )
            content = f"[mock:{request.model}] Acknowledged: {last_user[:160]}".strip()

        prompt_tokens = estimate_text_tokens(prompt_text)
        completion_tokens = estimate_text_tokens(content)
        latency_ms = max(1, int((time.perf_counter() - started) * 1000))

        return AIChatResponse(
            content=content,
            provider=self.name,
            model=request.model,
            finish_reason="STOP",
            usage=AIUsage(
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=prompt_tokens + completion_tokens,
                usage_estimated=True,
            ),
            latency_ms=latency_ms,
        )

    async def embed(self, request: AIEmbedRequest) -> AIEmbedResponse:
        started = time.perf_counter()
        vectors = [deterministic_embedding(t, request.dimensions) for t in request.texts]
        prompt_tokens = sum(estimate_text_tokens(t) for t in request.texts)
        latency_ms = max(1, int((time.perf_counter() - started) * 1000))

        return AIEmbedResponse(
            embeddings=vectors,
            provider=self.name,
            model=request.model,
            dimensions=request.dimensions,
            usage=AIUsage(
                prompt_tokens=prompt_tokens,
                completion_tokens=0,
                total_tokens=prompt_tokens,
                usage_estimated=True,
            ),
            latency_ms=latency_ms,
        )
