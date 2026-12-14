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
async def test_store_profitability_and_inventory_analytics(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_tenant: Tenant,
    seed_user: User,
):
    store_admin = User(
        id=uuid.uuid4(),
        email="analyticsowner@apex.local",
        password_hash=hash_password("OwnerPass123!"),
        display_name="Analytics Owner",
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

    p1 = Product(
        id=uuid.uuid4(),
        tenant_id=seed_tenant.id,
        name="Pro Runner",
        slug="pro-runner",
        base_price=Decimal("100.00"),
        cost_price=Decimal("40.00"),
        currency="USD",
        is_active=True,
    )
    p2 = Product(
        id=uuid.uuid4(),
        tenant_id=seed_tenant.id,
        name="Heavy Kettlebell",
        slug="heavy-kettlebell",
        base_price=Decimal("60.00"),
        cost_price=Decimal("25.00"),
        currency="USD",
        is_active=True,
    )
    db_session.add_all([p1, p2])
    await db_session.flush()

    v1 = ProductVariant(
        id=uuid.uuid4(),
        tenant_id=seed_tenant.id,
        product_id=p1.id,
        sku="RUN-01",
        name="Size 10",
        inventory_quantity=10,
        low_stock_threshold=5,
        is_active=True,
    )
    v2 = ProductVariant(
        id=uuid.uuid4(),
        tenant_id=seed_tenant.id,
        product_id=p2.id,
        sku="KTL-20",
        name="20kg",
        inventory_quantity=20,
        low_stock_threshold=3,
        is_active=True,
    )
    db_session.add_all([v1, v2])
    await db_session.commit()

    admin_token = create_access_token(
        user_id=store_admin.id,
        email=store_admin.email,
        is_platform_admin=False,
    )
    cust_token = create_access_token(
        user_id=seed_user.id,
        email=seed_user.email,
        is_platform_admin=False,
    )

    # Customer buys 8 units of RUN-01 (revenue 800, cost 320, profit 480, leaves 2 in stock!)
    await client.post(
        "/api/v1/storefront/cart/items",
        json={"variantId": str(v1.id), "quantity": 8},
        headers={"Authorization": f"Bearer {cust_token}", "X-Tenant-Slug": seed_tenant.slug},
    )
    checkout_res = await client.post(
        "/api/v1/storefront/checkout",
        json={
            "customerEmail": seed_user.email,
            "customerName": "Jane Shopper",
            "shippingAddress": {
                "line1": "123 Market St",
                "city": "Austin",
                "postalCode": "78701",
                "country": "US",
            },
        },
        headers={"Authorization": f"Bearer {cust_token}", "X-Tenant-Slug": seed_tenant.slug},
    )
    assert checkout_res.status_code == 201

    analytics_res = await client.get(
        f"/api/v1/admin/stores/{seed_tenant.slug}/analytics?days=30",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert analytics_res.status_code == 200
    data = analytics_res.json()

    assert Decimal(str(data["grossRevenue"])) == Decimal("800.00")
    assert Decimal(str(data["totalCogs"])) == Decimal("320.00")
    assert Decimal(str(data["grossProfit"])) == Decimal("480.00")
    assert data["grossMarginPct"] == 60.0
    assert data["ordersCount"] == 1
    assert Decimal(str(data["averageOrderValue"])) == Decimal("800.00")

    # Top SKU
    assert len(data["topSkus"]) == 1
    assert data["topSkus"][0]["sku"] == "RUN-01"
    assert Decimal(str(data["topSkus"][0]["grossProfit"])) == Decimal("480.00")

    # Reorder alert for RUN-01 (2 left <= 5 threshold)
    assert any(a["sku"] == "RUN-01" and a["suggestedReorderQty"] > 0 for a in data["reorderAlerts"])

    # Slow-moving capital for KTL-20 (20 * $25 = $500 tied up)
    assert len(data["slowMovingSkus"]) == 1
    assert data["slowMovingSkus"][0]["sku"] == "KTL-20"
    assert Decimal(str(data["slowMovingSkus"][0]["capitalTiedUp"])) == Decimal("500.00")

    # Insights generated
    assert len(data["insights"]) >= 2

    # Record an offline POS sale for v2 and verify Online vs In-Store POS channelBreakdown
    pos_res = await client.post(
        f"/api/v1/admin/stores/{seed_tenant.slug}/orders/offline-sale",
        json={
            "customerName": "Walk-in Athlete",
            "items": [{"variantId": str(v2.id), "quantity": 2}],
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert pos_res.status_code == 201

    analytics_res_2 = await client.get(
        f"/api/v1/admin/stores/{seed_tenant.slug}/analytics?days=30",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert analytics_res_2.status_code == 200
    d2 = analytics_res_2.json()
    assert d2["pendingOrdersCount"] == 1
    channels = {c["channel"]: c for c in d2["channelBreakdown"]}
    assert channels["online"]["ordersCount"] == 1
    assert Decimal(str(channels["online"]["revenue"])) == Decimal("800.00")
    assert channels["in_store_pos"]["ordersCount"] == 1
    assert Decimal(str(channels["in_store_pos"]["revenue"])) == Decimal("120.00")

    # Verify PUT /catalog/products/{id} persists variant additions/updates and images
    edit_res = await client.put(
        f"/api/v1/admin/stores/{seed_tenant.slug}/catalog/products/{p1.id}",
        json={
            "name": "Pro Runner v2",
            "basePrice": 110.00,
            "costPrice": 42.00,
            "variants": [
                {
                    "id": str(v1.id),
                    "sku": "RUN-01",
                    "name": "Size 10",
                    "price": 115.00,
                    "costPrice": 43.00,
                    "inventoryQuantity": 5,
                    "lowStockThreshold": 4,
                    "isActive": True,
                },
                {
                    "sku": "RUN-02",
                    "name": "Size 11",
                    "costPrice": 44.00,
                    "inventoryQuantity": 12,
                    "lowStockThreshold": 4,
                    "isActive": True,
                },
            ],
            "images": [
                {"url": "https://cdn.example.com/runner-v2.jpg", "isThumbnail": True, "sortOrder": 0}
            ],
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert edit_res.status_code == 200
    edited = edit_res.json()
    assert edited["name"] == "Pro Runner v2"
    assert len(edited["variants"]) == 2
    assert any(v["sku"] == "RUN-02" and Decimal(str(v["costPrice"])) == Decimal("44.00") for v in edited["variants"])
    assert len(edited["images"]) == 1
    assert edited["images"][0]["url"] == "https://cdn.example.com/runner-v2.jpg"
