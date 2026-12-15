import hashlib
import hmac
import time
import uuid
from decimal import Decimal

import jwt as pyjwt
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.jwt import decode_access_token
from app.core.config import _DEV_DEFAULT_JWT_SECRET, Settings, get_settings
from app.core.errors import BadRequestError, UnauthorizedError
from app.core.payment_security import (
    claim_webhook_event,
    verify_razorpay_webhook_signature,
    verify_settlement_match,
    verify_stripe_webhook_signature,
)
from app.core.security import hash_password
from app.domains.auth.models import Membership, User
from app.domains.catalog.models import Product, ProductVariant
from app.domains.tenants.models import Tenant


def test_production_settings_fail_fast():
    with pytest.raises(RuntimeError, match="JWT_SECRET_KEY"):
        Settings(
            ENVIRONMENT="production",
            JWT_SECRET_KEY=_DEV_DEFAULT_JWT_SECRET,
            CORS_ORIGINS=["https://commerce.example.com"],
        ).validate_runtime_security()

    with pytest.raises(RuntimeError, match="Wildcard CORS"):
        Settings(
            ENVIRONMENT="production",
            JWT_SECRET_KEY="A" * 48,
            CORS_ORIGINS=["*"],
        ).validate_runtime_security()

    # Valid production settings pass cleanly
    Settings(
        ENVIRONMENT="production",
        JWT_SECRET_KEY="A" * 48,
        CORS_ORIGINS=["https://commerce.example.com"],
    ).validate_runtime_security()


def test_jwt_issuer_and_audience_enforcement():
    cfg = get_settings()
    forged_payload = {
        "sub": str(uuid.uuid4()),
        "email": "forged@example.com",
        "is_platform_admin": True,
        "memberships": [],
        "iss": "rogue-issuer",
        "aud": cfg.JWT_AUDIENCE,
        "iat": int(time.time()),
        "exp": int(time.time()) + 300,
    }
    token = pyjwt.encode(forged_payload, cfg.JWT_SECRET_KEY, algorithm=cfg.JWT_ALGORITHM)
    with pytest.raises(UnauthorizedError):
        decode_access_token(token)


@pytest.mark.asyncio
async def test_guest_order_lookup_privacy_and_status_state_machine(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_tenant: Tenant,
    seed_user: User,
):
    admin = User(
        id=uuid.uuid4(),
        email="ordersec-admin@apex.local",
        password_hash=hash_password("AdminPass123!"),
        display_name="Order Admin",
        is_active=True,
        is_platform_admin=False,
    )
    other_customer = User(
        id=uuid.uuid4(),
        email="other-shopper@example.com",
        password_hash=hash_password("OtherPass123!"),
        display_name="Other Shopper",
        is_active=True,
        is_platform_admin=False,
    )
    db_session.add_all([admin, other_customer])
    await db_session.flush()
    db_session.add(
        Membership(
            user_id=admin.id,
            tenant_id=seed_tenant.id,
            role="store_admin",
            is_active=True,
        )
    )

    prod = Product(
        id=uuid.uuid4(),
        tenant_id=seed_tenant.id,
        name="Security Test Jersey",
        slug="sec-test-jersey",
        base_price=Decimal("49.99"),
        currency="USD",
        is_active=True,
    )
    db_session.add(prod)
    await db_session.flush()
    variant = ProductVariant(
        id=uuid.uuid4(),
        tenant_id=seed_tenant.id,
        product_id=prod.id,
        sku="SEC-JER-01",
        name="Large",
        inventory_quantity=20,
        low_stock_threshold=3,
        is_active=True,
    )
    db_session.add(variant)
    await db_session.commit()

    # Guest adds to cart with a weak fixed cart token -> server issues strong token
    cart_res = await client.post(
        "/api/v1/storefront/cart/items",
        json={"variantId": str(variant.id), "quantity": 1},
        headers={"X-Tenant-Slug": seed_tenant.slug, "X-Cart-Session": "weak123"},
    )
    assert cart_res.status_code == 201
    strong_cart_token = cart_res.json()["sessionToken"]
    assert strong_cart_token and len(strong_cart_token) >= 32
    assert strong_cart_token != "weak123"

    # Guest checkout
    checkout_res = await client.post(
        "/api/v1/storefront/checkout",
        json={
            "customerEmail": "guest-buyer@example.com",
            "customerName": "Guest Buyer",
            "shippingAddress": {
                "line1": "742 Evergreen Terrace",
                "city": "Springfield",
                "postalCode": "62704",
                "country": "US",
            },
        },
        headers={"X-Tenant-Slug": seed_tenant.slug, "X-Cart-Session": strong_cart_token},
    )
    assert checkout_res.status_code == 201
    order_data = checkout_res.json()
    order_number = order_data["orderNumber"]
    receipt_token = order_data["receiptToken"]
    assert receipt_token and len(receipt_token) >= 24
    assert order_data["paymentStatus"] == "unpaid"

    # 1. Anonymous lookup without token -> 401 (blocks order PII scraping)
    anon_res = await client.get(
        f"/api/v1/storefront/orders/{order_number}",
        headers={"X-Tenant-Slug": seed_tenant.slug},
    )
    assert anon_res.status_code == 401

    # 2. Wrong receipt token -> 403
    bad_tok_res = await client.get(
        f"/api/v1/storefront/orders/{order_number}",
        headers={"X-Tenant-Slug": seed_tenant.slug, "X-Order-Token": "wrong-token-value"},
    )
    assert bad_tok_res.status_code == 403

    # 3. Different authenticated user -> 403
    other_login = await client.post(
        "/api/v1/auth/login",
        json={"email": other_customer.email, "password": "OtherPass123!"},
    )
    other_jwt = other_login.json()["accessToken"]
    other_res = await client.get(
        f"/api/v1/storefront/orders/{order_number}",
        headers={"Authorization": f"Bearer {other_jwt}", "X-Tenant-Slug": seed_tenant.slug},
    )
    assert other_res.status_code == 403

    # 4. Valid X-Order-Token -> 200 and receiptToken is NOT re-exposed
    ok_res = await client.get(
        f"/api/v1/storefront/orders/{order_number}",
        headers={"X-Tenant-Slug": seed_tenant.slug, "X-Order-Token": receipt_token},
    )
    assert ok_res.status_code == 200
    assert ok_res.json()["customerEmail"] == "guest-buyer@example.com"
    assert ok_res.json()["receiptToken"] is None

    # 5. Monotonic order status state machine: advance to delivered, block rollback to pending
    admin_login = await client.post(
        "/api/v1/auth/login",
        json={"email": admin.email, "password": "AdminPass123!"},
    )
    admin_jwt = admin_login.json()["accessToken"]
    deliver_res = await client.patch(
        f"/api/v1/admin/stores/{seed_tenant.slug}/orders/{order_data['id']}/status",
        json={"status": "delivered"},
        headers={"Authorization": f"Bearer {admin_jwt}"},
    )
    assert deliver_res.status_code == 200

    rollback_res = await client.patch(
        f"/api/v1/admin/stores/{seed_tenant.slug}/orders/{order_data['id']}/status",
        json={"status": "pending"},
        headers={"Authorization": f"Bearer {admin_jwt}"},
    )
    assert rollback_res.status_code == 400


@pytest.mark.asyncio
async def test_media_upload_magic_bytes_url_validation_and_headers(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_tenant: Tenant,
):
    admin = User(
        id=uuid.uuid4(),
        email="mediasec@apex.local",
        password_hash=hash_password("AdminPass123!"),
        display_name="Media Sec Admin",
        is_active=True,
        is_platform_admin=False,
    )
    db_session.add(admin)
    await db_session.flush()
    db_session.add(
        Membership(
            user_id=admin.id,
            tenant_id=seed_tenant.id,
            role="store_admin",
            is_active=True,
        )
    )
    await db_session.commit()

    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": admin.email, "password": "AdminPass123!"},
    )
    headers = {"Authorization": f"Bearer {login_res.json()['accessToken']}"}

    # 1. Spoofed script disguised as .png -> 400
    script_payload = b"<html><script>alert('xss')</script></html>"
    res_xss = await client.post(
        f"/api/v1/admin/stores/{seed_tenant.slug}/storage/upload",
        files={"file": ("exploit.png", script_payload, "image/png")},
        headers=headers,
    )
    assert res_xss.status_code == 400

    # 2. Invalid non-image binary bytes disguised as .png -> 400
    res_corrupt = await client.post(
        f"/api/v1/admin/stores/{seed_tenant.slug}/storage/upload",
        files={"file": ("corrupt.png", b"NOT_A_REAL_IMAGE_PAYLOAD", "image/png")},
        headers=headers,
    )
    assert res_corrupt.status_code == 400

    # 2b. Genuine JPEG uploaded with .jpg or .png extension is detected safely and served as image/jpeg
    res_jpeg_compat = await client.post(
        f"/api/v1/admin/stores/{seed_tenant.slug}/storage/upload",
        files={"file": ("photo.png", b"\xff\xd8\xff\xe0\x00\x10JFIF", "image/png")},
        headers=headers,
    )
    assert res_jpeg_compat.status_code == 200
    assert res_jpeg_compat.json()["filename"].endswith(".jpg")
    jpeg_get = await client.get(res_jpeg_compat.json()["url"])
    assert jpeg_get.status_code == 200
    assert jpeg_get.headers["content-type"] == "image/jpeg"
    assert jpeg_get.headers["cross-origin-resource-policy"] == "cross-origin"

    # 2c. Missing legacy /uploads/ returns 404 text/plain with cross-origin CORP (no CORB JSON block)
    legacy_404 = await client.get("/uploads/new-store/missing_old_image.png")
    assert legacy_404.status_code == 404
    assert legacy_404.headers["content-type"].startswith("text/plain")
    assert legacy_404.headers["cross-origin-resource-policy"] == "cross-origin"

    # 3. Genuine PNG header succeeds and serves strict sandbox CSP + nosniff
    res_ok = await client.post(
        f"/api/v1/admin/stores/{seed_tenant.slug}/storage/upload",
        files={"file": ("logo.png", b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR", "text/html")},
        headers=headers,
    )
    assert res_ok.status_code == 200
    media_get = await client.get(res_ok.json()["url"])
    assert media_get.status_code == 200
    assert media_get.headers["content-type"] == "image/png"
    assert media_get.headers["x-content-type-options"] == "nosniff"
    assert "sandbox" in media_get.headers["content-security-policy"]

    # 4. Unsafe javascript:/SSRF metadata URL rejected on product/store schemas
    bad_prod = await client.post(
        f"/api/v1/admin/stores/{seed_tenant.slug}/catalog/products",
        json={
            "name": "Bad Image Product",
            "slug": "bad-image-product",
            "basePrice": 100,
            "variants": [{"sku": "BAD-01", "name": "Std", "inventoryQuantity": 5}],
            "images": [{"url": "javascript:alert(1)", "isThumbnail": True}],
        },
        headers=headers,
    )
    assert bad_prod.status_code == 422

    bad_logo = await client.patch(
        f"/api/v1/admin/stores/{seed_tenant.slug}/settings",
        json={"logoUrl": "https://169.254.169.254/latest/meta-data/"},
        headers=headers,
    )
    assert bad_logo.status_code == 422


@pytest.mark.asyncio
async def test_csv_formula_injection_csrf_bruteforce_and_payment_security(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_tenant: Tenant,
    seed_user: User,
):
    admin = User(
        id=uuid.uuid4(),
        email="csvsec@apex.local",
        password_hash=hash_password("AdminPass123!"),
        display_name="CSV Admin",
        is_active=True,
        is_platform_admin=False,
    )
    db_session.add(admin)
    await db_session.flush()
    db_session.add(
        Membership(
            user_id=admin.id,
            tenant_id=seed_tenant.id,
            role="store_admin",
            is_active=True,
        )
    )
    prod = Product(
        id=uuid.uuid4(),
        tenant_id=seed_tenant.id,
        name="=CMD('calc')",
        slug="formula-product",
        base_price=Decimal("50.00"),
        currency="INR",
        is_active=True,
    )
    db_session.add(prod)
    await db_session.flush()
    db_session.add(
        ProductVariant(
            id=uuid.uuid4(),
            tenant_id=seed_tenant.id,
            product_id=prod.id,
            sku="+SUM(1,2)",
            name="Standard",
            inventory_quantity=5,
            low_stock_threshold=2,
            is_active=True,
        )
    )
    await db_session.commit()

    admin_login = await client.post(
        "/api/v1/auth/login",
        json={"email": admin.email, "password": "AdminPass123!"},
    )
    admin_jwt = admin_login.json()["accessToken"]
    headers = {"Authorization": f"Bearer {admin_jwt}"}

    # 1. Verify security headers & Cache-Control: no-store on sensitive routes
    me_res = await client.get("/api/v1/auth/me", headers=headers)
    assert me_res.status_code == 200
    assert me_res.headers["x-frame-options"] == "DENY"
    assert me_res.headers["x-content-type-options"] == "nosniff"
    assert "no-store" in me_res.headers["cache-control"]

    # 2. CSV formula injection neutralization
    export_res = await client.get(
        f"/api/v1/admin/stores/{seed_tenant.slug}/inventory/export.csv",
        headers=headers,
    )
    assert export_res.status_code == 200
    assert "'=CMD('calc')" in export_res.text
    assert "'+SUM(1,2)" in export_res.text

    # 3. Untrusted cross-site Origin blocked on cookie /auth/refresh & /auth/logout
    csrf_res = await client.post(
        "/api/v1/auth/refresh",
        headers={"Origin": "https://evil-phishing.example.com"},
    )
    assert csrf_res.status_code == 403

    # 4. Weak password rejected on registration
    weak_reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "weakuser@example.com",
            "displayName": "Weak User",
            "password": "lowercaseonly",
        },
    )
    assert weak_reg.status_code == 422

    # 5. Repeated failed logins trigger account lockout (429)
    for _ in range(5):
        fail_res = await client.post(
            "/api/v1/auth/login",
            json={"email": seed_user.email, "password": "WrongPassword1!"},
        )
        assert fail_res.status_code == 401
    locked_res = await client.post(
        "/api/v1/auth/login",
        json={"email": seed_user.email, "password": "CustomerPass123!"},
    )
    assert locked_res.status_code == 429

    # 6. Payment Gateway Foundation checks (Razorpay + Stripe HMAC, replay, settlement match)
    secret = "whsec_test_secret_key_12345"
    body = b'{"event":"payment.captured","payload":{"amount":12500}}'
    rzp_sig = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    assert verify_razorpay_webhook_signature(body, rzp_sig, secret) is True
    assert verify_razorpay_webhook_signature(body + b" ", rzp_sig, secret) is False

    now_ts = 1_700_000_000
    signed = f"{now_ts}.".encode() + body
    stripe_sig = hmac.new(secret.encode(), signed, hashlib.sha256).hexdigest()
    stripe_hdr = f"t={now_ts},v1={stripe_sig}"
    assert verify_stripe_webhook_signature(body, stripe_hdr, secret, current_timestamp=now_ts + 10) is True
    assert verify_stripe_webhook_signature(body, stripe_hdr, secret, current_timestamp=now_ts + 900) is False

    # Settlement guard catches price or currency tampering
    verify_settlement_match(Decimal("125.00"), "USD", 12500, "USD")
    with pytest.raises(BadRequestError):
        verify_settlement_match(Decimal("125.00"), "USD", 100, "USD")
    with pytest.raises(BadRequestError):
        verify_settlement_match(Decimal("125.00"), "INR", 12500, "USD")

    # Idempotent webhook event deduplication
    ev1, claimed1 = await claim_webhook_event(
        db_session,
        provider="razorpay",
        event_id="evt_unique_001",
        event_type="payment.captured",
        raw_body=body,
        signature_verified=True,
        tenant_id=seed_tenant.id,
    )
    assert claimed1 is True
    assert ev1.signature_verified is True
    ev2, claimed2 = await claim_webhook_event(
        db_session,
        provider="razorpay",
        event_id="evt_unique_001",
        event_type="payment.captured",
        raw_body=body,
        signature_verified=True,
        tenant_id=seed_tenant.id,
    )
    assert claimed2 is False
    assert ev2.id == ev1.id
