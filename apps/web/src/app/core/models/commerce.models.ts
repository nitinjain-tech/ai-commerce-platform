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
  lineTotal: number;
}

export interface Order {
  id: string;
  orderNumber: string;
  status: 'pending' | 'confirmed' | 'packed' | 'shipped' | 'delivered' | 'cancelled';
  customerEmail: string;
  customerName: string;
  shippingAddress: ShippingAddress;
  subtotal: number;
  totalAmount: number;
  currency: string;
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
  stockStatus: 'in_stock' | 'low_stock' | 'out_of_stock';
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
