import uuid
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.types import AIChatRequest, AIChatResponse, AIToolCall, AIUsage
from app.auth.jwt import create_access_token
from app.domains.ai.assistant import (
    FORBIDDEN_PUBLIC_FIELDS,
    MAX_TOOL_ITERATIONS,
    StorefrontToolRegistry,
)
from app.domains.catalog.models import Product, ProductVariant
from app.domains.tenants.models import Tenant


@pytest.mark.asyncio
async def test_phase4_storefront_assistant_tools_persistence_idor_and_loop_cap(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_tenant: Tenant,
    seed_platform_admin,
    monkeypatch: pytest.MonkeyPatch,
):
    tenant_b = Tenant(id=uuid.uuid4(), name="Beta Store", slug="beta-store", is_active=True)
    db_session.add(tenant_b)
    await db_session.flush()

    product_a = Product(
        id=uuid.uuid4(),
        tenant_id=seed_tenant.id,
        name="Apex Glide Shoe",
        slug="apex-glide-shoe",
        description="Responsive foam cushioning for daily road runs",
        base_price=Decimal("3499.00"),
        cost_price=Decimal("1200.00"),  # MUST NEVER leak to shopper or LLM!
        currency="INR",
        is_active=True,
    )
    product_b = Product(
        id=uuid.uuid4(),
        tenant_id=tenant_b.id,
        name="Beta Secret Shoe",
        slug="beta-secret-shoe",
        description="Responsive foam cushioning for Store B only",
        base_price=Decimal("999.00"),
        cost_price=Decimal("300.00"),
        currency="INR",
        is_active=True,
    )
    db_session.add_all([product_a, product_b])
    await db_session.flush()
    db_session.add(
        ProductVariant(
            id=uuid.uuid4(),
            tenant_id=seed_tenant.id,
            product_id=product_a.id,
            sku="GLIDE-10",
            name="UK 10",
            inventory_quantity=12,
            cost_price=Decimal("1150.00"),
            supplier_sku="SUP-SECRET-99",
            is_active=True,
        )
    )
    await db_session.commit()

    platform_headers = {
        "Authorization": f"Bearer {create_access_token(seed_platform_admin.id, seed_platform_admin.email, True)}"
    }

    # 1. Free plan store: status available=false, chat returns 403
    st_free = (
        await client.get("/api/v1/storefront/ai/status", params={"storeSlug": seed_tenant.slug})
    ).json()
    assert st_free["available"] is False
    assert (
        await client.post(
            "/api/v1/storefront/ai/chat",
            params={"storeSlug": seed_tenant.slug},
            json={"message": "Find shoes"},
        )
    ).status_code == 403

    # 2. Verify tool outputs NEVER leak cost_price, supplier_sku, or Store B products
    for t_name, t_args in [
        ("search_products", {"query": "shoe"}),
        ("get_product_details", {"slug": "apex-glide-shoe"}),
        ("check_stock", {"sku_or_slug": "GLIDE-10"}),
        ("get_store_info", {}),
    ]:
        tool_out, _ = await StorefrontToolRegistry.execute(
            db_session, tenant_id=seed_tenant.id, tool_name=t_name, arguments=t_args
        )
        raw_dump = str(tool_out)
        assert "Beta Secret Shoe" not in raw_dump
        assert "SUP-SECRET-99" not in raw_dump
        assert "1200" not in raw_dump
        assert "1150" not in raw_dump
        for forbidden in FORBIDDEN_PUBLIC_FIELDS:
            assert forbidden not in raw_dump

    # 3. Enable AI on paid Growth store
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
    st_on = (
        await client.get("/api/v1/storefront/ai/status", params={"storeSlug": seed_tenant.slug})
    ).json()
    assert st_on["available"] is True

    # 4. Scripted tool-calling provider: round 1 calls search_products, round 2 answers!
    class ScriptedToolProvider:
        name = "mock"

        def __init__(self):
            self.calls = 0

        async def generate(self, request: AIChatRequest) -> AIChatResponse:
            self.calls += 1
            if not any(m.role == "tool" for m in request.messages):
                return AIChatResponse(
                    content="",
                    provider="mock",
                    model="mock-chat-v1",
                    tool_calls=[
                        AIToolCall(
                            id="call_1",
                            name="search_products",
                            arguments={"query": "road runs"},
                        )
                    ],
                    usage=AIUsage(prompt_tokens=20, completion_tokens=10, total_tokens=30),
                )
            return AIChatResponse(
                content="Check out the Apex Glide Shoe (INR 3499.00) — currently in stock!",
                provider="mock",
                model="mock-chat-v1",
                usage=AIUsage(prompt_tokens=40, completion_tokens=15, total_tokens=55),
            )

        async def embed(self, request):
            raise NotImplementedError

    scripted = ScriptedToolProvider()
    monkeypatch.setattr("app.domains.ai.service.build_provider", lambda name, cfg: scripted)

    chat_res = await client.post(
        "/api/v1/storefront/ai/chat",
        params={"storeSlug": seed_tenant.slug},
        json={"message": "Do you have shoes for daily road runs?"},
    )
    assert chat_res.status_code == 200
    c1 = chat_res.json()
    conv_id = c1["conversationId"]
    sess_token = c1["sessionToken"]
    assert sess_token
    assert c1["toolsUsed"] == ["search_products"]
    assert c1["recommendedProducts"][0]["slug"] == "apex-glide-shoe"
    assert scripted.calls == 2

    # 5. IDOR & cross-tenant protection on conversation history & continuation
    assert (
        await client.get(
            f"/api/v1/storefront/ai/conversations/{conv_id}",
            params={"storeSlug": seed_tenant.slug},
        )
    ).status_code == 403
    assert (
        await client.get(
            f"/api/v1/storefront/ai/conversations/{conv_id}",
            params={"storeSlug": seed_tenant.slug},
            headers={"X-AI-Session": "wrong-token"},
        )
    ).status_code == 403
    assert (
        await client.get(
            f"/api/v1/storefront/ai/conversations/{conv_id}",
            params={"storeSlug": tenant_b.slug},
            headers={"X-AI-Session": sess_token},
        )
    ).status_code == 404

    hist_ok = await client.get(
        f"/api/v1/storefront/ai/conversations/{conv_id}",
        params={"storeSlug": seed_tenant.slug},
        headers={"X-AI-Session": sess_token},
    )
    assert hist_ok.status_code == 200
    assert len(hist_ok.json()["messages"]) == 2

    # 6. Bounded tool-calling loop guard: runaway provider stops at MAX_TOOL_ITERATIONS!
    class RunawayProvider:
        name = "mock"

        def __init__(self):
            self.calls = 0

        async def generate(self, request: AIChatRequest) -> AIChatResponse:
            self.calls += 1
            return AIChatResponse(
                content="",
                provider="mock",
                model="mock-chat-v1",
                tool_calls=[
                    AIToolCall(
                        id=f"loop_{self.calls}",
                        name="get_store_info",
                        arguments={},
                    )
                ],
                usage=AIUsage(prompt_tokens=10, completion_tokens=5, total_tokens=15),
            )

        async def embed(self, request):
            raise NotImplementedError

    runaway = RunawayProvider()
    monkeypatch.setattr("app.domains.ai.service.build_provider", lambda name, cfg: runaway)
    loop_res = await client.post(
        "/api/v1/storefront/ai/chat",
        params={"storeSlug": seed_tenant.slug},
        json={"message": "Loop forever"},
    )
    assert loop_res.status_code == 200
    assert runaway.calls == MAX_TOOL_ITERATIONS
