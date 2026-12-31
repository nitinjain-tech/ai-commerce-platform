from decimal import Decimal
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class AIToolCall(BaseModel):
    id: Optional[str] = None
    name: str
    arguments: Dict[str, Any] = Field(default_factory=dict)


class AIMessage(BaseModel):
    role: Literal["user", "assistant", "tool"]
    content: str
    tool_name: Optional[str] = None
    tool_call_id: Optional[str] = None
    tool_calls: List[AIToolCall] = Field(default_factory=list)


class AIToolDefinition(BaseModel):
    name: str
    description: str
    parameters: Dict[str, Any] = Field(default_factory=dict)


class AIUsage(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    usage_estimated: bool = False


class AIChatRequest(BaseModel):
    model: str
    messages: List[AIMessage]
    system_instruction: Optional[str] = None
    temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    max_output_tokens: int = Field(default=1024, ge=1, le=8192)
    json_mode: bool = False
    response_schema: Optional[Dict[str, Any]] = None
    tools: Optional[List[AIToolDefinition]] = None


class AIChatResponse(BaseModel):
    content: str
    provider: str
    model: str
    finish_reason: Optional[str] = None
    usage: AIUsage = Field(default_factory=AIUsage)
    tool_calls: List[AIToolCall] = Field(default_factory=list)
    latency_ms: int = 0


class AIEmbedRequest(BaseModel):
    model: str
    texts: List[str] = Field(..., min_length=1)
    dimensions: int = Field(default=768, ge=64, le=3072)
    task_type: Optional[str] = None


class AIEmbedResponse(BaseModel):
    embeddings: List[List[float]]
    provider: str
    model: str
    dimensions: int
    usage: AIUsage = Field(default_factory=AIUsage)
    latency_ms: int = 0


class ModelCatalogEntry(BaseModel):
    """Super-admin-configurable entry in the platform AI model allowlist."""

    provider: str = Field(..., min_length=1, max_length=32)
    model_id: str = Field(..., min_length=1, max_length=128, alias="modelId")
    display_name: str = Field(..., min_length=1, max_length=128, alias="displayName")
    capability: Literal["chat", "embedding"]
    input_cost_per_1m_usd: Decimal = Field(
        default=Decimal("0.00"), ge=Decimal("0"), alias="inputCostPer1mUsd"
    )
    output_cost_per_1m_usd: Decimal = Field(
        default=Decimal("0.00"), ge=Decimal("0"), alias="outputCostPer1mUsd"
    )
    is_enabled: bool = Field(default=True, alias="isEnabled")

    model_config = ConfigDict(populate_by_name=True)
