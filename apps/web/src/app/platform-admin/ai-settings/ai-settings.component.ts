import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { forkJoin } from 'rxjs';
import { AIService } from '../../core/services/ai.service';
import {
  AIPlatformConfig,
  AIUsageLogItem,
  ModelCatalogEntry,
  PlatformAIUsageOverview,
  TenantAIStatus,
} from '../../core/models/ai.models';
import { SubscriptionPlan } from '../../core/models/commerce.models';

@Component({
  selector: 'app-platform-admin-ai-settings',
  standalone: true,
  imports: [CommonModule, FormsModule],
  template: `
    <div class="page-header">
      <div>
        <h1 class="page-title">AI Platform Controls</h1>
        <p class="page-subtitle">
          Configure global kill-switch, default LLM &amp; embedding models, paid-plan token quotas, and per-store overrides.
        </p>
      </div>
      <button type="button" class="btn btn-secondary btn-sm" (click)="loadAll()" [disabled]="isLoading()">
        Refresh
      </button>
    </div>

    @if (feedback()) {
      <div class="alert" [class.alert-success]="feedbackType() === 'success'" [class.alert-error]="feedbackType() === 'error'">
        {{ feedback() }}
      </div>
    }

    @if (isLoading()) {
      <div class="card empty-box">Loading AI platform configuration...</div>
    } @else {
      @if (config(); as cfg) {
        <!-- Global Defaults & Kill-Switch -->
        <div class="card section-card">
          <div class="section-head">
            <div>
              <h2>Global Gateway &amp; Default Models</h2>
              <p class="muted-sm">Changes apply immediately at runtime without redeploying and are recorded in Audit Logs.</p>
            </div>
            <div class="badges-row">
              <span class="status-pill ok">
                Active Provider: {{ cfg.activeProvider }}
              </span>
              <span class="status-pill" [class.ok]="cfg.activeProviderKeyConfigured" [class.warn]="!cfg.activeProviderKeyConfigured">
                {{
                  cfg.activeProvider === 'mock'
                    ? 'Demo mode (no API key needed)'
                    : cfg.activeProviderKeyConfigured
                      ? cfg.activeProvider.toUpperCase() + ' API key configured'
                      : cfg.activeProvider.toUpperCase() + ' API key missing in .env'
                }}
              </span>
              <label class="kill-switch">
                <input type="checkbox" [(ngModel)]="formGlobalEnabled" />
                <span>{{ formGlobalEnabled ? 'AI Globally ON' : 'KILL-SWITCH ACTIVE (OFF)' }}</span>
              </label>
            </div>
          </div>

          <div class="form-grid">
            <div class="form-field">
              <label>Default Chat Model</label>
              <select class="form-control" [(ngModel)]="selectedChatKey">
                @for (m of enabledChatModels(); track m.provider + ':' + m.modelId) {
                  <option [value]="m.provider + ':' + m.modelId">
                    {{ m.displayName }} ({{ m.provider }} / {{ m.modelId }})
                  </option>
                }
              </select>
            </div>

            <div class="form-field">
              <label>Default Embedding Model</label>
              <select class="form-control" [(ngModel)]="selectedEmbedKey">
                @for (m of enabledEmbeddingModels(); track m.provider + ':' + m.modelId) {
                  <option [value]="m.provider + ':' + m.modelId">
                    {{ m.displayName }} ({{ m.provider }} / {{ m.modelId }})
                  </option>
                }
              </select>
            </div>

            <div class="form-field">
              <label>Embedding Dimensions</label>
              <input type="number" class="form-control" min="64" max="3072" [(ngModel)]="formDimensions" />
            </div>
          </div>

          <div class="actions-row">
            <button type="button" class="btn btn-primary btn-sm" (click)="saveGlobalConfig()" [disabled]="savingGlobal()">
              {{ savingGlobal() ? 'Saving...' : 'Save Global AI Config' }}
            </button>
          </div>
        </div>

        <!-- Paid Plan AI Quotas -->
        <div class="card section-card">
          <div class="section-head">
            <div>
              <h2>Subscription Plan AI Quotas</h2>
              <p class="muted-sm">AI is strictly restricted to paid plans. Free plans remain locked to disabled (0 tokens).</p>
            </div>
          </div>

          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>Plan</th>
                  <th>Pricing</th>
                  <th>AI Included</th>
                  <th>Monthly Token Quota</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                @for (p of plans(); track p.code) {
                  <tr>
                    <td>
                      <strong>{{ p.name }}</strong>
                      <span class="muted-xs block">{{ p.code }}</span>
                    </td>
                    <td>{{ p.currency }} {{ p.monthlyPrice }}/mo</td>
                    <td>
                      <label class="inline-check">
                        <input
                          type="checkbox"
                          [(ngModel)]="planEdits[p.code].allowAi"
                          [disabled]="!isPaidPlan(p)"
                        />
                        <span>{{ isPaidPlan(p) ? (planEdits[p.code].allowAi ? 'Allowed' : 'Off') : 'Free tier locked' }}</span>
                      </label>
                    </td>
                    <td>
                      <input
                        type="number"
                        class="form-control compact-input"
                        min="0"
                        step="10000"
                        [(ngModel)]="planEdits[p.code].aiMonthlyTokenQuota"
                        [disabled]="!isPaidPlan(p)"
                      />
                    </td>
                    <td>
                      <button
                        type="button"
                        class="btn btn-secondary btn-xs"
                        [disabled]="!isPaidPlan(p) || savingPlan() === p.code"
                        (click)="savePlan(p)"
                      >
                        {{ savingPlan() === p.code ? 'Saving...' : 'Update' }}
                      </button>
                    </td>
                  </tr>
                }
              </tbody>
            </table>
          </div>
        </div>

        <!-- Per-Tenant Toggle & Overrides -->
        <div class="card section-card">
          <div class="section-head">
            <div>
              <h2>Store AI Access &amp; Overrides</h2>
              <p class="muted-sm">Requires both a paid AI plan AND the per-store toggle ON. Leave overrides blank to inherit defaults.</p>
            </div>
          </div>

          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>Store</th>
                  <th>Plan &amp; Status</th>
                  <th>AI Toggle</th>
                  <th>Chat Model Override</th>
                  <th>Monthly Budget Override</th>
                  <th>Usage (This Month)</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                @for (t of tenants(); track t.tenantId) {
                  <tr>
                    <td>
                      <strong>{{ t.tenantName }}</strong>
                      <span class="muted-xs block">{{ t.tenantSlug }}</span>
                    </td>
                    <td>
                      <span class="plan-pill">{{ t.planName }}</span>
                      <span
                        class="status-pill sm"
                        [class.ok]="t.isEntitled"
                        [class.err]="!t.isEntitled"
                        [title]="t.blockReason || 'Entitled'"
                      >
                        {{ t.isEntitled ? 'Active' : (t.blockCode || 'Blocked') }}
                      </span>
                    </td>
                    <td>
                      <label class="inline-check">
                        <input type="checkbox" [(ngModel)]="tenantEdits[t.tenantId].aiEnabled" />
                        <span>{{ tenantEdits[t.tenantId].aiEnabled ? 'On' : 'Off' }}</span>
                      </label>
                    </td>
                    <td>
                      <select class="form-control compact-input" [(ngModel)]="tenantEdits[t.tenantId].chatKey">
                        <option value="">Inherit ({{ cfg.defaultChatModel }})</option>
                        @for (m of enabledChatModels(); track m.provider + ':' + m.modelId) {
                          <option [value]="m.provider + ':' + m.modelId">
                            {{ m.provider }} / {{ m.modelId }}
                          </option>
                        }
                      </select>
                    </td>
                    <td>
                      <input
                        type="number"
                        class="form-control compact-input"
                        min="0"
                        placeholder="Inherit plan"
                        [(ngModel)]="tenantEdits[t.tenantId].monthlyTokenBudget"
                      />
                    </td>
                    <td>
                      <div class="usage-cell">
                        <span>{{ t.tokensUsedThisMonth | number }} / {{ t.monthlyTokenQuota | number }}</span>
                        <div class="mini-bar">
                          <div class="mini-fill" [style.width.%]="usagePercent(t)"></div>
                        </div>
                      </div>
                    </td>
                    <td>
                      <button
                        type="button"
                        class="btn btn-primary btn-xs"
                        [disabled]="savingTenant() === t.tenantId"
                        (click)="saveTenant(t)"
                      >
                        {{ savingTenant() === t.tenantId ? '...' : 'Save' }}
                      </button>
                    </td>
                  </tr>
                }
              </tbody>
            </table>
          </div>
        </div>

        <!-- Usage Rollup -->
        @if (usage(); as u) {
          <div class="card section-card">
            <div class="section-head">
              <h2>Platform AI Usage (Last {{ u.periodDays }} Days)</h2>
            </div>
            <div class="kpi-row">
              <div class="mini-kpi">
                <span class="lbl">Requests</span>
                <strong>{{ u.totalRequests | number }}</strong>
              </div>
              <div class="mini-kpi">
                <span class="lbl">Errors</span>
                <strong [class.err-text]="u.totalErrors > 0">{{ u.totalErrors | number }}</strong>
              </div>
              <div class="mini-kpi">
                <span class="lbl">Total Tokens</span>
                <strong>{{ u.totalTokens | number }}</strong>
              </div>
              <div class="mini-kpi">
                <span class="lbl">Est. Cost (USD)</span>
                <strong>\${{ u.estimatedCostUsd }}</strong>
              </div>
              <div class="mini-kpi">
                <span class="lbl">Avg Latency</span>
                <strong>{{ u.avgLatencyMs }} ms</strong>
              </div>
            </div>

            @if (u.byFeature.length > 0) {
              <div class="table-wrap" style="margin-top: 1rem;">
                <table class="data-table">
                  <thead>
                    <tr>
                      <th>Feature</th>
                      <th>Requests</th>
                      <th>Errors</th>
                      <th>Tokens</th>
                      <th>Cost (USD)</th>
                      <th>Avg Latency</th>
                    </tr>
                  </thead>
                  <tbody>
                    @for (f of u.byFeature; track f.feature) {
                      <tr>
                        <td><code>{{ f.feature }}</code></td>
                        <td>{{ f.requestsCount }}</td>
                        <td>{{ f.errorCount }}</td>
                        <td>{{ f.totalTokens | number }}</td>
                        <td>\${{ f.estimatedCostUsd }}</td>
                        <td>{{ f.avgLatencyMs }} ms</td>
                      </tr>
                    }
                  </tbody>
                </table>
              </div>
            }
          </div>
        }

        <!-- Recent AI Activity & Errors (Metadata-only, zero prompts/PII) -->
        <div class="card section-card">
          <div class="section-head">
            <div>
              <h2>Recent AI Activity &amp; Errors</h2>
              <p class="muted-sm">Metadata-only audit feed (raw prompts and shopper PII are never stored).</p>
            </div>
            <div class="badges-row">
              <button
                type="button"
                class="btn btn-xs"
                [class.btn-primary]="logsFilter() === 'all'"
                [class.btn-secondary]="logsFilter() !== 'all'"
                (click)="setLogsFilter('all')"
              >
                All
              </button>
              <button
                type="button"
                class="btn btn-xs"
                [class.btn-primary]="logsFilter() === 'error'"
                [class.btn-secondary]="logsFilter() !== 'error'"
                (click)="setLogsFilter('error')"
              >
                Errors Only
              </button>
            </div>
          </div>

          @if (logs().length === 0) {
            <p class="muted-sm">No matching AI invocations recorded yet.</p>
          } @else {
            <div class="table-wrap">
              <table class="data-table">
                <thead>
                  <tr>
                    <th>Time</th>
                    <th>Store</th>
                    <th>Feature</th>
                    <th>Model</th>
                    <th>Status</th>
                    <th>Tokens</th>
                    <th>Cost</th>
                    <th>Latency</th>
                  </tr>
                </thead>
                <tbody>
                  @for (row of logs(); track row.id) {
                    <tr>
                      <td class="muted-xs">{{ row.createdAt | date: 'short' }}</td>
                      <td><code>{{ row.tenantSlug }}</code></td>
                      <td><code>{{ row.feature }}</code></td>
                      <td class="muted-xs">{{ row.provider }}/{{ row.model }}</td>
                      <td>
                        <span class="status-pill" [class.ok]="row.status === 'success'" [class.err]="row.status !== 'success'">
                          {{ row.status }}{{ row.errorCode ? ' · ' + row.errorCode : '' }}
                        </span>
                      </td>
                      <td>{{ row.totalTokens | number }}</td>
                      <td>\${{ row.estimatedCostUsd }}</td>
                      <td>{{ row.latencyMs }} ms</td>
                    </tr>
                  }
                </tbody>
              </table>
            </div>
          }
        </div>
      }
    }
  `,
  styles: [`
    .page-header {
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      gap: 1rem;
      margin-bottom: 1.5rem;
    }
    .page-title { font-size: 1.6rem; font-weight: 700; margin: 0; }
    .page-subtitle { color: var(--text-muted); font-size: 0.9rem; margin-top: 0.25rem; }
    .section-card { padding: 1.25rem 1.5rem; margin-bottom: 1.25rem; }
    .section-head {
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      flex-wrap: wrap;
      gap: 1rem;
      margin-bottom: 1rem;
    }
    .section-head h2 { font-size: 1.1rem; font-weight: 700; margin: 0; }
    .muted-sm { color: var(--text-muted); font-size: 0.82rem; margin: 0.2rem 0 0; }
    .muted-xs { color: var(--text-muted); font-size: 0.72rem; }
    .block { display: block; }
    .badges-row { display: flex; align-items: center; flex-wrap: wrap; gap: 0.75rem; }
    .status-pill {
      padding: 0.2rem 0.6rem;
      border-radius: 9999px;
      font-size: 0.72rem;
      font-weight: 600;
      background: #e2e8f0;
      color: #334155;
    }
    .status-pill.ok { background: #dcfce7; color: #166534; }
    .status-pill.warn { background: #fef3c7; color: #92400e; }
    .status-pill.err { background: #fee2e2; color: #991b1b; }
    .status-pill.sm { margin-left: 0.4rem; }
    .plan-pill { font-size: 0.75rem; font-weight: 600; color: #1e293b; }
    .kill-switch {
      display: inline-flex;
      align-items: center;
      gap: 0.4rem;
      font-size: 0.8rem;
      font-weight: 600;
      cursor: pointer;
    }
    .form-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
      gap: 1rem;
    }
    .form-field label {
      display: block;
      font-size: 0.78rem;
      font-weight: 600;
      margin-bottom: 0.35rem;
      color: #334155;
    }
    .actions-row { margin-top: 1rem; display: flex; justify-content: flex-end; }
    .table-wrap { overflow-x: auto; }
    .data-table { width: 100%; border-collapse: collapse; font-size: 0.84rem; }
    .data-table th, .data-table td {
      text-align: left;
      padding: 0.65rem 0.6rem;
      border-bottom: 1px solid var(--border);
      vertical-align: middle;
    }
    .data-table th { font-size: 0.72rem; text-transform: uppercase; color: var(--text-muted); }
    .compact-input { padding: 0.35rem 0.5rem; font-size: 0.8rem; min-width: 140px; }
    .inline-check { display: inline-flex; align-items: center; gap: 0.35rem; font-size: 0.8rem; }
    .usage-cell { min-width: 130px; font-size: 0.78rem; }
    .mini-bar {
      height: 5px;
      background: #e2e8f0;
      border-radius: 9999px;
      margin-top: 0.25rem;
      overflow: hidden;
    }
    .mini-fill { height: 100%; background: #2563eb; }
    .kpi-row {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
      gap: 0.75rem;
    }
    .mini-kpi {
      background: #f8fafc;
      border: 1px solid var(--border);
      border-radius: var(--radius-sm);
      padding: 0.75rem;
    }
    .mini-kpi .lbl { display: block; font-size: 0.72rem; color: var(--text-muted); }
    .mini-kpi strong { font-size: 1.15rem; }
    .err-text { color: #b91c1c; }
    .btn-xs { padding: 0.28rem 0.6rem; font-size: 0.75rem; }
    .empty-box { padding: 2rem; text-align: center; color: var(--text-muted); }
    .alert {
      padding: 0.75rem 1rem;
      border-radius: var(--radius-sm);
      font-size: 0.85rem;
      margin-bottom: 1rem;
    }
    .alert-success { background: #dcfce7; color: #166534; border: 1px solid #86efac; }
    .alert-error { background: #fee2e2; color: #991b1b; border: 1px solid #fca5a5; }
  `],
})
export class PlatformAdminAISettingsComponent implements OnInit {
  private readonly aiService = inject(AIService);

  readonly isLoading = signal(true);
  readonly savingGlobal = signal(false);
  readonly savingPlan = signal<string | null>(null);
  readonly savingTenant = signal<string | null>(null);
  readonly feedback = signal<string | null>(null);
  readonly feedbackType = signal<'success' | 'error'>('success');

  readonly config = signal<AIPlatformConfig | null>(null);
  readonly plans = signal<SubscriptionPlan[]>([]);
  readonly tenants = signal<TenantAIStatus[]>([]);
  readonly usage = signal<PlatformAIUsageOverview | null>(null);
  readonly logs = signal<AIUsageLogItem[]>([]);
  readonly logsFilter = signal<'all' | 'error'>('all');

  formGlobalEnabled = true;
  selectedChatKey = '';
  selectedEmbedKey = '';
  formDimensions = 768;

  planEdits: Record<string, { allowAi: boolean; aiMonthlyTokenQuota: number }> = {};
  tenantEdits: Record<
    string,
    { aiEnabled: boolean; chatKey: string; monthlyTokenBudget: number | null }
  > = {};

  readonly enabledChatModels = computed<ModelCatalogEntry[]>(() => {
    const cfg = this.config();
    if (!cfg) return [];
    const active = cfg.activeProvider.toLowerCase();
    return cfg.allowedModels.filter(
      (m) => m.isEnabled && m.capability === 'chat' && m.provider.toLowerCase() === active
    );
  });

  readonly enabledEmbeddingModels = computed<ModelCatalogEntry[]>(() => {
    const cfg = this.config();
    if (!cfg) return [];
    const active = cfg.activeProvider.toLowerCase();
    return cfg.allowedModels.filter(
      (m) => m.isEnabled && m.capability === 'embedding' && m.provider.toLowerCase() === active
    );
  });

  ngOnInit(): void {
    this.loadAll();
  }

  loadAll(): void {
    this.isLoading.set(true);
    forkJoin({
      cfg: this.aiService.getPlatformConfig(),
      plans: this.aiService.listPlatformPlans(),
      tenants: this.aiService.listPlatformTenantStatuses(),
      usage: this.aiService.getPlatformUsage(30),
      logs: this.aiService.listPlatformLogs(
        this.logsFilter() === 'error' ? 'error' : undefined,
        25
      ),
    }).subscribe({
      next: ({ cfg, plans, tenants, usage, logs }) => {
        this.config.set(cfg);
        this.formGlobalEnabled = cfg.aiGloballyEnabled;
        this.selectedChatKey = `${cfg.defaultChatProvider}:${cfg.defaultChatModel}`;
        this.selectedEmbedKey = `${cfg.defaultEmbeddingProvider}:${cfg.defaultEmbeddingModel}`;
        this.formDimensions = cfg.embeddingDimensions;

        this.plans.set(plans);
        this.planEdits = {};
        for (const p of plans) {
          this.planEdits[p.code] = {
            allowAi: Boolean(p.allowAi),
            aiMonthlyTokenQuota: Number(p.aiMonthlyTokenQuota || 0),
          };
        }

        this.tenants.set(tenants);
        this.tenantEdits = {};
        for (const t of tenants) {
          this.tenantEdits[t.tenantId] = {
            aiEnabled: t.tenantAiEnabled,
            chatKey:
              t.overrideChatProvider && t.overrideChatModel
                ? `${t.overrideChatProvider}:${t.overrideChatModel}`
                : '',
            monthlyTokenBudget:
              t.overrideMonthlyTokenBudget !== undefined ? t.overrideMonthlyTokenBudget : null,
          };
        }

        this.usage.set(usage);
        this.logs.set(logs);
        this.isLoading.set(false);
      },
      error: (err) => {
        this.showFeedback(err?.error?.detail || 'Failed to load AI settings.', 'error');
        this.isLoading.set(false);
      },
    });
  }

  setLogsFilter(filter: 'all' | 'error'): void {
    this.logsFilter.set(filter);
    this.aiService.listPlatformLogs(filter === 'error' ? 'error' : undefined, 25).subscribe({
      next: (rows) => this.logs.set(rows),
    });
  }

  isPaidPlan(plan: SubscriptionPlan): boolean {
    return Number(plan.monthlyPrice) > 0 || Number(plan.yearlyPrice) > 0;
  }

  usagePercent(t: TenantAIStatus): number {
    if (!t.monthlyTokenQuota || t.monthlyTokenQuota <= 0) return 0;
    return Math.min(100, Math.round((t.tokensUsedThisMonth / t.monthlyTokenQuota) * 100));
  }

  saveGlobalConfig(): void {
    const [chatProvider, chatModel] = this.selectedChatKey.split(':');
    const [embedProvider, embedModel] = this.selectedEmbedKey.split(':');
    this.savingGlobal.set(true);
    this.aiService
      .updatePlatformConfig({
        aiGloballyEnabled: this.formGlobalEnabled,
        defaultChatProvider: chatProvider,
        defaultChatModel: chatModel,
        defaultEmbeddingProvider: embedProvider,
        defaultEmbeddingModel: embedModel,
        embeddingDimensions: Number(this.formDimensions),
      })
      .subscribe({
        next: () => {
          this.savingGlobal.set(false);
          this.showFeedback('Global AI configuration updated and audited.', 'success');
          this.loadAll();
        },
        error: (err) => {
          this.savingGlobal.set(false);
          this.showFeedback(err?.error?.detail || 'Failed to save global config.', 'error');
        },
      });
  }

  savePlan(plan: SubscriptionPlan): void {
    const edit = this.planEdits[plan.code];
    if (!edit) return;
    this.savingPlan.set(plan.code);
    this.aiService
      .updatePlanAI(plan.code, {
        allowAi: edit.allowAi,
        aiMonthlyTokenQuota: Number(edit.aiMonthlyTokenQuota || 0),
      })
      .subscribe({
        next: () => {
          this.savingPlan.set(null);
          this.showFeedback(`Updated AI quota for '${plan.name}'.`, 'success');
          this.loadAll();
        },
        error: (err) => {
          this.savingPlan.set(null);
          this.showFeedback(err?.error?.detail || 'Failed to update plan quota.', 'error');
        },
      });
  }

  saveTenant(tenant: TenantAIStatus): void {
    const edit = this.tenantEdits[tenant.tenantId];
    if (!edit) return;
    const hasOverride = Boolean(edit.chatKey);
    const [chatProvider, chatModel] = hasOverride ? edit.chatKey.split(':') : [null, null];
    const parsedBudget =
      edit.monthlyTokenBudget === null || edit.monthlyTokenBudget === undefined
        ? null
        : Number(edit.monthlyTokenBudget);

    this.savingTenant.set(tenant.tenantId);
    this.aiService
      .updateTenantAIConfig(tenant.tenantId, {
        aiEnabled: edit.aiEnabled,
        chatProvider,
        chatModel,
        monthlyTokenBudget: Number.isNaN(parsedBudget as number) ? null : parsedBudget,
      })
      .subscribe({
        next: () => {
          this.savingTenant.set(null);
          this.showFeedback(`Updated AI configuration for '${tenant.tenantName}'.`, 'success');
          this.loadAll();
        },
        error: (err) => {
          this.savingTenant.set(null);
          this.showFeedback(err?.error?.detail || 'Failed to update store AI config.', 'error');
        },
      });
  }

  private showFeedback(message: string, type: 'success' | 'error'): void {
    this.feedback.set(message);
    this.feedbackType.set(type);
  }
}
