"""Config flow for TnG-Air."""

from __future__ import annotations

from collections.abc import Mapping
import logging
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import TngAirAuthError, TngAirClient, TngAirError
from .const import (
    CONF_PASSWORD,
    CONF_SCAN_INTERVAL,
    CONF_USERNAME,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)


def _credentials_schema(default_username: str = "") -> vol.Schema:
    """Return a credentials schema with optional pre-filled username."""
    return vol.Schema(
        {
            vol.Required(CONF_USERNAME, default=default_username): str,
            vol.Required(CONF_PASSWORD): str,
        }
    )


async def _async_validate_credentials(
    hass: HomeAssistant, username: str, password: str
) -> dict[str, str]:
    """Attempt login + snapshot read against tngsmart.cz and return any form errors."""
    client = TngAirClient(
        async_get_clientsession(hass),
        username,
        password,
    )
    try:
        await client.async_login()
        await client.async_get_snapshots()
    except TngAirAuthError:
        return {"base": "invalid_auth"}
    except TngAirError:
        return {"base": "cannot_connect"}
    return {}


class TngAirConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the TnG-Air config flow."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> "TngAirOptionsFlow":
        """Return the options flow handler."""
        return TngAirOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial step: collect and verify credentials."""
        errors: dict[str, str] = {}

        if user_input is not None:
            await self.async_set_unique_id(user_input[CONF_USERNAME].lower())
            self._abort_if_unique_id_configured()

            errors = await _async_validate_credentials(
                self.hass, user_input[CONF_USERNAME], user_input[CONF_PASSWORD]
            )
            if not errors:
                return self.async_create_entry(
                    title=user_input[CONF_USERNAME], data=user_input
                )

        return self.async_show_form(
            step_id="user", data_schema=_credentials_schema(), errors=errors
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Handle re-authentication when credentials are rejected."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask the user for updated credentials and reload the entry."""
        reauth_entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        default_username = str(reauth_entry.data.get(CONF_USERNAME, ""))

        if user_input is not None:
            username = user_input[CONF_USERNAME]
            password = user_input[CONF_PASSWORD]
            errors = await _async_validate_credentials(self.hass, username, password)
            if not errors:
                return self.async_update_reload_and_abort(
                    reauth_entry,
                    data_updates={
                        CONF_USERNAME: username,
                        CONF_PASSWORD: password,
                    },
                )
            default_username = username

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=_credentials_schema(default_username),
            description_placeholders={"username": default_username},
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Allow updating portal credentials from the integration menu."""
        reconfigure_entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        default_username = str(reconfigure_entry.data.get(CONF_USERNAME, ""))

        if user_input is not None:
            username = user_input[CONF_USERNAME]
            password = user_input[CONF_PASSWORD]
            errors = await _async_validate_credentials(self.hass, username, password)
            if not errors:
                return self.async_update_reload_and_abort(
                    reconfigure_entry,
                    title=username,
                    data_updates={
                        CONF_USERNAME: username,
                        CONF_PASSWORD: password,
                    },
                )
            default_username = username

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=_credentials_schema(default_username),
            errors=errors,
        )


class TngAirOptionsFlow(OptionsFlow):
    """Let the user tune the polling interval."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage the options."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)

        current = self.config_entry.options.get(
            CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL
        )
        schema = vol.Schema(
            {
                vol.Required(CONF_SCAN_INTERVAL, default=current): vol.All(
                    vol.Coerce(int),
                    vol.Range(min=MIN_SCAN_INTERVAL, max=MAX_SCAN_INTERVAL),
                )
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
