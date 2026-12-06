"""Sensors for nooch."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import NoochConfigEntry
from .coordinator import NoochData, cents, order_datetime, simplify_order
from .entity import NoochEntity

CURRENCY = "CHF"


# Order / payment states (Sylius) whose amount was not actually spent.
_VOID_STATES = {"cancelled"}
_VOID_PAYMENT_STATES = {"cancelled", "refunded"}


def _counts_as_spent(order: dict[str, Any]) -> bool:
    return (
        order.get("state") not in _VOID_STATES
        and order.get("paymentState") not in _VOID_PAYMENT_STATES
    )


def _spent_since(data: NoochData, start) -> float:
    total = 0
    for order in data.orders:
        when = order_datetime(order)
        if when and when >= start and _counts_as_spent(order):
            total += (order.get("totals") or {}).get("total") or 0
    return cents(total) or 0.0


def _spent_attrs(data: NoochData, start) -> dict[str, Any]:
    """Say whether the loaded orders reach back to the start of the period.

    Only the most recent orders are loaded (see the order limit option). If
    the limit was hit and the oldest loaded order is still inside the period,
    older orders in the period are missing from the total.
    """
    limit = data.order_limit
    oldest = order_datetime(data.orders[-1]) if data.orders else None
    complete = not (limit and len(data.orders) >= limit and oldest and oldest >= start)
    return {"complete": complete, "counted_since": oldest.isoformat() if oldest else None}


def _month_start():
    return dt_util.start_of_local_day().replace(day=1)


def _year_start():
    return dt_util.start_of_local_day().replace(month=1, day=1)


def _club(data: NoochData) -> dict[str, Any]:
    return data.me.get("club") or {}


def _tier_name(tier: dict[str, Any] | None) -> str | None:
    if not tier:
        return None
    return tier.get("name") or tier.get("title") or (
        str(tier["tier"]) if tier.get("tier") is not None else None
    )


@dataclass(frozen=True, kw_only=True)
class NoochSensorDescription(SensorEntityDescription):
    value_fn: Callable[[NoochData], Any]
    attrs_fn: Callable[[NoochData], dict[str, Any] | None] = lambda _: None


SENSORS: tuple[NoochSensorDescription, ...] = (
    NoochSensorDescription(
        key="last_order",
        device_class=SensorDeviceClass.TIMESTAMP,
        icon="mdi:noodles",
        value_fn=lambda d: order_datetime(d.last_order) if d.last_order else None,
        attrs_fn=lambda d: simplify_order(d.last_order) if d.last_order else None,
    ),
    NoochSensorDescription(
        key="last_order_total",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement=CURRENCY,
        suggested_display_precision=2,
        value_fn=lambda d: cents((d.last_order.get("totals") or {}).get("total"))
        if d.last_order
        else None,
    ),
    NoochSensorDescription(
        key="last_order_location",
        icon="mdi:storefront",
        value_fn=lambda d: (d.last_order.get("channelName") or d.last_order.get("channel"))
        if d.last_order
        else None,
    ),
    NoochSensorDescription(
        key="orders",
        icon="mdi:receipt-text",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement="orders",
        value_fn=lambda d: len(d.orders),
        attrs_fn=lambda d: {"orders": [simplify_order(o) for o in d.orders[:10]]},
    ),
    NoochSensorDescription(
        key="spent_this_month",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement=CURRENCY,
        suggested_display_precision=2,
        value_fn=lambda d: _spent_since(d, _month_start()),
        attrs_fn=lambda d: _spent_attrs(d, _month_start()),
    ),
    NoochSensorDescription(
        key="spent_this_year",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement=CURRENCY,
        suggested_display_precision=2,
        value_fn=lambda d: _spent_since(d, _year_start()),
        attrs_fn=lambda d: _spent_attrs(d, _year_start()),
    ),
    NoochSensorDescription(
        key="order_status",
        icon="mdi:moped",
        value_fn=lambda d: d.active_orders[0].get("state") if d.active_orders else "none",
        attrs_fn=lambda d: {"orders": d.active_orders} if d.active_orders else None,
    ),
    NoochSensorDescription(
        key="points",
        icon="mdi:star-circle",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement="points",
        value_fn=lambda d: d.me.get("poinz"),
        attrs_fn=lambda d: {
            "points_per_card": d.me.get("poinzPerCard"),
            "redeemable": d.me.get("poinzAvailable"),
        },
    ),
    NoochSensorDescription(
        key="club_level",
        icon="mdi:crown",
        value_fn=lambda d: _tier_name(_club(d).get("tier")),
        attrs_fn=lambda d: {
            "lifetime_points": _club(d).get("lifeTimePoints"),
            "next_tier": _tier_name(_club(d).get("nextTier")),
            "next_tier_points": (_club(d).get("nextTier") or {}).get("start"),
        }
        if _club(d)
        else None,
    ),
    NoochSensorDescription(
        key="coupons",
        icon="mdi:ticket-percent",
        native_unit_of_measurement="coupons",
        value_fn=lambda d: len(d.coupons),
        attrs_fn=lambda d: {
            "coupons": [
                {
                    "title": c.get("title") or c.get("name") or c.get("code"),
                    "code": c.get("code"),
                    "valid": ", ".join(
                        r.get("description", "")
                        for r in c.get("rules") or []
                        if r.get("description", "").strip()
                    ),
                }
                for c in d.coupons
            ]
        },
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: NoochConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(NoochSensor(coordinator, desc) for desc in SENSORS)


class NoochSensor(NoochEntity, SensorEntity):
    entity_description: NoochSensorDescription

    def __init__(self, coordinator, description: NoochSensorDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        return self.entity_description.attrs_fn(self.coordinator.data)
