export interface CartItem {
  id: string;
  productId: string;
  variantId: string;
  productName: string;
  productSlug: string;
  variantName: string;
  sku: string;
  thumbnailUrl?: string | null;
  unitPrice: number;
  quantity: number;
  lineTotal: number;
  availableStock: number;
}

export interface Cart {
  id?: string | null;
  sessionToken?: string | null;
  items: CartItem[];
  itemCount: number;
  subtotal: number;
  currency: string;
}

export interface ShippingAddress {
  line1: string;
  line2?: string;
  city: string;
  state?: string;
  postalCode: string;
  country: string;
  phone?: string;
}

export interface CheckoutRequest {
  customerEmail: string;
  customerName: string;
  shippingAddress: ShippingAddress;
  notes?: string;
}

export interface OrderItem {
  id: string;
  productId?: string | null;
  variantId?: string | null;
  productName: string;
  variantName: string;
  sku: string;
  quantity: number;
  unitPrice: number;
  unitCost?: number;
  lineTotal: number;
  supplierId?: string | null;
  supplierName?: string | null;
  supplierSku?: string | null;
  supplierOrderRef?: string | null;
  fulfillmentStatus?: string;
}

export interface Order {
  id: string;
  orderNumber: string;
  status: 'pending' | 'confirmed' | 'packed' | 'shipped' | 'delivered' | 'cancelled';
  paymentStatus?: string;
  paymentProvider?: string | null;
  paidAmount?: number;
  paidAt?: string | null;
  receiptToken?: string | null;
  customerEmail: string;
  customerName: string;
  shippingAddress: ShippingAddress;
  subtotal: number;
  totalAmount: number;
  currency: string;
  carrier?: string | null;
  trackingNumber?: string | null;
  trackingUrl?: string | null;
  shippedAt?: string | null;
  notes?: string | null;
  items: OrderItem[];
  createdAt: string;
  updatedAt: string;
}

export interface InventorySkuItem {
  variantId: string;
  productId: string;
  productName: string;
  productSlug: string;
  variantName: string;
  sku: string;
  price: number;
  inventoryQuantity: number;
  lowStockThreshold: number;
  trackInventory?: boolean;
  stockStatus: 'in_stock' | 'low_stock' | 'out_of_stock' | 'supplier_fulfilled';
  isActive: boolean;
}

export interface InventorySummary {
  totalSkus: number;
  totalUnits: number;
  lowStockCount: number;
  outOfStockCount: number;
  items: InventorySkuItem[];
}

export interface InventoryAdjustRequest {
  movementType: 'restock' | 'manual_adjustment' | 'return' | 'damage';
  quantityDelta?: number;
  newQuantity?: number;
  lowStockThreshold?: number;
  note?: string;
}

export interface InventoryMovement {
  id: string;
  variantId: string;
  movementType: string;
  quantityDelta: number;
  previousQuantity: number;
  newQuantity: number;
  referenceType?: string | null;
  referenceId?: string | null;
  note?: string | null;
  createdByUserId?: string | null;
  createdAt: string;
}

export interface InventoryImportResult {
  updatedCount: number;
  salesRecordedCount?: number;
  skippedCount: number;
  errors: string[];
}

export interface StoreCustomer {
  userId?: string | null;
  email: string;
  displayName: string;
  role: string;
  ordersCount: number;
  totalSpent: number;
  lastOrderAt?: string | null;
  joinedAt?: string | null;
}

export interface SubscriptionPlan {
  id: string;
  code: string;
  name: string;
  description?: string | null;
  currency: string;
  monthlyPrice: number;
  yearlyPrice: number;
  maxProducts: number;
  maxSkus: number;
  maxStaffUsers: number;
  allowCsvExport: boolean;
  allowBulkImport: boolean;
  allowAi?: boolean;
  aiMonthlyTokenQuota?: number;
  isActive: boolean;
}

export interface PlatformPlanUpdateRequest {
  currency?: string;
  monthlyPrice?: number;
  yearlyPrice?: number;
  allowAi?: boolean;
  aiMonthlyTokenQuota?: number;
}

export interface StoreUsage {
  productsCount: number;
  skusCount: number;
  staffCount: number;
}

export interface TenantSubscription {
  id: string;
  tenantId: string;
  status: 'trialing' | 'active' | 'past_due' | 'cancelled';
  billingCycle: 'monthly' | 'yearly';
  currentPeriodStart: string;
  currentPeriodEnd: string;
  requestedPlanCode?: string | null;
  requestedBillingCycle?: 'monthly' | 'yearly' | null;
  requestStatus?: 'pending' | 'approved' | 'rejected' | null;
  requestedAt?: string | null;
  notes?: string | null;
  plan: SubscriptionPlan;
  usage?: StoreUsage | null;
}

export interface PlatformTenantSubscriptionSummary {
  tenantId: string;
  tenantName: string;
  tenantSlug: string;
  planCode: string;
  planName: string;
  currency: string;
  monthlyPrice: number;
  yearlyPrice?: number;
  status: string;
  billingCycle: string;
  currentPeriodEnd: string;
  requestedPlanCode?: string | null;
  requestedBillingCycle?: string | null;
  requestStatus?: string | null;
}

export interface PlatformSubscriptionOverview {
  currency: string;
  mrr: number;
  activeCount: number;
  paidCount: number;
  subscriptions: PlatformTenantSubscriptionSummary[];
}

export interface AnalyticsTrendPoint {
  date: string;
  revenue: number;
  profit: number;
  orders: number;
}

export interface SkuProfitabilityItem {
  variantId: string;
  productName: string;
  variantName: string;
  sku: string;
  unitsSold: number;
  revenue: number;
  cogs: number;
  grossProfit: number;
  marginPct: number;
  currentStock: number;
}

export interface ReorderAlertItem {
  variantId: string;
  productName: string;
  variantName: string;
  sku: string;
  currentStock: number;
  lowStockThreshold: number;
  dailyVelocity: number;
  daysOfCover?: number | null;
  suggestedReorderQty: number;
  urgency: 'critical' | 'high' | 'watch';
}

export interface SlowMovingSkuItem {
  variantId: string;
  productName: string;
  variantName: string;
  sku: string;
  currentStock: number;
  capitalTiedUp: number;
  retailValue: number;
}

export interface StoreInsightItem {
  category: string;
  severity: 'positive' | 'warning' | 'action';
  title: string;
  description: string;
}

export interface ChannelBreakdownItem {
  channel: 'online' | 'in_store_pos' | string;
  label: string;
  ordersCount: number;
  revenue: number;
  cogs: number;
  grossProfit: number;
  marginPct: number;
  revenueSharePct: number;
}

export interface StoreAnalyticsOverview {
  periodDays: number;
  currency?: string;
  grossRevenue: number;
  totalCogs: number;
  grossProfit: number;
  grossMarginPct: number;
  ordersCount: number;
  pendingOrdersCount?: number;
  averageOrderValue: number;
  inventoryRetailValue: number;
  inventoryCostValue: number;
  lowStockSkusCount: number;
  outOfStockSkusCount: number;
  channelBreakdown?: ChannelBreakdownItem[];
  revenueTrend: AnalyticsTrendPoint[];
  topSkus: SkuProfitabilityItem[];
  reorderAlerts: ReorderAlertItem[];
  slowMovingSkus: SlowMovingSkuItem[];
  insights: StoreInsightItem[];
}

export interface OfflineSaleItemRequest {
  variantId: string;
  quantity: number;
  unitPriceOverride?: number | null;
}

export interface OfflineSaleRequest {
  customerName: string;
  customerEmail?: string;
  items: OfflineSaleItemRequest[];
  note?: string;
}

export interface StoreSettingsUpdateRequest {
  name?: string;
  description?: string | null;
  currency?: string;
  logoUrl?: string | null;
}

export interface StoreStaffMember {
  membershipId: string;
  userId: string;
  email: string;
  displayName: string;
  role: 'store_admin' | 'store_staff';
  isActive: boolean;
  createdAt: string;
}

export interface StoreStaffInviteRequest {
  displayName: string;
  email: string;
  password?: string;
  role: 'store_staff' | 'store_admin';
}

export interface StoreStaffUpdateRequest {
  role?: 'store_staff' | 'store_admin';
  isActive?: boolean;
}

export interface Supplier {
  id: string;
  tenantId: string;
  name: string;
  contactName?: string | null;
  email?: string | null;
  phone?: string | null;
  website?: string | null;
  defaultLeadTimeDays: number;
  notes?: string | null;
  isActive: boolean;
  createdAt: string;
  updatedAt: string;
}

export interface SupplierUpsertRequest {
  name: string;
  contactName?: string | null;
  email?: string | null;
  phone?: string | null;
  website?: string | null;
  defaultLeadTimeDays?: number;
  notes?: string | null;
  isActive?: boolean;
}

export interface DropshipFulfillmentUpdateRequest {
  fulfillmentStatus?: 'pending_dispatch' | 'ordered_from_supplier' | 'shipped' | 'delivered' | 'cancelled';
  supplierOrderRef?: string | null;
  carrier?: string | null;
  trackingNumber?: string | null;
  trackingUrl?: string | null;
  orderItemIds?: string[];
  note?: string | null;
}
