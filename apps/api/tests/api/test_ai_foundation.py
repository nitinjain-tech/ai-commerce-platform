import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.jwt import create_access_token
from app.core.security import hash_password
from app.domains.ai.models import AIUsageLog
from app.domains.auth.models import AuditLog, Membership, User
from app.domains.tenants.models import Tenant


@pytest.mark.asyncio
async def test_ai_foundation_gates_config_usage_and_isolation(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_tenant: Tenant,
    seed_user: User,
    seed_platform_admin: User,
    monkeypatch: pytest.MonkeyPatch,
):
    # Create second tenant + store admins for both stores
    tenant_b = Tenant(
        id=uuid.uuid4(),
        name="Beta Goods",
        slug="beta-goods",
        domain="beta.localhost",
        is_active=True,
    )
    admin_a = User(
        id=uuid.uuid4(),
        email="admin-a@apex.local",
        password_hash=hash_password("AdminPass123!"),
        display_name="Admin A",
        is_active=True,
    )
    admin_b = User(
        id=uuid.uuid4(),
        email="admin-b@beta.local",
        password_hash=hash_password("AdminPass123!"),
        display_name="Admin B",
        is_active=True,
    )
    db_session.add_all([tenant_b, admin_a, admin_b])
    await db_session.flush()
    db_session.add_all(
        [
            Membership(user_id=admin_a.id, tenant_id=seed_tenant.id, role="store_admin", is_active=True),
            Membership(user_id=admin_b.id, tenant_id=tenant_b.id, role="store_admin", is_active=True),
        ]
    )
    await db_session.commit()

    platform_headers = {
        "Authorization": f"Bearer {create_access_token(seed_platform_admin.id, seed_platform_admin.email, True)}"
    }
    admin_a_headers = {
        "Authorization": f"Bearer {create_access_token(admin_a.id, admin_a.email, False)}"
    }
    admin_b_headers = {
        "Authorization": f"Bearer {create_access_token(admin_b.id, admin_b.email, False)}"
    }
    customer_headers = {
        "Authorization": f"Bearer {create_access_token(seed_user.id, seed_user.email, False)}"
    }

    # 1. RBAC enforcement
    assert (await client.get("/api/v1/platform/ai/config")).status_code == 401
    assert (await client.get("/api/v1/platform/ai/config", headers=admin_a_headers)).status_code == 403
    assert (await client.get("/api/v1/platform/ai/config", headers=customer_headers)).status_code == 403
    assert (
        await client.get(f"/api/v1/admin/stores/{tenant_b.slug}/ai/status", headers=admin_a_headers)
    ).status_code == 403

    # 2. Free Starter plan cannot enable AI or carry positive AI quota
    bad_starter = await client.patch(
        "/api/v1/platform/subscriptions/plans/starter",
        json={"allowAi": True, "aiMonthlyTokenQuota": 50000},
        headers=platform_headers,
    )
    assert bad_starter.status_code == 400

    # Verify Starter plan defaults
    plans = (await client.get("/api/v1/subscriptions/plans")).json()
    by_code = {p["code"]: p for p in plans}
    assert by_code["starter"]["allowAi"] is False
    assert by_code["starter"]["aiMonthlyTokenQuota"] == 0
    assert by_code["growth"]["allowAi"] is True
    assert by_code["growth"]["aiMonthlyTokenQuota"] == 250_000
    assert by_code["pro"]["allowAi"] is True

    # 3. Free plan store is blocked even if tenant.ai_enabled is toggled ON
    toggle_on = await client.patch(
        f"/api/v1/platform/ai/tenants/{seed_tenant.id}",
        json={"aiEnabled": True},
        headers=platform_headers,
    )
    assert toggle_on.status_code == 200
    assert toggle_on.json()["isEntitled"] is False
    assert toggle_on.json()["blockCode"] == "plan_upgrade_required"

    ping_free = await client.post(
        f"/api/v1/admin/stores/{seed_tenant.slug}/ai/ping",
        json={"prompt": "hello"},
        headers=admin_a_headers,
    )
    assert ping_free.status_code == 403

    # 4. Paid Growth plan with tenant.ai_enabled=False is still blocked
    await client.patch(
        f"/api/v1/platform/subscriptions/{seed_tenant.id}",
        json={"planCode": "growth", "status": "active"},
        headers=platform_headers,
    )
    await client.patch(
        f"/api/v1/platform/ai/tenants/{seed_tenant.id}",
        json={"aiEnabled": False},
        headers=platform_headers,
    )
    status_disabled = await client.get(
        f"/api/v1/admin/stores/{seed_tenant.slug}/ai/status",
        headers=admin_a_headers,
    )
    assert status_disabled.status_code == 200
    assert status_disabled.json()["isEntitled"] is False
    assert status_disabled.json()["tenantAiEnabled"] is False

    ping_disabled = await client.post(
        f"/api/v1/admin/stores/{seed_tenant.slug}/ai/ping",
        json={"prompt": "hello"},
        headers=admin_a_headers,
    )
    assert ping_disabled.status_code == 403

    # 5. Super Admin enables AI on paid Growth store -> ping succeeds & logs usage
    await client.patch(
        f"/api/v1/platform/ai/tenants/{seed_tenant.id}",
        json={"aiEnabled": True},
        headers=platform_headers,
    )
    ping_ok = await client.post(
        f"/api/v1/admin/stores/{seed_tenant.slug}/ai/ping",
        json={"prompt": "Check gateway status"},
        headers={**admin_a_headers, "X-Request-Id": "req-ai-001"},
    )
    assert ping_ok.status_code == 200
    ping_data = ping_ok.json()
    assert ping_data["provider"] == "mock"
    assert ping_data["model"] == "mock-chat-v1"
    assert ping_data["totalTokens"] > 0

    # Verify Store A usage updated and Store B usage remains isolated at 0
    usage_a = (
        await client.get(
            f"/api/v1/admin/stores/{seed_tenant.slug}/ai/usage",
            headers=admin_a_headers,
        )
    ).json()
    assert usage_a["requestsCount"] == 1
    assert usage_a["totalTokens"] == ping_data["totalTokens"]
    assert usage_a["byFeature"][0]["feature"] == "admin_diagnostics"

    usage_b = (
        await client.get(
            f"/api/v1/admin/stores/{tenant_b.slug}/ai/usage",
            headers=admin_b_headers,
        )
    ).json()
    assert usage_b["requestsCount"] == 0
    assert usage_b["totalTokens"] == 0

    # 6. Single-active-provider guard & allowlist validation
    wrong_provider = await client.patch(
        f"/api/v1/platform/ai/tenants/{seed_tenant.id}",
        json={"chatProvider": "gemini", "chatModel": "gemini-3.5-flash-lite"},
        headers=platform_headers,
    )
    assert wrong_provider.status_code == 400

    bad_model = await client.patch(
        f"/api/v1/platform/ai/tenants/{seed_tenant.id}",
        json={"chatProvider": "mock", "chatModel": "non-existent-model"},
        headers=platform_headers,
    )
    assert bad_model.status_code == 400

    partial_override = await client.patch(
        f"/api/v1/platform/ai/tenants/{seed_tenant.id}",
        json={"chatModel": "mock-chat-v1"},
        headers=platform_headers,
    )
    assert partial_override.status_code == 400

    # Switching active AI_PROVIDER in env to 'openai' without OPENAI_API_KEY fails loudly (503)
    # and logs auth_error — even though DB row was originally seeded with 'mock'!
    from app.core.config import get_settings

    monkeypatch.setenv("AI_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "")
    get_settings.cache_clear()
    try:
        cfg_openai = (
            await client.get("/api/v1/platform/ai/config", headers=platform_headers)
        ).json()
        assert cfg_openai["activeProvider"] == "openai"
        assert cfg_openai["activeProviderKeyConfigured"] is False
        assert cfg_openai["defaultChatModel"] == "gpt-4o-mini"

        ping_no_key = await client.post(
            f"/api/v1/admin/stores/{seed_tenant.slug}/ai/ping",
            json={"prompt": "Should fail loudly"},
            headers=admin_a_headers,
        )
        assert ping_no_key.status_code == 503
    finally:
        monkeypatch.setenv("AI_PROVIDER", "mock")
        get_settings.cache_clear()

    # Error row persisted to usage ledger without raw prompt text
    logs = list(
        (
            await db_session.execute(
                select(AIUsageLog).where(AIUsageLog.tenant_id == seed_tenant.id)
            )
        )
        .scalars()
        .all()
    )
    assert len(logs) == 2
    error_logs = [row for row in logs if row.status == "error"]
    assert len(error_logs) == 1
    assert error_logs[0].provider == "openai"
    assert error_logs[0].error_code == "auth_error"
    assert error_logs[0].prompt_hash is not None

    # Reset tenant override back to inherit platform default
    reset_override = await client.patch(
        f"/api/v1/platform/ai/tenants/{seed_tenant.id}",
        json={"chatProvider": None, "chatModel": None},
        headers=platform_headers,
    )
    assert reset_override.status_code == 200
    assert reset_override.json()["effectiveChatProvider"] == "mock"
    assert reset_override.json()["effectiveChatModel"] == "mock-chat-v1"

    # 7. Per-tenant monthly token budget exhaustion -> 429
    budget_tight = await client.patch(
        f"/api/v1/platform/ai/tenants/{seed_tenant.id}",
        json={"monthlyTokenBudget": ping_data["totalTokens"]},
        headers=platform_headers,
    )
    assert budget_tight.status_code == 200
    assert budget_tight.json()["blockCode"] == "quota_exceeded"

    ping_quota = await client.post(
        f"/api/v1/admin/stores/{seed_tenant.slug}/ai/ping",
        json={"prompt": "Over budget"},
        headers=admin_a_headers,
    )
    assert ping_quota.status_code == 429

    # 8. Super Admin global kill-switch -> 503
    kill_on = await client.patch(
        "/api/v1/platform/ai/config",
        json={"aiGloballyEnabled": False},
        headers=platform_headers,
    )
    assert kill_on.status_code == 200
    assert kill_on.json()["aiGloballyEnabled"] is False

    ping_killed = await client.post(
        f"/api/v1/admin/stores/{seed_tenant.slug}/ai/ping",
        json={"prompt": "Global kill"},
        headers=admin_a_headers,
    )
    assert ping_killed.status_code == 503

    # 9. Platform usage overview rolls up across tenants
    plat_usage = await client.get("/api/v1/platform/ai/usage", headers=platform_headers)
    assert plat_usage.status_code == 200
    assert plat_usage.json()["totalRequests"] == 2
    assert plat_usage.json()["totalErrors"] == 1

    # 10. Super Admin can update Growth plan AI quota dynamically
    upd_growth = await client.patch(
        "/api/v1/platform/subscriptions/plans/growth",
        json={"aiMonthlyTokenQuota": 500_000},
        headers=platform_headers,
    )
    assert upd_growth.status_code == 200
    assert upd_growth.json()["aiMonthlyTokenQuota"] == 500_000

    # 11. Audit trail records AI config changes
    actions = list((await db_session.execute(select(AuditLog.action))).scalars().all())
    assert "platform.tenant_ai_config_updated" in actions
    assert "platform.ai_config_updated" in actions
    assert "platform.plan_pricing_updated" in actions
