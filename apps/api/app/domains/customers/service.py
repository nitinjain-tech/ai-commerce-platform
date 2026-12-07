import uuid
from decimal import Decimal
from typing import Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.rls import set_tenant_rls_context
from app.domains.auth.models import Membership, User
from app.domains.customers.schemas import StoreCustomerRead
from app.domains.orders.models import Order


class CustomerDirectoryService:
    @staticmethod
    async def list_store_customers(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        search: Optional[str] = None,
    ) -> List[StoreCustomerRead]:
        await set_tenant_rls_context(session, tenant_id=tenant_id)

        # 1. Load store memberships joined with user
        mem_stmt = (
            select(Membership, User)
            .join(User, Membership.user_id == User.id)
            .where(Membership.tenant_id == tenant_id, Membership.is_active.is_(True))
        )
        mem_rows = (await session.execute(mem_stmt)).all()

        customers_by_email: Dict[str, StoreCustomerRead] = {}
        for membership, user in mem_rows:
            email = user.email.lower()
            customers_by_email[email] = StoreCustomerRead(
                user_id=user.id,
                email=user.email,
                display_name=user.display_name,
                role=membership.role,
                orders_count=0,
                total_spent=Decimal("0.00"),
                last_order_at=None,
                joined_at=membership.created_at,
            )

        # 2. Aggregate non-cancelled orders in this store (also captures guest shoppers!)
        orders_stmt = select(Order).where(Order.tenant_id == tenant_id)
        orders = list((await session.execute(orders_stmt)).scalars().all())
        for order in orders:
            email = order.customer_email.lower()
            entry = customers_by_email.get(email)
            if not entry:
                entry = StoreCustomerRead(
                    user_id=order.user_id,
                    email=order.customer_email,
                    display_name=order.customer_name,
                    role="guest",
                    orders_count=0,
                    total_spent=Decimal("0.00"),
                    last_order_at=None,
                    joined_at=order.created_at,
                )
                customers_by_email[email] = entry

            if order.status != "cancelled":
                entry.orders_count += 1
                entry.total_spent += order.total_amount
            if entry.last_order_at is None or order.created_at > entry.last_order_at:
                entry.last_order_at = order.created_at

        results = list(customers_by_email.values())
        if search:
            q = search.strip().lower()
            results = [
                c for c in results if q in c.email.lower() or q in c.display_name.lower()
            ]

        results.sort(key=lambda c: (c.total_spent, c.orders_count), reverse=True)
        return results
