import { Component, OnInit, inject, signal } from "@angular/core";
import { CommonModule } from "@angular/common";
import { ActivatedRoute, RouterLink } from "@angular/router";
import { FormsModule } from "@angular/forms";
import { CommerceAdminService } from "../../core/services/commerce-admin.service";
import {
  InventoryImportResult,
  InventoryMovement,
  InventorySkuItem,
  InventorySummary,
} from "../../core/models/commerce.models";

@Component({
  selector: "app-store-admin-inventory-list",
  standalone: true,
  imports: [CommonModule, FormsModule, RouterLink],
  template: `
    <div class="page-header">
      <div>
        <h1 class="page-title">Inventory Management</h1>
        <p class="page-subtitle">
          Real-time SKU stock levels, low-stock alerts, and audit ledger for
          {{ storeSlug }}.
        </p>
      </div>
      <div class="header-actions">
        <button type="button" class="btn btn-secondary" (click)="exportCsv()">
          ⬆ Export CSV
        </button>
        <label class="btn btn-primary" style="cursor: pointer;">
          ⬇ Bulk Import CSV
          <input
            type="file"
            accept=".csv,text/csv"
            hidden
            (change)="onImportCsvSelected($event)"
          />
        </label>
        <button
          type="button"
          class="btn btn-secondary"
          (click)="loadInventory()"
        >
          ↻ Refresh
        </button>
      </div>
    </div>

    @if (csvMessage()) {
      <div class="csv-banner success">{{ csvMessage() }}</div>
    }
    @if (csvError()) {
      <div class="csv-banner error">
        <span>{{ csvError() }}</span>
        <a [routerLink]="['/admin', storeSlug, 'billing']" class="upgrade-link"
          >Upgrade Plan →</a
        >
      </div>
    }

    <!-- KPI Cards -->
    @if (summary(); as s) {
      <div class="kpi-grid">
        <div class="kpi-card">
          <span class="kpi-label">Total SKUs</span>
          <strong class="kpi-value">{{ s.totalSkus }}</strong>
        </div>
        <div class="kpi-card">
          <span class="kpi-label">Units in Stock</span>
          <strong class="kpi-value">{{ s.totalUnits }}</strong>
        </div>
        <div class="kpi-card kpi-warn">
          <span class="kpi-label">Low Stock SKUs</span>
          <strong class="kpi-value">{{ s.lowStockCount }}</strong>
        </div>
        <div class="kpi-card kpi-danger">
          <span class="kpi-label">Out of Stock</span>
          <strong class="kpi-value">{{ s.outOfStockCount }}</strong>
        </div>
      </div>
    }

    <!-- Filter & Search -->
    <div class="toolbar-card">
      <div class="filter-tabs">
        <button
          type="button"
          class="tab-btn"
          [class.active]="statusFilter() === 'all'"
          (click)="setStatusFilter('all')"
        >
          All SKUs
        </button>
        <button
          type="button"
          class="tab-btn"
          [class.active]="statusFilter() === 'low_stock'"
          (click)="setStatusFilter('low_stock')"
        >
          ⚠️ Low Stock
        </button>
        <button
          type="button"
          class="tab-btn"
          [class.active]="statusFilter() === 'out_of_stock'"
          (click)="setStatusFilter('out_of_stock')"
        >
          🚫 Out of Stock
        </button>
      </div>

      <input
        type="text"
        class="search-input"
        placeholder="Search by product, variant, or SKU..."
        [(ngModel)]="searchTerm"
        (input)="loadInventory()"
      />
    </div>

    <!-- Inventory Table -->
    <div class="card table-card">
      @if (isLoading()) {
        <div class="loading-box">Loading inventory...</div>
      } @else if (!summary()?.items?.length) {
        <div class="empty-box">
          <h3>No SKUs match your filter</h3>
          <p>Create products with variants or adjust your filter criteria.</p>
        </div>
      } @else {
        <table class="data-table">
          <thead>
            <tr>
              <th>Product / Variant</th>
              <th>SKU</th>
              <th>Price</th>
              <th>On Hand</th>
              <th>Alert Threshold</th>
              <th>Status</th>
              <th style="text-align: right;">Actions</th>
            </tr>
          </thead>
          <tbody>
            @for (item of summary()!.items; track item.variantId) {
              <tr>
                <td>
                  <div class="prod-name">{{ item.productName }}</div>
                  <div class="var-name">{{ item.variantName }}</div>
                </td>
                <td>
                  <code class="sku-code">{{ item.sku }}</code>
                </td>
                <td>\${{ item.price | number: "1.2-2" }}</td>
                <td>
                  <strong>{{ item.inventoryQuantity }}</strong>
                </td>
                <td>{{ item.lowStockThreshold }}</td>
                <td>
                  <span
                    class="status-badge"
                    [class.in-stock]="item.stockStatus === 'in_stock'"
                    [class.low-stock]="item.stockStatus === 'low_stock'"
                    [class.out-of-stock]="item.stockStatus === 'out_of_stock'"
                  >
                    {{
                      item.stockStatus === "in_stock"
                        ? "In Stock"
                        : item.stockStatus === "low_stock"
                          ? "Low Stock"
                          : "Out of Stock"
                    }}
                  </span>
                </td>
                <td style="text-align: right;">
                  <div class="action-btns">
                    <button
                      type="button"
                      class="btn btn-primary btn-xs"
                      (click)="openAdjustModal(item)"
                    >
                      ± Adjust
                    </button>
                    <button
                      type="button"
                      class="btn btn-secondary btn-xs"
                      (click)="openHistoryModal(item)"
                    >
                      📜 Ledger
                    </button>
                  </div>
                </td>
              </tr>
            }
          </tbody>
        </table>
      }
    </div>

    <!-- Adjust Stock Modal -->
    @if (selectedSku()) {
      <div class="modal-backdrop" (click)="closeModals()"></div>
      <div class="modal-dialog">
        @if (modalMode() === "adjust") {
          <div class="modal-header">
            <h3>Adjust Stock — {{ selectedSku()!.sku }}</h3>
            <button type="button" class="close-btn" (click)="closeModals()">
              ✕
            </button>
          </div>
          <p class="modal-sub">
            {{ selectedSku()!.productName }} ({{ selectedSku()!.variantName }})
            · Current:
            <strong>{{ selectedSku()!.inventoryQuantity }}</strong>
          </p>

          @if (modalError()) {
            <div class="alert-error">{{ modalError() }}</div>
          }

          <div class="form-group">
            <label>Movement Type</label>
            <select [(ngModel)]="adjustType">
              <option value="restock">Restock (Add Units)</option>
              <option value="manual_adjustment">
                Manual Count / Adjustment
              </option>
              <option value="return">Customer Return (+)</option>
              <option value="damage">Damaged / Shrinkage (-)</option>
            </select>
          </div>

          <div class="form-row">
            <div class="form-group">
              <label>Quantity Change (+/-)</label>
              <input
                type="number"
                [(ngModel)]="adjustDelta"
                placeholder="e.g. 20 or -2"
              />
            </div>
            <div class="form-group">
              <label>Low Stock Threshold</label>
              <input type="number" min="0" [(ngModel)]="adjustThreshold" />
            </div>
          </div>

          <div class="form-group">
            <label>Reason / Note</label>
            <input
              type="text"
              [(ngModel)]="adjustNote"
              placeholder="e.g. Supplier PO #104"
            />
          </div>

          <div class="modal-actions">
            <button
              type="button"
              class="btn btn-secondary"
              (click)="closeModals()"
            >
              Cancel
            </button>
            <button
              type="button"
              class="btn btn-primary"
              [disabled]="isSaving()"
              (click)="submitAdjustment()"
            >
              {{ isSaving() ? "Saving..." : "Apply Adjustment" }}
            </button>
          </div>
        } @else if (modalMode() === "history") {
          <div class="modal-header">
            <h3>Stock Ledger — {{ selectedSku()!.sku }}</h3>
            <button type="button" class="close-btn" (click)="closeModals()">
              ✕
            </button>
          </div>
          <p class="modal-sub">
            {{ selectedSku()!.productName }} ({{ selectedSku()!.variantName }})
          </p>

          @if (movementsLoading()) {
            <p>Loading ledger...</p>
          } @else if (movements().length === 0) {
            <p class="modal-sub">
              No stock movements recorded yet for this SKU.
            </p>
          } @else {
            <div class="ledger-list">
              @for (m of movements(); track m.id) {
                <div class="ledger-row">
                  <div>
                    <span class="mov-type">{{ m.movementType }}</span>
                    @if (m.referenceId) {
                      <span class="mov-ref"> · {{ m.referenceId }}</span>
                    }
                    <div class="mov-note">{{ m.note || "No note" }}</div>
                    <div class="mov-date">
                      {{ m.createdAt | date: "short" }}
                    </div>
                  </div>
                  <div class="mov-qty">
                    <span
                      [class.pos]="m.quantityDelta > 0"
                      [class.neg]="m.quantityDelta < 0"
                    >
                      {{ m.quantityDelta > 0 ? "+" : "" }}{{ m.quantityDelta }}
                    </span>
                    <small
                      >{{ m.previousQuantity }} → {{ m.newQuantity }}</small
                    >
                  </div>
                </div>
              }
            </div>
          }
        }
      </div>
    }
  `,
  styles: [
    `
      .page-header {
        display: flex;
        justify-content: space-between;
        align-items: center;
        margin-bottom: 1.5rem;
      }
      .page-title {
        margin: 0;
        font-size: 1.5rem;
        color: #0f172a;
      }
      .page-subtitle {
        margin: 0.25rem 0 0;
        color: #64748b;
        font-size: 0.875rem;
      }
      .kpi-grid {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
        gap: 1rem;
        margin-bottom: 1.25rem;
      }
      .kpi-card {
        background: #ffffff;
        border: 1px solid #e2e8f0;
        border-radius: 0.75rem;
        padding: 1rem 1.25rem;
        display: flex;
        flex-direction: column;
        gap: 0.25rem;
      }
      .kpi-warn {
        border-left: 4px solid #f59e0b;
      }
      .kpi-danger {
        border-left: 4px solid #ef4444;
      }
      .kpi-label {
        font-size: 0.75rem;
        font-weight: 600;
        color: #64748b;
        text-transform: uppercase;
      }
      .kpi-value {
        font-size: 1.5rem;
        color: #0f172a;
      }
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
      .filter-tabs {
        display: flex;
        gap: 0.5rem;
      }
      .tab-btn {
        padding: 0.4rem 0.85rem;
        border-radius: 9999px;
        border: 1px solid #e2e8f0;
        background: #f8fafc;
        font-size: 0.8125rem;
        font-weight: 600;
        cursor: pointer;
        color: #475569;
      }
      .tab-btn.active {
        background: #0f172a;
        color: #ffffff;
        border-color: #0f172a;
      }
      .search-input {
        padding: 0.45rem 0.75rem;
        border: 1px solid #cbd5e1;
        border-radius: 0.5rem;
        min-width: 260px;
        font-size: 0.875rem;
      }
      .table-card {
        background: #ffffff;
        border: 1px solid #e2e8f0;
        border-radius: 0.75rem;
        overflow-x: auto;
      }
      .data-table {
        width: 100%;
        border-collapse: collapse;
      }
      .data-table th,
      .data-table td {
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
      .prod-name {
        font-weight: 600;
        color: #0f172a;
      }
      .var-name {
        font-size: 0.75rem;
        color: #64748b;
      }
      .sku-code {
        background: #f1f5f9;
        padding: 0.15rem 0.4rem;
        border-radius: 0.25rem;
        font-size: 0.8rem;
      }
      .status-badge {
        padding: 0.2rem 0.6rem;
        border-radius: 9999px;
        font-size: 0.75rem;
        font-weight: 700;
      }
      .status-badge.in-stock {
        background: #dcfce7;
        color: #166534;
      }
      .status-badge.low-stock {
        background: #fef3c7;
        color: #92400e;
      }
      .status-badge.out-of-stock {
        background: #fee2e2;
        color: #991b1b;
      }
      .action-btns {
        display: inline-flex;
        gap: 0.4rem;
      }
      .btn-xs {
        padding: 0.25rem 0.55rem;
        font-size: 0.75rem;
      }
      .loading-box,
      .empty-box {
        padding: 2.5rem;
        text-align: center;
        color: #64748b;
      }
      .modal-backdrop {
        position: fixed;
        inset: 0;
        background: rgba(15, 23, 42, 0.45);
        z-index: 90;
      }
      .modal-dialog {
        position: fixed;
        top: 50%;
        left: 50%;
        transform: translate(-50%, -50%);
        width: 92%;
        max-width: 520px;
        background: #ffffff;
        border-radius: 0.875rem;
        padding: 1.5rem;
        z-index: 100;
        max-height: 85vh;
        overflow-y: auto;
        box-shadow: 0 20px 45px rgba(15, 23, 42, 0.2);
      }
      .modal-header {
        display: flex;
        justify-content: space-between;
        align-items: center;
      }
      .modal-header h3 {
        margin: 0;
        font-size: 1.125rem;
      }
      .close-btn {
        background: #f1f5f9;
        border: none;
        width: 28px;
        height: 28px;
        border-radius: 50%;
        cursor: pointer;
      }
      .modal-sub {
        color: #64748b;
        font-size: 0.85rem;
        margin: 0.35rem 0 1rem;
      }
      .form-row {
        display: grid;
        grid-template-columns: 1fr 1fr;
        gap: 0.75rem;
      }
      .form-group {
        display: flex;
        flex-direction: column;
        gap: 0.3rem;
        margin-bottom: 0.875rem;
      }
      .form-group label {
        font-size: 0.8rem;
        font-weight: 600;
        color: #334155;
      }
      .form-group input,
      .form-group select {
        padding: 0.5rem 0.65rem;
        border: 1px solid #cbd5e1;
        border-radius: 0.4rem;
        font-size: 0.875rem;
      }
      .alert-error {
        background: #fef2f2;
        color: #b91c1c;
        padding: 0.65rem;
        border-radius: 0.4rem;
        font-size: 0.8rem;
        margin-bottom: 0.75rem;
      }
      .modal-actions {
        display: flex;
        justify-content: flex-end;
        gap: 0.6rem;
        margin-top: 1rem;
      }
      .ledger-list {
        display: flex;
        flex-direction: column;
        gap: 0.6rem;
      }
      .ledger-row {
        display: flex;
        justify-content: space-between;
        align-items: center;
        padding: 0.65rem 0.75rem;
        background: #f8fafc;
        border-radius: 0.5rem;
        border: 1px solid #e2e8f0;
      }
      .mov-type {
        font-weight: 700;
        font-size: 0.8rem;
        text-transform: uppercase;
        color: #0f172a;
      }
      .mov-ref,
      .mov-date {
        font-size: 0.75rem;
        color: #64748b;
      }
      .mov-note {
        font-size: 0.8rem;
        color: #334155;
      }
      .mov-qty {
        text-align: right;
        display: flex;
        flex-direction: column;
        font-weight: 700;
      }
      .mov-qty .pos {
        color: #16a34a;
      }
      .mov-qty .neg {
        color: #dc2626;
      }
      .mov-qty small {
        font-weight: 500;
        color: #64748b;
        font-size: 0.7rem;
      }
      .header-actions {
        display: flex;
        gap: 0.5rem;
        flex-wrap: wrap;
      }
      .csv-banner {
        padding: 0.75rem 1rem;
        border-radius: 0.5rem;
        font-size: 0.875rem;
        margin-bottom: 1rem;
        display: flex;
        justify-content: space-between;
        align-items: center;
        gap: 1rem;
      }
      .csv-banner.success {
        background: #dcfce7;
        color: #166534;
      }
      .csv-banner.error {
        background: #fef2f2;
        color: #b91c1c;
      }
      .upgrade-link {
        font-weight: 700;
        color: #1d4ed8;
        text-decoration: none;
      }
    `,
  ],
})
export class StoreAdminInventoryListComponent implements OnInit {
  private readonly route = inject(ActivatedRoute);
  private readonly commerceService = inject(CommerceAdminService);

  storeSlug = "";
  searchTerm = "";

  readonly summary = signal<InventorySummary | null>(null);
  readonly statusFilter = signal<"all" | "low_stock" | "out_of_stock">("all");
  readonly isLoading = signal(true);

  readonly selectedSku = signal<InventorySkuItem | null>(null);
  readonly modalMode = signal<"adjust" | "history">("adjust");
  readonly movements = signal<InventoryMovement[]>([]);
  readonly movementsLoading = signal(false);
  readonly isSaving = signal(false);
  readonly modalError = signal<string | null>(null);
  readonly csvMessage = signal<string | null>(null);
  readonly csvError = signal<string | null>(null);

  adjustType: "restock" | "manual_adjustment" | "return" | "damage" = "restock";
  adjustDelta = 10;
  adjustThreshold = 5;
  adjustNote = "";

  ngOnInit(): void {
    this.storeSlug =
      this.route.parent?.snapshot.paramMap.get("storeSlug") || "";
    this.loadInventory();
  }

  setStatusFilter(filter: "all" | "low_stock" | "out_of_stock"): void {
    this.statusFilter.set(filter);
    this.loadInventory();
  }

  loadInventory(): void {
    if (!this.storeSlug) return;
    this.isLoading.set(true);
    this.commerceService
      .getInventory(this.storeSlug, this.statusFilter(), this.searchTerm)
      .subscribe({
        next: (res) => {
          this.summary.set(res);
          this.isLoading.set(false);
        },
        error: () => this.isLoading.set(false),
      });
  }

  openAdjustModal(item: InventorySkuItem): void {
    this.selectedSku.set(item);
    this.modalMode.set("adjust");
    this.modalError.set(null);
    this.adjustType = "restock";
    this.adjustDelta = 10;
    this.adjustThreshold = item.lowStockThreshold;
    this.adjustNote = "";
  }

  openHistoryModal(item: InventorySkuItem): void {
    this.selectedSku.set(item);
    this.modalMode.set("history");
    this.movementsLoading.set(true);
    this.commerceService
      .getSkuMovements(this.storeSlug, item.variantId)
      .subscribe({
        next: (list) => {
          this.movements.set(list);
          this.movementsLoading.set(false);
        },
        error: () => this.movementsLoading.set(false),
      });
  }

  closeModals(): void {
    this.selectedSku.set(null);
  }

  submitAdjustment(): void {
    const sku = this.selectedSku();
    if (!sku) return;
    this.isSaving.set(true);
    this.modalError.set(null);

    const delta =
      this.adjustType === "damage" && this.adjustDelta > 0
        ? -this.adjustDelta
        : this.adjustDelta;

    this.commerceService
      .adjustInventory(this.storeSlug, sku.variantId, {
        movementType: this.adjustType,
        quantityDelta: delta,
        lowStockThreshold: this.adjustThreshold,
        note: this.adjustNote || undefined,
      })
      .subscribe({
        next: () => {
          this.isSaving.set(false);
          this.closeModals();
          this.loadInventory();
        },
        error: (err) => {
          this.isSaving.set(false);
          this.modalError.set(
            err?.error?.detail || "Failed to adjust inventory.",
          );
        },
      });
  }

  exportCsv(): void {
    this.csvMessage.set(null);
    this.csvError.set(null);
    this.commerceService.exportInventoryCsv(this.storeSlug).subscribe({
      next: (blob) => {
        const url = window.URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `${this.storeSlug}-inventory.csv`;
        a.click();
        window.URL.revokeObjectURL(url);
      },
      error: (err) => {
        this.csvError.set(err?.error?.detail || "Failed to export CSV.");
      },
    });
  }

  onImportCsvSelected(event: Event): void {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    input.value = "";
    if (!file) return;

    this.csvMessage.set(null);
    this.csvError.set(null);
    this.commerceService.importInventoryCsv(this.storeSlug, file).subscribe({
      next: (res: InventoryImportResult) => {
        const errSuffix = res.errors.length ? ` (${res.errors[0]})` : "";
        this.csvMessage.set(
          `✓ CSV Import complete: ${res.updatedCount} SKU(s) updated, ${res.skippedCount} skipped.${errSuffix}`,
        );
        this.loadInventory();
      },
      error: (err) => {
        this.csvError.set(err?.error?.detail || "CSV import failed.");
      },
    });
  }
}
