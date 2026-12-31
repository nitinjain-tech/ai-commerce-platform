import { Injectable, inject } from '@angular/core';
import { HttpClient, HttpParams } from '@angular/common/http';
import { Observable } from 'rxjs';
import {
  DropshipFulfillmentUpdateRequest,
  InventoryAdjustRequest,
  InventoryImportResult,
  InventoryMovement,
  InventorySkuItem,
  InventorySummary,
  OfflineSaleRequest,
  Order,
  PlatformPlanUpdateRequest,
  PlatformSubscriptionOverview,
  StoreAnalyticsOverview,
  StoreCustomer,
  StoreSettingsUpdateRequest,
  StoreStaffInviteRequest,
  StoreStaffMember,
  StoreStaffUpdateRequest,
  SubscriptionPlan,
  Supplier,
  SupplierUpsertRequest,
  TenantSubscription,
} from '../models/commerce.models';
import { Tenant } from '../models/tenant.models';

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
    note?: string,
    tracking?: { carrier?: string; trackingNumber?: string; trackingUrl?: string }
  ): Observable<Order> {
    return this.http.patch<Order>(
      `/api/v1/admin/stores/${storeSlug}/orders/${orderId}/status`,
      { status, note, ...tracking }
    );
  }

  listMyOrders(): Observable<Order[]> {
    return this.http.get<Order[]>('/api/v1/customer/orders');
  }

  exportInventoryCsv(storeSlug: string): Observable<Blob> {
    return this.http.get(`/api/v1/admin/stores/${storeSlug}/inventory/export.csv`, {
      responseType: 'blob',
    });
  }

  downloadSampleInventoryCsv(storeSlug: string): Observable<Blob> {
    return this.http.get(`/api/v1/admin/stores/${storeSlug}/inventory/sample.csv`, {
      responseType: 'blob',
    });
  }

  importInventoryCsv(storeSlug: string, file: File): Observable<InventoryImportResult> {
    const formData = new FormData();
    formData.append('file', file);
    return this.http.post<InventoryImportResult>(
      `/api/v1/admin/stores/${storeSlug}/inventory/import`,
      formData
    );
  }

  listStoreCustomers(storeSlug: string, search?: string): Observable<StoreCustomer[]> {
    let params = new HttpParams();
    if (search) params = params.set('search', search);
    return this.http.get<StoreCustomer[]>(`/api/v1/admin/stores/${storeSlug}/customers`, {
      params,
    });
  }

  listSubscriptionPlans(): Observable<SubscriptionPlan[]> {
    return this.http.get<SubscriptionPlan[]>('/api/v1/subscriptions/plans');
  }

  getStoreSubscription(storeSlug: string): Observable<TenantSubscription> {
    return this.http.get<TenantSubscription>(`/api/v1/admin/stores/${storeSlug}/subscription`);
  }

  changeStorePlan(
    storeSlug: string,
    planCode: string,
    billingCycle: 'monthly' | 'yearly'
  ): Observable<TenantSubscription> {
    return this.http.post<TenantSubscription>(
      `/api/v1/admin/stores/${storeSlug}/subscription/change-plan`,
      { planCode, billingCycle }
    );
  }

  requestStorePlanUpgrade(
    storeSlug: string,
    planCode: string,
    billingCycle: 'monthly' | 'yearly',
    note?: string
  ): Observable<TenantSubscription> {
    return this.http.post<TenantSubscription>(
      `/api/v1/admin/stores/${storeSlug}/subscription/request-upgrade`,
      { planCode, billingCycle, note }
    );
  }

  getPlatformSubscriptions(): Observable<PlatformSubscriptionOverview> {
    return this.http.get<PlatformSubscriptionOverview>('/api/v1/platform/subscriptions');
  }

  listPlatformPlans(): Observable<SubscriptionPlan[]> {
    return this.http.get<SubscriptionPlan[]>('/api/v1/platform/subscriptions/plans');
  }

  updatePlatformPlanCurrency(currency: string): Observable<SubscriptionPlan[]> {
    return this.http.patch<SubscriptionPlan[]>('/api/v1/platform/subscriptions/currency', {
      currency,
    });
  }

  updatePlatformPlan(
    planCode: string,
    payload: PlatformPlanUpdateRequest
  ): Observable<SubscriptionPlan> {
    return this.http.patch<SubscriptionPlan>(
      `/api/v1/platform/subscriptions/plans/${planCode}`,
      payload
    );
  }

  platformUpdateSubscription(
    tenantId: string,
    payload: { planCode?: string; status?: string; billingCycle?: string }
  ): Observable<TenantSubscription> {
    return this.http.patch<TenantSubscription>(`/api/v1/platform/subscriptions/${tenantId}`, payload);
  }

  approveUpgradeRequest(tenantId: string): Observable<TenantSubscription> {
    return this.http.post<TenantSubscription>(
      `/api/v1/platform/subscriptions/${tenantId}/approve-upgrade`,
      {}
    );
  }

  rejectUpgradeRequest(tenantId: string): Observable<TenantSubscription> {
    return this.http.post<TenantSubscription>(
      `/api/v1/platform/subscriptions/${tenantId}/reject-upgrade`,
      {}
    );
  }

  getStoreAnalytics(storeSlug: string, days = 30): Observable<StoreAnalyticsOverview> {
    const params = new HttpParams().set('days', days);
    return this.http.get<StoreAnalyticsOverview>(
      `/api/v1/admin/stores/${storeSlug}/analytics`,
      { params }
    );
  }

  recordOfflineSale(storeSlug: string, payload: OfflineSaleRequest): Observable<Order> {
    return this.http.post<Order>(
      `/api/v1/admin/stores/${storeSlug}/orders/offline-sale`,
      payload
    );
  }

  getStoreSettings(storeSlug: string): Observable<Tenant> {
    return this.http.get<Tenant>(`/api/v1/admin/stores/${storeSlug}/settings`);
  }

  updateStoreSettings(storeSlug: string, payload: StoreSettingsUpdateRequest): Observable<Tenant> {
    return this.http.patch<Tenant>(`/api/v1/admin/stores/${storeSlug}/settings`, payload);
  }

  listStoreStaff(storeSlug: string): Observable<StoreStaffMember[]> {
    return this.http.get<StoreStaffMember[]>(`/api/v1/admin/stores/${storeSlug}/staff`);
  }

  inviteStoreStaff(storeSlug: string, payload: StoreStaffInviteRequest): Observable<StoreStaffMember> {
    return this.http.post<StoreStaffMember>(`/api/v1/admin/stores/${storeSlug}/staff`, payload);
  }

  updateStoreStaff(
    storeSlug: string,
    userId: string,
    payload: StoreStaffUpdateRequest
  ): Observable<StoreStaffMember> {
    return this.http.patch<StoreStaffMember>(
      `/api/v1/admin/stores/${storeSlug}/staff/${userId}`,
      payload
    );
  }

  removeStoreStaff(storeSlug: string, userId: string): Observable<void> {
    return this.http.delete<void>(`/api/v1/admin/stores/${storeSlug}/staff/${userId}`);
  }

  updatePlatformTenant(
    tenantId: string,
    payload: { dropshippingEnabled?: boolean; isActive?: boolean; domain?: string; name?: string }
  ): Observable<Tenant> {
    return this.http.patch<Tenant>(`/api/v1/tenants/${tenantId}`, payload);
  }

  listSuppliers(storeSlug: string, activeOnly = false): Observable<Supplier[]> {
    let params = new HttpParams();
    if (activeOnly) params = params.set('activeOnly', 'true');
    return this.http.get<Supplier[]>(`/api/v1/admin/stores/${storeSlug}/dropshipping/suppliers`, {
      params,
    });
  }

  createSupplier(storeSlug: string, payload: SupplierUpsertRequest): Observable<Supplier> {
    return this.http.post<Supplier>(
      `/api/v1/admin/stores/${storeSlug}/dropshipping/suppliers`,
      payload
    );
  }

  updateSupplier(
    storeSlug: string,
    supplierId: string,
    payload: Partial<SupplierUpsertRequest>
  ): Observable<Supplier> {
    return this.http.patch<Supplier>(
      `/api/v1/admin/stores/${storeSlug}/dropshipping/suppliers/${supplierId}`,
      payload
    );
  }

  deleteSupplier(storeSlug: string, supplierId: string): Observable<void> {
    return this.http.delete<void>(
      `/api/v1/admin/stores/${storeSlug}/dropshipping/suppliers/${supplierId}`
    );
  }

  listDropshipOrders(storeSlug: string, fulfillmentStatus?: string): Observable<Order[]> {
    let params = new HttpParams();
    if (fulfillmentStatus && fulfillmentStatus !== 'all') {
      params = params.set('fulfillmentStatus', fulfillmentStatus);
    }
    return this.http.get<Order[]>(`/api/v1/admin/stores/${storeSlug}/dropshipping/orders`, {
      params,
    });
  }

  fulfillDropshipOrder(
    storeSlug: string,
    orderId: string,
    payload: DropshipFulfillmentUpdateRequest
  ): Observable<Order> {
    return this.http.patch<Order>(
      `/api/v1/admin/stores/${storeSlug}/dropshipping/orders/${orderId}/fulfill`,
      payload
    );
  }
}
