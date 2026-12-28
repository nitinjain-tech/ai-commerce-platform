import uuid
from datetime import datetime
from decimal import Decimal
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from app.ai.types import ModelCatalogEntry


class AIPlatformConfigRead(BaseModel):
    ai_globally_enabled: bool = Field(..., alias="aiGloballyEnabled")
    active_provider: str = Field(..., alias="activeProvider")
    active_provider_key_configured: bool = Field(False, alias="activeProviderKeyConfigured")
    default_chat_provider: str = Field(..., alias="defaultChatProvider")
    default_chat_model: str = Field(..., alias="defaultChatModel")
    default_embedding_provider: str = Field(..., alias="defaultEmbeddingProvider")
    default_embedding_model: str = Field(..., alias="defaultEmbeddingModel")
    embedding_dimensions: int = Field(..., alias="embeddingDimensions")
    allowed_models: List[ModelCatalogEntry] = Field(..., alias="allowedModels")
    gemini_key_configured: bool = Field(False, alias="geminiKeyConfigured")
    openai_key_configured: bool = Field(False, alias="openaiKeyConfigured")
    updated_at: Optional[datetime] = Field(None, alias="updatedAt")

    model_config = ConfigDict(populate_by_name=True)


class AIPlatformConfigUpdate(BaseModel):
    ai_globally_enabled: Optional[bool] = Field(None, alias="aiGloballyEnabled")
    default_chat_provider: Optional[str] = Field(None, min_length=1, max_length=32, alias="defaultChatProvider")
    default_chat_model: Optional[str] = Field(None, min_length=1, max_length=128, alias="defaultChatModel")
    default_embedding_provider: Optional[str] = Field(
        None, min_length=1, max_length=32, alias="defaultEmbeddingProvider"
    )
    default_embedding_model: Optional[str] = Field(
        None, min_length=1, max_length=128, alias="defaultEmbeddingModel"
    )
    embedding_dimensions: Optional[int] = Field(None, ge=64, le=3072, alias="embeddingDimensions")
    allowed_models: Optional[List[ModelCatalogEntry]] = Field(None, alias="allowedModels")

    model_config = ConfigDict(populate_by_name=True)


class TenantAIConfigUpdate(BaseModel):
    ai_enabled: Optional[bool] = Field(None, alias="aiEnabled")
    monthly_token_budget: Optional[int] = Field(None, ge=0, le=500_000_000, alias="monthlyTokenBudget")
    chat_provider: Optional[str] = Field(None, max_length=32, alias="chatProvider")
    chat_model: Optional[str] = Field(None, max_length=128, alias="chatModel")
    embedding_provider: Optional[str] = Field(None, max_length=32, alias="embeddingProvider")
    embedding_model: Optional[str] = Field(None, max_length=128, alias="embeddingModel")
    temperature: Optional[Decimal] = Field(None, ge=Decimal("0"), le=Decimal("2"), alias="temperature")
    max_output_tokens: Optional[int] = Field(None, ge=64, le=8192, alias="maxOutputTokens")

    model_config = ConfigDict(populate_by_name=True)


class TenantAIStatusRead(BaseModel):
    tenant_id: uuid.UUID = Field(..., alias="tenantId")
    tenant_slug: str = Field(..., alias="tenantSlug")
    tenant_name: str = Field(..., alias="tenantName")
    is_entitled: bool = Field(..., alias="isEntitled")
    block_reason: Optional[str] = Field(None, alias="blockReason")
    block_code: Optional[str] = Field(None, alias="blockCode")
    globally_enabled: bool = Field(..., alias="globallyEnabled")
    plan_code: str = Field(..., alias="planCode")
    plan_name: str = Field(..., alias="planName")
    is_paid_plan: bool = Field(..., alias="isPaidPlan")
    plan_allows_ai: bool = Field(..., alias="planAllowsAi")
    subscription_status: str = Field(..., alias="subscriptionStatus")
    tenant_ai_enabled: bool = Field(..., alias="tenantAiEnabled")
    effective_chat_provider: str = Field(..., alias="effectiveChatProvider")
    effective_chat_model: str = Field(..., alias="effectiveChatModel")
    effective_embedding_provider: str = Field(..., alias="effectiveEmbeddingProvider")
    effective_embedding_model: str = Field(..., alias="effectiveEmbeddingModel")
    embedding_dimensions: int = Field(..., alias="embeddingDimensions")
    effective_temperature: float = Field(..., alias="effectiveTemperature")
    effective_max_output_tokens: int = Field(..., alias="effectiveMaxOutputTokens")
    monthly_token_quota: int = Field(..., alias="monthlyTokenQuota")
    tokens_used_this_month: int = Field(..., alias="tokensUsedThisMonth")
    tokens_remaining: int = Field(..., alias="tokensRemaining")
    override_monthly_token_budget: Optional[int] = Field(None, alias="overrideMonthlyTokenBudget")
    override_chat_provider: Optional[str] = Field(None, alias="overrideChatProvider")
    override_chat_model: Optional[str] = Field(None, alias="overrideChatModel")
    override_embedding_provider: Optional[str] = Field(None, alias="overrideEmbeddingProvider")
    override_embedding_model: Optional[str] = Field(None, alias="overrideEmbeddingModel")

    model_config = ConfigDict(populate_by_name=True)


class StoreAIStatusRead(BaseModel):
    """Store-facing AI status (omits platform internals and override mechanics)."""

    is_entitled: bool = Field(..., alias="isEntitled")
    block_reason: Optional[str] = Field(None, alias="blockReason")
    plan_code: str = Field(..., alias="planCode")
    is_paid_plan: bool = Field(..., alias="isPaidPlan")
    plan_allows_ai: bool = Field(..., alias="planAllowsAi")
    tenant_ai_enabled: bool = Field(..., alias="tenantAiEnabled")
    active_chat_model: str = Field(..., alias="activeChatModel")
    active_chat_provider: str = Field(..., alias="activeChatProvider")
    monthly_token_quota: int = Field(..., alias="monthlyTokenQuota")
    tokens_used_this_month: int = Field(..., alias="tokensUsedThisMonth")
    tokens_remaining: int = Field(..., alias="tokensRemaining")

    model_config = ConfigDict(populate_by_name=True)


class AIFeatureUsageItem(BaseModel):
    feature: str
    requests_count: int = Field(..., alias="requestsCount")
    error_count: int = Field(..., alias="errorCount")
    total_tokens: int = Field(..., alias="totalTokens")
    estimated_cost_usd: Decimal = Field(..., alias="estimatedCostUsd")
    avg_latency_ms: int = Field(..., alias="avgLatencyMs")

    model_config = ConfigDict(populate_by_name=True)


class StoreAIUsageSummary(BaseModel):
    period_days: int = Field(..., alias="periodDays")
    requests_count: int = Field(..., alias="requestsCount")
    error_count: int = Field(..., alias="errorCount")
    prompt_tokens: int = Field(..., alias="promptTokens")
    completion_tokens: int = Field(..., alias="completionTokens")
    total_tokens: int = Field(..., alias="totalTokens")
    estimated_cost_usd: Decimal = Field(..., alias="estimatedCostUsd")
    avg_latency_ms: int = Field(..., alias="avgLatencyMs")
    tokens_used_this_month: int = Field(..., alias="tokensUsedThisMonth")
    monthly_token_quota: int = Field(..., alias="monthlyTokenQuota")
    tokens_remaining: int = Field(..., alias="tokensRemaining")
    by_feature: List[AIFeatureUsageItem] = Field(..., alias="byFeature")

    model_config = ConfigDict(populate_by_name=True)


class PlatformTenantUsageItem(BaseModel):
    tenant_id: uuid.UUID = Field(..., alias="tenantId")
    tenant_slug: str = Field(..., alias="tenantSlug")
    tenant_name: str = Field(..., alias="tenantName")
    requests_count: int = Field(..., alias="requestsCount")
    error_count: int = Field(..., alias="errorCount")
    total_tokens: int = Field(..., alias="totalTokens")
    estimated_cost_usd: Decimal = Field(..., alias="estimatedCostUsd")

    model_config = ConfigDict(populate_by_name=True)


class PlatformAIUsageOverview(BaseModel):
    period_days: int = Field(..., alias="periodDays")
    total_requests: int = Field(..., alias="totalRequests")
    total_errors: int = Field(..., alias="totalErrors")
    total_tokens: int = Field(..., alias="totalTokens")
    estimated_cost_usd: Decimal = Field(..., alias="estimatedCostUsd")
    avg_latency_ms: int = Field(..., alias="avgLatencyMs")
    by_feature: List[AIFeatureUsageItem] = Field(..., alias="byFeature")
    by_tenant: List[PlatformTenantUsageItem] = Field(..., alias="byTenant")

    model_config = ConfigDict(populate_by_name=True)


class AIPingRequest(BaseModel):
    prompt: str = Field(
        default="Confirm DhanDesk AI gateway connectivity in one short sentence.",
        min_length=1,
        max_length=500,
    )


class AIPingResponse(BaseModel):
    reply: str
    provider: str
    model: str
    total_tokens: int = Field(..., alias="totalTokens")
    estimated_cost_usd: Decimal = Field(..., alias="estimatedCostUsd")
    latency_ms: int = Field(..., alias="latencyMs")
    usage_log_id: uuid.UUID = Field(..., alias="usageLogId")

    model_config = ConfigDict(populate_by_name=True)


# -----------------------------------------------------------------
# Phase 2 — Store Admin Copilot (Grounded Insights & Copy Drafts)
# -----------------------------------------------------------------
class AnalyticsBriefRequest(BaseModel):
    period_days: Literal[7, 30, 90] = Field(default=30, alias="periodDays")
    focus: Literal["balanced", "profitability", "inventory", "cashflow"] = "balanced"

    model_config = ConfigDict(populate_by_name=True)


class AIInsightAction(BaseModel):
    priority: Literal["high", "medium", "low"]
    category: Literal["profitability", "inventory", "cashflow", "sales"]
    title: str = Field(..., min_length=1, max_length=160)
    rationale: str = Field(..., min_length=1, max_length=500)
    suggested_action: str = Field(..., min_length=1, max_length=400, alias="suggestedAction")
    metric_evidence: str = Field(..., min_length=1, max_length=240, alias="metricEvidence")

    model_config = ConfigDict(populate_by_name=True)


class AnalyticsBriefPayload(BaseModel):
    executive_summary: str = Field(..., min_length=1, max_length=800, alias="executiveSummary")
    headline_metric_takeaway: str = Field(
        ..., min_length=1, max_length=240, alias="headlineMetricTakeaway"
    )
    key_findings: List[str] = Field(..., max_length=8, alias="keyFindings")
    actions: List[AIInsightAction] = Field(..., max_length=6)
    risks: List[str] = Field(..., max_length=5)
    data_quality_note: Optional[str] = Field(None, max_length=320, alias="dataQualityNote")

    model_config = ConfigDict(populate_by_name=True)


class AnalyticsBriefGroundedContext(BaseModel):
    gross_revenue: Decimal = Field(..., alias="grossRevenue")
    total_cogs: Decimal = Field(..., alias="totalCogs")
    gross_profit: Decimal = Field(..., alias="grossProfit")
    gross_margin_pct: float = Field(..., alias="grossMarginPct")
    orders_count: int = Field(..., alias="ordersCount")
    average_order_value: Decimal = Field(..., alias="averageOrderValue")
    low_stock_skus_count: int = Field(..., alias="lowStockSkusCount")
    out_of_stock_skus_count: int = Field(..., alias="outOfStockSkusCount")
    top_sku_count: int = Field(..., alias="topSkuCount")
    reorder_alert_count: int = Field(..., alias="reorderAlertCount")
    slow_moving_sku_count: int = Field(..., alias="slowMovingSkuCount")

    model_config = ConfigDict(populate_by_name=True)


class AnalyticsBriefResponse(BaseModel):
    period_days: int = Field(..., alias="periodDays")
    currency: str
    focus: str
    brief: AnalyticsBriefPayload
    grounded_context: AnalyticsBriefGroundedContext = Field(..., alias="groundedContext")
    provider: str
    model: str
    total_tokens: int = Field(..., alias="totalTokens")
    estimated_cost_usd: Decimal = Field(..., alias="estimatedCostUsd")
    latency_ms: int = Field(..., alias="latencyMs")
    usage_log_id: uuid.UUID = Field(..., alias="usageLogId")

    model_config = ConfigDict(populate_by_name=True)


class ProductCopyRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    category_name: Optional[str] = Field(None, max_length=120, alias="categoryName")
    base_price: Optional[Decimal] = Field(None, ge=Decimal("0"), alias="basePrice")
    currency: Optional[str] = Field(None, min_length=3, max_length=3)
    existing_description: Optional[str] = Field(
        None, max_length=2500, alias="existingDescription"
    )
    key_features: Optional[str] = Field(None, max_length=1000, alias="keyFeatures")
    target_audience: Optional[str] = Field(None, max_length=300, alias="targetAudience")
    tone: Literal["professional", "playful", "luxury", "concise", "persuasive"] = "professional"

    model_config = ConfigDict(populate_by_name=True)


class ProductCopyDraftPayload(BaseModel):
    headline: str = Field(..., min_length=1, max_length=160)
    description: str = Field(..., min_length=1, max_length=3000)
    bullet_highlights: List[str] = Field(..., max_length=8, alias="bulletHighlights")
    seo_title: str = Field(..., min_length=1, max_length=120, alias="seoTitle")
    seo_meta_description: str = Field(
        ..., min_length=1, max_length=240, alias="seoMetaDescription"
    )
    suggested_tags: List[str] = Field(..., max_length=10, alias="suggestedTags")

    model_config = ConfigDict(populate_by_name=True)


class ProductCopyResponse(BaseModel):
    draft: ProductCopyDraftPayload
    applied_automatically: bool = Field(False, alias="appliedAutomatically")
    provider: str
    model: str
    total_tokens: int = Field(..., alias="totalTokens")
    estimated_cost_usd: Decimal = Field(..., alias="estimatedCostUsd")
    latency_ms: int = Field(..., alias="latencyMs")
    usage_log_id: uuid.UUID = Field(..., alias="usageLogId")

    model_config = ConfigDict(populate_by_name=True)
