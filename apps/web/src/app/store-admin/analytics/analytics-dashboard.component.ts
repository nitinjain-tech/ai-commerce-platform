import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { CommerceAdminService } from '../../core/services/commerce-admin.service';
import { AIService } from '../../core/services/ai.service';
import { AnalyticsBriefFocus, AnalyticsBriefResponse } from '../../core/models/ai.models';
import { ReorderAlertItem, StoreAnalyticsOverview } from '../../core/models/commerce.models';
import { StoreCurrencyPipe } from '../../shared/pipes/store-currency.pipe';

@Component({
  selector: 'app-store-admin-analytics',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterLink, StoreCurrencyPipe],
  template: `
    <div class="page-header">
      <div>
        <h1 class="page-title">Profitability &amp; Inventory Analytics</h1>
        <p class="page-subtitle">
          Gross profit, margins, inventory velocity, and reorder recommendations for {{ storeSlug }}.
        </p>
      </div>
      <div class="period-tabs">
        @for (d of [7, 30, 90]; track d) {
          <button
            type="button"
            class="period-btn"
            [class.active]="periodDays() === d"
            (click)="changePeriod(d)"
          >
            Last {{ d }}d
          </button>
        }
      </div>
    </div>

    @if (isLoading()) {
      <div class="card empty-box">Computing store profitability &amp; inventory metrics...</div>
    } @else {
      @if (analytics(); as a) {
        <!-- KPI Cards -->
        <div class="kpi-grid">
          <div class="card kpi-card">
            <span class="kpi-label">Gross Revenue ({{ a.periodDays }}d)</span>
            <strong class="kpi-value">{{ a.grossRevenue | storeCurrency: a.currency }}</strong>
            <span class="kpi-sub">{{ a.ordersCount }} order(s) · AOV {{ a.averageOrderValue | storeCurrency: a.currency }}</span>
          </div>

          <div class="card kpi-card kpi-profit">
            <span class="kpi-label">Gross Profit</span>
            <strong class="kpi-value profit-val">{{ a.grossProfit | storeCurrency: a.currency }}</strong>
            <span class="kpi-sub">Margin: <strong>{{ a.grossMarginPct }}%</strong> (COGS {{ a.totalCogs | storeCurrency: a.currency }})</span>
          </div>

          <div class="card kpi-card">
            <span class="kpi-label">Inventory Valuation</span>
            <strong class="kpi-value">{{ a.inventoryRetailValue | storeCurrency: a.currency }}</strong>
            <span class="kpi-sub">Cost basis: {{ a.inventoryCostValue | storeCurrency: a.currency }}</span>
          </div>

          <div class="card kpi-card kpi-warn">
            <span class="kpi-label">Stock Health Alerts</span>
            <strong class="kpi-value">{{ a.lowStockSkusCount + a.outOfStockSkusCount }}</strong>
            <span class="kpi-sub">{{ a.lowStockSkusCount }} low stock · {{ a.outOfStockSkusCount }} out of stock</span>
          </div>
        </div>

        <!-- Actionable Store Insights -->
        @if (a.insights.length > 0) {
          <div class="card insights-card">
            <div class="section-head">
              <h3>💡 Store Profitability &amp; Inventory Insights</h3>
              <span class="ai-ready-badge">Smart Growth Advisor</span>
            </div>
            <div class="insights-grid">
              @for (ins of a.insights; track ins.title) {
                <div class="insight-item" [attr.data-severity]="ins.severity">
                  <div class="ins-title">{{ ins.title }}</div>
                  <p class="ins-desc">{{ ins.description }}</p>
                </div>
              }
            </div>
          </div>
        }

        <!-- Grounded AI Executive Brief -->
        <div class="card insights-card ai-brief-card">
          <div class="section-head">
            <div>
              <h3>🤖 AI Executive Brief</h3>
              <p class="muted-sm">
                Synthesizes verified KPIs from the last {{ a.periodDays }} days — never invents store figures.
              </p>
            </div>
            <div class="ai-brief-controls">
              <select class="form-control ai-focus-select" [(ngModel)]="aiBriefFocus">
                <option value="balanced">Balanced Focus</option>
                <option value="profitability">Profitability</option>
                <option value="inventory">Inventory</option>
                <option value="cashflow">Cashflow</option>
              </select>
              <button
                type="button"
                class="btn btn-primary btn-sm"
                (click)="generateAIBrief()"
                [disabled]="aiBriefLoading()"
              >
                {{ aiBriefLoading() ? 'Generating...' : 'Generate AI Brief' }}
              </button>
            </div>
          </div>

          @if (aiBriefError()) {
            <div class="alert-err">{{ aiBriefError() }}</div>
          }

          @if (aiBrief(); as ab) {
            <div class="ai-brief-body">
              <div class="ai-meta-strip">
                <span class="ai-meta-pill">{{ ab.provider }} / {{ ab.model }}</span>
                @if (ab.provider === 'mock') {
                  <span class="ai-meta-pill demo">Demo Mode (mock)</span>
                }
                <span class="ai-meta-text">
                  {{ ab.totalTokens | number }} tokens · \${{ ab.estimatedCostUsd }} · {{ ab.latencyMs }} ms
                </span>
              </div>

              <p class="ai-summary">{{ ab.brief.executiveSummary }}</p>
              <div class="ai-takeaway">
                <strong>Headline takeaway:</strong> {{ ab.brief.headlineMetricTakeaway }}
              </div>

              @if (ab.brief.dataQualityNote) {
                <div class="ai-dq-note">⚠️ {{ ab.brief.dataQualityNote }}</div>
              }

              @if (ab.brief.actions.length > 0) {
                <div class="ai-actions-grid">
                  @for (act of ab.brief.actions; track act.title) {
                    <div class="ai-action-card" [attr.data-priority]="act.priority">
                      <div class="ai-action-top">
                        <span class="prio-badge">{{ act.priority }}</span>
                        <span class="cat-badge">{{ act.category }}</span>
                      </div>
                      <div class="ai-action-title">{{ act.title }}</div>
                      <p class="ai-action-desc">{{ act.suggestedAction }}</p>
                      <span class="ai-evidence">Evidence: {{ act.metricEvidence }}</span>
                    </div>
                  }
                </div>
              }

              @if (ab.brief.risks.length > 0) {
                <div class="ai-risks">
                  <strong>Watch-outs:</strong>
                  <ul>
                    @for (r of ab.brief.risks; track r) {
                      <li>{{ r }}</li>
                    }
                  </ul>
                </div>
              }
            </div>
          }
        </div>

        <!-- Sales Channel Split: Online vs In-Store POS -->
        @if (a.channelBreakdown && a.channelBreakdown.length > 0) {
          <div class="card insights-card">
            <div class="section-head">
              <h3>🏬 Sales Channel Split: Online vs. In-Store POS</h3>
              <span class="muted-sm">Revenue &amp; profit contribution across channels</span>
            </div>
            <div class="channels-grid">
              @for (ch of a.channelBreakdown; track ch.channel) {
                <div class="channel-card" [class.pos-channel]="ch.channel === 'in_store_pos'">
                  <div class="ch-top">
                    <span class="ch-title">
                      {{ ch.channel === 'in_store_pos' ? '🧾 In-Store POS' : '🌐 Online Storefront' }}
                    </span>
                    <span class="ch-share-pill">{{ ch.revenueSharePct }}% of revenue</span>
                  </div>
                  <div class="ch-stats">
                    <div>
                      <span class="ch-lbl">Revenue</span>
                      <strong>{{ ch.revenue | storeCurrency: a.currency }}</strong>
                    </div>
                    <div>
                      <span class="ch-lbl">Gross Profit</span>
                      <strong class="profit-val">{{ ch.grossProfit | storeCurrency: a.currency }}</strong>
                    </div>
                    <div>
                      <span class="ch-lbl">Orders</span>
                      <strong>{{ ch.ordersCount }}</strong>
                    </div>
                    <div>
                      <span class="ch-lbl">Margin</span>
                      <strong>{{ ch.marginPct }}%</strong>
                    </div>
                  </div>
                  <div class="ch-bar-track">
                    <div
                      class="ch-bar-fill"
                      [class.pos-fill]="ch.channel === 'in_store_pos'"
                      [style.width.%]="ch.revenueSharePct"
                    ></div>
                  </div>
                </div>
              }
            </div>
          </div>
        }

        <!-- Revenue vs Profit Trend -->
        <div class="card chart-card">
          <div class="section-head">
            <h3>📈 Daily Revenue vs. Gross Profit (Last 14 Days)</h3>
            <div class="legend">
              <span class="leg-item"><i class="dot rev"></i> Revenue</span>
              <span class="leg-item"><i class="dot prof"></i> Profit</span>
            </div>
          </div>
          <div class="bar-chart">
            @for (pt of a.revenueTrend; track pt.date) {
              <div
                class="bar-col"
                [title]="
                  pt.date +
                  ': Rev ' +
                  (pt.revenue | storeCurrency: a.currency) +
                  ' | Profit ' +
                  (pt.profit | storeCurrency: a.currency)
                "
              >
                <div class="bar-pair">
                  <div class="bar rev-bar" [style.height.%]="barHeight(pt.revenue)"></div>
                  <div class="bar prof-bar" [style.height.%]="barHeight(pt.profit)"></div>
                </div>
                <span class="bar-lbl">{{ pt.date.slice(5) }}</span>
              </div>
            }
          </div>
        </div>

        <!-- Reorder Alerts -->
        <div class="card table-card" style="margin-bottom: 1.5rem;">
          <div class="table-header-row">
            <div>
              <h3>🚨 Restock Priority &amp; Days of Cover</h3>
              <p class="sub-txt">Estimated from your {{ a.periodDays }}-day sales velocity to prevent stockouts.</p>
            </div>
            <a [routerLink]="['/admin', storeSlug, 'inventory']" class="btn btn-secondary btn-sm">
              Manage Inventory →
            </a>
          </div>

          @if (a.reorderAlerts.length === 0) {
            <div class="empty-inline">All SKUs have healthy stock coverage!</div>
          } @else {
            <table class="data-table">
              <thead>
                <tr>
                  <th>SKU / Product</th>
                  <th>On Hand</th>
                  <th>Velocity / Day</th>
                  <th>Days Left</th>
                  <th>Suggested Reorder</th>
                  <th>Urgency</th>
                  <th style="text-align: right;">Quick Action</th>
                </tr>
              </thead>
              <tbody>
                @for (r of a.reorderAlerts; track r.variantId) {
                  <tr>
                    <td>
                      <strong>{{ r.productName }}</strong>
                      <div class="muted-sm">{{ r.variantName }} · {{ r.sku }}</div>
                    </td>
                    <td><strong>{{ r.currentStock }}</strong></td>
                    <td>{{ r.dailyVelocity }}/day</td>
                    <td>{{ r.daysOfCover !== null && r.daysOfCover !== undefined ? r.daysOfCover + 'd' : '—' }}</td>
                    <td><strong class="reorder-qty">+{{ r.suggestedReorderQty }} units</strong></td>
                    <td>
                      <span class="urgency-pill" [attr.data-urgency]="r.urgency">
                        {{ r.urgency | uppercase }}
                      </span>
                    </td>
                    <td style="text-align: right;">
                      <button type="button" class="btn btn-primary btn-xs" (click)="openRestockModal(r)">
                        + Restock
                      </button>
                    </td>
                  </tr>
                }
              </tbody>
            </table>
          }
        </div>

        <!-- SKU Breakdown Tabs: Top Profitable vs Slow Moving -->
        <div class="card table-card">
          <div class="table-header-row">
            <div class="subtabs">
              <button
                type="button"
                class="subtab-btn"
                [class.active]="skuTab() === 'top'"
                (click)="skuTab.set('top')"
              >
                🏆 Top Profitable SKUs ({{ a.topSkus.length }})
              </button>
              <button
                type="button"
                class="subtab-btn"
                [class.active]="skuTab() === 'slow'"
                (click)="skuTab.set('slow')"
              >
                🧊 Slow-Moving Capital ({{ a.slowMovingSkus.length }})
              </button>
            </div>
          </div>

          @if (skuTab() === 'top') {
            @if (a.topSkus.length === 0) {
              <div class="empty-inline">No completed sales recorded in the last {{ a.periodDays }} days.</div>
            } @else {
              <table class="data-table">
                <thead>
                  <tr>
                    <th>SKU / Product</th>
                    <th>Units Sold</th>
                    <th>Revenue</th>
                    <th>COGS</th>
                    <th>Gross Profit</th>
                    <th>Margin %</th>
                    <th>In Stock</th>
                  </tr>
                </thead>
                <tbody>
                  @for (s of a.topSkus; track s.sku) {
                    <tr>
                      <td>
                        <strong>{{ s.productName }}</strong>
                        <div class="muted-sm">{{ s.variantName }} · {{ s.sku }}</div>
                      </td>
                      <td>{{ s.unitsSold }}</td>
                      <td>{{ s.revenue | storeCurrency: a.currency }}</td>
                      <td>{{ s.cogs | storeCurrency: a.currency }}</td>
                      <td><strong class="profit-val">{{ s.grossProfit | storeCurrency: a.currency }}</strong></td>
                      <td><span class="margin-pill">{{ s.marginPct }}%</span></td>
                      <td>{{ s.currentStock }}</td>
                    </tr>
                  }
                </tbody>
              </table>
            }
          } @else {
            @if (a.slowMovingSkus.length === 0) {
              <div class="empty-inline">Every stocked SKU recorded sales in this period!</div>
            } @else {
              <table class="data-table">
                <thead>
                  <tr>
                    <th>SKU / Product</th>
                    <th>In Stock</th>
                    <th>Tied-Up Cost Capital</th>
                    <th>Retail Value</th>
                  </tr>
                </thead>
                <tbody>
                  @for (s of a.slowMovingSkus; track s.variantId) {
                    <tr>
                      <td>
                        <strong>{{ s.productName }}</strong>
                        <div class="muted-sm">{{ s.variantName }} · {{ s.sku }}</div>
                      </td>
                      <td>{{ s.currentStock }}</td>
                      <td><strong>{{ s.capitalTiedUp | storeCurrency: a.currency }}</strong></td>
                      <td>{{ s.retailValue | storeCurrency: a.currency }}</td>
                    </tr>
                  }
                </tbody>
              </table>
            }
          }
        </div>
      }
    }

    @if (restockItem(); as item) {
      <div class="modal-backdrop" (click)="restockItem.set(null)"></div>
      <div class="modal-dialog">
        <div class="modal-header">
          <h3>Quick Restock — {{ item.sku }}</h3>
          <button type="button" class="close-btn" (click)="restockItem.set(null)">✕</button>
        </div>
        <p class="sub-txt" style="margin-bottom:1rem;">
          {{ item.productName }} ({{ item.variantName }}) · Currently On Hand: <strong>{{ item.currentStock }}</strong>
        </p>

        @if (restockError()) {
          <div class="alert-err">{{ restockError() }}</div>
        }

        <div class="form-group">
          <label>Restock Quantity (+ units) *</label>
          <input type="number" min="1" [(ngModel)]="restockQty" class="form-control" />
        </div>
        <div class="form-group">
          <label>Audit Note</label>
          <input type="text" [(ngModel)]="restockNote" class="form-control" placeholder="Supplier restock from Analytics" />
        </div>

        <div class="modal-actions">
          <button type="button" class="btn btn-secondary" (click)="restockItem.set(null)">Cancel</button>
          <button type="button" class="btn btn-primary" [disabled]="restockSaving() || restockQty < 1" (click)="submitRestock()">
            {{ restockSaving() ? 'Saving...' : 'Confirm Restock (+' + restockQty + ')' }}
          </button>
        </div>
      </div>
    }
  `,
  styles: [`
    .page-header {
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 1rem;
      margin-bottom: 1.5rem;
    }
    .page-title { margin: 0; font-size: 1.5rem; color: #0f172a; }
    .page-subtitle { margin: 0.25rem 0 0; color: #64748b; font-size: 0.875rem; }
    .period-tabs {
      display: inline-flex;
      background: #e2e8f0;
      padding: 0.25rem;
      border-radius: 0.5rem;
    }
    .period-btn {
      border: none;
      background: transparent;
      padding: 0.4rem 0.8rem;
      border-radius: 0.375rem;
      font-size: 0.8125rem;
      font-weight: 600;
      cursor: pointer;
    }
    .period-btn.active { background: #ffffff; color: #0f172a; }
    .card {
      background: #ffffff;
      border: 1px solid #e2e8f0;
      border-radius: 0.875rem;
      padding: 1.25rem 1.5rem;
    }
    .kpi-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(min(180px, 100%), 1fr));
      gap: 1rem;
      margin-bottom: 1.5rem;
    }
    .kpi-card { display: flex; flex-direction: column; gap: 0.3rem; }
    .kpi-profit { border-left: 4px solid #16a34a; }
    .kpi-warn { border-left: 4px solid #f59e0b; }
    .kpi-label { font-size: 0.75rem; font-weight: 600; color: #64748b; text-transform: uppercase; }
    .kpi-value { font-size: 1.65rem; color: #0f172a; }
    .profit-val { color: #15803d; }
    .kpi-sub { font-size: 0.78rem; color: #64748b; }
    .insights-card { margin-bottom: 1.5rem; }
    .section-head {
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 0.5rem;
      margin-bottom: 1rem;
    }
    .section-head h3 { margin: 0; font-size: 1.05rem; color: #0f172a; }
    .ai-ready-badge {
      background: #f5f3ff;
      color: #6d28d9;
      font-size: 0.7rem;
      font-weight: 700;
      padding: 0.25rem 0.6rem;
      border-radius: 9999px;
      border: 1px solid #ddd6fe;
    }
    .insights-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(min(260px, 100%), 1fr));
      gap: 0.875rem;
    }
    .insight-item {
      padding: 0.875rem 1rem;
      border-radius: 0.625rem;
      border: 1px solid #e2e8f0;
      background: #f8fafc;
    }
    .insight-item[data-severity="action"] { background: #fef2f2; border-color: #fecaca; }
    .insight-item[data-severity="warning"] { background: #fffbeb; border-color: #fde68a; }
    .insight-item[data-severity="positive"] { background: #f0fdf4; border-color: #bbf7d0; }
    .ins-title { font-weight: 700; font-size: 0.875rem; color: #0f172a; margin-bottom: 0.25rem; }
    .ins-desc { margin: 0; font-size: 0.8rem; color: #475569; line-height: 1.4; }
    .chart-card { margin-bottom: 1.5rem; }
    .legend { display: flex; gap: 1rem; font-size: 0.78rem; color: #475569; }
    .leg-item { display: inline-flex; align-items: center; gap: 0.3rem; }
    .dot { width: 10px; height: 10px; border-radius: 2px; display: inline-block; }
    .dot.rev { background: #3b82f6; }
    .dot.prof { background: #16a34a; }
    .bar-chart {
      display: flex;
      align-items: flex-end;
      gap: 0.45rem;
      height: 170px;
      padding-top: 1rem;
      border-bottom: 1px solid #e2e8f0;
      overflow-x: auto;
      -webkit-overflow-scrolling: touch;
    }
    .bar-col {
      flex: 1;
      min-width: 24px;
      display: flex;
      flex-direction: column;
      align-items: center;
      height: 100%;
      justify-content: flex-end;
      gap: 0.35rem;
    }
    .bar-pair {
      display: flex;
      align-items: flex-end;
      gap: 2px;
      height: 130px;
      width: 100%;
      justify-content: center;
    }
    .bar {
      width: 40%;
      max-width: 14px;
      min-height: 2px;
      border-radius: 3px 3px 0 0;
    }
    .rev-bar { background: #3b82f6; }
    .prof-bar { background: #16a34a; }
    .bar-lbl { font-size: 0.65rem; color: #64748b; }
    .table-card { padding: 0; overflow-x: auto; }
    .table-header-row {
      padding: 1.15rem 1.5rem;
      display: flex;
      justify-content: space-between;
      align-items: center;
      border-bottom: 1px solid #f1f5f9;
      flex-wrap: wrap;
      gap: 0.75rem;
    }
    .table-header-row h3 { margin: 0; font-size: 1rem; }
    .sub-txt { margin: 0.2rem 0 0; font-size: 0.78rem; color: #64748b; }
    .data-table { width: 100%; min-width: 560px; border-collapse: collapse; }
    .data-table th, .data-table td {
      padding: 0.8rem 1.25rem;
      border-bottom: 1px solid #f1f5f9;
      text-align: left;
      font-size: 0.85rem;
    }
    .data-table th {
      background: #f8fafc;
      font-size: 0.72rem;
      text-transform: uppercase;
      color: #64748b;
    }
    .muted-sm { font-size: 0.75rem; color: #64748b; }
    .reorder-qty { color: #1d4ed8; }
    .urgency-pill {
      padding: 0.2rem 0.55rem;
      border-radius: 9999px;
      font-size: 0.7rem;
      font-weight: 700;
      background: #e2e8f0;
      color: #334155;
    }
    .urgency-pill[data-urgency="critical"] { background: #fee2e2; color: #991b1b; }
    .urgency-pill[data-urgency="high"] { background: #fef3c7; color: #92400e; }
    .margin-pill {
      background: #dcfce7;
      color: #166534;
      padding: 0.15rem 0.5rem;
      border-radius: 9999px;
      font-weight: 700;
      font-size: 0.75rem;
    }
    .subtabs { display: flex; flex-wrap: wrap; gap: 0.5rem; }
    .subtab-btn {
      padding: 0.4rem 0.85rem;
      border: 1px solid #e2e8f0;
      background: #f8fafc;
      border-radius: 9999px;
      font-size: 0.8125rem;
      font-weight: 600;
      cursor: pointer;
    }
    .subtab-btn.active { background: #0f172a; color: #fff; border-color: #0f172a; }
    .empty-box, .empty-inline { padding: 2rem; text-align: center; color: #64748b; }
    .channels-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(min(260px, 100%), 1fr));
      gap: 1rem;
    }
    .channel-card {
      border: 1px solid #e2e8f0;
      border-radius: 0.75rem;
      padding: 1rem 1.15rem;
      background: #f8fafc;
      border-left: 4px solid #3b82f6;
    }
    .channel-card.pos-channel { border-left-color: #d97706; }
    .ch-top {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 0.5rem;
      flex-wrap: wrap;
      margin-bottom: 0.85rem;
    }
    .ch-title { font-weight: 700; font-size: 0.95rem; color: #0f172a; }
    .ch-share-pill {
      font-size: 0.72rem;
      font-weight: 700;
      background: #e2e8f0;
      color: #334155;
      padding: 0.15rem 0.5rem;
      border-radius: 9999px;
    }
    .ch-stats {
      display: grid;
      grid-template-columns: repeat(2, 1fr);
      gap: 0.6rem;
      margin-bottom: 0.85rem;
    }
    .ch-stats > div { display: flex; flex-direction: column; }
    .ch-lbl { font-size: 0.72rem; color: #64748b; text-transform: uppercase; font-weight: 600; }
    .ch-stats strong { font-size: 1rem; color: #0f172a; }
    .ch-bar-track { height: 7px; background: #e2e8f0; border-radius: 9999px; overflow: hidden; }
    .ch-bar-fill { height: 100%; background: #3b82f6; border-radius: 9999px; }
    .ch-bar-fill.pos-fill { background: #d97706; }
    .btn-xs { padding: 0.25rem 0.55rem; font-size: 0.75rem; }
    .btn-sm { padding: 0.375rem 0.75rem; font-size: 0.8125rem; }
    .modal-backdrop { position: fixed; inset: 0; background: rgba(15,23,42,0.45); z-index: 90; }
    .modal-dialog {
      position: fixed;
      top: 50%; left: 50%;
      transform: translate(-50%, -50%);
      width: 92%; max-width: 440px;
      background: #fff;
      border-radius: 0.875rem;
      padding: 1.5rem;
      z-index: 100;
    }
    .modal-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 0.35rem; }
    .modal-header h3 { margin: 0; font-size: 1.05rem; }
    .close-btn { background: #f1f5f9; border: none; width: 28px; height: 28px; border-radius: 50%; cursor: pointer; }
    .form-group { margin-bottom: 0.9rem; }
    .form-group label { display: block; font-size: 0.8rem; font-weight: 600; color: #334155; margin-bottom: 0.25rem; }
    .modal-actions { display: flex; justify-content: flex-end; gap: 0.6rem; margin-top: 1rem; }
    .alert-err { background: #fef2f2; color: #b91c1c; padding: 0.6rem; border-radius: 0.4rem; font-size: 0.8rem; margin-bottom: 0.75rem; }
    @media (max-width: 640px) {
      .kpi-value { font-size: 1.35rem; }
      .table-header-row { padding: 1rem; }
      .data-table th, .data-table td { padding: 0.65rem 0.85rem; }
    }
    .ai-brief-card { border-left: 4px solid #2563eb; }
    .ai-brief-controls { display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap; }
    .ai-focus-select { width: auto; min-width: 150px; padding: 0.35rem 0.6rem; font-size: 0.8125rem; }
    .ai-brief-body { margin-top: 0.5rem; }
    .ai-meta-strip { display: flex; align-items: center; flex-wrap: wrap; gap: 0.5rem; margin-bottom: 0.75rem; }
    .ai-meta-pill {
      background: #eff6ff; color: #1d4ed8; font-size: 0.7rem; font-weight: 700;
      padding: 0.15rem 0.55rem; border-radius: 9999px;
    }
    .ai-meta-pill.demo { background: #e0f2fe; color: #075985; }
    .ai-meta-text { font-size: 0.75rem; color: #64748b; }
    .ai-summary { font-size: 0.92rem; color: #0f172a; line-height: 1.5; margin: 0 0 0.65rem; }
    .ai-takeaway {
      background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 0.5rem;
      padding: 0.6rem 0.85rem; font-size: 0.85rem; margin-bottom: 0.75rem;
    }
    .ai-dq-note {
      background: #fffbeb; border: 1px solid #fcd34d; color: #92400e;
      padding: 0.55rem 0.85rem; border-radius: 0.5rem; font-size: 0.82rem; margin-bottom: 0.75rem;
    }
    .ai-actions-grid {
      display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 0.75rem; margin-bottom: 0.75rem;
    }
    .ai-action-card {
      border: 1px solid #e2e8f0; border-radius: 0.5rem; padding: 0.8rem; background: #ffffff;
    }
    .ai-action-card[data-priority='high'] { border-left: 3px solid #dc2626; }
    .ai-action-card[data-priority='medium'] { border-left: 3px solid #d97706; }
    .ai-action-top { display: flex; gap: 0.35rem; margin-bottom: 0.35rem; }
    .prio-badge, .cat-badge {
      font-size: 0.65rem; font-weight: 700; text-transform: uppercase;
      padding: 0.1rem 0.4rem; border-radius: 0.25rem; background: #f1f5f9; color: #334155;
    }
    .ai-action-title { font-weight: 700; font-size: 0.86rem; margin-bottom: 0.25rem; }
    .ai-action-desc { font-size: 0.81rem; color: #334155; margin: 0 0 0.35rem; }
    .ai-evidence { font-size: 0.72rem; color: #64748b; font-style: italic; }
    .ai-risks { font-size: 0.82rem; color: #475569; }
    .ai-risks ul { margin: 0.3rem 0 0; padding-left: 1.2rem; }
  `],
})
export class StoreAdminAnalyticsDashboardComponent implements OnInit {
  private readonly route = inject(ActivatedRoute);
  private readonly commerceService = inject(CommerceAdminService);
  private readonly aiService = inject(AIService);

  storeSlug = '';
  readonly periodDays = signal<number>(30);
  readonly skuTab = signal<'top' | 'slow'>('top');
  readonly analytics = signal<StoreAnalyticsOverview | null>(null);
  readonly isLoading = signal<boolean>(true);
  readonly aiBrief = signal<AnalyticsBriefResponse | null>(null);
  readonly aiBriefLoading = signal<boolean>(false);
  readonly aiBriefError = signal<string | null>(null);
  aiBriefFocus: AnalyticsBriefFocus = 'balanced';
  readonly restockItem = signal<ReorderAlertItem | null>(null);
  readonly restockSaving = signal(false);
  readonly restockError = signal<string | null>(null);
  restockQty = 10;
  restockNote = '';

  readonly maxTrendValue = computed(() => {
    const trend = this.analytics()?.revenueTrend || [];
    const maxVal = Math.max(...trend.map((t) => Math.max(t.revenue, t.profit)), 1);
    return maxVal;
  });

  ngOnInit(): void {
    this.storeSlug = this.route.parent?.snapshot.paramMap.get('storeSlug') || '';
    this.loadAnalytics();
  }

  changePeriod(days: number): void {
    this.periodDays.set(days);
    this.aiBrief.set(null);
    this.aiBriefError.set(null);
    this.loadAnalytics();
  }

  generateAIBrief(): void {
    if (!this.storeSlug) return;
    const validPeriod = (
      this.periodDays() === 7 || this.periodDays() === 90 ? this.periodDays() : 30
    ) as 7 | 30 | 90;
    this.aiBriefLoading.set(true);
    this.aiBriefError.set(null);
    this.aiService.generateAnalyticsBrief(this.storeSlug, validPeriod, this.aiBriefFocus).subscribe({
      next: (res) => {
        this.aiBrief.set(res);
        this.aiBriefLoading.set(false);
      },
      error: (err) => {
        this.aiBriefError.set(
          err?.error?.detail || 'Could not generate AI brief. Check your AI plan and store toggle.'
        );
        this.aiBriefLoading.set(false);
      },
    });
  }

  loadAnalytics(): void {
    if (!this.storeSlug) return;
    this.isLoading.set(true);
    this.commerceService.getStoreAnalytics(this.storeSlug, this.periodDays()).subscribe({
      next: (res) => {
        this.analytics.set(res);
        this.isLoading.set(false);
      },
      error: () => this.isLoading.set(false),
    });
  }

  barHeight(val: number): number {
    if (val <= 0) return 2;
    return Math.max(4, Math.min(100, Math.round((val / this.maxTrendValue()) * 100)));
  }

  openRestockModal(item: ReorderAlertItem): void {
    this.restockError.set(null);
    this.restockQty = Math.max(item.suggestedReorderQty || 10, 1);
    this.restockNote = `Restock from Analytics alert (${item.sku})`;
    this.restockItem.set(item);
  }

  submitRestock(): void {
    const item = this.restockItem();
    if (!item || this.restockQty < 1) return;
    this.restockSaving.set(true);
    this.restockError.set(null);

    this.commerceService
      .adjustInventory(this.storeSlug, item.variantId, {
        movementType: 'restock',
        quantityDelta: Number(this.restockQty),
        note: this.restockNote || undefined,
      })
      .subscribe({
        next: () => {
          this.restockSaving.set(false);
          this.restockItem.set(null);
          this.loadAnalytics();
        },
        error: (err) => {
          this.restockSaving.set(false);
          this.restockError.set(err?.error?.detail || 'Failed to restock SKU.');
        },
      });
  }
}
