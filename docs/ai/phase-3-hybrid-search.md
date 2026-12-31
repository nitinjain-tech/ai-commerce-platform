# AI Integration — Phase 3: Hybrid Semantic Catalog Search

> **Goal:** Upgrade storefront search from brittle substring matching (`ILIKE`) to **hybrid lexical + semantic vector search** fused with **Reciprocal Rank Fusion (RRF)** — stored directly inside PostgreSQL under RLS, fed via the `BackgroundJob` outbox, and always degrading gracefully to keyword search when AI is disabled or unavailable.

---

## 1. Architecture at a Glance

```text
Merchant saves product
  -> CatalogService writes Product + enqueues BackgroundJob("ai.index_product") in same DB tx
  -> Never blocks catalog saves on external embedding APIs

Store Admin clicks "Sync Changed" (or future worker)
  -> AISearchService skips unchanged products via content_hash DB cache
  -> Calls AIGatewayService.embed(..., feature="catalog_embedding")
  -> Upserts ProductEmbedding (RLS-protected, JSONB/JSON float array + provider/model/dimensions)
  -> Marks pending ai.index_product jobs completed

Shopper searches on Storefront (GET /api/v1/catalog/search?q=...)
  -> Always computes tenant-scoped lexical rank (exact SKU + keyword safety)
  -> If store is AI-entitled AND has fresh vectors matching active (provider, model, dimensions):
       -> Check bounded QueryEmbeddingCache (LRU + 5m TTL, zero tenant data/PII in key)
       -> Embed query via AIGatewayService.embed() on cache miss
       -> Cosine similarity against ONLY matching-space tenant vectors
       -> Fuse lexical + vector rankings with Reciprocal Rank Fusion (RRF, k=60)
  -> Else: return 200 OK with mode="lexical" + fallbackReason (storefront NEVER breaks)
```

---

## 2. Why Hybrid (RRF) Beats Pure Vector or Pure Keyword

| Query type | Keyword only | Vector only | Hybrid (RRF) |
|---|---|---|---|
| Exact SKU (`AERO-42`) | Great | Weak | **Great** |
| Natural intent (`cushioned marathon running`) | Misses synonyms | Great | **Great** |
| Appears in both lists | — | — | **Promoted to top** |

Formula used in `apps/api/app/domains/ai/search.py`:

$$\text{RRF}(d) = \sum_{r \in \{\text{lexical}, \text{vector}\}} \frac{1}{60 + \text{rank}_r(d)}$$

RRF operates on **ranks**, not raw scores — so you never have to fragilely tune weights between cosine similarity `[-1, 1]` and keyword counts.

---

## 3. Caching & Vector-Space Safety (Zero Separate Vector DB / Zero Redis)

1. **DB-backed embedding cache (`content_hash`):** SHA-256 of canonical product text (`name`, `category`, `price`, `active variants/SKUs`, `description`). Clicking **Sync Changed** re-embeds *only* new or edited products — zero wasted API cost.
2. **Vector-space mismatch guard:** Every vector stores `(provider, model, dimensions)`. Search and freshness checks **never mix Gemini, OpenAI, or Mock vectors** even if dimensions match. Switching `AI_PROVIDER` marks old vectors stale and falls back safely to lexical search until re-indexed.
3. **Bounded query-embedding cache (`QueryEmbeddingCache`):** Process-local `OrderedDict` LRU (`256` entries, `5 min` TTL) keyed **only** by `(provider, model, dimensions, normalized_query)`. Contains **zero tenant IDs, zero PII, and zero product data**, so it's multi-tenant safe while saving latency and API spend on repeat queries.

---

## 4. Files Added / Updated

- **DB & Migration:**
  - `apps/api/app/domains/ai/models.py` — `ProductEmbedding` (RLS-protected, `ondelete="CASCADE"` on product delete).
  - `apps/api/app/db/registry.py` — registered `ProductEmbedding`.
  - `apps/api/alembic/versions/012_product_embeddings.py` — creates `product_embeddings` + indexes + PostgreSQL `ENABLE/FORCE ROW LEVEL SECURITY`.
- **Backend Services & Routes:**
  - `apps/api/app/domains/catalog/service.py` — transactional outbox enqueue (`ai.index_product`) on `create_product` and `update_product`.
  - `apps/api/app/domains/ai/search.py` — `build_product_document`, `compute_content_hash`, `reciprocal_rank_fusion`, `QueryEmbeddingCache`, `AISearchService`.
  - `apps/api/app/domains/ai/schemas.py` — `SearchIndexStatusRead`, `SearchReindexRequest`, `SearchReindexResponse`, `CatalogSearchHit`, `CatalogSearchResponse`.
  - `apps/api/app/domains/ai/router.py` — `GET /api/v1/admin/stores/{storeSlug}/ai/search/status`, `POST /api/v1/admin/stores/{storeSlug}/ai/search/reindex`.
  - `apps/api/app/domains/catalog/router.py` — public `GET /api/v1/catalog/search`.
  - `apps/api/app/core/security_middleware.py` — rate limit `60 GET/min` per IP on `/api/v1/catalog/search`.
- **Angular 18 Frontend:**
  - `apps/web/src/app/core/models/ai.models.ts`, `ai.service.ts`, `catalog.service.ts`.
  - `apps/web/src/app/store-admin/ai-copilot/ai-copilot.component.ts` — **Hybrid Semantic Search Index** card (coverage, stale count, pending outbox jobs, **Sync Changed**, **Full Re-index**).
  - `apps/web/src/app/storefront/home/storefront-home.component.ts` — uses `smartSearch()` whenever the search input is non-empty, displaying a **`✨ Smart Hybrid Search`** or **`Keyword Search`** pill.
- **Tests:**
  - `apps/api/tests/unit/test_hybrid_search.py`
  - `apps/api/tests/api/test_ai_search.py`

---

## 5. Sanity Test Checklist

1. Run migration `012`:
   ```powershell
   cd apps/api
   .\.venv\Scripts\alembic.exe upgrade head
   ```
   Confirm RLS on Postgres:
   ```sql
   SELECT tablename, rowsecurity FROM pg_tables WHERE tablename = 'product_embeddings';
   ```
2. **Free-plan storefront:** Search on a `starter` store → `200 OK`, shows **`Keyword Search`** pill (never `403`).
3. **Paid + AI-enabled store:**
   - Open `/admin/{storeSlug}/ai` → **Hybrid Semantic Search Index** → click **Sync Changed** → verify `indexedCount` matches active products and `pendingJobsCount` drops to `0`.
   - Click **Sync Changed** again → verify `0 embedded · N skipped (cached)`.
   - Search on the storefront → verify **`✨ Smart Hybrid Search`** pill appears.
   - Edit a product description → verify **Stale / Missing** becomes `1` and **Pending Outbox Jobs** becomes `1`.
   - Call `GET /api/v1/catalog/search?storeSlug=...&q=...` twice → second response reports `cacheHit: true`.
4. **Inspect vectors in Postgres:**
   ```sql
   SELECT product_id, provider, model, dimensions, indexed_at FROM product_embeddings LIMIT 10;
   ```

---

## 6. Next Phase Preview
**Phase 4 — Grounded Storefront Shopping Assistant:**
- Read-only, tenant-scoped tool registry (`search_products` powered by Phase 3 hybrid search, `get_product_details`, `check_stock`, `get_store_info`).
- Prompt-injection guardrails for anonymous shoppers.
- RLS-protected multi-turn conversations (`ai_conversations`, `ai_messages`).
- Streaming/chat Storefront widget in Angular.
