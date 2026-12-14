import hashlib
import hmac
import time
import uuid
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional, Tuple

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import BadRequestError
from app.core.logging import logger
from app.db.rls import set_tenant_rls_context
from app.domains.orders.models import WebhookEvent

# Two-decimal currencies vs zero-decimal currencies (expand when adding JPY/KRW/etc.)
_ZERO_DECIMAL_CURRENCIES = frozenset({"JPY", "KRW", "VND"})

ALLOWED_ORDER_STATUS_TRANSITIONS = {
    "pending": {"pending", "confirmed", "packed", "shipped", "delivered", "cancelled"},
    "confirmed": {"confirmed", "packed", "shipped", "delivered", "cancelled"},
    "packed": {"packed", "shipped", "delivered", "cancelled"},
    "shipped": {"shipped", "delivered", "cancelled"},
    "delivered": {"delivered"},
    "cancelled": {"cancelled"},
}


def validate_order_status_transition(current_status: str, new_status: str) -> None:
    """Enforce monotonic order lifecycle transitions (prevents reopening delivered/cancelled orders)."""
    allowed = ALLOWED_ORDER_STATUS_TRANSITIONS.get(current_status, set())
    if new_status not in allowed:
        raise BadRequestError(
            detail=f"Cannot transition order status from '{current_status}' back to '{new_status}'."
        )


def verify_razorpay_webhook_signature(
    raw_body: bytes, signature_header: Optional[str], webhook_secret: str
) -> bool:
    """Verify Razorpay `X-Razorpay-Signature` HMAC-SHA256 hex digest in constant time."""
    if not signature_header or not webhook_secret:
        return False
    expected = hmac.new(
        webhook_secret.encode("utf-8"),
        raw_body,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, signature_header.strip())


def verify_stripe_webhook_signature(
    raw_body: bytes,
    stripe_signature_header: Optional[str],
    webhook_secret: str,
    tolerance_seconds: int = 300,
    current_timestamp: Optional[int] = None,
) -> bool:
    """
    Verify Stripe `Stripe-Signature` header (`t=<ts>,v1=<sig>`) using constant-time comparison
    and replay-window enforcement.
    """
    if not stripe_signature_header or not webhook_secret:
        return False

    timestamp_str: Optional[str] = None
    signatures: list[str] = []
    for part in stripe_signature_header.split(","):
        if "=" not in part:
            continue
        k, v = part.strip().split("=", 1)
        if k == "t":
            timestamp_str = v.strip()
        elif k == "v1":
            signatures.append(v.strip())

    if not timestamp_str or not signatures:
        return False

    try:
        ts = int(timestamp_str)
    except ValueError:
        return False

    now_ts = int(time.time()) if current_timestamp is None else current_timestamp
    if abs(now_ts - ts) > tolerance_seconds:
        return False

    signed_payload = f"{ts}.".encode("utf-8") + raw_body
    expected_sig = hmac.new(
        webhook_secret.encode("utf-8"),
        signed_payload,
        hashlib.sha256,
    ).hexdigest()

    return any(hmac.compare_digest(expected_sig, candidate) for candidate in signatures)


def to_minor_units(amount: Decimal, currency: str) -> int:
    multiplier = Decimal("1") if currency.upper() in _ZERO_DECIMAL_CURRENCIES else Decimal("100")
    return int((amount * multiplier).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def verify_settlement_match(
    order_total: Decimal,
    order_currency: str,
    paid_minor_units: int,
    paid_currency: str,
) -> None:
    """
    Prevent payment amount / currency tampering attacks by asserting the gateway-settled amount
    and currency match the server-computed DB order total down to the minor unit.
    """
    if order_currency.strip().upper() != paid_currency.strip().upper():
        logger.warning(
            f"Payment currency mismatch detected: expected={order_currency} got={paid_currency}"
        )
        raise BadRequestError(
            detail=f"Currency mismatch: order requires '{order_currency}', received '{paid_currency}'."
        )

    expected_minor = to_minor_units(order_total, order_currency)
    if paid_minor_units != expected_minor:
        logger.warning(
            f"Payment amount tampering/mismatch detected: expected={expected_minor} got={paid_minor_units}"
        )
        raise BadRequestError(
            detail=f"Paid amount ({paid_minor_units}) does not match required order total ({expected_minor})."
        )


async def claim_webhook_event(
    session: AsyncSession,
    provider: str,
    event_id: str,
    event_type: str,
    raw_body: bytes,
    signature_verified: bool,
    tenant_id: Optional[uuid.UUID] = None,
) -> Tuple[WebhookEvent, bool]:
    """
    Atomically claim a payment gateway webhook event using `(provider, event_id)` uniqueness
    so retried or replayed webhooks are safely deduplicated.
    Returns `(webhook_event, is_newly_claimed)`.
    """
    await set_tenant_rls_context(session, tenant_id=tenant_id, is_platform_admin=tenant_id is None)
    clean_provider = provider.lower().strip()
    clean_event_id = event_id.strip()
    payload_hash = hashlib.sha256(raw_body).hexdigest()

    existing = (
        await session.execute(
            select(WebhookEvent).where(
                WebhookEvent.provider == clean_provider,
                WebhookEvent.event_id == clean_event_id,
            )
        )
    ).scalar_one_or_none()
    if existing:
        return existing, False

    event = WebhookEvent(
        tenant_id=tenant_id,
        provider=clean_provider,
        event_id=clean_event_id,
        event_type=event_type.strip(),
        signature_verified=signature_verified,
        payload_hash=payload_hash,
        status="received",
    )
    try:
        async with session.begin_nested():
            session.add(event)
            await session.flush()
        return event, True
    except IntegrityError:
        existing_after_race = (
            await session.execute(
                select(WebhookEvent).where(
                    WebhookEvent.provider == clean_provider,
                    WebhookEvent.event_id == clean_event_id,
                )
            )
        ).scalar_one()
        return existing_after_race, False
