import { Component, OnInit, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { ActivatedRoute } from '@angular/router';
import { FormsModule } from '@angular/forms';
import { CommerceAdminService } from '../../core/services/commerce-admin.service';
import { StoreCustomer } from '../../core/models/commerce.models';
import { StoreCurrencyPipe } from '../../shared/pipes/store-currency.pipe';

@Component({
  selector: 'app-store-admin-customer-list',
  standalone: true,
  imports: [CommonModule, FormsModule, StoreCurrencyPipe],
  template: `
    <div class="page-header">
      <div>
        <h1 class="page-title">Store Customers</h1>
        <p class="page-subtitle">
          Registered shoppers and guest buyers isolated to {{ storeSlug }}.
        </p>
      </div>
      <button type="button" class="btn btn-secondary" (click)="loadCustomers()">↻ Refresh</button>
    </div>

    <div class="toolbar-card">
      <input
        type="text"
        class="search-input"
        placeholder="Search customer name or email..."
        [(ngModel)]="searchTerm"
        (input)="loadCustomers()"
      />
      <span class="count-label">{{ customers().length }} customer(s)</span>
    </div>

    <div class="card table-card">
      @if (isLoading()) {
        <div class="empty-box">Loading customers...</div>
      } @else if (customers().length === 0) {
        <div class="empty-box">
          <h3>No customers yet</h3>
          <p>Customers who register or place orders in {{ storeSlug }} will appear here.</p>
        </div>
      } @else {
        <table class="data-table">
          <thead>
            <tr>
              <th>Customer</th>
              <th>Role / Type</th>
              <th>Orders</th>
              <th>Total Spent</th>
              <th>Last Order</th>
              <th>Joined</th>
            </tr>
          </thead>
          <tbody>
            @for (c of customers(); track c.email) {
              <tr>
                <td>
                  <div class="cust-name">{{ c.displayName }}</div>
                  <div class="cust-email">{{ c.email }}</div>
                </td>
                <td>
                  <span class="role-badge">{{ c.role }}</span>
                </td>
                <td><strong>{{ c.ordersCount }}</strong></td>
                <td><strong>{{ c.totalSpent | storeCurrency }}</strong></td>
                <td>{{ c.lastOrderAt ? (c.lastOrderAt | date:'mediumDate') : '—' }}</td>
                <td>{{ c.joinedAt ? (c.joinedAt | date:'mediumDate') : '—' }}</td>
              </tr>
            }
          </tbody>
        </table>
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
    .toolbar-card {
      background: #ffffff;
      border: 1px solid #e2e8f0;
      border-radius: 0.75rem;
      padding: 0.875rem 1rem;
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 0.75rem;
      margin-bottom: 1.25rem;
    }
    .search-input {
      padding: 0.45rem 0.75rem;
      border: 1px solid #cbd5e1;
      border-radius: 0.5rem;
      min-width: 240px;
      flex: 1;
      max-width: 320px;
      font-size: 0.875rem;
    }
    .count-label { font-size: 0.8125rem; color: #64748b; font-weight: 600; }
    .table-card {
      background: #ffffff;
      border: 1px solid #e2e8f0;
      border-radius: 0.75rem;
      overflow-x: auto;
      -webkit-overflow-scrolling: touch;
    }
    .data-table { width: 100%; min-width: 560px; border-collapse: collapse; }
    @media (max-width: 640px) {
      .search-input {
        min-width: 0;
        max-width: 100%;
        width: 100%;
      }
    }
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
    .role-badge {
      padding: 0.2rem 0.55rem;
      border-radius: 9999px;
      background: #eff6ff;
      color: #1d4ed8;
      font-size: 0.75rem;
      font-weight: 600;
    }
    .empty-box { padding: 2.5rem; text-align: center; color: #64748b; }
  `],
})
export class StoreAdminCustomerListComponent implements OnInit {
  private readonly route = inject(ActivatedRoute);
  private readonly commerceService = inject(CommerceAdminService);

  storeSlug = '';
  searchTerm = '';
  readonly customers = signal<StoreCustomer[]>([]);
  readonly isLoading = signal(true);

  ngOnInit(): void {
    this.storeSlug = this.route.parent?.snapshot.paramMap.get('storeSlug') || '';
    this.loadCustomers();
  }

  loadCustomers(): void {
    if (!this.storeSlug) return;
    this.isLoading.set(true);
    this.commerceService.listStoreCustomers(this.storeSlug, this.searchTerm).subscribe({
      next: (list) => {
        this.customers.set(list);
        this.isLoading.set(false);
      },
      error: () => this.isLoading.set(false),
    });
  }
}
