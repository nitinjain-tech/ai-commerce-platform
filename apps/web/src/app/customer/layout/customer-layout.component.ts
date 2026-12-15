import { Component, computed, inject, signal } from '@angular/core';
import { RouterLink, RouterOutlet, RouterLinkActive } from '@angular/router';
import { AuthService } from '../../core/services/auth.service';
import { TenantContextService } from '../../core/services/tenant-context.service';
import { CommonModule } from '@angular/common';

@Component({
  selector: 'app-customer-layout',
  standalone: true,
  imports: [RouterOutlet, RouterLink, RouterLinkActive, CommonModule],
  template: `
    <div class="customer-shell">
      @if (sidebarOpen()) {
        <div class="sidebar-backdrop" (click)="closeSidebar()"></div>
      }

      <aside class="sidebar" [class.open]="sidebarOpen()">
        <div class="sidebar-brand">
          <a routerLink="/" [queryParams]="storeQueryParams()" class="brand-link" (click)="closeSidebar()">
            <span>🛒 Storefront</span>
          </a>
          <button type="button" class="sidebar-close-btn" (click)="closeSidebar()" aria-label="Close navigation menu">
            ✕
          </button>
        </div>

        <div class="user-brief">
          <div class="avatar">{{ authService.currentUser()?.displayName?.charAt(0) || 'U' }}</div>
          <div class="user-meta">
            <span class="user-name">{{ authService.currentUser()?.displayName }}</span>
            <span class="user-email">{{ authService.currentUser()?.email }}</span>
          </div>
        </div>

        <nav class="sidebar-nav">
          <a routerLink="/account" routerLinkActive="active" [routerLinkActiveOptions]="{exact: true}" class="nav-item" (click)="closeSidebar()">
            📊 Overview
          </a>
        </nav>

        <div class="sidebar-footer">
          <button class="btn btn-secondary w-full" (click)="closeSidebar(); authService.logout().subscribe()">
            Sign Out
          </button>
        </div>
      </aside>

      <div class="content-wrapper">
        <header class="topbar">
          <div class="topbar-left">
            <button type="button" class="menu-toggle-btn" (click)="toggleSidebar()" aria-label="Open navigation menu">
              ☰
            </button>
            <span class="topbar-title">Customer Portal</span>
          </div>
          <div class="topbar-actions">
            <a routerLink="/" [queryParams]="storeQueryParams()" class="btn btn-secondary btn-sm">Return to Store</a>
          </div>
        </header>

        <main class="page-container">
          <router-outlet></router-outlet>
        </main>
      </div>
    </div>
  `,
  styles: [`
    .customer-shell {
      display: flex;
      min-height: 100vh;
      background: var(--bg-main);
    }
    .sidebar-backdrop {
      display: none;
    }
    .sidebar {
      width: 260px;
      flex-shrink: 0;
      background: #ffffff;
      border-right: 1px solid var(--border);
      display: flex;
      flex-direction: column;
      padding: 1.5rem 1rem;
    }
    .sidebar-brand {
      margin-bottom: 1.5rem;
      padding-left: 0.5rem;
      display: flex;
      justify-content: space-between;
      align-items: center;
    }
    .sidebar-close-btn {
      display: none;
      background: #f1f5f9;
      border: none;
      color: var(--text-main);
      width: 30px;
      height: 30px;
      border-radius: 0.375rem;
      font-size: 1rem;
    }
    .brand-link {
      font-weight: 700;
      color: var(--text-main);
      text-decoration: none;
    }
    .user-brief {
      display: flex;
      align-items: center;
      gap: 0.75rem;
      padding: 0.75rem;
      background: var(--bg-main);
      border-radius: var(--radius-sm);
      margin-bottom: 1.5rem;
    }
    .avatar {
      width: 36px;
      height: 36px;
      flex-shrink: 0;
      border-radius: 50%;
      background: var(--primary);
      color: #fff;
      display: flex;
      align-items: center;
      justify-content: center;
      font-weight: 600;
    }
    .user-meta {
      display: flex;
      flex-direction: column;
      overflow: hidden;
    }
    .user-name {
      font-size: 0.875rem;
      font-weight: 600;
      white-space: nowrap;
      text-overflow: ellipsis;
      overflow: hidden;
    }
    .user-email {
      font-size: 0.75rem;
      color: var(--text-muted);
      white-space: nowrap;
      text-overflow: ellipsis;
      overflow: hidden;
    }
    .sidebar-nav {
      display: flex;
      flex-direction: column;
      gap: 0.35rem;
      flex: 1;
    }
    .nav-item {
      padding: 0.625rem 0.875rem;
      border-radius: var(--radius-sm);
      font-size: 0.875rem;
      font-weight: 500;
      color: var(--text-muted);
      text-decoration: none;
      transition: all 0.15s;
    }
    .nav-item:hover, .nav-item.active {
      background: var(--primary-light);
      color: var(--primary);
    }
    .sidebar-footer {
      margin-top: auto;
      padding-top: 1rem;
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
    }
    .topbar-title {
      font-weight: 600;
      font-size: 1rem;
    }
    .btn-sm {
      padding: 0.375rem 0.75rem;
      font-size: 0.8125rem;
    }
    .page-container {
      flex: 1;
      padding: 2rem;
      max-width: 1100px;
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
  `]
})
export class CustomerLayoutComponent {
  readonly authService = inject(AuthService);
  private readonly tenantContext = inject(TenantContextService);
  readonly sidebarOpen = signal(false);

  readonly storeQueryParams = computed(() => {
    const slug =
      this.tenantContext.activeStoreSlug() ||
      this.authService.memberships()[0]?.storeSlug ||
      '';
    return slug ? { store: slug } : {};
  });

  toggleSidebar(): void {
    this.sidebarOpen.update((v) => !v);
  }

  closeSidebar(): void {
    this.sidebarOpen.set(false);
  }
}
