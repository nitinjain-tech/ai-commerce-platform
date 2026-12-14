import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { ActivatedRoute } from '@angular/router';
import { FormsModule } from '@angular/forms';
import { CommerceAdminService } from '../../core/services/commerce-admin.service';
import { TenantContextService } from '../../core/services/tenant-context.service';
import { AuthService } from '../../core/services/auth.service';
import { Order, Supplier } from '../../core/models/commerce.models';
import { StoreCurrencyPipe } from '../../shared/pipes/store-currency.pipe';

type DropshipTab = 'dispatch' | 'suppliers';

@Component({
  selector: 'app-store-admin-dropshipping-hub',
  standalone: true,
  imports: [CommonModule, FormsModule, StoreCurrencyPipe],
  template: `
    <div class="page-header">
      <div>
        <h1 class="page-title">🚚 Dropshipping Hub</h1>
        <p class="page-subtitle">
          Manage external suppliers, supplier purchase dispatches, and carrier tracking for {{ storeSlug }}.
        </p>
      </div>
      @if (dropshippingEnabled()) {
        <div class="header-actions">
          @if (activeTab() === 'suppliers') {
            <button type="button" class="btn btn-primary" (click)="openSupplierModal()">+ Add Supplier</button>
          }
          <button type="button" class="btn btn-secondary" (click)="refreshAll()">↻ Refresh</button>
        </div>
      }
    </div>

    @if (!dropshippingEnabled()) {
      <div class="card locked-card">
        <h3>Dropshipping Is Currently Disabled</h3>
        <p>
          Dropshipping capabilities are controlled by the Platform Super Admin. Ask your platform administrator
          to turn on the <strong>Dropshipping</strong> toggle for <code>{{ storeSlug }}</code>.
        </p>
      </div>
    } @else {
      @if (bannerMessage()) {
        <div class="alert-success">{{ bannerMessage() }}</div>
      }

      <div class="tabs-bar">
        <button
          type="button"
          class="tab-btn"
          [class.active]="activeTab() === 'dispatch'"
          (click)="activeTab.set('dispatch')"
        >
          📦 Supplier Dispatch Queue ({{ orders().length }})
        </button>
        <button
          type="button"
          class="tab-btn"
          [class.active]="activeTab() === 'suppliers'"
          (click)="activeTab.set('suppliers')"
        >
          🏭 Suppliers Directory ({{ suppliers().length }})
        </button>
      </div>

      @if (activeTab() === 'dispatch') {
        <div class="toolbar-card">
          <div class="filter-tabs">
            @for (st of dispatchStatuses; track st.value) {
              <button
                type="button"
                class="filter-pill"
                [class.active]="fulfillmentFilter() === st.value"
                (click)="setFulfillmentFilter(st.value)"
              >
                {{ st.label }}
              </button>
            }
          </div>
        </div>

        @if (ordersLoading()) {
          <div class="card empty-box">Loading dropship dispatch queue...</div>
        } @else if (orders().length === 0) {
          <div class="card empty-box">
            <h3>No dropship orders yet</h3>
            <p>Mark a product's fulfillment type as <strong>Dropshipped by Supplier</strong> so new customer orders appear here for dispatch.</p>
          </div>
        } @else {
          <div class="dispatch-list">
            @for (o of orders(); track o.id) {
              <div class="card dispatch-card">
                <div class="dispatch-head">
                  <div>
                    <div class="order-top">
                      <strong>{{ o.orderNumber }}</strong>
                      <span class="status-pill">{{ o.status | uppercase }}</span>
                      @if (o.trackingNumber) {
                        <span class="track-pill">
                          {{ o.carrier || 'Carrier' }}: {{ o.trackingNumber }}
                        </span>
                      }
                    </div>
                    <div class="sub-meta">
                      {{ o.customerName }} ({{ o.customerEmail }}) · {{ o.createdAt | date:'medium' }}
                    </div>
                  </div>
                  <div class="dispatch-actions">
                    <button type="button" class="btn btn-secondary btn-xs" (click)="copyAddress(o)">
                      📋 Copy Shipping Address
                    </button>
                    <button type="button" class="btn btn-primary btn-xs" (click)="openFulfillModal(o)">
                      🚚 Dispatch / Tracking
                    </button>
                  </div>
                </div>

                <div class="address-strip">
                  <strong>Ship To:</strong>
                  {{ o.shippingAddress.line1 }}@if (o.shippingAddress.line2) {, {{ o.shippingAddress.line2 }}},
                  {{ o.shippingAddress.city }}@if (o.shippingAddress.state) {, {{ o.shippingAddress.state }}}
                  {{ o.shippingAddress.postalCode }}, {{ o.shippingAddress.country }}
                  @if (o.shippingAddress.phone) { · 📞 {{ o.shippingAddress.phone }} }
                </div>

                <div class="items-table-wrap">
                  <table class="mini-table">
                    <thead>
                      <tr>
                        <th>Item</th>
                        <th>Supplier</th>
                        <th>Supplier SKU</th>
                        <th>Qty</th>
                        <th>Supplier PO #</th>
                        <th>Item Fulfillment</th>
                        <th style="text-align:right;">Total</th>
                      </tr>
                    </thead>
                    <tbody>
                      @for (it of o.items; track it.id) {
                        <tr>
                          <td>
                            <strong>{{ it.productName }}</strong>
                            <div class="sub-meta">{{ it.variantName }} ({{ it.sku }})</div>
                          </td>
                          <td>{{ it.supplierName || '—' }}</td>
                          <td><code>{{ it.supplierSku || it.sku }}</code></td>
                          <td>{{ it.quantity }}</td>
                          <td>{{ it.supplierOrderRef || '—' }}</td>
                          <td>
                            <span class="fulfill-pill" [attr.data-status]="it.fulfillmentStatus || 'pending_dispatch'">
                              {{ formatFulfillmentLabel(it.fulfillmentStatus) }}
                            </span>
                          </td>
                          <td style="text-align:right;"><strong>{{ it.lineTotal | storeCurrency: o.currency }}</strong></td>
                        </tr>
                      }
                    </tbody>
                  </table>
                </div>
              </div>
            }
          </div>
        }
      }

      @if (activeTab() === 'suppliers') {
        @if (suppliersLoading()) {
          <div class="card empty-box">Loading suppliers...</div>
        } @else if (suppliers().length === 0) {
          <div class="card empty-box">
            <h3>No suppliers added yet</h3>
            <p>Add your dropshipping suppliers or wholesalers (e.g. Printful, CJ Dropshipping, regional distributors) to assign products.</p>
            <button type="button" class="btn btn-primary" (click)="openSupplierModal()">+ Add First Supplier</button>
          </div>
        } @else {
          <div class="card table-card">
            <table class="mini-table">
              <thead>
                <tr>
                  <th>Supplier</th>
                  <th>Contact</th>
                  <th>Lead Time</th>
                  <th>Status</th>
                  <th style="text-align:right;">Actions</th>
                </tr>
              </thead>
              <tbody>
                @for (s of suppliers(); track s.id) {
                  <tr>
                    <td>
                      <strong>{{ s.name }}</strong>
                      @if (s.website) {
                        <div class="sub-meta">
                          <a [href]="s.website" target="_blank" rel="noopener noreferrer">{{ s.website }}</a>
                        </div>
                      }
                    </td>
                    <td>
                      <div>{{ s.contactName || '—' }}</div>
                      <div class="sub-meta">{{ s.email || '' }} {{ s.phone ? '· ' + s.phone : '' }}</div>
                    </td>
                    <td>{{ s.defaultLeadTimeDays }} day(s)</td>
                    <td>
                      <span class="fulfill-pill" [attr.data-status]="s.isActive ? 'shipped' : 'cancelled'">
                        {{ s.isActive ? 'Active' : 'Paused' }}
                      </span>
                    </td>
                    <td style="text-align:right;">
                      <div class="row-btns">
                        <button type="button" class="btn btn-secondary btn-xs" (click)="openSupplierModal(s)">Edit</button>
                        @if (canDeleteSupplier()) {
                          <button type="button" class="btn-danger-xs" (click)="deleteSupplier(s)">Delete</button>
                        }
                      </div>
                    </td>
                  </tr>
                }
              </tbody>
            </table>
          </div>
        }
      }
    }

    <!-- Dispatch / Tracking Modal -->
    @if (dispatchTarget(); as order) {
      <div class="modal-backdrop" (click)="dispatchTarget.set(null)"></div>
      <div class="modal-dialog">
        <div class="modal-header">
          <h3>Update Dispatch — {{ order.orderNumber }}</h3>
          <button type="button" class="close-btn" (click)="dispatchTarget.set(null)">✕</button>
        </div>

        @if (modalError()) {
          <div class="alert-error">{{ modalError() }}</div>
        }

        <div class="form-group">
          <label>Fulfillment Stage</label>
          <select [(ngModel)]="dispatchForm.fulfillmentStatus" class="form-control">
            <option value="pending_dispatch">Pending Supplier Order</option>
            <option value="ordered_from_supplier">Ordered From Supplier</option>
            <option value="shipped">Shipped by Supplier (Requires Tracking)</option>
            <option value="delivered">Delivered to Customer</option>
          </select>
        </div>

        <div class="form-group">
          <label>Supplier PO / Order Reference</label>
          <input type="text" [(ngModel)]="dispatchForm.supplierOrderRef" placeholder="e.g. CJ-9948210" class="form-control" />
        </div>

        <div class="form-row">
          <div class="form-group">
            <label>Carrier</label>
            <input type="text" [(ngModel)]="dispatchForm.carrier" placeholder="DHL / FedEx / Delhivery" class="form-control" />
          </div>
          <div class="form-group">
            <label>Tracking Number</label>
            <input type="text" [(ngModel)]="dispatchForm.trackingNumber" placeholder="TRK123456789" class="form-control" />
          </div>
        </div>

        <div class="form-group">
          <label>Tracking URL (https://...)</label>
          <input type="url" [(ngModel)]="dispatchForm.trackingUrl" placeholder="https://tracking.example.com/..." class="form-control" />
        </div>

        <div class="modal-actions">
          <button type="button" class="btn btn-secondary" (click)="dispatchTarget.set(null)">Cancel</button>
          <button type="button" class="btn btn-primary" [disabled]="modalSaving()" (click)="submitFulfillment()">
            {{ modalSaving() ? 'Saving...' : 'Save Fulfillment' }}
          </button>
        </div>
      </div>
    }

    <!-- Add / Edit Supplier Modal -->
    @if (showSupplierModal()) {
      <div class="modal-backdrop" (click)="showSupplierModal.set(false)"></div>
      <div class="modal-dialog">
        <div class="modal-header">
          <h3>{{ editingSupplier() ? 'Edit Supplier' : 'Add Dropship Supplier' }}</h3>
          <button type="button" class="close-btn" (click)="showSupplierModal.set(false)">✕</button>
        </div>

        @if (modalError()) {
          <div class="alert-error">{{ modalError() }}</div>
        }

        <div class="form-group">
          <label>Supplier Name *</label>
          <input type="text" [(ngModel)]="supplierForm.name" placeholder="e.g. CJ Dropshipping India" class="form-control" />
        </div>

        <div class="form-row">
          <div class="form-group">
            <label>Contact Person</label>
            <input type="text" [(ngModel)]="supplierForm.contactName" placeholder="Account rep" class="form-control" />
          </div>
          <div class="form-group">
            <label>Default Lead Time (Days)</label>
            <input type="number" min="0" max="365" [(ngModel)]="supplierForm.defaultLeadTimeDays" class="form-control" />
          </div>
        </div>

        <div class="form-row">
          <div class="form-group">
            <label>Dispatch Email</label>
            <input type="email" [(ngModel)]="supplierForm.email" placeholder="orders@supplier.com" class="form-control" />
          </div>
          <div class="form-group">
            <label>Phone</label>
            <input type="text" [(ngModel)]="supplierForm.phone" placeholder="+91 98..." class="form-control" />
          </div>
        </div>

        <div class="form-group">
          <label>Portal Website (https://...)</label>
          <input type="url" [(ngModel)]="supplierForm.website" placeholder="https://supplier.example.com" class="form-control" />
        </div>

        <div class="form-group">
          <label>Notes</label>
          <textarea rows="2" [(ngModel)]="supplierForm.notes" placeholder="Dispatch cutoff times, SLA..." class="form-control"></textarea>
        </div>

        <div class="modal-actions">
          <button type="button" class="btn btn-secondary" (click)="showSupplierModal.set(false)">Cancel</button>
          <button type="button" class="btn btn-primary" [disabled]="modalSaving() || !supplierForm.name.trim()" (click)="submitSupplier()">
            {{ modalSaving() ? 'Saving...' : 'Save Supplier' }}
          </button>
        </div>
      </div>
    }
  `,
  styles: [`
    .page-header { display: flex; justify-content: space-between; align-items: flex-start; gap: 1rem; flex-wrap: wrap; margin-bottom: 1.25rem; }
    .page-title { font-size: 1.5rem; font-weight: 700; color: #0f172a; margin: 0; }
    .page-subtitle { font-size: 0.875rem; color: #64748b; margin-top: 0.25rem; }
    .header-actions { display: flex; gap: 0.5rem; flex-wrap: wrap; }
    .locked-card { padding: 2.5rem; text-align: center; max-width: 620px; margin: 2rem auto; }
    .tabs-bar { display: flex; gap: 0.5rem; margin-bottom: 1rem; flex-wrap: wrap; }
    .tab-btn { background: #fff; border: 1px solid #cbd5e1; color: #475569; padding: 0.55rem 1rem; border-radius: 0.5rem; font-weight: 600; font-size: 0.875rem; cursor: pointer; }
    .tab-btn.active { background: #0f172a; border-color: #0f172a; color: #fff; }
    .toolbar-card { margin-bottom: 1rem; }
    .filter-tabs { display: flex; gap: 0.4rem; flex-wrap: wrap; }
    .filter-pill { background: #fff; border: 1px solid #e2e8f0; padding: 0.35rem 0.75rem; border-radius: 9999px; font-size: 0.78rem; font-weight: 600; color: #475569; cursor: pointer; }
    .filter-pill.active { background: #2563eb; border-color: #2563eb; color: #fff; }
    .dispatch-list { display: flex; flex-direction: column; gap: 1rem; }
    .dispatch-card { padding: 1.25rem; }
    .dispatch-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 1rem; flex-wrap: wrap; margin-bottom: 0.75rem; }
    .order-top { display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap; }
    .status-pill { font-size: 0.7rem; font-weight: 700; padding: 0.15rem 0.5rem; border-radius: 9999px; background: #eff6ff; color: #1d4ed8; }
    .track-pill { font-size: 0.72rem; font-weight: 600; padding: 0.15rem 0.5rem; border-radius: 0.25rem; background: #ecfdf5; color: #15803d; }
    .sub-meta { font-size: 0.78rem; color: #64748b; }
    .dispatch-actions { display: flex; gap: 0.45rem; flex-wrap: wrap; }
    .btn-xs { padding: 0.3rem 0.65rem; font-size: 0.75rem; }
    .btn-danger-xs { background: #fef2f2; color: #b91c1c; border: 1px solid #fecaca; border-radius: 0.375rem; padding: 0.3rem 0.65rem; font-size: 0.75rem; font-weight: 600; cursor: pointer; }
    .address-strip { background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 0.5rem; padding: 0.6rem 0.85rem; font-size: 0.8125rem; color: #334155; margin-bottom: 0.85rem; }
    .items-table-wrap, .table-card { overflow-x: auto; padding: 0; }
    .mini-table { width: 100%; min-width: 640px; border-collapse: collapse; font-size: 0.825rem; text-align: left; }
    .mini-table th { background: #f8fafc; padding: 0.6rem 0.75rem; font-size: 0.72rem; text-transform: uppercase; color: #64748b; border-bottom: 1px solid #e2e8f0; }
    .mini-table td { padding: 0.7rem 0.75rem; border-bottom: 1px solid #f1f5f9; vertical-align: middle; }
    .fulfill-pill { font-size: 0.7rem; font-weight: 700; padding: 0.15rem 0.5rem; border-radius: 9999px; background: #fef3c7; color: #92400e; }
    .fulfill-pill[data-status="ordered_from_supplier"] { background: #e0f2fe; color: #0369a1; }
    .fulfill-pill[data-status="shipped"], .fulfill-pill[data-status="delivered"] { background: #dcfce7; color: #15803d; }
    .fulfill-pill[data-status="cancelled"] { background: #fee2e2; color: #b91c1c; }
    .empty-box { padding: 2.5rem; text-align: center; }
    .row-btns { display: inline-flex; gap: 0.4rem; }
    .alert-success { background: #f0fdf4; border: 1px solid #bbf7d0; color: #15803d; padding: 0.7rem 1rem; border-radius: 0.5rem; margin-bottom: 1rem; font-size: 0.875rem; font-weight: 500; }
    .alert-error { background: #fef2f2; border: 1px solid #fecaca; color: #b91c1c; padding: 0.65rem 0.9rem; border-radius: 0.375rem; margin-bottom: 1rem; font-size: 0.825rem; }
    .modal-backdrop { position: fixed; inset: 0; background: rgba(15, 23, 42, 0.45); z-index: 90; }
    .modal-dialog { position: fixed; top: 50%; left: 50%; transform: translate(-50%, -50%); background: #fff; border-radius: 0.875rem; padding: 1.5rem; width: min(520px, 94vw); max-height: 90vh; overflow-y: auto; z-index: 100; box-shadow: 0 20px 50px rgba(0,0,0,0.25); }
    .modal-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 1rem; }
    .close-btn { background: none; border: none; font-size: 1.1rem; cursor: pointer; color: #64748b; }
    .form-group { margin-bottom: 0.9rem; }
    .form-group label { display: block; font-size: 0.78rem; font-weight: 600; color: #334155; margin-bottom: 0.3rem; }
    .form-row { display: grid; grid-template-columns: 1fr 1fr; gap: 0.75rem; }
    .modal-actions { display: flex; justify-content: flex-end; gap: 0.6rem; margin-top: 1.25rem; }
  `],
})
export class StoreAdminDropshippingHubComponent implements OnInit {
  private readonly route = inject(ActivatedRoute);
  private readonly commerceService = inject(CommerceAdminService);
  private readonly authService = inject(AuthService);
  readonly tenantContext = inject(TenantContextService);

  storeSlug = '';
  readonly activeTab = signal<DropshipTab>('dispatch');
  readonly orders = signal<Order[]>([]);
  readonly suppliers = signal<Supplier[]>([]);
  readonly ordersLoading = signal(true);
  readonly suppliersLoading = signal(true);
  readonly fulfillmentFilter = signal<string>('all');
  readonly bannerMessage = signal<string>('');
  readonly modalError = signal<string>('');
  readonly modalSaving = signal(false);

  readonly dispatchTarget = signal<Order | null>(null);
  readonly showSupplierModal = signal(false);
  readonly editingSupplier = signal<Supplier | null>(null);

  readonly dropshippingEnabled = computed(() => {
    const t = this.tenantContext.currentTenant();
    return Boolean(t?.dropshippingEnabled ?? t?.dropshipping_enabled ?? false);
  });

  readonly canDeleteSupplier = computed(() => {
    const u = this.authService.currentUser();
    if (!u) return false;
    if (u.isPlatformAdmin) return true;
    return u.memberships.some((m) => m.storeSlug === this.storeSlug && m.role === 'store_admin');
  });

  readonly dispatchStatuses = [
    { label: 'All Dropship Orders', value: 'all' },
    { label: 'Pending Dispatch', value: 'pending_dispatch' },
    { label: 'Ordered From Supplier', value: 'ordered_from_supplier' },
    { label: 'Shipped', value: 'shipped' },
    { label: 'Delivered', value: 'delivered' },
  ];

  dispatchForm = {
    fulfillmentStatus: 'ordered_from_supplier' as 'pending_dispatch' | 'ordered_from_supplier' | 'shipped' | 'delivered',
    supplierOrderRef: '',
    carrier: '',
    trackingNumber: '',
    trackingUrl: '',
  };

  supplierForm = {
    name: '',
    contactName: '',
    email: '',
    phone: '',
    website: '',
    defaultLeadTimeDays: 3,
    notes: '',
  };

  ngOnInit(): void {
    this.storeSlug = this.route.snapshot.paramMap.get('storeSlug') || this.route.parent?.snapshot.paramMap.get('storeSlug') || '';
    if (this.storeSlug && this.dropshippingEnabled()) {
      this.refreshAll();
    } else if (this.storeSlug) {
      this.tenantContext.loadCurrentTenant(this.storeSlug).subscribe({
        next: (t) => {
          if (t?.dropshippingEnabled || t?.dropshipping_enabled) {
            this.refreshAll();
          } else {
            this.ordersLoading.set(false);
            this.suppliersLoading.set(false);
          }
        },
      });
    }
  }

  refreshAll(): void {
    this.loadOrders();
    this.loadSuppliers();
  }

  loadOrders(): void {
    this.ordersLoading.set(true);
    this.commerceService.listDropshipOrders(this.storeSlug, this.fulfillmentFilter()).subscribe({
      next: (data) => {
        this.orders.set(data);
        this.ordersLoading.set(false);
      },
      error: () => this.ordersLoading.set(false),
    });
  }

  loadSuppliers(): void {
    this.suppliersLoading.set(true);
    this.commerceService.listSuppliers(this.storeSlug).subscribe({
      next: (list) => {
        this.suppliers.set(list);
        this.suppliersLoading.set(false);
      },
      error: () => this.suppliersLoading.set(false),
    });
  }

  setFulfillmentFilter(status: string): void {
    this.fulfillmentFilter.set(status);
    this.loadOrders();
  }

  formatFulfillmentLabel(status?: string): string {
    switch (status) {
      case 'ordered_from_supplier':
        return 'Ordered from Supplier';
      case 'shipped':
        return 'Shipped';
      case 'delivered':
        return 'Delivered';
      case 'cancelled':
        return 'Cancelled';
      default:
        return 'Pending Dispatch';
    }
  }

  copyAddress(order: Order): void {
    const a = order.shippingAddress;
    const text = [
      order.customerName,
      a.line1,
      a.line2,
      `${a.city}${a.state ? ', ' + a.state : ''} ${a.postalCode}`,
      a.country,
      a.phone ? `Phone: ${a.phone}` : '',
    ]
      .filter(Boolean)
      .join('\n');
    navigator.clipboard?.writeText(text).then(() => {
      this.bannerMessage.set(`Copied shipping address for ${order.orderNumber} to clipboard.`);
      setTimeout(() => this.bannerMessage.set(''), 4000);
    });
  }

  openFulfillModal(order: Order): void {
    const firstDropItem = order.items.find((i) => i.fulfillmentStatus !== 'in_house');
    this.dispatchTarget.set(order);
    this.modalError.set('');
    this.dispatchForm = {
      fulfillmentStatus: (firstDropItem?.fulfillmentStatus as any) || 'ordered_from_supplier',
      supplierOrderRef: firstDropItem?.supplierOrderRef || '',
      carrier: order.carrier || '',
      trackingNumber: order.trackingNumber || '',
      trackingUrl: order.trackingUrl || '',
    };
  }

  submitFulfillment(): void {
    const target = this.dispatchTarget();
    if (!target) return;
    this.modalSaving.set(true);
    this.modalError.set('');
    this.commerceService
      .fulfillDropshipOrder(this.storeSlug, target.id, {
        fulfillmentStatus: this.dispatchForm.fulfillmentStatus,
        supplierOrderRef: this.dispatchForm.supplierOrderRef.trim() || null,
        carrier: this.dispatchForm.carrier.trim() || null,
        trackingNumber: this.dispatchForm.trackingNumber.trim() || null,
        trackingUrl: this.dispatchForm.trackingUrl.trim() || null,
      })
      .subscribe({
        next: () => {
          this.modalSaving.set(false);
          this.dispatchTarget.set(null);
          this.bannerMessage.set(`Updated dropship dispatch & tracking for ${target.orderNumber}.`);
          setTimeout(() => this.bannerMessage.set(''), 4000);
          this.loadOrders();
        },
        error: (err) => {
          this.modalSaving.set(false);
          this.modalError.set(err?.error?.detail || 'Failed to update fulfillment.');
        },
      });
  }

  openSupplierModal(supplier?: Supplier): void {
    this.editingSupplier.set(supplier || null);
    this.modalError.set('');
    this.supplierForm = {
      name: supplier?.name || '',
      contactName: supplier?.contactName || '',
      email: supplier?.email || '',
      phone: supplier?.phone || '',
      website: supplier?.website || '',
      defaultLeadTimeDays: supplier?.defaultLeadTimeDays ?? 3,
      notes: supplier?.notes || '',
    };
    this.showSupplierModal.set(true);
  }

  submitSupplier(): void {
    if (!this.supplierForm.name.trim()) return;
    this.modalSaving.set(true);
    this.modalError.set('');
    const payload = {
      name: this.supplierForm.name.trim(),
      contactName: this.supplierForm.contactName.trim() || null,
      email: this.supplierForm.email.trim() || null,
      phone: this.supplierForm.phone.trim() || null,
      website: this.supplierForm.website.trim() || null,
      defaultLeadTimeDays: Number(this.supplierForm.defaultLeadTimeDays || 3),
      notes: this.supplierForm.notes.trim() || null,
    };

    const existing = this.editingSupplier();
    const obs$ = existing
      ? this.commerceService.updateSupplier(this.storeSlug, existing.id, payload)
      : this.commerceService.createSupplier(this.storeSlug, payload);

    obs$.subscribe({
      next: () => {
        this.modalSaving.set(false);
        this.showSupplierModal.set(false);
        this.bannerMessage.set(`Supplier '${payload.name}' saved.`);
        setTimeout(() => this.bannerMessage.set(''), 4000);
        this.loadSuppliers();
      },
      error: (err) => {
        this.modalSaving.set(false);
        this.modalError.set(err?.error?.detail || 'Failed to save supplier.');
      },
    });
  }

  deleteSupplier(s: Supplier): void {
    if (!confirm(`Delete supplier '${s.name}'? Existing products linked to it will keep working without a supplier link.`)) {
      return;
    }
    this.commerceService.deleteSupplier(this.storeSlug, s.id).subscribe({
      next: () => {
        this.bannerMessage.set(`Deleted supplier '${s.name}'.`);
        setTimeout(() => this.bannerMessage.set(''), 4000);
        this.loadSuppliers();
      },
    });
  }
}
