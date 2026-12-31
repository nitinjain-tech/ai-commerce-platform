import { Component, computed, inject, OnInit, signal } from '@angular/core';
import { ActivatedRoute, Router, RouterLink, RouterOutlet, RouterLinkActive } from '@angular/router';
import { AuthService } from '../../core/services/auth.service';
import { CommerceAdminService } from '../../core/services/commerce-admin.service';
import { TenantContextService } from '../../core/services/tenant-context.service';
import { CommonModule } from '@angular/common';

@Component({
  selector: 'app-store-admin-layout',
  standalone: true,
  imports: [RouterOutlet, RouterLink, RouterLinkActive, CommonModule],
  template: `
    <div class="admin-shell">
      @if (sidebarOpen()) {
        <div class="sidebar-backdrop" (click)="closeSidebar()"></div>
      }

      <aside class="sidebar" [class.open]="sidebarOpen()">
        <div class="sidebar-header">
          <div>
            <span class="store-badge">Store Admin</span>
            <h2 class="store-slug">{{ storeSlug }}</h2>
          </div>
          <button type="button" class="sidebar-close-btn" (click)="closeSidebar()" aria-label="Close navigation menu">
            ✕
          </button>
        </div>

        <nav class="sidebar-nav">
          <a [routerLink]="['/admin', storeSlug]" routerLinkActive="active" [routerLinkActiveOptions]="{exact: true}" class="nav-item" (click)="closeSidebar()">
            📊 Store Overview
          </a>
          <a [routerLink]="['/admin', storeSlug, 'analytics']" routerLinkActive="active" class="nav-item" (click)="closeSidebar()">
            📈 Analytics &amp; Profit
          </a>
          <a [routerLink]="['/admin', storeSlug, 'ai']" routerLinkActive="active" class="nav-item" (click)="closeSidebar()">
            🤖 AI Copilot
          </a>
          <div class="nav-divider"></div>
          <span class="nav-section-title">Catalogue</span>
          <a [routerLink]="['/admin', storeSlug, 'products']" routerLinkActive="active" class="nav-item" (click)="closeSidebar()">
            📦 Products
          </a>
          <a [routerLink]="['/admin', storeSlug, 'categories']" routerLinkActive="active" class="nav-item" (click)="closeSidebar()">
            📑 Categories
          </a>
          <a [routerLink]="['/admin', storeSlug, 'inventory']" routerLinkActive="active" class="nav-item" (click)="closeSidebar()">
            <span>📊 Inventory</span>
            @if (lowStockAlertCount() > 0) {
              <span class="nav-count-badge warn">{{ lowStockAlertCount() }}</span>
            }
          </a>
          <div class="nav-divider"></div>
          <span class="nav-section-title">Sales</span>
          <a [routerLink]="['/admin', storeSlug, 'orders']" routerLinkActive="active" class="nav-item" (click)="closeSidebar()">
            <span>🛍️ Orders</span>
            @if (pendingOrdersCount() > 0) {
              <span class="nav-count-badge">{{ pendingOrdersCount() }}</span>
            }
          </a>
          @if (isDropshippingEnabled()) {
            <a [routerLink]="['/admin', storeSlug, 'dropshipping']" routerLinkActive="active" class="nav-item" (click)="closeSidebar()">
              🚚 Dropshipping
            </a>
          }
          <a [routerLink]="['/admin', storeSlug, 'customers']" routerLinkActive="active" class="nav-item" (click)="closeSidebar()">
            👥 Customers
          </a>
          <div class="nav-divider"></div>
          <span class="nav-section-title">Subscription & Store</span>
          <a [routerLink]="['/admin', storeSlug, 'billing']" routerLinkActive="active" class="nav-item" (click)="closeSidebar()">
            💳 Plan & Billing
          </a>
          @if (isStoreAdmin()) {
            <a [routerLink]="['/admin', storeSlug, 'settings']" routerLinkActive="active" class="nav-item" (click)="closeSidebar()">
              ⚙️ Store Settings & Team
            </a>
          }
        </nav>

        <div class="sidebar-footer">
          <button type="button" class="btn btn-secondary w-full btn-sm" (click)="exitAdmin()">Exit Admin</button>
        </div>
      </aside>

      <div class="content-wrapper">
        <header class="topbar">
          <div class="topbar-left">
            <button
              type="button"
              class="menu-toggle-btn"
              (click)="toggleSidebar()"
              aria-label="Open navigation menu"
            >
              ☰
            </button>
            <div class="store-context-pill">
              <span class="dot"></span>
              <span>Store: <strong>{{ storeSlug }}</strong></span>
            </div>
          </div>

          <div class="topbar-user">
            <span class="user-name">{{ authService.currentUser()?.displayName }}</span>
            <button class="btn btn-secondary btn-sm" (click)="authService.logout().subscribe()">Logout</button>
          </div>
        </header>

        <main class="page-container">
          <router-outlet></router-outlet>
        </main>
      </div>
    </div>
  `,
  styles: [`
    .admin-shell {
      display: flex;
      min-height: 100vh;
      background: var(--bg-main);
    }
    .sidebar {
      width: 256px;
      flex-shrink: 0;
      background: #1e293b;
      color: #f8fafc;
      display: flex;
      flex-direction: column;
      padding: 1rem 0.85rem;
      position: sticky;
      top: 0;
      align-self: flex-start;
      min-height: 100vh;
      max-height: 100vh;
      overflow-y: auto;
      scrollbar-width: thin;
      scrollbar-color: rgba(148, 163, 184, 0.28) transparent;
    }
    .sidebar::-webkit-scrollbar {
      width: 5px;
    }
    .sidebar::-webkit-scrollbar-track {
      background: transparent;
    }
    .sidebar::-webkit-scrollbar-thumb {
      background: rgba(148, 163, 184, 0.28);
      border-radius: 9999px;
    }
    .sidebar-backdrop {
      display: none;
    }
    .sidebar-header {
      margin-bottom: 1rem;
      padding-left: 0.4rem;
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
    }
    .sidebar-close-btn {
      display: none;
      background: rgba(255, 255, 255, 0.12);
      border: none;
      color: #ffffff;
      width: 30px;
      height: 30px;
      border-radius: 0.375rem;
      font-size: 1rem;
    }
    .store-badge {
      font-size: 0.6875rem;
      text-transform: uppercase;
      font-weight: 700;
      letter-spacing: 0.05em;
      color: #94a3b8;
    }
    .store-slug {
      font-size: 1.125rem;
      font-weight: 700;
      color: #ffffff;
      margin-top: 0.25rem;
    }
    .sidebar-nav {
      display: flex;
      flex-direction: column;
      gap: 0.2rem;
    }
    .nav-item {
      padding: 0.45rem 0.75rem;
      border-radius: var(--radius-sm);
      font-size: 0.84rem;
      font-weight: 500;
      color: #94a3b8;
      text-decoration: none;
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 0.5rem;
      transition: all 0.15s;
    }
    .nav-count-badge {
      background: #2563eb;
      color: #ffffff;
      font-size: 0.6875rem;
      font-weight: 700;
      padding: 0.1rem 0.45rem;
      border-radius: 9999px;
      line-height: 1.2;
    }
    .nav-count-badge.warn {
      background: #d97706;
    }
    .nav-item:hover, .nav-item.active {
      background: rgba(255, 255, 255, 0.1);
      color: #ffffff;
    }
    .nav-item.disabled {
      opacity: 0.5;
      cursor: not-allowed;
    }
    .nav-section-title {
      font-size: 0.65rem;
      text-transform: uppercase;
      font-weight: 600;
      color: #64748b;
      margin: 0.45rem 0.5rem 0.15rem;
    }
    .nav-divider {
      height: 1px;
      background: #334155;
      margin: 0.45rem 0;
    }
    .sidebar-footer {
      margin-top: 0.65rem;
      padding-top: 0.75rem;
      border-top: 1px solid #334155;
      flex-shrink: 0;
    }
    .w-full {
      width: 100%;
    }
    .content-wrapper {
      flex: 1;
      min-width: 0;
      display: flex;
      flex-direction: column;
    }
    .topbar {
      min-height: 64px;
      background: #ffffff;
      border-bottom: 1px solid var(--border);
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 0.75rem;
      padding: 0 2rem;
    }
    .topbar-left {
      display: flex;
      align-items: center;
      gap: 0.75rem;
      min-width: 0;
    }
    .menu-toggle-btn {
      display: none;
      align-items: center;
      justify-content: center;
      width: 38px;
      height: 38px;
      border-radius: var(--radius-sm);
      border: 1px solid var(--border);
      background: #ffffff;
      color: var(--text-main);
      font-size: 1.125rem;
      flex-shrink: 0;
    }
    .store-context-pill {
      display: flex;
      align-items: center;
      gap: 0.5rem;
      font-size: 0.875rem;
      color: var(--text-muted);
      min-width: 0;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }
    .dot {
      width: 8px;
      height: 8px;
      border-radius: 50%;
      background: var(--success);
      flex-shrink: 0;
    }
    .topbar-user {
      display: flex;
      align-items: center;
      gap: 0.75rem;
      flex-shrink: 0;
    }
    .user-name {
      font-size: 0.875rem;
      font-weight: 500;
    }
    .btn-sm {
      padding: 0.375rem 0.75rem;
      font-size: 0.8125rem;
    }
    .page-container {
      flex: 1;
      padding: 2rem;
      max-width: 1200px;
      width: 100%;
      margin: 0 auto;
    }
    @media (max-width: 900px) {
      .sidebar-backdrop {
        display: block;
        position: fixed;
        inset: 0;
        background: rgba(15, 23, 42, 0.5);
        z-index: 60;
      }
      .sidebar {
        position: fixed;
        top: 0;
        left: 0;
        bottom: 0;
        align-self: auto;
        max-height: none;
        z-index: 70;
        transform: translateX(-100%);
        transition: transform 0.2s ease;
        overflow-y: auto;
      }
      .sidebar.open {
        transform: translateX(0);
      }
      .sidebar-close-btn {
        display: inline-flex;
        align-items: center;
        justify-content: center;
      }
      .menu-toggle-btn {
        display: inline-flex;
      }
      .topbar {
        padding: 0 1rem;
      }
      .page-container {
        padding: 1.15rem 1rem;
      }
    }
    @media (max-width: 540px) {
      .user-name {
        display: none;
      }
    }
  `]
})
export class StoreAdminLayoutComponent implements OnInit {
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);
  private readonly commerceService = inject(CommerceAdminService);
  readonly authService = inject(AuthService);
  readonly tenantContext = inject(TenantContextService);
  storeSlug = '';
  readonly sidebarOpen = signal(false);
  readonly pendingOrdersCount = signal(0);
  readonly lowStockAlertCount = signal(0);

  readonly isStoreAdmin = computed(() => {
    const user = this.authService.currentUser();
    if (!user) return false;
    if (user.isPlatformAdmin) return true;
    return user.memberships.some(
      (m) => m.storeSlug === this.storeSlug && m.role === 'store_admin'
    );
  });

  readonly isDropshippingEnabled = computed(() => {
    const t = this.tenantContext.currentTenant();
    return Boolean(t?.dropshippingEnabled ?? t?.dropshipping_enabled ?? false);
  });

  ngOnInit(): void {
    this.storeSlug = this.route.snapshot.paramMap.get('storeSlug') || '';
    if (this.storeSlug) {
      this.tenantContext.loadCurrentTenant(this.storeSlug).subscribe();
      this.commerceService.getStoreAnalytics(this.storeSlug, 30).subscribe({
        next: (ov) => {
          this.pendingOrdersCount.set(ov.pendingOrdersCount || 0);
          this.lowStockAlertCount.set((ov.lowStockSkusCount || 0) + (ov.outOfStockSkusCount || 0));
        },
      });
    }
  }

  exitAdmin(): void {
    this.closeSidebar();
    if (this.storeSlug) {
      this.tenantContext.setActiveStoreSlug(this.storeSlug);
    }
    this.router.navigate(['/'], {
      queryParams: this.storeSlug ? { store: this.storeSlug } : undefined,
    });
  }

  toggleSidebar(): void {
    this.sidebarOpen.update((v) => !v);
  }

  closeSidebar(): void {
    this.sidebarOpen.set(false);
  }
}
