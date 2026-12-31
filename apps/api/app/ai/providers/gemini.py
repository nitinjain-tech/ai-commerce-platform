import json
import time
from typing import Any, Dict, List, Optional

import httpx

from app.ai.cost import estimate_text_tokens
from app.ai.exceptions import (
    AIAuthError,
    AIProviderError,
    AIRateLimitError,
    AITimeoutError,
)
from app.ai.types import (
    AIChatRequest,
    AIChatResponse,
    AIEmbedRequest,
    AIEmbedResponse,
    AIToolCall,
    AIUsage,
)

_UNSUPPORTED_SCHEMA_KEYS = {
    "$schema",
    "$defs",
    "additionalProperties",
    "title",
    "examples",
    "default",
}


def _sanitize_gemini_schema(schema: Dict[str, Any], defs: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    Convert a Pydantic JSON schema into the OpenAPI-3.0 subset expected by Gemini
    `responseSchema` (inline local $refs, strip unsupported keys, handle nullable anyOf).
    """
    root_defs = defs if defs is not None else schema.get("$defs", {})

    if "$ref" in schema:
        ref_name = schema["$ref"].split("/")[-1]
        if ref_name in root_defs:
            return _sanitize_gemini_schema(root_defs[ref_name], root_defs)

    if "anyOf" in schema:
        non_null = [s for s in schema["anyOf"] if s.get("type") != "null"]
        has_null = len(non_null) < len(schema["anyOf"])
        if len(non_null) == 1:
            resolved = _sanitize_gemini_schema(non_null[0], root_defs)
            if has_null:
                resolved["nullable"] = True
            return resolved

    cleaned: Dict[str, Any] = {}
    for key, value in schema.items():
        if key in _UNSUPPORTED_SCHEMA_KEYS:
            continue
        if key == "properties" and isinstance(value, dict):
            cleaned[key] = {k: _sanitize_gemini_schema(v, root_defs) for k, v in value.items()}
        elif key == "items" and isinstance(value, dict):
            cleaned[key] = _sanitize_gemini_schema(value, root_defs)
        elif key == "type" and isinstance(value, str):
            cleaned[key] = value.upper()
        else:
            cleaned[key] = value
    return cleaned


def _raise_for_gemini_status(response: httpx.Response) -> None:
    if response.status_code < 400:
        return

    detail = ""
    try:
        payload = response.json()
        detail = str(payload.get("error", {}).get("message", ""))[:300]
    except Exception:
        detail = response.text[:300]

    msg = f"Gemini API error (HTTP {response.status_code}): {detail or 'request failed'}"
    if response.status_code in (401, 403):
        raise AIAuthError(msg)
    if response.status_code == 429:
        raise AIRateLimitError(msg)
    if response.status_code >= 500:
        raise AIProviderError(msg, retryable=True, status_code=response.status_code)
    raise AIProviderError(msg, retryable=False, status_code=response.status_code)


class GeminiProvider:
    """
    Lightweight async Google Gemini adapter built on httpx.
    Passes GEMINI_API_KEY via `x-goog-api-key` header so keys never appear in URLs or logs.
    """

    name = "gemini"

    def __init__(
        self,
        *,
        api_key: Optional[str],
        base_url: str = "https://generativelanguage.googleapis.com/v1beta",
        timeout_seconds: float = 30.0,
        transport: Optional[httpx.AsyncBaseTransport] = None,
    ) -> None:
        self._api_key = (api_key or "").strip()
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout_seconds
        self._transport = transport

    def _headers(self) -> Dict[str, str]:
        if not self._api_key:
            raise AIAuthError(
                "GEMINI_API_KEY is not configured. Set it in environment variables or switch AI provider to 'mock'."
            )
        return {
            "Content-Type": "application/json",
            "x-goog-api-key": self._api_key,
        }

    async def generate(self, request: AIChatRequest) -> AIChatResponse:
        headers = self._headers()
        url = f"{self._base_url}/models/{request.model}:generateContent"

        contents: List[Dict[str, Any]] = []
        for msg in request.messages:
            if msg.role == "tool":
                try:
                    parsed_result = json.loads(msg.content)
                    if not isinstance(parsed_result, dict):
                        parsed_result = {"result": parsed_result}
                except (json.JSONDecodeError, TypeError):
                    parsed_result = {"result": msg.content}
                contents.append(
                    {
                        "role": "user",
                        "parts": [
                            {
                                "functionResponse": {
                                    "name": msg.tool_name or "tool",
                                    "response": parsed_result,
                                }
                            }
                        ],
                    }
                )
            elif msg.role == "assistant" and msg.tool_calls:
                parts: List[Dict[str, Any]] = []
                if msg.content:
                    parts.append({"text": msg.content})
                for tc in msg.tool_calls:
                    parts.append({"functionCall": {"name": tc.name, "args": tc.arguments}})
                contents.append({"role": "model", "parts": parts})
            else:
                gemini_role = "model" if msg.role == "assistant" else "user"
                contents.append({"role": gemini_role, "parts": [{"text": msg.content}]})

        generation_config: Dict[str, Any] = {
            "temperature": request.temperature,
            "maxOutputTokens": request.max_output_tokens,
        }
        if request.response_schema:
            generation_config["responseMimeType"] = "application/json"
            generation_config["responseSchema"] = _sanitize_gemini_schema(request.response_schema)
        elif request.json_mode:
            generation_config["responseMimeType"] = "application/json"

        payload: Dict[str, Any] = {
            "contents": contents,
            "generationConfig": generation_config,
        }
        if request.system_instruction:
            payload["systemInstruction"] = {"parts": [{"text": request.system_instruction}]}
        if request.tools:
            payload["tools"] = [
                {
                    "functionDeclarations": [
                        {
                            "name": t.name,
                            "description": t.description,
                            "parameters": _sanitize_gemini_schema(t.parameters)
                            if t.parameters
                            else {"type": "OBJECT", "properties": {}},
                        }
                        for t in request.tools
                    ]
                }
            ]

        started = time.perf_counter()
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout, transport=self._transport
            ) as client:
                response = await client.post(url, headers=headers, json=payload)
        except httpx.TimeoutException as exc:
            raise AITimeoutError("Gemini API request timed out.") from exc
        except httpx.RequestError as exc:
            raise AIProviderError(
                f"Gemini API network error: {type(exc).__name__}",
                retryable=True,
            ) from exc

        _raise_for_gemini_status(response)
        latency_ms = max(1, int((time.perf_counter() - started) * 1000))
        data = response.json()

        candidates = data.get("candidates") or []
        if not candidates:
            raise AIProviderError("Gemini API returned no candidates.", retryable=False)

        first = candidates[0]
        parts = (first.get("content") or {}).get("parts") or []
        text_chunks: List[str] = []
        tool_calls: List[AIToolCall] = []

        for part in parts:
            # Skip internal reasoning/thought blocks from user-facing output
            if part.get("thought") is True:
                continue
            if "text" in part and isinstance(part["text"], str):
                text_chunks.append(part["text"])
            if "functionCall" in part and isinstance(part["functionCall"], dict):
                fc = part["functionCall"]
                tool_calls.append(
                    AIToolCall(
                        name=str(fc.get("name", "")),
                        arguments=fc.get("args") or {},
                    )
                )

        usage_meta = data.get("usageMetadata") or {}
        prompt_tokens = int(usage_meta.get("promptTokenCount") or 0)
        completion_tokens = int(usage_meta.get("candidatesTokenCount") or 0)
        total_tokens = int(usage_meta.get("totalTokenCount") or (prompt_tokens + completion_tokens))

        return AIChatResponse(
            content="\n".join(text_chunks).strip(),
            provider=self.name,
            model=request.model,
            finish_reason=first.get("finishReason"),
            usage=AIUsage(
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
                usage_estimated=(not bool(usage_meta)),
            ),
            tool_calls=tool_calls,
            latency_ms=latency_ms,
        )

    async def embed(self, request: AIEmbedRequest) -> AIEmbedResponse:
        headers = self._headers()
        url = f"{self._base_url}/models/{request.model}:batchEmbedContents"
        model_ref = (
            request.model if request.model.startswith("models/") else f"models/{request.model}"
        )

        requests_payload: List[Dict[str, Any]] = []
        for text in request.texts:
            item: Dict[str, Any] = {
                "model": model_ref,
                "content": {"parts": [{"text": text}]},
                "outputDimensionality": request.dimensions,
            }
            if request.task_type:
                item["taskType"] = request.task_type
            requests_payload.append(item)

        started = time.perf_counter()
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout, transport=self._transport
            ) as client:
                response = await client.post(
                    url, headers=headers, json={"requests": requests_payload}
                )
        except httpx.TimeoutException as exc:
            raise AITimeoutError("Gemini embedding request timed out.") from exc
        except httpx.RequestError as exc:
            raise AIProviderError(
                f"Gemini embedding network error: {type(exc).__name__}",
                retryable=True,
            ) from exc

        _raise_for_gemini_status(response)
        latency_ms = max(1, int((time.perf_counter() - started) * 1000))
        data = response.json()

        raw_embeddings = data.get("embeddings") or []
        vectors: List[List[float]] = [list(e.get("values") or []) for e in raw_embeddings]
        if len(vectors) != len(request.texts):
            raise AIProviderError(
                "Gemini embedding response count did not match input texts.",
                retryable=False,
            )

        prompt_tokens = sum(estimate_text_tokens(t) for t in request.texts)
        return AIEmbedResponse(
            embeddings=vectors,
            provider=self.name,
            model=request.model,
            dimensions=len(vectors[0]) if vectors else request.dimensions,
            usage=AIUsage(
                prompt_tokens=prompt_tokens,
                completion_tokens=0,
                total_tokens=prompt_tokens,
                usage_estimated=True,
            ),
            latency_ms=latency_ms,
        )
