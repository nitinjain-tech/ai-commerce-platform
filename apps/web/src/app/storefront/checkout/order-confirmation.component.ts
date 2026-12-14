import { Component, OnInit, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { CartService } from '../../core/services/cart.service';
import { Order } from '../../core/models/commerce.models';
import { StoreCurrencyPipe } from '../../shared/pipes/store-currency.pipe';

@Component({
  selector: 'app-order-confirmation',
  standalone: true,
  imports: [CommonModule, RouterLink, StoreCurrencyPipe],
  template: `
    <div class="confirm-container">
      @if (isLoading()) {
        <div class="card">Loading order details...</div>
      } @else {
        @if (order(); as o) {
          <div class="card receipt-card">
            <div class="receipt-badge">✅ Order Placed</div>
            <h1>Thank you, {{ o.customerName }}!</h1>
            <p class="subtitle">
              Order <strong>{{ o.orderNumber }}</strong> has been received and inventory has been reserved.
            </p>

            <div class="status-pill">Status: {{ o.status | uppercase }}</div>

            @if (o.carrier || o.trackingNumber) {
              <div class="tracking-box">
                <strong>🚚 Shipment Tracking</strong>
                <div>
                  {{ o.carrier || 'Carrier' }} — <code>{{ o.trackingNumber || 'Assigned' }}</code>
                  @if (o.trackingUrl) {
                    · <a [href]="o.trackingUrl" target="_blank" rel="noopener noreferrer">Track Package ↗</a>
                  }
                </div>
              </div>
            }

            <div class="items-box">
              <h3>Items</h3>
              @for (item of o.items; track item.id) {
                <div class="item-row">
                  <div>
                    <div class="item-name">{{ item.productName }}</div>
                    <div class="item-sub">{{ item.variantName }} ({{ item.sku }}) × {{ item.quantity }}</div>
                  </div>
                  <div class="item-total">{{ item.lineTotal | storeCurrency: o.currency }}</div>
                </div>
              }
              <div class="total-row">
                <span>Total Paid</span>
                <strong>{{ o.totalAmount | storeCurrency: o.currency }}</strong>
              </div>
            </div>

            <div class="actions">
              <a routerLink="/" class="btn btn-primary">Continue Shopping</a>
              <a routerLink="/account" class="btn btn-secondary">View My Orders</a>
            </div>
          </div>
        } @else {
          <div class="card">
            <h2>{{ accessDenied() ? 'Order Access Restricted' : 'Order not found' }}</h2>
            <p class="subtitle">
              {{
                accessDenied()
                  ? 'Please sign in to the customer account used for this order or open this link from the device where you placed the order.'
                  : 'We could not find an order matching that reference in this store.'
              }}
            </p>
            <div class="actions">
              @if (accessDenied()) {
                <a routerLink="/login" class="btn btn-primary">Sign In</a>
              }
              <a routerLink="/" class="btn btn-secondary">Back to Storefront</a>
            </div>
          </div>
        }
      }
    </div>
  `,
  styles: [`
    .confirm-container {
      max-width: 720px;
      margin: 2rem auto;
    }
    .card {
      background: #ffffff;
      border: 1px solid #e2e8f0;
      border-radius: 1rem;
      padding: 2rem;
    }
    .receipt-badge {
      display: inline-block;
      background: #dcfce7;
      color: #166534;
      font-weight: 700;
      font-size: 0.8125rem;
      padding: 0.3rem 0.75rem;
      border-radius: 9999px;
      margin-bottom: 1rem;
    }
    h1 {
      margin: 0 0 0.5rem;
      color: #0f172a;
    }
    .subtitle {
      color: #475569;
      margin-bottom: 1rem;
    }
    .status-pill {
      display: inline-block;
      background: #eff6ff;
      color: #1d4ed8;
      font-weight: 700;
      font-size: 0.75rem;
      padding: 0.25rem 0.65rem;
      border-radius: 0.375rem;
      margin-bottom: 1.5rem;
    }
    .tracking-box {
      background: #f0fdf4;
      border: 1px solid #bbf7d0;
      border-radius: 0.5rem;
      padding: 0.75rem 1rem;
      margin-bottom: 1.25rem;
      font-size: 0.875rem;
      color: #14532d;
      display: flex;
      flex-direction: column;
      gap: 0.25rem;
    }
    .items-box {
      border-top: 1px solid #e2e8f0;
      padding-top: 1rem;
      margin-bottom: 1.5rem;
    }
    .item-row {
      display: flex;
      justify-content: space-between;
      padding: 0.6rem 0;
      border-bottom: 1px solid #f1f5f9;
    }
    .item-name {
      font-weight: 600;
      color: #0f172a;
    }
    .item-sub {
      font-size: 0.8rem;
      color: #64748b;
    }
    .item-total {
      font-weight: 600;
    }
    .total-row {
      display: flex;
      justify-content: space-between;
      padding-top: 1rem;
      font-size: 1.125rem;
      color: #0f172a;
    }
    .actions {
      display: flex;
      gap: 0.75rem;
      flex-wrap: wrap;
    }
    @media (max-width: 640px) {
      .item-row {
        flex-direction: column;
        gap: 0.25rem;
      }
    }
  `],
})
export class OrderConfirmationComponent implements OnInit {
  private readonly route = inject(ActivatedRoute);
  private readonly cartService = inject(CartService);

  readonly isLoading = signal(true);
  readonly order = signal<Order | null>(null);
  readonly accessDenied = signal(false);

  ngOnInit(): void {
    const orderNumber = this.route.snapshot.paramMap.get('orderNumber');
    if (orderNumber) {
      this.cartService.getOrderByNumber(orderNumber).subscribe({
        next: (o) => {
          this.order.set(o);
          this.isLoading.set(false);
        },
        error: (err) => {
          if (err?.status === 401 || err?.status === 403) {
            this.accessDenied.set(true);
          }
          this.isLoading.set(false);
        },
      });
    } else {
      this.isLoading.set(false);
    }
  }
}
