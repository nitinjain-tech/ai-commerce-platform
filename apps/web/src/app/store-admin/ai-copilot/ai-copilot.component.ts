import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { forkJoin } from 'rxjs';
import { AIService } from '../../core/services/ai.service';
import { AuthService } from '../../core/services/auth.service';
import {
  AIPingResponse,
  SearchIndexStatus,
  SearchReindexResponse,
  StoreAIStatus,
  StoreAIUsageSummary,
} from '../../core/models/ai.models';

@Component({
  selector: 'app-store-admin-ai-copilot',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterLink],
  template: `
    <div class="page-header">
      <div>
        <h1 class="page-title">AI Copilot Hub</h1>
        <p class="page-subtitle">
          Monitor your store's AI quota, active model, usage history, and quick-launch copilot tools for {{ storeSlug }}.
        </p>
      </div>
      <div class="quick-links">
        <a [routerLink]="['/admin', storeSlug, 'analytics']" class="btn btn-secondary btn-sm">
          Analytics AI Brief
        </a>
        <a [routerLink]="['/admin', storeSlug, 'products', 'new']" class="btn btn-primary btn-sm">
          Draft Product Copy
        </a>
      </div>
    </div>

    @if (isLoading()) {
      <div class="card empty-box">Loading AI Copilot status...</div>
    } @else {
      @if (status(); as s) {
        <div class="card status-card" [class.entitled]="s.isEntitled" [class.blocked]="!s.isEntitled">
          <div class="status-top">
            <div>
              <span class="badge-pill" [class.ok]="s.isEntitled" [class.warn]="!s.isEntitled">
                {{ s.isEntitled ? 'AI Copilot Active' : 'AI Access Restricted' }}
              </span>
              @if (s.activeChatProvider === 'mock') {
                <span class="badge-pill mock">Demo Mode (mock)</span>
              }
              <h2 class="status-title">
                Active Model: <code>{{ s.activeChatProvider }} / {{ s.activeChatModel }}</code>
              </h2>
              @if (!s.isEntitled && s.blockReason) {
                <p class="block-msg">{{ s.blockReason }}</p>
              }
            </div>
            <div class="quota-box">
              <span class="lbl">Monthly Token Quota</span>
              <strong>{{ s.tokensUsedThisMonth | number }} / {{ s.monthlyTokenQuota | number }}</strong>
              <div class="progress-track">
                <div class="progress-fill" [style.width.%]="quotaPercent()"></div>
              </div>
              <span class="muted-xs">{{ s.tokensRemaining | number }} tokens remaining</span>
            </div>
          </div>
        </div>

        @if (usage(); as u) {
          <div class="kpi-grid">
            <div class="card kpi-card">
              <span class="lbl">Requests ({{ u.periodDays }}d)</span>
              <strong>{{ u.requestsCount | number }}</strong>
            </div>
            <div class="card kpi-card">
              <span class="lbl">Errors</span>
              <strong [class.err-text]="u.errorCount > 0">{{ u.errorCount | number }}</strong>
            </div>
            <div class="card kpi-card">
              <span class="lbl">Tokens Used ({{ u.periodDays }}d)</span>
              <strong>{{ u.totalTokens | number }}</strong>
            </div>
            <div class="card kpi-card">
              <span class="lbl">Est. Cost (USD)</span>
              <strong>\${{ u.estimatedCostUsd }}</strong>
            </div>
            <div class="card kpi-card">
              <span class="lbl">Avg Latency</span>
              <strong>{{ u.avgLatencyMs }} ms</strong>
            </div>
          </div>

          <div class="card section-card">
            <h3>Usage by Feature</h3>
            @if (u.byFeature.length === 0) {
              <p class="muted-sm">No AI calls recorded for this store in the last {{ u.periodDays }} days.</p>
            } @else {
              <div class="table-wrap">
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

        @if (searchIndex(); as idx) {
          <div class="card section-card">
            <div class="idx-head">
              <div>
                <h3>🔎 Hybrid Semantic Search Index</h3>
                <p class="muted-sm">
                  Active embeddings: <code>{{ idx.activeEmbeddingProvider }} / {{ idx.activeEmbeddingModel }}</code> ({{ idx.embeddingDimensions }} dims)
                </p>
              </div>
              @if (isStoreAdmin()) {
                <div class="quick-links">
                  <button
                    type="button"
                    class="btn btn-primary btn-sm"
                    [disabled]="reindexing() || !idx.isEntitled"
                    (click)="runReindex(false)"
                  >
                    {{ reindexing() ? 'Indexing...' : 'Sync Changed' }}
                  </button>
                  <button
                    type="button"
                    class="btn btn-secondary btn-sm"
                    [disabled]="reindexing() || !idx.isEntitled"
                    (click)="runReindex(true)"
                  >
                    Full Re-index
                  </button>
                </div>
              }
            </div>

            <div class="kpi-grid" style="margin-bottom: 0.75rem;">
              <div class="mini-stat">
                <span class="lbl">Indexed Fresh</span>
                <strong>{{ idx.indexedProductsCount }} / {{ idx.totalActiveProducts }}</strong>
              </div>
              <div class="mini-stat">
                <span class="lbl">Stale / Missing</span>
                <strong [class.warn-text]="idx.staleProductsCount > 0">{{ idx.staleProductsCount }}</strong>
              </div>
              <div class="mini-stat">
                <span class="lbl">Pending Outbox Jobs</span>
                <strong>{{ idx.pendingJobsCount }}</strong>
              </div>
            </div>

            @if (reindexError()) {
              <div class="alert alert-error">{{ reindexError() }}</div>
            }
            @if (reindexResult(); as rr) {
              <div class="ping-result">
                <strong>Index updated:</strong>
                {{ rr.indexedCount }} embedded · {{ rr.skippedCount }} skipped (cached) ·
                {{ rr.completedJobsCount }} job(s) completed · {{ rr.totalTokens }} tokens · \${{ rr.estimatedCostUsd }} · {{ rr.latencyMs }} ms
              </div>
            }
          </div>
        }

        @if (isStoreAdmin()) {
          <div class="card section-card">
            <h3>Gateway Diagnostics (Ping)</h3>
            <p class="muted-sm">Verify end-to-end entitlement check → AI provider → usage ledger logging.</p>
            <div class="ping-row">
              <input
                type="text"
                class="form-control"
                [(ngModel)]="pingPrompt"
                placeholder="Enter a short diagnostic prompt..."
              />
              <button type="button" class="btn btn-primary btn-sm" (click)="runPing()" [disabled]="pinging()">
                {{ pinging() ? 'Pinging...' : 'Run Ping' }}
              </button>
            </div>
            @if (pingError()) {
              <div class="alert alert-error">{{ pingError() }}</div>
            }
            @if (pingResult(); as pr) {
              <div class="ping-result">
                <p><strong>Reply:</strong> {{ pr.reply }}</p>
                <span class="muted-xs">
                  {{ pr.provider }}/{{ pr.model }} · {{ pr.totalTokens }} tokens · \${{ pr.estimatedCostUsd }} · {{ pr.latencyMs }} ms
                </span>
              </div>
            }
          </div>
        }
      }
    }
  `,
  styles: [`
    .page-header {
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      flex-wrap: wrap;
      gap: 1rem;
      margin-bottom: 1.5rem;
    }
    .page-title { font-size: 1.6rem; font-weight: 700; margin: 0; }
    .page-subtitle { color: var(--text-muted); font-size: 0.9rem; margin-top: 0.25rem; }
    .quick-links { display: flex; gap: 0.5rem; flex-wrap: wrap; }
    .status-card { padding: 1.25rem 1.5rem; margin-bottom: 1.25rem; border-left: 4px solid #cbd5e1; }
    .status-card.entitled { border-left-color: #16a34a; }
    .status-card.blocked { border-left-color: #d97706; }
    .status-top { display: flex; justify-content: space-between; flex-wrap: wrap; gap: 1.25rem; }
    .status-title { font-size: 1.05rem; margin: 0.5rem 0 0.25rem; }
    .block-msg { color: #92400e; font-size: 0.85rem; margin: 0.25rem 0 0; }
    .badge-pill {
      display: inline-block;
      padding: 0.2rem 0.6rem;
      border-radius: 9999px;
      font-size: 0.72rem;
      font-weight: 700;
      margin-right: 0.4rem;
    }
    .badge-pill.ok { background: #dcfce7; color: #166534; }
    .badge-pill.warn { background: #fef3c7; color: #92400e; }
    .badge-pill.mock { background: #e0f2fe; color: #075985; }
    .quota-box { min-width: 220px; }
    .lbl { display: block; font-size: 0.74rem; color: var(--text-muted); margin-bottom: 0.2rem; }
    .progress-track {
      height: 8px;
      background: #e2e8f0;
      border-radius: 9999px;
      margin: 0.35rem 0;
      overflow: hidden;
    }
    .progress-fill { height: 100%; background: #2563eb; }
    .muted-sm { color: var(--text-muted); font-size: 0.84rem; margin: 0.25rem 0 0.75rem; }
    .muted-xs { color: var(--text-muted); font-size: 0.75rem; }
    .kpi-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
      gap: 0.85rem;
      margin-bottom: 1.25rem;
    }
    .kpi-card { padding: 1rem; }
    .kpi-card strong { font-size: 1.25rem; }
    .err-text { color: #b91c1c; }
    .section-card { padding: 1.25rem 1.5rem; margin-bottom: 1.25rem; }
    .section-card h3 { font-size: 1rem; font-weight: 700; margin: 0 0 0.35rem; }
    .table-wrap { overflow-x: auto; }
    .data-table { width: 100%; border-collapse: collapse; font-size: 0.84rem; }
    .data-table th, .data-table td {
      text-align: left;
      padding: 0.6rem 0.5rem;
      border-bottom: 1px solid var(--border);
    }
    .data-table th { font-size: 0.72rem; text-transform: uppercase; color: var(--text-muted); }
    .ping-row { display: flex; gap: 0.5rem; flex-wrap: wrap; margin-bottom: 0.75rem; }
    .ping-row .form-control { flex: 1; min-width: 240px; }
    .ping-result {
      background: #f8fafc;
      border: 1px solid var(--border);
      border-radius: var(--radius-sm);
      padding: 0.75rem 1rem;
      font-size: 0.86rem;
    }
    .ping-result p { margin: 0 0 0.35rem; }
    .alert-error {
      background: #fee2e2;
      color: #991b1b;
      border: 1px solid #fca5a5;
      padding: 0.65rem 0.9rem;
      border-radius: var(--radius-sm);
      font-size: 0.84rem;
      margin-bottom: 0.75rem;
    }
    .empty-box { padding: 2rem; text-align: center; color: var(--text-muted); }
    .idx-head {
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      flex-wrap: wrap;
      gap: 0.75rem;
      margin-bottom: 0.75rem;
    }
    .mini-stat {
      background: #f8fafc;
      border: 1px solid var(--border);
      border-radius: var(--radius-sm);
      padding: 0.75rem;
    }
    .mini-stat strong { font-size: 1.15rem; }
    .warn-text { color: #d97706; }
  `],
})
export class StoreAdminAICopilotComponent implements OnInit {
  private readonly route = inject(ActivatedRoute);
  private readonly aiService = inject(AIService);
  private readonly authService = inject(AuthService);

  storeSlug = '';
  readonly isLoading = signal(true);
  readonly status = signal<StoreAIStatus | null>(null);
  readonly usage = signal<StoreAIUsageSummary | null>(null);
  readonly searchIndex = signal<SearchIndexStatus | null>(null);
  readonly reindexing = signal(false);
  readonly reindexError = signal<string | null>(null);
  readonly reindexResult = signal<SearchReindexResponse | null>(null);
  readonly pinging = signal(false);
  readonly pingError = signal<string | null>(null);
  readonly pingResult = signal<AIPingResponse | null>(null);
  pingPrompt = 'Confirm DhanDesk AI gateway connectivity in one short sentence.';

  readonly isStoreAdmin = computed(() => {
    const user = this.authService.currentUser();
    if (!user) return false;
    if (user.isPlatformAdmin) return true;
    return user.memberships.some((m) => m.storeSlug === this.storeSlug && m.role === 'store_admin');
  });

  readonly quotaPercent = computed(() => {
    const s = this.status();
    if (!s || !s.monthlyTokenQuota) return 0;
    return Math.min(100, Math.round((s.tokensUsedThisMonth / s.monthlyTokenQuota) * 100));
  });

  ngOnInit(): void {
    this.storeSlug = this.route.parent?.snapshot.paramMap.get('storeSlug') || '';
    this.refresh();
  }

  refresh(): void {
    if (!this.storeSlug) return;
    this.isLoading.set(true);
    forkJoin({
      status: this.aiService.getStoreStatus(this.storeSlug),
      usage: this.aiService.getStoreUsage(this.storeSlug, 30),
      searchIndex: this.aiService.getSearchIndexStatus(this.storeSlug),
    }).subscribe({
      next: ({ status, usage, searchIndex }) => {
        this.status.set(status);
        this.usage.set(usage);
        this.searchIndex.set(searchIndex);
        this.isLoading.set(false);
      },
      error: () => this.isLoading.set(false),
    });
  }

  runReindex(force: boolean): void {
    this.reindexing.set(true);
    this.reindexError.set(null);
    this.reindexResult.set(null);
    this.aiService.reindexCatalogSearch(this.storeSlug, force).subscribe({
      next: (res) => {
        this.reindexResult.set(res);
        this.reindexing.set(false);
        this.refresh();
      },
      error: (err) => {
        this.reindexError.set(err?.error?.detail || 'Catalog re-index failed.');
        this.reindexing.set(false);
      },
    });
  }

  runPing(): void {
    this.pinging.set(true);
    this.pingError.set(null);
    this.pingResult.set(null);
    this.aiService.ping(this.storeSlug, this.pingPrompt).subscribe({
      next: (res) => {
        this.pingResult.set(res);
        this.pinging.set(false);
        this.refresh();
      },
      error: (err) => {
        this.pingError.set(err?.error?.detail || 'AI ping failed.');
        this.pinging.set(false);
      },
    });
  }
}
