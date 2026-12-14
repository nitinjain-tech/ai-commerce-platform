import { Injectable, computed, inject, signal } from '@angular/core';
import { HttpClient, HttpHeaders } from '@angular/common/http';
import { Observable, tap } from 'rxjs';
import { Cart, CheckoutRequest, Order } from '../models/commerce.models';
import { TenantContextService } from './tenant-context.service';

@Injectable({
  providedIn: 'root',
})
export class CartService {
  private readonly http = inject(HttpClient);
  private readonly tenantContext = inject(TenantContextService);

  private readonly _cart = signal<Cart>({
    items: [],
    itemCount: 0,
    subtotal: 0,
    currency: 'INR',
  });
  private readonly _isDrawerOpen = signal<boolean>(false);
  private readonly _isBusy = signal<boolean>(false);

  readonly cart = this._cart.asReadonly();
  readonly isDrawerOpen = this._isDrawerOpen.asReadonly();
  readonly isBusy = this._isBusy.asReadonly();
  readonly itemCount = computed(() => this._cart().itemCount);
  readonly subtotal = computed(() => this._cart().subtotal);

  private getSessionStorageKey(): string {
    const slug = this.tenantContext.activeStoreSlug() || 'default';
    return `cart_session_${slug}`;
  }

  private getOrCreateSessionToken(): string {
    const key = this.getSessionStorageKey();
    let token = localStorage.getItem(key);
    if (!token) {
      token = crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}-${Math.random()}`;
      localStorage.setItem(key, token);
    }
    return token;
  }

  private cartHeaders(): HttpHeaders {
    return new HttpHeaders({
      'X-Cart-Session': this.getOrCreateSessionToken(),
    });
  }

  openDrawer(): void {
    this._isDrawerOpen.set(true);
  }

  closeDrawer(): void {
    this._isDrawerOpen.set(false);
  }

  toggleDrawer(): void {
    this._isDrawerOpen.update((v) => !v);
  }

  loadCart(): Observable<Cart> {
    return this.http
      .get<Cart>('/api/v1/storefront/cart', { headers: this.cartHeaders() })
      .pipe(
        tap((c) => {
          this._cart.set(c);
          if (c.sessionToken) {
            localStorage.setItem(this.getSessionStorageKey(), c.sessionToken);
          }
        })
      );
  }

  addItem(variantId: string, quantity = 1): Observable<Cart> {
    this._isBusy.set(true);
    return this.http
      .post<Cart>(
        '/api/v1/storefront/cart/items',
        { variantId, quantity },
        { headers: this.cartHeaders() }
      )
      .pipe(
        tap({
          next: (c) => {
            this._cart.set(c);
            this._isBusy.set(false);
          },
          error: () => this._isBusy.set(false),
        })
      );
  }

  updateQuantity(itemId: string, quantity: number): Observable<Cart> {
    this._isBusy.set(true);
    return this.http
      .patch<Cart>(
        `/api/v1/storefront/cart/items/${itemId}`,
        { quantity },
        { headers: this.cartHeaders() }
      )
      .pipe(
        tap({
          next: (c) => {
            this._cart.set(c);
            this._isBusy.set(false);
          },
          error: () => this._isBusy.set(false),
        })
      );
  }

  removeItem(itemId: string): Observable<Cart> {
    this._isBusy.set(true);
    return this.http
      .delete<Cart>(`/api/v1/storefront/cart/items/${itemId}`, {
        headers: this.cartHeaders(),
      })
      .pipe(
        tap({
          next: (c) => {
            this._cart.set(c);
            this._isBusy.set(false);
          },
          error: () => this._isBusy.set(false),
        })
      );
  }

  private orderTokenStorageKey(orderNumber: string): string {
    return `order_receipt_token_${orderNumber}`;
  }

  checkout(payload: CheckoutRequest): Observable<Order> {
    this._isBusy.set(true);
    return this.http
      .post<Order>('/api/v1/storefront/checkout', payload, {
        headers: this.cartHeaders(),
      })
      .pipe(
        tap({
          next: (order) => {
            if (order.receiptToken) {
              try {
                sessionStorage.setItem(
                  this.orderTokenStorageKey(order.orderNumber),
                  order.receiptToken
                );
              } catch {
                // ignore storage quota restrictions
              }
            }
            this._cart.set({
              items: [],
              itemCount: 0,
              subtotal: 0,
              currency: this.tenantContext.currencyCode(),
            });
            this._isBusy.set(false);
            this.closeDrawer();
          },
          error: () => this._isBusy.set(false),
        })
      );
  }

  getOrderByNumber(orderNumber: string): Observable<Order> {
    let headers = new HttpHeaders();
    try {
      const token = sessionStorage.getItem(this.orderTokenStorageKey(orderNumber));
      if (token) {
        headers = headers.set('X-Order-Token', token);
      }
    } catch {
      // ignore sessionStorage errors
    }
    return this.http.get<Order>(`/api/v1/storefront/orders/${orderNumber}`, { headers });
  }
}
