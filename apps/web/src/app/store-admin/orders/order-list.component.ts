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
          @if (o.carrier || o.trackingNumber) {
            <p style="margin-top:0.5rem;font-size:0.825rem;color:#0f766e;">
              🚚 <strong>Tracking:</strong> {{ o.carrier || 'Carrier' }} — {{ o.trackingNumber || 'Pending' }}
              @if (o.trackingUrl) {
                · <a [href]="o.trackingUrl" target="_blank" rel="noopener noreferrer">Track Package ↗</a>
              }
            </p>
          }
        </div>

        <div class="items-list">
          @for (item of o.items; track item.id) {
            <div class="item-row">
              <div>
                <strong>{{ item.productName }}</strong>
                <div class="cust-email">
                  {{ item.variantName }} ({{ item.sku }}) × {{ item.quantity }}
                  @if (item.fulfillmentStatus && item.fulfillmentStatus !== 'in_house') {
                    · <span>🚚 {{ item.supplierName || 'Dropship' }} ({{ item.fulfillmentStatus }})</span>
                  }
                </div>
              </div>
              <strong>{{ item.lineTotal | storeCurrency: o.currency }}</strong>
            </div>
          }
          <div class="total-row">
            <span>Total</span>
            <strong>{{ o.totalAmount | storeCurrency: o.currency }}</strong>
          </div>
        </div>

        <div style="display:flex;justify-content:flex-end;gap:0.6rem;margin-top:1.25rem;">
          <button type="button" class="btn btn-secondary" (click)="printReceipt(o)">🖨️ Print Receipt</button>
          <button type="button" class="btn btn-primary" (click)="selectedOrder.set(null)">Close</button>
        </div>
      </div>
    }

    @if (showPosModal()) {
      <div class="modal-backdrop" (click)="showPosModal.set(false)"></div>
      <div class="modal-dialog pos-modal">
        <div class="modal-header">
          <h3>🧾 Record Offline / In-Store Sale</h3>
          <button type="button" class="close-btn" (click)="showPosModal.set(false)">✕</button>
        </div>
        <p class="modal-sub">Add one or more SKUs sold in-store. Deducts stock and adds profit to Analytics.</p>

        @if (posError()) {
          <div style="background:#fef2f2;color:#b91c1c;padding:0.65rem;border-radius:0.4rem;font-size:0.8rem;margin-bottom:0.75rem;">
            {{ posError() }}
          </div>
        }

        <div class="pos-lines-wrap">
          @for (line of posLines; track $index; let idx = $index) {
            <div class="pos-line-card">
              <div class="pos-line-head">
                <strong>Item #{{ idx + 1 }}</strong>
                @if (posLines.length > 1) {
                  <button type="button" class="remove-line-btn" (click)="removePosLine(idx)">✕ Remove</button>
                }
              </div>

              <div style="margin-bottom:0.55rem;">
                <label class="pos-lbl">Product / SKU *</label>
                <select
                  [(ngModel)]="line.variantId"
                  (ngModelChange)="onPosSkuChange(line, $event)"
                  class="pos-input"
                >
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
                  <label class="pos-lbl">Quantity *</label>
                  <input type="number" min="1" [(ngModel)]="line.quantity" class="pos-input" />
                </div>
                <div>
                  <label class="pos-lbl">Unit Price ({{ tenantContext.currencySymbol() }})</label>
                  <input type="number" step="0.01" min="0" [(ngModel)]="line.unitPrice" class="pos-input" />
                </div>
              </div>
            </div>
          }

          <button type="button" class="btn btn-secondary btn-xs" (click)="addPosLine()">
            + Add Another Item
          </button>
        </div>

        <div class="pos-grid-2" style="margin-bottom:0.85rem;">
          <div>
            <label class="pos-lbl">Customer Name</label>
            <input type="text" [(ngModel)]="posCustomerName" placeholder="Walk-in Customer" class="pos-input" />
          </div>
          <div>
            <label class="pos-lbl">Payment / Counter Note</label>
            <input type="text" [(ngModel)]="posNote" placeholder="Cash / UPI counter sale" class="pos-input" />
          </div>
        </div>

        <div class="pos-grand-total">
          <span>Counter Total ({{ posLines.length }} item line(s))</span>
          <strong>{{ posTotal() | storeCurrency }}</strong>
        </div>

        <div style="display:flex;justify-content:flex-end;gap:0.6rem;">
          <button type="button" class="btn btn-secondary" (click)="showPosModal.set(false)">Cancel</button>
          <button type="button" class="btn btn-primary" [disabled]="posSaving() || !isPosValid()" (click)="submitPosSale()">
            {{ posSaving() ? 'Saving...' : 'Complete Sale (' + (posTotal() | storeCurrency) + ')' }}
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
    .pos-modal { max-width: 580px; }
    .pos-lines-wrap {
      display: flex;
      flex-direction: column;
      gap: 0.65rem;
      margin-bottom: 0.9rem;
    }
    .pos-line-card {
      background: #f8fafc;
      border: 1px solid #e2e8f0;
      border-radius: 0.5rem;
      padding: 0.75rem;
    }
    .pos-line-head {
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin-bottom: 0.45rem;
      font-size: 0.8rem;
      color: #0f172a;
    }
    .remove-line-btn {
      background: none;
      border: none;
      color: #dc2626;
      font-size: 0.75rem;
      font-weight: 600;
      cursor: pointer;
    }
    .pos-lbl {
      display: block;
      font-size: 0.78rem;
      font-weight: 600;
      color: #334155;
      margin-bottom: 0.25rem;
    }
    .pos-input {
      width: 100%;
      padding: 0.45rem 0.6rem;
      border: 1px solid #cbd5e1;
      border-radius: 0.4rem;
      font-size: 0.85rem;
      background: #fff;
    }
    .pos-grand-total {
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding: 0.75rem 0.85rem;
      background: #f1f5f9;
      border-radius: 0.5rem;
      margin-bottom: 1rem;
      font-size: 0.95rem;
      color: #0f172a;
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
      .pos-modal { max-width: 580px; }
    .pos-lines-wrap {
      display: flex;
      flex-direction: column;
      gap: 0.65rem;
      margin-bottom: 0.9rem;
    }
    .pos-line-card {
      background: #f8fafc;
      border: 1px solid #e2e8f0;
      border-radius: 0.5rem;
      padding: 0.75rem;
    }
    .pos-line-head {
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin-bottom: 0.45rem;
      font-size: 0.8rem;
      color: #0f172a;
    }
    .remove-line-btn {
      background: none;
      border: none;
      color: #dc2626;
      font-size: 0.75rem;
      font-weight: 600;
      cursor: pointer;
    }
    .pos-lbl {
      display: block;
      font-size: 0.78rem;
      font-weight: 600;
      color: #334155;
      margin-bottom: 0.25rem;
    }
    .pos-input {
      width: 100%;
      padding: 0.45rem 0.6rem;
      border: 1px solid #cbd5e1;
      border-radius: 0.4rem;
      font-size: 0.85rem;
      background: #fff;
    }
    .pos-grand-total {
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding: 0.75rem 0.85rem;
      background: #f1f5f9;
      border-radius: 0.5rem;
      margin-bottom: 1rem;
      font-size: 0.95rem;
      color: #0f172a;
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

  posLines: Array<{ variantId: string; quantity: number; unitPrice: number | null }> = [
    { variantId: '', quantity: 1, unitPrice: null },
  ];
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
    this.posLines = [{ variantId: '', quantity: 1, unitPrice: null }];
    this.posCustomerName = 'Walk-in Customer';
    this.posNote = 'Offline / in-store sale';
    this.showPosModal.set(true);
    this.commerceService.getInventory(this.storeSlug).subscribe({
      next: (res) => this.availableSkus.set(res.items),
    });
  }

  addPosLine(): void {
    this.posLines.push({ variantId: '', quantity: 1, unitPrice: null });
  }

  removePosLine(index: number): void {
    if (this.posLines.length > 1) {
      this.posLines.splice(index, 1);
    }
  }

  onPosSkuChange(
    line: { variantId: string; quantity: number; unitPrice: number | null },
    variantId: string
  ): void {
    const sku = this.availableSkus().find((s) => s.variantId === variantId);
    line.unitPrice = sku ? sku.price : null;
  }

  posTotal(): number {
    return this.posLines.reduce((sum, l) => {
      const unit = l.unitPrice ?? (this.availableSkus().find((s) => s.variantId === l.variantId)?.price || 0);
      return sum + Number(unit || 0) * Math.max(Number(l.quantity || 0), 0);
    }, 0);
  }

  isPosValid(): boolean {
    return (
      this.posLines.length > 0 &&
      this.posLines.every((l) => !!l.variantId && Number(l.quantity) >= 1)
    );
  }

  submitPosSale(): void {
    if (!this.isPosValid()) return;
    this.posSaving.set(true);
    this.posError.set(null);
    this.commerceService
      .recordOfflineSale(this.storeSlug, {
        customerName: this.posCustomerName.trim() || 'Walk-in Customer',
        items: this.posLines.map((l) => ({
          variantId: l.variantId,
          quantity: Number(l.quantity),
          unitPriceOverride: l.unitPrice,
        })),
        note: this.posNote || undefined,
      })
      .subscribe({
        next: (order) => {
          this.posSaving.set(false);
          this.showPosModal.set(false);
          this.selectedOrder.set(order);
          this.loadOrders();
        },
        error: (err) => {
          this.posSaving.set(false);
          this.posError.set(err?.error?.detail || 'Failed to record offline sale.');
        },
      });
  }

  printReceipt(order: Order): void {
    const win = window.open('', '_blank', 'width=440,height=680');
    if (!win) return;
    const esc = (s: string | null | undefined) =>
      String(s || '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
    const symbol = this.tenantContext.currencySymbol();
    const storeTitle = esc(this.tenantContext.currentTenant()?.name || this.storeSlug);
    const rowsHtml = order.items
      .map(
        (it) => `
          <tr>
            <td>${esc(it.productName)}<br><small>${esc(it.variantName)} (${esc(it.sku)})</small></td>
            <td style="text-align:center;">${it.quantity}</td>
            <td style="text-align:right;">${esc(symbol)}${Number(it.lineTotal).toFixed(2)}</td>
          </tr>`
      )
      .join('');
    win.document.write(`<!doctype html>
      <html>
        <head>
          <title>Receipt ${esc(order.orderNumber)}</title>
          <style>
            body { font-family: system-ui, -apple-system, sans-serif; padding: 24px; color: #0f172a; }
            h2 { margin: 0 0 4px; }
            .meta { font-size: 12px; color: #475569; margin-bottom: 16px; }
            table { width: 100%; border-collapse: collapse; margin: 16px 0; font-size: 13px; }
            th, td { border-bottom: 1px solid #e2e8f0; padding: 8px 4px; text-align: left; }
            .total { font-size: 16px; font-weight: 700; display: flex; justify-content: space-between; margin-top: 12px; }
            @media print { button { display: none; } }
          </style>
        </head>
        <body>
          <h2>${storeTitle}</h2>
          <div class="meta">
            Order: <strong>${esc(order.orderNumber)}</strong> · ${esc(order.status.toUpperCase())}<br>
            Customer: ${esc(order.customerName)} (${esc(order.customerEmail)})<br>
            Date: ${esc(new Date(order.createdAt).toLocaleString())}
          </div>
          <table>
            <thead><tr><th>Item</th><th style="text-align:center;">Qty</th><th style="text-align:right;">Amount</th></tr></thead>
            <tbody>${rowsHtml}</tbody>
          </table>
          <div class="total"><span>Total Paid</span><span>${esc(symbol)}${Number(order.totalAmount).toFixed(2)}</span></div>
          <p class="meta" style="margin-top:20px;">Thank you for shopping with ${storeTitle}!</p>
          <button id="print-receipt-btn" type="button">Print Receipt</button>
        </body>
      </html>`);
    win.document.close();
    const printBtn = win.document.getElementById('print-receipt-btn');
    if (printBtn) {
      printBtn.addEventListener('click', () => win.print());
    }
    win.focus();
    win.print();
  }
}
