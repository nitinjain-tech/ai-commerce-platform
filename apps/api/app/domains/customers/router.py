from typing import List, Optional

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import require_store_role
from app.core.errors import NotFoundError
from app.db.session import get_db_session
from app.domains.auth.models import User
from app.domains.customers.schemas import StoreCustomerRead
from app.domains.customers.service import CustomerDirectoryService
from app.domains.tenants.service import TenantService

admin_router = APIRouter(
    prefix="/admin/stores/{storeSlug}/customers",
    tags=["Store Admin Customers"],
)


@admin_router.get("", response_model=List[StoreCustomerRead])
async def list_store_customers(
    store_slug: str = Path(..., alias="storeSlug"),
    search: Optional[str] = Query(None),
    current_user: User = Depends(require_store_role(["store_admin", "store_staff"])),
    session: AsyncSession = Depends(get_db_session),
):
    tenant = await TenantService.get_by_slug(session, store_slug)
    if not tenant:
        raise NotFoundError(detail=f"Store '{store_slug}' not found.")
    return await CustomerDirectoryService.list_store_customers(
        session, tenant.id, search=search
    )
