import { Component, OnInit, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { ActivatedRoute } from '@angular/router';
import { FormsModule } from '@angular/forms';
import { CommerceAdminService } from '../../core/services/commerce-admin.service';
import { TenantContextService } from '../../core/services/tenant-context.service';
import { InventorySkuItem, Order } from '../../core/models/commerce.models';
import { StoreCurrencyPipe } from '../../shared/pipes/store-currency.pipe';

@Component({
  selector: 'app-store-admin-order-list',
  standalone: true,
  imports: [CommonModule, FormsModule, StoreCurrencyPipe],
  template: `
    <div class="page-header">
      <div>
        <h1 class="page-title">Orders</h1>
        <p class="page-subtitle">Manage fulfillment, online orders, and in-store POS sales for {{ storeSlug }}.</p>
      </div>
      <div style="display: flex; gap: 0.5rem;">
        <button type="button" class="btn btn-primary" (click)="openPosModal()">🧾 Record Offline Sale</button>
        <button type="button" class="btn btn-secondary" (click)="loadOrders()">↻ Refresh</button>
      </div>
    </div>

    <div class="toolbar-card">
      <div class="filter-tabs">
        @for (st of statuses; track st) {
          <button
            type="button"
            class="tab-btn"
            [class.active]="statusFilter() === st"
            (click)="setStatusFilter(st)"
          >
            {{ st === 'all' ? 'All' : (st | titlecase) }}
          </button>
        }
      </div>

      <input
        type="text"
        class="search-input"
        placeholder="Search order # or customer..."
        [(ngModel)]="searchTerm"
        (input)="loadOrders()"
      />
    </div>

    <div class="card table-card">
      @if (isLoading()) {
        <div class="empty-box">Loading orders...</div>
      } @else if (orders().length === 0) {
        <div class="empty-box">
          <h3>No orders found</h3>
          <p>Customer orders placed in {{ storeSlug }} will appear here.</p>
        </div>
      } @else {
        <table class="data-table">
          <thead>
            <tr>
              <th>Order #</th>
              <th>Customer</th>
              <th>Items</th>
              <th>Total</th>
              <th>Status</th>
              <th>Date</th>
              <th style="text-align: right;">Update Status</th>
            </tr>
          </thead>
          <tbody>
            @for (o of orders(); track o.id) {
              <tr>
                <td>
                  <strong>{{ o.orderNumber }}</strong>
                  @if (o.orderNumber.startsWith('POS-')) {
                    <span class="pos-badge">IN-STORE</span>
                  }
                </td>
                <td>
                  <div class="cust-name">{{ o.customerName }}</div>
                  <div class="cust-email">{{ o.customerEmail }}</div>
                </td>
                <td>{{ o.items.length }} line(s)</td>
                <td><strong>{{ o.totalAmount | storeCurrency: o.currency }}</strong></td>
                <td>
                  <span class="status-pill" [attr.data-status]="o.status">
                    {{ o.status | uppercase }}
                  </span>
                </td>
                <td>{{ o.createdAt | date:'mediumDate' }}</td>
                <td style="text-align: right;">
                  <div class="action-row">
                    <select
                      [ngModel]="o.status"
                      [disabled]="o.status === 'cancelled'"
                      (ngModelChange)="onStatusChange(o, $event)"
                      class="status-select"
                    >
                      <option value="pending">Pending</option>
                      <option value="confirmed">Confirmed</option>
                      <option value="packed">Packed</option>
                      <option value="shipped">Shipped</option>
                      <option value="delivered">Delivered</option>
                      <option value="cancelled">Cancelled (Restore Stock)</option>
                    </select>
                    <button type="button" class="btn btn-secondary btn-xs" (click)="selectedOrder.set(o)">
                      Details
                    </button>
                  </div>
                </td>
              </tr>
            }
          </tbody>
        </table>
      }
    </div>

    @if (selectedOrder(); as o) {
      <div class="modal-backdrop" (click)="selectedOrder.set(null)"></div>
      <div class="modal-dialog">
        <div class="modal-header">
          <h3>Order {{ o.orderNumber }}</h3>
          <button type="button" class="close-btn" (click)="selectedOrder.set(null)">✕</button>
        </div>
        <p class="modal-sub">
          {{ o.customerName }} ({{ o.customerEmail }}) · {{ o.createdAt | date:'medium' }}
        </p>

        <div class="address-box">
          <strong>Shipping Address</strong>
          <p>
            {{ o.shippingAddress.line1 }}
            @if (o.shippingAddress.line2) { , {{ o.shippingAddress.line2 }} }<br />
            {{ o.shippingAddress.city }}, {{ o.shippingAddress.state }} {{ o.shippingAddress.postalCode }}, {{ o.shippingAddress.country }}
          </p>
        </div>

        <div class="items-list">
          @for (item of o.items; track item.id) {
            <div class="item-row">
              <div>
                <strong>{{ item.productName }}</strong>
                <div class="cust-email">{{ item.variantName }} ({{ item.sku }}) × {{ item.quantity }}</div>
              </div>
              <strong>{{ item.lineTotal | storeCurrency: o.currency }}</strong>
            </div>
          }
          <div class="total-row">
            <span>Total</span>
            <strong>{{ o.totalAmount | storeCurrency: o.currency }}</strong>
          </div>
        </div>
      </div>
    }

    @if (showPosModal()) {
      <div class="modal-backdrop" (click)="showPosModal.set(false)"></div>
      <div class="modal-dialog">
        <div class="modal-header">
          <h3>🧾 Record Offline / In-Store Sale</h3>
          <button type="button" class="close-btn" (click)="showPosModal.set(false)">✕</button>
        </div>
        <p class="modal-sub">Deducts SKU stock and adds revenue/profit directly to Analytics.</p>

        @if (posError()) {
          <div style="background:#fef2f2;color:#b91c1c;padding:0.65rem;border-radius:0.4rem;font-size:0.8rem;margin-bottom:0.75rem;">
            {{ posError() }}
          </div>
        }

        <div style="display:flex;flex-direction:column;gap:0.75rem;margin-bottom:1rem;">
          <div>
            <label style="display:block;font-size:0.8rem;font-weight:600;margin-bottom:0.25rem;">Product / SKU *</label>
            <select [(ngModel)]="posVariantId" (ngModelChange)="onPosSkuChange($event)" style="width:100%;padding:0.5rem;border:1px solid #cbd5e1;border-radius:0.4rem;">
              <option value="">-- Select SKU --</option>
              @for (sku of availableSkus(); track sku.variantId) {
                <option [value]="sku.variantId" [disabled]="sku.inventoryQuantity <= 0">
                  {{ sku.productName }} ({{ sku.variantName }} · {{ sku.sku }}) — {{ sku.inventoryQuantity }} in stock · {{ sku.price | storeCurrency }}
                </option>
              }
            </select>
          </div>

          <div class="pos-grid-2">
            <div>
              <label style="display:block;font-size:0.8rem;font-weight:600;margin-bottom:0.25rem;">Quantity *</label>
              <input type="number" min="1" [(ngModel)]="posQty" style="width:100%;padding:0.5rem;border:1px solid #cbd5e1;border-radius:0.4rem;" />
            </div>
            <div>
              <label style="display:block;font-size:0.8rem;font-weight:600;margin-bottom:0.25rem;">Unit Price ({{ tenantContext.currencySymbol() }})</label>
              <input type="number" step="0.01" min="0" [(ngModel)]="posPrice" style="width:100%;padding:0.5rem;border:1px solid #cbd5e1;border-radius:0.4rem;" />
            </div>
          </div>

          <div>
            <label style="display:block;font-size:0.8rem;font-weight:600;margin-bottom:0.25rem;">Customer Name</label>
            <input type="text" [(ngModel)]="posCustomerName" placeholder="Walk-in Customer" style="width:100%;padding:0.5rem;border:1px solid #cbd5e1;border-radius:0.4rem;" />
          </div>

          <div>
            <label style="display:block;font-size:0.8rem;font-weight:600;margin-bottom:0.25rem;">Note</label>
            <input type="text" [(ngModel)]="posNote" placeholder="Cash / UPI counter sale" style="width:100%;padding:0.5rem;border:1px solid #cbd5e1;border-radius:0.4rem;" />
          </div>
        </div>

        <div style="display:flex;justify-content:flex-end;gap:0.6rem;">
          <button type="button" class="btn btn-secondary" (click)="showPosModal.set(false)">Cancel</button>
          <button type="button" class="btn btn-primary" [disabled]="posSaving() || !posVariantId || posQty < 1" (click)="submitPosSale()">
            {{ posSaving() ? 'Saving...' : 'Complete Sale' }}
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
    .toolbar-card {
      background: #ffffff;
      border: 1px solid #e2e8f0;
      border-radius: 0.75rem;
      padding: 0.875rem 1rem;
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 1rem;
      flex-wrap: wrap;
      margin-bottom: 1.25rem;
    }
    .filter-tabs { display: flex; gap: 0.4rem; flex-wrap: wrap; }
    .tab-btn {
      padding: 0.35rem 0.75rem;
      border-radius: 9999px;
      border: 1px solid #e2e8f0;
      background: #f8fafc;
      font-size: 0.8rem;
      font-weight: 600;
      cursor: pointer;
    }
    .tab-btn.active { background: #0f172a; color: #fff; border-color: #0f172a; }
    .search-input {
      padding: 0.45rem 0.75rem;
      border: 1px solid #cbd5e1;
      border-radius: 0.5rem;
      min-width: 220px;
      flex: 1;
      max-width: 300px;
      font-size: 0.875rem;
    }
    .table-card {
      background: #ffffff;
      border: 1px solid #e2e8f0;
      border-radius: 0.75rem;
      overflow-x: auto;
      -webkit-overflow-scrolling: touch;
    }
    .data-table { width: 100%; min-width: 680px; border-collapse: collapse; }
    .data-table th, .data-table td {
      padding: 0.85rem 1rem;
      border-bottom: 1px solid #f1f5f9;
      text-align: left;
      font-size: 0.875rem;
    }
    .data-table th {
      background: #f8fafc;
      font-size: 0.75rem;
      text-transform: uppercase;
      color: #64748b;
    }
    .cust-name { font-weight: 600; color: #0f172a; }
    .cust-email { font-size: 0.75rem; color: #64748b; }
    .status-pill {
      padding: 0.2rem 0.55rem;
      border-radius: 9999px;
      font-size: 0.7rem;
      font-weight: 700;
      background: #eff6ff;
      color: #1d4ed8;
    }
    .status-pill[data-status="delivered"] { background: #dcfce7; color: #166534; }
    .status-pill[data-status="cancelled"] { background: #fee2e2; color: #991b1b; }
    .action-row { display: inline-flex; gap: 0.4rem; align-items: center; }
    .status-select {
      padding: 0.3rem 0.5rem;
      border: 1px solid #cbd5e1;
      border-radius: 0.375rem;
      font-size: 0.8rem;
    }
    .btn-xs { padding: 0.25rem 0.55rem; font-size: 0.75rem; }
    .empty-box { padding: 2.5rem; text-align: center; color: #64748b; }
    .modal-backdrop { position: fixed; inset: 0; background: rgba(15,23,42,0.45); z-index: 90; }
    .modal-dialog {
      position: fixed;
      top: 50%; left: 50%;
      transform: translate(-50%, -50%);
      width: 92%; max-width: 520px;
      max-height: 90vh;
      overflow-y: auto;
      background: #fff;
      border-radius: 0.875rem;
      padding: 1.5rem;
      z-index: 100;
    }
    .pos-grid-2 {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 0.75rem;
    }
    @media (max-width: 640px) {
      .search-input {
        min-width: 0;
        max-width: 100%;
        width: 100%;
      }
      .pos-grid-2 {
        grid-template-columns: 1fr;
      }
      .modal-dialog {
        padding: 1.15rem;
      }
    }
    .modal-header { display: flex; justify-content: space-between; align-items: center; }
    .modal-header h3 { margin: 0; }
    .close-btn { background: #f1f5f9; border: none; width: 28px; height: 28px; border-radius: 50%; cursor: pointer; }
    .modal-sub { font-size: 0.8rem; color: #64748b; margin: 0.35rem 0 1rem; }
    .address-box {
      background: #f8fafc;
      border: 1px solid #e2e8f0;
      border-radius: 0.5rem;
      padding: 0.75rem;
      font-size: 0.85rem;
      margin-bottom: 1rem;
    }
    .address-box p { margin: 0.35rem 0 0; color: #475569; }
    .item-row {
      display: flex;
      justify-content: space-between;
      padding: 0.55rem 0;
      border-bottom: 1px solid #f1f5f9;
    }
    .total-row {
      display: flex;
      justify-content: space-between;
      padding-top: 0.75rem;
      font-size: 1rem;
    }
    .pos-badge {
      margin-left: 0.4rem;
      background: #fef3c7;
      color: #92400e;
      font-size: 0.65rem;
      font-weight: 700;
      padding: 0.15rem 0.4rem;
      border-radius: 0.25rem;
    }
  `],
})
export class StoreAdminOrderListComponent implements OnInit {
  private readonly route = inject(ActivatedRoute);
  private readonly commerceService = inject(CommerceAdminService);
  readonly tenantContext = inject(TenantContextService);

  storeSlug = '';
  searchTerm = '';
  readonly statuses = ['all', 'pending', 'confirmed', 'packed', 'shipped', 'delivered', 'cancelled'];
  readonly statusFilter = signal<string>('all');
  readonly orders = signal<Order[]>([]);
  readonly isLoading = signal(true);
  readonly selectedOrder = signal<Order | null>(null);
  readonly showPosModal = signal(false);
  readonly availableSkus = signal<InventorySkuItem[]>([]);
  readonly posSaving = signal(false);
  readonly posError = signal<string | null>(null);

  posVariantId = '';
  posQty = 1;
  posPrice: number | null = null;
  posCustomerName = 'Walk-in Customer';
  posNote = 'Offline / in-store sale';

  ngOnInit(): void {
    this.storeSlug = this.route.parent?.snapshot.paramMap.get('storeSlug') || '';
    this.loadOrders();
  }

  setStatusFilter(status: string): void {
    this.statusFilter.set(status);
    this.loadOrders();
  }

  loadOrders(): void {
    if (!this.storeSlug) return;
    this.isLoading.set(true);
    this.commerceService
      .listStoreOrders(this.storeSlug, this.statusFilter(), this.searchTerm)
      .subscribe({
        next: (list) => {
          this.orders.set(list);
          this.isLoading.set(false);
        },
        error: () => this.isLoading.set(false),
      });
  }

  onStatusChange(order: Order, nextStatus: Order['status']): void {
    this.commerceService.updateOrderStatus(this.storeSlug, order.id, nextStatus).subscribe({
      next: () => this.loadOrders(),
    });
  }

  openPosModal(): void {
    this.posError.set(null);
    this.posVariantId = '';
    this.posQty = 1;
    this.posPrice = null;
    this.posCustomerName = 'Walk-in Customer';
    this.posNote = 'Offline / in-store sale';
    this.showPosModal.set(true);
    this.commerceService.getInventory(this.storeSlug).subscribe({
      next: (res) => this.availableSkus.set(res.items),
    });
  }

  onPosSkuChange(variantId: string): void {
    const sku = this.availableSkus().find((s) => s.variantId === variantId);
    this.posPrice = sku ? sku.price : null;
  }

  submitPosSale(): void {
    if (!this.posVariantId || this.posQty < 1) return;
    this.posSaving.set(true);
    this.posError.set(null);
    this.commerceService
      .recordOfflineSale(this.storeSlug, {
        customerName: this.posCustomerName.trim() || 'Walk-in Customer',
        items: [
          {
            variantId: this.posVariantId,
            quantity: this.posQty,
            unitPriceOverride: this.posPrice,
          },
        ],
        note: this.posNote || undefined,
      })
      .subscribe({
        next: () => {
          this.posSaving.set(false);
          this.showPosModal.set(false);
          this.loadOrders();
        },
        error: (err) => {
          this.posSaving.set(false);
          this.posError.set(err?.error?.detail || 'Failed to record offline sale.');
        },
      });
  }
}
