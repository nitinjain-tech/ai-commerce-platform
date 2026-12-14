import { Component, inject, OnInit, signal } from '@angular/core';
import { RouterLink, RouterOutlet } from '@angular/router';
import { FormsModule } from '@angular/forms';
import { AuthService } from '../../core/services/auth.service';
import { TenantContextService } from '../../core/services/tenant-context.service';
import { CartService } from '../../core/services/cart.service';
import { CartDrawerComponent } from '../cart/cart-drawer.component';
import { CommonModule } from '@angular/common';

@Component({
  selector: 'app-storefront-layout',
  standalone: true,
  imports: [RouterOutlet, RouterLink, CommonModule, FormsModule, CartDrawerComponent],
  template: `
    <div class="storefront-wrapper">
      <header class="navbar">
        <div class="nav-container">
          <div class="logo-wrapper">
            <a routerLink="/" class="logo" (click)="closeMobileMenu()">
              <span class="logo-badge">🛒</span>
              <span class="logo-text">{{ tenantContext.currentTenant()?.name || 'Commerce Platform' }}</span>
            </a>
            <button type="button" class="switch-store-btn" (click)="openSwitchStoreModal()" title="Switch active store">
              ⇄ Switch
            </button>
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
            <a routerLink="/" class="nav-link" (click)="closeMobileMenu()">Home</a>

            <button type="button" class="cart-nav-btn desktop-cart-btn" (click)="cartService.openDrawer()">
              🛒 Cart
              @if (cartService.itemCount() > 0) {
                <span class="cart-badge">{{ cartService.itemCount() }}</span>
              }
            </button>
            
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
              <a routerLink="/login" class="nav-link" (click)="closeMobileMenu()">Sign In</a>
              <a routerLink="/register" class="btn btn-primary btn-sm" (click)="closeMobileMenu()">Register</a>
            }
          </nav>
        </div>
      </header>

      <main class="main-content">
        <router-outlet></router-outlet>
      </main>

      <footer class="footer">
        <div class="footer-container">
          <p>&copy; 2026 {{ tenantContext.currentTenant()?.name || 'AI Commerce Platform' }}. Multi-tenant modular monolith.</p>
        </div>
      </footer>

      <app-cart-drawer></app-cart-drawer>

      @if (showSwitchModal()) {
        <div class="switch-backdrop" (click)="showSwitchModal.set(false)"></div>
        <div class="switch-dialog" role="dialog" aria-label="Switch Store">
          <div class="switch-head">
            <h3>Switch Storefront</h3>
            <button type="button" class="switch-close" (click)="showSwitchModal.set(false)">✕</button>
          </div>
          <p class="switch-sub">
            Enter a store slug (e.g. <code>apex-athletics</code>) to preview or shop its catalog.
          </p>

          @if (authService.memberships().length > 0) {
            <div class="switch-chips">
              @for (m of authService.memberships(); track m.storeSlug) {
                <button type="button" class="switch-chip" (click)="applyStoreSwitch(m.storeSlug)">
                  🏪 {{ m.storeName || m.storeSlug }}
                </button>
              }
            </div>
          }

          <form (ngSubmit)="applyStoreSwitch(switchSlugInput)" class="switch-form">
            <input
              type="text"
              class="form-control"
              [(ngModel)]="switchSlugInput"
              name="switchSlugInput"
              placeholder="e.g. apex-athletics"
              required
            />
            <div class="switch-actions">
              <button type="button" class="btn btn-secondary btn-sm" (click)="showSwitchModal.set(false)">Cancel</button>
              <button type="submit" class="btn btn-primary btn-sm" [disabled]="!switchSlugInput.trim()">
                Go to Store
              </button>
            </div>
          </form>
        </div>
      }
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
    .switch-backdrop {
      position: fixed;
      inset: 0;
      background: rgba(15, 23, 42, 0.45);
      z-index: 90;
    }
    .switch-dialog {
      position: fixed;
      top: 50%;
      left: 50%;
      transform: translate(-50%, -50%);
      width: 92%;
      max-width: 420px;
      background: #ffffff;
      border-radius: 0.875rem;
      padding: 1.35rem;
      z-index: 100;
      box-shadow: 0 20px 45px rgba(15, 23, 42, 0.2);
    }
    .switch-head {
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin-bottom: 0.35rem;
    }
    .switch-head h3 {
      margin: 0;
      font-size: 1.05rem;
      color: #0f172a;
    }
    .switch-close {
      background: #f1f5f9;
      border: none;
      width: 28px;
      height: 28px;
      border-radius: 50%;
      cursor: pointer;
    }
    .switch-sub {
      font-size: 0.82rem;
      color: #64748b;
      margin: 0 0 0.85rem;
    }
    .switch-chips {
      display: flex;
      flex-wrap: wrap;
      gap: 0.45rem;
      margin-bottom: 0.85rem;
    }
    .switch-chip {
      background: #f1f5f9;
      border: 1px solid #cbd5e1;
      border-radius: 9999px;
      padding: 0.3rem 0.65rem;
      font-size: 0.78rem;
      font-weight: 600;
      color: #0f172a;
      cursor: pointer;
    }
    .switch-form {
      display: flex;
      flex-direction: column;
      gap: 0.85rem;
    }
    .switch-actions {
      display: flex;
      justify-content: flex-end;
      gap: 0.5rem;
    }
  `]
})
export class StorefrontLayoutComponent implements OnInit {
  readonly authService = inject(AuthService);
  readonly tenantContext = inject(TenantContextService);
  readonly cartService = inject(CartService);
  readonly mobileMenuOpen = signal(false);
  readonly showSwitchModal = signal(false);
  switchSlugInput = '';

  toggleMobileMenu(): void {
    this.mobileMenuOpen.update((v) => !v);
  }

  closeMobileMenu(): void {
    this.mobileMenuOpen.set(false);
  }

  ngOnInit(): void {
    this.tenantContext.loadCurrentTenant().subscribe(() => {
      this.cartService.loadCart().subscribe();
    });
  }

  openSwitchStoreModal(): void {
    this.switchSlugInput = this.tenantContext.activeStoreSlug();
    this.showSwitchModal.set(true);
  }

  applyStoreSwitch(rawSlug: string): void {
    const cleanSlug = (rawSlug || '').trim().toLowerCase().replace(/[^a-z0-9-]/g, '');
    if (!cleanSlug) return;
    this.showSwitchModal.set(false);
    this.tenantContext.setActiveStoreSlug(cleanSlug);
    window.location.href = '/?store=' + encodeURIComponent(cleanSlug);
  }
}
