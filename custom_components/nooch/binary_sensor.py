"""Binary sensors for nooch."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import NoochConfigEntry
from .entity import NoochEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: NoochConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([NoochActiveOrder(entry.runtime_data)])


class NoochActiveOrder(NoochEntity, BinarySensorEntity):
    """On while an order is being prepared or delivered."""

    _attr_icon = "mdi:food-takeout-box"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "active_order")

    @property
    def is_on(self) -> bool:
        return bool(self.coordinator.data.active_orders)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        active = self.coordinator.data.active_orders
        if not active:
            return None
        return {"state": active[0].get("state"), "number": active[0].get("number")}
