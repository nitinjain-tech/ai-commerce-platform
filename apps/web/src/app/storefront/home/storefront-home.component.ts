import { Component, computed, effect, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { AuthService } from '../../core/services/auth.service';
import { TenantContextService } from '../../core/services/tenant-context.service';
import { CatalogService } from '../../core/services/catalog.service';
import { Category, ProductListItem } from '../../core/models/catalog.models';
import { MediaUrlPipe } from '../../shared/pipes/media-url.pipe';
import { StoreCurrencyPipe } from '../../shared/pipes/store-currency.pipe';
import { environment } from '../../../environments/environment';

@Component({
  selector: 'app-storefront-home',
  standalone: true,
  imports: [RouterLink, CommonModule, FormsModule, MediaUrlPipe, StoreCurrencyPipe],
  template: `
    <!-- Storefront Hero Banner with Motion Showcase -->
    <section class="store-hero">
      <div class="hero-aurora hero-aurora-1" aria-hidden="true"></div>
      <div class="hero-aurora hero-aurora-2" aria-hidden="true"></div>

      <div class="hero-container">
        <div class="hero-left">
          <div class="store-meta">
            @if ((tenantContext.currentTenant()?.logoUrl || tenantContext.currentTenant()?.logo_url) && !storeLogoBroken()) {
              <img
                [src]="(tenantContext.currentTenant()?.logoUrl || tenantContext.currentTenant()?.logo_url) | mediaUrl"
                [alt]="tenantContext.currentTenant()?.name"
                class="store-logo"
                (error)="storeLogoBroken.set(true)"
              />
            }
            <div>
              @if (tenantContext.currentTenant(); as tenant) {
                <span class="store-official-pill">Official Store</span>
                <h1 class="store-title">{{ tenant.name }}</h1>
                <p class="store-tagline">
                  {{ tenant.description || 'Explore curated, reliable products selected for quality and everyday value.' }}
                </p>
              } @else {
                <span class="tagline-pill">✨ Smart Storefronts · Sharper Profits</span>
                <h1 class="store-title">DhanDesk</h1>
                <p class="store-tagline">
                  Launch your online storefront in minutes, understand real profit margins, and deliver shopping experiences customers love.
                </p>
              }
            </div>
          </div>

          <div class="hero-highlights">
            <span class="highlight-chip">⚡ Fast Dispatch</span>
            <span class="highlight-chip">🔒 Private Checkout</span>
            <span class="highlight-chip">💎 Curated Quality</span>
          </div>

          @if (!authService.isAuthenticated()) {
            <div class="demo-login-callout">
              @if (!isProduction && tenantContext.activeStoreSlug() === 'apex-athletics') {
                <span class="callout-title">💡 Quick Preview Sign-In</span>
                <div class="credentials-pills">
                  <span>Customer: <code>customer&#64;apex.local</code> / <code>Customer123!</code></span>
                  <span>Admin: <code>storeadmin&#64;apex.local</code> / <code>StoreAdmin123!</code></span>
                </div>
              } @else {
                <span class="callout-title">Welcome to {{ tenantContext.currentTenant()?.name || 'DhanDesk' }}</span>
                <p class="callout-sub">
                  Sign in to track orders or register in seconds for faster checkout.
                </p>
              }
              <div class="hero-auth-actions">
                <a routerLink="/login" [queryParams]="activeStoreQueryParams()" class="btn btn-primary btn-sm">Sign In</a>
                <a routerLink="/register" [queryParams]="activeStoreQueryParams()" class="btn hero-ghost-btn btn-sm">Create Account</a>
              </div>
            </div>
          } @else {
            <div class="auth-welcome-callout">
              <span>Welcome back, <strong>{{ authService.currentUser()?.displayName }}</strong>!</span>
              <div class="hero-auth-actions">
                @if (tenantContext.currentTenant(); as currentStore) {
                  @if (hasStoreStudioAccess(currentStore.slug)) {
                    <a [routerLink]="['/admin', currentStore.slug]" class="btn hero-ghost-btn btn-sm">
                      ⚙️ Open Store Studio
                    </a>
                  }
                } @else {
                  @if (primaryMembership(); as pm) {
                    <a routerLink="/" [queryParams]="{ store: pm.storeSlug }" class="btn hero-ghost-btn btn-sm">
                      🛍️ My Storefront ({{ pm.storeName || pm.storeSlug }})
                    </a>
                    @if (pm.role === 'store_admin' || pm.role === 'store_staff') {
                      <a [routerLink]="['/admin', pm.storeSlug]" class="btn hero-ghost-btn btn-sm">
                        ⚙️ Store Studio
                      </a>
                    }
                  }
                }
                <a routerLink="/account" class="btn btn-primary btn-sm">My Account</a>
              </div>
            </div>
          }
        </div>

        <div class="hero-visual-stage">
          @if (tenantContext.currentTenant()) {
            @if (spotlightProduct(); as spot) {
              <a [routerLink]="['/products', spot.slug]" [queryParams]="activeStoreQueryParams()" class="visual-frame visual-link">
                <img
                  [src]="(spot.thumbnailUrl || spot.thumbnail_url) | mediaUrl"
                  [alt]="spot.name"
                  class="hero-motion-img"
                />
                <div class="visual-scrim"></div>

                <div class="motion-card motion-card-top">
                  <span class="motion-dot green"></span>
                  <div>
                    <strong>Featured Pick</strong>
                    <small>{{ spot.categoryName || spot.category_name || 'In Stock' }}</small>
                  </div>
                </div>

                <div class="motion-card motion-card-bottom">
                  <span class="motion-dot blue"></span>
                  <div>
                    <strong>{{ spot.name }}</strong>
                    <small>{{ (spot.basePrice || spot.base_price || 0) | storeCurrency: spot.currency }} · Shop Now →</small>
                  </div>
                </div>
              </a>
            } @else {
              <div class="visual-frame" aria-hidden="true">
                <img
                  src="/images/auth-brand-visual.jpg"
                  alt=""
                  class="hero-motion-img"
                />
                <div class="visual-scrim"></div>

                <div class="motion-card motion-card-top">
                  <span class="motion-dot green"></span>
                  <div>
                    <strong>Authentic Products</strong>
                    <small>Direct from {{ tenantContext.currentTenant()?.name }}</small>
                  </div>
                </div>

                <div class="motion-card motion-card-bottom">
                  <span class="motion-dot blue"></span>
                  <div>
                    <strong>Seamless Shopping</strong>
                    <small>Live stock &amp; instant checkout</small>
                  </div>
                </div>
              </div>
            }
          } @else {
            <div class="visual-frame" aria-hidden="true">
              <img
                src="/images/auth-brand-visual.jpg"
                alt="Curated modern store showcase"
                class="hero-motion-img"
              />
              <div class="visual-scrim"></div>

              <div class="motion-card motion-card-top">
                <span class="motion-dot green"></span>
                <div>
                  <strong>Smart Growth Engine</strong>
                  <small>Built for profitable modern brands</small>
                </div>
              </div>

              <div class="motion-card motion-card-bottom">
                <span class="motion-dot blue"></span>
                <div>
                  <strong>Seamless Shopping</strong>
                  <small>Live availability &amp; instant checkout</small>
                </div>
              </div>
            </div>
          }
        </div>
      </div>
    </section>

    @if (tenantContext.currentTenant()) {
      <!-- Catalog Controls: Search & Category Filter -->
      <section class="catalog-header">
        <div class="category-tabs">
          <button
            type="button"
            class="tab-btn"
            [class.active]="selectedCategorySlug() === null"
            (click)="onSelectCategory(null)"
          >
            All Products
          </button>
          @for (category of categories(); track category.id) {
            <button
              type="button"
              class="tab-btn"
              [class.active]="selectedCategorySlug() === category.slug"
              (click)="onSelectCategory(category.slug)"
            >
              {{ category.name }}
            </button>
          }
        </div>

        <div class="search-box">
          <span class="search-icon">🔍</span>
          <input
            type="text"
            placeholder="Search products or describe what you need..."
            [(ngModel)]="searchQuery"
            (input)="onSearchInput()"
            class="search-input"
          />
          @if (searchQuery) {
            <button type="button" class="clear-search-btn" (click)="clearSearch()">✕</button>
          }
        </div>
      </section>
      @if (searchQuery.trim() && lastSearchMode()) {
        <div class="search-mode-bar">
          <span
            class="search-mode-pill"
            [class.hybrid]="lastSearchMode() === 'hybrid'"
          >
            {{ lastSearchMode() === 'hybrid' ? '✨ Smart Hybrid Search' : 'Keyword Search' }}
          </span>
          <span class="search-mode-meta">
            {{ products().length }} result(s) for "{{ searchQuery.trim() }}"
          </span>
        </div>
      }

      <!-- Products Grid -->
      <section class="catalog-section">
        @if (isLoading()) {
          <div class="products-grid">
            @for (n of [1,2,3,4,5,6]; track n) {
              <div class="product-skeleton-card">
                <div class="skeleton-img"></div>
                <div class="skeleton-text skeleton-title"></div>
                <div class="skeleton-text skeleton-sub"></div>
              </div>
            }
          </div>
        } @else if (products().length === 0) {
          <div class="empty-state">
            <div class="empty-icon">🛍️</div>
            <h3>No products found</h3>
            <p>Try selecting another category or clearing your search query.</p>
            <button type="button" class="btn btn-secondary btn-sm" (click)="resetFilters()">
              Reset Filters
            </button>
          </div>
        } @else {
          <div class="products-grid">
            @for (prod of products(); track prod.id) {
              <a [routerLink]="['/products', prod.slug]" [queryParams]="activeStoreQueryParams()" class="product-card">
                <div class="product-img-wrapper">
                  @if ((prod.thumbnailUrl || prod.thumbnail_url) && !brokenImages()[prod.id]) {
                    <img
                      [src]="(prod.thumbnailUrl || prod.thumbnail_url) | mediaUrl"
                      [alt]="prod.name"
                      class="product-img"
                      loading="lazy"
                      (error)="markImageBroken(prod.id)"
                    />
                  } @else {
                    <div class="product-img-placeholder" aria-label="No product image">
                      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" class="placeholder-svg">
                        <path d="M21 8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16Z" />
                        <path d="m3.3 7 8.7 5 8.7-5" />
                        <path d="M12 22V12" />
                      </svg>
                      <span class="placeholder-txt">No image</span>
                    </div>
                  }
                  @if (prod.isFeatured || prod.is_featured) {
                    <span class="badge-featured">Featured</span>
                  }
                </div>

                <div class="product-info">
                  @if (prod.categoryName || prod.category_name) {
                    <span class="category-pill">{{ prod.categoryName || prod.category_name }}</span>
                  }
                  <h3 class="product-name">{{ prod.name }}</h3>

                  <div class="product-pricing">
                    <span class="price">{{ (prod.basePrice || prod.base_price || 0) | storeCurrency: prod.currency }}</span>
                    @if (prod.compareAtPrice || prod.compare_at_price) {
                      <span class="compare-price">
                        {{ (prod.compareAtPrice || prod.compare_at_price) | storeCurrency: prod.currency }}
                      </span>
                    }
                  </div>

                  <div class="inventory-status">
                    @if (prod.hasUntrackedStock || prod.has_untracked_stock) {
                      <span class="status-badge in-stock">
                        ● Ships Direct · Available
                      </span>
                    } @else if ((prod.totalInventory || prod.total_inventory || 0) > 0) {
                      <span class="status-badge in-stock">
                        ● In Stock ({{ prod.totalInventory || prod.total_inventory }} ready)
                      </span>
                    } @else {
                      <span class="status-badge out-of-stock">
                        ○ Sold Out
                      </span>
                    }
                  </div>
                </div>
              </a>
            }
          </div>
        }
      </section>
    } @else {
      <!-- Platform Home: Quick Store Launch (when signed in) & Platform Highlights -->
      @if (authService.memberships().length > 0) {
        <section class="platform-section">
          <div class="section-intro">
            <h2>Your Connected Stores</h2>
            <p>Jump straight into your storefront or open Store Studio to manage orders and profit.</p>
          </div>
          <div class="stores-launch-grid">
            @for (m of authService.memberships(); track m.storeSlug) {
              <div class="store-launch-card">
                <div>
                  <span class="role-chip">{{ formatRole(m.role) }}</span>
                  <h3>{{ m.storeName || m.storeSlug }}</h3>
                </div>
                <div class="launch-actions">
                  <a routerLink="/" [queryParams]="{ store: m.storeSlug }" class="btn btn-primary btn-sm">
                    🛍️ Visit Storefront
                  </a>
                  @if (m.role === 'store_admin' || m.role === 'store_staff') {
                    <a [routerLink]="['/admin', m.storeSlug]" class="btn btn-secondary btn-sm">
                      ⚙️ Open Store Studio
                    </a>
                  }
                </div>
              </div>
            }
          </div>
        </section>
      }

      <section class="platform-section">
        <div class="section-intro">
          <h2>Built for Profitable Modern Brands</h2>
          <p>Everything merchants need to launch storefronts, track true margins, and delight shoppers.</p>
        </div>
        <div class="platform-features-grid">
          <div class="feature-card">
            <div class="feature-icon">📈</div>
            <h3>Real-Time Profit Clarity</h3>
            <p>See gross profit, product margins, slow-moving stock, and restock timing in one glance.</p>
          </div>
          <div class="feature-card">
            <div class="feature-icon">🏪</div>
            <h3>Online &amp; In-Store Counter</h3>
            <p>Run your online storefront and record in-store counter sales with unified stock sync.</p>
          </div>
          <div class="feature-card">
            <div class="feature-icon">🚚</div>
            <h3>Flexible Fulfillment</h3>
            <p>Manage in-house warehouse inventory or route supplier-fulfilled dropship orders effortlessly.</p>
          </div>
          <div class="feature-card">
            <div class="feature-icon">🔒</div>
            <h3>Private Store Workspaces</h3>
            <p>Each brand operates in its own protected workspace with custom currency, branding, and staff roles.</p>
          </div>
        </div>
      </section>
    }
  `,
  styles: [`
    .store-hero { position: relative; overflow: hidden; background: linear-gradient(135deg,#0b1120 0%,#162036 55%,#0f172a 100%); color: #fff; border-radius: 1.25rem; padding: 2.25rem 2rem; margin-bottom: 2.25rem; box-shadow: 0 20px 45px -12px rgba(15,23,42,0.35); }
    .hero-aurora { position: absolute; border-radius: 50%; filter: blur(55px); pointer-events: none; opacity: 0.45; animation: orbFloat 10s ease-in-out infinite alternate; }
    .hero-aurora-1 { width: 260px; height: 260px; background: radial-gradient(circle,#3b82f6,transparent 70%); top: -90px; right: 18%; }
    .hero-aurora-2 { width: 220px; height: 220px; background: radial-gradient(circle,#10b981,transparent 70%); bottom: -80px; left: 6%; animation-delay: -5s; }
    .hero-container { position: relative; z-index: 2; display: grid; grid-template-columns: 1.25fr 0.95fr; align-items: center; gap: 2rem; }
    .hero-left { display: flex; flex-direction: column; gap: 1.1rem; animation: fadeSlideUp 0.6s ease-out; }
    .store-meta { display: flex; align-items: center; gap: 1.25rem; }
    .store-logo { width: 68px; height: 68px; flex-shrink: 0; border-radius: 1rem; object-fit: cover; border: 2px solid rgba(255,255,255,0.25); box-shadow: 0 8px 20px rgba(0,0,0,0.3); }
    .store-official-pill, .tagline-pill { display: inline-flex; align-items: center; gap: 0.35rem; padding: 0.25rem 0.72rem; border-radius: 9999px; font-size: 0.71rem; font-weight: 700; letter-spacing: 0.04em; text-transform: uppercase; margin-bottom: 0.45rem; }
    .store-official-pill { background: rgba(255,255,255,0.12); border: 1px solid rgba(255,255,255,0.2); color: #e2e8f0; }
    .tagline-pill { background: linear-gradient(90deg,rgba(59,130,246,0.25),rgba(16,185,129,0.22)); border: 1px solid rgba(96,165,250,0.35); color: #7dd3fc; }
    .store-title { font-size: 2.15rem; font-weight: 800; letter-spacing: -0.03em; line-height: 1.15; margin-bottom: 0.4rem; color: #fff; }
    .store-tagline { font-size: 0.96rem; color: #cbd5e1; line-height: 1.55; max-width: 560px; }
    .hero-highlights { display: flex; flex-wrap: wrap; gap: 0.5rem; }
    .highlight-chip { font-size: 0.75rem; font-weight: 600; color: #e2e8f0; background: rgba(255,255,255,0.08); border: 1px solid rgba(255,255,255,0.14); padding: 0.28rem 0.7rem; border-radius: 9999px; }
    .demo-login-callout, .auth-welcome-callout { background: rgba(15,23,42,0.55); border: 1px solid rgba(255,255,255,0.14); border-radius: 0.875rem; padding: 1rem 1.15rem; font-size: 0.8125rem; max-width: 460px; backdrop-filter: blur(10px); }
    .callout-title { font-weight: 700; color: #38bdf8; display: block; margin-bottom: 0.35rem; }
    .callout-sub { margin: 0 0 0.85rem; font-size: 0.85rem; color: #cbd5e1; }
    .credentials-pills { display: flex; flex-direction: column; gap: 0.35rem; margin-bottom: 0.9rem; color: #cbd5e1; }
    .credentials-pills code { background: rgba(0,0,0,0.35); padding: 0.12rem 0.4rem; border-radius: 0.25rem; color: #f8fafc; font-family: monospace; font-size: 0.75rem; }
    .hero-auth-actions { display: flex; gap: 0.65rem; align-items: center; flex-wrap: wrap; margin-top: 0.35rem; }
    .hero-ghost-btn { background: rgba(255,255,255,0.12); border: 1px solid rgba(255,255,255,0.25); color: #fff; }
    .hero-ghost-btn:hover { background: rgba(255,255,255,0.2); text-decoration: none; }
    .hero-visual-stage { display: flex; justify-content: flex-end; }
    .visual-frame { position: relative; display: block; width: 100%; max-width: 390px; height: 290px; border-radius: 1rem; overflow: hidden; border: 1px solid rgba(255,255,255,0.16); box-shadow: 0 18px 36px rgba(0,0,0,0.45); background: #0b1120; }
    .visual-link { text-decoration: none; transition: transform 0.25s ease, border-color 0.25s ease; }
    .visual-link:hover { transform: translateY(-3px); border-color: rgba(125,211,252,0.45); text-decoration: none; }
    .hero-motion-img { width: 100%; height: 100%; object-fit: cover; animation: kenBurns 16s ease-in-out infinite alternate; will-change: transform; }
    .visual-scrim { position: absolute; inset: 0; background: linear-gradient(180deg, rgba(11,17,32,0.15) 0%, rgba(11,17,32,0.75) 100%); }
    .motion-card { position: absolute; display: flex; align-items: center; gap: 0.6rem; padding: 0.55rem 0.85rem; border-radius: 0.75rem; background: rgba(15,23,42,0.78); border: 1px solid rgba(255,255,255,0.18); backdrop-filter: blur(10px); color: #fff; box-shadow: 0 8px 20px rgba(0,0,0,0.3); }
    .motion-card strong { display: block; font-size: 0.76rem; line-height: 1.2; }
    .motion-card small { display: block; font-size: 0.68rem; color: #94a3b8; }
    .motion-card-top { top: 0.85rem; left: 0.85rem; animation: floatCard 5.5s ease-in-out infinite; }
    .motion-card-bottom { bottom: 0.85rem; right: 0.85rem; animation: floatCard 6.5s ease-in-out infinite reverse; }
    .motion-dot { width: 9px; height: 9px; border-radius: 50%; flex-shrink: 0; }
    .motion-dot.green { background: #10b981; box-shadow: 0 0 10px #10b981; }
    .motion-dot.blue { background: #38bdf8; box-shadow: 0 0 10px #38bdf8; }
    @keyframes kenBurns { 0% { transform: scale(1) translate3d(0,0,0); } 100% { transform: scale(1.09) translate3d(-1.5%,-2%,0); } }
    @keyframes orbFloat { 0% { transform: translate3d(0,0,0) scale(1); } 100% { transform: translate3d(18px,-14px,0) scale(1.12); } }
    @keyframes floatCard { 0%, 100% { transform: translateY(0); } 50% { transform: translateY(-6px); } }
    @keyframes fadeSlideUp { from { opacity: 0; transform: translateY(10px); } to { opacity: 1; transform: translateY(0); } }
    @media (prefers-reduced-motion: reduce) { .hero-motion-img, .hero-aurora, .motion-card-top, .motion-card-bottom, .hero-left { animation: none !important; } }

    .catalog-header {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 1.5rem;
      margin-bottom: 2rem;
      flex-wrap: wrap;
    }
    .category-tabs {
      display: flex;
      gap: 0.5rem;
      overflow-x: auto;
      padding-bottom: 0.25rem;
    }
    .tab-btn {
      background: #f1f5f9;
      color: #475569;
      border: 1px solid #e2e8f0;
      padding: 0.5rem 1rem;
      border-radius: 9999px;
      font-size: 0.875rem;
      font-weight: 600;
      cursor: pointer;
      transition: all 0.2s ease;
      white-space: nowrap;
    }
    .tab-btn:hover {
      background: #e2e8f0;
      color: #0f172a;
    }
    .tab-btn.active {
      background: #0f172a;
      color: #ffffff;
      border-color: #0f172a;
    }
    .search-box {
      position: relative;
      min-width: 280px;
      flex: 1;
      max-width: 380px;
    }
    .search-input {
      width: 100%;
      padding: 0.6rem 2.25rem 0.6rem 2.25rem;
      border-radius: 9999px;
      border: 1px solid #cbd5e1;
      font-size: 0.875rem;
      outline: none;
      transition: border-color 0.2s;
    }
    .search-input:focus {
      border-color: #3b82f6;
      box-shadow: 0 0 0 3px rgba(59, 130, 246, 0.15);
    }
    .search-icon {
      position: absolute;
      left: 0.75rem;
      top: 50%;
      transform: translateY(-50%);
      font-size: 0.875rem;
      color: #94a3b8;
    }
    .clear-search-btn {
      position: absolute;
      right: 0.75rem;
      top: 50%;
      transform: translateY(-50%);
      background: none;
      border: none;
      font-size: 0.75rem;
      color: #94a3b8;
      cursor: pointer;
    }

    .products-grid {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(min(260px, 100%), 1fr));
      gap: 1.75rem;
    }
    @media (max-width: 900px) {
      .hero-container {
        grid-template-columns: 1fr;
      }
      .hero-visual-stage {
        justify-content: flex-start;
      }
      .visual-frame {
        max-width: 100%;
        height: 220px;
      }
    }
    @media (max-width: 640px) {
      .store-hero {
        padding: 1.5rem 1.15rem;
        margin-bottom: 1.5rem;
      }
      .store-meta {
        flex-direction: column;
        align-items: flex-start;
        gap: 0.85rem;
      }
      .store-logo {
        width: 56px;
        height: 56px;
      }
      .store-title {
        font-size: 1.45rem;
      }
      .demo-login-callout, .auth-welcome-callout {
        min-width: 0;
        width: 100%;
      }
      .visual-frame {
        height: 190px;
      }
      .catalog-header {
        gap: 0.85rem;
        margin-bottom: 1.25rem;
      }
      .category-tabs {
        width: 100%;
      }
      .search-box {
        min-width: 0;
        max-width: 100%;
        width: 100%;
      }
      .products-grid {
        gap: 1rem;
      }
    }
    .product-card, .product-skeleton-card, .store-launch-card, .feature-card {
      background: #fff;
      border: 1px solid #e2e8f0;
      border-radius: 0.875rem;
      display: flex;
      flex-direction: column;
    }
    .product-card {
      overflow: hidden;
      text-decoration: none;
      color: inherit;
      transition: transform 0.2s ease, box-shadow 0.2s ease, border-color 0.2s ease;
    }
    .product-card:hover {
      transform: translateY(-4px);
      box-shadow: 0 12px 24px -6px rgba(0, 0, 0, 0.08);
      border-color: #cbd5e1;
    }
    .product-img-wrapper {
      position: relative;
      width: 100%;
      aspect-ratio: 1;
      background: #f8fafc;
      overflow: hidden;
    }
    .product-img {
      width: 100%;
      height: 100%;
      object-fit: cover;
      transition: transform 0.3s ease;
    }
    .product-img-placeholder {
      width: 100%;
      height: 100%;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      gap: 0.5rem;
      background: #f1f5f9;
      color: #94a3b8;
    }
    .placeholder-svg {
      width: 48px;
      height: 48px;
    }
    .placeholder-txt {
      font-size: 0.75rem;
      font-weight: 600;
      letter-spacing: 0.02em;
    }
    .product-card:hover .product-img {
      transform: scale(1.04);
    }
    .badge-featured {
      position: absolute;
      top: 0.75rem;
      left: 0.75rem;
      background: #0f172a;
      color: #ffffff;
      font-size: 0.6875rem;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      padding: 0.25rem 0.5rem;
      border-radius: 0.375rem;
    }
    .product-info {
      padding: 1.25rem;
      display: flex;
      flex-direction: column;
      flex: 1;
    }
    .category-pill {
      font-size: 0.75rem;
      font-weight: 600;
      color: #64748b;
      text-transform: uppercase;
      letter-spacing: 0.04em;
      margin-bottom: 0.35rem;
    }
    .product-name {
      font-size: 1.0625rem;
      font-weight: 700;
      color: #0f172a;
      margin-bottom: 0.5rem;
      line-height: 1.3;
    }
    .product-pricing {
      display: flex;
      align-items: baseline;
      gap: 0.5rem;
      margin-top: auto;
      margin-bottom: 0.75rem;
    }
    .price {
      font-size: 1.125rem;
      font-weight: 800;
      color: #0f172a;
    }
    .compare-price {
      font-size: 0.875rem;
      color: #94a3b8;
      text-decoration: line-through;
    }
    .inventory-status {
      font-size: 0.75rem;
      font-weight: 500;
    }
    .status-badge {
      display: inline-flex;
      align-items: center;
      gap: 0.3rem;
    }
    .status-badge.in-stock {
      color: #16a34a;
    }
    .status-badge.out-of-stock {
      color: #dc2626;
    }

    .empty-state {
      text-align: center;
      padding: 5rem 1rem;
      background: #ffffff;
      border: 1px dashed #cbd5e1;
      border-radius: 1rem;
    }
    .empty-icon {
      font-size: 3rem;
      margin-bottom: 0.75rem;
    }
    .empty-state h3 {
      font-size: 1.25rem;
      font-weight: 700;
      color: #0f172a;
      margin-bottom: 0.35rem;
    }
    .empty-state p {
      color: #64748b;
      font-size: 0.9375rem;
      margin-bottom: 1.25rem;
    }

    .product-skeleton-card { padding: 1rem; gap: 0.75rem; }
    .skeleton-img, .skeleton-text { background: #e2e8f0; animation: pulse 1.5s infinite; }
    .skeleton-img { width: 100%; aspect-ratio: 1; border-radius: 0.5rem; }
    .skeleton-text { border-radius: 0.25rem; }
    .skeleton-title { height: 1.2rem; width: 70%; }
    .skeleton-sub { height: 0.9rem; width: 40%; }
    @keyframes pulse { 0%, 100% { opacity: 0.6; } 50% { opacity: 0.3; } }
    .platform-section { margin-bottom: 2.25rem; }
    .section-intro { margin-bottom: 1.15rem; }
    .section-intro h2 { font-size: 1.35rem; font-weight: 800; color: #0f172a; margin-bottom: 0.25rem; }
    .section-intro p { font-size: 0.9rem; color: #64748b; }
    .stores-launch-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(300px, 100%), 1fr)); gap: 1rem; }
    .store-launch-card { border-color: #cbd5e1; padding: 1.25rem; gap: 0.9rem; box-shadow: var(--shadow-sm); }
    .store-launch-card h3 { margin: 0.35rem 0 0; font-size: 1.1rem; font-weight: 700; color: #0f172a; }
    .role-chip { display: inline-block; background: #eff6ff; color: #1d4ed8; font-size: 0.6875rem; font-weight: 700; padding: 0.15rem 0.5rem; border-radius: 9999px; text-transform: uppercase; }
    .launch-actions { display: flex; gap: 0.5rem; flex-wrap: wrap; }
    .platform-features-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(230px, 100%), 1fr)); gap: 1.15rem; }
    .feature-card { padding: 1.35rem; }
    .feature-icon { font-size: 1.75rem; margin-bottom: 0.65rem; }
    .feature-card h3 { font-size: 1rem; font-weight: 700; color: #0f172a; margin-bottom: 0.35rem; }
    .feature-card p { font-size: 0.85rem; color: #64748b; line-height: 1.5; margin: 0; }
    .search-mode-bar { display:flex; align-items:center; gap:.6rem; margin:-.75rem 0 1.25rem; font-size:.8rem; color:#64748b; }
    .search-mode-pill { padding:.18rem .6rem; border-radius:9999px; font-size:.72rem; font-weight:700; background:#f1f5f9; color:#475569; }
    .search-mode-pill.hybrid { background:#eff6ff; color:#1d4ed8; }
  `]
})
export class StorefrontHomeComponent {
  readonly authService = inject(AuthService);
  readonly tenantContext = inject(TenantContextService);
  private readonly catalogService = inject(CatalogService);
  readonly isProduction = environment.production;

  readonly categories = signal<Category[]>([]);
  readonly products = signal<ProductListItem[]>([]);
  readonly selectedCategorySlug = signal<string | null>(null);
  readonly isLoading = signal<boolean>(false);
  readonly brokenImages = signal<Record<string, boolean>>({});
  readonly storeLogoBroken = signal<boolean>(false);

  readonly activeStoreQueryParams = computed(() => {
    const slug = this.tenantContext.activeStoreSlug();
    return slug ? { store: slug } : {};
  });

  readonly primaryMembership = computed(() => {
    const list = this.authService.memberships();
    if (!list.length) return null;
    return (
      list.find((m) => m.role === 'store_admin') ||
      list.find((m) => m.role === 'store_staff') ||
      list[0]
    );
  });

  readonly spotlightProduct = computed(() => {
    const list = this.products();
    const broken = this.brokenImages();
    return (
      list.find(
        (p) =>
          (p.isFeatured || p.is_featured) &&
          (p.thumbnailUrl || p.thumbnail_url) &&
          !broken[p.id]
      ) ||
      list.find((p) => (p.thumbnailUrl || p.thumbnail_url) && !broken[p.id]) ||
      null
    );
  });

  readonly lastSearchMode = signal<'hybrid' | 'lexical' | null>(null);
  searchQuery = '';
  private searchTimeout: any;
  private lastLoadedSlug = '';

  constructor() {
    effect(
      () => {
        const tenant = this.tenantContext.currentTenant();
        if (!tenant) {
          this.lastLoadedSlug = '';
          this.categories.set([]);
          this.products.set([]);
          this.isLoading.set(false);
          return;
        }
        if (tenant.slug !== this.lastLoadedSlug) {
          this.lastLoadedSlug = tenant.slug;
          this.selectedCategorySlug.set(null);
          this.searchQuery = '';
          this.storeLogoBroken.set(false);
          this.loadCatalogData(tenant.slug);
        }
      },
      { allowSignalWrites: true }
    );
  }

  hasStoreStudioAccess(storeSlug: string): boolean {
    const user = this.authService.currentUser();
    if (!user) return false;
    if (user.isPlatformAdmin) return true;
    return user.memberships.some(
      (m) => m.storeSlug === storeSlug && (m.role === 'store_admin' || m.role === 'store_staff')
    );
  }

  formatRole(role: string): string {
    if (role === 'store_admin') return 'Store Owner';
    if (role === 'store_staff') return 'Store Staff';
    return 'Customer';
  }

  markImageBroken(productId: string): void {
    this.brokenImages.update((prev) => ({ ...prev, [productId]: true }));
  }

  loadCatalogData(storeSlug?: string): void {
    const target = storeSlug || this.tenantContext.currentTenant()?.slug;
    if (!target) {
      this.isLoading.set(false);
      return;
    }
    this.isLoading.set(true);

    this.catalogService.getCategories(target).subscribe({
      next: (cats) => this.categories.set(cats),
      error: (err) => console.error('Failed to load categories', err),
    });

    this.fetchProducts(target);
  }

  fetchProducts(storeSlug?: string): void {
    const target = storeSlug || this.tenantContext.currentTenant()?.slug;
    if (!target) {
      this.isLoading.set(false);
      return;
    }
    this.isLoading.set(true);
    const categorySlug = this.selectedCategorySlug() || undefined;
    const search = this.searchQuery.trim() || undefined;

    if (search) {
      this.catalogService
        .smartSearch({
          q: search,
          storeSlug: target,
          categorySlug,
          limit: 24,
        })
        .subscribe({
          next: (res) => {
            this.lastSearchMode.set(res.mode);
            this.products.set(res.hits.map((h) => h.product));
            this.isLoading.set(false);
          },
          error: (err) => {
            console.error('Smart search failed', err);
            this.lastSearchMode.set(null);
            this.isLoading.set(false);
          },
        });
      return;
    }

    this.lastSearchMode.set(null);
    this.catalogService
      .getProducts({
        storeSlug: target,
        categorySlug,
      })
      .subscribe({
        next: (items) => {
          this.products.set(items);
          this.isLoading.set(false);
        },
        error: (err) => {
          console.error('Failed to load products', err);
          this.isLoading.set(false);
        },
      });
  }

  onSelectCategory(slug: string | null): void {
    this.selectedCategorySlug.set(slug);
    this.fetchProducts();
  }

  onSearchInput(): void {
    clearTimeout(this.searchTimeout);
    this.searchTimeout = setTimeout(() => {
      this.fetchProducts();
    }, 300);
  }

  clearSearch(): void {
    this.searchQuery = '';
    this.lastSearchMode.set(null);
    this.fetchProducts();
  }

  resetFilters(): void {
    this.searchQuery = '';
    this.selectedCategorySlug.set(null);
    this.lastSearchMode.set(null);
    this.fetchProducts();
  }
}
