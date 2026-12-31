import { Component, computed, inject, OnInit, signal } from '@angular/core';
import { ActivatedRoute, NavigationEnd, Router, RouterLink, RouterOutlet } from '@angular/router';
import { filter } from 'rxjs';
import { AuthService } from '../../core/services/auth.service';
import { TenantContextService } from '../../core/services/tenant-context.service';
import { CartService } from '../../core/services/cart.service';
import { CartDrawerComponent } from '../cart/cart-drawer.component';
import { ShoppingAssistantWidgetComponent } from '../ai-assistant/shopping-assistant-widget.component';
import { CommonModule } from '@angular/common';

@Component({
  selector: 'app-storefront-layout',
  standalone: true,
  imports: [
    RouterOutlet,
    RouterLink,
    CommonModule,
    CartDrawerComponent,
    ShoppingAssistantWidgetComponent,
  ],
  template: `
    <div class="storefront-wrapper">
      <header class="navbar">
        <div class="nav-container">
          <div class="logo-wrapper">
            <a routerLink="/" [queryParams]="storeQueryParams()" class="logo" (click)="closeMobileMenu()">
              <span class="logo-badge">🛒</span>
              <span class="logo-text">{{ tenantContext.currentTenant()?.name || 'DhanDesk' }}</span>
            </a>
          </div>

          <div class="mobile-header-actions">
            <button type="button" class="cart-nav-btn" (click)="cartService.openDrawer()">
              🛒
              <span class="cart-btn-label">Cart</span>
              @if (cartService.itemCount() > 0) {
                <span class="cart-badge">{{ cartService.itemCount() }}</span>
              }
            </button>

            <button
              type="button"
              class="mobile-menu-toggle"
              (click)="toggleMobileMenu()"
              [attr.aria-expanded]="mobileMenuOpen()"
              aria-label="Toggle navigation menu"
            >
              {{ mobileMenuOpen() ? '✕' : '☰' }}
            </button>
          </div>

          <nav class="nav-links" [class.mobile-open]="mobileMenuOpen()">
            <a routerLink="/" [queryParams]="storeQueryParams()" class="nav-link" (click)="closeMobileMenu()">Home</a>

            @if (tenantContext.currentTenant()) {
              <button type="button" class="cart-nav-btn desktop-cart-btn" (click)="cartService.openDrawer()">
                🛒 Cart
                @if (cartService.itemCount() > 0) {
                  <span class="cart-badge">{{ cartService.itemCount() }}</span>
                }
              </button>
            }

            @if (authService.isAuthenticated()) {
              <a routerLink="/account" class="nav-link" (click)="closeMobileMenu()">Account</a>

              @if (authService.isPlatformAdmin()) {
                <a routerLink="/platform" class="badge badge-primary" (click)="closeMobileMenu()">Platform Admin</a>
              }

              <div class="user-menu">
                <span class="user-name">{{ authService.currentUser()?.displayName }}</span>
                <button class="btn btn-secondary btn-sm" (click)="closeMobileMenu(); authService.logout().subscribe()">Sign Out</button>
              </div>
            } @else {
              <a routerLink="/login" [queryParams]="storeQueryParams()" class="nav-link" (click)="closeMobileMenu()">Sign In</a>
              <a routerLink="/register" [queryParams]="storeQueryParams()" class="btn btn-primary btn-sm" (click)="closeMobileMenu()">Register</a>
            }
          </nav>
        </div>
      </header>

      <main class="main-content">
        <router-outlet></router-outlet>
      </main>

      <footer class="footer">
        <div class="footer-container">
          @if (tenantContext.currentTenant(); as tenant) {
            <p>&copy; 2026 {{ tenant.name }} · Powered by DhanDesk</p>
          } @else {
            <p>&copy; 2026 DhanDesk · Smart Storefronts. Sharper Profits.</p>
          }
        </div>
      </footer>

      <app-cart-drawer></app-cart-drawer>
      <app-shopping-assistant-widget></app-shopping-assistant-widget>
    </div>
  `,
  styles: [`
    .cart-nav-btn {
      display: inline-flex;
      align-items: center;
      gap: 0.4rem;
      background: #f1f5f9;
      border: 1px solid #cbd5e1;
      border-radius: 9999px;
      padding: 0.35rem 0.75rem;
      font-size: 0.875rem;
      font-weight: 600;
      color: #0f172a;
      cursor: pointer;
    }
    .cart-badge {
      background: #2563eb;
      color: #ffffff;
      font-size: 0.75rem;
      font-weight: 700;
      padding: 0.05rem 0.45rem;
      border-radius: 9999px;
    }
    .storefront-wrapper {
      min-height: 100vh;
      display: flex;
      flex-direction: column;
    }
    .navbar {
      background: #ffffff;
      border-bottom: 1px solid var(--border);
      position: sticky;
      top: 0;
      z-index: 40;
    }
    .nav-container {
      max-width: 1200px;
      margin: 0 auto;
      padding: 0.875rem 1.5rem;
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 0.75rem;
      position: relative;
      flex-wrap: wrap;
    }
    .logo-wrapper {
      display: flex;
      align-items: center;
      gap: 0.65rem;
      min-width: 0;
      flex: 1;
    }
    .switch-store-btn {
      background: #f1f5f9;
      border: 1px solid #cbd5e1;
      color: #64748b;
      font-size: 0.75rem;
      font-weight: 600;
      padding: 0.25rem 0.5rem;
      border-radius: 9999px;
      cursor: pointer;
      white-space: nowrap;
      transition: all 0.15s ease;
    }
    .switch-store-btn:hover {
      background: #e2e8f0;
      color: #0f172a;
    }
    .logo {
      display: flex;
      align-items: center;
      gap: 0.5rem;
      font-weight: 700;
      font-size: 1.125rem;
      color: var(--text-main);
      text-decoration: none;
      min-width: 0;
    }
    .logo-text {
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }
    .logo-badge {
      font-size: 1.25rem;
      flex-shrink: 0;
    }
    .mobile-header-actions {
      display: none;
      align-items: center;
      gap: 0.5rem;
      flex-shrink: 0;
    }
    .mobile-menu-toggle {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      width: 38px;
      height: 38px;
      border-radius: var(--radius-sm);
      border: 1px solid var(--border);
      background: #ffffff;
      color: var(--text-main);
      font-size: 1.125rem;
    }
    .nav-links {
      display: flex;
      align-items: center;
      gap: 1.25rem;
    }
    .nav-link {
      font-size: 0.875rem;
      font-weight: 500;
      color: var(--text-muted);
      text-decoration: none;
      transition: color 0.15s;
    }
    .nav-link:hover {
      color: var(--primary);
    }
    .user-menu {
      display: flex;
      align-items: center;
      gap: 0.75rem;
      border-left: 1px solid var(--border);
      padding-left: 1rem;
    }
    .user-name {
      font-size: 0.875rem;
      font-weight: 500;
      color: var(--text-main);
    }
    .btn-sm {
      padding: 0.375rem 0.75rem;
      font-size: 0.8125rem;
    }
    .main-content {
      flex: 1;
      max-width: 1200px;
      width: 100%;
      margin: 0 auto;
      padding: 2rem 1.5rem;
    }
    .footer {
      background: #ffffff;
      border-top: 1px solid var(--border);
      padding: 1.5rem;
      margin-top: auto;
    }
    .footer-container {
      max-width: 1200px;
      margin: 0 auto;
      text-align: center;
      font-size: 0.8125rem;
      color: var(--text-muted);
    }
    @media (max-width: 768px) {
      .nav-container {
        padding: 0.75rem 1rem;
      }
      .mobile-header-actions {
        display: flex;
      }
      .desktop-cart-btn {
        display: none;
      }
      .nav-links {
        display: none;
        width: 100%;
        flex-direction: column;
        align-items: stretch;
        gap: 0.75rem;
        padding-top: 0.85rem;
        border-top: 1px solid var(--border);
      }
      .nav-links.mobile-open {
        display: flex;
      }
      .nav-link {
        padding: 0.35rem 0;
        font-size: 0.95rem;
      }
      .user-menu {
        border-left: none;
        padding-left: 0;
        border-top: 1px solid var(--border);
        padding-top: 0.75rem;
        justify-content: space-between;
      }
      .main-content {
        padding: 1.25rem 1rem;
      }
    }
    @media (max-width: 420px) {
      .cart-btn-label {
        display: none;
      }
      .logo {
        font-size: 1rem;
      }
    }
  `]
})
export class StorefrontLayoutComponent implements OnInit {
  private readonly router = inject(Router);
  private readonly route = inject(ActivatedRoute);
  readonly authService = inject(AuthService);
  readonly tenantContext = inject(TenantContextService);
  readonly cartService = inject(CartService);
  readonly mobileMenuOpen = signal(false);

  readonly storeQueryParams = computed(() => {
    const slug = this.tenantContext.activeStoreSlug();
    return slug ? { store: slug } : {};
  });

  toggleMobileMenu(): void {
    this.mobileMenuOpen.update((v) => !v);
  }

  closeMobileMenu(): void {
    this.mobileMenuOpen.set(false);
  }

  ngOnInit(): void {
    this.syncTenantWithUrl();
    this.router.events
      .pipe(filter((e) => e instanceof NavigationEnd))
      .subscribe(() => this.syncTenantWithUrl());
  }

  private syncTenantWithUrl(): void {
    const qp = this.route.snapshot.queryParamMap;
    const querySlug = (qp.get('store') || qp.get('tenant') || '').toLowerCase().trim();
    const path = this.router.url.split('?')[0];

    if (querySlug) {
      if (this.tenantContext.activeStoreSlug() !== querySlug || !this.tenantContext.currentTenant()) {
        this.tenantContext.setActiveStoreSlug(querySlug);
        this.cartService.loadCart().subscribe();
      }
      return;
    }

    const urlSlug = this.tenantContext.determineInitialSlug();
    if (urlSlug) {
      this.tenantContext.setActiveStoreSlug(urlSlug);
      this.cartService.loadCart().subscribe();
      return;
    }

    // If user explicitly opened bare '/' without ?store= and no subdomain, reset back to platform home
    if (path === '/' || path === '') {
      if (this.tenantContext.activeStoreSlug() || this.tenantContext.currentTenant()) {
        this.tenantContext.clearStoreContext();
      } else {
        this.tenantContext.loadCurrentTenant('').subscribe();
      }
    } else if (this.tenantContext.activeStoreSlug()) {
      this.tenantContext.loadCurrentTenant().subscribe(() => {
        if (this.tenantContext.currentTenant()) {
          this.cartService.loadCart().subscribe();
        }
      });
    }
  }
}
