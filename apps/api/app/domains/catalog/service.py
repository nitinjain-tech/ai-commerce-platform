import secrets
import uuid
from typing import List, Optional

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import BadRequestError, ConflictError, NotFoundError
from app.db.rls import set_tenant_rls_context
from app.domains.catalog.models import Category, Product, ProductImage, ProductVariant
from app.domains.catalog.schemas import (
    CategoryCreate,
    CategoryUpdate,
    ProductCreate,
    ProductImageCreate,
    ProductListItem,
    ProductUpdate,
    ProductVariantCreate,
    ProductVariantUpdate,
)


class CatalogService:
    # -----------------------------------------------------------------
    # Categories
    # -----------------------------------------------------------------
    @staticmethod
    async def list_categories(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        active_only: bool = True,
    ) -> List[Category]:
        await set_tenant_rls_context(session, tenant_id=tenant_id)
        stmt = (
            select(Category)
            .where(Category.tenant_id == tenant_id)
            .order_by(Category.sort_order, Category.name)
        )
        if active_only:
            stmt = stmt.where(Category.is_active.is_(True))
        result = await session.execute(stmt)
        return list(result.scalars().all())

    @staticmethod
    async def get_category_by_id(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        category_id: uuid.UUID,
    ) -> Optional[Category]:
        await set_tenant_rls_context(session, tenant_id=tenant_id)
        stmt = select(Category).where(
            Category.tenant_id == tenant_id,
            Category.id == category_id,
        )
        result = await session.execute(stmt)
        return result.scalar_one_or_none()

    @staticmethod
    async def get_category_by_slug(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        slug: str,
    ) -> Optional[Category]:
        await set_tenant_rls_context(session, tenant_id=tenant_id)
        stmt = select(Category).where(
            Category.tenant_id == tenant_id,
            Category.slug == slug,
        )
        result = await session.execute(stmt)
        return result.scalar_one_or_none()

    @staticmethod
    async def create_category(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        data: CategoryCreate,
    ) -> Category:
        await set_tenant_rls_context(session, tenant_id=tenant_id)
        existing = await CatalogService.get_category_by_slug(session, tenant_id, data.slug)
        if existing:
            raise ConflictError(detail=f"Category with slug '{data.slug}' already exists in this store.")

        category = Category(
            tenant_id=tenant_id,
            name=data.name,
            slug=data.slug,
            description=data.description,
            image_url=data.image_url,
            parent_id=data.parent_id,
            is_active=data.is_active,
            sort_order=data.sort_order,
        )
        session.add(category)
        await session.flush()
        return category

    @staticmethod
    async def update_category(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        category_id: uuid.UUID,
        data: CategoryUpdate,
    ) -> Category:
        category = await CatalogService.get_category_by_id(session, tenant_id, category_id)
        if not category:
            raise NotFoundError(detail="Category not found.")

        if data.slug is not None and data.slug != category.slug:
            existing = await CatalogService.get_category_by_slug(session, tenant_id, data.slug)
            if existing and existing.id != category_id:
                raise ConflictError(detail=f"Category with slug '{data.slug}' already exists.")
            category.slug = data.slug

        if data.name is not None:
            category.name = data.name
        if data.description is not None:
            category.description = data.description
        if data.image_url is not None:
            category.image_url = data.image_url
        if data.parent_id is not None:
            category.parent_id = data.parent_id
        if data.is_active is not None:
            category.is_active = data.is_active
        if data.sort_order is not None:
            category.sort_order = data.sort_order

        await session.flush()
        return category

    @staticmethod
    async def delete_category(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        category_id: uuid.UUID,
    ) -> None:
        category = await CatalogService.get_category_by_id(session, tenant_id, category_id)
        if not category:
            raise NotFoundError(detail="Category not found.")
        await session.delete(category)
        await session.flush()

    # -----------------------------------------------------------------
    # Products
    # -----------------------------------------------------------------
    @staticmethod
    async def list_products(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        category_id: Optional[uuid.UUID] = None,
        category_slug: Optional[str] = None,
        is_featured: Optional[bool] = None,
        search: Optional[str] = None,
        active_only: bool = True,
        skip: int = 0,
        limit: int = 50,
    ) -> List[ProductListItem]:
        await set_tenant_rls_context(session, tenant_id=tenant_id)
        stmt = (
            select(Product)
            .where(Product.tenant_id == tenant_id)
            .order_by(Product.created_at.desc())
        )

        if active_only:
            stmt = stmt.where(Product.is_active.is_(True))

        if category_id:
            stmt = stmt.where(Product.category_id == category_id)

        if category_slug:
            stmt = stmt.join(Product.category).where(Category.slug == category_slug)

        if is_featured is not None:
            stmt = stmt.where(Product.is_featured == is_featured)

        if search:
            search_term = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    Product.name.ilike(search_term),
                    Product.description.ilike(search_term),
                )
            )

        stmt = stmt.offset(skip).limit(limit)
        result = await session.execute(stmt)
        products = list(result.scalars().all())

        items = []
        for p in products:
            # Thumbnail extraction
            thumb = next((img.url for img in p.images if img.is_thumbnail), None)
            if not thumb and p.images:
                thumb = p.images[0].url

            total_inv = sum(v.inventory_quantity for v in p.variants) if p.variants else 0
            has_untracked = any(v.is_active and not v.track_inventory for v in p.variants)

            items.append(
                ProductListItem(
                    id=p.id,
                    name=p.name,
                    slug=p.slug,
                    description=p.description,
                    basePrice=p.base_price,
                    compareAtPrice=p.compare_at_price,
                    currency=p.currency,
                    categoryId=p.category_id,
                    categoryName=p.category.name if p.category else None,
                    fulfillmentType=p.fulfillment_type,
                    supplierId=p.supplier_id,
                    isActive=p.is_active,
                    isFeatured=p.is_featured,
                    thumbnailUrl=thumb,
                    totalInventory=total_inv,
                    hasUntrackedStock=has_untracked,
                )
            )
        return items

    @staticmethod
    async def get_product_by_id(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        product_id: uuid.UUID,
    ) -> Optional[Product]:
        await set_tenant_rls_context(session, tenant_id=tenant_id)
        stmt = (
            select(Product)
            .where(
                Product.tenant_id == tenant_id,
                Product.id == product_id,
            )
            .execution_options(populate_existing=True)
        )
        result = await session.execute(stmt)
        return result.scalar_one_or_none()

    @staticmethod
    async def get_product_by_slug(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        slug: str,
    ) -> Optional[Product]:
        await set_tenant_rls_context(session, tenant_id=tenant_id)
        stmt = select(Product).where(
            Product.tenant_id == tenant_id,
            Product.slug == slug,
        )
        result = await session.execute(stmt)
        return result.scalar_one_or_none()

    @staticmethod
    async def create_product(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        data: ProductCreate,
    ) -> Product:
        from app.domains.subscriptions.service import SubscriptionService

        await set_tenant_rls_context(session, tenant_id=tenant_id)
        await SubscriptionService.enforce_product_and_sku_limits(
            session, tenant_id, adding_products=1, adding_skus=len(data.variants)
        )
        existing = await CatalogService.get_product_by_slug(session, tenant_id, data.slug)
        if existing:
            raise ConflictError(detail=f"Product with slug '{data.slug}' already exists in this store.")

        from app.core.currency import normalize_currency_code
        from app.domains.dropshipping.models import Supplier
        from app.domains.dropshipping.service import DropshippingService
        from app.domains.tenants.models import Tenant

        if data.fulfillment_type == "dropship":
            await DropshippingService.require_dropshipping_enabled(session, tenant_id)
        if data.supplier_id:
            await DropshippingService.require_dropshipping_enabled(session, tenant_id)
            sup = (
                await session.execute(
                    select(Supplier.id).where(
                        Supplier.tenant_id == tenant_id,
                        Supplier.id == data.supplier_id,
                    )
                )
            ).scalar_one_or_none()
            if not sup:
                raise NotFoundError(detail="Selected supplier was not found in this store.")

        product_currency = data.currency
        if not product_currency:
            tenant_currency = (
                await session.execute(select(Tenant.currency).where(Tenant.id == tenant_id))
            ).scalar_one_or_none()
            product_currency = normalize_currency_code(tenant_currency)
        else:
            product_currency = normalize_currency_code(product_currency)

        product = Product(
            tenant_id=tenant_id,
            category_id=data.category_id,
            supplier_id=data.supplier_id,
            fulfillment_type=data.fulfillment_type,
            name=data.name,
            slug=data.slug,
            description=data.description,
            base_price=data.base_price,
            compare_at_price=data.compare_at_price,
            cost_price=data.cost_price,
            currency=product_currency,
            is_active=data.is_active,
            is_featured=data.is_featured,
        )
        session.add(product)
        await session.flush()

        # Add initial variants if provided
        for v in data.variants:
            sku_to_use = v.sku.strip()
            existing_sku = (
                await session.execute(
                    select(ProductVariant.id).where(
                        ProductVariant.tenant_id == tenant_id,
                        ProductVariant.sku == sku_to_use,
                    )
                )
            ).scalar_one_or_none()

            if existing_sku:
                if sku_to_use.upper() == "DEFAULT":
                    sku_to_use = f"{data.slug[:16].upper()}-{secrets.token_hex(2).upper()}"
                else:
                    raise ConflictError(
                        detail=f"A variant with SKU '{sku_to_use}' already exists in this store."
                    )

            variant = ProductVariant(
                tenant_id=tenant_id,
                product_id=product.id,
                sku=sku_to_use,
                name=v.name,
                price=v.price if (v.price is not None and v.price > 0) else None,
                cost_price=v.cost_price,
                inventory_quantity=v.inventory_quantity,
                low_stock_threshold=v.low_stock_threshold,
                track_inventory=v.track_inventory,
                supplier_sku=v.supplier_sku,
                supplier_shipping_cost=v.supplier_shipping_cost,
                supplier_product_url=v.supplier_product_url,
                is_active=v.is_active,
            )
            session.add(variant)

        # Add initial images if provided
        for img in data.images:
            image = ProductImage(
                tenant_id=tenant_id,
                product_id=product.id,
                url=img.url,
                alt_text=img.alt_text,
                sort_order=img.sort_order,
                is_thumbnail=img.is_thumbnail,
            )
            session.add(image)

        await session.flush()
        # Transactional outbox: enqueue async embedding index job without blocking catalog write
        from app.domains.jobs.service import JobService

        await JobService.enqueue_job(
            session,
            task_name="ai.index_product",
            payload={"product_id": str(product.id)},
            tenant_id=tenant_id,
            queue="ai_search",
        )
        # Refresh product to eagerly load relations
        return await CatalogService.get_product_by_id(session, tenant_id, product.id)

    @staticmethod
    async def update_product(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        product_id: uuid.UUID,
        data: ProductUpdate,
    ) -> Product:
        product = await CatalogService.get_product_by_id(session, tenant_id, product_id)
        if not product:
            raise NotFoundError(detail="Product not found.")

        if data.slug is not None and data.slug != product.slug:
            existing = await CatalogService.get_product_by_slug(session, tenant_id, data.slug)
            if existing and existing.id != product_id:
                raise ConflictError(detail=f"Product with slug '{data.slug}' already exists.")
            product.slug = data.slug

        if data.name is not None:
            product.name = data.name
        if data.description is not None:
            product.description = data.description
        if data.base_price is not None:
            old_base_price = product.base_price
            product.base_price = data.base_price
            for variant in product.variants:
                if variant.price is not None and (
                    variant.price == 0 or variant.price == old_base_price
                ):
                    variant.price = None
        if data.compare_at_price is not None:
            product.compare_at_price = data.compare_at_price
        if data.cost_price is not None:
            product.cost_price = data.cost_price
        if data.currency is not None:
            product.currency = data.currency
        if data.category_id is not None:
            product.category_id = data.category_id
        if data.fulfillment_type is not None:
            if data.fulfillment_type == "dropship":
                from app.domains.dropshipping.service import DropshippingService

                await DropshippingService.require_dropshipping_enabled(session, tenant_id)
            product.fulfillment_type = data.fulfillment_type
            if data.fulfillment_type == "in_house":
                product.supplier_id = None
        if "supplier_id" in data.model_fields_set:
            if data.supplier_id is not None:
                from app.domains.dropshipping.models import Supplier
                from app.domains.dropshipping.service import DropshippingService

                await DropshippingService.require_dropshipping_enabled(session, tenant_id)
                sup = (
                    await session.execute(
                        select(Supplier.id).where(
                            Supplier.tenant_id == tenant_id,
                            Supplier.id == data.supplier_id,
                        )
                    )
                ).scalar_one_or_none()
                if not sup:
                    raise NotFoundError(detail="Selected supplier was not found in this store.")
            product.supplier_id = data.supplier_id
        if data.is_active is not None:
            product.is_active = data.is_active
        if data.is_featured is not None:
            product.is_featured = data.is_featured

        # Sync variants if provided
        if data.variants is not None:
            if len(data.variants) == 0:
                raise BadRequestError(detail="A product must keep at least one variant / SKU.")

            from app.domains.inventory.models import InventoryMovement
            from app.domains.subscriptions.service import SubscriptionService

            existing_by_id = {v.id: v for v in product.variants}
            existing_by_sku = {v.sku: v for v in product.variants}

            incoming_skus = [v.sku.strip() for v in data.variants]
            if len(incoming_skus) != len(set(incoming_skus)):
                raise ConflictError(detail="Duplicate SKUs are not allowed within the same product.")

            adding_skus = max(0, len(data.variants) - len(product.variants))
            if adding_skus > 0:
                await SubscriptionService.enforce_product_and_sku_limits(
                    session, tenant_id, adding_products=0, adding_skus=adding_skus
                )

            retained_ids = set()
            for v_in in data.variants:
                sku_clean = v_in.sku.strip()
                conflict_sku = (
                    await session.execute(
                        select(ProductVariant.id).where(
                            ProductVariant.tenant_id == tenant_id,
                            ProductVariant.sku == sku_clean,
                            ProductVariant.product_id != product.id,
                        )
                    )
                ).scalar_one_or_none()
                if conflict_sku:
                    raise ConflictError(
                        detail=f"A variant with SKU '{sku_clean}' already exists in this store."
                    )

                matched = (
                    existing_by_id.get(v_in.id)
                    if v_in.id is not None
                    else None
                ) or existing_by_sku.get(sku_clean)

                norm_price = v_in.price if (v_in.price is not None and v_in.price > 0) else None
                if matched:
                    retained_ids.add(matched.id)
                    old_qty = matched.inventory_quantity
                    new_qty = max(int(v_in.inventory_quantity), 0)
                    matched.sku = sku_clean
                    matched.name = v_in.name.strip()
                    matched.price = norm_price
                    matched.cost_price = v_in.cost_price
                    matched.low_stock_threshold = v_in.low_stock_threshold
                    matched.track_inventory = v_in.track_inventory
                    matched.supplier_sku = v_in.supplier_sku
                    matched.supplier_shipping_cost = v_in.supplier_shipping_cost
                    matched.supplier_product_url = v_in.supplier_product_url
                    matched.is_active = v_in.is_active
                    if new_qty != old_qty:
                        matched.inventory_quantity = new_qty
                        session.add(
                            InventoryMovement(
                                tenant_id=tenant_id,
                                variant_id=matched.id,
                                movement_type="manual_adjustment",
                                quantity_delta=new_qty - old_qty,
                                previous_quantity=old_qty,
                                new_quantity=new_qty,
                                reference_type="manual",
                                note="Adjusted via Product Edit",
                            )
                        )
                else:
                    new_qty = max(int(v_in.inventory_quantity), 0)
                    new_var = ProductVariant(
                        tenant_id=tenant_id,
                        product_id=product.id,
                        sku=sku_clean,
                        name=v_in.name.strip(),
                        price=norm_price,
                        cost_price=v_in.cost_price,
                        inventory_quantity=new_qty,
                        low_stock_threshold=v_in.low_stock_threshold,
                        track_inventory=v_in.track_inventory,
                        supplier_sku=v_in.supplier_sku,
                        supplier_shipping_cost=v_in.supplier_shipping_cost,
                        supplier_product_url=v_in.supplier_product_url,
                        is_active=v_in.is_active,
                    )
                    session.add(new_var)
                    await session.flush()
                    retained_ids.add(new_var.id)
                    if new_qty > 0:
                        session.add(
                            InventoryMovement(
                                tenant_id=tenant_id,
                                variant_id=new_var.id,
                                movement_type="restock",
                                quantity_delta=new_qty,
                                previous_quantity=0,
                                new_quantity=new_qty,
                                reference_type="manual",
                                note="Opening stock from Product Edit",
                            )
                        )

            for old_var in list(product.variants):
                if old_var.id not in retained_ids:
                    await session.delete(old_var)

        # Sync product images if provided
        if data.images is not None:
            for old_img in list(product.images):
                await session.delete(old_img)
            await session.flush()
            for idx, img in enumerate(data.images):
                session.add(
                    ProductImage(
                        tenant_id=tenant_id,
                        product_id=product.id,
                        url=img.url,
                        alt_text=img.alt_text,
                        sort_order=idx,
                        is_thumbnail=(idx == 0),
                    )
                )

        await session.flush()
        from app.domains.jobs.service import JobService

        await JobService.enqueue_job(
            session,
            task_name="ai.index_product",
            payload={"product_id": str(product.id)},
            tenant_id=tenant_id,
            queue="ai_search",
        )
        return await CatalogService.get_product_by_id(session, tenant_id, product.id)

    @staticmethod
    async def delete_product(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        product_id: uuid.UUID,
    ) -> None:
        from sqlalchemy import delete

        from app.domains.ai.models import ProductEmbedding

        product = await CatalogService.get_product_by_id(session, tenant_id, product_id)
        if not product:
            raise NotFoundError(detail="Product not found.")
        # Explicitly delete embeddings so SQLite (FK pragma off) and PostgreSQL stay in sync
        await session.execute(
            delete(ProductEmbedding).where(
                ProductEmbedding.tenant_id == tenant_id,
                ProductEmbedding.product_id == product_id,
            )
        )
        await session.delete(product)
        await session.flush()

    @staticmethod
    async def add_variant(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        product_id: uuid.UUID,
        data: ProductVariantCreate,
    ) -> ProductVariant:
        from app.domains.subscriptions.service import SubscriptionService

        await set_tenant_rls_context(session, tenant_id=tenant_id)
        await SubscriptionService.enforce_product_and_sku_limits(
            session, tenant_id, adding_products=0, adding_skus=1
        )
        product = await CatalogService.get_product_by_id(session, tenant_id, product_id)
        if not product:
            raise NotFoundError(detail="Product not found.")

        variant = ProductVariant(
            tenant_id=tenant_id,
            product_id=product.id,
            sku=data.sku,
            name=data.name,
            price=data.price if (data.price is not None and data.price > 0) else None,
            cost_price=data.cost_price,
            inventory_quantity=data.inventory_quantity,
            is_active=data.is_active,
        )
        session.add(variant)
        await session.flush()
        return variant

    @staticmethod
    async def add_image(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        product_id: uuid.UUID,
        data: ProductImageCreate,
    ) -> ProductImage:
        await set_tenant_rls_context(session, tenant_id=tenant_id)
        product = await CatalogService.get_product_by_id(session, tenant_id, product_id)
        if not product:
            raise NotFoundError(detail="Product not found.")

        image = ProductImage(
            tenant_id=tenant_id,
            product_id=product.id,
            url=data.url,
            alt_text=data.alt_text,
            sort_order=data.sort_order,
            is_thumbnail=data.is_thumbnail,
        )
        session.add(image)
        await session.flush()
        return image

    @staticmethod
    async def update_variant(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        product_id: uuid.UUID,
        variant_id: uuid.UUID,
        data: ProductVariantUpdate,
    ) -> ProductVariant:
        await set_tenant_rls_context(session, tenant_id=tenant_id)
        variant = (
            await session.execute(
                select(ProductVariant).where(
                    ProductVariant.tenant_id == tenant_id,
                    ProductVariant.product_id == product_id,
                    ProductVariant.id == variant_id,
                )
            )
        ).scalar_one_or_none()
        if not variant:
            raise NotFoundError(detail="Variant not found.")

        if data.sku is not None and data.sku.strip() != variant.sku:
            clean_sku = data.sku.strip()
            existing_sku = (
                await session.execute(
                    select(ProductVariant.id).where(
                        ProductVariant.tenant_id == tenant_id,
                        ProductVariant.sku == clean_sku,
                        ProductVariant.id != variant.id,
                    )
                )
            ).scalar_one_or_none()
            if existing_sku:
                raise ConflictError(detail=f"SKU '{clean_sku}' already exists in this store.")
            variant.sku = clean_sku

        if data.name is not None:
            variant.name = data.name.strip()
        if data.price is not None:
            variant.price = data.price if data.price > 0 else None
        if data.cost_price is not None:
            variant.cost_price = data.cost_price
        if data.inventory_quantity is not None:
            variant.inventory_quantity = max(data.inventory_quantity, 0)
        if data.low_stock_threshold is not None:
            variant.low_stock_threshold = data.low_stock_threshold
        if data.track_inventory is not None:
            variant.track_inventory = data.track_inventory
        if data.supplier_sku is not None:
            variant.supplier_sku = data.supplier_sku
        if data.supplier_shipping_cost is not None:
            variant.supplier_shipping_cost = data.supplier_shipping_cost
        if data.supplier_product_url is not None:
            variant.supplier_product_url = data.supplier_product_url
        if data.is_active is not None:
            variant.is_active = data.is_active

        await session.flush()
        return variant

    @staticmethod
    async def delete_variant(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        product_id: uuid.UUID,
        variant_id: uuid.UUID,
    ) -> None:
        await set_tenant_rls_context(session, tenant_id=tenant_id)
        variant = (
            await session.execute(
                select(ProductVariant).where(
                    ProductVariant.tenant_id == tenant_id,
                    ProductVariant.product_id == product_id,
                    ProductVariant.id == variant_id,
                )
            )
        ).scalar_one_or_none()
        if not variant:
            raise NotFoundError(detail="Variant not found.")
        await session.delete(variant)
        await session.flush()

    @staticmethod
    async def delete_image(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        product_id: uuid.UUID,
        image_id: uuid.UUID,
    ) -> None:
        await set_tenant_rls_context(session, tenant_id=tenant_id)
        image = (
            await session.execute(
                select(ProductImage).where(
                    ProductImage.tenant_id == tenant_id,
                    ProductImage.product_id == product_id,
                    ProductImage.id == image_id,
                )
            )
        ).scalar_one_or_none()
        if not image:
            raise NotFoundError(detail="Image not found.")
        await session.delete(image)
        await session.flush()
