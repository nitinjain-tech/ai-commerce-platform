import { Injectable, inject } from '@angular/core';
import { HttpClient, HttpParams } from '@angular/common/http';
import { Observable } from 'rxjs';
import {
  InventoryAdjustRequest,
  InventoryMovement,
  InventorySkuItem,
  InventorySummary,
  Order,
} from '../models/commerce.models';

@Injectable({
  providedIn: 'root',
})
export class CommerceAdminService {
  private readonly http = inject(HttpClient);

  getInventory(
    storeSlug: string,
    status?: string,
    search?: string
  ): Observable<InventorySummary> {
    let params = new HttpParams();
    if (status && status !== 'all') params = params.set('status', status);
    if (search) params = params.set('search', search);
    return this.http.get<InventorySummary>(`/api/v1/admin/stores/${storeSlug}/inventory`, {
      params,
    });
  }

  adjustInventory(
    storeSlug: string,
    variantId: string,
    payload: InventoryAdjustRequest
  ): Observable<InventorySkuItem> {
    return this.http.post<InventorySkuItem>(
      `/api/v1/admin/stores/${storeSlug}/inventory/${variantId}/adjust`,
      payload
    );
  }

  getSkuMovements(storeSlug: string, variantId: string): Observable<InventoryMovement[]> {
    return this.http.get<InventoryMovement[]>(
      `/api/v1/admin/stores/${storeSlug}/inventory/${variantId}/movements`
    );
  }

  listStoreOrders(
    storeSlug: string,
    status?: string,
    search?: string
  ): Observable<Order[]> {
    let params = new HttpParams();
    if (status && status !== 'all') params = params.set('status', status);
    if (search) params = params.set('search', search);
    return this.http.get<Order[]>(`/api/v1/admin/stores/${storeSlug}/orders`, { params });
  }

  updateOrderStatus(
    storeSlug: string,
    orderId: string,
    status: Order['status'],
    note?: string
  ): Observable<Order> {
    return this.http.patch<Order>(
      `/api/v1/admin/stores/${storeSlug}/orders/${orderId}/status`,
      { status, note }
    );
  }

  listMyOrders(): Observable<Order[]> {
    return this.http.get<Order[]>('/api/v1/customer/orders');
  }
}
