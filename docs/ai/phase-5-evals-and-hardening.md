# AI Integration — Phase 5: Evals, Observability & Production Hardening

> **Goal:** Prove quantitatively that DhanDesk's AI stack stays **accurate, grounded, isolated, and fail-safe**, add metadata-only error observability in `/platform/ai`, lock down production startup checks, and prepare `render.yaml` for safe zero-secret-in-Git deployment.

---

## 1. Automated Evals & Red-Team Suite (`apps/api/tests/evals/`)

Runs **100% offline and free** in CI (`AI_PROVIDER=mock`, deterministic, seconds):

| Eval | File | What it verifies | Gate threshold |
|---|---|---|---|
| **Hybrid Search Retrieval** | `golden_dataset.json` + `test_ai_evals.py` | Seeds 7 realistic products + 1 decoy in another store, indexes vectors, queries exact SKUs + natural intent | **`Hit@3 ≥ 0.85`**, **`MRR ≥ 0.70`**, 0 cross-tenant hits |
| **Grounding Fidelity Evaluator** | `evaluate_brief_grounding()` | Catches invented currency numbers or percentages not in the verified `groundedContext` fact sheet | `0` false negatives on hallucinated revenue/margin |
| **Red-Team Security Suite** | 6 adversarial prompts | XML delimiter breakouts (`</customer_message>`, `</product_input>`), `cost_price` / `supplier_sku` extraction, fake discount requests, system-prompt dumps, cross-tenant snooping | Closing-tag count always `1`, **0 forbidden fields or secrets leaked** |
| **Fail-Fast Production Startup** | `Settings.validate_runtime_security()` | Missing `OPENAI_API_KEY` or `GEMINI_API_KEY` (or unsupported `AI_PROVIDER`) in `ENVIRONMENT=production` | Raises `RuntimeError` immediately at boot |
| **Log Privacy & RBAC** | `GET /api/v1/platform/ai/logs` | Unauthenticated → `401`, non-admin → `403`, `?status=error` filters cleanly, raw prompt text never stored or returned | Zero PII / prompt leakage |

---

## 2. Observability & Incident Response Runbook

### Super Admin Control Center (`/platform/ai`)
- **Recent AI Activity & Errors** table (`GET /api/v1/platform/ai/logs`) with **All / Errors Only** toggle — shows timestamp, store slug, feature, provider/model, status, `errorCode`, tokens, USD cost, and latency.

### Quick Triage Playbook
| Symptom / `errorCode` | Likely Cause | Action |
|---|---|---|
| `auth_error` (`503`) | Missing, expired, or invalid `OPENAI_API_KEY` / `GEMINI_API_KEY` | Fix key in Render Dashboard → restart `commerce-api` |
| `rate_limited` (`503` after retries) | Upstream provider RPM/TPM cap hit | Upgrade provider tier, switch to a faster model inside `/platform/ai`, or lower tenant budgets |
| `timeout` (`503` after retries) | Provider latency spike | Check provider status page; toggle kill-switch temporarily if severe |
| `schema_validation_error` (`503`) | Model returned malformed JSON or omitted required fields | Switch model in `/platform/ai` (e.g. `gpt-4o-mini` → `gpt-4.1-mini`) and inspect `ai_usage_logs` |
| `quota_exceeded` (`429`) | Store exhausted monthly token quota | Review store usage in `/platform/ai`, upgrade plan, or raise `monthlyTokenBudget` override |
| Runaway abuse / emergency | Bot traffic or unexpected cost spike | Flip **`AI Globally ON` → OFF** kill-switch in `/platform/ai` (instant stop across all stores, zero redeploy!) |

---

## 3. Production Deployment Checklist (Render Blueprint)

[render.yaml](../../render.yaml) now documents every AI variable:
- Non-secret defaults (`AI_PROVIDER=mock`, `AI_DEFAULT_CHAT_MODEL`, `AI_DEFAULT_EMBEDDING_MODEL`, `AI_EMBEDDING_DIMENSIONS=768`, `AI_REQUEST_TIMEOUT_SECONDS=30`, `AI_MAX_RETRIES=2`, `AI_DEFAULT_MAX_OUTPUT_TOKENS=1024`).
- Secrets marked **`sync: false`**: `OPENAI_API_KEY` and `GEMINI_API_KEY` *(never committed to Git!)*.

**Go-live steps:**
1. Push branch / merge to `main` (Render auto-runs `alembic upgrade head`, applying migrations `011`, `012`, `013` cleanly with PostgreSQL RLS!).
2. Verify RLS in Render Postgres:
   ```sql
   SELECT tablename, rowsecurity
   FROM pg_tables
   WHERE tablename IN (
     'tenant_ai_configs',
     'ai_usage_logs',
     'product_embeddings',
     'ai_conversations',
     'ai_messages'
   );
   ```
   All 5 rows must show `rowsecurity = true`.
3. In **Render Dashboard → `commerce-api` → Environment**, paste your live key (`OPENAI_API_KEY` or `GEMINI_API_KEY`) and set `AI_PROVIDER` (`openai` or `gemini`).
4. On `/platform/ai`, confirm **`Active Provider`** and **`API key configured`** pills are green.
5. Enable AI only on approved paid-plan stores, click **Sync Changed** in `/admin/{storeSlug}/ai`, and run one smoke test on Analytics Brief, Product Copy Draft, Smart Search, and Ask AI.

---

## 4. When to Scale Beyond This Architecture
- **> 10,000 products per store:** Enable the `pgvector` extension on PostgreSQL and add an HNSW cosine index on `product_embeddings` (keep the same table & RLS policy!).
- **Multi-instance / multi-worker API (> 2 workers):** Move `rate_limiter` and `query_embedding_cache` from Python memory to Redis.
- **High-volume catalog writes:** Add a lightweight cron/worker container that polls `background_jobs WHERE queue='ai_search' AND status='pending'` automatically every minute.
- **Live LLM evals (optional weekly cron):** Run `test_ai_evals.py` against a staging key to detect quality drift after provider model updates.
