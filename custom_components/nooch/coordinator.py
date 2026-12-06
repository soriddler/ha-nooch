"""Data update coordinator for nooch."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import NoochApi, NoochAuthError, NoochError
from .const import (
    ACTIVE_SCAN_INTERVAL,
    CONF_ORDER_LIMIT,
    DEFAULT_ORDER_LIMIT,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    EVENT_NEW_ORDER,
    LIVE_ORDER_STATES,
    ORDER_URL,
)

_LOGGER = logging.getLogger(__name__)


@dataclass
class NoochData:
    """Everything the entities need."""

    me: dict[str, Any] = field(default_factory=dict)
    orders: list[dict[str, Any]] = field(default_factory=list)
    live: list[dict[str, Any]] = field(default_factory=list)
    coupons: list[dict[str, Any]] = field(default_factory=list)
    order_limit: int = 0

    @property
    def last_order(self) -> dict[str, Any] | None:
        return self.orders[0] if self.orders else None

    @property
    def active_orders(self) -> list[dict[str, Any]]:
        return [o for o in self.live if o.get("state") in LIVE_ORDER_STATES]


def simplify_order(order: dict[str, Any]) -> dict[str, Any]:
    """Reduce an API order to the fields worth showing in attributes."""
    shipments = order.get("shipments") or []
    method = (shipments[0].get("method") or {}) if shipments else {}
    return {
        "number": order.get("number"),
        "date": order.get("checkoutCompletedAt"),
        "delivery_time": order.get("deliveryTime"),
        "location": order.get("channelName") or order.get("channel"),
        "type": method.get("name") or method.get("code"),
        "total": cents((order.get("totals") or {}).get("total")),
        "currency": order.get("currency", "CHF"),
        "items": [
            f"{i.get('quantity', 1)}x {(i.get('product') or {}).get('name', '?')}"
            for i in order.get("items") or []
        ],
        "url": ORDER_URL.format(token=order.get("tokenValue")),
    }


def cents(value: Any) -> float | None:
    return round(value / 100, 2) if isinstance(value, (int, float)) else None


def order_datetime(order: dict[str, Any]) -> datetime | None:
    value = order.get("checkoutCompletedAt")
    return dt_util.parse_datetime(value) if value else None


class NoochCoordinator(DataUpdateCoordinator[NoochData]):
    """Polls the nooch account."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, api: NoochApi) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=DEFAULT_SCAN_INTERVAL,
        )
        self.api = api
        self._seen_orders: set[str] | None = None

    async def _async_update_data(self) -> NoochData:
        limit = self.config_entry.options.get(CONF_ORDER_LIMIT, DEFAULT_ORDER_LIMIT)
        try:
            data = NoochData(
                me=await self.api.get_me(),
                orders=await self.api.get_orders(limit),
                order_limit=limit,
            )
            # Optional endpoints: failures here should not break the integration.
            try:
                data.live = await self.api.get_live_states()
            except NoochError as err:
                _LOGGER.debug("Live order state unavailable: %s", err)
            try:
                data.coupons = await self.api.get_coupons()
            except NoochError as err:
                _LOGGER.debug("Coupons unavailable: %s", err)
        except NoochAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except NoochError as err:
            raise UpdateFailed(str(err)) from err

        data.orders.sort(key=lambda o: o.get("checkoutCompletedAt") or "", reverse=True)
        self._fire_new_order_events(data.orders)

        # Poll faster while an order is on its way.
        self.update_interval = (
            ACTIVE_SCAN_INTERVAL if data.active_orders else DEFAULT_SCAN_INTERVAL
        )
        return data

    def _fire_new_order_events(self, orders: list[dict[str, Any]]) -> None:
        tokens = {o["tokenValue"] for o in orders if o.get("tokenValue")}
        if self._seen_orders is not None:
            for order in orders:
                if order.get("tokenValue") not in self._seen_orders | {None}:
                    self.hass.bus.async_fire(EVENT_NEW_ORDER, simplify_order(order))
        self._seen_orders = tokens if self._seen_orders is None else self._seen_orders | tokens
