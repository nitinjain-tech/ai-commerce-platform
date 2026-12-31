import { Component, inject, OnInit, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { HttpClient } from '@angular/common/http';
import { FormBuilder, FormGroup, FormsModule, ReactiveFormsModule, Validators } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { Tenant } from '../../core/models/tenant.models';
import { CommerceAdminService } from '../../core/services/commerce-admin.service';
import {
  PlatformSubscriptionOverview,
  PlatformTenantSubscriptionSummary,
  SubscriptionPlan,
} from '../../core/models/commerce.models';
import { PageHeaderComponent } from '../../shared/components/page-header/page-header.component';
import { LoadingSpinnerComponent } from '../../shared/components/loading-spinner/loading-spinner.component';
import { EmptyStateComponent } from '../../shared/components/empty-state/empty-state.component';
import {
  SUPPORTED_CURRENCIES,
  StoreCurrencyPipe,
  resolveCurrencySymbol,
} from '../../shared/pipes/store-currency.pipe';

type ModalMode = 'none' | 'create-tenant' | 'invite-admin';

@Component({
  selector: 'app-platform-admin-dashboard',
  standalone: true,
  imports: [
    CommonModule,
    FormsModule,
    ReactiveFormsModule,
    RouterLink,
    PageHeaderComponent,
    LoadingSpinnerComponent,
    EmptyStateComponent,
    StoreCurrencyPipe,
  ],
  template: `
    <app-page-header
      title="Partner Stores & Plans"
      subtitle="Central management across all independent storefronts"
    >
      <div actions>
        <button class="btn btn-primary" (click)="openModal('create-tenant')">
          + Create New Store
        </button>
      </div>
    </app-page-header>

    @if (successMessage()) {
      <div class="global-alert alert-success">
        ✓ {{ successMessage() }}
      </div>
    }

    @if (subOverview(); as ov) {
      <div class="saas-kpi-grid">
        <div class="card saas-kpi">
          <span class="kpi-lbl">Monthly Recurring Revenue (MRR)</span>
          <strong class="kpi-val">{{ ov.mrr | storeCurrency:(ov.currency || 'INR') }}</strong>
        </div>
        <div class="card saas-kpi">
          <span class="kpi-lbl">Active Subscriptions</span>
          <strong class="kpi-val">{{ ov.activeCount }}</strong>
        </div>
        <div class="card saas-kpi">
          <span class="kpi-lbl">Paid Stores</span>
          <strong class="kpi-val">{{ ov.paidCount }}</strong>
        </div>
      </div>
      <div class="card pricing-config-card">
        <div class="pricing-config-header">
          <div>
            <h3>Plan Currency &amp; Pricing</h3>
            <p class="pricing-sub">Super Admin only — updates apply immediately to Store Billing and public plan listings.</p>
          </div>
          <div class="currency-bar">
            <label class="currency-lbl" for="platformPlanCurrency">Currency</label>
            <select
              id="platformPlanCurrency"
              class="plan-select currency-select"
              [ngModel]="selectedPlanCurrency()"
              (ngModelChange)="selectedPlanCurrency.set($event)"
            >
              @for (c of currencyOptions; track c.code) {
                <option [value]="c.code">{{ c.label }}</option>
              }
            </select>
            <button
              type="button"
              class="btn btn-primary btn-xs"
              [disabled]="isSavingCurrency()"
              (click)="applyPlanCurrency()"
            >
              {{ isSavingCurrency() ? 'Applying...' : 'Apply Currency' }}
            </button>
          </div>
        </div>

        @if (pricingError()) {
          <div class="alert alert-error pricing-alert">{{ pricingError() }}</div>
        }

        @if (plans().length > 0) {
          <div class="pricing-table-wrap">
            <table class="pricing-table">
              <thead>
                <tr>
                  <th>Plan</th>
                  <th>Limits</th>
                  <th>Monthly Price</th>
                  <th>Yearly Price</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                @for (p of plans(); track p.code) {
                  <tr>
                    <td>
                      <div class="font-semibold">{{ p.name }}</div>
                      <code class="slug-badge">{{ p.code }}</code>
                    </td>
                    <td class="text-muted limits-cell">
                      {{ p.maxProducts | number }} products · {{ p.maxSkus | number }} SKUs · {{ p.maxStaffUsers }} staff
                    </td>
                    <td>
                      <div class="price-input-wrap">
                        <span class="price-prefix">{{ currencySymbol(p.currency) }}</span>
                        <input
                          type="number"
                          min="0"
                          step="0.01"
                          class="form-control price-input"
                          [(ngModel)]="planDrafts[p.code].monthlyPrice"
                          [attr.aria-label]="p.name + ' monthly price'"
                        />
                      </div>
                    </td>
                    <td>
                      <div class="price-input-wrap">
                        <span class="price-prefix">{{ currencySymbol(p.currency) }}</span>
                        <input
                          type="number"
                          min="0"
                          step="0.01"
                          class="form-control price-input"
                          [(ngModel)]="planDrafts[p.code].yearlyPrice"
                          [attr.aria-label]="p.name + ' yearly price'"
                        />
                      </div>
                    </td>
                    <td>
                      <button
                        type="button"
                        class="btn btn-secondary btn-xs"
                        [disabled]="savingPlanCode() === p.code"
                        (click)="savePlanPricing(p)"
                      >
                        {{ savingPlanCode() === p.code ? 'Saving...' : 'Save Price' }}
                      </button>
                    </td>
                  </tr>
                }
              </tbody>
            </table>
          </div>
        }
      </div>
    }

    @if (isLoading) {
      <app-loading-spinner message="Loading registered stores..."></app-loading-spinner>
    } @else if (tenants.length === 0) {
      <app-empty-state
        icon="🏪"
        title="No stores registered"
        description="Click 'Provision New Store' to create your first commerce tenant."
      ></app-empty-state>
    } @else {
      <div class="card table-card">
        <table class="tenants-table">
          <thead>
            <tr>
              <th>Store Name</th>
              <th>Store Handle</th>
              <th>Custom Domain</th>
              <th>Plan Tier</th>
              <th>Dropshipping</th>
              <th>Storefront</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            @for (t of tenants; track t.id) {
              <tr>
                <td class="font-semibold">{{ t.name }}</td>
                <td><code class="slug-badge">{{ t.slug }}</code></td>
                <td class="text-muted">{{ t.domain || '—' }}</td>
                <td>
                  @if (getSubForTenant(t.id); as sub) {
                    <div class="plan-controls">
                      <select
                        [ngModel]="sub.planCode"
                        (ngModelChange)="onPlanChange(t, $event)"
                        class="plan-select"
                      >
                        @for (p of plans(); track p.code) {
                          <option [value]="p.code">{{ p.name }} ({{ p.monthlyPrice | storeCurrency:(p.currency || 'INR') }})</option>
                        }
                        @if (plans().length === 0) {
                          <option [value]="sub.planCode">{{ sub.planName }} ({{ sub.monthlyPrice | storeCurrency:(sub.currency || 'INR') }})</option>
                        }
                      </select>
                      <select
                        [ngModel]="sub.status"
                        (ngModelChange)="onStatusChange(t, $event)"
                        class="plan-select"
                      >
                        <option value="active">Active</option>
                        <option value="trialing">Trialing</option>
                        <option value="past_due">Past Due</option>
                        <option value="cancelled">Cancelled</option>
                      </select>
                    </div>
                    @if (sub.requestStatus === 'pending' && sub.requestedPlanCode) {
                      <div class="pending-req-row">
                        <span class="pending-pill">⏳ Req: {{ sub.requestedPlanCode }}</span>
                        <button type="button" class="btn-approve" (click)="approveUpgrade(t)">✓ Approve</button>
                        <button type="button" class="btn-reject" (click)="rejectUpgrade(t)">✕</button>
                      </div>
                    }
                  } @else {
                    <span class="badge badge-primary">Starter</span>
                  }
                </td>
                <td>
                  <button
                    type="button"
                    role="switch"
                    [attr.aria-checked]="isDropshippingEnabled(t)"
                    [disabled]="togglingTenantId() === t.id"
                    class="dropship-toggle"
                    [class.enabled]="isDropshippingEnabled(t)"
                    (click)="onToggleDropshipping(t)"
                    title="Enable or disable dropshipping features regardless of subscription plan"
                  >
                    <span class="toggle-knob"></span>
                    <span class="toggle-text">
                      {{ isDropshippingEnabled(t) ? 'ON' : 'OFF' }}
                    </span>
                  </button>
                </td>
                <td>
                  <div class="storefront-links">
                    <a
                      href="/?store={{ t.slug }}"
                      target="_blank"
                      class="btn btn-secondary btn-xs"
                      title="View public storefront"
                    >
                      🌐 View Storefront
                    </a>
                    <code class="url-hint">/?store={{ t.slug }}</code>
                  </div>
                </td>
                <td>
                  <div class="action-group">
                    <a [routerLink]="['/admin', t.slug]" class="btn btn-secondary btn-xs">
                      ⚙️ Admin
                    </a>
                    <button
                      type="button"
                      class="btn btn-primary btn-xs"
                      (click)="openInviteModal(t)"
                      title="Invite or create a store admin user"
                    >
                      👤 Invite Admin
                    </button>
                  </div>
                </td>
              </tr>
            }
          </tbody>
        </table>
      </div>
    }

    <!-- How-to Guide -->
    <div class="card info-card">
      <h3>🚀 New Store Onboarding Guide</h3>
      <div class="steps-grid">
        <div class="step-card">
          <div class="step-num">1</div>
          <div>
            <strong>Create Store</strong>
            <p>Click "+ Create New Store" to launch a brand with a unique handle (e.g. <code>my-brand</code>).</p>
          </div>
        </div>
        <div class="step-card">
          <div class="step-num">2</div>
          <div>
            <strong>Invite Store Owner</strong>
            <p>Click "👤 Invite Admin" on the store row to create their owner account and grant management access.</p>
          </div>
        </div>
        <div class="step-card">
          <div class="step-num">3</div>
          <div>
            <strong>Owner Adds Products</strong>
            <p>Store owner signs in at <code>/login</code> to open their store studio and add products.</p>
          </div>
        </div>
        <div class="step-card">
          <div class="step-num">4</div>
          <div>
            <strong>Shoppers Visit Storefront</strong>
            <p>Customers browse and order online at <code>/?store=&lt;handle&gt;</code> or on the custom domain.</p>
          </div>
        </div>
      </div>
    </div>

    <!-- Modal: Create New Store -->
    @if (modalMode() === 'create-tenant') {
      <div class="modal-backdrop" (click)="closeModal()">
        <div class="modal-card card" (click)="$event.stopPropagation()">
          <div class="modal-header">
            <h3>Create New Storefront</h3>
            <button class="close-btn" (click)="closeModal()">✕</button>
          </div>
          <p class="modal-sub">Creates a dedicated storefront with completely private catalog, order, and customer data.</p>

          @if (modalError()) {
            <div class="alert alert-error">{{ modalError() }}</div>
          }

          <form [formGroup]="createForm" (ngSubmit)="onCreateTenant()">
            <div class="form-group">
              <label class="form-label">Store Name *</label>
              <input type="text" class="form-control" formControlName="name"
                placeholder="Green Leaf Organics" (input)="onTenantNameChange()" />
            </div>

            <div class="form-group">
              <label class="form-label">URL Slug * <span class="hint">(lowercase, hyphens only)</span></label>
              <div class="slug-preview">
                <span class="slug-prefix">/?store=</span>
                <input type="text" class="form-control slug-control" formControlName="slug"
                  placeholder="green-leaf" />
              </div>
            </div>

            <div class="form-group">
              <label class="form-label">Store Currency *</label>
              <select class="form-control" formControlName="currency">
                @for (c of currencyOptions; track c.code) {
                  <option [value]="c.code">{{ c.label }}</option>
                }
              </select>
            </div>

            <div class="form-group">
              <label class="form-label">Custom Domain <span class="hint">(optional)</span></label>
              <input type="text" class="form-control" formControlName="domain"
                placeholder="greenleaf.example.com" />
            </div>

            <div class="modal-actions">
              <button type="button" class="btn btn-secondary" (click)="closeModal()">Cancel</button>
              <button type="submit" class="btn btn-primary" [disabled]="createForm.invalid || isSubmitting">
                {{ isSubmitting ? 'Creating...' : 'Create Tenant' }}
              </button>
            </div>
          </form>
        </div>
      </div>
    }

    <!-- Modal: Invite Store Admin -->
    @if (modalMode() === 'invite-admin') {
      <div class="modal-backdrop" (click)="closeModal()">
        <div class="modal-card card" (click)="$event.stopPropagation()">
          <div class="modal-header">
            <h3>Invite User to <code>{{ inviteTargetTenant?.slug }}</code></h3>
            <button class="close-btn" (click)="closeModal()">✕</button>
          </div>
          <p class="modal-sub">
            Create a user account and assign them a role on <strong>{{ inviteTargetTenant?.name }}</strong>.
            If the email already exists, their role membership is updated.
          </p>

          @if (modalError()) {
            <div class="alert alert-error">{{ modalError() }}</div>
          }

          <form [formGroup]="inviteForm" (ngSubmit)="onInviteAdmin()">
            <div class="form-group">
              <label class="form-label">Full Name *</label>
              <input type="text" class="form-control" formControlName="displayName"
                placeholder="Jane Smith" />
            </div>

            <div class="form-group">
              <label class="form-label">Email Address *</label>
              <input type="email" class="form-control" formControlName="email"
                placeholder="jane@greenleaf.example.com" />
            </div>

            <div class="form-group">
              <label class="form-label">Temporary Password *</label>
              <input type="text" class="form-control" formControlName="password"
                placeholder="Min 8 characters" />
              <span class="field-hint">Share this with the store owner securely.</span>
            </div>

            <div class="form-group">
              <label class="form-label">Role *</label>
              <select class="form-control" formControlName="role">
                <option value="store_admin">store_admin — Full catalog & settings control</option>
                <option value="store_staff">store_staff — Can manage products, not settings</option>
                <option value="customer">customer — Shopper account only</option>
              </select>
            </div>

            <div class="modal-actions">
              <button type="button" class="btn btn-secondary" (click)="closeModal()">Cancel</button>
              <button type="submit" class="btn btn-primary" [disabled]="inviteForm.invalid || isSubmitting">
                {{ isSubmitting ? 'Saving...' : 'Create & Assign Role' }}
              </button>
            </div>
          </form>
        </div>
      </div>
    }
  `,
  styles: [`
    .global-alert {
      padding: 0.875rem 1.25rem;
      border-radius: 0.5rem;
      font-size: 0.875rem;
      font-weight: 500;
      margin-bottom: 1.5rem;
    }
    .alert-success {
      background: #f0fdf4;
      border: 1px solid #bbf7d0;
      color: #15803d;
    }
    .alert-error {
      background: #fef2f2;
      border: 1px solid #fecaca;
      color: #b91c1c;
      padding: 0.75rem 1rem;
      border-radius: 0.375rem;
      font-size: 0.875rem;
      margin-bottom: 1rem;
    }

    .table-card {
      padding: 0;
      overflow-x: auto;
      -webkit-overflow-scrolling: touch;
    }
    .tenants-table {
      width: 100%;
      min-width: 720px;
      border-collapse: collapse;
      text-align: left;
      font-size: 0.875rem;
    }
    .tenants-table th {
      background: var(--bg-main);
      padding: 0.875rem 1.25rem;
      font-weight: 600;
      color: var(--text-muted);
      border-bottom: 1px solid var(--border);
    }
    .tenants-table td {
      padding: 0.875rem 1.25rem;
      border-bottom: 1px solid var(--border);
      vertical-align: middle;
    }
    .font-semibold { font-weight: 600; }
    .text-muted { color: var(--text-muted); }
    .slug-badge {
      background: #f1f5f9;
      padding: 0.2rem 0.4rem;
      border-radius: 4px;
      font-size: 0.8125rem;
    }
    .storefront-links {
      display: flex;
      flex-direction: column;
      gap: 0.25rem;
    }
    .url-hint {
      font-size: 0.7rem;
      color: #94a3b8;
      background: #f8fafc;
      padding: 0.1rem 0.3rem;
      border-radius: 3px;
    }
    .action-group {
      display: flex;
      gap: 0.5rem;
    }
    .btn-xs {
      padding: 0.3rem 0.6rem;
      font-size: 0.75rem;
    }

    .info-card {
      padding: 1.5rem;
      margin-top: 2rem;
      border-left: 4px solid var(--primary);
    }
    .info-card h3 {
      font-size: 1.125rem;
      font-weight: 700;
      margin-bottom: 1.25rem;
    }
    .steps-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
      gap: 1rem;
    }
    .step-card {
      display: flex;
      gap: 0.75rem;
      align-items: flex-start;
      background: #f8fafc;
      border: 1px solid #e2e8f0;
      border-radius: 0.5rem;
      padding: 1rem;
      font-size: 0.8125rem;
    }
    .step-num {
      background: var(--primary);
      color: white;
      width: 24px;
      height: 24px;
      border-radius: 50%;
      display: flex;
      align-items: center;
      justify-content: center;
      font-weight: 700;
      font-size: 0.75rem;
      flex-shrink: 0;
    }
    .step-card strong { display: block; margin-bottom: 0.25rem; color: #0f172a; }
    .step-card p { color: #64748b; margin: 0; line-height: 1.4; }
    .step-card code { background: #e2e8f0; padding: 0.1rem 0.25rem; border-radius: 3px; font-size: 0.75rem; }

    /* Modal */
    .modal-backdrop {
      position: fixed;
      inset: 0;
      background: rgba(15, 23, 42, 0.5);
      backdrop-filter: blur(4px);
      display: flex;
      align-items: center;
      justify-content: center;
      z-index: 100;
      padding: 1rem;
    }
    .modal-card {
      max-width: 500px;
      width: 100%;
      padding: 1.75rem 2rem;
      max-height: 90vh;
      overflow-y: auto;
    }
    .modal-header {
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin-bottom: 0.25rem;
    }
    .modal-header h3 {
      font-size: 1.125rem;
      font-weight: 700;
      color: #0f172a;
    }
    .close-btn {
      background: none;
      border: none;
      font-size: 1rem;
      color: #94a3b8;
      cursor: pointer;
    }
    .modal-sub {
      font-size: 0.875rem;
      color: var(--text-muted);
      margin: 0.25rem 0 1.5rem;
    }
    .modal-actions {
      display: flex;
      justify-content: flex-end;
      gap: 0.75rem;
      margin-top: 1.5rem;
    }
    .form-group { margin-bottom: 1.25rem; }
    .form-label {
      display: block;
      font-size: 0.8125rem;
      font-weight: 600;
      color: #334155;
      margin-bottom: 0.35rem;
    }
    .hint {
      font-weight: 400;
      color: #94a3b8;
      font-size: 0.75rem;
    }
    .field-hint {
      display: block;
      font-size: 0.75rem;
      color: #94a3b8;
      margin-top: 0.25rem;
    }
    .slug-preview {
      display: flex;
      align-items: center;
    }
    .slug-prefix {
      background: #f1f5f9;
      border: 1px solid #cbd5e1;
      border-right: none;
      padding: 0.5rem 0.6rem;
      font-size: 0.8125rem;
      color: #64748b;
      border-radius: 0.375rem 0 0 0.375rem;
    }
    .slug-control { border-radius: 0 0.375rem 0.375rem 0; }
    .saas-kpi-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(min(200px, 100%), 1fr));
      gap: 1rem;
      margin-bottom: 1.25rem;
    }
    .pricing-config-card {
      padding: 1.25rem 1.5rem;
      margin-bottom: 1.25rem;
    }
    .pricing-config-header {
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 1rem;
      margin-bottom: 1rem;
    }
    .pricing-config-header h3 {
      margin: 0;
      font-size: 1rem;
      font-weight: 700;
      color: #0f172a;
    }
    .pricing-sub {
      margin: 0.2rem 0 0;
      font-size: 0.8rem;
      color: var(--text-muted);
    }
    .currency-bar {
      display: flex;
      align-items: center;
      flex-wrap: wrap;
      gap: 0.5rem;
    }
    .currency-lbl {
      font-size: 0.78rem;
      font-weight: 600;
      color: #334155;
    }
    .currency-select {
      min-width: 190px;
      padding: 0.35rem 0.55rem;
      font-size: 0.8rem;
    }
    .pricing-alert {
      margin-bottom: 0.875rem;
    }
    .pricing-table-wrap {
      overflow-x: auto;
      -webkit-overflow-scrolling: touch;
    }
    .pricing-table {
      width: 100%;
      min-width: 680px;
      border-collapse: collapse;
      text-align: left;
      font-size: 0.84rem;
    }
    .pricing-table th {
      padding: 0.65rem 0.75rem;
      font-size: 0.75rem;
      font-weight: 600;
      color: var(--text-muted);
      border-bottom: 1px solid var(--border);
      background: var(--bg-main);
    }
    .pricing-table td {
      padding: 0.65rem 0.75rem;
      border-bottom: 1px solid var(--border);
      vertical-align: middle;
    }
    .pricing-table tr:last-child td {
      border-bottom: none;
    }
    .limits-cell {
      font-size: 0.78rem;
    }
    .price-input-wrap {
      display: inline-flex;
      align-items: center;
      border: 1px solid #cbd5e1;
      border-radius: 0.375rem;
      overflow: hidden;
      background: #ffffff;
    }
    .price-prefix {
      padding: 0.35rem 0.55rem;
      font-size: 0.8rem;
      font-weight: 600;
      color: #475569;
      background: #f8fafc;
      border-right: 1px solid #cbd5e1;
    }
    .price-input {
      width: 112px;
      border: none;
      padding: 0.35rem 0.55rem;
      font-size: 0.84rem;
      border-radius: 0;
    }
    @media (max-width: 640px) {
      .modal-card {
        padding: 1.25rem;
      }
      .modal-actions {
        flex-wrap: wrap;
      }
      .steps-grid {
        grid-template-columns: 1fr;
      }
    }
    .saas-kpi {
      padding: 1rem 1.25rem;
      display: flex;
      flex-direction: column;
      gap: 0.25rem;
    }
    .kpi-lbl {
      font-size: 0.75rem;
      font-weight: 600;
      color: #64748b;
      text-transform: uppercase;
    }
    .kpi-val {
      font-size: 1.5rem;
      color: #0f172a;
    }
    .plan-controls {
      display: flex;
      gap: 0.35rem;
      flex-wrap: wrap;
    }
    .plan-select {
      padding: 0.25rem 0.45rem;
      border: 1px solid #cbd5e1;
      border-radius: 0.375rem;
      font-size: 0.75rem;
      background: #ffffff;
    }
    .pending-req-row {
      display: flex;
      align-items: center;
      gap: 0.3rem;
      margin-top: 0.35rem;
    }
    .pending-pill {
      background: #fef3c7;
      color: #92400e;
      font-size: 0.7rem;
      font-weight: 700;
      padding: 0.15rem 0.4rem;
      border-radius: 0.25rem;
    }
    .btn-approve, .btn-reject {
      border: none;
      border-radius: 0.25rem;
      font-size: 0.7rem;
      font-weight: 700;
      padding: 0.15rem 0.45rem;
      cursor: pointer;
    }
    .btn-approve { background: #16a34a; color: #fff; }
    .btn-reject { background: #dc2626; color: #fff; }
    .dropship-toggle {
      display: inline-flex;
      align-items: center;
      gap: 0.4rem;
      padding: 0.2rem 0.55rem 0.2rem 0.25rem;
      border-radius: 9999px;
      border: 1px solid #cbd5e1;
      background: #f1f5f9;
      color: #475569;
      font-size: 0.72rem;
      font-weight: 700;
      cursor: pointer;
      transition: all 0.15s ease;
    }
    .dropship-toggle.enabled {
      background: #ecfdf5;
      border-color: #16a34a;
      color: #15803d;
    }
    .dropship-toggle:disabled {
      opacity: 0.6;
      cursor: wait;
    }
    .toggle-knob {
      width: 14px;
      height: 14px;
      border-radius: 50%;
      background: #94a3b8;
      transition: background 0.15s ease;
    }
    .dropship-toggle.enabled .toggle-knob {
      background: #16a34a;
    }
  `]
})
export class PlatformAdminDashboardComponent implements OnInit {
  private readonly http = inject(HttpClient);
  private readonly fb = inject(FormBuilder);
  private readonly commerceService = inject(CommerceAdminService);

  tenants: Tenant[] = [];
  isLoading = true;
  isSubmitting = false;
  inviteTargetTenant: Tenant | null = null;

  readonly subOverview = signal<PlatformSubscriptionOverview | null>(null);
  readonly plans = signal<SubscriptionPlan[]>([]);
  readonly selectedPlanCurrency = signal<string>('INR');
  readonly isSavingCurrency = signal<boolean>(false);
  readonly savingPlanCode = signal<string | null>(null);
  readonly pricingError = signal<string>('');
  planDrafts: Record<string, { monthlyPrice: number; yearlyPrice: number }> = {};
  readonly modalMode = signal<ModalMode>('none');
  readonly successMessage = signal<string>('');
  readonly modalError = signal<string>('');
  readonly togglingTenantId = signal<string | null>(null);

  readonly currencyOptions = SUPPORTED_CURRENCIES;

  createForm: FormGroup = this.fb.group({
    name: ['', [Validators.required, Validators.minLength(2)]],
    slug: ['', [Validators.required, Validators.pattern(/^[a-z0-9-]+$/)]],
    currency: ['INR', [Validators.required]],
    domain: [''],
  });

  inviteForm: FormGroup = this.fb.group({
    displayName: ['', [Validators.required, Validators.minLength(2)]],
    email: ['', [Validators.required, Validators.email]],
    password: ['', [Validators.required, Validators.minLength(8)]],
    role: ['store_admin', Validators.required],
  });

  ngOnInit(): void {
    this.loadTenants();
    this.loadPlans();
    this.loadSubscriptions();
  }

  loadPlans(): void {
    this.commerceService.listPlatformPlans().subscribe({
      next: (list) => {
        this.plans.set(list);
        if (list.length > 0) {
          this.selectedPlanCurrency.set(list[0].currency || 'INR');
        }
        const drafts: Record<string, { monthlyPrice: number; yearlyPrice: number }> = {};
        for (const p of list) {
          drafts[p.code] = {
            monthlyPrice: Number(p.monthlyPrice),
            yearlyPrice: Number(p.yearlyPrice),
          };
        }
        this.planDrafts = drafts;
      },
    });
  }

  currencySymbol(code?: string | null): string {
    return resolveCurrencySymbol(code || 'INR');
  }

  applyPlanCurrency(): void {
    this.isSavingCurrency.set(true);
    this.pricingError.set('');
    this.commerceService.updatePlatformPlanCurrency(this.selectedPlanCurrency()).subscribe({
      next: (updated) => {
        this.isSavingCurrency.set(false);
        this.plans.set(updated);
        this.loadSubscriptions();
        this.successMessage.set(
          `Updated platform subscription currency to ${this.selectedPlanCurrency()}.`
        );
        setTimeout(() => this.successMessage.set(''), 5000);
      },
      error: (err) => {
        this.isSavingCurrency.set(false);
        this.pricingError.set(err?.error?.detail || 'Failed to update plan currency.');
      },
    });
  }

  savePlanPricing(plan: SubscriptionPlan): void {
    const draft = this.planDrafts[plan.code];
    if (!draft) return;
    if (
      draft.monthlyPrice == null ||
      draft.yearlyPrice == null ||
      Number(draft.monthlyPrice) < 0 ||
      Number(draft.yearlyPrice) < 0 ||
      !Number.isFinite(Number(draft.monthlyPrice)) ||
      !Number.isFinite(Number(draft.yearlyPrice))
    ) {
      this.pricingError.set('Monthly and yearly prices must be non-negative numbers.');
      return;
    }

    this.savingPlanCode.set(plan.code);
    this.pricingError.set('');
    this.commerceService
      .updatePlatformPlan(plan.code, {
        monthlyPrice: Number(draft.monthlyPrice),
        yearlyPrice: Number(draft.yearlyPrice),
      })
      .subscribe({
        next: (updated) => {
          this.savingPlanCode.set(null);
          this.loadPlans();
          this.loadSubscriptions();
          this.successMessage.set(
            `Updated ${updated.name} pricing to ${this.currencySymbol(updated.currency)}${updated.monthlyPrice}/mo (${this.currencySymbol(updated.currency)}${updated.yearlyPrice}/yr).`
          );
          setTimeout(() => this.successMessage.set(''), 5000);
        },
        error: (err) => {
          this.savingPlanCode.set(null);
          this.pricingError.set(err?.error?.detail || `Failed to update ${plan.name} pricing.`);
        },
      });
  }

  loadTenants(): void {
    this.isLoading = true;
    this.http.get<Tenant[]>('/api/v1/tenants').subscribe({
      next: (data) => { this.tenants = data; this.isLoading = false; },
      error: () => { this.isLoading = false; }
    });
  }

  loadSubscriptions(): void {
    this.commerceService.getPlatformSubscriptions().subscribe({
      next: (ov) => this.subOverview.set(ov),
    });
  }

  getSubForTenant(tenantId: string): PlatformTenantSubscriptionSummary | undefined {
    return this.subOverview()?.subscriptions.find((s) => s.tenantId === tenantId);
  }

  isDropshippingEnabled(t: Tenant): boolean {
    return Boolean(t.dropshippingEnabled ?? t.dropshipping_enabled ?? false);
  }

  onToggleDropshipping(tenant: Tenant): void {
    const nextState = !this.isDropshippingEnabled(tenant);
    this.togglingTenantId.set(tenant.id);
    this.commerceService
      .updatePlatformTenant(tenant.id, { dropshippingEnabled: nextState })
      .subscribe({
        next: (updated) => {
          tenant.dropshippingEnabled = updated.dropshippingEnabled ?? nextState;
          tenant.dropshipping_enabled = updated.dropshipping_enabled ?? nextState;
          this.togglingTenantId.set(null);
          this.successMessage.set(
            `Dropshipping ${nextState ? 'ENABLED' : 'DISABLED'} for '${tenant.name}'.`
          );
          setTimeout(() => this.successMessage.set(''), 5000);
        },
        error: () => {
          this.togglingTenantId.set(null);
        },
      });
  }

  onPlanChange(tenant: Tenant, planCode: string): void {
    this.commerceService.platformUpdateSubscription(tenant.id, { planCode }).subscribe({
      next: () => {
        this.loadSubscriptions();
        this.successMessage.set(`Updated '${tenant.name}' subscription plan to ${planCode}.`);
        setTimeout(() => this.successMessage.set(''), 5000);
      },
    });
  }

  onStatusChange(tenant: Tenant, status: string): void {
    this.commerceService.platformUpdateSubscription(tenant.id, { status }).subscribe({
      next: () => {
        this.loadSubscriptions();
        this.successMessage.set(`Updated '${tenant.name}' subscription status to ${status}.`);
        setTimeout(() => this.successMessage.set(''), 5000);
      },
    });
  }

  approveUpgrade(tenant: Tenant): void {
    this.commerceService.approveUpgradeRequest(tenant.id).subscribe({
      next: (updated) => {
        this.loadSubscriptions();
        this.successMessage.set(
          `✓ Approved upgrade for '${tenant.name}' — now active on ${updated.plan.name}.`
        );
        setTimeout(() => this.successMessage.set(''), 6000);
      },
    });
  }

  rejectUpgrade(tenant: Tenant): void {
    this.commerceService.rejectUpgradeRequest(tenant.id).subscribe({
      next: () => {
        this.loadSubscriptions();
        this.successMessage.set(`Declined upgrade request for '${tenant.name}'.`);
        setTimeout(() => this.successMessage.set(''), 5000);
      },
    });
  }

  openModal(mode: ModalMode): void {
    this.modalMode.set(mode);
    this.modalError.set('');
    this.successMessage.set('');
    this.createForm.reset({ currency: 'INR' });
  }

  openInviteModal(tenant: Tenant): void {
    this.inviteTargetTenant = tenant;
    this.inviteForm.reset({ role: 'store_admin' });
    this.modalError.set('');
    this.successMessage.set('');
    this.modalMode.set('invite-admin');
  }

  closeModal(): void {
    this.modalMode.set('none');
    this.inviteTargetTenant = null;
  }

  onTenantNameChange(): void {
    const name = this.createForm.get('name')?.value || '';
    const slug = name.toLowerCase().trim().replace(/[^a-z0-9\s-]/g, '').replace(/\s+/g, '-');
    this.createForm.patchValue({ slug });
  }

  onCreateTenant(): void {
    if (this.createForm.invalid) return;
    this.isSubmitting = true;
    this.modalError.set('');

    const val = { ...this.createForm.value };
    if (!val.domain) delete val.domain;

    this.http.post<Tenant>('/api/v1/tenants', val).subscribe({
      next: (created) => {
        this.tenants.push(created);
        this.loadSubscriptions();
        this.closeModal();
        this.isSubmitting = false;
        this.successMessage.set(`Store '${created.name}' provisioned! Now click '👤 Invite Admin' to set up the store owner.`);
        setTimeout(() => this.successMessage.set(''), 8000);
      },
      error: (err) => {
        this.modalError.set(err?.error?.detail || 'Failed to create tenant.');
        this.isSubmitting = false;
      }
    });
  }

  onInviteAdmin(): void {
    if (this.inviteForm.invalid || !this.inviteTargetTenant) return;
    this.isSubmitting = true;
    this.modalError.set('');

    const payload = {
      ...this.inviteForm.value,
      storeSlug: this.inviteTargetTenant.slug,
    };

    this.http.post<{ user: any; message: string }>('/api/v1/auth/invite-store-admin', payload).subscribe({
      next: (res) => {
        this.closeModal();
        this.isSubmitting = false;
        const role = this.inviteForm.get('role')?.value;
        const slug = this.inviteTargetTenant?.slug;
        this.successMessage.set(
          `✓ ${res.user.email} has been assigned '${role}' on '${slug}'. They can now log in at /login and access /admin/${slug}.`
        );
        setTimeout(() => this.successMessage.set(''), 10000);
      },
      error: (err) => {
        this.modalError.set(err?.error?.detail || 'Failed to invite admin.');
        this.isSubmitting = false;
      }
    });
  }
}
