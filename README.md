# nooch for Home Assistant

A custom [Home Assistant](https://www.home-assistant.io/) integration for your [nooch.ch](https://www.nooch.ch/de/account#/area=orders) account. It shows your orders, spending, live delivery status, points and coupons.

## Installation

### HACS (custom repository)

1. Open HACS, then ⋮ → **Custom repositories**.
2. Add `https://github.com/soriddler/ha-nooch` as type **Integration**.
3. Install **nooch** and restart Home Assistant.

### Manually

Copy `custom_components/nooch` into your `config/custom_components` folder and restart Home Assistant.

## Setup

**Settings → Devices & services → Add integration → nooch**, then log in with your nooch.ch email and password.

Under **Configure**, you can set how many recent orders are loaded (50 by default). The spending sensors only count loaded orders: if their `complete` attribute is `false`, the limit was reached before the start of the month or year, so raise it.

## Entities

| Entity | Description |
| --- | --- |
| `sensor.*_last_order` | Time of the last order. Attributes: number, location, type (takeaway/delivery), items, total, link |
| `sensor.*_last_order_total` | Amount of the last order (CHF) |
| `sensor.*_last_order_location` | Restaurant of the last order |
| `sensor.*_orders` | Number of loaded orders. Attributes: the last 10 orders |
| `sensor.*_spent_this_month` | Total of orders this month (CHF), without cancelled or refunded orders |
| `sensor.*_spent_this_year` | Total of orders this year (CHF), without cancelled or refunded orders |
| `sensor.*_order_status` | Live status: `none`, `new`, `pickup`, `pickup_imminent`, `in_transit`, `in_transit_imminent` |
| `binary_sensor.*_active_order` | On while an order is being prepared or delivered |
| `sensor.*_points` | Loyalty points |
| `sensor.*_club_level` | Club level, with lifetime points and next level |
| `sensor.*_coupons` | Number of available coupons, with the list in the attributes |

The account is polled every 30 minutes. While an order is active, it is polled every 2 minutes.

## Event

The integration fires `nooch_new_order` when a new order appears. The event data holds the same fields as the `last_order` attributes.

```yaml
automation:
  - alias: "nooch order placed"
    trigger:
      - platform: event
        event_type: nooch_new_order
    action:
      - service: notify.mobile_app_phone
        data:
          message: "nooch order {{ trigger.event.data.number }}: {{ trigger.event.data.total }} CHF"

  - alias: "nooch is ready"
    trigger:
      - platform: state
        entity_id: sensor.nooch_order_status
        to: "pickup"
    action:
      - service: notify.mobile_app_phone
        data:
          message: "Your nooch order is ready for pickup 🍜"
```

## How it works

The integration uses the same API as the nooch.ch website (`shopmanager.fwg-management.ch/shop-api`): it logs in with `/login`, then reads `/me`, `/orders`, `/me/promotion-coupons` and `/delivery-state/state-by-user`. This API is not public, so it can change without notice.

## Disclaimer

This project is not affiliated with nooch or FWG.
