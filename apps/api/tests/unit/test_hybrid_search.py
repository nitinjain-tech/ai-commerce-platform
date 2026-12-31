import uuid
from decimal import Decimal

from app.domains.ai.search import (
    QueryEmbeddingCache,
    build_product_document,
    compute_content_hash,
    reciprocal_rank_fusion,
)
from app.domains.catalog.models import Category, Product, ProductVariant


def test_build_product_document_and_hash_sensitivity():
    cat = Category(id=uuid.uuid4(), tenant_id=uuid.uuid4(), name="Footwear", slug="footwear")
    v1 = ProductVariant(
        id=uuid.uuid4(),
        tenant_id=cat.tenant_id,
        product_id=uuid.uuid4(),
        sku="RUN-01",
        name="UK 9",
        is_active=True,
    )
    p = Product(
        id=v1.product_id,
        tenant_id=cat.tenant_id,
        name="Aero Runner",
        slug="aero-runner",
        description="Lightweight running shoe",
        base_price=Decimal("2499.00"),
        currency="INR",
        category=cat,
        variants=[v1],
    )
    doc1 = build_product_document(p)
    assert "Aero Runner" in doc1
    assert "Footwear" in doc1
    assert "RUN-01" in doc1

    hash1 = compute_content_hash(doc1)
    p.description = "Waterproof trail running shoe"
    hash2 = compute_content_hash(build_product_document(p))
    assert hash1 != hash2


def test_reciprocal_rank_fusion_promotes_overlap():
    p_both = uuid.uuid4()
    p_lex_only = uuid.uuid4()
    p_vec_only = uuid.uuid4()

    fused = reciprocal_rank_fusion(
        lexical_ids=[p_lex_only, p_both],
        vector_ids=[p_vec_only, p_both],
        k=60,
    )
    # p_both appears in BOTH ranked lists so its combined RRF score must beat single-list #1 items
    assert fused[0][0] == p_both
    assert fused[0][2] == 2
    assert fused[0][3] == 2
    assert fused[0][1] > fused[1][1]


def test_query_embedding_cache_isolation_and_eviction():
    cache = QueryEmbeddingCache(max_entries=2, ttl_seconds=60)
    cache.set(provider="mock", model="m1", dimensions=64, query="  Running   Shoes ", vector=[0.1] * 64)
    # Normalized whitespace & case hit
    hit = cache.get(provider="mock", model="m1", dimensions=64, query="running shoes")
    assert hit is not None and hit[0] == 0.1
    # Different model or dimension MUST miss (no mixed vector space!)
    assert cache.get(provider="mock", model="m2", dimensions=64, query="running shoes") is None
    assert cache.get(provider="mock", model="m1", dimensions=128, query="running shoes") is None

    # Eviction check
    cache.set(provider="mock", model="m1", dimensions=64, query="boots", vector=[0.2] * 64)
    cache.set(provider="mock", model="m1", dimensions=64, query="socks", vector=[0.3] * 64)
    assert cache.get(provider="mock", model="m1", dimensions=64, query="running shoes") is None
    assert cache.get(provider="mock", model="m1", dimensions=64, query="socks") is not None
