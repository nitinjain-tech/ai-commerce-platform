import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Path, Query, Response, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import require_store_role
from app.core.config import get_settings
from app.core.errors import BadRequestError, NotFoundError
from app.db.session import get_db_session
from app.domains.auth.models import User
from app.domains.inventory.schemas import (
    InventoryAdjustRequest,
    InventoryImportResult,
    InventoryMovementRead,
    InventorySkuItem,
    InventorySummary,
)
from app.domains.inventory.service import InventoryService
from app.domains.subscriptions.service import SubscriptionService
from app.domains.tenants.service import TenantService

admin_router = APIRouter(
    prefix="/admin/stores/{storeSlug}/inventory",
    tags=["Store Admin Inventory"],
)


async def _resolve_store_id(store_slug: str, session: AsyncSession) -> uuid.UUID:
    tenant = await TenantService.get_by_slug(session, store_slug)
    if not tenant:
        raise NotFoundError(detail=f"Store '{store_slug}' not found.")
    return tenant.id


@admin_router.get("", response_model=InventorySummary)
async def get_store_inventory(
    store_slug: str = Path(..., alias="storeSlug"),
    status_filter: Optional[str] = Query(None, alias="status"),
    search: Optional[str] = Query(None),
    current_user: User = Depends(require_store_role(["store_admin", "store_staff"])),
    session: AsyncSession = Depends(get_db_session),
):
    tenant_id = await _resolve_store_id(store_slug, session)
    return await InventoryService.get_inventory_summary(
        session, tenant_id, status_filter=status_filter, search=search
    )


@admin_router.post("/{variantId}/adjust", response_model=InventorySkuItem)
async def adjust_sku_inventory(
    data: InventoryAdjustRequest,
    store_slug: str = Path(..., alias="storeSlug"),
    variant_id: uuid.UUID = Path(..., alias="variantId"),
    current_user: User = Depends(require_store_role(["store_admin", "store_staff"])),
    session: AsyncSession = Depends(get_db_session),
):
    tenant_id = await _resolve_store_id(store_slug, session)
    item = await InventoryService.adjust_stock(
        session, tenant_id, variant_id, data, current_user.id
    )
    await session.commit()
    return item


@admin_router.get("/sample.csv")
async def download_sample_inventory_csv(
    store_slug: str = Path(..., alias="storeSlug"),
    current_user: User = Depends(require_store_role(["store_admin", "store_staff"])),
    session: AsyncSession = Depends(get_db_session),
):
    tenant_id = await _resolve_store_id(store_slug, session)
    csv_data = await InventoryService.generate_sample_csv(session, tenant_id)
    return Response(
        content=csv_data,
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="{store_slug}-sample-import.csv"'
        },
    )


@admin_router.get("/export.csv")
async def export_store_inventory_csv(
    store_slug: str = Path(..., alias="storeSlug"),
    current_user: User = Depends(require_store_role(["store_admin", "store_staff"])),
    session: AsyncSession = Depends(get_db_session),
):
    tenant_id = await _resolve_store_id(store_slug, session)
    await SubscriptionService.enforce_feature(session, tenant_id, "csv_export")
    csv_data = await InventoryService.export_inventory_csv(session, tenant_id)
    return Response(
        content=csv_data,
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="{store_slug}-inventory.csv"'
        },
    )


@admin_router.post("/import", response_model=InventoryImportResult)
async def import_store_inventory_csv(
    store_slug: str = Path(..., alias="storeSlug"),
    file: UploadFile = File(...),
    current_user: User = Depends(require_store_role(["store_admin", "store_staff"])),
    session: AsyncSession = Depends(get_db_session),
):
    tenant_id = await _resolve_store_id(store_slug, session)
    await SubscriptionService.enforce_feature(session, tenant_id, "bulk_import")

    settings = get_settings()
    raw = await file.read(settings.MAX_CSV_UPLOAD_BYTES + 1)
    if not raw:
        raise BadRequestError(detail="Uploaded CSV file is empty.")
    if len(raw) > settings.MAX_CSV_UPLOAD_BYTES:
        max_mb = max(1, settings.MAX_CSV_UPLOAD_BYTES // (1024 * 1024))
        raise BadRequestError(detail=f"CSV file exceeds the {max_mb} MB upload limit.")

    try:
        csv_text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise BadRequestError(detail="CSV file must be UTF-8 encoded.")

    result = await InventoryService.import_inventory_csv(
        session, tenant_id, store_slug, csv_text, current_user.id
    )
    await session.commit()
    return result


@admin_router.get("/{variantId}/movements", response_model=List[InventoryMovementRead])
async def get_sku_movements(
    store_slug: str = Path(..., alias="storeSlug"),
    variant_id: uuid.UUID = Path(..., alias="variantId"),
    current_user: User = Depends(require_store_role(["store_admin", "store_staff"])),
    session: AsyncSession = Depends(get_db_session),
):
    tenant_id = await _resolve_store_id(store_slug, session)
    return await InventoryService.list_movements(session, tenant_id, variant_id)
