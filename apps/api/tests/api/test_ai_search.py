import uuid
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.jwt import create_access_token
from app.core.security import hash_password
from app.domains.ai.models import ProductEmbedding
from app.domains.ai.search import query_embedding_cache
from app.domains.auth.models import Membership, User
from app.domains.catalog.models import Product
from app.domains.jobs.models import BackgroundJob
from app.domains.tenants.models import Tenant


@pytest.mark.asyncio
async def test_phase3_outbox_hybrid_search_cache_isolation_and_fallback(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_tenant: Tenant,
    seed_platform_admin: User,
    monkeypatch: pytest.MonkeyPatch,
):
    query_embedding_cache.clear()
    tenant_b = Tenant(id=uuid.uuid4(), name="Beta Shop", slug="beta-shop", is_active=True)
    admin_a = User(
        id=uuid.uuid4(),
        email="search-a@apex.local",
        password_hash=hash_password("AdminPass123!"),
        display_name="Admin A",
        is_active=True,
    )
    db_session.add_all([tenant_b, admin_a])
    await db_session.flush()
    db_session.add(
        Membership(user_id=admin_a.id, tenant_id=seed_tenant.id, role="store_admin", is_active=True)
    )
    await db_session.commit()

    platform_headers = {
        "Authorization": f"Bearer {create_access_token(seed_platform_admin.id, seed_platform_admin.email, True)}"
    }
    admin_headers = {
        "Authorization": f"Bearer {create_access_token(admin_a.id, admin_a.email, False)}"
    }

    # 1. Create two products in Store A via catalog API -> outbox jobs must be enqueued!
    p1_res = await client.post(
        f"/api/v1/admin/stores/{seed_tenant.slug}/catalog/products",
        json={
            "name": "Aero Velocity Runner",
            "slug": "aero-velocity-runner",
            "description": "Breathable mesh marathon running footwear with cushioned foam sole",
            "basePrice": 4999,
            "variants": [{"sku": "AERO-42", "name": "UK 9", "inventoryQuantity": 10}],
        },
        headers=admin_headers,
    )
    assert p1_res.status_code == 201
    p1_id = uuid.UUID(p1_res.json()["id"])

    p2_res = await client.post(
        f"/api/v1/admin/stores/{seed_tenant.slug}/catalog/products",
        json={
            "name": "Insulated Steel Flask",
            "slug": "insulated-steel-flask",
            "description": "Keeps water ice cold for 24 hours during hikes",
            "basePrice": 899,
            "variants": [{"sku": "FLK-750", "name": "750ml", "inventoryQuantity": 20}],
        },
        headers=admin_headers,
    )
    assert p2_res.status_code == 201

    # Seed a product directly in Store B to prove cross-tenant search isolation
    prod_b = Product(
        id=uuid.uuid4(),
        tenant_id=tenant_b.id,
        name="Secret Beta Runner",
        slug="secret-beta-runner",
        description="Breathable marathon running footwear for Store B only",
        base_price=Decimal("3999.00"),
        currency="INR",
        is_active=True,
    )
    db_session.add(prod_b)
    await db_session.commit()

    jobs = list(
        (
            await db_session.execute(
                select(BackgroundJob).where(
                    BackgroundJob.tenant_id == seed_tenant.id,
                    BackgroundJob.task_name == "ai.index_product",
                    BackgroundJob.status == "pending",
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(jobs) == 2

    # 2. Free plan: reindex blocked (403), public storefront search degrades gracefully to lexical (200!)
    assert (
        await client.post(
            f"/api/v1/admin/stores/{seed_tenant.slug}/ai/search/reindex",
            json={},
            headers=admin_headers,
        )
    ).status_code == 403

    lex_res = await client.get(
        "/api/v1/catalog/search",
        params={"storeSlug": seed_tenant.slug, "q": "AERO-42"},
    )
    assert lex_res.status_code == 200
    lex_data = lex_res.json()
    assert lex_data["mode"] == "lexical"
    assert lex_data["fallbackReason"] == "plan_upgrade_required"
    assert lex_data["hits"][0]["product"]["slug"] == "aero-velocity-runner"

    # 3. Upgrade Store A to paid Growth + enable AI -> reindex embeds both products & completes outbox jobs
    await client.patch(
        f"/api/v1/platform/subscriptions/{seed_tenant.id}",
        json={"planCode": "growth", "status": "active"},
        headers=platform_headers,
    )
    await client.patch(
        f"/api/v1/platform/ai/tenants/{seed_tenant.id}",
        json={"aiEnabled": True},
        headers=platform_headers,
    )

    reindex_1 = await client.post(
        f"/api/v1/admin/stores/{seed_tenant.slug}/ai/search/reindex",
        json={"force": False},
        headers=platform_headers,
    )
    assert reindex_1.status_code == 200
    r1 = reindex_1.json()
    assert r1["indexedCount"] == 2
    assert r1["skippedCount"] == 0
    assert r1["completedJobsCount"] == 2

    # 4. Second reindex with no changes skips both (content_hash DB cache!)
    reindex_2 = await client.post(
        f"/api/v1/admin/stores/{seed_tenant.slug}/ai/search/reindex",
        json={"force": False},
        headers=admin_headers,
    )
    assert reindex_2.status_code == 200
    assert reindex_2.json()["indexedCount"] == 0
    assert reindex_2.json()["skippedCount"] == 2

    # 5. Hybrid storefront search returns mode='hybrid', excludes Store B product, and caches repeat query!
    hyb_1 = await client.get(
        "/api/v1/catalog/search",
        params={"storeSlug": seed_tenant.slug, "q": "cushioned marathon running"},
    )
    assert hyb_1.status_code == 200
    h1 = hyb_1.json()
    assert h1["mode"] == "hybrid"
    assert h1["cacheHit"] is False
    slugs = [h["product"]["slug"] for h in h1["hits"]]
    assert slugs[0] == "aero-velocity-runner"
    assert "secret-beta-runner" not in slugs

    hyb_2 = await client.get(
        "/api/v1/catalog/search",
        params={"storeSlug": seed_tenant.slug, "q": "  Cushioned  Marathon Running "},
    )
    assert hyb_2.status_code == 200
    assert hyb_2.json()["cacheHit"] is True

    # 6. Vector-space mismatch guard: stale model embedding is reported as stale & excluded from hybrid
    emb_rows = list(
        (
            await db_session.execute(
                select(ProductEmbedding).where(ProductEmbedding.tenant_id == seed_tenant.id)
            )
        )
        .scalars()
        .all()
    )
    for row in emb_rows:
        row.model = "legacy-other-model"
    await db_session.commit()

    idx_status = (
        await client.get(
            f"/api/v1/admin/stores/{seed_tenant.slug}/ai/search/status",
            headers=admin_headers,
        )
    ).json()
    assert idx_status["indexedProductsCount"] == 0
    assert idx_status["staleProductsCount"] == 2

    stale_fallback = (
        await client.get(
            "/api/v1/catalog/search",
            params={"storeSlug": seed_tenant.slug, "q": "marathon"},
        )
    ).json()
    assert stale_fallback["mode"] == "lexical"
    assert stale_fallback["fallbackReason"] == "no_embeddings_indexed"

    # 7. Updating a product marks its embedding stale & enqueues outbox job; reindex refreshes it
    await client.post(
        f"/api/v1/admin/stores/{seed_tenant.slug}/ai/search/reindex",
        json={"force": False},
        headers=admin_headers,
    )
    upd = await client.put(
        f"/api/v1/admin/stores/{seed_tenant.slug}/catalog/products/{p1_id}",
        json={"description": "Updated carbon-plate marathon racer with ultralight upper"},
        headers=admin_headers,
    )
    assert upd.status_code == 200

    idx_after_edit = (
        await client.get(
            f"/api/v1/admin/stores/{seed_tenant.slug}/ai/search/status",
            headers=admin_headers,
        )
    ).json()
    assert idx_after_edit["staleProductsCount"] == 1
    assert idx_after_edit["pendingJobsCount"] == 1

    reindex_delta = (
        await client.post(
            f"/api/v1/admin/stores/{seed_tenant.slug}/ai/search/reindex",
            json={"force": False},
            headers=admin_headers,
        )
    ).json()
    assert reindex_delta["indexedCount"] == 1
    assert reindex_delta["skippedCount"] == 1

    # 8. Deleting a product cascades and removes its ProductEmbedding row
    del_res = await client.delete(
        f"/api/v1/admin/stores/{seed_tenant.slug}/catalog/products/{p1_id}",
        headers=admin_headers,
    )
    assert del_res.status_code == 204
    remaining_embs = list(
        (
            await db_session.execute(
                select(ProductEmbedding).where(ProductEmbedding.product_id == p1_id)
            )
        )
        .scalars()
        .all()
    )
    assert len(remaining_embs) == 0
