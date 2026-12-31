# DhanDesk AI Integration — Phase-by-Phase Study Guide

A complete Forward Deployed Engineer (FDE) guide to the multi-tenant AI platform built on top of **DhanDesk** (Angular 18 + FastAPI + PostgreSQL with `FORCE ROW LEVEL SECURITY`).

| Phase | Guide | What it delivers |
|---|---|---|
| **ADR** | [003-ai-platform-architecture.md](../adr/003-ai-platform-architecture.md) | Architectural decisions, security boundaries, 4-layer gate, vector strategy |
| **Phases 0 & 1** | [phase-0-and-1-foundation.md](./phase-0-and-1-foundation.md) | Vendor-agnostic runtime (`mock`, `gemini`, `openai`), single-active-provider rule, paid-plan quotas, Super Admin config, `ai_usage_logs` ledger, migration `011` |
| **Phase 2** | [phase-2-admin-copilot.md](./phase-2-admin-copilot.md) | Grounded Analytics AI Brief, human-in-the-loop Product Copy & SEO drafts, `/platform/ai` & `/admin/:slug/ai` Angular dashboards |
| **Phase 3** | [phase-3-hybrid-search.md](./phase-3-hybrid-search.md) | Transactional outbox (`ai.index_product`), `product_embeddings` (`JSONB` + RLS), `content_hash` cache, `QueryEmbeddingCache`, RRF hybrid search, migration `012` |
| **Phase 4** | [phase-4-shopping-assistant.md](./phase-4-shopping-assistant.md) | Read-only tool-calling storefront concierge, multi-provider tool protocol (OpenAI + Gemini + Mock), `X-AI-Session` IDOR protection, Aurora Glass widget, migration `013` |
| **Phase 5** | [phase-5-evals-and-hardening.md](./phase-5-evals-and-hardening.md) | Golden eval dataset (`Hit@3`, `MRR`), grounding evaluator, red-team injection suite, `GET /platform/ai/logs` error feed, fail-fast prod checks, `render.yaml` |

## Migrations Added
- `011_ai_foundation` — `tenants.ai_enabled`, `subscription_plans.allow_ai` & `ai_monthly_token_quota`, `ai_platform_configs`, `tenant_ai_configs` (RLS), `ai_usage_logs` (RLS)
- `012_product_embeddings` — `product_embeddings` (RLS)
- `013_ai_conversations` — `ai_conversations` (RLS), `ai_messages` (RLS)

## Quick Local Commands
```powershell
# Apply all AI migrations
cd apps/api
.\.venv\Scripts\alembic.exe upgrade head

# Lint & full test suite (including Phase 5 evals & red-team suite)
.\.venv\Scripts\ruff.exe check app tests
.\.venv\Scripts\pytest.exe -q

# Angular production build
cd ../web
npm run build -- --configuration=production
```
