import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, Header, Path, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.types import AIChatRequest, AIMessage
from app.auth.dependencies import (
    get_optional_current_user,
    require_platform_admin,
    require_store_role,
)
from app.core.config import get_settings
from app.core.errors import BadRequestError, NotFoundError
from app.db.session import get_db_session
from app.domains.ai.assistant import ShoppingAssistantService
from app.domains.ai.copilot import AICopilotService
from app.domains.ai.schemas import (
    AIPingRequest,
    AIPingResponse,
    AIPlatformConfigRead,
    AIPlatformConfigUpdate,
    AIUsageLogItemRead,
    AnalyticsBriefRequest,
    AnalyticsBriefResponse,
    ConversationHistoryRead,
    PlatformAIUsageOverview,
    ProductCopyRequest,
    ProductCopyResponse,
    SearchIndexStatusRead,
    SearchReindexRequest,
    SearchReindexResponse,
    StoreAIStatusRead,
    StoreAIUsageSummary,
    StorefrontAIStatusRead,
    StorefrontChatRequest,
    StorefrontChatResponse,
    TenantAIConfigUpdate,
    TenantAIStatusRead,
)
from app.domains.ai.search import AISearchService
from app.domains.ai.service import (
    AIEntitlementService,
    AIGatewayService,
    _get_active_provider,
    _provider_default_models,
    merge_catalog_with_defaults,
)
from app.domains.auth.models import User
from app.domains.tenants.service import TenantService
from app.tenants.context import get_tenant_context

platform_router = APIRouter(prefix="/platform/ai", tags=["Platform AI Admin"])
admin_router = APIRouter(
    prefix="/admin/stores/{storeSlug}/ai",
    tags=["Store Admin AI"],
)
storefront_router = APIRouter(
    prefix="/storefront/ai",
    tags=["Storefront AI Assistant"],
)


def _to_platform_config_read(cfg) -> AIPlatformConfigRead:
    settings = get_settings()
    active_provider = _get_active_provider()
    catalog = merge_catalog_with_defaults(cfg.allowed_models or [])
    env_chat, env_embed = _provider_default_models(active_provider, catalog)
    gemini_ok = bool((settings.GEMINI_API_KEY or "").strip())
    openai_ok = bool((settings.OPENAI_API_KEY or "").strip())
    active_key_ok = (
        True if active_provider == "mock" else gemini_ok if active_provider == "gemini" else openai_ok
    )

    chat_model = (
        cfg.default_chat_model
        if cfg.default_chat_provider.lower() == active_provider
        else env_chat
    )
    embed_model = (
        cfg.default_embedding_model
        if cfg.default_embedding_provider.lower() == active_provider
        else env_embed
    )

    return AIPlatformConfigRead(
        ai_globally_enabled=cfg.ai_globally_enabled,
        active_provider=active_provider,
        active_provider_key_configured=active_key_ok,
        default_chat_provider=active_provider,
        default_chat_model=chat_model,
        default_embedding_provider=active_provider,
        default_embedding_model=embed_model,
        embedding_dimensions=cfg.embedding_dimensions,
        allowed_models=catalog,
        gemini_key_configured=gemini_ok,
        openai_key_configured=openai_ok,
        updated_at=cfg.updated_at,
    )


async def _resolve_store_id(store_slug: str, session: AsyncSession) -> uuid.UUID:
    tenant = await TenantService.get_by_slug(session, store_slug)
    if not tenant:
        raise NotFoundError(detail=f"Store '{store_slug}' not found.")
    return tenant.id


# -----------------------------------------------------------------
# Platform Super Admin endpoints
# -----------------------------------------------------------------
@platform_router.get("/config", response_model=AIPlatformConfigRead)
async def get_platform_ai_config(
    current_user: User = Depends(require_platform_admin),
    session: AsyncSession = Depends(get_db_session),
):
    cfg = await AIEntitlementService.get_or_create_platform_config(session)
    await session.commit()
    return _to_platform_config_read(cfg)


@platform_router.patch("/config", response_model=AIPlatformConfigRead)
async def update_platform_ai_config(
    data: AIPlatformConfigUpdate,
    current_user: User = Depends(require_platform_admin),
    session: AsyncSession = Depends(get_db_session),
):
    cfg = await AIEntitlementService.update_platform_config(
        session, data, actor_user_id=current_user.id
    )
    await session.commit()
    await session.refresh(cfg)
    return _to_platform_config_read(cfg)


@platform_router.get("/tenants", response_model=List[TenantAIStatusRead])
async def list_platform_tenant_ai_statuses(
    current_user: User = Depends(require_platform_admin),
    session: AsyncSession = Depends(get_db_session),
):
    statuses = await AIEntitlementService.list_all_tenant_statuses(session)
    await session.commit()
    return statuses


@platform_router.get("/tenants/{tenantId}", response_model=TenantAIStatusRead)
async def get_platform_tenant_ai_status(
    tenant_id: uuid.UUID = Path(..., alias="tenantId"),
    current_user: User = Depends(require_platform_admin),
    session: AsyncSession = Depends(get_db_session),
):
    effective = await AIEntitlementService.resolve_effective_config(session, tenant_id)
    await session.commit()
    return effective.to_tenant_status_read()


@platform_router.patch("/tenants/{tenantId}", response_model=TenantAIStatusRead)
async def update_platform_tenant_ai_config(
    data: TenantAIConfigUpdate,
    tenant_id: uuid.UUID = Path(..., alias="tenantId"),
    current_user: User = Depends(require_platform_admin),
    session: AsyncSession = Depends(get_db_session),
):
    status = await AIEntitlementService.update_tenant_ai_config(
        session, tenant_id, data, actor_user_id=current_user.id
    )
    await session.commit()
    return status


@platform_router.get("/usage", response_model=PlatformAIUsageOverview)
async def get_platform_ai_usage(
    days: int = Query(default=30, ge=1, le=365),
    current_user: User = Depends(require_platform_admin),
    session: AsyncSession = Depends(get_db_session),
):
    return await AIGatewayService.get_platform_usage_overview(session, days=days)


@platform_router.get("/logs", response_model=List[AIUsageLogItemRead])
async def list_platform_ai_logs(
    status: Optional[str] = Query(default=None, pattern=r"^(success|error|blocked)$"),
    feature: Optional[str] = Query(default=None, max_length=64),
    limit: int = Query(default=25, ge=1, le=100),
    current_user: User = Depends(require_platform_admin),
    session: AsyncSession = Depends(get_db_session),
):
    """Metadata-only invocation log feed for diagnosing latency, errors, and token spikes."""
    return await AIGatewayService.list_platform_usage_logs(
        session, status=status, feature=feature, limit=limit
    )


# -----------------------------------------------------------------
# Store Admin endpoints
# -----------------------------------------------------------------
@admin_router.get("/status", response_model=StoreAIStatusRead)
async def get_store_ai_status(
    store_slug: str = Path(..., alias="storeSlug"),
    current_user: User = Depends(require_store_role(["store_admin", "store_staff"])),
    session: AsyncSession = Depends(get_db_session),
):
    tenant_id = await _resolve_store_id(store_slug, session)
    eff = await AIEntitlementService.resolve_effective_config(session, tenant_id)
    await session.commit()
    return StoreAIStatusRead(
        is_entitled=eff.is_entitled,
        block_reason=eff.block_reason,
        plan_code=eff.plan_code,
        is_paid_plan=eff.is_paid_plan,
        plan_allows_ai=eff.plan_allows_ai,
        tenant_ai_enabled=eff.tenant_ai_enabled,
        active_chat_model=eff.chat_model,
        active_chat_provider=eff.chat_provider,
        monthly_token_quota=eff.monthly_token_quota,
        tokens_used_this_month=eff.tokens_used_this_month,
        tokens_remaining=eff.tokens_remaining,
    )


@admin_router.get("/usage", response_model=StoreAIUsageSummary)
async def get_store_ai_usage(
    days: int = Query(default=30, ge=1, le=365),
    store_slug: str = Path(..., alias="storeSlug"),
    current_user: User = Depends(require_store_role(["store_admin", "store_staff"])),
    session: AsyncSession = Depends(get_db_session),
):
    tenant_id = await _resolve_store_id(store_slug, session)
    summary = await AIGatewayService.get_tenant_usage_summary(session, tenant_id, days=days)
    await session.commit()
    return summary


@admin_router.post("/ping", response_model=AIPingResponse)
async def ping_store_ai_gateway(
    body: AIPingRequest,
    request: Request,
    store_slug: str = Path(..., alias="storeSlug"),
    current_user: User = Depends(require_store_role(["store_admin"])),
    session: AsyncSession = Depends(get_db_session),
):
    """End-to-end smoke test through entitlement gate -> provider -> usage ledger."""
    tenant_id = await _resolve_store_id(store_slug, session)
    request_id = request.headers.get("X-Request-Id")

    ai_resp, _, usage_log = await AIGatewayService.generate(
        session,
        tenant_id=tenant_id,
        feature="admin_diagnostics",
        request=AIChatRequest(
            model="resolved-by-gateway",
            system_instruction="You are DhanDesk's AI connectivity checker. Reply concisely.",
            messages=[AIMessage(role="user", content=body.prompt)],
            max_output_tokens=128,
        ),
        user_id=current_user.id,
        request_id=request_id,
    )
    await session.commit()

    return AIPingResponse(
        reply=ai_resp.content,
        provider=ai_resp.provider,
        model=ai_resp.model,
        total_tokens=ai_resp.usage.total_tokens,
        estimated_cost_usd=usage_log.estimated_cost_usd,
        latency_ms=ai_resp.latency_ms,
        usage_log_id=usage_log.id,
    )


@admin_router.post("/analytics-brief", response_model=AnalyticsBriefResponse)
async def generate_store_analytics_brief(
    body: AnalyticsBriefRequest,
    request: Request,
    store_slug: str = Path(..., alias="storeSlug"),
    current_user: User = Depends(require_store_role(["store_admin", "store_staff"])),
    session: AsyncSession = Depends(get_db_session),
):
    """Generate a grounded AI executive brief from verified AnalyticsService KPIs."""
    tenant_id = await _resolve_store_id(store_slug, session)
    result = await AICopilotService.generate_analytics_brief(
        session,
        tenant_id=tenant_id,
        body=body,
        user_id=current_user.id,
        request_id=request.headers.get("X-Request-Id"),
    )
    await session.commit()
    return result


# -----------------------------------------------------------------
# Public Storefront Shopping Assistant endpoints
# -----------------------------------------------------------------
async def _resolve_storefront_tenant_id(
    store_slug: Optional[str],
    session: AsyncSession,
) -> uuid.UUID:
    if store_slug:
        return await _resolve_store_id(store_slug, session)
    ctx = get_tenant_context()
    if ctx and ctx.tenant_id:
        return ctx.tenant_id
    raise BadRequestError(
        detail="Store context is required (via Host domain, X-Tenant-Slug, or storeSlug parameter)."
    )


@storefront_router.get("/status", response_model=StorefrontAIStatusRead)
async def get_storefront_ai_status(
    store_slug: Optional[str] = Query(None, alias="storeSlug"),
    session: AsyncSession = Depends(get_db_session),
):
    """Public check so the storefront only displays the assistant widget when AI is active."""
    tenant_id = await _resolve_storefront_tenant_id(store_slug, session)
    status = await ShoppingAssistantService.get_public_status(session, tenant_id)
    await session.commit()
    return status


@storefront_router.post("/chat", response_model=StorefrontChatResponse)
async def storefront_ai_chat(
    body: StorefrontChatRequest,
    request: Request,
    store_slug: Optional[str] = Query(None, alias="storeSlug"),
    x_ai_session: Optional[str] = Header(None, alias="X-AI-Session"),
    current_user: Optional[User] = Depends(get_optional_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Grounded, read-only tool-calling shopping assistant for storefront visitors."""
    tenant_id = await _resolve_storefront_tenant_id(store_slug, session)
    resp = await ShoppingAssistantService.chat(
        session,
        tenant_id=tenant_id,
        body=body,
        user_id=current_user.id if current_user else None,
        session_token=x_ai_session,
        request_id=request.headers.get("X-Request-Id"),
    )
    await session.commit()
    return resp


@storefront_router.get(
    "/conversations/{conversationId}", response_model=ConversationHistoryRead
)
async def get_storefront_ai_conversation(
    conversation_id: uuid.UUID = Path(..., alias="conversationId"),
    store_slug: Optional[str] = Query(None, alias="storeSlug"),
    x_ai_session: Optional[str] = Header(None, alias="X-AI-Session"),
    current_user: Optional[User] = Depends(get_optional_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Load persisted multi-turn messages (requires matching user or X-AI-Session header)."""
    tenant_id = await _resolve_storefront_tenant_id(store_slug, session)
    history = await ShoppingAssistantService.get_history(
        session,
        tenant_id=tenant_id,
        conversation_id=conversation_id,
        user_id=current_user.id if current_user else None,
        session_token=x_ai_session,
    )
    await session.commit()
    return history


@admin_router.post("/product-copy", response_model=ProductCopyResponse)
async def generate_store_product_copy(
    body: ProductCopyRequest,
    request: Request,
    store_slug: str = Path(..., alias="storeSlug"),
    current_user: User = Depends(require_store_role(["store_admin", "store_staff"])),
    session: AsyncSession = Depends(get_db_session),
):
    """Generate a human-in-the-loop product description & SEO draft (never auto-saves)."""
    tenant_id = await _resolve_store_id(store_slug, session)
    result = await AICopilotService.generate_product_copy(
        session,
        tenant_id=tenant_id,
        body=body,
        user_id=current_user.id,
        request_id=request.headers.get("X-Request-Id"),
    )
    await session.commit()
    return result


@admin_router.get("/search/status", response_model=SearchIndexStatusRead)
async def get_store_search_index_status(
    store_slug: str = Path(..., alias="storeSlug"),
    current_user: User = Depends(require_store_role(["store_admin", "store_staff"])),
    session: AsyncSession = Depends(get_db_session),
):
    """Report active product embedding coverage, stale vectors, and pending outbox jobs."""
    tenant_id = await _resolve_store_id(store_slug, session)
    status = await AISearchService.get_index_status(session, tenant_id)
    await session.commit()
    return status


@admin_router.post("/search/reindex", response_model=SearchReindexResponse)
async def reindex_store_search(
    body: SearchReindexRequest,
    request: Request,
    store_slug: str = Path(..., alias="storeSlug"),
    current_user: User = Depends(require_store_role(["store_admin"])),
    session: AsyncSession = Depends(get_db_session),
):
    """Embed changed/unindexed active products and complete pending ai.index_product jobs."""
    tenant_id = await _resolve_store_id(store_slug, session)
    result = await AISearchService.reindex_store_catalog(
        session,
        tenant_id=tenant_id,
        body=body,
        user_id=current_user.id,
        request_id=request.headers.get("X-Request-Id"),
    )
    await session.commit()
    return result
