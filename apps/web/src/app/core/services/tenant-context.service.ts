import { Injectable, computed, inject, signal } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Tenant } from '../models/tenant.models';
import { Observable, tap, catchError, of } from 'rxjs';
import { resolveCurrencySymbol } from '../../shared/pipes/store-currency.pipe';

@Injectable({
  providedIn: 'root',
})
export class TenantContextService {
  private readonly http = inject(HttpClient);

  private readonly _currentTenant = signal<Tenant | null>(null);
  readonly currentTenant = this._currentTenant.asReadonly();
  readonly currencyCode = computed(() => (this._currentTenant()?.currency || 'INR').toUpperCase());
  readonly currencySymbol = computed(() => resolveCurrencySymbol(this.currencyCode()));

  private readonly _activeStoreSlug = signal<string>(this.determineInitialSlug());
  readonly activeStoreSlug = this._activeStoreSlug.asReadonly();

  determineInitialSlug(): string {
    if (typeof window !== 'undefined') {
      // 1. Check URL query parameters: ?store=slug or ?tenant=slug
      const urlParams = new URLSearchParams(window.location.search);
      const querySlug = urlParams.get('store') || urlParams.get('tenant');
      if (querySlug) {
        return querySlug.toLowerCase().trim();
      }

      // 2. Check Subdomain (e.g. store1.localhost:4200 or store1.yourdomain.com)
      const hostname = window.location.hostname.toLowerCase();
      if (!hostname.endsWith('.onrender.com')) {
        const parts = hostname.split('.');
        if (parts.length > 1 && !['localhost', '127', 'www', 'api', 'platform'].includes(parts[0])) {
          return parts[0];
        }
      }
    }
    return '';
  }

  private hasCustomDomainHost(): boolean {
    if (typeof window === 'undefined') return false;
    const host = window.location.hostname.toLowerCase();
    return (
      host !== 'localhost' &&
      host !== '127.0.0.1' &&
      !host.endsWith('.onrender.com')
    );
  }

  setActiveStoreSlug(slug: string): void {
    const clean = (slug || '').toLowerCase().trim();
    this._activeStoreSlug.set(clean);
    if (!clean) {
      this._currentTenant.set(null);
      return;
    }
    this.loadCurrentTenant(clean).subscribe();
  }

  clearStoreContext(): void {
    this._activeStoreSlug.set('');
    this._currentTenant.set(null);
  }

  loadCurrentTenant(slug?: string): Observable<Tenant | null> {
    const targetSlug = (slug !== undefined ? slug : this._activeStoreSlug()).trim();
    if (!targetSlug) {
      if (this.hasCustomDomainHost()) {
        return this.http.get<Tenant>('/api/v1/tenants/current').pipe(
          tap((tenant) => {
            this._currentTenant.set(tenant);
            this._activeStoreSlug.set(tenant.slug);
          }),
          catchError(() => {
            this._currentTenant.set(null);
            return of(null);
          })
        );
      }
      this._currentTenant.set(null);
      return of(null);
    }

    return this.http.get<Tenant>(`/api/v1/tenants/${targetSlug}`).pipe(
      tap((tenant) => this._currentTenant.set(tenant)),
      catchError(() => {
        this._currentTenant.set(null);
        return of(null);
      })
    );
  }

  setTenant(tenant: Tenant | null): void {
    this._currentTenant.set(tenant);
  }
}
