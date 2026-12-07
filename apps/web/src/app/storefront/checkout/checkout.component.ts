import { Component, OnInit, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormBuilder, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { CartService } from '../../core/services/cart.service';
import { AuthService } from '../../core/services/auth.service';
import { StoreCurrencyPipe } from '../../shared/pipes/store-currency.pipe';

@Component({
  selector: 'app-checkout',
  standalone: true,
  imports: [CommonModule, ReactiveFormsModule, RouterLink, StoreCurrencyPipe],
  template: `
    <div class="checkout-container">
      <div class="page-head">
        <a routerLink="/" class="back-link">← Continue Shopping</a>
        <h1>Checkout</h1>
      </div>

      @if (cartService.cart().items.length === 0) {
        <div class="empty-card">
          <h3>Your cart is empty</h3>
          <p>Add items to your cart before checking out.</p>
          <a routerLink="/" class="btn btn-primary">Browse Products</a>
        </div>
      } @else {
        <div class="checkout-grid">
          <form [formGroup]="form" (ngSubmit)="onSubmit()" class="card form-card">
            <h2>Contact & Shipping</h2>

            @if (errorMessage()) {
              <div class="alert-error">{{ errorMessage() }}</div>
            }

            <div class="form-row">
              <div class="form-group">
                <label>Full Name *</label>
                <input type="text" formControlName="customerName" placeholder="Jane Shopper" />
              </div>
              <div class="form-group">
                <label>Email Address *</label>
                <input type="email" formControlName="customerEmail" placeholder="jane@example.com" />
              </div>
            </div>

            <div class="form-group">
              <label>Address Line 1 *</label>
              <input type="text" formControlName="line1" placeholder="123 Main Street" />
            </div>

            <div class="form-group">
              <label>Address Line 2 (Optional)</label>
              <input type="text" formControlName="line2" placeholder="Apt 4B" />
            </div>

            <div class="form-row">
              <div class="form-group">
                <label>City *</label>
                <input type="text" formControlName="city" placeholder="Austin" />
              </div>
              <div class="form-group">
                <label>State / Region</label>
                <input type="text" formControlName="state" placeholder="TX" />
              </div>
            </div>

            <div class="form-row">
              <div class="form-group">
                <label>Postal Code *</label>
                <input type="text" formControlName="postalCode" placeholder="78701" />
              </div>
              <div class="form-group">
                <label>Country *</label>
                <input type="text" formControlName="country" placeholder="US" />
              </div>
            </div>

            <div class="form-group">
              <label>Order Notes (Optional)</label>
              <textarea formControlName="notes" rows="2" placeholder="Delivery instructions..."></textarea>
            </div>

            <button
              type="submit"
              class="btn btn-primary w-full"
              [disabled]="form.invalid || cartService.isBusy()"
            >
              {{ cartService.isBusy() ? 'Placing Order...' : 'Place Order' }}
            </button>
          </form>

          <aside class="card summary-card">
            <h2>Order Summary</h2>
            <div class="summary-items">
              @for (item of cartService.cart().items; track item.id) {
                <div class="summary-item">
                  <div>
                    <div class="s-name">{{ item.productName }}</div>
                    <div class="s-meta">{{ item.variantName }} × {{ item.quantity }}</div>
                  </div>
                  <div class="s-price">{{ item.lineTotal | storeCurrency: cartService.cart().currency }}</div>
                </div>
              }
            </div>
            <div class="summary-divider"></div>
            <div class="summary-total">
              <span>Total</span>
              <strong>{{ cartService.subtotal() | storeCurrency: cartService.cart().currency }}</strong>
            </div>
          </aside>
        </div>
      }
    </div>
  `,
  styles: [`
    .checkout-container {
      max-width: 1050px;
      margin: 0 auto;
      padding: 1rem 0 3rem;
    }
    .page-head {
      margin-bottom: 1.5rem;
    }
    .back-link {
      font-size: 0.875rem;
      font-weight: 600;
      color: #64748b;
      text-decoration: none;
    }
    .page-head h1 {
      margin: 0.5rem 0 0;
      font-size: 1.75rem;
      color: #0f172a;
    }
    .empty-card {
      text-align: center;
      background: #ffffff;
      border: 1px solid #e2e8f0;
      border-radius: 1rem;
      padding: 3rem 1.5rem;
    }
    .checkout-grid {
      display: grid;
      grid-template-columns: 1.5fr 1fr;
      gap: 2rem;
      align-items: start;
    }
    @media (max-width: 820px) {
      .checkout-grid {
        grid-template-columns: 1fr;
      }
    }
    .card {
      background: #ffffff;
      border: 1px solid #e2e8f0;
      border-radius: 0.875rem;
      padding: 1.5rem;
    }
    .card h2 {
      margin: 0 0 1.25rem;
      font-size: 1.125rem;
      color: #0f172a;
    }
    .form-row {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 1rem;
    }
    @media (max-width: 640px) {
      .form-row {
        grid-template-columns: 1fr;
      }
      .page-head h1 {
        font-size: 1.4rem;
      }
    }
    .form-group {
      display: flex;
      flex-direction: column;
      gap: 0.35rem;
      margin-bottom: 1rem;
    }
    .form-group label {
      font-size: 0.8125rem;
      font-weight: 600;
      color: #334155;
    }
    .form-group input,
    .form-group textarea {
      padding: 0.6rem 0.75rem;
      border: 1px solid #cbd5e1;
      border-radius: 0.5rem;
      font-size: 0.9rem;
    }
    .alert-error {
      background: #fef2f2;
      border: 1px solid #fecaca;
      color: #b91c1c;
      padding: 0.75rem 1rem;
      border-radius: 0.5rem;
      font-size: 0.875rem;
      margin-bottom: 1rem;
    }
    .summary-items {
      display: flex;
      flex-direction: column;
      gap: 0.75rem;
    }
    .summary-item {
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      gap: 0.75rem;
    }
    .s-name {
      font-weight: 600;
      font-size: 0.9rem;
      color: #0f172a;
    }
    .s-meta {
      font-size: 0.75rem;
      color: #64748b;
    }
    .s-price {
      font-weight: 600;
      color: #0f172a;
    }
    .summary-divider {
      border-top: 1px solid #e2e8f0;
      margin: 1rem 0;
    }
    .summary-total {
      display: flex;
      justify-content: space-between;
      font-size: 1.125rem;
      color: #0f172a;
    }
    .w-full {
      width: 100%;
    }
  `],
})
export class CheckoutComponent implements OnInit {
  readonly cartService = inject(CartService);
  private readonly authService = inject(AuthService);
  private readonly fb = inject(FormBuilder);
  private readonly router = inject(Router);

  readonly errorMessage = signal<string | null>(null);

  form: FormGroup = this.fb.group({
    customerName: ['', Validators.required],
    customerEmail: ['', [Validators.required, Validators.email]],
    line1: ['', Validators.required],
    line2: [''],
    city: ['', Validators.required],
    state: [''],
    postalCode: ['', Validators.required],
    country: ['US', Validators.required],
    notes: [''],
  });

  ngOnInit(): void {
    this.cartService.loadCart().subscribe();
    const user = this.authService.currentUser();
    if (user) {
      this.form.patchValue({
        customerName: user.displayName,
        customerEmail: user.email,
      });
    }
  }

  onSubmit(): void {
    if (this.form.invalid) return;
    this.errorMessage.set(null);
    const v = this.form.value;

    this.cartService
      .checkout({
        customerName: v.customerName,
        customerEmail: v.customerEmail,
        shippingAddress: {
          line1: v.line1,
          line2: v.line2 || undefined,
          city: v.city,
          state: v.state || undefined,
          postalCode: v.postalCode,
          country: v.country,
        },
        notes: v.notes || undefined,
      })
      .subscribe({
        next: (order) => {
          this.router.navigate(['/orders', order.orderNumber]);
        },
        error: (err) => {
          this.errorMessage.set(err?.error?.detail || 'Checkout failed. Please verify stock and try again.');
        },
      });
  }
}
