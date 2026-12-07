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
async def test_cart_checkout_and_inventory_ledger_flow(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_tenant: Tenant,
    seed_user: User,
):
    # 1. Seed a product + variant + store admin
    product = Product(
        id=uuid.uuid4(),
        tenant_id=seed_tenant.id,
        name="Trail Shoe",
        slug="trail-shoe",
        base_price=Decimal("120.00"),
        currency="USD",
        is_active=True,
    )
    db_session.add(product)
    await db_session.flush()

    variant = ProductVariant(
        id=uuid.uuid4(),
        tenant_id=seed_tenant.id,
        product_id=product.id,
        sku="TRL-001",
        name="Size 10",
        price=Decimal("125.00"),
        inventory_quantity=10,
        low_stock_threshold=4,
        is_active=True,
    )
    db_session.add(variant)

    store_admin = User(
        id=uuid.uuid4(),
        email="storeadmin@example.com",
        password_hash=hash_password("AdminPass123!"),
        display_name="Store Admin",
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
    await db_session.commit()

    customer_token = create_access_token(
        user_id=seed_user.id,
        email=seed_user.email,
        is_platform_admin=False,
    )
    admin_token = create_access_token(
        user_id=store_admin.id,
        email=store_admin.email,
        is_platform_admin=False,
    )
    headers_customer = {
        "Authorization": f"Bearer {customer_token}",
        "X-Tenant-Slug": seed_tenant.slug,
    }
    headers_admin = {
        "Authorization": f"Bearer {admin_token}",
        "X-Tenant-Slug": seed_tenant.slug,
    }

    # 2. Over-stock add should fail
    bad_add = await client.post(
        "/api/v1/storefront/cart/items",
        json={"variantId": str(variant.id), "quantity": 15},
        headers=headers_customer,
    )
    assert bad_add.status_code == 400

    # 3. Add 7 units -> succeeds
    add_res = await client.post(
        "/api/v1/storefront/cart/items",
        json={"variantId": str(variant.id), "quantity": 7},
        headers=headers_customer,
    )
    assert add_res.status_code == 201
    cart_data = add_res.json()
    assert cart_data["itemCount"] == 7
    assert Decimal(str(cart_data["subtotal"])) == Decimal("875.00")

    # 4. Checkout -> creates order and deducts inventory from 10 to 3 (now low_stock!)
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
        headers=headers_customer,
    )
    assert checkout_res.status_code == 201
    order = checkout_res.json()
    assert order["status"] == "pending"
    assert Decimal(str(order["totalAmount"])) == Decimal("875.00")
    assert len(order["items"]) == 1

    # Cart should now be empty
    empty_cart = await client.get("/api/v1/storefront/cart", headers=headers_customer)
    assert empty_cart.status_code == 200
    assert empty_cart.json()["itemCount"] == 0

    # 5. Store Admin Inventory Summary should show 3 units & low_stock_count == 1
    inv_res = await client.get(
        f"/api/v1/admin/stores/{seed_tenant.slug}/inventory",
        headers=headers_admin,
    )
    assert inv_res.status_code == 200
    inv = inv_res.json()
    assert inv["totalSkus"] == 1
    assert inv["totalUnits"] == 3
    assert inv["lowStockCount"] == 1
    assert inv["items"][0]["stockStatus"] == "low_stock"

    # 6. Cancel order -> restores inventory back to 10
    cancel_res = await client.patch(
        f"/api/v1/admin/stores/{seed_tenant.slug}/orders/{order['id']}/status",
        json={"status": "cancelled", "note": "Customer requested cancel"},
        headers=headers_admin,
    )
    assert cancel_res.status_code == 200
    assert cancel_res.json()["status"] == "cancelled"

    inv_after_cancel = await client.get(
        f"/api/v1/admin/stores/{seed_tenant.slug}/inventory",
        headers=headers_admin,
    )
    assert inv_after_cancel.json()["totalUnits"] == 10
    assert inv_after_cancel.json()["items"][0]["stockStatus"] == "in_stock"

    # 7. Manual restock adjustment + movement ledger check
    adj_res = await client.post(
        f"/api/v1/admin/stores/{seed_tenant.slug}/inventory/{variant.id}/adjust",
        json={
            "movementType": "restock",
            "quantityDelta": 5,
            "note": "Weekly supplier shipment",
        },
        headers=headers_admin,
    )
    assert adj_res.status_code == 200
    assert adj_res.json()["inventoryQuantity"] == 15

    mov_res = await client.get(
        f"/api/v1/admin/stores/{seed_tenant.slug}/inventory/{variant.id}/movements",
        headers=headers_admin,
    )
    assert mov_res.status_code == 200
    movements = mov_res.json()
    assert len(movements) == 3  # restock (+5), cancellation_restore (+7), sale (-7)
    assert movements[0]["movementType"] == "restock"
    assert movements[0]["quantityDelta"] == 5

    # 8. Store owner records an Offline / In-Store POS sale (3 units @ override price $110)
    pos_res = await client.post(
        f"/api/v1/admin/stores/{seed_tenant.slug}/orders/offline-sale",
        json={
            "customerName": "Walk-in Cash Buyer",
            "items": [{"variantId": str(variant.id), "quantity": 3, "unitPriceOverride": "110.00"}],
            "note": "Counter cash sale",
        },
        headers=headers_admin,
    )
    assert pos_res.status_code == 201
    pos_order = pos_res.json()
    assert pos_order["orderNumber"].startswith("POS-")
    assert pos_order["status"] == "delivered"
    assert Decimal(str(pos_order["totalAmount"])) == Decimal("330.00")

    inv_after_pos = await client.get(
        f"/api/v1/admin/stores/{seed_tenant.slug}/inventory",
        headers=headers_admin,
    )
    assert inv_after_pos.json()["totalUnits"] == 12  # 15 - 3 = 12
