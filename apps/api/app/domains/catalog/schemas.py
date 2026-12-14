import uuid
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.validation import validate_safe_media_url


# -------------------------------------------------------------
# Categories
# -------------------------------------------------------------
class CategoryBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    slug: str = Field(..., min_length=1, max_length=100, pattern=r"^[a-z0-9-]+$")
    description: Optional[str] = None
    image_url: Optional[str] = Field(None, alias="imageUrl")
    parent_id: Optional[uuid.UUID] = Field(None, alias="parentId")
    is_active: bool = Field(True, alias="isActive")
    sort_order: int = Field(0, alias="sortOrder")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    @field_validator("image_url")
    @classmethod
    def check_image_url(cls, v: Optional[str]) -> Optional[str]:
        return validate_safe_media_url(v)


class CategoryCreate(CategoryBase):
    pass


class CategoryUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    slug: Optional[str] = Field(None, min_length=1, max_length=100, pattern=r"^[a-z0-9-]+$")
    description: Optional[str] = None
    image_url: Optional[str] = Field(None, alias="imageUrl")
    parent_id: Optional[uuid.UUID] = Field(None, alias="parentId")
    is_active: Optional[bool] = Field(None, alias="isActive")
    sort_order: Optional[int] = Field(None, alias="sortOrder")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    @field_validator("image_url")
    @classmethod
    def check_image_url(cls, v: Optional[str]) -> Optional[str]:
        return validate_safe_media_url(v)


class CategoryRead(CategoryBase):
    id: uuid.UUID
    tenant_id: uuid.UUID = Field(..., alias="tenantId")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


# -------------------------------------------------------------
# Product Variants
# -------------------------------------------------------------
class ProductVariantBase(BaseModel):
    sku: str = Field(..., min_length=1, max_length=64)
    name: str = Field(..., min_length=1, max_length=255)
    price: Optional[Decimal] = None
    cost_price: Optional[Decimal] = Field(None, ge=0, alias="costPrice")
    inventory_quantity: int = Field(0, alias="inventoryQuantity")
    low_stock_threshold: int = Field(5, ge=0, alias="lowStockThreshold")
    track_inventory: bool = Field(True, alias="trackInventory")
    supplier_sku: Optional[str] = Field(None, max_length=100, alias="supplierSku")
    supplier_shipping_cost: Optional[Decimal] = Field(None, ge=0, alias="supplierShippingCost")
    supplier_product_url: Optional[str] = Field(None, max_length=500, alias="supplierProductUrl")
    is_active: bool = Field(True, alias="isActive")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    @field_validator("supplier_product_url")
    @classmethod
    def check_supplier_url(cls, v: Optional[str]) -> Optional[str]:
        return validate_safe_media_url(v)


class ProductVariantCreate(ProductVariantBase):
    pass


class ProductVariantSync(BaseModel):
    id: Optional[uuid.UUID] = None
    sku: str = Field(..., min_length=1, max_length=64)
    name: str = Field(..., min_length=1, max_length=255)
    price: Optional[Decimal] = None
    cost_price: Optional[Decimal] = Field(None, ge=0, alias="costPrice")
    inventory_quantity: int = Field(0, ge=0, alias="inventoryQuantity")
    low_stock_threshold: int = Field(5, ge=0, alias="lowStockThreshold")
    track_inventory: bool = Field(True, alias="trackInventory")
    supplier_sku: Optional[str] = Field(None, max_length=100, alias="supplierSku")
    supplier_shipping_cost: Optional[Decimal] = Field(None, ge=0, alias="supplierShippingCost")
    supplier_product_url: Optional[str] = Field(None, max_length=500, alias="supplierProductUrl")
    is_active: bool = Field(True, alias="isActive")

    model_config = ConfigDict(populate_by_name=True)

    @field_validator("supplier_product_url")
    @classmethod
    def check_supplier_url(cls, v: Optional[str]) -> Optional[str]:
        return validate_safe_media_url(v)


class ProductVariantUpdate(BaseModel):
    sku: Optional[str] = Field(None, min_length=1, max_length=64)
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    price: Optional[Decimal] = None
    cost_price: Optional[Decimal] = Field(None, ge=0, alias="costPrice")
    inventory_quantity: Optional[int] = Field(None, alias="inventoryQuantity")
    low_stock_threshold: Optional[int] = Field(None, ge=0, alias="lowStockThreshold")
    track_inventory: Optional[bool] = Field(None, alias="trackInventory")
    supplier_sku: Optional[str] = Field(None, max_length=100, alias="supplierSku")
    supplier_shipping_cost: Optional[Decimal] = Field(None, ge=0, alias="supplierShippingCost")
    supplier_product_url: Optional[str] = Field(None, max_length=500, alias="supplierProductUrl")
    is_active: Optional[bool] = Field(None, alias="isActive")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    @field_validator("supplier_product_url")
    @classmethod
    def check_supplier_url(cls, v: Optional[str]) -> Optional[str]:
        return validate_safe_media_url(v)


class ProductVariantRead(ProductVariantBase):
    id: uuid.UUID
    product_id: uuid.UUID = Field(..., alias="productId")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


# -------------------------------------------------------------
# Product Images
# -------------------------------------------------------------
class ProductImageBase(BaseModel):
    url: str = Field(..., max_length=500)
    alt_text: Optional[str] = Field(None, alias="altText")
    sort_order: int = Field(0, alias="sortOrder")
    is_thumbnail: bool = Field(False, alias="isThumbnail")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    @field_validator("url")
    @classmethod
    def check_url(cls, v: str) -> str:
        validated = validate_safe_media_url(v)
        if not validated:
            raise ValueError("Image URL is required.")
        return validated


class ProductImageCreate(ProductImageBase):
    pass


class ProductImageRead(ProductImageBase):
    id: uuid.UUID
    product_id: uuid.UUID = Field(..., alias="productId")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


# -------------------------------------------------------------
# Products
# -------------------------------------------------------------
class ProductBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    slug: str = Field(..., min_length=1, max_length=128, pattern=r"^[a-z0-9-]+$")
    description: Optional[str] = None
    base_price: Decimal = Field(..., ge=0, alias="basePrice")
    compare_at_price: Optional[Decimal] = Field(None, ge=0, alias="compareAtPrice")
    cost_price: Optional[Decimal] = Field(None, ge=0, alias="costPrice")
    currency: str = Field("INR", max_length=3)
    category_id: Optional[uuid.UUID] = Field(None, alias="categoryId")
    fulfillment_type: str = Field(
        "in_house", pattern=r"^(in_house|dropship)$", alias="fulfillmentType"
    )
    supplier_id: Optional[uuid.UUID] = Field(None, alias="supplierId")
    is_active: bool = Field(True, alias="isActive")
    is_featured: bool = Field(False, alias="isFeatured")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class ProductCreate(ProductBase):
    currency: Optional[str] = Field(None, max_length=3)
    variants: List[ProductVariantCreate] = []
    images: List[ProductImageCreate] = []


class ProductUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    slug: Optional[str] = Field(None, min_length=1, max_length=128, pattern=r"^[a-z0-9-]+$")
    description: Optional[str] = None
    base_price: Optional[Decimal] = Field(None, ge=0, alias="basePrice")
    compare_at_price: Optional[Decimal] = Field(None, ge=0, alias="compareAtPrice")
    cost_price: Optional[Decimal] = Field(None, ge=0, alias="costPrice")
    currency: Optional[str] = Field(None, max_length=3)
    category_id: Optional[uuid.UUID] = Field(None, alias="categoryId")
    fulfillment_type: Optional[str] = Field(
        None, pattern=r"^(in_house|dropship)$", alias="fulfillmentType"
    )
    supplier_id: Optional[uuid.UUID] = Field(None, alias="supplierId")
    is_active: Optional[bool] = Field(None, alias="isActive")
    is_featured: Optional[bool] = Field(None, alias="isFeatured")
    variants: Optional[List[ProductVariantSync]] = None
    images: Optional[List[ProductImageCreate]] = None

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class ProductListItem(ProductBase):
    id: uuid.UUID
    thumbnail_url: Optional[str] = Field(None, alias="thumbnailUrl")
    category_name: Optional[str] = Field(None, alias="categoryName")
    total_inventory: int = Field(0, alias="totalInventory")
    has_untracked_stock: bool = Field(False, alias="hasUntrackedStock")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class ProductDetail(ProductBase):
    id: uuid.UUID
    category: Optional[CategoryRead] = None
    variants: List[ProductVariantRead] = []
    images: List[ProductImageRead] = []

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)
