"""Config flow for nooch."""

from __future__ import annotations

from collections.abc import Mapping
import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import NoochApi, NoochAuthError, NoochError
from .const import CONF_ORDER_LIMIT, DEFAULT_ORDER_LIMIT, DOMAIN

_LOGGER = logging.getLogger(__name__)

USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_EMAIL): TextSelector(TextSelectorConfig(type=TextSelectorType.EMAIL)),
        vol.Required(CONF_PASSWORD): TextSelector(
            TextSelectorConfig(type=TextSelectorType.PASSWORD)
        ),
    }
)


class NoochConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for nooch."""

    VERSION = 1

    async def _validate(self, email: str, password: str) -> dict[str, Any]:
        """Log in and return the profile; raises on failure."""
        api = NoochApi(async_get_clientsession(self.hass), email, password)
        await api.login()
        return await api.get_me()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            email = user_input[CONF_EMAIL].strip().lower()
            await self.async_set_unique_id(email)
            self._abort_if_unique_id_configured()
            try:
                me = await self._validate(email, user_input[CONF_PASSWORD])
            except NoochAuthError:
                errors["base"] = "invalid_auth"
            except NoochError:
                errors["base"] = "cannot_connect"
            except Exception:
                _LOGGER.exception("Unexpected error")
                errors["base"] = "unknown"
            else:
                name = " ".join(filter(None, [me.get("firstName"), me.get("lastName")]))
                return self.async_create_entry(
                    title=f"nooch ({name or email})",
                    data={CONF_EMAIL: email, CONF_PASSWORD: user_input[CONF_PASSWORD]},
                )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(USER_SCHEMA, user_input),
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            try:
                await self._validate(entry.data[CONF_EMAIL], user_input[CONF_PASSWORD])
            except NoochAuthError:
                errors["base"] = "invalid_auth"
            except NoochError:
                errors["base"] = "cannot_connect"
            else:
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_PASSWORD: user_input[CONF_PASSWORD]}
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_PASSWORD): TextSelector(
                        TextSelectorConfig(type=TextSelectorType.PASSWORD)
                    )
                }
            ),
            description_placeholders={"email": entry.data[CONF_EMAIL]},
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return NoochOptionsFlow()


class NoochOptionsFlow(OptionsFlow):
    """Options: how many orders to load."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(
                data={CONF_ORDER_LIMIT: int(user_input[CONF_ORDER_LIMIT])}
            )
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_ORDER_LIMIT,
                        default=self.config_entry.options.get(
                            CONF_ORDER_LIMIT, DEFAULT_ORDER_LIMIT
                        ),
                    ): NumberSelector(
                        NumberSelectorConfig(min=1, max=500, mode=NumberSelectorMode.BOX)
                    )
                }
            ),
        )
