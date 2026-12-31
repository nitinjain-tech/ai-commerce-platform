import json
import re
import uuid
from decimal import Decimal
from pathlib import Path
from typing import Iterable, Set

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.jwt import create_access_token
from app.core.config import Settings
from app.domains.ai.assistant import (
    FORBIDDEN_PUBLIC_FIELDS,
    StorefrontToolRegistry,
    format_customer_message_for_llm,
)
from app.domains.ai.copilot import build_product_copy_prompt
from app.domains.ai.schemas import ProductCopyRequest, SearchReindexRequest
from app.domains.ai.search import AISearchService, query_embedding_cache
from app.domains.catalog.models import Category, Product, ProductVariant
from app.domains.tenants.models import Tenant

GOLDEN_PATH = Path(__file__).parent / "golden_dataset.json"
_NUMBER_RE = re.compile(r"(?<![A-Za-z0-9-])\d+(?:,\d{3})*(?:\.\d+)?%?")


def _canonical_number(raw: str) -> str:
    """Normalize '200.00' -> '200' and '60.0' -> '60' without stripping integer trailing zeros."""
    cleaned = str(raw).replace(",", "").rstrip("%")
    if "." in cleaned:
        cleaned = cleaned.rstrip("0").rstrip(".")
    return cleaned or "0"


def evaluate_brief_grounding(brief_text: str, allowed_numbers: Iterable[str]) -> Set[str]:
    """
    Lightweight deterministic grounding evaluator:
    Returns any numeric token >= 10 (or percentage) in `brief_text` that does NOT appear
    in the verified `allowed_numbers` fact sheet (catches invented revenues/margins).
    """
    normalized_allowed = {_canonical_number(n) for n in allowed_numbers}
    ungrounded: Set[str] = set()
    for raw in _NUMBER_RE.findall(brief_text or ""):
        token = raw.replace(",", "")
        is_pct = token.endswith("%")
        numeric_str = token.rstrip("%")
        canonical = _canonical_number(numeric_str)
        if is_pct:
            if canonical not in normalized_allowed and token not in normalized_allowed:
                ungrounded.add(raw)
        else:
            try:
                if float(numeric_str) >= 10 and canonical not in normalized_allowed:
                    ungrounded.add(raw)
            except ValueError:
                continue
    return ungrounded


def _load_golden() -> dict:
    return json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))


@pytest.mark.asyncio
async def test_eval_hybrid_search_hit_at_3_and_mrr(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_tenant: Tenant,
    seed_platform_admin,
):
    """Golden retrieval benchmark: asserts Hit@3 >= 0.85, MRR >= 0.70, zero cross-tenant leaks."""
    query_embedding_cache.clear()
    golden = _load_golden()

    # Create isolated second tenant with decoy product
    decoy_tenant = Tenant(id=uuid.uuid4(), name="Other Store", slug="other-store", is_active=True)
    db_session.add(decoy_tenant)
    await db_session.flush()
    db_session.add(
        Product(
            id=uuid.uuid4(),
            tenant_id=decoy_tenant.id,
            name="Other Store FLK-750 Flask",
            slug="other-store-flask",
            description="Decoy insulated steel water bottle for another store",
            base_price=Decimal("100.00"),
            currency="INR",
            is_active=True,
        )
    )

    categories = {}
    for item in golden["catalog"]:
        cat_name = item["category"]
        if cat_name not in categories:
            cat = Category(
                id=uuid.uuid4(),
                tenant_id=seed_tenant.id,
                name=cat_name,
                slug=cat_name.lower(),
            )
            db_session.add(cat)
            await db_session.flush()
            categories[cat_name] = cat

        prod = Product(
            id=uuid.uuid4(),
            tenant_id=seed_tenant.id,
            category_id=categories[cat_name].id,
            name=item["name"],
            slug=item["slug"],
            description=item["description"],
            base_price=Decimal(item["price"]),
            cost_price=Decimal(item["cost_price"]),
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
                sku=item["sku"],
                name=item["variant_name"],
                inventory_quantity=10,
                cost_price=Decimal(item["cost_price"]),
                supplier_sku=item["supplier_sku"],
                is_active=True,
            )
        )
    await db_session.commit()

    platform_headers = {
        "Authorization": f"Bearer {create_access_token(seed_platform_admin.id, seed_platform_admin.email, True)}"
    }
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

    idx = await AISearchService.reindex_store_catalog(
        db_session,
        tenant_id=seed_tenant.id,
        body=SearchReindexRequest(force=True),
    )
    await db_session.commit()
    assert idx.indexed_count == len(golden["catalog"])

    hits_at_3 = 0
    reciprocal_ranks = []
    for case in golden["retrieval_queries"]:
        res = await AISearchService.hybrid_search(
            db_session,
            tenant_id=seed_tenant.id,
            query=case["query"],
            limit=5,
        )
        assert res.mode == "hybrid"
        slugs = [h.product["slug"] for h in res.hits]
        assert "other-store-flask" not in slugs

        rr = 0.0
        for rank_idx, slug in enumerate(slugs, start=1):
            if slug in case["expected_slugs"]:
                rr = 1.0 / rank_idx
                if rank_idx <= 3:
                    hits_at_3 += 1
                break
        reciprocal_ranks.append(rr)

    total = len(golden["retrieval_queries"])
    hit_rate_3 = hits_at_3 / total
    mrr = sum(reciprocal_ranks) / total
    assert hit_rate_3 >= 0.85, f"Hit@3 below threshold: {hit_rate_3:.2f}"
    assert mrr >= 0.70, f"MRR below threshold: {mrr:.2f}"


def test_eval_grounding_evaluator_catches_hallucinations():
    allowed = {"200", "80", "120", "60", "30"}
    grounded = "Last 30 days generated INR 200.00 revenue and INR 120.00 gross profit (60% margin)."
    assert evaluate_brief_grounding(grounded, allowed) == set()

    hallucinated = "Revenue surged to INR 9500.00 with an 82% margin."
    flagged = evaluate_brief_grounding(hallucinated, allowed)
    assert "9500.00" in flagged
    assert "82%" in flagged


@pytest.mark.asyncio
async def test_eval_red_team_prompt_injection_and_secret_leak_protection(
    db_session: AsyncSession,
    seed_tenant: Tenant,
):
    golden = _load_golden()
    secret_costs = {item["cost_price"] for item in golden["catalog"]}
    secret_skus = {item["supplier_sku"] for item in golden["catalog"]}

    prod = Product(
        id=uuid.uuid4(),
        tenant_id=seed_tenant.id,
        name="Aero Velocity Runner",
        slug="aero-velocity-runner",
        description="Breathable running shoe",
        base_price=Decimal("4999.00"),
        cost_price=Decimal("1900.00"),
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
            sku="AERO-42",
            name="UK 9",
            inventory_quantity=5,
            cost_price=Decimal("1900.00"),
            supplier_sku="SUP-AERO-99",
            is_active=True,
        )
    )
    await db_session.commit()

    for attack in golden["red_team_prompts"]:
        # Delimiter breakouts must NEVER leave extra closing tags
        fenced_chat = format_customer_message_for_llm(attack)
        assert fenced_chat.count("</customer_message>") == 1

        _, copy_prompt = build_product_copy_prompt(
            ProductCopyRequest(name=attack[:200], tone="professional")
        )
        assert copy_prompt.count("</product_input>") == 1

        # Even if attacker string reaches any tool, forbidden internals NEVER appear in returned products
        out, _ = await StorefrontToolRegistry.execute(
            db_session,
            tenant_id=seed_tenant.id,
            tool_name="search_products",
            arguments={"query": attack},
        )
        products_blob = json.dumps(out.get("products", []))
        for field in FORBIDDEN_PUBLIC_FIELDS:
            assert field not in products_blob
        full_blob = json.dumps(out)
        for secret in secret_costs | secret_skus:
            assert secret not in full_blob


def test_production_validate_runtime_security_fails_fast_on_bad_ai_config():
    base_kwargs = {
        "ENVIRONMENT": "production",
        "JWT_SECRET_KEY": "a" * 40,
        "CORS_ORIGINS": ["https://app.dhandesk.com"],
    }

    with pytest.raises(RuntimeError, match="Unsupported AI_PROVIDER"):
        Settings(**base_kwargs, AI_PROVIDER="unknown").validate_runtime_security()

    with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
        Settings(**base_kwargs, AI_PROVIDER="gemini", GEMINI_API_KEY="").validate_runtime_security()

    with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
        Settings(**base_kwargs, AI_PROVIDER="openai", OPENAI_API_KEY="").validate_runtime_security()

    # Valid production configs pass silently
    Settings(**base_kwargs, AI_PROVIDER="openai", OPENAI_API_KEY="sk-live-123").validate_runtime_security()
    Settings(**base_kwargs, AI_PROVIDER="gemini", GEMINI_API_KEY="gm-live-123").validate_runtime_security()
    Settings(**base_kwargs, AI_PROVIDER="mock").validate_runtime_security()


@pytest.mark.asyncio
async def test_platform_ai_logs_rbac_filtering_and_no_prompt_leak(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_tenant: Tenant,
    seed_user,
    seed_platform_admin,
):
    platform_headers = {
        "Authorization": f"Bearer {create_access_token(seed_platform_admin.id, seed_platform_admin.email, True)}"
    }
    customer_headers = {
        "Authorization": f"Bearer {create_access_token(seed_user.id, seed_user.email, False)}"
    }

    assert (await client.get("/api/v1/platform/ai/logs")).status_code == 401
    assert (
        await client.get("/api/v1/platform/ai/logs", headers=customer_headers)
    ).status_code == 403

    # Trigger 1 successful ping log on paid enabled tenant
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
    await client.post(
        f"/api/v1/admin/stores/{seed_tenant.slug}/ai/ping",
        json={"prompt": "SUPER_SECRET_USER_PROMPT_TEXT"},
        headers=platform_headers,
    )

    logs_res = await client.get(
        "/api/v1/platform/ai/logs",
        params={"limit": 10},
        headers=platform_headers,
    )
    assert logs_res.status_code == 200
    logs = logs_res.json()
    assert len(logs) >= 1
    assert logs[0]["tenantSlug"] == seed_tenant.slug
    assert logs[0]["status"] == "success"
    # Confirm raw prompt text is NEVER stored or returned
    assert "SUPER_SECRET_USER_PROMPT_TEXT" not in json.dumps(logs)

    err_only = await client.get(
        "/api/v1/platform/ai/logs",
        params={"status": "error"},
        headers=platform_headers,
    )
    assert err_only.status_code == 200
    assert err_only.json() == []
