from homeassistant import config_entries
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.nooch.const import API_BASE, DOMAIN

NOW = dt_util.now()

ORDER = {
    "channel": "nooch_luzern",
    "channelName": "Luzern",
    "currency": "CHF",
    "checkoutCompletedAt": NOW.isoformat(),
    "deliveryTime": NOW.isoformat(),
    "items": [{"quantity": 2, "product": {"name": "Pad Thai"}}],
    "totals": {"total": 4250},
    "shipments": [{"method": {"code": "takeaway", "name": "Takeaway"}}],
    "tokenValue": "tok-1",
    "number": "000000042",
}
ME = {
    "firstName": "Test",
    "lastName": "User",
    "email": "a@b.ch",
    "poinz": 7,
    "poinzPerCard": 10,
    "poinzAvailable": False,
    "club": {"tier": {"tier": 1, "name": "Bronze", "start": 0, "end": 100},
             "nextTier": {"tier": 2, "name": "Silver", "start": 100}, "lifeTimePoints": 42},
}


def mock_api(aioclient_mock, live=None, orders=None):
    aioclient_mock.post(f"{API_BASE}/shop-api/login", json={"token": "jwt"})
    aioclient_mock.get(f"{API_BASE}/shop-api/me", json=ME)
    aioclient_mock.get(f"{API_BASE}/shop-api/orders", json=orders or [ORDER])
    aioclient_mock.get(f"{API_BASE}/shop-api/me/promotion-coupons",
                       json={"promotionCoupons": [{"code": "X1", "name": "Free drink", "rules": []}]})
    aioclient_mock.get(f"{API_BASE}/shop-api/delivery-state/state-by-user", json=live or [])


async def test_config_flow(hass: HomeAssistant, aioclient_mock):
    mock_api(aioclient_mock)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_EMAIL: "A@B.ch", CONF_PASSWORD: "pw"})
    assert result["type"] == "create_entry"
    assert result["title"] == "nooch (Test User)"
    assert result["data"][CONF_EMAIL] == "a@b.ch"


async def test_config_flow_bad_auth(hass: HomeAssistant, aioclient_mock):
    aioclient_mock.post(f"{API_BASE}/shop-api/login", status=401,
                        json={"code": 401, "message": "Fehlerhafte Zugangsdaten"})
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_EMAIL: "a@b.ch", CONF_PASSWORD: "bad"})
    assert result["errors"] == {"base": "invalid_auth"}


async def test_sensors(hass: HomeAssistant, aioclient_mock):
    mock_api(aioclient_mock, live=[{"state": "pickup", "number": "000000042", "tokenValue": "tok-1"}])
    entry = MockConfigEntry(domain=DOMAIN, unique_id="a@b.ch", title="nooch",
                            data={CONF_EMAIL: "a@b.ch", CONF_PASSWORD: "pw"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    states = {s.entity_id: s for s in hass.states.async_all()}
    assert states["sensor.nooch_last_order_total"].state == "42.5"
    assert states["sensor.nooch_last_order_location"].state == "Luzern"
    assert states["sensor.nooch_last_order"].attributes["items"] == ["2x Pad Thai"]
    assert states["sensor.nooch_spent_this_month"].state == "42.5"
    assert states["sensor.nooch_orders"].state == "1"
    assert states["sensor.nooch_points"].state == "7"
    assert states["sensor.nooch_club_level"].state == "Bronze"
    assert states["sensor.nooch_coupons"].state == "1"
    assert states["sensor.nooch_order_status"].state == "pickup"
    assert states["binary_sensor.nooch_active_order"].state == "on"


async def test_spending_skips_cancelled_and_flags_incomplete(hass: HomeAssistant, aioclient_mock):
    cancelled = {**ORDER, "tokenValue": "tok-2", "number": "000000043", "state": "cancelled"}
    refunded = {**ORDER, "tokenValue": "tok-3", "number": "000000044", "paymentState": "refunded"}
    mock_api(aioclient_mock, orders=[ORDER, cancelled, refunded])
    entry = MockConfigEntry(domain=DOMAIN, unique_id="a@b.ch", title="nooch",
                            data={CONF_EMAIL: "a@b.ch", CONF_PASSWORD: "pw"},
                            options={"order_limit": 3})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    month = hass.states.get("sensor.nooch_spent_this_month")
    assert month.state == "42.5"
    # Limit of 3 reached and the oldest loaded order is from this month.
    assert month.attributes["complete"] is False
