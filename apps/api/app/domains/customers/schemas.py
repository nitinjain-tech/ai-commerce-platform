import uuid
from datetime import datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class StoreCustomerRead(BaseModel):
    user_id: Optional[uuid.UUID] = Field(None, alias="userId")
    email: str
    display_name: str = Field(..., alias="displayName")
    role: str
    orders_count: int = Field(0, alias="ordersCount")
    total_spent: Decimal = Field(Decimal("0.00"), alias="totalSpent")
    last_order_at: Optional[datetime] = Field(None, alias="lastOrderAt")
    joined_at: Optional[datetime] = Field(None, alias="joinedAt")

    model_config = ConfigDict(populate_by_name=True)
