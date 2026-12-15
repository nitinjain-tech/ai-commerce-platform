import argparse
import asyncio
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy import delete, select

import app.db.registry  # noqa: F401
from app.core.currency import format_currency
from app.core.security import hash_password
from app.db.rls import set_tenant_rls_context
from app.db.session import async_session_maker
from app.domains.auth.models import Membership, User
from app.domains.catalog.models import Category, Product, ProductImage, ProductVariant
from app.domains.inventory.models import InventoryMovement
from app.domains.orders.models import Order, OrderItem
from app.domains.tenants.models import Tenant

DEMO_ORDER_PREFIX = "ORD-DEMO-"
DEMO_POS_PREFIX = "POS-DEMO-"
DEMO_REF_PREFIX = "DEMO-INIT-"


async def _get_or_create_customer(
    session,
    tenant_id: uuid.UUID,
    email: str,
    display_name: str,
) -> User:
    user = (
        await session.execute(select(User).where(User.email == email))
    ).scalar_one_or_none()
    if not user:
        user = User(
            id=uuid.uuid4(),
            email=email,
            password_hash=hash_password("Customer123!"),
            display_name=display_name,
            is_active=True,
            is_platform_admin=False,
        )
        session.add(user)
        await session.flush()

    membership = (
        await session.execute(
            select(Membership).where(
                Membership.user_id == user.id,
                Membership.tenant_id == tenant_id,
            )
        )
    ).scalar_one_or_none()
    if not membership:
        session.add(
            Membership(
                id=uuid.uuid4(),
                user_id=user.id,
                tenant_id=tenant_id,
                role="customer",
                is_active=True,
            )
        )
        await session.flush()
    return user


async def seed_analytics_demo(store_slug: str = "apex-athletics", reset: bool = False) -> None:
    now = datetime.now(timezone.utc)

    async with async_session_maker() as session:
        async with session.begin():
            await set_tenant_rls_context(session, is_platform_admin=True)

            tenant = (
                await session.execute(select(Tenant).where(Tenant.slug == store_slug))
            ).scalar_one_or_none()
            if not tenant:
                raise RuntimeError(
                    f"Store '{store_slug}' was not found. Seed base data first or pass an existing --store slug."
                )

            existing_demo = (
                await session.execute(
                    select(Order).where(
                        Order.tenant_id == tenant.id,
                        Order.order_number == f"{DEMO_ORDER_PREFIX}01",
                    )
                )
            ).scalar_one_or_none()

            if existing_demo and not reset:
                print(
                    f"ℹ Demo orders already exist for '{store_slug}'. "
                    "Pass --reset to refresh timestamps, stock, and sales."
                )
                return

            if reset:
                await session.execute(
                    delete(Order).where(
                        Order.tenant_id == tenant.id,
                        Order.order_number.like(f"{DEMO_ORDER_PREFIX}%")
                        | Order.order_number.like(f"{DEMO_POS_PREFIX}%"),
                    )
                )
                await session.execute(
                    delete(InventoryMovement).where(
                        InventoryMovement.tenant_id == tenant.id,
                        InventoryMovement.reference_id.like(f"{DEMO_REF_PREFIX}%")
                        | InventoryMovement.reference_id.like(f"{DEMO_ORDER_PREFIX}%")
                        | InventoryMovement.reference_id.like(f"{DEMO_POS_PREFIX}%")
                        | (InventoryMovement.reference_id == "DEMO-DAMAGE-01"),
                    )
                )
                await session.flush()

            # Find a store admin user for audit attribution
            admin_row = (
                await session.execute(
                    select(Membership.user_id)
                    .where(
                        Membership.tenant_id == tenant.id,
                        Membership.role == "store_admin",
                    )
                    .limit(1)
                )
            ).first()
            admin_user_id: Optional[uuid.UUID] = admin_row[0] if admin_row else None

            # 1. Ensure categories
            categories_spec = [
                {
                    "slug": "footwear",
                    "name": "Footwear",
                    "description": "High-performance running & trail footwear",
                    "image_url": "https://images.unsplash.com/photo-1542291026-7eec264c27ff?w=600&auto=format&fit=crop",
                    "sort_order": 1,
                },
                {
                    "slug": "apparel",
                    "name": "Apparel",
                    "description": "Breathable technical tees, shorts, and training layers",
                    "image_url": "https://images.unsplash.com/photo-1581655353564-df123a1eb820?w=600&auto=format&fit=crop",
                    "sort_order": 2,
                },
                {
                    "slug": "accessories",
                    "name": "Accessories",
                    "description": "Hydration gear, gym bags, and headwear",
                    "image_url": "https://images.unsplash.com/photo-1553062407-98eeb64c6a62?w=600&auto=format&fit=crop",
                    "sort_order": 3,
                },
                {
                    "slug": "recovery-gear",
                    "name": "Recovery & Training",
                    "description": "Kettlebells, mobility rollers, and strength essentials",
                    "image_url": "https://images.unsplash.com/photo-1517836357463-d25dfeac3438?w=600&auto=format&fit=crop",
                    "sort_order": 4,
                },
            ]
            cat_map: Dict[str, Category] = {}
            for spec in categories_spec:
                cat = (
                    await session.execute(
                        select(Category).where(
                            Category.tenant_id == tenant.id,
                            Category.slug == spec["slug"],
                        )
                    )
                ).scalar_one_or_none()
                if not cat:
                    cat = Category(
                        id=uuid.uuid4(),
                        tenant_id=tenant.id,
                        name=spec["name"],
                        slug=spec["slug"],
                        description=spec["description"],
                        image_url=spec["image_url"],
                        sort_order=spec["sort_order"],
                        is_active=True,
                    )
                    session.add(cat)
                    await session.flush()
                cat_map[spec["slug"]] = cat

            # 2. Catalog products with cost_price (COGS) & initial stock before demo sales
            # Initial stock is chosen so final on-hand stock after sales includes:
            # - healthy SKUs
            # - low-stock fast movers (reorder alerts)
            # - 1 out-of-stock bestseller (critical alert)
            # - 2 slow-moving / zero-sales items (capital tied up card)
            products_spec: List[Dict[str, Any]] = [
                {
                    "slug": "apex-velocity-runner",
                    "name": "Apex Velocity Runner",
                    "category": "footwear",
                    "price": Decimal("139.99"),
                    "compare": Decimal("159.99"),
                    "cost": Decimal("58.00"),
                    "featured": True,
                    "desc": "Carbon-infused road runner built for marathon energy return and responsive cushioning.",
                    "img": "https://images.unsplash.com/photo-1542291026-7eec264c27ff?w=800&auto=format&fit=crop",
                    "variants": [
                        {"sku": "VEL-RN-08", "name": "Size US 8", "initial_qty": 22, "threshold": 5},
                        {"sku": "VEL-RN-09", "name": "Size US 9", "initial_qty": 16, "threshold": 6},
                        {"sku": "VEL-RN-10", "name": "Size US 10", "initial_qty": 26, "threshold": 6},
                        {"sku": "VEL-RN-11", "name": "Size US 11", "initial_qty": 18, "threshold": 5},
                    ],
                },
                {
                    "slug": "pulse-training-short",
                    "name": 'Pulse Training Short 7"',
                    "category": "apparel",
                    "price": Decimal("48.00"),
                    "compare": None,
                    "cost": Decimal("16.50"),
                    "featured": True,
                    "desc": "Four-way stretch sweat-wicking training shorts with zippered phone pocket.",
                    "img": "https://images.unsplash.com/photo-1591195853828-11db59a44f6b?w=800&auto=format&fit=crop",
                    "variants": [
                        {"sku": "PLS-SH-S", "name": "Small (30)", "initial_qty": 30, "threshold": 6},
                        {"sku": "PLS-SH-M", "name": "Medium (32)", "initial_qty": 40, "threshold": 8},
                        {"sku": "PLS-SH-L", "name": "Large (34)", "initial_qty": 28, "threshold": 6},
                    ],
                },
                {
                    "slug": "aerovent-performance-tee",
                    "name": "AeroVent Performance Tee",
                    "category": "apparel",
                    "price": Decimal("38.00"),
                    "compare": None,
                    "cost": Decimal("13.00"),
                    "featured": False,
                    "desc": "Micro-mesh technical tee with anti-odor threading for high-output sessions.",
                    "img": "https://images.unsplash.com/photo-1521572267360-ee0c2909d518?w=800&auto=format&fit=crop",
                    "variants": [
                        {"sku": "AERO-TEE-S", "name": "Charcoal / S", "initial_qty": 14, "threshold": 6},
                        {"sku": "AERO-TEE-M", "name": "Charcoal / M", "initial_qty": 32, "threshold": 6},
                        {"sku": "AERO-TEE-L", "name": "Charcoal / L", "initial_qty": 26, "threshold": 6},
                    ],
                },
                {
                    "slug": "summit-gym-duffle",
                    "name": "Summit Gym Duffle 45L",
                    "category": "accessories",
                    "price": Decimal("75.00"),
                    "compare": Decimal("90.00"),
                    "cost": Decimal("34.00"),
                    "featured": True,
                    "desc": "Weatherproof ballistic nylon duffle with ventilated shoe compartment.",
                    "img": "https://images.unsplash.com/photo-1553062407-98eeb64c6a62?w=800&auto=format&fit=crop",
                    "variants": [
                        # Intentionally 0 sales so analytics highlights slow-moving inventory
                        {"sku": "SUM-DUF-BLK", "name": "Matte Black (45L)", "initial_qty": 22, "threshold": 5},
                    ],
                },
                {
                    "slug": "apex-insulated-flask",
                    "name": "Apex Insulated Flask 32oz",
                    "category": "accessories",
                    "price": Decimal("29.99"),
                    "compare": None,
                    "cost": Decimal("9.50"),
                    "featured": False,
                    "desc": "Double-wall vacuum-insulated stainless bottle that keeps drinks cold 24h.",
                    "img": "https://images.unsplash.com/photo-1602143407151-7111542de6e8?w=800&auto=format&fit=crop",
                    "variants": [
                        {"sku": "FLASK-32-STEEL", "name": "Brushed Steel", "initial_qty": 45, "threshold": 8},
                    ],
                },
                {
                    "slug": "titan-carbon-trail-shoe",
                    "name": "Titan Carbon Trail Shoe",
                    "category": "footwear",
                    "price": Decimal("165.00"),
                    "compare": Decimal("189.00"),
                    "cost": Decimal("72.00"),
                    "featured": True,
                    "desc": "All-terrain Vibram-grip trail shoe engineered with rock-plate stability.",
                    "img": "https://images.unsplash.com/photo-1606107557195-0e29a4b5b4aa?w=800&auto=format&fit=crop",
                    "variants": [
                        {"sku": "TITAN-TRL-09", "name": "Forest Slate / US 9", "initial_qty": 16, "threshold": 5},
                        {"sku": "TITAN-TRL-10", "name": "Forest Slate / US 10", "initial_qty": 14, "threshold": 5},
                    ],
                },
                {
                    "slug": "progrip-kettlebell-16kg",
                    "name": "ProGrip Kettlebell 16kg",
                    "category": "recovery-gear",
                    "price": Decimal("85.00"),
                    "compare": Decimal("98.00"),
                    "cost": Decimal("54.00"),
                    "featured": False,
                    "desc": "Powder-coated cast iron competition kettlebell with ergonomic wide handle.",
                    "img": "https://images.unsplash.com/photo-1517836357463-d25dfeac3438?w=800&auto=format&fit=crop",
                    "variants": [
                        {"sku": "KBL-16KG-BLK", "name": "Matte Cast Iron / 16kg", "initial_qty": 9, "threshold": 4},
                    ],
                },
                {
                    "slug": "cloudfoam-recovery-roller",
                    "name": "CloudFoam Recovery Roller",
                    "category": "recovery-gear",
                    "price": Decimal("55.00"),
                    "compare": None,
                    "cost": Decimal("22.00"),
                    "featured": False,
                    "desc": "High-density textured EVA foam roller for deep myofascial release.",
                    "img": "https://images.unsplash.com/photo-1571019613454-1cb2f99b2d8b?w=800&auto=format&fit=crop",
                    "variants": [
                        # Intentionally 0 sales to highlight working capital tied up in slow movers
                        {"sku": "FOAM-RLR-PRO", "name": "Onyx / 18-inch", "initial_qty": 36, "threshold": 6},
                    ],
                },
            ]

            sku_map: Dict[str, tuple[Product, ProductVariant]] = {}

            for p_spec in products_spec:
                prod = (
                    await session.execute(
                        select(Product).where(
                            Product.tenant_id == tenant.id,
                            Product.slug == p_spec["slug"],
                        )
                    )
                ).scalar_one_or_none()
                if not prod:
                    prod = Product(
                        id=uuid.uuid4(),
                        tenant_id=tenant.id,
                        category_id=cat_map[p_spec["category"]].id,
                        name=p_spec["name"],
                        slug=p_spec["slug"],
                        description=p_spec["desc"],
                        base_price=p_spec["price"],
                        compare_at_price=p_spec["compare"],
                        cost_price=p_spec["cost"],
                        currency=tenant.currency or "INR",
                        is_active=True,
                        is_featured=p_spec["featured"],
                    )
                    session.add(prod)
                    await session.flush()
                    session.add(
                        ProductImage(
                            id=uuid.uuid4(),
                            tenant_id=tenant.id,
                            product_id=prod.id,
                            url=p_spec["img"],
                            alt_text=prod.name,
                            is_thumbnail=True,
                        )
                    )
                    await session.flush()
                else:
                    prod.cost_price = p_spec["cost"]
                    prod.base_price = p_spec["price"]
                    prod.compare_at_price = p_spec["compare"]

                for v_spec in p_spec["variants"]:
                    var = (
                        await session.execute(
                            select(ProductVariant).where(
                                ProductVariant.tenant_id == tenant.id,
                                ProductVariant.sku == v_spec["sku"],
                            )
                        )
                    ).scalar_one_or_none()
                    if not var:
                        var = ProductVariant(
                            id=uuid.uuid4(),
                            tenant_id=tenant.id,
                            product_id=prod.id,
                            sku=v_spec["sku"],
                            name=v_spec["name"],
                            price=p_spec["price"],
                            cost_price=p_spec["cost"],
                            inventory_quantity=v_spec["initial_qty"],
                            low_stock_threshold=v_spec["threshold"],
                            is_active=True,
                        )
                        session.add(var)
                        await session.flush()
                    else:
                        var.cost_price = p_spec["cost"]
                        var.price = p_spec["price"]
                        var.inventory_quantity = v_spec["initial_qty"]
                        var.low_stock_threshold = v_spec["threshold"]

                    # Initial stock receipt ledger record (dated 28 days ago)
                    init_ts = now - timedelta(days=28)
                    session.add(
                        InventoryMovement(
                            id=uuid.uuid4(),
                            tenant_id=tenant.id,
                            variant_id=var.id,
                            movement_type="restock",
                            quantity_delta=v_spec["initial_qty"],
                            previous_quantity=0,
                            new_quantity=v_spec["initial_qty"],
                            reference_type="manual",
                            reference_id=f"{DEMO_REF_PREFIX}{var.sku}",
                            note="Opening warehouse stock intake",
                            created_by_user_id=admin_user_id,
                            created_at=init_ts,
                            updated_at=init_ts,
                        )
                    )
                    sku_map[var.sku] = (prod, var)

            # 3. Ensure online demo customers
            alice = await _get_or_create_customer(session, tenant.id, "customer@apex.local", "Alice Customer")
            maya = await _get_or_create_customer(session, tenant.id, "maya.lin@demo.local", "Maya Lin")
            marcus = await _get_or_create_customer(session, tenant.id, "marcus.reed@demo.local", "Marcus Reed")
            priya = await _get_or_create_customer(session, tenant.id, "priya.patel@demo.local", "Priya Patel")
            devon = await _get_or_create_customer(session, tenant.id, "devon.brooks@demo.local", "Devon Brooks")

            # 4. Seed realistic backdated online + offline POS orders across the last 22 days
            # Tuple schema:
            # (days_ago, hour_offset, channel, order_num, status, customer_user, cust_name, cust_email, note, [(sku, qty, optional_price)])
            orders_timeline: List[Dict[str, Any]] = [
                # Earlier month orders (visible in 30d window, excluded in 7d window)
                {
                    "days_ago": 21,
                    "channel": "online",
                    "order_number": f"{DEMO_ORDER_PREFIX}01",
                    "status": "delivered",
                    "user": alice,
                    "customer_name": "Alice Customer",
                    "customer_email": "customer@apex.local",
                    "note": "Leave at front porch",
                    "items": [("VEL-RN-09", 2, None), ("FLASK-32-STEEL", 2, None)],
                },
                {
                    "days_ago": 18,
                    "channel": "offline",
                    "order_number": f"{DEMO_POS_PREFIX}01",
                    "status": "delivered",
                    "user": None,
                    "customer_name": "Walk-in Marathon Club",
                    "customer_email": f"walkin@{store_slug}.local",
                    "note": "In-store fitting & counter checkout",
                    "items": [("VEL-RN-10", 3, None), ("PLS-SH-M", 3, None)],
                },
                # 14-day daily chart window (days_ago 13 down to 0)
                {
                    "days_ago": 13,
                    "channel": "online",
                    "order_number": f"{DEMO_ORDER_PREFIX}02",
                    "status": "delivered",
                    "user": maya,
                    "customer_name": "Maya Lin",
                    "customer_email": "maya.lin@demo.local",
                    "note": None,
                    "items": [("TITAN-TRL-09", 2, None), ("AERO-TEE-M", 2, None)],
                },
                {
                    "days_ago": 12,
                    "channel": "offline",
                    "order_number": f"{DEMO_POS_PREFIX}02",
                    "status": "delivered",
                    "user": None,
                    "customer_name": "Jordan (Counter POS)",
                    "customer_email": "jordan.pos@demo.local",
                    "note": "Paid via card terminal",
                    "items": [("KBL-16KG-BLK", 3, None), ("FLASK-32-STEEL", 2, None)],
                },
                {
                    "days_ago": 11,
                    "channel": "online",
                    "order_number": f"{DEMO_ORDER_PREFIX}03",
                    "status": "delivered",
                    "user": marcus,
                    "customer_name": "Marcus Reed",
                    "customer_email": "marcus.reed@demo.local",
                    "note": "Gift wrap requested",
                    "items": [("VEL-RN-11", 2, None), ("PLS-SH-L", 4, None)],
                },
                {
                    "days_ago": 10,
                    "channel": "offline",
                    "order_number": f"{DEMO_POS_PREFIX}03",
                    "status": "delivered",
                    "user": None,
                    "customer_name": "CrossFit Box Bulk",
                    "customer_email": "coach.cf@demo.local",
                    "note": "Offline bulk gym discount",
                    "items": [("AERO-TEE-M", 6, Decimal("34.00")), ("PLS-SH-M", 5, Decimal("44.00"))],
                },
                {
                    "days_ago": 9,
                    "channel": "online",
                    "order_number": f"{DEMO_ORDER_PREFIX}04",
                    "status": "delivered",
                    "user": priya,
                    "customer_name": "Priya Patel",
                    "customer_email": "priya.patel@demo.local",
                    "note": None,
                    "items": [("TITAN-TRL-10", 3, None), ("FLASK-32-STEEL", 3, None)],
                },
                {
                    "days_ago": 8,
                    "channel": "online",
                    "order_number": f"{DEMO_ORDER_PREFIX}05",
                    "status": "delivered",
                    "user": devon,
                    "customer_name": "Devon Brooks",
                    "customer_email": "devon.brooks@demo.local",
                    "note": None,
                    "items": [("VEL-RN-08", 3, None), ("AERO-TEE-S", 3, None)],
                },
                {
                    "days_ago": 7,
                    "channel": "offline",
                    "order_number": f"{DEMO_POS_PREFIX}04",
                    "status": "delivered",
                    "user": None,
                    "customer_name": "Weekend Runner Walk-in",
                    "customer_email": f"walkin@{store_slug}.local",
                    "note": "Saturday store popup",
                    "items": [("TITAN-TRL-09", 3, None), ("VEL-RN-10", 2, None), ("KBL-16KG-BLK", 2, None)],
                },
                {
                    "days_ago": 6,
                    "channel": "online",
                    "order_number": f"{DEMO_ORDER_PREFIX}06",
                    "status": "delivered",
                    "user": alice,
                    "customer_name": "Alice Customer",
                    "customer_email": "customer@apex.local",
                    "note": "Repeat order",
                    "items": [("PLS-SH-S", 4, None), ("AERO-TEE-S", 2, None)],
                },
                {
                    "days_ago": 5,
                    "channel": "offline",
                    "order_number": f"{DEMO_POS_PREFIX}05",
                    "status": "delivered",
                    "user": None,
                    "customer_name": "Samir Mehta (In-Store)",
                    "customer_email": "samir@demo.local",
                    "note": "Cash counter purchase",
                    "items": [("TITAN-TRL-10", 4, None), ("PLS-SH-L", 3, None)],
                },
                {
                    "days_ago": 5,
                    "channel": "online",
                    "order_number": f"{DEMO_ORDER_PREFIX}07",
                    "status": "delivered",
                    "user": maya,
                    "customer_name": "Maya Lin",
                    "customer_email": "maya.lin@demo.local",
                    "note": None,
                    "items": [("VEL-RN-09", 4, None), ("FLASK-32-STEEL", 4, None)],
                },
                {
                    "days_ago": 4,
                    "channel": "online",
                    "order_number": f"{DEMO_ORDER_PREFIX}08",
                    "status": "shipped",
                    "user": marcus,
                    "customer_name": "Marcus Reed",
                    "customer_email": "marcus.reed@demo.local",
                    "note": None,
                    "items": [("TITAN-TRL-10", 2, None), ("AERO-TEE-L", 5, None)],
                },
                {
                    "days_ago": 3,
                    "channel": "offline",
                    "order_number": f"{DEMO_POS_PREFIX}06",
                    "status": "delivered",
                    "user": None,
                    "customer_name": "Local Studio Trainer",
                    "customer_email": "trainer@demo.local",
                    "note": "Offline studio equipment pickup",
                    "items": [("KBL-16KG-BLK", 4, None), ("PLS-SH-M", 6, None)],
                },
                {
                    "days_ago": 2,
                    "channel": "online",
                    "order_number": f"{DEMO_ORDER_PREFIX}09",
                    "status": "shipped",
                    "user": priya,
                    "customer_name": "Priya Patel",
                    "customer_email": "priya.patel@demo.local",
                    "note": "Express shipping",
                    "items": [("VEL-RN-09", 4, None), ("TITAN-TRL-09", 3, None), ("FLASK-32-STEEL", 5, None)],
                },
                {
                    "days_ago": 2,
                    "channel": "offline",
                    "order_number": f"{DEMO_POS_PREFIX}07",
                    "status": "delivered",
                    "user": None,
                    "customer_name": "Walk-in Athlete #18",
                    "customer_email": f"walkin@{store_slug}.local",
                    "note": "In-store evening sale",
                    "items": [("AERO-TEE-S", 4, None), ("VEL-RN-10", 3, None)],
                },
                {
                    "days_ago": 1,
                    "channel": "online",
                    "order_number": f"{DEMO_ORDER_PREFIX}10",
                    "status": "processing",
                    "user": devon,
                    "customer_name": "Devon Brooks",
                    "customer_email": "devon.brooks@demo.local",
                    "note": None,
                    "items": [("TITAN-TRL-10", 3, None), ("PLS-SH-M", 4, None), ("AERO-TEE-M", 4, None)],
                },
                {
                    "days_ago": 1,
                    "channel": "offline",
                    "order_number": f"{DEMO_POS_PREFIX}08",
                    "status": "delivered",
                    "user": None,
                    "customer_name": "Corporate Wellness Counter",
                    "customer_email": "wellness@demo.local",
                    "note": "Corporate team gear counter invoice",
                    "items": [("VEL-RN-10", 4, Decimal("129.99")), ("FLASK-32-STEEL", 8, Decimal("26.00"))],
                },
                {
                    "days_ago": 0,
                    "channel": "online",
                    "order_number": f"{DEMO_ORDER_PREFIX}11",
                    "status": "pending",
                    "user": alice,
                    "customer_name": "Alice Customer",
                    "customer_email": "customer@apex.local",
                    "note": "Same-day pickup ready",
                    "items": [("VEL-RN-09", 2, None), ("PLS-SH-S", 3, None)],
                },
                {
                    "days_ago": 0,
                    "channel": "offline",
                    "order_number": f"{DEMO_POS_PREFIX}09",
                    "status": "delivered",
                    "user": None,
                    "customer_name": "Morning Walk-in Runner",
                    "customer_email": f"walkin@{store_slug}.local",
                    "note": "POS counter checkout",
                    "items": [("TITAN-TRL-09", 3, None), ("AERO-TEE-L", 3, None)],
                },
            ]

            online_count = 0
            offline_count = 0
            total_rev = Decimal("0.00")

            for spec in orders_timeline:
                ts = now - timedelta(days=spec["days_ago"], hours=(spec["days_ago"] % 5) + 1)
                is_offline = spec["channel"] == "offline"

                order_items: List[OrderItem] = []
                subtotal = Decimal("0.00")

                for sku, qty, price_override in spec["items"]:
                    prod, var = sku_map[sku]
                    unit_price = price_override if price_override is not None else (var.price or prod.base_price)
                    unit_cost = var.cost_price or prod.cost_price or Decimal("0.00")
                    line_total = (unit_price * qty).quantize(Decimal("0.01"))
                    subtotal += line_total

                    prev_qty = var.inventory_quantity
                    new_qty = max(prev_qty - qty, 0)
                    actual_delta = new_qty - prev_qty
                    var.inventory_quantity = new_qty

                    session.add(
                        InventoryMovement(
                            id=uuid.uuid4(),
                            tenant_id=tenant.id,
                            variant_id=var.id,
                            movement_type="sale",
                            quantity_delta=actual_delta,
                            previous_quantity=prev_qty,
                            new_quantity=new_qty,
                            reference_type="offline_sale" if is_offline else "order",
                            reference_id=spec["order_number"],
                            note=(
                                f"Offline / counter POS sale ({spec['order_number']})"
                                if is_offline
                                else f"Online storefront checkout ({spec['order_number']})"
                            ),
                            created_by_user_id=admin_user_id if is_offline else (spec["user"].id if spec["user"] else None),
                            created_at=ts,
                            updated_at=ts,
                        )
                    )

                    order_items.append(
                        OrderItem(
                            id=uuid.uuid4(),
                            tenant_id=tenant.id,
                            product_id=prod.id,
                            variant_id=var.id,
                            product_name=prod.name,
                            variant_name=var.name,
                            sku=var.sku,
                            quantity=qty,
                            unit_price=unit_price,
                            unit_cost=unit_cost,
                            line_total=line_total,
                            created_at=ts,
                            updated_at=ts,
                        )
                    )

                shipping = (
                    {
                        "channel": "in_store_pos",
                        "line1": "In-Store Counter Sale",
                        "city": "In-Store",
                        "postalCode": "00000",
                        "country": "US",
                    }
                    if is_offline
                    else {
                        "channel": "online",
                        "line1": f"{100 + spec['days_ago'] * 7} Market Street",
                        "city": "Austin",
                        "state": "TX",
                        "postalCode": "78701",
                        "country": "US",
                    }
                )

                order = Order(
                    id=uuid.uuid4(),
                    tenant_id=tenant.id,
                    user_id=spec["user"].id if spec["user"] else None,
                    order_number=spec["order_number"],
                    status=spec["status"],
                    customer_email=spec["customer_email"],
                    customer_name=spec["customer_name"],
                    shipping_address=shipping,
                    subtotal=subtotal,
                    total_amount=subtotal,
                    currency=tenant.currency or "INR",
                    notes=spec["note"],
                    created_at=ts,
                    updated_at=ts,
                )
                session.add(order)
                await session.flush()

                for oi in order_items:
                    oi.order_id = order.id
                    session.add(oi)

                total_rev += subtotal
                if is_offline:
                    offline_count += 1
                else:
                    online_count += 1

            # 5. Add 1 small damage audit adjustment for realism
            _, damaged_var = sku_map["FLASK-32-STEEL"]
            dmg_ts = now - timedelta(days=4)
            prev_q = damaged_var.inventory_quantity
            damaged_var.inventory_quantity = max(prev_q - 2, 0)
            session.add(
                InventoryMovement(
                    id=uuid.uuid4(),
                    tenant_id=tenant.id,
                    variant_id=damaged_var.id,
                    movement_type="damage",
                    quantity_delta=damaged_var.inventory_quantity - prev_q,
                    previous_quantity=prev_q,
                    new_quantity=damaged_var.inventory_quantity,
                    reference_type="manual",
                    reference_id="DEMO-DAMAGE-01",
                    note="2 units dented in stockroom transit",
                    created_by_user_id=admin_user_id,
                    created_at=dmg_ts,
                    updated_at=dmg_ts,
                )
            )

            await session.flush()
            print(
                f"✅ Seeded analytics demo data for '{store_slug}': "
                f"{len(products_spec)} products ({len(sku_map)} SKUs), "
                f"{online_count} online orders + {offline_count} offline POS sales, "
                f"gross revenue {format_currency(total_rev, tenant.currency)}."
            )


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed rich local analytics demo data for a store.")
    parser.add_argument("--store", default="apex-athletics", help="Store slug to populate (default: apex-athletics)")
    parser.add_argument("--reset", action="store_true", help="Replace existing demo orders & movements cleanly")
    args = parser.parse_args()
    asyncio.run(seed_analytics_demo(store_slug=args.store, reset=args.reset))


if __name__ == "__main__":
    main()
