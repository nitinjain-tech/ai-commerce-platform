"""Import every ORM model so SQLAlchemy Base.metadata resolves all foreign keys."""

from app.domains.ai.models import (  # noqa: F401
    AIConversation,
    AIMessageRecord,
    AIPlatformConfig,
    AIUsageLog,
    ProductEmbedding,
    TenantAIConfig,
)
from app.domains.auth.models import AuditLog, Membership, RefreshToken, User  # noqa: F401
from app.domains.cart.models import Cart, CartItem  # noqa: F401
from app.domains.catalog.models import (  # noqa: F401
    Category,
    MediaAsset,
    Product,
    ProductImage,
    ProductVariant,
)
from app.domains.dropshipping.models import Supplier  # noqa: F401
from app.domains.inventory.models import InventoryMovement  # noqa: F401
from app.domains.jobs.models import BackgroundJob  # noqa: F401
from app.domains.orders.models import Order, OrderItem, WebhookEvent  # noqa: F401
from app.domains.subscriptions.models import (  # noqa: F401
    SubscriptionPlan,
    TenantSubscription,
)
from app.domains.tenants.models import Tenant  # noqa: F401
