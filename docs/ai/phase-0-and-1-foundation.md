# AI Integration — Phase 0 & Phase 1: Architecture & Foundation

> **Goal:** Before writing a single AI feature prompt, build the production guardrails that every later phase inherits: provider agility, paid-plan monetization, Super Admin runtime configurability, 3-layer tenant isolation, cost/token tracking, retries, and offline deterministic testing.
>
> **Companion ADR:** [003-ai-platform-architecture.md](../adr/003-ai-platform-architecture.md)

---

## 1. The FDE Mental Model (Why we built this first)

A demo puts an LLM call straight inside a route handler. A production Forward Deployed Engineer separates **two concerns**:

| Layer              | Folder                     | Responsibility                                                                                                                                                                 | Knows about tenants/DB?           |
| ------------------ | -------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | --------------------------------- |
| **AI Runtime**     | `apps/api/app/ai/`         | Provider contract (`LLMProvider`), `MockProvider`, `GeminiProvider` (`httpx`), retries/backoff, JSON schema validation, cost math, prompt-injection fencing, cosine similarity | **No** — testable in milliseconds |
| **AI SaaS Domain** | `apps/api/app/domains/ai/` | ORM tables, 4-layer entitlement gate, model allowlist, usage/cost ledger, REST APIs, `AIGatewayService` chokepoint                                                             | **Yes** — enforces RLS & billing  |

Every feature in Phases 2, 3, and 4 calls **`AIGatewayService`** instead of calling Gemini directly.

---

## 2. Key Files Created / Updated

### Core config & middleware

- `apps/api/app/core/config.py`: Added `AI_*` env vars and `_resolve_root_env_file()` so local runs from `apps/api/` or repo root always load the single root `.env` (safe inside Docker too).
- `apps/api/app/core/errors.py`: Added `TooManyRequestsError` (`429`) and `ServiceUnavailableError` (`503`) using RFC 7807 Problem JSON.
- `apps/api/app/core/security_middleware.py`: Stricter per-IP rate limits on `/ai/` routes (`20 POST/min`, `60 GET/min`).
- `.env.example`: Documented all `AI_*` env vars (no secrets).

### Vendor-agnostic AI runtime (`apps/api/app/ai/`)

- `types.py` — Normalized DTOs (`AIChatRequest`, `AIChatResponse`, `AIEmbedRequest`, `AIEmbedResponse`, `ModelCatalogEntry`).
- `exceptions.py` — Typed errors with explicit `retryable` flags.
- `providers/base.py` — `LLMProvider` Python `Protocol`.
- `providers/mock.py` — Deterministic zero-cost provider (schema-valid JSON + hash-based unit-normalized embeddings) for CI and offline dev.
- `providers/gemini.py` — Async `httpx` adapter for Google Gemini:
  - Sends `GEMINI_API_KEY` via `x-goog-api-key` header (never `?key=` in URLs).
  - Sanitizes Pydantic JSON schemas (`$defs`/`$ref`, nullable `anyOf`, strips `title`/`additionalProperties`).
  - Strips internal `thought: true` blocks from user-facing output.
  - Missing API key fails **loudly** — never silently returns mock data in production.
- `client.py` — `ResilientAIClient` (bounded retries + exponential backoff + jitter on retryable errors only; fenced JSON extraction; strict Pydantic validation).
- `cost.py` — `Decimal`-based USD cost calculator (avoids float drift).
- `safety.py` — `sanitize_text_for_prompt()`, `wrap_untrusted_data()` (XML delimiter fencing), `hash_prompt_fingerprint()` (SHA-256), `cosine_similarity()`.
- `registry.py` — `build_provider()` factory (`mock`, `gemini`, `openai`).
- `providers/openai.py` — Async `httpx` adapter for OpenAI (`Authorization: Bearer`, `/chat/completions` + `response_format` JSON schema, `/embeddings`, sorted index order, also works with OpenAI-compatible endpoints via `OPENAI_API_BASE_URL`).

**Single-active-provider rule:** `AI_PROVIDER` in root `.env` (`mock` | `gemini` | `openai`) is authoritative for the entire platform — switching providers requires updating `.env` (or Render env vars) and restarting the API. Models _within_ the active provider can still be swapped live from `/platform/ai` without restarting.

### Multi-tenant AI domain (`apps/api/app/domains/ai/`) & existing domains

- `models.py` + `alembic/versions/011_ai_foundation.py`:
  - `ai_platform_configs` (singleton row): global kill-switch, default chat/embedding provider & model, `embedding_dimensions`, `allowed_models` allowlist with USD pricing.
  - `tenant_ai_configs` (**RLS-protected**): optional per-tenant overrides (`monthly_token_budget`, `chat_provider`/`chat_model`, `embedding_provider`/`embedding_model`, `temperature`, `max_output_tokens`).
  - `ai_usage_logs` (**RLS-protected**, append-only): tokens, USD cost, latency, status, error code, `request_id`, `prompt_hash` (**no raw prompts or PII**).
- `tenants`: added `ai_enabled` boolean (default `false`, mirrors `dropshipping_enabled`).
- `subscriptions`: added `allow_ai` and `ai_monthly_token_quota` (`starter`: `false/0`, `growth`: `true/250,000`, `pro`: `true/2,000,000`). Free plans cannot enable AI or carry a positive quota.

---

## 3. Where Configs Live (`.env` vs PostgreSQL)

| Setting                                                             | Storage                                               | How to change                                                     |
| ------------------------------------------------------------------- | ----------------------------------------------------- | ----------------------------------------------------------------- |
| `GEMINI_API_KEY`, `GEMINI_API_BASE_URL`, timeouts, retries          | **Root `.env`** (or Render Dashboard env var in prod) | Edit env + restart API                                            |
| `AI_PROVIDER`, `AI_DEFAULT_*_MODEL`, `AI_EMBEDDING_DIMENSIONS`      | **Initial seed only** (`.env` → first row in DB)      | Once seeded, change via Super Admin API/UI                        |
| Global kill-switch, default models, allowed model catalog & pricing | **`ai_platform_configs`** (DB)                        | `PATCH /api/v1/platform/ai/config` (audited)                      |
| Paid-plan AI access & monthly token quotas                          | **`subscription_plans`** (DB)                         | `PATCH /api/v1/platform/subscriptions/plans/{planCode}` (audited) |
| Per-store toggle & model/budget overrides                           | **`tenants.ai_enabled` + `tenant_ai_configs`** (DB)   | `PATCH /api/v1/platform/ai/tenants/{tenantId}` (audited)          |

**Resolution order at runtime:**

- Model/provider: `tenant_ai_configs` → `ai_platform_configs` (must be enabled in `allowed_models`).
- Token quota: `tenant_ai_configs.monthly_token_budget` → `subscription_plans.ai_monthly_token_quota`.
- Max output tokens: `tenant_ai_configs.max_output_tokens` → `AI_DEFAULT_MAX_OUTPUT_TOKENS`.
- Temperature: `tenant_ai_configs.temperature` → `0.2`.

---

## 4. The 4-Layer Fail-Closed Gate

Every call inside `AIGatewayService` checks these in exact order:

1. **Global kill-switch** (`ai_globally_enabled == true`) → else **`503`**
2. **Active paid subscription** (`allow_ai == true`, price `> 0`, active/trialing) → else **`403`**
3. **Tenant toggle** (`tenants.ai_enabled == true`) → else **`403`**
4. **Monthly token budget** (`used_this_month < effective_quota`) → else **`429`**

Failed provider calls (e.g., missing `GEMINI_API_KEY`, timeout, invalid JSON) **still commit** an `error` row into `ai_usage_logs` before returning **`503`** so failures are always observable.

---

## 5. Model Deprecation Lesson

During Phase 0 research we found `gemini-2.5-flash` phasing out in late 2026 in favor of **`gemini-3.5-flash-lite`** and **`gemini-3.8-flash`**, and **`gemini-embedding-001`** (defaulting to 768 dims). Because models are stored in `ai_platform_configs.allowed_models`, you can swap or add models anytime with zero code deploys.

---

## 6. REST APIs Added

- **Super Admin (`/api/v1/platform/ai`):**
  - `GET /config`, `PATCH /config`
  - `GET /tenants`, `GET /tenants/{tenantId}`, `PATCH /tenants/{tenantId}`
  - `GET /usage?days=30`
- **Store Admin (`/api/v1/admin/stores/{storeSlug}/ai`):**
  - `GET /status`
  - `GET /usage?days=30`
  - `POST /ping` _(store_admin only)_

---

## 7. Verification

- Unit tests: `apps/api/tests/unit/test_ai_runtime.py`
- API & gating tests: `apps/api/tests/api/test_ai_foundation.py`
- Note on Windows sandbox: Python `asyncio` calls `socket.socketpair()`, which requires running `pytest` outside restricted sandboxes.
