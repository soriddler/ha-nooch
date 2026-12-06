"""Constants for the nooch integration."""

from datetime import timedelta

DOMAIN = "nooch"

API_BASE = "https://shopmanager.fwg-management.ch"
ORDER_URL = API_BASE + "/order-confirmation/{token}"
BRAND = "nooch"
LOCALE = "de_CH"

CONF_ORDER_LIMIT = "order_limit"
DEFAULT_ORDER_LIMIT = 50

DEFAULT_SCAN_INTERVAL = timedelta(minutes=30)
ACTIVE_SCAN_INTERVAL = timedelta(minutes=2)

# Delivery states that the website shows as a "live" order.
LIVE_ORDER_STATES = (
    "new",
    "pickup",
    "pickup_imminent",
    "in_transit",
    "in_transit_imminent",
)

EVENT_NEW_ORDER = "nooch_new_order"
