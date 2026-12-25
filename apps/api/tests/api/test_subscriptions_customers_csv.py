import uuid
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.jwt import create_access_token
from app.core.security import hash_password
from app.domains.auth.models import AuditLog, Membership, User
from app.domains.catalog.models import Product, ProductVariant
from app.domains.tenants.models import Tenant


@pytest.mark.asyncio
async def test_saas_subscriptions_limits_csv_and_customers(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_tenant: Tenant,
    seed_user: User,
    seed_platform_admin: User,
):
    store_admin = User(
        id=uuid.uuid4(),
        email="owner@apex.local",
        password_hash=hash_password("OwnerPass123!"),
        display_name="Store Owner",
        is_active=True,
        is_platform_admin=False,
    )
    db_session.add(store_admin)
    await db_session.flush()
    db_session.add(
        Membership(
            user_id=store_admin.id,
            tenant_id=seed_tenant.id,
            role="store_admin",
            is_active=True,
        )
    )

    product = Product(
        id=uuid.uuid4(),
        tenant_id=seed_tenant.id,
        name="Apex Bottle",
        slug="apex-bottle",
        base_price=Decimal("25.00"),
        currency="USD",
        is_active=True,
    )
    db_session.add(product)
    await db_session.flush()

    variant = ProductVariant(
        id=uuid.uuid4(),
        tenant_id=seed_tenant.id,
        product_id=product.id,
        sku="BTL-100",
        name="750ml",
        inventory_quantity=10,
        low_stock_threshold=5,
        is_active=True,
    )
    db_session.add(variant)
    await db_session.commit()

    admin_token = create_access_token(
        user_id=store_admin.id,
        email=store_admin.email,
        is_platform_admin=False,
    )
    platform_token = create_access_token(
        user_id=seed_platform_admin.id,
        email=seed_platform_admin.email,
        is_platform_admin=True,
    )
    customer_token = create_access_token(
        user_id=seed_user.id,
        email=seed_user.email,
        is_platform_admin=False,
    )

    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    platform_headers = {"Authorization": f"Bearer {platform_token}"}
    cust_headers = {
        "Authorization": f"Bearer {customer_token}",
        "X-Tenant-Slug": seed_tenant.slug,
    }

    # 1. Public plans list returns Starter, Growth, Pro defaulting to INR
    plans_res = await client.get("/api/v1/subscriptions/plans")
    assert plans_res.status_code == 200
    plans_data = plans_res.json()
    assert [p["code"] for p in plans_data] == ["starter", "growth", "pro"]
    assert all(p["currency"] == "INR" for p in plans_data)

    # 2. Store subscription auto-provisions Starter with usage counts
    sub_res = await client.get(
        f"/api/v1/admin/stores/{seed_tenant.slug}/subscription",
        headers=admin_headers,
    )
    assert sub_res.status_code == 200
    sub = sub_res.json()
    assert sub["plan"]["code"] == "starter"
    assert sub["usage"]["productsCount"] == 1
    assert sub["usage"]["skusCount"] == 1
    assert sub["usage"]["staffCount"] == 1

    # 3. CSV export works on Starter
    export_res = await client.get(
        f"/api/v1/admin/stores/{seed_tenant.slug}/inventory/export.csv",
        headers=admin_headers,
    )
    assert export_res.status_code == 200
    assert "BTL-100" in export_res.text

    # 4. Bulk CSV import is gated on Starter (403)
    csv_payload = "sku,quantity_delta,note\nBTL-100,15,Restock pallet\n"
    blocked_import = await client.post(
        f"/api/v1/admin/stores/{seed_tenant.slug}/inventory/import",
        files={"file": ("restock.csv", csv_payload.encode("utf-8"), "text/csv")},
        headers=admin_headers,
    )
    assert blocked_import.status_code == 403

    # 5. Store admin cannot self-activate paid Growth plan directly (403)
    self_upgrade = await client.post(
        f"/api/v1/admin/stores/{seed_tenant.slug}/subscription/change-plan",
        json={"planCode": "growth", "billingCycle": "monthly"},
        headers=admin_headers,
    )
    assert self_upgrade.status_code == 403

    # 5b. Store admin requests upgrade -> stays on Starter until Super Admin approves
    req_res = await client.post(
        f"/api/v1/admin/stores/{seed_tenant.slug}/subscription/request-upgrade",
        json={"planCode": "growth", "billingCycle": "monthly", "note": "Need bulk CSV"},
        headers=admin_headers,
    )
    assert req_res.status_code == 200
    assert req_res.json()["plan"]["code"] == "starter"
    assert req_res.json()["requestStatus"] == "pending"
    assert req_res.json()["requestedPlanCode"] == "growth"

    # 5c. Platform Super Admin approves the upgrade -> Growth activates!
    approve_res = await client.post(
        f"/api/v1/platform/subscriptions/{seed_tenant.id}/approve-upgrade",
        headers=platform_headers,
    )
    assert approve_res.status_code == 200
    assert approve_res.json()["plan"]["code"] == "growth"
    assert approve_res.json()["requestStatus"] == "approved"

    # 5d. Sample CSV downloads with store's real SKU and supported types
    sample_res = await client.get(
        f"/api/v1/admin/stores/{seed_tenant.slug}/inventory/sample.csv",
        headers=admin_headers,
    )
    assert sample_res.status_code == 200
    assert "BTL-100" in sample_res.text
    assert "sale" in sample_res.text

    # 5e. Bulk import supports both restock (+15) and offline sale (type=sale, -3)
    csv_mixed = (
        "sku,type,quantity_delta,unit_price,customer_name,note\n"
        "BTL-100,restock,18,,,Restock pallet\n"
        "BTL-100,sale,-3,25.00,Walk-in Buyer,CSV counter sale\n"
    )
    ok_import = await client.post(
        f"/api/v1/admin/stores/{seed_tenant.slug}/inventory/import",
        files={"file": ("restock.csv", csv_mixed.encode("utf-8"), "text/csv")},
        headers=admin_headers,
    )
    assert ok_import.status_code == 200
    assert ok_import.json()["updatedCount"] == 2
    assert ok_import.json()["salesRecordedCount"] == 1

    inv_res = await client.get(
        f"/api/v1/admin/stores/{seed_tenant.slug}/inventory",
        headers=admin_headers,
    )
    assert inv_res.json()["totalUnits"] == 25  # 10 + 18 - 3 = 25

    # 6. Customer checkout -> appears in Store Customers Directory with spend aggregated
    await client.post(
        "/api/v1/storefront/cart/items",
        json={"variantId": str(variant.id), "quantity": 2},
        headers=cust_headers,
    )
    await client.post(
        "/api/v1/storefront/checkout",
        json={
            "customerEmail": seed_user.email,
            "customerName": "Jane Shopper",
            "shippingAddress": {
                "line1": "123 Main St",
                "city": "Austin",
                "postalCode": "78701",
                "country": "US",
            },
        },
        headers=cust_headers,
    )

    cust_dir = await client.get(
        f"/api/v1/admin/stores/{seed_tenant.slug}/customers",
        headers=admin_headers,
    )
    assert cust_dir.status_code == 200
    shoppers = [c for c in cust_dir.json() if c["email"] == seed_user.email]
    assert len(shoppers) == 1
    assert shoppers[0]["ordersCount"] == 1
    assert Decimal(str(shoppers[0]["totalSpent"])) == Decimal("50.00")

    # 7. Platform Admin sees MRR = 29.00 in INR by default
    plat_res = await client.get("/api/v1/platform/subscriptions", headers=platform_headers)
    assert plat_res.status_code == 200
    assert plat_res.json()["currency"] == "INR"
    assert Decimal(str(plat_res.json()["mrr"])) == Decimal("29.00")
    assert plat_res.json()["paidCount"] == 1

    # 8. Non-super-admins (and unauthenticated callers) cannot modify plan currency or prices
    assert (
        await client.patch("/api/v1/platform/subscriptions/currency", json={"currency": "USD"})
    ).status_code == 401
    assert (
        await client.patch(
            "/api/v1/platform/subscriptions/plans/growth",
            json={"monthlyPrice": 999, "yearlyPrice": 9990},
        )
    ).status_code == 401
    assert (
        await client.get("/api/v1/platform/subscriptions/plans", headers=admin_headers)
    ).status_code == 403
    assert (
        await client.patch(
            "/api/v1/platform/subscriptions/currency",
            json={"currency": "USD"},
            headers=admin_headers,
        )
    ).status_code == 403
    assert (
        await client.patch(
            "/api/v1/platform/subscriptions/plans/growth",
            json={"monthlyPrice": 999, "yearlyPrice": 9990},
            headers=admin_headers,
        )
    ).status_code == 403
    assert (
        await client.patch(
            "/api/v1/platform/subscriptions/plans/growth",
            json={"monthlyPrice": 1},
            headers=cust_headers,
        )
    ).status_code == 403

    # 9. Validation rejects unsupported currencies and negative prices
    bad_curr = await client.patch(
        "/api/v1/platform/subscriptions/currency",
        json={"currency": "XYZ"},
        headers=platform_headers,
    )
    assert bad_curr.status_code == 400
    neg_price = await client.patch(
        "/api/v1/platform/subscriptions/plans/growth",
        json={"monthlyPrice": -10},
        headers=platform_headers,
    )
    assert neg_price.status_code == 422

    # 10. Super Admin updates Growth price in INR -> reflected everywhere including MRR
    upd_price = await client.patch(
        "/api/v1/platform/subscriptions/plans/growth",
        json={"monthlyPrice": 1499, "yearlyPrice": 14990},
        headers=platform_headers,
    )
    assert upd_price.status_code == 200
    assert upd_price.json()["currency"] == "INR"
    assert Decimal(str(upd_price.json()["monthlyPrice"])) == Decimal("1499.00")
    assert Decimal(str(upd_price.json()["yearlyPrice"])) == Decimal("14990.00")

    plat_after_price = await client.get("/api/v1/platform/subscriptions", headers=platform_headers)
    assert plat_after_price.json()["currency"] == "INR"
    assert Decimal(str(plat_after_price.json()["mrr"])) == Decimal("1499.00")

    # 11. Super Admin switches platform billing currency across all plans to USD
    upd_curr = await client.patch(
        "/api/v1/platform/subscriptions/currency",
        json={"currency": "USD"},
        headers=platform_headers,
    )
    assert upd_curr.status_code == 200
    assert all(p["currency"] == "USD" for p in upd_curr.json())

    public_after = await client.get("/api/v1/subscriptions/plans")
    assert all(p["currency"] == "USD" for p in public_after.json())
    store_sub_after = await client.get(
        f"/api/v1/admin/stores/{seed_tenant.slug}/subscription",
        headers=admin_headers,
    )
    assert store_sub_after.json()["plan"]["currency"] == "USD"

    plat_after_curr = await client.get("/api/v1/platform/subscriptions", headers=platform_headers)
    assert plat_after_curr.json()["currency"] == "USD"

    # 12. Yearly-only paid plan cannot be self-activated by store admin
    await client.patch(
        "/api/v1/platform/subscriptions/plans/starter",
        json={"monthlyPrice": 0, "yearlyPrice": 100},
        headers=platform_headers,
    )
    blocked_yearly_only = await client.post(
        f"/api/v1/admin/stores/{seed_tenant.slug}/subscription/change-plan",
        json={"planCode": "starter", "billingCycle": "yearly"},
        headers=admin_headers,
    )
    assert blocked_yearly_only.status_code == 403

    # 13. Audit logs recorded pricing and currency changes
    audit_actions = list(
        (await db_session.execute(select(AuditLog.action))).scalars().all()
    )
    assert "platform.plan_pricing_updated" in audit_actions
    assert "platform.plan_currency_updated" in audit_actions
