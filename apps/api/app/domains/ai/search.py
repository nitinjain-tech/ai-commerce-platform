import hashlib
import threading
import time
import uuid
from collections import OrderedDict
from decimal import Decimal
from typing import Dict, List, Optional, Sequence, Tuple

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.safety import cosine_similarity
from app.db.base import utc_now
from app.db.rls import set_tenant_rls_context
from app.domains.ai.models import ProductEmbedding
from app.domains.ai.schemas import (
    CatalogSearchHit,
    CatalogSearchResponse,
    SearchIndexStatusRead,
    SearchReindexRequest,
    SearchReindexResponse,
)
from app.domains.ai.service import AIEntitlementService, AIGatewayService
from app.domains.catalog.models import Category, Product
from app.domains.catalog.schemas import ProductListItem
from app.domains.jobs.models import BackgroundJob


# -----------------------------------------------------------------
# Pure Helpers (unit-testable without DB or network)
# -----------------------------------------------------------------
def build_product_document(product: Product) -> str:
    """Canonical deterministic text representation used for hashing and embedding."""
    category_name = product.category.name if product.category else ""
    variant_parts = [
        f"{v.name} ({v.sku})".strip()
        for v in sorted(product.variants or [], key=lambda item: item.sku)
        if v.is_active
    ]
    lines = [
        f"Product: {product.name.strip()}",
        f"Category: {category_name.strip()}" if category_name else "",
        f"Price: {product.currency} {product.base_price}",
        f"Variants: {', '.join(variant_parts)}" if variant_parts else "",
        f"Description: {(product.description or '').strip()}" if product.description else "",
    ]
    return "\n".join(line for line in lines if line)


def compute_content_hash(text: str) -> str:
    """SHA-256 fingerprint acting as a DB-backed cache key to skip unchanged re-embeds."""
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def reciprocal_rank_fusion(
    lexical_ids: Sequence[uuid.UUID],
    vector_ids: Sequence[uuid.UUID],
    *,
    k: int = 60,
) -> List[Tuple[uuid.UUID, float, Optional[int], Optional[int]]]:
    """
    Fuse lexical and semantic rankings using Reciprocal Rank Fusion (RRF):
        score(d) = sum(1 / (k + rank_r(d)))
    Returns sorted list of (product_id, rrf_score, lexical_rank_1based, vector_rank_1based).
    """
    scores: Dict[uuid.UUID, float] = {}
    lex_ranks: Dict[uuid.UUID, int] = {}
    vec_ranks: Dict[uuid.UUID, int] = {}

    for idx, pid in enumerate(lexical_ids, start=1):
        lex_ranks[pid] = idx
        scores[pid] = scores.get(pid, 0.0) + (1.0 / (k + idx))

    for idx, pid in enumerate(vector_ids, start=1):
        vec_ranks[pid] = idx
        scores[pid] = scores.get(pid, 0.0) + (1.0 / (k + idx))

    def sort_key(pid: uuid.UUID) -> Tuple[float, int]:
        best_rank = min(lex_ranks.get(pid, 10_000), vec_ranks.get(pid, 10_000))
        return (-scores[pid], best_rank)

    ordered = sorted(scores.keys(), key=sort_key)
    return [
        (pid, round(scores[pid], 6), lex_ranks.get(pid), vec_ranks.get(pid))
        for pid in ordered
    ]


class QueryEmbeddingCache:
    """
    Tiny process-local LRU + TTL cache for *raw query text embeddings only*.
    Multi-tenant safe because keys contain ONLY (provider, model, dimensions, normalized_query)
    — zero tenant IDs, zero PII, zero product data. Saves latency & API dollars on repeat queries.
    """

    def __init__(self, *, max_entries: int = 256, ttl_seconds: int = 300) -> None:
        self._max_entries = max_entries
        self._ttl_seconds = ttl_seconds
        self._store: OrderedDict[Tuple[str, str, int, str], Tuple[float, List[float]]] = OrderedDict()
        self._lock = threading.Lock()

    @staticmethod
    def _normalize_query(query: str) -> str:
        return " ".join((query or "").strip().lower().split())

    def get(
        self, *, provider: str, model: str, dimensions: int, query: str
    ) -> Optional[List[float]]:
        key = (provider.lower(), model, dimensions, self._normalize_query(query))
        now = time.monotonic()
        with self._lock:
            item = self._store.get(key)
            if not item:
                return None
            expires_at, vector = item
            if now >= expires_at:
                self._store.pop(key, None)
                return None
            self._store.move_to_end(key)
            return vector

    def set(
        self, *, provider: str, model: str, dimensions: int, query: str, vector: List[float]
    ) -> None:
        key = (provider.lower(), model, dimensions, self._normalize_query(query))
        expires_at = time.monotonic() + self._ttl_seconds
        with self._lock:
            self._store[key] = (expires_at, vector)
            self._store.move_to_end(key)
            while len(self._store) > self._max_entries:
                self._store.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._store.clear()


query_embedding_cache = QueryEmbeddingCache()


def _product_to_list_item_dict(p: Product) -> dict:
    thumb = next((img.url for img in p.images if img.is_thumbnail), None)
    if not thumb and p.images:
        thumb = p.images[0].url
    total_inv = sum(v.inventory_quantity for v in p.variants) if p.variants else 0
    has_untracked = any(v.is_active and not v.track_inventory for v in p.variants)
    item = ProductListItem(
        id=p.id,
        name=p.name,
        slug=p.slug,
        description=p.description,
        basePrice=p.base_price,
        compareAtPrice=p.compare_at_price,
        currency=p.currency,
        categoryId=p.category_id,
        categoryName=p.category.name if p.category else None,
        fulfillmentType=p.fulfillment_type,
        supplierId=p.supplier_id,
        isActive=p.is_active,
        isFeatured=p.is_featured,
        thumbnailUrl=thumb,
        totalInventory=total_inv,
        hasUntrackedStock=has_untracked,
    )
    return item.model_dump(mode="json", by_alias=True)


def _lexical_rank_products(products: Sequence[Product], query: str) -> List[Tuple[uuid.UUID, float]]:
    """Deterministic keyword & exact-SKU ranking scoped to already tenant-filtered products."""
    normalized = " ".join((query or "").strip().lower().split())
    if not normalized:
        return []
    tokens = [t for t in normalized.split() if t]

    scored: List[Tuple[uuid.UUID, float]] = []
    for p in products:
        name_l = (p.name or "").lower()
        desc_l = (p.description or "").lower()
        cat_l = (p.category.name if p.category else "").lower()
        skus_l = " ".join((v.sku or "").lower() for v in (p.variants or []) if v.is_active)
        vars_l = " ".join((v.name or "").lower() for v in (p.variants or []) if v.is_active)

        score = 0.0
        if normalized in skus_l:
            score += 8.0
        if normalized in name_l:
            score += 5.0
        if normalized in cat_l:
            score += 2.5
        if normalized in desc_l:
            score += 1.5

        for tok in tokens:
            if tok in skus_l:
                score += 4.0
            if tok in name_l:
                score += 3.0
            if tok in cat_l:
                score += 1.5
            if tok in vars_l:
                score += 1.2
            if tok in desc_l:
                score += 0.8

        if score > 0:
            scored.append((p.id, score))

    scored.sort(key=lambda item: -item[1])
    return scored


def _is_embedding_fresh(
    emb: Optional[ProductEmbedding],
    *,
    content_hash: str,
    provider: str,
    model: str,
    dimensions: int,
) -> bool:
    if not emb:
        return False
    return (
        emb.content_hash == content_hash
        and emb.provider.lower() == provider.lower()
        and emb.model == model
        and emb.dimensions == dimensions
        and bool(emb.embedding)
    )


class AISearchService:
    """
    Phase 3 Hybrid Semantic Catalog Search.
    - Vectors live in PostgreSQL (`product_embeddings`) under strict RLS (no separate Vector DB).
    - `content_hash` + `(provider, model, dimensions)` prevents redundant API calls AND mixed vector spaces.
    - Public storefront search ALWAYS degrades gracefully to lexical search when AI is unavailable.
    """

    @staticmethod
    async def get_index_status(
        session: AsyncSession, tenant_id: uuid.UUID
    ) -> SearchIndexStatusRead:
        await set_tenant_rls_context(session, tenant_id=tenant_id)
        eff = await AIEntitlementService.resolve_effective_config(session, tenant_id)

        products = list(
            (
                await session.execute(
                    select(Product).where(
                        Product.tenant_id == tenant_id,
                        Product.is_active.is_(True),
                    )
                )
            )
            .scalars()
            .all()
        )
        embeddings = {
            row.product_id: row
            for row in (
                await session.execute(
                    select(ProductEmbedding).where(ProductEmbedding.tenant_id == tenant_id)
                )
            )
            .scalars()
            .all()
        }

        indexed_fresh = 0
        stale = 0
        for p in products:
            doc_hash = compute_content_hash(build_product_document(p))
            emb = embeddings.get(p.id)
            if _is_embedding_fresh(
                emb,
                content_hash=doc_hash,
                provider=eff.embedding_provider,
                model=eff.embedding_model,
                dimensions=eff.embedding_dimensions,
            ):
                indexed_fresh += 1
            else:
                stale += 1

        pending_jobs = (
            await session.execute(
                select(func.count(BackgroundJob.id)).where(
                    BackgroundJob.tenant_id == tenant_id,
                    BackgroundJob.queue == "ai_search",
                    BackgroundJob.task_name == "ai.index_product",
                    BackgroundJob.status == "pending",
                )
            )
        ).scalar_one()

        return SearchIndexStatusRead(
            total_active_products=len(products),
            indexed_products_count=indexed_fresh,
            stale_products_count=stale,
            pending_jobs_count=int(pending_jobs or 0),
            active_embedding_provider=eff.embedding_provider,
            active_embedding_model=eff.embedding_model,
            embedding_dimensions=eff.embedding_dimensions,
            is_entitled=eff.is_entitled,
            block_reason=eff.block_reason,
        )

    @staticmethod
    async def reindex_store_catalog(
        session: AsyncSession,
        *,
        tenant_id: uuid.UUID,
        body: SearchReindexRequest,
        user_id: Optional[uuid.UUID] = None,
        request_id: Optional[str] = None,
    ) -> SearchReindexResponse:
        started = time.perf_counter()
        await set_tenant_rls_context(session, tenant_id=tenant_id)
        eff = await AIEntitlementService.resolve_effective_config(session, tenant_id)
        # Fail fast if store isn't entitled / quota exhausted / kill-switch active
        AIEntitlementService.assert_entitled(eff, capability="embedding")

        products = list(
            (
                await session.execute(
                    select(Product).where(
                        Product.tenant_id == tenant_id,
                        Product.is_active.is_(True),
                    )
                )
            )
            .scalars()
            .all()
        )
        existing_map = {
            row.product_id: row
            for row in (
                await session.execute(
                    select(ProductEmbedding).where(ProductEmbedding.tenant_id == tenant_id)
                )
            )
            .scalars()
            .all()
        }

        to_embed: List[Tuple[Product, str, str]] = []
        skipped_count = 0
        for p in products:
            doc = build_product_document(p)
            doc_hash = compute_content_hash(doc)
            if not body.force and _is_embedding_fresh(
                existing_map.get(p.id),
                content_hash=doc_hash,
                provider=eff.embedding_provider,
                model=eff.embedding_model,
                dimensions=eff.embedding_dimensions,
            ):
                skipped_count += 1
                continue
            to_embed.append((p, doc, doc_hash))

        indexed_count = 0
        total_tokens = 0
        total_cost = Decimal("0.000000")

        for i in range(0, len(to_embed), body.batch_size):
            batch = to_embed[i : i + body.batch_size]
            texts = [item[1] for item in batch]
            emb_resp, usage_log = await AIGatewayService.embed(
                session,
                tenant_id=tenant_id,
                feature="catalog_embedding",
                texts=texts,
                task_type="RETRIEVAL_DOCUMENT",
                user_id=user_id,
                request_id=request_id,
            )
            total_tokens += emb_resp.usage.total_tokens
            total_cost += usage_log.estimated_cost_usd or Decimal("0.000000")

            now = utc_now()
            for (product, doc, doc_hash), vector in zip(batch, emb_resp.embeddings):
                existing = existing_map.get(product.id)
                if existing:
                    existing.provider = emb_resp.provider
                    existing.model = emb_resp.model
                    existing.dimensions = len(vector)
                    existing.content_hash = doc_hash
                    existing.embedded_text = doc
                    existing.embedding = vector
                    existing.indexed_at = now
                else:
                    session.add(
                        ProductEmbedding(
                            tenant_id=tenant_id,
                            product_id=product.id,
                            provider=emb_resp.provider,
                            model=emb_resp.model,
                            dimensions=len(vector),
                            content_hash=doc_hash,
                            embedded_text=doc,
                            embedding=vector,
                            indexed_at=now,
                        )
                    )
                indexed_count += 1

        # Mark pending outbox jobs for this tenant as completed
        pending_jobs = list(
            (
                await session.execute(
                    select(BackgroundJob).where(
                        BackgroundJob.tenant_id == tenant_id,
                        BackgroundJob.queue == "ai_search",
                        BackgroundJob.task_name == "ai.index_product",
                        BackgroundJob.status == "pending",
                    )
                )
            )
            .scalars()
            .all()
        )
        for job in pending_jobs:
            job.status = "completed"
            job.locked_at = utc_now()

        await session.flush()
        latency_ms = max(1, int((time.perf_counter() - started) * 1000))

        return SearchReindexResponse(
            indexed_count=indexed_count,
            skipped_count=skipped_count,
            total_active_products=len(products),
            completed_jobs_count=len(pending_jobs),
            provider=eff.embedding_provider,
            model=eff.embedding_model,
            dimensions=eff.embedding_dimensions,
            total_tokens=total_tokens,
            estimated_cost_usd=total_cost.quantize(Decimal("0.000001")),
            latency_ms=latency_ms,
        )

    @staticmethod
    async def hybrid_search(
        session: AsyncSession,
        *,
        tenant_id: uuid.UUID,
        query: str,
        category_slug: Optional[str] = None,
        limit: int = 20,
        min_vector_score: float = 0.20,
        request_id: Optional[str] = None,
    ) -> CatalogSearchResponse:
        started = time.perf_counter()
        cleaned_query = (query or "").strip()
        await set_tenant_rls_context(session, tenant_id=tenant_id)

        stmt = select(Product).where(
            Product.tenant_id == tenant_id,
            Product.is_active.is_(True),
        )
        if category_slug:
            stmt = stmt.join(Product.category).where(Category.slug == category_slug)
        products = list((await session.execute(stmt)).scalars().all())
        product_map: Dict[uuid.UUID, Product] = {p.id: p for p in products}

        if not cleaned_query or not products:
            return CatalogSearchResponse(
                query=cleaned_query,
                mode="lexical",
                fallback_reason=None,
                total=0,
                latency_ms=max(1, int((time.perf_counter() - started) * 1000)),
                cache_hit=False,
                hits=[],
            )

        # 1. Always compute tenant-scoped lexical ranking (exact SKU & keyword safety)
        lexical_ranked = _lexical_rank_products(products, cleaned_query)
        lexical_ids = [pid for pid, _ in lexical_ranked]

        # 2. Attempt semantic vector ranking only when entitled + matching vectors exist
        mode = "lexical"
        fallback_reason: Optional[str] = None
        cache_hit = False
        vector_ids: List[uuid.UUID] = []
        vector_scores: Dict[uuid.UUID, float] = {}

        eff = await AIEntitlementService.resolve_effective_config(session, tenant_id)
        if not eff.is_entitled:
            fallback_reason = eff.block_code or "ai_not_enabled"
        else:
            # Query ONLY vectors matching active (provider, model, dimensions) — never mix vector spaces!
            emb_rows = list(
                (
                    await session.execute(
                        select(ProductEmbedding).where(
                            ProductEmbedding.tenant_id == tenant_id,
                            ProductEmbedding.provider == eff.embedding_provider,
                            ProductEmbedding.model == eff.embedding_model,
                            ProductEmbedding.dimensions == eff.embedding_dimensions,
                        )
                    )
                )
                .scalars()
                .all()
            )
            eligible_rows = [r for r in emb_rows if r.product_id in product_map]

            if not eligible_rows:
                fallback_reason = "no_embeddings_indexed"
            else:
                cached_vec = query_embedding_cache.get(
                    provider=eff.embedding_provider,
                    model=eff.embedding_model,
                    dimensions=eff.embedding_dimensions,
                    query=cleaned_query,
                )
                query_vec: Optional[List[float]] = None
                if cached_vec is not None:
                    query_vec = cached_vec
                    cache_hit = True
                else:
                    try:
                        emb_resp, _ = await AIGatewayService.embed(
                            session,
                            tenant_id=tenant_id,
                            feature="semantic_search_query",
                            texts=[cleaned_query],
                            task_type="RETRIEVAL_QUERY",
                            request_id=request_id,
                        )
                        query_vec = emb_resp.embeddings[0]
                        query_embedding_cache.set(
                            provider=eff.embedding_provider,
                            model=eff.embedding_model,
                            dimensions=eff.embedding_dimensions,
                            query=cleaned_query,
                            vector=query_vec,
                        )
                    except Exception:
                        fallback_reason = "embedding_unavailable"

                if query_vec is not None:
                    mode = "hybrid"
                    scored_vecs: List[Tuple[uuid.UUID, float]] = []
                    for row in eligible_rows:
                        sim = cosine_similarity(query_vec, row.embedding)
                        if sim >= min_vector_score:
                            scored_vecs.append((row.product_id, round(sim, 4)))
                    scored_vecs.sort(key=lambda item: -item[1])
                    vector_ids = [pid for pid, _ in scored_vecs]
                    vector_scores = {pid: score for pid, score in scored_vecs}

        # 3. Fuse rankings via Reciprocal Rank Fusion (RRF)
        fused = reciprocal_rank_fusion(lexical_ids, vector_ids)
        hits: List[CatalogSearchHit] = []
        for pid, rrf_score, lex_rank, vec_rank in fused[:limit]:
            product = product_map.get(pid)
            if not product:
                continue
            if lex_rank is not None and vec_rank is not None:
                source = "hybrid"
            elif vec_rank is not None:
                source = "semantic"
            else:
                source = "lexical"
            hits.append(
                CatalogSearchHit(
                    product=_product_to_list_item_dict(product),
                    rrf_score=rrf_score,
                    lexical_rank=lex_rank,
                    vector_rank=vec_rank,
                    vector_score=vector_scores.get(pid),
                    match_source=source,
                )
            )

        return CatalogSearchResponse(
            query=cleaned_query,
            mode=mode,
            fallback_reason=fallback_reason,
            total=len(hits),
            latency_ms=max(1, int((time.perf_counter() - started) * 1000)),
            cache_hit=cache_hit,
            hits=hits,
        )
