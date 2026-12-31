# ADR 003: Multi-Tenant AI Platform Architecture, Gating & Safety

## Status
Accepted

## Context
DhanDesk is a multi-tenant commerce SaaS (Angular 18 + FastAPI + PostgreSQL 16 with `FORCE ROW LEVEL SECURITY` + Alembic, deployed on Render free tier with in-memory SQLite used for fast CI/unit tests).

We are introducing production AI capabilities across five phases:
1. AI Foundation (provider abstraction, gating, config, usage/cost ledger, security)
2. Store Admin Copilot (grounded analytics insights, product copy/SEO drafts)
3. Hybrid Semantic Catalog Search (outbox-driven embeddings + lexical/vector RRF)
4. Grounded Storefront Shopping Assistant (read-only tool-calling agent + SSE)
5. Evals, Observability & Production Hardening

Key business and engineering constraints:
- **No free-tier cost leakage:** AI features must be restricted strictly to paid SaaS plans.
- **Runtime configurability:** Platform Super Admins must be able to change default LLM/embedding models, allowed model catalog, plan token quotas, per-tenant `ai_enabled` toggles, and per-tenant token/model overrides without redeploying code.
- **Provider agility:** Model deprecations and pricing shifts happen frequently (e.g., Gemini 2.5 Flash phasing out in favor of newer Flash/Flash-Lite variants). Business logic must never hardcode a model ID or vendor SDK.
- **Tenant isolation:** Prompts, embeddings, conversations, and usage records must respect the same 3-layer isolation model as core commerce data (ADR 001 & ADR 002).
- **Zero-infra-friction local/Render operation:** `docker-compose.yml` uses `postgres:16-alpine` without `pgvector`, and tests run on SQLite.

## Decision

### 1. Layered Module Split (`app/ai/` vs `app/domains/ai/`)
- **`app/ai/`** (vendor-agnostic runtime):
  - Provider protocol (`LLMProvider`) and normalized Pydantic DTOs (`AIChatRequest`, `AIChatResponse`, `AIEmbedRequest`, `AIEmbedResponse`).
  - `MockProvider` for deterministic, zero-cost tests and offline development.
  - `GeminiProvider` built on `httpx` (already a project dependency — keeps the Render Docker image lightweight and gives explicit control over timeouts, headers, retries, and error mapping). API keys are passed via the `x-goog-api-key` header, never URL query strings.
  - `ResilientAIClient` handling bounded retries with exponential backoff + jitter (only on retryable errors: 429, 5xx, timeouts), strict Pydantic JSON schema validation, and latency timing.
  - Safety utilities (`wrap_untrusted_data`, `sanitize_text_for_prompt`, `hash_prompt_fingerprint`, `cosine_similarity`) and `Decimal`-based cost estimation.
- **`app/domains/ai/`** (multi-tenant SaaS domain):
  - ORM models: `AIPlatformConfig` (global singleton), `TenantAIConfig` (tenant-scoped, RLS), `AIUsageLog` (tenant-scoped append-only ledger, RLS).
  - `AIEntitlementService` resolving effective config and enforcing access/quotas.
  - `AIGatewayService` acting as the **single mandatory chokepoint** for every AI call across all features.

### 2. Four-Layer Fail-Closed AI Gate
Every AI request passes these checks in order before touching an external provider:
1. **Global platform kill-switch** (`ai_platform_configs.ai_globally_enabled == true`).
2. **Active paid subscription** (`subscription_plans.allow_ai == true` AND `(monthly_price > 0 OR yearly_price > 0)` AND `tenant_subscriptions.status in ('active', 'trialing')`). Free plans cannot have `allow_ai = true`.
3. **Per-tenant opt-in toggle** (`tenants.ai_enabled == true`), controlled by Platform Super Admin (matching the `dropshipping_enabled` pattern).
4. **Monthly token quota** (current UTC calendar month sum of `ai_usage_logs.total_tokens < effective_quota`, where `effective_quota = tenant_ai_config.monthly_token_budget ?? plan.ai_monthly_token_quota`).

### 3. Hierarchical Configuration & Model Allowlist
- Effective provider/model resolves as: `tenant_ai_configs` override → `ai_platform_configs` global default → environment settings (`AI_PROVIDER`, `AI_DEFAULT_CHAT_MODEL`, `AI_DEFAULT_EMBEDDING_MODEL`).
- All selectable models must exist and be enabled in `ai_platform_configs.allowed_models` (carrying provider, model ID, capability, and USD cost per 1M input/output tokens). This prevents retired model IDs, typos, or unapproved high-cost models from being enabled.
- Every change to platform AI config, plan AI entitlements/quotas, and tenant AI toggle/overrides writes an immutable `AuditLog` entry with `before`/`after` snapshots.
- Default seeded models: `gemini-3.5-flash-lite` (default chat), `gemini-3.8-flash` (high-reasoning chat option), `gemini-embedding-001` (768-dim MRL embedding default), plus `mock-chat-v1` / `mock-embed-v1` for CI/testing.

### 4. Postgres-Native Hybrid Vector Strategy (for Phase 3)
- Product embeddings will store vectors as portable float JSON arrays (`JSONB` on PostgreSQL, `JSON` on SQLite) alongside model metadata and content hashes.
- When the `pgvector` extension is detected on PostgreSQL, queries may use native vector indexing; otherwise retrieval cleanly falls back to tenant-filtered cosine similarity in Python. This avoids blocking deployments on Render free tier or `postgres:16-alpine`.

### 5. Security, Privacy & Failure Modes
- **No silent prod downgrade:** `AI_PROVIDER` defaults to `mock` in local/test environments only when unconfigured. Calling `gemini` without `GEMINI_API_KEY` fails loudly with HTTP 503 rather than returning fake outputs.
- **No raw PII/prompt persistence in usage logs:** `ai_usage_logs` records metadata only (feature, provider, model, token counts, USD cost, latency, status, error code, request ID, optional SHA-256 prompt hash).
- **RLS enforced:** `tenant_ai_configs` and `ai_usage_logs` enable and force PostgreSQL RLS using the shared `tenant_isolation_policy`.
- **Dedicated rate limits:** AI endpoints enforce stricter per-IP sliding-window limits than general API reads.

## Consequences
- **Positive:** Strict cost control and monetization enforcement; instant model swapping and kill-switch from Super Admin; deterministic offline test suite; zero extra infrastructure required; full auditability.
- **Negative:** Every AI feature adds a DB check for entitlement/usage and a write to `ai_usage_logs` (~2 lightweight indexed queries per call). Acceptable given LLM latency (hundreds of ms to seconds) dwarfs DB overhead (<5 ms).
