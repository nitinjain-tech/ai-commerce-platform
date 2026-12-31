import { Injectable, inject } from '@angular/core';
import { HttpClient, HttpHeaders, HttpParams } from '@angular/common/http';
import { Observable } from 'rxjs';
import {
  AIPingResponse,
  AIPlatformConfig,
  AIPlatformConfigUpdate,
  AIUsageLogItem,
  AnalyticsBriefFocus,
  AnalyticsBriefResponse,
  ConversationHistoryRead,
  PlatformAIUsageOverview,
  ProductCopyRequest,
  ProductCopyResponse,
  SearchIndexStatus,
  SearchReindexResponse,
  StoreAIStatus,
  StoreAIUsageSummary,
  StorefrontAIStatus,
  StorefrontChatResponse,
  TenantAIConfigUpdate,
  TenantAIStatus,
} from '../models/ai.models';
import { PlatformPlanUpdateRequest, SubscriptionPlan } from '../models/commerce.models';

@Injectable({
  providedIn: 'root',
})
export class AIService {
  private readonly http = inject(HttpClient);

  // ── Platform Super Admin ─────────────────────────────────────────────────
  getPlatformConfig(): Observable<AIPlatformConfig> {
    return this.http.get<AIPlatformConfig>('/api/v1/platform/ai/config');
  }

  updatePlatformConfig(payload: AIPlatformConfigUpdate): Observable<AIPlatformConfig> {
    return this.http.patch<AIPlatformConfig>('/api/v1/platform/ai/config', payload);
  }

  listPlatformTenantStatuses(): Observable<TenantAIStatus[]> {
    return this.http.get<TenantAIStatus[]>('/api/v1/platform/ai/tenants');
  }

  updateTenantAIConfig(
    tenantId: string,
    payload: TenantAIConfigUpdate
  ): Observable<TenantAIStatus> {
    return this.http.patch<TenantAIStatus>(
      `/api/v1/platform/ai/tenants/${tenantId}`,
      payload
    );
  }

  getPlatformUsage(days = 30): Observable<PlatformAIUsageOverview> {
    const params = new HttpParams().set('days', days.toString());
    return this.http.get<PlatformAIUsageOverview>('/api/v1/platform/ai/usage', { params });
  }

  listPlatformLogs(status?: 'success' | 'error' | 'blocked', limit = 25): Observable<AIUsageLogItem[]> {
    let params = new HttpParams().set('limit', limit.toString());
    if (status) params = params.set('status', status);
    return this.http.get<AIUsageLogItem[]>('/api/v1/platform/ai/logs', { params });
  }

  listPlatformPlans(): Observable<SubscriptionPlan[]> {
    return this.http.get<SubscriptionPlan[]>('/api/v1/platform/subscriptions/plans');
  }

  updatePlanAI(planCode: string, payload: PlatformPlanUpdateRequest): Observable<SubscriptionPlan> {
    return this.http.patch<SubscriptionPlan>(
      `/api/v1/platform/subscriptions/plans/${planCode}`,
      payload
    );
  }

  // ── Store Admin Copilot ──────────────────────────────────────────────────
  getStoreStatus(storeSlug: string): Observable<StoreAIStatus> {
    return this.http.get<StoreAIStatus>(`/api/v1/admin/stores/${storeSlug}/ai/status`);
  }

  getStoreUsage(storeSlug: string, days = 30): Observable<StoreAIUsageSummary> {
    const params = new HttpParams().set('days', days.toString());
    return this.http.get<StoreAIUsageSummary>(`/api/v1/admin/stores/${storeSlug}/ai/usage`, {
      params,
    });
  }

  ping(storeSlug: string, prompt?: string): Observable<AIPingResponse> {
    return this.http.post<AIPingResponse>(`/api/v1/admin/stores/${storeSlug}/ai/ping`, {
      prompt: prompt || 'Confirm DhanDesk AI gateway connectivity in one short sentence.',
    });
  }

  generateAnalyticsBrief(
    storeSlug: string,
    periodDays: 7 | 30 | 90,
    focus: AnalyticsBriefFocus = 'balanced'
  ): Observable<AnalyticsBriefResponse> {
    return this.http.post<AnalyticsBriefResponse>(
      `/api/v1/admin/stores/${storeSlug}/ai/analytics-brief`,
      { periodDays, focus }
    );
  }

  generateProductCopy(
    storeSlug: string,
    payload: ProductCopyRequest
  ): Observable<ProductCopyResponse> {
    return this.http.post<ProductCopyResponse>(
      `/api/v1/admin/stores/${storeSlug}/ai/product-copy`,
      payload
    );
  }

  getSearchIndexStatus(storeSlug: string): Observable<SearchIndexStatus> {
    return this.http.get<SearchIndexStatus>(
      `/api/v1/admin/stores/${storeSlug}/ai/search/status`
    );
  }

  reindexCatalogSearch(
    storeSlug: string,
    force = false,
    batchSize = 20
  ): Observable<SearchReindexResponse> {
    return this.http.post<SearchReindexResponse>(
      `/api/v1/admin/stores/${storeSlug}/ai/search/reindex`,
      { force, batchSize }
    );
  }

  // ── Public Storefront Shopping Assistant ─────────────────────────────────
  getStorefrontAIStatus(storeSlug: string): Observable<StorefrontAIStatus> {
    const params = new HttpParams().set('storeSlug', storeSlug);
    return this.http.get<StorefrontAIStatus>('/api/v1/storefront/ai/status', { params });
  }

  sendStorefrontChat(
    storeSlug: string,
    message: string,
    conversationId?: string | null,
    sessionToken?: string | null
  ): Observable<StorefrontChatResponse> {
    const params = new HttpParams().set('storeSlug', storeSlug);
    let headers = new HttpHeaders();
    if (sessionToken) {
      headers = headers.set('X-AI-Session', sessionToken);
    }
    return this.http.post<StorefrontChatResponse>(
      '/api/v1/storefront/ai/chat',
      { message, conversationId: conversationId || null },
      { params, headers }
    );
  }

  getConversationHistory(
    storeSlug: string,
    conversationId: string,
    sessionToken?: string | null
  ): Observable<ConversationHistoryRead> {
    const params = new HttpParams().set('storeSlug', storeSlug);
    let headers = new HttpHeaders();
    if (sessionToken) {
      headers = headers.set('X-AI-Session', sessionToken);
    }
    return this.http.get<ConversationHistoryRead>(
      `/api/v1/storefront/ai/conversations/${conversationId}`,
      { params, headers }
    );
  }
}
