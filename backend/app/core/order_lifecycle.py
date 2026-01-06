from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional

from app.domain.models import Order, PaymentStatus, TenantSettings

DEFAULT_GRACE_HOURS = 4
DEFAULT_NEW_UNPAID_TTL_HOURS = 8
DEFAULT_ARCHIVE_ACTION = "CANCELLED"

UNPAID_STATUSES = {
    PaymentStatus.UNPAID,
    PaymentStatus.PENDING,
    PaymentStatus.FAILED,
    PaymentStatus.ON_HOLD,
}

DONE_STATUSES = {"DONE", "DELIVERED", "CANCELLED"}


@dataclass(frozen=True)
class OrderLifecycleConfig:
    auto_archive_enabled: bool
    grace_hours: int
    new_unpaid_ttl_hours: int
    archive_action: str


def _get_flag(settings: Optional[TenantSettings], key: str, default):
    if not settings or not settings.feature_flags:
        return default
    value = settings.feature_flags.get(key, default)
    return default if value is None else value


def resolve_lifecycle_config(settings: Optional[TenantSettings]) -> OrderLifecycleConfig:
    return OrderLifecycleConfig(
        auto_archive_enabled=bool(_get_flag(settings, "orders_auto_archive_enabled", True)),
        grace_hours=int(_get_flag(settings, "orders_grace_hours", DEFAULT_GRACE_HOURS)),
        new_unpaid_ttl_hours=int(
            _get_flag(settings, "orders_new_unpaid_ttl_hours", DEFAULT_NEW_UNPAID_TTL_HOURS)
        ),
        archive_action=str(_get_flag(settings, "orders_archive_action", DEFAULT_ARCHIVE_ACTION)).upper(),
    )


def get_order_anchor(order: Order) -> datetime:
    if order.requested_pickup_time:
        return order.requested_pickup_time
    return order.created_at or datetime.utcnow()


def get_order_expiry(order: Order, settings: Optional[TenantSettings]) -> datetime:
    config = resolve_lifecycle_config(settings)
    anchor = get_order_anchor(order)
    if order.status in {"NEW", "ON_HOLD"} and order.payment_status in UNPAID_STATUSES:
        if not order.requested_pickup_time:
            base_time = order.created_at or anchor
            return base_time + timedelta(hours=config.new_unpaid_ttl_hours)
    return anchor + timedelta(hours=config.grace_hours)


def is_order_expired(order: Order, settings: Optional[TenantSettings], now: Optional[datetime] = None) -> bool:
    if order.status in DONE_STATUSES:
        return False
    current = now or datetime.utcnow()
    anchor = get_order_anchor(order)
    config = resolve_lifecycle_config(settings)
    if order.requested_pickup_time and order.requested_pickup_time > current:
        return False
    if order.status in {"NEW", "ON_HOLD"} and order.payment_status in UNPAID_STATUSES:
        if not order.requested_pickup_time:
            return current > get_order_expiry(order, settings)
    return current > get_order_expiry(order, settings)


def resolve_archive_action(order: Order, settings: Optional[TenantSettings]) -> str:
    config = resolve_lifecycle_config(settings)
    action = config.archive_action
    if action == "DONE":
        return "DONE"
    if order.payment_status not in UNPAID_STATUSES:
        return "DONE"
    return "CANCELLED"
