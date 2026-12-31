import { Component, OnInit, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { ActivatedRoute } from '@angular/router';
import { CommerceAdminService } from '../../core/services/commerce-admin.service';
import { SubscriptionPlan, TenantSubscription } from '../../core/models/commerce.models';
import { StoreCurrencyPipe } from '../../shared/pipes/store-currency.pipe';

@Component({
  selector: 'app-store-admin-billing',
  standalone: true,
  imports: [CommonModule, StoreCurrencyPipe],
  template: `
    <div class="page-header">
      <div>
        <h1 class="page-title">Plan & Usage</h1>
        <p class="page-subtitle">
          Manage your active plan, product capacity, and included tools for {{ storeSlug }}.
        </p>
      </div>
      <div class="cycle-toggle">
        <button
          type="button"
          class="cycle-btn"
          [class.active]="billingCycle() === 'monthly'"
          (click)="billingCycle.set('monthly')"
        >
          Monthly
        </button>
        <button
          type="button"
          class="cycle-btn"
          [class.active]="billingCycle() === 'yearly'"
          (click)="billingCycle.set('yearly')"
        >
          Yearly (Save ~17%)
        </button>
      </div>
    </div>

    @if (feedbackMessage()) {
      <div class="alert-success">{{ feedbackMessage() }}</div>
    }
    @if (errorMessage()) {
      <div class="alert-error">{{ errorMessage() }}</div>
    }

    @if (subscription(); as sub) {
      @if (sub.requestStatus === 'pending' && sub.requestedPlanCode) {
        <div class="alert-pending">
          ⏳ Upgrade request to <strong>{{ sub.requestedPlanCode | uppercase }}</strong> ({{ sub.requestedBillingCycle }}) is pending Platform Super Admin approval.
        </div>
      } @else if (sub.requestStatus === 'rejected') {
        <div class="alert-error">
          Your previous upgrade request was declined. You may submit a new request below.
        </div>
      }

      <!-- Current Plan + Usage -->
      <div class="card current-plan-card">
        <div class="current-header">
          <div>
            <span class="badge-plan">{{ sub.plan.name }} Plan · {{ sub.status | uppercase }}</span>
            <h2>{{ (sub.billingCycle === 'yearly' ? sub.plan.yearlyPrice : sub.plan.monthlyPrice) | storeCurrency:(sub.plan.currency || 'INR') }} / {{ sub.billingCycle === 'yearly' ? 'yr' : 'mo' }}</h2>
            <p class="renew-text">Current period ends {{ sub.currentPeriodEnd | date:'mediumDate' }}</p>
          </div>
        </div>

        @if (sub.usage; as u) {
          <div class="usage-grid">
            <div class="usage-box">
              <div class="usage-label">
                <span>Products</span>
                <strong>{{ u.productsCount }} / {{ sub.plan.maxProducts }}</strong>
              </div>
              <div class="bar-bg">
                <div class="bar-fill" [style.width.%]="pct(u.productsCount, sub.plan.maxProducts)"></div>
              </div>
            </div>

            <div class="usage-box">
              <div class="usage-label">
                <span>SKUs / Variants</span>
                <strong>{{ u.skusCount }} / {{ sub.plan.maxSkus }}</strong>
              </div>
              <div class="bar-bg">
                <div class="bar-fill" [style.width.%]="pct(u.skusCount, sub.plan.maxSkus)"></div>
              </div>
            </div>

            <div class="usage-box">
              <div class="usage-label">
                <span>Staff & Admin Users</span>
                <strong>{{ u.staffCount }} / {{ sub.plan.maxStaffUsers }}</strong>
              </div>
              <div class="bar-bg">
                <div class="bar-fill" [style.width.%]="pct(u.staffCount, sub.plan.maxStaffUsers)"></div>
              </div>
            </div>
          </div>
        }
      </div>
    }

    <!-- Available Plans -->
    <h3 class="section-title">Available Subscription Plans</h3>
    <div class="plans-grid">
      @for (plan of plans(); track plan.id) {
        <div class="card plan-card" [class.current]="subscription()?.plan?.code === plan.code">
          <div class="plan-top">
            <h3>{{ plan.name }}</h3>
            @if (subscription()?.plan?.code === plan.code) {
              <span class="current-pill">Current Plan</span>
            }
          </div>
          <div class="plan-price">
            <strong>{{ (billingCycle() === 'yearly' ? plan.yearlyPrice : plan.monthlyPrice) | storeCurrency:(plan.currency || 'INR') }}</strong>
            <span>/ {{ billingCycle() === 'yearly' ? 'year' : 'month' }}</span>
          </div>
          <p class="plan-desc">{{ plan.description }}</p>

          <ul class="plan-features">
            <li>✓ Up to <strong>{{ plan.maxProducts | number }}</strong> products</li>
            <li>✓ Up to <strong>{{ plan.maxSkus | number }}</strong> inventory SKUs</li>
            <li>✓ Up to <strong>{{ plan.maxStaffUsers }}</strong> staff accounts</li>
            <li>{{ plan.allowCsvExport ? '✓' : '✕' }} Inventory CSV Export</li>
            <li>{{ plan.allowBulkImport ? '✓' : '✕' }} Bulk CSV Stock Restock Import</li>
          </ul>

          <button
            type="button"
            class="btn w-full"
            [class.btn-primary]="subscription()?.plan?.code !== plan.code"
            [class.btn-secondary]="subscription()?.plan?.code === plan.code"
            [disabled]="isSwitching() || (subscription()?.plan?.code === plan.code && subscription()?.billingCycle === billingCycle()) || (subscription()?.requestStatus === 'pending' && subscription()?.requestedPlanCode === plan.code)"
            (click)="selectPlan(plan)"
          >
            {{
              subscription()?.plan?.code === plan.code && subscription()?.billingCycle === billingCycle()
                ? 'Active Plan'
                : subscription()?.requestStatus === 'pending' && subscription()?.requestedPlanCode === plan.code
                  ? 'Pending Super Admin Approval'
                  : (plan.monthlyPrice > 0 || plan.yearlyPrice > 0)
                    ? 'Request Upgrade to ' + plan.name
                    : 'Switch to ' + plan.name
            }}
          </button>
        </div>
      }
    </div>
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
    .cycle-toggle {
      display: inline-flex;
      background: #e2e8f0;
      padding: 0.25rem;
      border-radius: 0.5rem;
    }
    .cycle-btn {
      border: none;
      background: transparent;
      padding: 0.4rem 0.75rem;
      border-radius: 0.375rem;
      font-size: 0.8rem;
      font-weight: 600;
      cursor: pointer;
    }
    .cycle-btn.active { background: #ffffff; color: #0f172a; }
    .card {
      background: #ffffff;
      border: 1px solid #e2e8f0;
      border-radius: 0.875rem;
      padding: 1.5rem;
    }
    .current-plan-card { margin-bottom: 1.75rem; }
    .badge-plan {
      display: inline-block;
      background: #eff6ff;
      color: #1d4ed8;
      font-weight: 700;
      font-size: 0.75rem;
      padding: 0.25rem 0.65rem;
      border-radius: 9999px;
      margin-bottom: 0.5rem;
    }
    .current-header h2 { margin: 0; font-size: 1.75rem; color: #0f172a; }
    .renew-text { margin: 0.25rem 0 0; font-size: 0.8125rem; color: #64748b; }
    .usage-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(min(210px, 100%), 1fr));
      gap: 1.25rem;
      margin-top: 1.25rem;
      padding-top: 1.25rem;
      border-top: 1px solid #f1f5f9;
    }
    .usage-label {
      display: flex;
      justify-content: space-between;
      font-size: 0.8125rem;
      margin-bottom: 0.4rem;
      color: #334155;
    }
    .bar-bg {
      height: 8px;
      background: #e2e8f0;
      border-radius: 9999px;
      overflow: hidden;
    }
    .bar-fill {
      height: 100%;
      background: #2563eb;
      border-radius: 9999px;
    }
    .section-title { margin: 0 0 1rem; font-size: 1.125rem; color: #0f172a; }
    .plans-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(min(250px, 100%), 1fr));
      gap: 1.25rem;
    }
    .plan-card.current { border: 2px solid #2563eb; }
    .plan-top { display: flex; justify-content: space-between; align-items: center; }
    .plan-top h3 { margin: 0; font-size: 1.125rem; }
    .current-pill {
      background: #dbeafe;
      color: #1d4ed8;
      font-size: 0.7rem;
      font-weight: 700;
      padding: 0.2rem 0.5rem;
      border-radius: 9999px;
    }
    .plan-price { margin: 0.75rem 0 0.5rem; }
    .plan-price strong { font-size: 1.75rem; color: #0f172a; }
    .plan-price span { color: #64748b; font-size: 0.875rem; }
    .plan-desc { color: #64748b; font-size: 0.8125rem; min-height: 2.5rem; }
    .plan-features {
      list-style: none;
      padding: 0;
      margin: 1rem 0 1.25rem;
      display: flex;
      flex-direction: column;
      gap: 0.45rem;
      font-size: 0.85rem;
      color: #334155;
    }
    .w-full { width: 100%; }
    .alert-success {
      background: #dcfce7; color: #166534;
      padding: 0.75rem 1rem; border-radius: 0.5rem; margin-bottom: 1rem;
    }
    .alert-error {
      background: #fef2f2; color: #b91c1c;
      padding: 0.75rem 1rem; border-radius: 0.5rem; margin-bottom: 1rem;
    }
    .alert-pending {
      background: #fef3c7; color: #92400e;
      border: 1px solid #fde68a;
      padding: 0.75rem 1rem; border-radius: 0.5rem; margin-bottom: 1rem;
      font-size: 0.875rem;
    }
  `],
})
export class StoreAdminBillingComponent implements OnInit {
  private readonly route = inject(ActivatedRoute);
  private readonly commerceService = inject(CommerceAdminService);

  storeSlug = '';
  readonly plans = signal<SubscriptionPlan[]>([]);
  readonly subscription = signal<TenantSubscription | null>(null);
  readonly billingCycle = signal<'monthly' | 'yearly'>('monthly');
  readonly isSwitching = signal(false);
  readonly feedbackMessage = signal<string | null>(null);
  readonly errorMessage = signal<string | null>(null);

  ngOnInit(): void {
    this.storeSlug = this.route.parent?.snapshot.paramMap.get('storeSlug') || '';
    this.loadData();
  }

  loadData(): void {
    this.commerceService.listSubscriptionPlans().subscribe({
      next: (list) => this.plans.set(list),
    });
    if (this.storeSlug) {
      this.commerceService.getStoreSubscription(this.storeSlug).subscribe({
        next: (sub) => {
          this.subscription.set(sub);
          this.billingCycle.set(sub.billingCycle);
        },
      });
    }
  }

  pct(used: number, max: number): number {
    if (!max || max <= 0) return 0;
    return Math.min(100, Math.round((used / max) * 100));
  }

  selectPlan(plan: SubscriptionPlan): void {
    this.isSwitching.set(true);
    this.feedbackMessage.set(null);
    this.errorMessage.set(null);

    if (plan.monthlyPrice > 0 || plan.yearlyPrice > 0) {
      this.commerceService
        .requestStorePlanUpgrade(this.storeSlug, plan.code, this.billingCycle())
        .subscribe({
          next: (updated) => {
            this.subscription.set(updated);
            this.isSwitching.set(false);
            this.feedbackMessage.set(
              `⏳ Upgrade request for ${plan.name} (${this.billingCycle()}) sent for Platform Super Admin approval.`
            );
          },
          error: (err) => {
            this.isSwitching.set(false);
            this.errorMessage.set(err?.error?.detail || 'Failed to submit upgrade request.');
          },
        });
      return;
    }

    this.commerceService
      .changeStorePlan(this.storeSlug, plan.code, this.billingCycle())
      .subscribe({
        next: (updated) => {
          this.subscription.set(updated);
          this.isSwitching.set(false);
          this.feedbackMessage.set(`✓ Store plan updated to ${updated.plan.name} (${updated.billingCycle}).`);
        },
        error: (err) => {
          this.isSwitching.set(false);
          this.errorMessage.set(err?.error?.detail || 'Failed to update plan.');
        },
      });
  }
}
