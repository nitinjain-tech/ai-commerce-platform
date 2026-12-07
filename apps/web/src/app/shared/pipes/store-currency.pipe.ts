import { Pipe, PipeTransform, inject } from '@angular/core';
import { TenantContextService } from '../../core/services/tenant-context.service';

export const CURRENCY_SYMBOLS: Record<string, string> = {
  INR: '₹',
  USD: '$',
  EUR: '€',
  GBP: '£',
  CAD: 'CA$',
  AUD: 'A$',
  SGD: 'S$',
  JPY: '¥',
  AED: 'AED ',
};

export const SUPPORTED_CURRENCIES: Array<{ code: string; symbol: string; label: string }> = [
  { code: 'INR', symbol: '₹', label: 'INR (₹) — Indian Rupee' },
  { code: 'USD', symbol: '$', label: 'USD ($) — US Dollar' },
  { code: 'EUR', symbol: '€', label: 'EUR (€) — Euro' },
  { code: 'GBP', symbol: '£', label: 'GBP (£) — British Pound' },
  { code: 'CAD', symbol: 'CA$', label: 'CAD (CA$) — Canadian Dollar' },
  { code: 'AUD', symbol: 'A$', label: 'AUD (A$) — Australian Dollar' },
  { code: 'SGD', symbol: 'S$', label: 'SGD (S$) — Singapore Dollar' },
  { code: 'AED', symbol: 'AED ', label: 'AED — UAE Dirham' },
  { code: 'JPY', symbol: '¥', label: 'JPY (¥) — Japanese Yen' },
];

export function resolveCurrencySymbol(code?: string | null): string {
  const clean = (code || 'INR').trim().toUpperCase();
  return CURRENCY_SYMBOLS[clean] || `${clean} `;
}

@Pipe({
  name: 'storeCurrency',
  standalone: true,
  pure: false,
})
export class StoreCurrencyPipe implements PipeTransform {
  private readonly tenantContext = inject(TenantContextService);

  transform(value: number | string | null | undefined, currencyCode?: string | null): string {
    const num = Number(value ?? 0);
    const activeCode = (currencyCode || this.tenantContext.currentTenant()?.currency || 'INR')
      .trim()
      .toUpperCase();
    const symbol = resolveCurrencySymbol(activeCode);
    const locale = activeCode === 'INR' ? 'en-IN' : 'en-US';
    const formatted = Number.isFinite(num)
      ? num.toLocaleString(locale, { minimumFractionDigits: 2, maximumFractionDigits: 2 })
      : '0.00';
    return `${symbol}${formatted}`;
  }
}
