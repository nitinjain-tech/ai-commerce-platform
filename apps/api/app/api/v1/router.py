from fastapi import APIRouter

from app.domains.ai.router import (
    admin_router as admin_ai_router,
)
from app.domains.ai.router import (
    platform_router as platform_ai_router,
)
from app.domains.ai.router import (
    storefront_router as storefront_ai_router,
)
from app.domains.analytics.router import admin_router as admin_analytics_router
from app.domains.auth.router import router as auth_router
from app.domains.cart.router import router as cart_router
from app.domains.catalog.router import (
    admin_router as admin_catalog_router,
)
from app.domains.catalog.router import (
    media_router,
    storage_router,
)
from app.domains.catalog.router import (
    router as catalog_router,
)
from app.domains.customers.router import admin_router as admin_customers_router
from app.domains.dropshipping.router import admin_router as admin_dropshipping_router
from app.domains.inventory.router import admin_router as admin_inventory_router
from app.domains.jobs.router import router as jobs_router
from app.domains.orders.router import (
    admin_router as admin_orders_router,
)
from app.domains.orders.router import (
    customer_router as customer_orders_router,
)
from app.domains.orders.router import (
    storefront_router as storefront_orders_router,
)
from app.domains.subscriptions.router import (
    admin_router as admin_subscription_router,
)
from app.domains.subscriptions.router import (
    platform_router as platform_subscription_router,
)
from app.domains.subscriptions.router import (
    public_router as public_subscription_router,
)
from app.domains.tenants.router import admin_router as admin_tenants_router
from app.domains.tenants.router import router as tenants_router

api_v1_router = APIRouter()

api_v1_router.include_router(auth_router)
api_v1_router.include_router(tenants_router)
api_v1_router.include_router(admin_tenants_router)
api_v1_router.include_router(jobs_router)
api_v1_router.include_router(catalog_router)
api_v1_router.include_router(admin_catalog_router)
api_v1_router.include_router(storage_router)
api_v1_router.include_router(media_router)
api_v1_router.include_router(cart_router)
api_v1_router.include_router(storefront_orders_router)
api_v1_router.include_router(customer_orders_router)
api_v1_router.include_router(admin_orders_router)
api_v1_router.include_router(admin_inventory_router)
api_v1_router.include_router(admin_analytics_router)
api_v1_router.include_router(admin_customers_router)
api_v1_router.include_router(admin_dropshipping_router)
api_v1_router.include_router(public_subscription_router)
api_v1_router.include_router(admin_subscription_router)
api_v1_router.include_router(platform_subscription_router)
api_v1_router.include_router(admin_ai_router)
api_v1_router.include_router(platform_ai_router)
api_v1_router.include_router(storefront_ai_router)
