from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import require_store_role
from app.core.errors import NotFoundError
from app.db.session import get_db_session
from app.domains.analytics.schemas import StoreAnalyticsOverview
from app.domains.analytics.service import AnalyticsService
from app.domains.auth.models import User
from app.domains.tenants.service import TenantService

admin_router = APIRouter(
    prefix="/admin/stores/{storeSlug}/analytics",
    tags=["Store Admin Analytics"],
)


@admin_router.get("", response_model=StoreAnalyticsOverview)
async def get_store_analytics(
    store_slug: str = Path(..., alias="storeSlug"),
    days: int = Query(30, ge=1, le=365),
    current_user: User = Depends(require_store_role(["store_admin", "store_staff"])),
    session: AsyncSession = Depends(get_db_session),
):
    tenant = await TenantService.get_by_slug(session, store_slug)
    if not tenant:
        raise NotFoundError(detail=f"Store '{store_slug}' not found.")
    return await AnalyticsService.get_store_overview(session, tenant.id, period_days=days)
