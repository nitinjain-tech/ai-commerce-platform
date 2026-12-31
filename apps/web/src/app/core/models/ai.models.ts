export interface ModelCatalogEntry {
  provider: string;
  modelId: string;
  displayName: string;
  capability: 'chat' | 'embedding';
  inputCostPer1mUsd: string | number;
  outputCostPer1mUsd: string | number;
  isEnabled: boolean;
}

export interface AIPlatformConfig {
  aiGloballyEnabled: boolean;
  activeProvider: string;
  activeProviderKeyConfigured: boolean;
  defaultChatProvider: string;
  defaultChatModel: string;
  defaultEmbeddingProvider: string;
  defaultEmbeddingModel: string;
  embeddingDimensions: number;
  allowedModels: ModelCatalogEntry[];
  geminiKeyConfigured: boolean;
  openaiKeyConfigured: boolean;
  updatedAt?: string | null;
}

export interface AIPlatformConfigUpdate {
  aiGloballyEnabled?: boolean;
  defaultChatProvider?: string;
  defaultChatModel?: string;
  defaultEmbeddingProvider?: string;
  defaultEmbeddingModel?: string;
  embeddingDimensions?: number;
  allowedModels?: ModelCatalogEntry[];
}

export interface TenantAIStatus {
  tenantId: string;
  tenantSlug: string;
  tenantName: string;
  isEntitled: boolean;
  blockReason?: string | null;
  blockCode?: string | null;
  globallyEnabled: boolean;
  planCode: string;
  planName: string;
  isPaidPlan: boolean;
  planAllowsAi: boolean;
  subscriptionStatus: string;
  tenantAiEnabled: boolean;
  effectiveChatProvider: string;
  effectiveChatModel: string;
  effectiveEmbeddingProvider: string;
  effectiveEmbeddingModel: string;
  embeddingDimensions: number;
  effectiveTemperature: number;
  effectiveMaxOutputTokens: number;
  monthlyTokenQuota: number;
  tokensUsedThisMonth: number;
  tokensRemaining: number;
  overrideMonthlyTokenBudget?: number | null;
  overrideChatProvider?: string | null;
  overrideChatModel?: string | null;
  overrideEmbeddingProvider?: string | null;
  overrideEmbeddingModel?: string | null;
}

export interface TenantAIConfigUpdate {
  aiEnabled?: boolean;
  monthlyTokenBudget?: number | null;
  chatProvider?: string | null;
  chatModel?: string | null;
  embeddingProvider?: string | null;
  embeddingModel?: string | null;
  temperature?: number | null;
  maxOutputTokens?: number | null;
}

export interface StoreAIStatus {
  isEntitled: boolean;
  blockReason?: string | null;
  planCode: string;
  isPaidPlan: boolean;
  planAllowsAi: boolean;
  tenantAiEnabled: boolean;
  activeChatModel: string;
  activeChatProvider: string;
  monthlyTokenQuota: number;
  tokensUsedThisMonth: number;
  tokensRemaining: number;
}

export interface AIFeatureUsageItem {
  feature: string;
  requestsCount: number;
  errorCount: number;
  totalTokens: number;
  estimatedCostUsd: string | number;
  avgLatencyMs: number;
}

export interface StoreAIUsageSummary {
  periodDays: number;
  requestsCount: number;
  errorCount: number;
  promptTokens: number;
  completionTokens: number;
  totalTokens: number;
  estimatedCostUsd: string | number;
  avgLatencyMs: number;
  tokensUsedThisMonth: number;
  monthlyTokenQuota: number;
  tokensRemaining: number;
  byFeature: AIFeatureUsageItem[];
}

export interface PlatformTenantUsageItem {
  tenantId: string;
  tenantSlug: string;
  tenantName: string;
  requestsCount: number;
  errorCount: number;
  totalTokens: number;
  estimatedCostUsd: string | number;
}

export interface PlatformAIUsageOverview {
  periodDays: number;
  totalRequests: number;
  totalErrors: number;
  totalTokens: number;
  estimatedCostUsd: string | number;
  avgLatencyMs: number;
  byFeature: AIFeatureUsageItem[];
  byTenant: PlatformTenantUsageItem[];
}

export interface AIPingResponse {
  reply: string;
  provider: string;
  model: string;
  totalTokens: number;
  estimatedCostUsd: string | number;
  latencyMs: number;
  usageLogId: string;
}

export type AnalyticsBriefFocus = 'balanced' | 'profitability' | 'inventory' | 'cashflow';

export interface AIInsightAction {
  priority: 'high' | 'medium' | 'low';
  category: 'profitability' | 'inventory' | 'cashflow' | 'sales';
  title: string;
  rationale: string;
  suggestedAction: string;
  metricEvidence: string;
}

export interface AnalyticsBriefPayload {
  executiveSummary: string;
  headlineMetricTakeaway: string;
  keyFindings: string[];
  actions: AIInsightAction[];
  risks: string[];
  dataQualityNote?: string | null;
}

export interface AnalyticsBriefGroundedContext {
  grossRevenue: number | string;
  totalCogs: number | string;
  grossProfit: number | string;
  grossMarginPct: number;
  ordersCount: number;
  averageOrderValue: number | string;
  lowStockSkusCount: number;
  outOfStockSkusCount: number;
  topSkuCount: number;
  reorderAlertCount: number;
  slowMovingSkuCount: number;
}

export interface AnalyticsBriefResponse {
  periodDays: number;
  currency: string;
  focus: string;
  brief: AnalyticsBriefPayload;
  groundedContext: AnalyticsBriefGroundedContext;
  provider: string;
  model: string;
  totalTokens: number;
  estimatedCostUsd: string | number;
  latencyMs: number;
  usageLogId: string;
}

export type ProductCopyTone = 'professional' | 'playful' | 'luxury' | 'concise' | 'persuasive';

export interface ProductCopyRequest {
  name: string;
  categoryName?: string | null;
  basePrice?: number | null;
  currency?: string | null;
  existingDescription?: string | null;
  keyFeatures?: string | null;
  targetAudience?: string | null;
  tone: ProductCopyTone;
}

export interface ProductCopyDraftPayload {
  headline: string;
  description: string;
  bulletHighlights: string[];
  seoTitle: string;
  seoMetaDescription: string;
  suggestedTags: string[];
}

export interface ProductCopyResponse {
  draft: ProductCopyDraftPayload;
  appliedAutomatically: boolean;
  provider: string;
  model: string;
  totalTokens: number;
  estimatedCostUsd: string | number;
  latencyMs: number;
  usageLogId: string;
}

export interface SearchIndexStatus {
  totalActiveProducts: number;
  indexedProductsCount: number;
  staleProductsCount: number;
  pendingJobsCount: number;
  activeEmbeddingProvider: string;
  activeEmbeddingModel: string;
  embeddingDimensions: number;
  isEntitled: boolean;
  blockReason?: string | null;
}

export interface SearchReindexResponse {
  indexedCount: number;
  skippedCount: number;
  totalActiveProducts: number;
  completedJobsCount: number;
  provider: string;
  model: string;
  dimensions: number;
  totalTokens: number;
  estimatedCostUsd: string | number;
  latencyMs: number;
}

export interface CatalogSearchHit<T = any> {
  product: T;
  rrfScore: number;
  lexicalRank?: number | null;
  vectorRank?: number | null;
  vectorScore?: number | null;
  matchSource: 'hybrid' | 'lexical' | 'semantic';
}

export interface CatalogSearchResponse<T = any> {
  query: string;
  mode: 'hybrid' | 'lexical';
  fallbackReason?: string | null;
  total: number;
  latencyMs: number;
  cacheHit: boolean;
  hits: CatalogSearchHit<T>[];
}

export interface StorefrontAIStatus {
  available: boolean;
  storeName: string;
  storeSlug: string;
  greeting: string;
}

export interface AssistantProductCard {
  slug: string;
  name: string;
  categoryName?: string | null;
  basePrice: number | string;
  currency: string;
  stockStatus: 'in_stock' | 'low_stock' | 'out_of_stock' | 'available';
  thumbnailUrl?: string | null;
  descriptionSnippet: string;
}

export interface StorefrontChatResponse {
  conversationId: string;
  sessionToken?: string | null;
  reply: string;
  recommendedProducts: AssistantProductCard[];
  toolsUsed: string[];
  provider: string;
  model: string;
  totalTokens: number;
  latencyMs: number;
}

export interface ConversationMessageRead {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  recommendedProducts: AssistantProductCard[];
  toolsUsed: string[];
  provider?: string | null;
  model?: string | null;
  createdAt: string;
}

export interface ConversationHistoryRead {
  conversationId: string;
  title?: string | null;
  messages: ConversationMessageRead[];
}

export interface AIUsageLogItem {
  id: string;
  tenantId: string;
  tenantSlug: string;
  feature: string;
  operation: string;
  provider: string;
  model: string;
  status: 'success' | 'error' | 'blocked' | string;
  errorCode?: string | null;
  promptTokens: number;
  completionTokens: number;
  totalTokens: number;
  estimatedCostUsd: string | number;
  latencyMs: number;
  requestId?: string | null;
  createdAt: string;
}
