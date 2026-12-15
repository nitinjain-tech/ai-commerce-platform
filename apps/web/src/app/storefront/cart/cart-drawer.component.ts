import { Component, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { Router, RouterLink } from '@angular/router';
import { CartService } from '../../core/services/cart.service';
import { MediaUrlPipe } from '../../shared/pipes/media-url.pipe';
import { StoreCurrencyPipe } from '../../shared/pipes/store-currency.pipe';

@Component({
  selector: 'app-cart-drawer',
  standalone: true,
  imports: [CommonModule, RouterLink, MediaUrlPipe, StoreCurrencyPipe],
  template: `
    @if (cartService.isDrawerOpen()) {
      <div class="drawer-backdrop" (click)="cartService.closeDrawer()"></div>
      <aside class="cart-drawer" role="dialog" aria-label="Shopping Cart">
        <div class="drawer-header">
          <div>
            <h3>Your Cart</h3>
            <span class="item-count">{{ cartService.itemCount() }} item(s)</span>
          </div>
          <button type="button" class="close-btn" (click)="cartService.closeDrawer()">✕</button>
        </div>

        <div class="drawer-body">
          @if (cartService.cart().items.length === 0) {
            <div class="empty-cart">
              <div class="empty-icon">🛒</div>
              <p>Your cart is empty.</p>
              <button type="button" class="btn btn-secondary btn-sm" (click)="cartService.closeDrawer()">
                Continue Shopping
              </button>
            </div>
          } @else {
            <div class="cart-items-list">
              @for (item of cartService.cart().items; track item.id) {
                <div class="cart-item">
                  @if (item.thumbnailUrl && !brokenImages()[item.id]) {
                    <img
                      [src]="item.thumbnailUrl | mediaUrl"
                      [alt]="item.productName"
                      class="item-thumb"
                      (error)="markImageBroken(item.id)"
                    />
                  } @else {
                    <div class="item-thumb item-thumb-placeholder" aria-label="No image">
                      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">
                        <path d="M21 8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16Z" />
                        <path d="m3.3 7 8.7 5 8.7-5" />
                        <path d="M12 22V12" />
                      </svg>
                    </div>
                  }
                  <div class="item-info">
                    <a
                      [routerLink]="['/products', item.productSlug]"
                      (click)="cartService.closeDrawer()"
                      class="item-title"
                    >
                      {{ item.productName }}
                    </a>
                    <span class="item-variant">{{ item.variantName }} · {{ item.sku }}</span>
                    <div class="item-controls">
                      <div class="qty-stepper">
                        <button
                          type="button"
                          [disabled]="cartService.isBusy()"
                          (click)="updateQty(item.id, item.quantity - 1)"
                        >
                          −
                        </button>
                        <span>{{ item.quantity }}</span>
                        <button
                          type="button"
                          [disabled]="cartService.isBusy() || item.quantity >= item.availableStock"
                          (click)="updateQty(item.id, item.quantity + 1)"
                        >
                          +
                        </button>
                      </div>
                      <span class="item-price">{{ item.lineTotal | storeCurrency: cartService.cart().currency }}</span>
                    </div>
                  </div>
                  <button
                    type="button"
                    class="remove-btn"
                    title="Remove item"
                    [disabled]="cartService.isBusy()"
                    (click)="removeItem(item.id)"
                  >
                    🗑️
                  </button>
                </div>
              }
            </div>
          }
        </div>

        @if (cartService.cart().items.length > 0) {
          <div class="drawer-footer">
            <div class="subtotal-row">
              <span>Subtotal</span>
              <strong>{{ cartService.subtotal() | storeCurrency: cartService.cart().currency }}</strong>
            </div>
            <button
              type="button"
              class="btn btn-primary w-full"
              (click)="goToCheckout()"
            >
              Proceed to Checkout →
            </button>
          </div>
        }
      </aside>
    }
  `,
  styles: [`
    .drawer-backdrop {
      position: fixed;
      inset: 0;
      background: rgba(15, 23, 42, 0.45);
      z-index: 90;
    }
    .cart-drawer {
      position: fixed;
      top: 0;
      right: 0;
      bottom: 0;
      width: 100%;
      max-width: 420px;
      background: #ffffff;
      z-index: 100;
      display: flex;
      flex-direction: column;
      box-shadow: -8px 0 30px rgba(15, 23, 42, 0.15);
    }
    .drawer-header {
      padding: 1.25rem 1.5rem;
      border-bottom: 1px solid #e2e8f0;
      display: flex;
      justify-content: space-between;
      align-items: center;
    }
    .drawer-header h3 {
      margin: 0;
      font-size: 1.125rem;
      font-weight: 700;
      color: #0f172a;
    }
    .item-count {
      font-size: 0.8125rem;
      color: #64748b;
    }
    .close-btn {
      background: #f1f5f9;
      border: none;
      width: 32px;
      height: 32px;
      border-radius: 50%;
      cursor: pointer;
      font-size: 0.9rem;
      color: #475569;
    }
    .drawer-body {
      flex: 1;
      overflow-y: auto;
      padding: 1.25rem 1.5rem;
    }
    .empty-cart {
      text-align: center;
      padding: 3rem 1rem;
      color: #64748b;
    }
    .empty-icon {
      font-size: 2.5rem;
      margin-bottom: 0.75rem;
    }
    .cart-items-list {
      display: flex;
      flex-direction: column;
      gap: 1rem;
    }
    .cart-item {
      display: flex;
      gap: 0.875rem;
      padding-bottom: 1rem;
      border-bottom: 1px solid #f1f5f9;
      align-items: flex-start;
    }
    .item-thumb {
      width: 64px;
      height: 64px;
      border-radius: 0.5rem;
      object-fit: cover;
      background: #f8fafc;
      border: 1px solid #e2e8f0;
      flex-shrink: 0;
    }
    .item-thumb-placeholder {
      display: flex;
      align-items: center;
      justify-content: center;
      background: #f1f5f9;
      color: #94a3b8;
    }
    .item-thumb-placeholder svg {
      width: 28px;
      height: 28px;
    }
    .item-info {
      flex: 1;
      display: flex;
      flex-direction: column;
      gap: 0.25rem;
    }
    .item-title {
      font-weight: 600;
      font-size: 0.9rem;
      color: #0f172a;
      text-decoration: none;
    }
    .item-variant {
      font-size: 0.75rem;
      color: #64748b;
    }
    .item-controls {
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin-top: 0.4rem;
    }
    .qty-stepper {
      display: inline-flex;
      align-items: center;
      border: 1px solid #cbd5e1;
      border-radius: 0.375rem;
      overflow: hidden;
    }
    .qty-stepper button {
      background: #f8fafc;
      border: none;
      width: 32px;
      height: 32px;
      cursor: pointer;
      font-weight: 700;
    }
    @media (max-width: 480px) {
      .drawer-header,
      .drawer-body,
      .drawer-footer {
        padding-left: 1rem;
        padding-right: 1rem;
      }
    }
    .qty-stepper span {
      padding: 0 0.5rem;
      font-size: 0.8125rem;
      font-weight: 600;
    }
    .item-price {
      font-weight: 700;
      font-size: 0.9rem;
      color: #0f172a;
    }
    .remove-btn {
      background: none;
      border: none;
      cursor: pointer;
      opacity: 0.65;
      font-size: 0.95rem;
    }
    .remove-btn:hover {
      opacity: 1;
    }
    .drawer-footer {
      padding: 1.25rem 1.5rem;
      border-top: 1px solid #e2e8f0;
      background: #f8fafc;
      display: flex;
      flex-direction: column;
      gap: 0.875rem;
    }
    .subtotal-row {
      display: flex;
      justify-content: space-between;
      align-items: center;
      font-size: 1rem;
      color: #0f172a;
    }
    .w-full {
      width: 100%;
    }
  `],
})
export class CartDrawerComponent {
  readonly cartService = inject(CartService);
  private readonly router = inject(Router);
  readonly brokenImages = signal<Record<string, boolean>>({});

  markImageBroken(itemId: string): void {
    this.brokenImages.update((prev) => ({ ...prev, [itemId]: true }));
  }

  updateQty(itemId: string, qty: number): void {
    this.cartService.updateQuantity(itemId, qty).subscribe();
  }

  removeItem(itemId: string): void {
    this.cartService.removeItem(itemId).subscribe();
  }

  goToCheckout(): void {
    this.cartService.closeDrawer();
    this.router.navigate(['/checkout']);
  }
}
