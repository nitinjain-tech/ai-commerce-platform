import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple, Type, TypeVar

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.client import ResilientAIClient
from app.ai.cost import estimate_cost_usd
from app.ai.exceptions import (
    AIAuthError,
    AIError,
    AIValidationError,
)
from app.ai.registry import SUPPORTED_PROVIDERS, build_provider
from app.ai.safety import hash_prompt_fingerprint
from app.ai.types import (
    AIChatRequest,
    AIChatResponse,
    AIEmbedRequest,
    AIEmbedResponse,
    ModelCatalogEntry,
)
from app.core.config import get_settings
from app.core.errors import (
    BadRequestError,
    ForbiddenError,
    NotFoundError,
    ServiceUnavailableError,
    TooManyRequestsError,
)
from app.core.logging import logger
from app.db.rls import set_tenant_rls_context
from app.domains.ai.models import AIPlatformConfig, AIUsageLog, TenantAIConfig
from app.domains.ai.schemas import (
    AIFeatureUsageItem,
    AIPlatformConfigUpdate,
    AIUsageLogItemRead,
    PlatformAIUsageOverview,
    PlatformTenantUsageItem,
    StoreAIUsageSummary,
    TenantAIConfigUpdate,
    TenantAIStatusRead,
)
from app.domains.auth.models import AuditLog
from app.domains.subscriptions.service import SubscriptionService
from app.domains.tenants.models import Tenant

T = TypeVar("T", bound=BaseModel)


def default_allowed_models() -> List[Dict[str, Any]]:
    """Seeded model allowlist (editable at runtime by Platform Super Admin)."""
    return [
        {
            "provider": "mock",
            "modelId": "mock-chat-v1",
            "displayName": "Mock Chat (CI / Dev)",
            "capability": "chat",
            "inputCostPer1mUsd": "0.00",
            "outputCostPer1mUsd": "0.00",
            "isEnabled": True,
        },
        {
            "provider": "mock",
            "modelId": "mock-embed-v1",
            "displayName": "Mock Embedding (CI / Dev)",
            "capability": "embedding",
            "inputCostPer1mUsd": "0.00",
            "outputCostPer1mUsd": "0.00",
            "isEnabled": True,
        },
        {
            "provider": "gemini",
            "modelId": "gemini-3.5-flash-lite",
            "displayName": "Gemini 3.5 Flash-Lite",
            "capability": "chat",
            "inputCostPer1mUsd": "0.10",
            "outputCostPer1mUsd": "0.40",
            "isEnabled": True,
        },
        {
            "provider": "gemini",
            "modelId": "gemini-3.8-flash",
            "displayName": "Gemini 3.8 Flash",
            "capability": "chat",
            "inputCostPer1mUsd": "0.30",
            "outputCostPer1mUsd": "2.50",
            "isEnabled": True,
        },
        {
            "provider": "gemini",
            "modelId": "gemini-embedding-001",
            "displayName": "Gemini Embedding 001",
            "capability": "embedding",
            "inputCostPer1mUsd": "0.15",
            "outputCostPer1mUsd": "0.00",
            "isEnabled": True,
        },
        {
            "provider": "openai",
            "modelId": "gpt-4o-mini",
            "displayName": "OpenAI GPT-4o mini",
            "capability": "chat",
            "inputCostPer1mUsd": "0.15",
            "outputCostPer1mUsd": "0.60",
            "isEnabled": True,
        },
        {
            "provider": "openai",
            "modelId": "gpt-4.1-mini",
            "displayName": "OpenAI GPT-4.1 mini",
            "capability": "chat",
            "inputCostPer1mUsd": "0.40",
            "outputCostPer1mUsd": "1.60",
            "isEnabled": True,
        },
        {
            "provider": "openai",
            "modelId": "text-embedding-3-small",
            "displayName": "OpenAI Embedding 3 Small",
            "capability": "embedding",
            "inputCostPer1mUsd": "0.02",
            "outputCostPer1mUsd": "0.00",
            "isEnabled": True,
        },
    ]


def _get_active_provider() -> str:
    """Single active LLM provider for the entire platform, controlled by root .env AI_PROVIDER."""
    raw = (get_settings().AI_PROVIDER or "mock").strip().lower()
    if raw not in SUPPORTED_PROVIDERS:
        raise BadRequestError(
            detail=f"Unsupported AI_PROVIDER '{raw}'. Supported: {', '.join(SUPPORTED_PROVIDERS)}."
        )
    return raw


def _provider_default_models(
    provider: str, catalog: List[ModelCatalogEntry]
) -> Tuple[str, str]:
    """Resolve safe default (chat_model, embedding_model) for the active provider."""
    settings = get_settings()
    if provider == "gemini":
        preferred_chat, preferred_embed = (
            settings.AI_DEFAULT_CHAT_MODEL,
            settings.AI_DEFAULT_EMBEDDING_MODEL,
        )
        fallback_chat, fallback_embed = "gemini-3.5-flash-lite", "gemini-embedding-001"
    elif provider == "openai":
        preferred_chat, preferred_embed = (
            settings.AI_DEFAULT_CHAT_MODEL,
            settings.AI_DEFAULT_EMBEDDING_MODEL,
        )
        fallback_chat, fallback_embed = "gpt-4o-mini", "text-embedding-3-small"
    else:
        preferred_chat, preferred_embed = "mock-chat-v1", "mock-embed-v1"
        fallback_chat, fallback_embed = "mock-chat-v1", "mock-embed-v1"

    chat_model = (
        preferred_chat
        if _find_allowed_model(catalog, provider, preferred_chat, "chat")
        else fallback_chat
    )
    embed_model = (
        preferred_embed
        if _find_allowed_model(catalog, provider, preferred_embed, "embedding")
        else fallback_embed
    )
    return chat_model, embed_model


def merge_catalog_with_defaults(raw_entries: List[Dict[str, Any]]) -> List[ModelCatalogEntry]:
    """Keep any existing DB catalog entries and append newly supported default provider models."""
    existing = _parse_catalog(raw_entries) if raw_entries else []
    seen = {(e.provider.lower(), e.model_id, e.capability) for e in existing}
    for entry in _parse_catalog(default_allowed_models()):
        key = (entry.provider.lower(), entry.model_id, entry.capability)
        if key not in seen:
            existing.append(entry)
    return existing


@dataclass
class EffectiveAIConfig:
    tenant_id: uuid.UUID
    tenant_slug: str
    tenant_name: str
    is_entitled: bool
    block_code: Optional[str]
    block_reason: Optional[str]
    globally_enabled: bool
    plan_code: str
    plan_name: str
    is_paid_plan: bool
    plan_allows_ai: bool
    subscription_status: str
    tenant_ai_enabled: bool
    chat_provider: str
    chat_model: str
    embedding_provider: str
    embedding_model: str
    embedding_dimensions: int
    temperature: float
    max_output_tokens: int
    monthly_token_quota: int
    tokens_used_this_month: int
    tokens_remaining: int
    chat_model_entry: Optional[ModelCatalogEntry]
    embedding_model_entry: Optional[ModelCatalogEntry]
    override_monthly_token_budget: Optional[int]
    override_chat_provider: Optional[str]
    override_chat_model: Optional[str]
    override_embedding_provider: Optional[str]
    override_embedding_model: Optional[str]

    def to_tenant_status_read(self) -> TenantAIStatusRead:
        return TenantAIStatusRead(
            tenant_id=self.tenant_id,
            tenant_slug=self.tenant_slug,
            tenant_name=self.tenant_name,
            is_entitled=self.is_entitled,
            block_reason=self.block_reason,
            block_code=self.block_code,
            globally_enabled=self.globally_enabled,
            plan_code=self.plan_code,
            plan_name=self.plan_name,
            is_paid_plan=self.is_paid_plan,
            plan_allows_ai=self.plan_allows_ai,
            subscription_status=self.subscription_status,
            tenant_ai_enabled=self.tenant_ai_enabled,
            effective_chat_provider=self.chat_provider,
            effective_chat_model=self.chat_model,
            effective_embedding_provider=self.embedding_provider,
            effective_embedding_model=self.embedding_model,
            embedding_dimensions=self.embedding_dimensions,
            effective_temperature=self.temperature,
            effective_max_output_tokens=self.max_output_tokens,
            monthly_token_quota=self.monthly_token_quota,
            tokens_used_this_month=self.tokens_used_this_month,
            tokens_remaining=self.tokens_remaining,
            override_monthly_token_budget=self.override_monthly_token_budget,
            override_chat_provider=self.override_chat_provider,
            override_chat_model=self.override_chat_model,
            override_embedding_provider=self.override_embedding_provider,
            override_embedding_model=self.override_embedding_model,
        )


def _parse_catalog(raw_entries: List[Dict[str, Any]]) -> List[ModelCatalogEntry]:
    return [ModelCatalogEntry.model_validate(entry) for entry in raw_entries]


def _serialize_catalog(entries: List[ModelCatalogEntry]) -> List[Dict[str, Any]]:
    return [entry.model_dump(mode="json", by_alias=True) for entry in entries]


def _find_allowed_model(
    catalog: List[ModelCatalogEntry],
    provider: str,
    model_id: str,
    capability: str,
) -> Optional[ModelCatalogEntry]:
    p_norm = (provider or "").strip().lower()
    m_norm = (model_id or "").strip()
    for entry in catalog:
        if (
            entry.is_enabled
            and entry.provider.lower() == p_norm
            and entry.model_id == m_norm
            and entry.capability == capability
        ):
            return entry
    return None


def _validate_model_selection(
    catalog: List[ModelCatalogEntry],
    provider: str,
    model_id: str,
    capability: str,
    label: str,
) -> ModelCatalogEntry:
    p_norm = (provider or "").strip().lower()
    if p_norm not in SUPPORTED_PROVIDERS:
        raise BadRequestError(
            detail=f"Unsupported provider '{provider}' for {label}. Supported: {', '.join(SUPPORTED_PROVIDERS)}."
        )
    active_provider = _get_active_provider()
    if p_norm != active_provider:
        raise BadRequestError(
            detail=(
                f"Active platform provider is '{active_provider}'. "
                f"To switch to '{p_norm}', update AI_PROVIDER={p_norm} in root .env and restart the API."
            )
        )
    entry = _find_allowed_model(catalog, p_norm, model_id, capability)
    if not entry:
        raise BadRequestError(
            detail=(
                f"Model '{p_norm}/{model_id}' is not enabled in the platform "
                f"allowlist for capability '{capability}'."
            )
        )
    return entry


def _current_month_start_utc() -> datetime:
    now = datetime.now(timezone.utc)
    return datetime(now.year, now.month, 1, tzinfo=timezone.utc)


def _serialize_platform_config(cfg: AIPlatformConfig) -> Dict[str, Any]:
    return {
        "ai_globally_enabled": cfg.ai_globally_enabled,
        "default_chat_provider": cfg.default_chat_provider,
        "default_chat_model": cfg.default_chat_model,
        "default_embedding_provider": cfg.default_embedding_provider,
        "default_embedding_model": cfg.default_embedding_model,
        "embedding_dimensions": cfg.embedding_dimensions,
        "allowed_models_count": len(cfg.allowed_models or []),
    }


def _aggregate_features(rows: List[AIUsageLog]) -> List[AIFeatureUsageItem]:
    buckets: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        b = buckets.setdefault(
            row.feature,
            {
                "requests": 0,
                "errors": 0,
                "tokens": 0,
                "cost": Decimal("0.000000"),
                "latency_sum": 0,
            },
        )
        b["requests"] += 1
        if row.status != "success":
            b["errors"] += 1
        b["tokens"] += int(row.total_tokens or 0)
        b["cost"] += row.estimated_cost_usd or Decimal("0.000000")
        b["latency_sum"] += int(row.latency_ms or 0)

    items = [
        AIFeatureUsageItem(
            feature=feat,
            requests_count=vals["requests"],
            error_count=vals["errors"],
            total_tokens=vals["tokens"],
            estimated_cost_usd=vals["cost"].quantize(Decimal("0.000001")),
            avg_latency_ms=(vals["latency_sum"] // vals["requests"]) if vals["requests"] else 0,
        )
        for feat, vals in buckets.items()
    ]
    items.sort(key=lambda i: i.total_tokens, reverse=True)
    return items


class AIEntitlementService:
    @staticmethod
    async def get_or_create_platform_config(session: AsyncSession) -> AIPlatformConfig:
        cfg = (
            await session.execute(
                select(AIPlatformConfig).where(AIPlatformConfig.singleton_key == "default")
            )
        ).scalar_one_or_none()
        if cfg:
            return cfg

        settings = get_settings()
        provider = _get_active_provider()
        catalog = _parse_catalog(default_allowed_models())
        chat_model, embed_model = _provider_default_models(provider, catalog)

        cfg = AIPlatformConfig(
            singleton_key="default",
            ai_globally_enabled=True,
            default_chat_provider=provider,
            default_chat_model=chat_model,
            default_embedding_provider=provider,
            default_embedding_model=embed_model,
            embedding_dimensions=settings.AI_EMBEDDING_DIMENSIONS,
            allowed_models=default_allowed_models(),
        )
        session.add(cfg)
        await session.flush()
        return cfg

    @staticmethod
    async def update_platform_config(
        session: AsyncSession,
        data: AIPlatformConfigUpdate,
        actor_user_id: uuid.UUID,
    ) -> AIPlatformConfig:
        await set_tenant_rls_context(session, is_platform_admin=True)
        cfg = await AIEntitlementService.get_or_create_platform_config(session)
        before = _serialize_platform_config(cfg)

        next_catalog = (
            data.allowed_models
            if data.allowed_models is not None
            else merge_catalog_with_defaults(cfg.allowed_models or [])
        )
        if not next_catalog:
            raise BadRequestError(detail="Platform allowed models catalog cannot be empty.")

        next_chat_provider = (
            data.default_chat_provider.strip().lower()
            if data.default_chat_provider is not None
            else cfg.default_chat_provider
        )
        next_chat_model = (
            data.default_chat_model.strip()
            if data.default_chat_model is not None
            else cfg.default_chat_model
        )
        next_embed_provider = (
            data.default_embedding_provider.strip().lower()
            if data.default_embedding_provider is not None
            else cfg.default_embedding_provider
        )
        next_embed_model = (
            data.default_embedding_model.strip()
            if data.default_embedding_model is not None
            else cfg.default_embedding_model
        )

        # Validate merged defaults against merged allowlist before committing any change
        _validate_model_selection(
            next_catalog, next_chat_provider, next_chat_model, "chat", "default chat model"
        )
        _validate_model_selection(
            next_catalog,
            next_embed_provider,
            next_embed_model,
            "embedding",
            "default embedding model",
        )

        if data.ai_globally_enabled is not None:
            cfg.ai_globally_enabled = data.ai_globally_enabled
        cfg.default_chat_provider = next_chat_provider
        cfg.default_chat_model = next_chat_model
        cfg.default_embedding_provider = next_embed_provider
        cfg.default_embedding_model = next_embed_model
        if data.embedding_dimensions is not None:
            cfg.embedding_dimensions = data.embedding_dimensions
        if data.allowed_models is not None:
            cfg.allowed_models = _serialize_catalog(next_catalog)
        cfg.updated_by_id = actor_user_id

        session.add(
            AuditLog(
                tenant_id=None,
                user_id=actor_user_id,
                action="platform.ai_config_updated",
                resource_type="ai_platform_config",
                resource_id=str(cfg.id),
                details={"before": before, "after": _serialize_platform_config(cfg)},
            )
        )
        await session.flush()
        return cfg

    @staticmethod
    async def get_tenant_ai_config(
        session: AsyncSession, tenant_id: uuid.UUID
    ) -> Optional[TenantAIConfig]:
        await set_tenant_rls_context(session, tenant_id=tenant_id)
        return (
            await session.execute(
                select(TenantAIConfig).where(TenantAIConfig.tenant_id == tenant_id)
            )
        ).scalar_one_or_none()

    @staticmethod
    async def update_tenant_ai_config(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        data: TenantAIConfigUpdate,
        actor_user_id: uuid.UUID,
    ) -> TenantAIStatusRead:
        await set_tenant_rls_context(session, is_platform_admin=True)
        tenant = (
            await session.execute(select(Tenant).where(Tenant.id == tenant_id))
        ).scalar_one_or_none()
        if not tenant:
            raise NotFoundError(detail="Tenant not found.")

        platform_cfg = await AIEntitlementService.get_or_create_platform_config(session)
        catalog = _parse_catalog(platform_cfg.allowed_models or default_allowed_models())

        tenant_cfg = (
            await session.execute(
                select(TenantAIConfig).where(TenantAIConfig.tenant_id == tenant_id)
            )
        ).scalar_one_or_none()
        if not tenant_cfg:
            tenant_cfg = TenantAIConfig(tenant_id=tenant_id)
            session.add(tenant_cfg)
            await session.flush()

        before = {
            "ai_enabled": tenant.ai_enabled,
            "monthly_token_budget": tenant_cfg.monthly_token_budget,
            "chat_provider": tenant_cfg.chat_provider,
            "chat_model": tenant_cfg.chat_model,
            "embedding_provider": tenant_cfg.embedding_provider,
            "embedding_model": tenant_cfg.embedding_model,
            "temperature": str(tenant_cfg.temperature) if tenant_cfg.temperature is not None else None,
            "max_output_tokens": tenant_cfg.max_output_tokens,
        }

        fields_set = data.model_fields_set
        if "ai_enabled" in fields_set and data.ai_enabled is not None:
            tenant.ai_enabled = data.ai_enabled
        if "monthly_token_budget" in fields_set:
            tenant_cfg.monthly_token_budget = data.monthly_token_budget
        if "temperature" in fields_set:
            tenant_cfg.temperature = data.temperature
        if "max_output_tokens" in fields_set:
            tenant_cfg.max_output_tokens = data.max_output_tokens

        # Handle chat override validation (allow explicit null to reset to inherit)
        if "chat_provider" in fields_set or "chat_model" in fields_set:
            new_cp = (
                (data.chat_provider.strip().lower() if data.chat_provider else None)
                if "chat_provider" in fields_set
                else tenant_cfg.chat_provider
            )
            new_cm = (
                (data.chat_model.strip() if data.chat_model else None)
                if "chat_model" in fields_set
                else tenant_cfg.chat_model
            )
            if (new_cp is None) != (new_cm is None):
                raise BadRequestError(
                    detail="Both chatProvider and chatModel must be set together, or both cleared to null."
                )
            if new_cp and new_cm:
                _validate_model_selection(catalog, new_cp, new_cm, "chat", "tenant chat override")
            tenant_cfg.chat_provider = new_cp
            tenant_cfg.chat_model = new_cm

        if "embedding_provider" in fields_set or "embedding_model" in fields_set:
            new_ep = (
                (data.embedding_provider.strip().lower() if data.embedding_provider else None)
                if "embedding_provider" in fields_set
                else tenant_cfg.embedding_provider
            )
            new_em = (
                (data.embedding_model.strip() if data.embedding_model else None)
                if "embedding_model" in fields_set
                else tenant_cfg.embedding_model
            )
            if (new_ep is None) != (new_em is None):
                raise BadRequestError(
                    detail=(
                        "Both embeddingProvider and embeddingModel must be set together, "
                        "or both cleared to null."
                    )
                )
            if new_ep and new_em:
                _validate_model_selection(
                    catalog, new_ep, new_em, "embedding", "tenant embedding override"
                )
            tenant_cfg.embedding_provider = new_ep
            tenant_cfg.embedding_model = new_em

        tenant_cfg.updated_by_id = actor_user_id

        after = {
            "ai_enabled": tenant.ai_enabled,
            "monthly_token_budget": tenant_cfg.monthly_token_budget,
            "chat_provider": tenant_cfg.chat_provider,
            "chat_model": tenant_cfg.chat_model,
            "embedding_provider": tenant_cfg.embedding_provider,
            "embedding_model": tenant_cfg.embedding_model,
            "temperature": str(tenant_cfg.temperature) if tenant_cfg.temperature is not None else None,
            "max_output_tokens": tenant_cfg.max_output_tokens,
        }

        session.add(
            AuditLog(
                tenant_id=tenant_id,
                user_id=actor_user_id,
                action="platform.tenant_ai_config_updated",
                resource_type="tenant_ai_config",
                resource_id=str(tenant_cfg.id),
                details={"before": before, "after": after},
            )
        )
        await session.flush()

        effective = await AIEntitlementService.resolve_effective_config(session, tenant_id)
        return effective.to_tenant_status_read()

    @staticmethod
    async def get_current_month_tokens(session: AsyncSession, tenant_id: uuid.UUID) -> int:
        await set_tenant_rls_context(session, tenant_id=tenant_id)
        month_start = _current_month_start_utc()
        total = (
            await session.execute(
                select(func.coalesce(func.sum(AIUsageLog.total_tokens), 0)).where(
                    AIUsageLog.tenant_id == tenant_id,
                    AIUsageLog.created_at >= month_start,
                )
            )
        ).scalar_one()
        return int(total or 0)

    @staticmethod
    async def resolve_effective_config(
        session: AsyncSession, tenant_id: uuid.UUID
    ) -> EffectiveAIConfig:
        settings = get_settings()
        tenant = (
            await session.execute(select(Tenant).where(Tenant.id == tenant_id))
        ).scalar_one_or_none()
        if not tenant:
            raise NotFoundError(detail="Store not found.")

        platform_cfg = await AIEntitlementService.get_or_create_platform_config(session)
        catalog = merge_catalog_with_defaults(platform_cfg.allowed_models or [])
        sub = await SubscriptionService.get_or_provision_subscription(session, tenant_id)
        plan = sub.plan
        tenant_cfg = await AIEntitlementService.get_tenant_ai_config(session, tenant_id)
        used_tokens = await AIEntitlementService.get_current_month_tokens(session, tenant_id)

        is_paid_plan = plan.monthly_price > 0 or plan.yearly_price > 0
        sub_active = sub.status in ("active", "trialing")

        monthly_quota = (
            tenant_cfg.monthly_token_budget
            if (tenant_cfg and tenant_cfg.monthly_token_budget is not None)
            else int(plan.ai_monthly_token_quota or 0)
        )
        tokens_remaining = max(monthly_quota - used_tokens, 0)

        # Single-active-provider rule: AI_PROVIDER in .env (+ restart) is always authoritative.
        active_provider = _get_active_provider()
        env_chat_default, env_embed_default = _provider_default_models(active_provider, catalog)

        chat_provider = active_provider
        if (
            tenant_cfg
            and tenant_cfg.chat_provider
            and tenant_cfg.chat_provider.lower() == active_provider
            and tenant_cfg.chat_model
        ):
            chat_model = tenant_cfg.chat_model
        elif platform_cfg.default_chat_provider.lower() == active_provider:
            chat_model = platform_cfg.default_chat_model
        else:
            chat_model = env_chat_default

        embed_provider = active_provider
        if (
            tenant_cfg
            and tenant_cfg.embedding_provider
            and tenant_cfg.embedding_provider.lower() == active_provider
            and tenant_cfg.embedding_model
        ):
            embed_model = tenant_cfg.embedding_model
        elif platform_cfg.default_embedding_provider.lower() == active_provider:
            embed_model = platform_cfg.default_embedding_model
        else:
            embed_model = env_embed_default
        temperature = (
            float(tenant_cfg.temperature)
            if (tenant_cfg and tenant_cfg.temperature is not None)
            else 0.2
        )
        max_output_tokens = (
            int(tenant_cfg.max_output_tokens)
            if (tenant_cfg and tenant_cfg.max_output_tokens is not None)
            else int(settings.AI_DEFAULT_MAX_OUTPUT_TOKENS)
        )

        # 4-layer fail-closed entitlement resolution
        block_code: Optional[str] = None
        block_reason: Optional[str] = None

        if not platform_cfg.ai_globally_enabled:
            block_code = "ai_globally_disabled"
            block_reason = "AI capabilities are temporarily disabled across the platform."
        elif not sub_active:
            block_code = "subscription_inactive"
            block_reason = (
                f"Store subscription is '{sub.status}'. Renew your paid plan to use AI features."
            )
        elif not is_paid_plan or not plan.allow_ai:
            block_code = "plan_upgrade_required"
            block_reason = (
                f"AI features are only included on paid plans with AI access. "
                f"Current plan '{plan.name}' does not include AI capabilities."
            )
        elif not tenant.ai_enabled:
            block_code = "tenant_ai_disabled"
            block_reason = (
                "AI features have not been enabled for this store yet. "
                "Contact Platform Super Admin to enable AI access."
            )
        elif monthly_quota <= 0 or used_tokens >= monthly_quota:
            block_code = "quota_exceeded"
            block_reason = (
                f"Monthly AI token quota exhausted ({used_tokens:,} / {monthly_quota:,} tokens). "
                "Upgrade your plan or request a higher quota."
            )

        return EffectiveAIConfig(
            tenant_id=tenant.id,
            tenant_slug=tenant.slug,
            tenant_name=tenant.name,
            is_entitled=(block_code is None),
            block_code=block_code,
            block_reason=block_reason,
            globally_enabled=platform_cfg.ai_globally_enabled,
            plan_code=plan.code,
            plan_name=plan.name,
            is_paid_plan=is_paid_plan,
            plan_allows_ai=plan.allow_ai,
            subscription_status=sub.status,
            tenant_ai_enabled=tenant.ai_enabled,
            chat_provider=chat_provider,
            chat_model=chat_model,
            embedding_provider=embed_provider,
            embedding_model=embed_model,
            embedding_dimensions=platform_cfg.embedding_dimensions,
            temperature=temperature,
            max_output_tokens=max_output_tokens,
            monthly_token_quota=monthly_quota,
            tokens_used_this_month=used_tokens,
            tokens_remaining=tokens_remaining,
            chat_model_entry=_find_allowed_model(catalog, chat_provider, chat_model, "chat"),
            embedding_model_entry=_find_allowed_model(
                catalog, embed_provider, embed_model, "embedding"
            ),
            override_monthly_token_budget=tenant_cfg.monthly_token_budget if tenant_cfg else None,
            override_chat_provider=tenant_cfg.chat_provider if tenant_cfg else None,
            override_chat_model=tenant_cfg.chat_model if tenant_cfg else None,
            override_embedding_provider=tenant_cfg.embedding_provider if tenant_cfg else None,
            override_embedding_model=tenant_cfg.embedding_model if tenant_cfg else None,
        )

    @staticmethod
    def assert_entitled(effective: EffectiveAIConfig, capability: str = "chat") -> None:
        if effective.is_entitled:
            if capability == "chat" and effective.chat_model_entry is None:
                raise ServiceUnavailableError(
                    detail=(
                        f"Configured chat model '{effective.chat_provider}/{effective.chat_model}' "
                        "is currently disabled in the platform model catalog."
                    )
                )
            if capability == "embedding" and effective.embedding_model_entry is None:
                raise ServiceUnavailableError(
                    detail=(
                        f"Configured embedding model '{effective.embedding_provider}/{effective.embedding_model}' "
                        "is currently disabled in the platform model catalog."
                    )
                )
            return

        if effective.block_code == "ai_globally_disabled":
            raise ServiceUnavailableError(detail=effective.block_reason)
        if effective.block_code == "quota_exceeded":
            raise TooManyRequestsError(detail=effective.block_reason)
        raise ForbiddenError(detail=effective.block_reason)

    @staticmethod
    async def list_all_tenant_statuses(session: AsyncSession) -> List[TenantAIStatusRead]:
        await set_tenant_rls_context(session, is_platform_admin=True)
        tenants = list(
            (await session.execute(select(Tenant).order_by(Tenant.name.asc()))).scalars().all()
        )
        statuses: List[TenantAIStatusRead] = []
        for t in tenants:
            eff = await AIEntitlementService.resolve_effective_config(session, t.id)
            statuses.append(eff.to_tenant_status_read())
        return statuses


class AIGatewayService:
    """
    Single mandatory chokepoint for every LLM and embedding invocation across DhanDesk.
    Enforces the 4-layer gate, executes via ResilientAIClient, estimates cost, and
    persists an append-only AIUsageLog row for both successes and failures.
    """

    @staticmethod
    async def _log_usage(
        session: AsyncSession,
        *,
        tenant_id: uuid.UUID,
        user_id: Optional[uuid.UUID],
        feature: str,
        operation: str,
        provider: str,
        model: str,
        status: str,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        total_tokens: int = 0,
        estimated_cost_usd: Decimal = Decimal("0.000000"),
        latency_ms: int = 0,
        error_code: Optional[str] = None,
        request_id: Optional[str] = None,
        prompt_hash: Optional[str] = None,
        extra_metadata: Optional[Dict[str, Any]] = None,
        commit_immediately: bool = False,
    ) -> AIUsageLog:
        await set_tenant_rls_context(session, tenant_id=tenant_id)
        log = AIUsageLog(
            tenant_id=tenant_id,
            user_id=user_id,
            feature=feature,
            operation=operation,
            provider=provider,
            model=model,
            status=status,
            error_code=error_code,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            estimated_cost_usd=estimated_cost_usd,
            latency_ms=latency_ms,
            request_id=request_id,
            prompt_hash=prompt_hash,
            extra_metadata=extra_metadata,
        )
        session.add(log)
        await session.flush()
        if commit_immediately:
            await session.commit()
        return log

    @staticmethod
    async def generate(
        session: AsyncSession,
        *,
        tenant_id: uuid.UUID,
        feature: str,
        request: AIChatRequest,
        user_id: Optional[uuid.UUID] = None,
        request_id: Optional[str] = None,
        response_model: Optional[Type[T]] = None,
    ) -> Tuple[AIChatResponse, Optional[T], AIUsageLog]:
        effective = await AIEntitlementService.resolve_effective_config(session, tenant_id)
        AIEntitlementService.assert_entitled(effective, capability="chat")

        settings = get_settings()
        provider = build_provider(effective.chat_provider, settings)
        client = ResilientAIClient(provider, max_retries=settings.AI_MAX_RETRIES)

        resolved_request = request.model_copy(
            update={
                "model": effective.chat_model,
                "temperature": request.temperature
                if "temperature" in request.model_fields_set
                else effective.temperature,
                "max_output_tokens": min(request.max_output_tokens, effective.max_output_tokens)
                if "max_output_tokens" in request.model_fields_set
                else effective.max_output_tokens,
            }
        )
        prompt_hash = hash_prompt_fingerprint(
            " ".join(m.content for m in resolved_request.messages)
        )

        try:
            parsed_obj: Optional[T] = None
            if response_model is not None:
                parsed_obj, response = await client.generate_structured(
                    resolved_request, response_model
                )
            else:
                response = await client.generate(resolved_request)
        except AIError as exc:
            logger.warning(
                f"AI generate failed tenant={tenant_id} feature={feature} "
                f"provider={effective.chat_provider} model={effective.chat_model} code={exc.code}: {exc.message}"
            )
            await AIGatewayService._log_usage(
                session,
                tenant_id=tenant_id,
                user_id=user_id,
                feature=feature,
                operation="chat",
                provider=effective.chat_provider,
                model=effective.chat_model,
                status="error",
                error_code=exc.code,
                request_id=request_id,
                prompt_hash=prompt_hash,
                commit_immediately=True,
            )
            if isinstance(exc, AIAuthError):
                raise ServiceUnavailableError(
                    detail="AI provider credentials are not configured on the server."
                ) from exc
            if isinstance(exc, AIValidationError):
                raise ServiceUnavailableError(
                    detail="AI returned an invalid structured response. Please try again."
                ) from exc
            raise ServiceUnavailableError(
                detail="AI service is temporarily unavailable. Please try again shortly."
            ) from exc

        cost_usd = estimate_cost_usd(
            response.usage.prompt_tokens,
            response.usage.completion_tokens,
            effective.chat_model_entry,
        )
        usage_log = await AIGatewayService._log_usage(
            session,
            tenant_id=tenant_id,
            user_id=user_id,
            feature=feature,
            operation="chat",
            provider=response.provider,
            model=response.model,
            status="success",
            prompt_tokens=response.usage.prompt_tokens,
            completion_tokens=response.usage.completion_tokens,
            total_tokens=response.usage.total_tokens,
            estimated_cost_usd=cost_usd,
            latency_ms=response.latency_ms,
            request_id=request_id,
            prompt_hash=prompt_hash,
            extra_metadata={"usage_estimated": response.usage.usage_estimated},
        )
        return response, parsed_obj, usage_log

    @staticmethod
    async def embed(
        session: AsyncSession,
        *,
        tenant_id: uuid.UUID,
        feature: str,
        texts: List[str],
        task_type: Optional[str] = None,
        user_id: Optional[uuid.UUID] = None,
        request_id: Optional[str] = None,
    ) -> Tuple[AIEmbedResponse, AIUsageLog]:
        effective = await AIEntitlementService.resolve_effective_config(session, tenant_id)
        AIEntitlementService.assert_entitled(effective, capability="embedding")

        settings = get_settings()
        provider = build_provider(effective.embedding_provider, settings)
        client = ResilientAIClient(provider, max_retries=settings.AI_MAX_RETRIES)

        embed_request = AIEmbedRequest(
            model=effective.embedding_model,
            texts=texts,
            dimensions=effective.embedding_dimensions,
            task_type=task_type,
        )
        prompt_hash = hash_prompt_fingerprint("||".join(texts))

        try:
            response = await client.embed(embed_request)
        except AIError as exc:
            logger.warning(
                f"AI embed failed tenant={tenant_id} feature={feature} "
                f"provider={effective.embedding_provider} model={effective.embedding_model} code={exc.code}: {exc.message}"
            )
            await AIGatewayService._log_usage(
                session,
                tenant_id=tenant_id,
                user_id=user_id,
                feature=feature,
                operation="embedding",
                provider=effective.embedding_provider,
                model=effective.embedding_model,
                status="error",
                error_code=exc.code,
                request_id=request_id,
                prompt_hash=prompt_hash,
                commit_immediately=True,
            )
            raise ServiceUnavailableError(
                detail="AI embedding service is temporarily unavailable."
            ) from exc

        cost_usd = estimate_cost_usd(
            response.usage.prompt_tokens,
            0,
            effective.embedding_model_entry,
        )
        usage_log = await AIGatewayService._log_usage(
            session,
            tenant_id=tenant_id,
            user_id=user_id,
            feature=feature,
            operation="embedding",
            provider=response.provider,
            model=response.model,
            status="success",
            prompt_tokens=response.usage.prompt_tokens,
            completion_tokens=0,
            total_tokens=response.usage.total_tokens,
            estimated_cost_usd=cost_usd,
            latency_ms=response.latency_ms,
            request_id=request_id,
            prompt_hash=prompt_hash,
            extra_metadata={
                "texts_count": len(texts),
                "dimensions": response.dimensions,
                "usage_estimated": response.usage.usage_estimated,
            },
        )
        return response, usage_log

    @staticmethod
    async def get_tenant_usage_summary(
        session: AsyncSession, tenant_id: uuid.UUID, days: int = 30
    ) -> StoreAIUsageSummary:
        await set_tenant_rls_context(session, tenant_id=tenant_id)
        effective = await AIEntitlementService.resolve_effective_config(session, tenant_id)
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        rows = list(
            (
                await session.execute(
                    select(AIUsageLog).where(
                        AIUsageLog.tenant_id == tenant_id,
                        AIUsageLog.created_at >= cutoff,
                    )
                )
            )
            .scalars()
            .all()
        )
        total_requests = len(rows)
        total_errors = sum(1 for r in rows if r.status != "success")
        prompt_tokens = sum(int(r.prompt_tokens or 0) for r in rows)
        completion_tokens = sum(int(r.completion_tokens or 0) for r in rows)
        total_tokens = sum(int(r.total_tokens or 0) for r in rows)
        total_cost = sum(
            (r.estimated_cost_usd or Decimal("0.000000") for r in rows),
            Decimal("0.000000"),
        )
        avg_latency = (
            sum(int(r.latency_ms or 0) for r in rows) // total_requests if total_requests else 0
        )

        return StoreAIUsageSummary(
            period_days=days,
            requests_count=total_requests,
            error_count=total_errors,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            estimated_cost_usd=total_cost.quantize(Decimal("0.000001")),
            avg_latency_ms=avg_latency,
            tokens_used_this_month=effective.tokens_used_this_month,
            monthly_token_quota=effective.monthly_token_quota,
            tokens_remaining=effective.tokens_remaining,
            by_feature=_aggregate_features(rows),
        )

    @staticmethod
    async def get_platform_usage_overview(
        session: AsyncSession, days: int = 30
    ) -> PlatformAIUsageOverview:
        await set_tenant_rls_context(session, is_platform_admin=True)
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        rows = list(
            (
                await session.execute(
                    select(AIUsageLog).where(AIUsageLog.created_at >= cutoff)
                )
            )
            .scalars()
            .all()
        )
        tenants = {
            t.id: t
            for t in (await session.execute(select(Tenant))).scalars().all()
        }

        tenant_buckets: Dict[uuid.UUID, Dict[str, Any]] = {}
        for row in rows:
            b = tenant_buckets.setdefault(
                row.tenant_id,
                {"requests": 0, "errors": 0, "tokens": 0, "cost": Decimal("0.000000")},
            )
            b["requests"] += 1
            if row.status != "success":
                b["errors"] += 1
            b["tokens"] += int(row.total_tokens or 0)
            b["cost"] += row.estimated_cost_usd or Decimal("0.000000")

        by_tenant = [
            PlatformTenantUsageItem(
                tenant_id=tid,
                tenant_slug=tenants[tid].slug if tid in tenants else "unknown",
                tenant_name=tenants[tid].name if tid in tenants else "Unknown",
                requests_count=vals["requests"],
                error_count=vals["errors"],
                total_tokens=vals["tokens"],
                estimated_cost_usd=vals["cost"].quantize(Decimal("0.000001")),
            )
            for tid, vals in tenant_buckets.items()
        ]
        by_tenant.sort(key=lambda t: t.total_tokens, reverse=True)

        total_requests = len(rows)
        total_errors = sum(1 for r in rows if r.status != "success")
        total_tokens = sum(int(r.total_tokens or 0) for r in rows)
        total_cost = sum(
            (r.estimated_cost_usd or Decimal("0.000000") for r in rows),
            Decimal("0.000000"),
        )
        avg_latency = (
            sum(int(r.latency_ms or 0) for r in rows) // total_requests if total_requests else 0
        )

        return PlatformAIUsageOverview(
            period_days=days,
            total_requests=total_requests,
            total_errors=total_errors,
            total_tokens=total_tokens,
            estimated_cost_usd=total_cost.quantize(Decimal("0.000001")),
            avg_latency_ms=avg_latency,
            by_feature=_aggregate_features(rows),
            by_tenant=by_tenant,
        )

    @staticmethod
    async def list_platform_usage_logs(
        session: AsyncSession,
        *,
        status: Optional[str] = None,
        feature: Optional[str] = None,
        limit: int = 25,
    ) -> List[AIUsageLogItemRead]:
        await set_tenant_rls_context(session, is_platform_admin=True)
        stmt = select(AIUsageLog).order_by(AIUsageLog.created_at.desc()).limit(max(1, min(limit, 100)))
        if status:
            stmt = stmt.where(AIUsageLog.status == status.strip().lower())
        if feature:
            stmt = stmt.where(AIUsageLog.feature == feature.strip())

        rows = list((await session.execute(stmt)).scalars().all())
        tenants = {
            t.id: t.slug for t in (await session.execute(select(Tenant.id, Tenant.slug))).all()
        }
        return [
            AIUsageLogItemRead(
                id=row.id,
                tenant_id=row.tenant_id,
                tenant_slug=tenants.get(row.tenant_id, "unknown"),
                feature=row.feature,
                operation=row.operation,
                provider=row.provider,
                model=row.model,
                status=row.status,
                error_code=row.error_code,
                prompt_tokens=int(row.prompt_tokens or 0),
                completion_tokens=int(row.completion_tokens or 0),
                total_tokens=int(row.total_tokens or 0),
                estimated_cost_usd=row.estimated_cost_usd or Decimal("0.000000"),
                latency_ms=int(row.latency_ms or 0),
                request_id=row.request_id,
                created_at=row.created_at,
            )
            for row in rows
        ]
