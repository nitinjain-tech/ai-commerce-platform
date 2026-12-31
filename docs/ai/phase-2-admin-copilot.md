# AI Integration — Phase 2: Store Admin Copilot

> **Goal:** Deliver the highest-ROI, lowest-risk AI features first — **internal merchant tools** that reuse your verified analytics and catalog services, require explicit human review before saving anything, and ship with a complete Angular 18 control panel for both Platform Super Admin and Store Admin.
>
> **DB Migration Needed:** None! Phase 2 builds cleanly on top of Phase 1's `AIGatewayService`, `AIUsageLog`, and 4-layer gate.

---

## 1. Why Store Admin Copilot comes before Storefront Chat (FDE Strategy)

- **Lower blast radius:** Internal merchant users instead of anonymous internet traffic (lower abuse & prompt-injection exposure).
- **Measurable business ROI:** Merchants get instant profit/inventory briefs and polished product descriptions/SEO tags in seconds.
- **No silent mutations:** Every generated output is a **read-only brief or draft** (`appliedAutomatically: false`). A human clicks **Apply** and **Save**.
- **Built-in grounding:** Analytics insights never let the LLM query SQL directly or guess numbers — Python computes verified KPIs first and hands the LLM a strict fact sheet.

---

## 2. Backend Architecture

### Files added / updated
- `apps/api/app/domains/ai/schemas.py`
  - `AnalyticsBriefRequest`, `AIInsightAction`, `AnalyticsBriefPayload`, `AnalyticsBriefGroundedContext`, `AnalyticsBriefResponse`
  - `ProductCopyRequest`, `ProductCopyDraftPayload`, `ProductCopyResponse`
- `apps/api/app/domains/ai/copilot.py`
  - `AICopilotService.generate_analytics_brief()`
  - `AICopilotService.generate_product_copy()`
  - Pure prompt builders (`build_analytics_brief_prompt`, `build_product_copy_prompt`) so prompts can be unit-tested independently of HTTP or LLMs.
- `apps/api/app/domains/ai/router.py`
  - `POST /api/v1/admin/stores/{storeSlug}/ai/analytics-brief` *(feature=`analytics_brief`)*
  - `POST /api/v1/admin/stores/{storeSlug}/ai/product-copy` *(feature=`product_copy`)*
- `apps/api/tests/api/test_ai_copilot.py`
  - Tests prompt-injection delimiter escaping, paid-plan gating, cross-tenant `403`, exact `groundedContext` math, zero DB mutation on drafts, usage ledger feature tags, and strict `503` on malformed structured JSON.

---

## 3. Core FDE Patterns Used in Phase 2

### A. Grounding (Zero Hallucinated Math)
```text
Merchant clicks "Generate AI Brief"
  -> AnalyticsService.get_store_overview(tenant_id, period_days)  # Verified SQL math
  -> Build compact JSON fact sheet (revenue, COGS, profit, margin %, top 5 SKUs, reorder alerts, slow movers)
  -> Wrap inside <store_metrics>...</store_metrics>
  -> AIGatewayService.generate(..., response_model=AnalyticsBriefPayload)
  -> Return { brief, groundedContext, provider, model, totalTokens, estimatedCostUsd, latencyMs }
```
Returning `groundedContext` alongside `brief` lets both the **UI** and **Phase 5 evals** verify every claim against the exact numbers fed into the prompt.

### B. Prompt-Injection Fencing
Product names, categories, descriptions, and merchant notes are **untrusted data** (they may come from bulk CSV imports or external suppliers). Every untrusted string passes through `wrap_untrusted_data()`:
- Strips unsafe control characters (`\x00`, etc.) and caps length.
- Neutralizes closing tags inside the data (e.g., `</product_input>` → `[/product_input]`).
- Keeps behavioral rules strictly inside `system_instruction`, never mixed into user content.

### C. Strict Structured Outputs (No Silent Fallback Defaults)
All required fields in `AnalyticsBriefPayload` and `ProductCopyDraftPayload` have **no defaults**. If a real LLM omits a field or outputs invalid JSON:
- `ResilientAIClient.generate_structured()` raises `AIValidationError`.
- `AIGatewayService` logs `status="error", error_code="schema_validation_error"` to `ai_usage_logs`.
- API returns HTTP **`503`** cleanly instead of showing corrupted or half-empty data.

### D. Human-in-the-Loop Copy Generation
`POST /product-copy` returns `appliedAutomatically: false` and **never writes to `products`**. In Angular, the merchant reviews the headline, description, bullet highlights, SEO title/meta, and tags, then explicitly clicks **Apply Description to Form** (and still has to click **Create/Update Product** to persist).

### E. Cost & Demo Transparency
- Every AI response displays `provider / model`, `totalTokens`, `estimatedCostUsd`, and `latencyMs`.
- When running with `MockProvider`, the UI explicitly displays a **Demo Mode (mock)** badge so nobody mistakes placeholder mock text for live Gemini output.

---

## 4. Angular 18 Frontend Added

### Shared models & API client
- `apps/web/src/app/core/models/ai.models.ts`
- `apps/web/src/app/core/services/ai.service.ts`
- Updated `commerce.models.ts` (`allowAi`, `aiMonthlyTokenQuota`) and `tenant.models.ts` (`aiEnabled`).

### New Admin Screens
1. **Super Admin AI Control Center — `/platform/ai`**
   - File: `apps/web/src/app/platform-admin/ai-settings/ai-settings.component.ts`
   - Features: global kill-switch, `GEMINI_API_KEY` status badge, default chat/embedding model dropdowns (from enabled allowlist), embedding dimensions, paid-plan `allowAi` & monthly token quota editor (free plans locked), per-store toggle/model/budget overrides (`Inherit` clears to `null`), monthly usage bar, and 30d platform usage rollup.
2. **Store Admin AI Copilot Hub — `/admin/:storeSlug/ai`**
   - File: `apps/web/src/app/store-admin/ai-copilot/ai-copilot.component.ts`
   - Features: entitlement/block status banner, active model badge, monthly token progress bar, 30d usage summary & feature breakdown table, quick links, and Store Admin live Ping diagnostic.

### Embedded Inline Workflows
3. **Analytics Dashboard (`/admin/:storeSlug/analytics`)**
   - File: `apps/web/src/app/store-admin/analytics/analytics-dashboard.component.ts`
   - Added **AI Executive Brief** card with focus selector (`balanced`, `profitability`, `inventory`, `cashflow`), priority action cards showing `metricEvidence`, risks, `dataQualityNote`, and token/cost strip.
4. **Product Form (`/admin/:storeSlug/products/new` & `/:id/edit`)**
   - File: `apps/web/src/app/store-admin/products/product-form.component.ts`
   - Added **Draft Description & SEO with AI** box with tone selector, optional features/audience inputs, draft preview, **Apply Description to Form**, and **Dismiss**.

---

## 5. Phase 2 Sanity Test Checklist

1. **Automated checks:**
   - `ruff check app tests` → `All checks passed!`
   - `pytest -q` → all tests passing (including `test_ai_copilot.py`).
   - `cd apps/web && npm run build -- --configuration=production` → clean Angular production build.
2. **Super Admin UI (`/platform/ai`):**
   - Confirm `starter` row is locked (`Free tier locked`).
   - Enable AI toggle on a `growth` / `pro` store, click **Save**.
   - Optionally switch default model to `gemini / gemini-3.5-flash-lite` (only after setting `GEMINI_API_KEY` in root `.env` and restarting API!).
3. **Store Admin Copilot Hub (`/admin/{storeSlug}/ai`):**
   - Verify status shows **AI Copilot Active** and token bar renders.
   - Click **Run Ping** → confirm reply, latency, token count, and `admin_diagnostics` row appear in Usage by Feature.
4. **Analytics AI Brief (`/admin/{storeSlug}/analytics`):**
   - Select focus `profitability` → click **Generate AI Brief**.
   - Confirm structured cards render and `analytics_brief` appears in `/admin/{storeSlug}/ai` usage table.
   - Negative check: switch store back to `starter` (or toggle AI off in `/platform/ai`) → confirm clean error message (`403`) displays in UI.
5. **Product Copy Draft (`/admin/{storeSlug}/products/new`):**
   - Enter product name, pick tone `luxury`, click **Draft with AI**.
   - Confirm preview shows headline, description, bullets, SEO title/meta, tags.
   - Confirm Description input stays **unchanged** until you click **Apply Description to Form**.

---

## 6. Next Phase Preview
**Phase 3 — Hybrid Semantic Catalog Search:**
- Outbox-driven product indexing via the existing `BackgroundJob` table.
- Postgres-native hybrid vector storage (`JSONB`/`JSON` float array + `pgvector` hook when installed).
- Reciprocal Rank Fusion (RRF) combining lexical keyword search + vector cosine similarity under strict tenant RLS.
- Smart search experience in the Angular Storefront.
