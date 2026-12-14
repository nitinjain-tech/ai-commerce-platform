import uuid
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.jwt import create_access_token
from app.core.security import hash_password
from app.domains.auth.models import Membership, User
from app.domains.tenants.models import Tenant


@pytest.mark.asyncio
async def test_superadmin_dropshipping_toggle_and_full_dropship_workflow(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_tenant: Tenant,
    seed_user: User,
    seed_platform_admin: User,
):
    store_admin = User(
        id=uuid.uuid4(),
        email="dropowner@apex.local",
        password_hash=hash_password("OwnerPass123!"),
        display_name="Dropship Owner",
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

    store_headers = {
        "Authorization": f"Bearer {create_access_token(user_id=store_admin.id, email=store_admin.email, is_platform_admin=False)}"
    }
    platform_headers = {
        "Authorization": f"Bearer {create_access_token(user_id=seed_platform_admin.id, email=seed_platform_admin.email, is_platform_admin=True)}"
    }
    cust_headers = {
        "Authorization": f"Bearer {create_access_token(user_id=seed_user.id, email=seed_user.email, is_platform_admin=False)}",
        "X-Tenant-Slug": seed_tenant.slug,
    }

    # 1. Confirm store starts on free Starter plan and dropshipping is disabled -> 403 on dropship endpoints & products
    assert (
        await client.get(
            f"/api/v1/admin/stores/{seed_tenant.slug}/dropshipping/suppliers",
            headers=store_headers,
        )
    ).status_code == 403

    blocked_prod = await client.post(
        f"/api/v1/admin/stores/{seed_tenant.slug}/catalog/products",
        json={
            "name": "Dropship Smart Watch",
            "slug": "dropship-smart-watch",
            "basePrice": 100.00,
            "fulfillmentType": "dropship",
            "variants": [{"sku": "DRP-01", "name": "Black", "inventoryQuantity": 0, "trackInventory": False}],
        },
        headers=store_headers,
    )
    assert blocked_prod.status_code == 403

    # Non-super-admin cannot flip tenant dropshipping flag
    assert (
        await client.patch(
            f"/api/v1/tenants/{seed_tenant.id}",
            json={"dropshippingEnabled": True},
            headers=store_headers,
        )
    ).status_code == 403

    # 2. Platform Super Admin toggles dropshipping ON regardless of Starter plan
    toggle_res = await client.patch(
        f"/api/v1/tenants/{seed_tenant.id}",
        json={"dropshippingEnabled": True},
        headers=platform_headers,
    )
    assert toggle_res.status_code == 200
    assert toggle_res.json()["dropshippingEnabled"] is True

    # Public tenant info reflects dropshippingEnabled
    pub_res = await client.get(f"/api/v1/tenants/{seed_tenant.slug}")
    assert pub_res.status_code == 200
    assert pub_res.json()["dropshippingEnabled"] is True

    # 3. Store admin creates a Dropship Supplier
    sup_res = await client.post(
        f"/api/v1/admin/stores/{seed_tenant.slug}/dropshipping/suppliers",
        json={
            "name": "CJ Dropshipping Global",
            "contactName": "Li Wei",
            "email": "dispatch@cjdropship.example.com",
            "website": "https://cjdropship.example.com",
            "defaultLeadTimeDays": 4,
        },
        headers=store_headers,
    )
    assert sup_res.status_code == 201
    supplier_id = sup_res.json()["id"]

    # 4. Store admin creates a dropship product with trackInventory=False and local qty=0
    prod_res = await client.post(
        f"/api/v1/admin/stores/{seed_tenant.slug}/catalog/products",
        json={
            "name": "Dropship Carbon Backpack",
            "slug": "dropship-carbon-backpack",
            "basePrice": 120.00,
            "costPrice": 40.00,
            "fulfillmentType": "dropship",
            "supplierId": supplier_id,
            "variants": [
                {
                    "sku": "DRP-BPK-01",
                    "name": "Stealth Black",
                    "costPrice": 40.00,
                    "inventoryQuantity": 0,
                    "trackInventory": False,
                    "supplierSku": "CJ-SKU-9988",
                    "supplierShippingCost": 15.00,
                    "supplierProductUrl": "https://cjdropship.example.com/item/9988",
                }
            ],
        },
        headers=store_headers,
    )
    assert prod_res.status_code == 201
    prod_data = prod_res.json()
    assert prod_data["fulfillmentType"] == "dropship"
    assert prod_data["supplierId"] == supplier_id
    variant_id = prod_data["variants"][0]["id"]
    assert prod_data["variants"][0]["trackInventory"] is False

    # Storefront catalog marks untracked product as available even at qty=0
    sf_list = await client.get(f"/api/v1/catalog/products?storeSlug={seed_tenant.slug}")
    assert sf_list.status_code == 200
    assert sf_list.json()[0]["hasUntrackedStock"] is True

    # 5. Customer buys 2 units even though local warehouse inventory_quantity == 0
    add_res = await client.post(
        "/api/v1/storefront/cart/items",
        json={"variantId": variant_id, "quantity": 2},
        headers=cust_headers,
    )
    assert add_res.status_code == 201

    chk_res = await client.post(
        "/api/v1/storefront/checkout",
        json={
            "customerEmail": seed_user.email,
            "customerName": "Jane Shopper",
            "shippingAddress": {
                "line1": "500 Commerce Ave",
                "city": "Seattle",
                "postalCode": "98101",
                "country": "US",
            },
        },
        headers=cust_headers,
    )
    assert chk_res.status_code == 201
    order = chk_res.json()
    order_number = order["orderNumber"]
    assert Decimal(str(order["totalAmount"])) == Decimal("240.00")
    assert order["items"][0]["fulfillmentStatus"] == "pending_dispatch"
    assert order["items"][0]["supplierName"] == "CJ Dropshipping Global"
    assert order["items"][0]["supplierSku"] == "CJ-SKU-9988"
    # Unit cost includes product cost (40) + supplier shipping cost (15) = 55 per unit
    assert Decimal(str(order["items"][0]["unitCost"])) == Decimal("55.00")

    # 6. Inventory & Analytics do NOT treat untracked dropship SKU as Out of Stock or Restock Alert
    inv_res = await client.get(
        f"/api/v1/admin/stores/{seed_tenant.slug}/inventory",
        headers=store_headers,
    )
    assert inv_res.status_code == 200
    assert inv_res.json()["outOfStockCount"] == 0
    assert inv_res.json()["items"][0]["stockStatus"] == "supplier_fulfilled"

    an_res = await client.get(
        f"/api/v1/admin/stores/{seed_tenant.slug}/analytics?days=30",
        headers=store_headers,
    )
    assert an_res.status_code == 200
    an = an_res.json()
    assert Decimal(str(an["grossRevenue"])) == Decimal("240.00")
    assert Decimal(str(an["totalCogs"])) == Decimal("110.00")  # 2 * (40 + 15)
    assert Decimal(str(an["grossProfit"])) == Decimal("130.00")
    assert an["outOfStockSkusCount"] == 0
    assert an["reorderAlerts"] == []

    # 7. Store admin uses Dropship Dispatch Queue to fulfill & add tracking
    queue_res = await client.get(
        f"/api/v1/admin/stores/{seed_tenant.slug}/dropshipping/orders",
        headers=store_headers,
    )
    assert queue_res.status_code == 200
    assert len(queue_res.json()) == 1

    fulfill_res = await client.patch(
        f"/api/v1/admin/stores/{seed_tenant.slug}/dropshipping/orders/{order['id']}/fulfill",
        json={
            "fulfillmentStatus": "shipped",
            "supplierOrderRef": "CJ-PO-2026-881",
            "carrier": "DHL Express",
            "trackingNumber": "DHL99887766",
            "trackingUrl": "https://track.dhl.example.com/DHL99887766",
        },
        headers=store_headers,
    )
    assert fulfill_res.status_code == 200
    shipped = fulfill_res.json()
    assert shipped["status"] == "shipped"
    assert shipped["carrier"] == "DHL Express"
    assert shipped["trackingNumber"] == "DHL99887766"
    assert shipped["items"][0]["supplierOrderRef"] == "CJ-PO-2026-881"
    assert shipped["items"][0]["fulfillmentStatus"] == "shipped"

    # Customer sees carrier & tracking details via receipt lookup
    cust_order = await client.get(
        f"/api/v1/storefront/orders/{order_number}",
        headers=cust_headers,
    )
    assert cust_order.status_code == 200
    assert cust_order.json()["trackingNumber"] == "DHL99887766"

    # 8. Super admin toggles dropshipping OFF -> dropship portal immediately locks down (403)
    disable_res = await client.patch(
        f"/api/v1/tenants/{seed_tenant.id}",
        json={"dropshippingEnabled": False},
        headers=platform_headers,
    )
    assert disable_res.status_code == 200
    assert disable_res.json()["dropshippingEnabled"] is False

    assert (
        await client.get(
            f"/api/v1/admin/stores/{seed_tenant.slug}/dropshipping/suppliers",
            headers=store_headers,
        )
    ).status_code == 403
