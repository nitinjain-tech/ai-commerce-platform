import uuid
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.jwt import create_access_token
from app.core.security import hash_password
from app.domains.auth.models import Membership, User
from app.domains.catalog.models import Product, ProductVariant
from app.domains.tenants.models import Tenant


@pytest.mark.asyncio
async def test_store_settings_dynamic_currency_and_staff_management(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_tenant: Tenant,
    seed_platform_admin: User,
):
    owner = User(
        id=uuid.uuid4(),
        email="owner-settings@apex.local",
        password_hash=hash_password("OwnerPass123!"),
        display_name="Store Owner",
        is_active=True,
        is_platform_admin=False,
    )
    db_session.add(owner)
    await db_session.flush()
    db_session.add(
        Membership(
            user_id=owner.id,
            tenant_id=seed_tenant.id,
            role="store_admin",
            is_active=True,
        )
    )

    product = Product(
        id=uuid.uuid4(),
        tenant_id=seed_tenant.id,
        name="Weighted Vest",
        slug="weighted-vest",
        base_price=Decimal("100.00"),
        cost_price=Decimal("40.00"),
        currency="USD",
        is_active=True,
    )
    db_session.add(product)
    await db_session.flush()
    db_session.add(
        ProductVariant(
            id=uuid.uuid4(),
            tenant_id=seed_tenant.id,
            product_id=product.id,
            sku="VEST-10KG",
            name="10kg",
            inventory_quantity=10,
            low_stock_threshold=2,
            is_active=True,
        )
    )
    await db_session.commit()

    owner_token = create_access_token(
        user_id=owner.id,
        email=owner.email,
        is_platform_admin=False,
        memberships=[
            {"store_id": str(seed_tenant.id), "store_slug": seed_tenant.slug, "role": "store_admin"}
        ],
    )
    owner_headers = {"Authorization": f"Bearer {owner_token}"}

    # 1. Store admin fetches & updates settings (name, description, currency EUR -> INR, logoUrl)
    res_get = await client.get(
        f"/api/v1/admin/stores/{seed_tenant.slug}/settings", headers=owner_headers
    )
    assert res_get.status_code == 200
    assert res_get.json()["currency"] == "INR"

    res_patch = await client.patch(
        f"/api/v1/admin/stores/{seed_tenant.slug}/settings",
        json={
            "name": "Apex Europe Store",
            "description": "Updated regional storefront",
            "currency": "eur",
            "logoUrl": "https://cdn.example.com/apex-logo.png",
        },
        headers=owner_headers,
    )
    assert res_patch.status_code == 200
    updated_store = res_patch.json()
    assert updated_store["name"] == "Apex Europe Store"
    assert updated_store["currency"] == "EUR"
    assert updated_store["logoUrl"] == "https://cdn.example.com/apex-logo.png"

    # Existing products synced to EUR; newly created products inherit EUR when currency omitted
    await db_session.refresh(product)
    assert product.currency == "EUR"

    res_new_prod = await client.post(
        f"/api/v1/admin/stores/{seed_tenant.slug}/catalog/products",
        json={
            "name": "Resistance Band Set",
            "slug": "resistance-band-set",
            "basePrice": 499.00,
            "costPrice": 180.00,
            "variants": [
                {"sku": "BAND-SET-01", "name": "Full Kit", "inventoryQuantity": 15, "lowStockThreshold": 5}
            ],
        },
        headers=owner_headers,
    )
    assert res_new_prod.status_code == 201
    assert res_new_prod.json()["currency"] == "EUR"

    # Analytics uses EUR & € formatted insight strings
    res_analytics = await client.get(
        f"/api/v1/admin/stores/{seed_tenant.slug}/analytics?days=30",
        headers=owner_headers,
    )
    assert res_analytics.status_code == 200
    analytics = res_analytics.json()
    assert analytics["currency"] == "EUR"
    assert any("€" in ins["title"] for ins in analytics["insights"])

    # 2. Invite store_staff member (Starter plan allows max 2 active staff/admin users)
    res_invite_1 = await client.post(
        f"/api/v1/admin/stores/{seed_tenant.slug}/staff",
        json={
            "displayName": "Counter Cashier",
            "email": "cashier@apex.local",
            "password": "Password123!",
            "role": "store_staff",
        },
        headers=owner_headers,
    )
    assert res_invite_1.status_code == 201
    staff_member = res_invite_1.json()
    assert staff_member["role"] == "store_staff"

    # 3rd active staff/admin hits Starter quota (2 max -> 403)
    res_invite_2 = await client.post(
        f"/api/v1/admin/stores/{seed_tenant.slug}/staff",
        json={
            "displayName": "Second Staff",
            "email": "staff2@apex.local",
            "password": "Password123!",
            "role": "store_staff",
        },
        headers=owner_headers,
    )
    assert res_invite_2.status_code == 403
    assert "Plan limit reached" in res_invite_2.json()["detail"]

    # Staff member can read settings & analytics, but CANNOT patch settings or manage staff
    staff_token = create_access_token(
        user_id=uuid.UUID(staff_member["userId"]),
        email=staff_member["email"],
        is_platform_admin=False,
        memberships=[
            {"store_id": str(seed_tenant.id), "store_slug": seed_tenant.slug, "role": "store_staff"}
        ],
    )
    staff_headers = {"Authorization": f"Bearer {staff_token}"}
    assert (
        await client.get(f"/api/v1/admin/stores/{seed_tenant.slug}/settings", headers=staff_headers)
    ).status_code == 200
    assert (
        await client.patch(
            f"/api/v1/admin/stores/{seed_tenant.slug}/settings",
            json={"name": "Unauthorized Rename"},
            headers=staff_headers,
        )
    ).status_code == 403
    assert (
        await client.get(f"/api/v1/admin/stores/{seed_tenant.slug}/staff", headers=staff_headers)
    ).status_code == 403

    # Owner cannot demote themselves if they are the only active store_admin
    res_demote_self = await client.patch(
        f"/api/v1/admin/stores/{seed_tenant.slug}/staff/{owner.id}",
        json={"role": "store_staff"},
        headers=owner_headers,
    )
    assert res_demote_self.status_code == 400
    assert "last active store admin" in res_demote_self.json()["detail"]

    # Owner can remove staff member (204)
    res_del = await client.delete(
        f"/api/v1/admin/stores/{seed_tenant.slug}/staff/{staff_member['userId']}",
        headers=owner_headers,
    )
    assert res_del.status_code == 204
    list_after = await client.get(
        f"/api/v1/admin/stores/{seed_tenant.slug}/staff", headers=owner_headers
    )
    assert len(list_after.json()) == 1
