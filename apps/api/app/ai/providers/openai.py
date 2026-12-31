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


def _raise_for_openai_status(response: httpx.Response) -> None:
    if response.status_code < 400:
        return

    detail = ""
    try:
        payload = response.json()
        detail = str(payload.get("error", {}).get("message", ""))[:300]
    except Exception:
        detail = response.text[:300]

    msg = f"OpenAI API error (HTTP {response.status_code}): {detail or 'request failed'}"
    if response.status_code in (401, 403):
        raise AIAuthError(msg)
    if response.status_code == 429:
        raise AIRateLimitError(msg)
    if response.status_code >= 500:
        raise AIProviderError(msg, retryable=True, status_code=response.status_code)
    raise AIProviderError(msg, retryable=False, status_code=response.status_code)


class OpenAIProvider:
    """
    Lightweight async OpenAI adapter built on httpx.
    Passes OPENAI_API_KEY via `Authorization: Bearer` header (never in URLs or logs).
    Also works with OpenAI-compatible APIs via OPENAI_API_BASE_URL (Groq, OpenRouter, Ollama /v1).
    """

    name = "openai"

    def __init__(
        self,
        *,
        api_key: Optional[str],
        base_url: str = "https://api.openai.com/v1",
        timeout_seconds: float = 30.0,
        transport: Optional[httpx.AsyncBaseTransport] = None,
    ) -> None:
        self._api_key = (api_key or "").strip()
        self._base_url = (base_url or "https://api.openai.com/v1").rstrip("/")
        self._timeout = timeout_seconds
        self._transport = transport

    def _headers(self) -> Dict[str, str]:
        if not self._api_key:
            raise AIAuthError(
                "OPENAI_API_KEY is not configured. Set it in root .env (or Render env vars) "
                "and restart the API, or switch AI_PROVIDER to 'mock' or 'gemini'."
            )
        return {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self._api_key}",
        }

    async def generate(self, request: AIChatRequest) -> AIChatResponse:
        headers = self._headers()
        url = f"{self._base_url}/chat/completions"

        messages: List[Dict[str, Any]] = []
        if request.system_instruction:
            messages.append({"role": "system", "content": request.system_instruction})

        for msg in request.messages:
            if msg.role == "tool":
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": msg.tool_call_id or msg.tool_name or "tool",
                        "content": msg.content,
                    }
                )
            elif msg.role == "assistant" and msg.tool_calls:
                messages.append(
                    {
                        "role": "assistant",
                        "content": msg.content or None,
                        "tool_calls": [
                            {
                                "id": tc.id or f"call_{idx}_{tc.name}",
                                "type": "function",
                                "function": {
                                    "name": tc.name,
                                    "arguments": json.dumps(tc.arguments),
                                },
                            }
                            for idx, tc in enumerate(msg.tool_calls)
                        ],
                    }
                )
            else:
                messages.append({"role": msg.role, "content": msg.content})

        payload: Dict[str, Any] = {
            "model": request.model,
            "messages": messages,
            "temperature": request.temperature,
            "max_tokens": request.max_output_tokens,
        }

        if request.response_schema:
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": "structured_output",
                    "strict": False,
                    "schema": request.response_schema,
                },
            }
        elif request.json_mode:
            payload["response_format"] = {"type": "json_object"}

        if request.tools:
            payload["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": t.name,
                        "description": t.description,
                        "parameters": t.parameters or {"type": "object", "properties": {}},
                    },
                }
                for t in request.tools
            ]

        started = time.perf_counter()
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout, transport=self._transport
            ) as client:
                response = await client.post(url, headers=headers, json=payload)
        except httpx.TimeoutException as exc:
            raise AITimeoutError("OpenAI API request timed out.") from exc
        except httpx.RequestError as exc:
            raise AIProviderError(
                f"OpenAI API network error: {type(exc).__name__}",
                retryable=True,
            ) from exc

        _raise_for_openai_status(response)
        latency_ms = max(1, int((time.perf_counter() - started) * 1000))
        data = response.json()

        choices = data.get("choices") or []
        if not choices:
            raise AIProviderError("OpenAI API returned no choices.", retryable=False)

        first = choices[0]
        message = first.get("message") or {}
        raw_content = message.get("content")
        content = raw_content.strip() if isinstance(raw_content, str) else ""

        tool_calls: List[AIToolCall] = []
        for tc in message.get("tool_calls") or []:
            fn = tc.get("function") or {}
            raw_args = fn.get("arguments") or "{}"
            try:
                parsed_args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
            except (json.JSONDecodeError, TypeError):
                parsed_args = {}
            tool_calls.append(
                AIToolCall(
                    id=str(tc.get("id")) if tc.get("id") else None,
                    name=str(fn.get("name", "")),
                    arguments=parsed_args,
                )
            )

        usage_meta = data.get("usage") or {}
        prompt_tokens = int(usage_meta.get("prompt_tokens") or 0)
        completion_tokens = int(usage_meta.get("completion_tokens") or 0)
        total_tokens = int(usage_meta.get("total_tokens") or (prompt_tokens + completion_tokens))

        return AIChatResponse(
            content=content,
            provider=self.name,
            model=request.model,
            finish_reason=first.get("finish_reason"),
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
        url = f"{self._base_url}/embeddings"

        payload: Dict[str, Any] = {
            "model": request.model,
            "input": request.texts,
        }
        # OpenAI v3 embedding models support configurable MRL dimensions
        if request.model.startswith("text-embedding-3"):
            payload["dimensions"] = request.dimensions

        started = time.perf_counter()
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout, transport=self._transport
            ) as client:
                response = await client.post(url, headers=headers, json=payload)
        except httpx.TimeoutException as exc:
            raise AITimeoutError("OpenAI embedding request timed out.") from exc
        except httpx.RequestError as exc:
            raise AIProviderError(
                f"OpenAI embedding network error: {type(exc).__name__}",
                retryable=True,
            ) from exc

        _raise_for_openai_status(response)
        latency_ms = max(1, int((time.perf_counter() - started) * 1000))
        data = response.json()

        raw_items = sorted(data.get("data") or [], key=lambda item: int(item.get("index", 0)))
        vectors: List[List[float]] = [list(item.get("embedding") or []) for item in raw_items]
        if len(vectors) != len(request.texts):
            raise AIProviderError(
                "OpenAI embedding response count did not match input texts.",
                retryable=False,
            )

        usage_meta = data.get("usage") or {}
        prompt_tokens = int(
            usage_meta.get("prompt_tokens") or sum(estimate_text_tokens(t) for t in request.texts)
        )
        total_tokens = int(usage_meta.get("total_tokens") or prompt_tokens)

        return AIEmbedResponse(
            embeddings=vectors,
            provider=self.name,
            model=request.model,
            dimensions=len(vectors[0]) if vectors else request.dimensions,
            usage=AIUsage(
                prompt_tokens=prompt_tokens,
                completion_tokens=0,
                total_tokens=total_tokens,
                usage_estimated=(not bool(usage_meta)),
            ),
            latency_ms=latency_ms,
        )
