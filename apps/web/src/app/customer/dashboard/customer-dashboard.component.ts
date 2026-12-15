import { Component, OnInit, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { RouterLink } from '@angular/router';
import { AuthService } from '../../core/services/auth.service';
import { CommerceAdminService } from '../../core/services/commerce-admin.service';
import { Order } from '../../core/models/commerce.models';
import { PageHeaderComponent } from '../../shared/components/page-header/page-header.component';
import { EmptyStateComponent } from '../../shared/components/empty-state/empty-state.component';
import { StoreCurrencyPipe } from '../../shared/pipes/store-currency.pipe';

@Component({
  selector: 'app-customer-dashboard',
  standalone: true,
  imports: [CommonModule, RouterLink, PageHeaderComponent, EmptyStateComponent, StoreCurrencyPipe],
  template: `
    <app-page-header
      title="My Account Overview"
      subtitle="Manage your profile, store memberships, and orders"
    ></app-page-header>

    <div class="dashboard-grid">
      <div class="card profile-card">
        <h3 class="card-title">Personal Profile</h3>
        <div class="info-row">
          <span class="label">Display Name:</span>
          <span class="value">{{ authService.currentUser()?.displayName }}</span>
        </div>
        <div class="info-row">
          <span class="label">Email:</span>
          <span class="value">{{ authService.currentUser()?.email }}</span>
        </div>
        <div class="info-row">
          <span class="label">Account ID:</span>
          <span class="value code-font">{{ authService.currentUser()?.id }}</span>
        </div>
      </div>

      <div class="card memberships-card">
        <h3 class="card-title">Store Memberships</h3>
        @if (authService.currentUser()?.memberships?.length) {
          <div class="memberships-list">
            @for (m of authService.currentUser()?.memberships; track m.storeId) {
              <div class="membership-item">
                <div>
                  <span class="store-name">{{ m.storeName || m.storeSlug }}</span>
                  <span class="store-slug">({{ m.storeSlug }})</span>
                </div>
                <div class="membership-badge">
                  <span class="badge badge-primary">{{ m.role }}</span>
                  <a routerLink="/" [queryParams]="{ store: m.storeSlug }" class="btn btn-secondary btn-xs">
                    🛍️ Storefront
                  </a>
                  @if (m.role === 'store_admin' || m.role === 'store_staff') {
                    <a [routerLink]="['/admin', m.storeSlug]" class="btn btn-secondary btn-xs">
                      Admin
                    </a>
                  }
                </div>
              </div>
            }
          </div>
        } @else {
          <app-empty-state
            icon="🏪"
            title="No store memberships"
            description="You do not currently belong to any specific store customer lists."
          ></app-empty-state>
        }
      </div>
    </div>

    <div class="card orders-card" style="margin-top: 1.5rem;">
      <h3 class="card-title">My Store Orders</h3>
      @if (ordersLoading()) {
        <p class="label">Loading your orders...</p>
      } @else if (orders().length === 0) {
        <app-empty-state
          icon="🛍️"
          title="No orders yet"
          description="Orders you place in this store will appear here."
        ></app-empty-state>
      } @else {
        <div class="memberships-list">
          @for (order of orders(); track order.id) {
            <div class="membership-item">
              <div>
                <a [routerLink]="['/orders', order.orderNumber]" class="store-name">
                  {{ order.orderNumber }}
                </a>
                <span class="store-slug">{{ order.items.length }} item(s) · {{ order.createdAt | date:'mediumDate' }}</span>
              </div>
              <div class="membership-badge">
                <span class="badge badge-primary">{{ order.status | uppercase }}</span>
                <strong>{{ order.totalAmount | storeCurrency: order.currency }}</strong>
              </div>
            </div>
          }
        </div>
      }
    </div>
  `,
  styles: [`
    .dashboard-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(min(300px, 100%), 1fr));
      gap: 1.25rem;
    }
    .card-title {
      font-size: 1.125rem;
      font-weight: 600;
      margin-bottom: 1.25rem;
      padding-bottom: 0.5rem;
      border-bottom: 1px solid var(--border);
    }
    .info-row {
      display: flex;
      justify-content: space-between;
      flex-wrap: wrap;
      gap: 0.35rem;
      padding: 0.5rem 0;
      font-size: 0.875rem;
    }
    .label {
      color: var(--text-muted);
    }
    .value {
      font-weight: 500;
    }
    .code-font {
      font-family: monospace;
      font-size: 0.75rem;
    }
    .memberships-list {
      display: flex;
      flex-direction: column;
      gap: 0.75rem;
    }
    .membership-item {
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 0.5rem;
      padding: 0.75rem;
      background: var(--bg-main);
      border-radius: var(--radius-sm);
    }
    .store-name {
      font-weight: 600;
      font-size: 0.875rem;
    }
    .store-slug {
      font-size: 0.75rem;
      color: var(--text-muted);
      margin-left: 0.35rem;
    }
    .membership-badge {
      display: flex;
      align-items: center;
      gap: 0.5rem;
    }
    .btn-xs {
      padding: 0.2rem 0.5rem;
      font-size: 0.75rem;
    }
  `]
})
export class CustomerDashboardComponent implements OnInit {
  readonly authService = inject(AuthService);
  private readonly commerceService = inject(CommerceAdminService);

  readonly orders = signal<Order[]>([]);
  readonly ordersLoading = signal(true);

  ngOnInit(): void {
    this.commerceService.listMyOrders().subscribe({
      next: (list) => {
        this.orders.set(list);
        this.ordersLoading.set(false);
      },
      error: () => this.ordersLoading.set(false),
    });
  }
}
