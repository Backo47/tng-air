"""Config and options flows for TnG-Air (Cloud, Hybrid Proxy, Local Offline)."""

from __future__ import annotations

from collections.abc import Mapping
import ipaddress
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
from homeassistant.data_entry_flow import section
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
)

from .api import TngAirAuthError, TngAirClient, TngAirError
from .const import (
    ADAPTIVE_AGGRESSIVENESS_OPTIONS,
    CONF_ADAPTIVE_AGGRESSIVENESS,
    CONF_ADAPTIVE_MAX_OFFSET,
    CONF_ADAPTIVE_MAX_WATER_TEMP,
    CONF_ADAPTIVE_MIN_WATER_TEMP,
    CONF_ADAPTIVE_OUTDOOR_HUMIDITY_ENTITY,
    CONF_ADAPTIVE_OUTDOOR_TEMP_ENTITY,
    CONF_ADAPTIVE_ROOM_TEMP_AGGREGATION,
    CONF_ADAPTIVE_ROOM_TEMP_ENTITIES,
    CONF_ADAPTIVE_ROOM_TEMP_ENTITY,
    CONF_ADAPTIVE_UPDATE_INTERVAL,
    CONF_ADAPTIVE_WEATHER_ENTITY,
    CONF_ANOMALY_NOTIFICATIONS,
    CONF_CLOUD_IP,
    CONF_CONNECTION_MODE,
    CONF_ENABLE_HTTPS_RELAY,
    CONF_ENERGY_BATTERY_CAPACITY_KWH,
    CONF_ENERGY_BATTERY_SOC_ENTITY,
    CONF_ENERGY_DEFER_ENABLED,
    CONF_ENERGY_DEFER_FALLBACK_HOUR,
    CONF_ENERGY_DEFER_START_HOUR,
    CONF_ENERGY_ECO_BOILER_TEMP,
    CONF_ENERGY_GRID_EXPORT_POSITIVE,
    CONF_ENERGY_GRID_POWER_ENTITY,
    CONF_ENERGY_HDO_ENTITY,
    CONF_ENERGY_HDO_VT_SCHEDULE,
    CONF_ENERGY_LEGIONELLA_ENABLED,
    CONF_ENERGY_LEGIONELLA_INTERVAL_DAYS,
    CONF_ENERGY_LEGIONELLA_TEMP,
    CONF_ENERGY_MIDDAY_BOILER_BOOST,
    CONF_ENERGY_MIDDAY_BOILER_ENABLED,
    CONF_ENERGY_MIDDAY_END_HOUR,
    CONF_ENERGY_MIDDAY_START_HOUR,
    CONF_ENERGY_MIN_BATTERY_SOC,
    CONF_ENERGY_NIGHT_DHW_ENABLED,
    CONF_ENERGY_NIGHT_DHW_END_HOUR,
    CONF_ENERGY_NIGHT_DHW_MODE,
    CONF_ENERGY_NIGHT_DHW_START_HOUR,
    CONF_ENERGY_PRE_VT_BOOST,
    CONF_ENERGY_PV_FORECAST_MIN_KWH,
    CONF_ENERGY_PV_FORECAST_TODAY_ENTITY,
    CONF_ENERGY_PV_FORECAST_TOMORROW_ENTITY,
    CONF_ENERGY_PV_POWER_ENTITY,
    CONF_ENERGY_PV_USE_PRODUCTION,
    CONF_ENERGY_SEASONAL_ENABLED,
    CONF_ENERGY_SOLAR_BOILER_TEMP,
    CONF_ENERGY_SOLAR_HEATING_BOOST,
    CONF_ENERGY_SUMMER_OFF_TEMP,
    CONF_ENERGY_SURPLUS_START_W,
    CONF_ENERGY_SURPLUS_STOP_W,
    CONF_ENERGY_VT_BATTERY_BYPASS_SOC,
    CONF_ENERGY_VT_BOILER_MIN_TEMP,
    CONF_ENERGY_VT_BOILER_OFF,
    CONF_ENERGY_VT_DEFER_BOILER,
    CONF_ENERGY_VT_HEATING_OFFSET,
    CONF_ENERGY_VT_HEATING_PAUSE,
    CONF_ENERGY_VT_PAUSE_MAX_ROOM_DROP,
    CONF_ENERGY_VT_PAUSE_MIN_OUTDOOR_TEMP,
    CONF_ENERGY_WINTER_ON_TEMP,
    CONF_LOCAL_HOST,
    CONF_LOCAL_PORT,
    CONF_PASSWORD,
    CONF_SCAN_INTERVAL,
    CONF_USERNAME,
    CONNECTION_MODES,
    DEFAULT_ADAPTIVE_AGGRESSIVENESS,
    DEFAULT_ADAPTIVE_MAX_OFFSET,
    DEFAULT_ADAPTIVE_MAX_WATER_TEMP,
    DEFAULT_ADAPTIVE_MIN_WATER_TEMP,
    DEFAULT_ADAPTIVE_ROOM_TEMP_AGGREGATION,
    DEFAULT_ADAPTIVE_UPDATE_INTERVAL,
    DEFAULT_ANOMALY_NOTIFICATIONS,
    DEFAULT_CLOUD_IP,
    DEFAULT_ENABLE_HTTPS_RELAY,
    DEFAULT_ENERGY_BATTERY_CAPACITY_KWH,
    DEFAULT_ENERGY_DEFER_ENABLED,
    DEFAULT_ENERGY_DEFER_FALLBACK_HOUR,
    DEFAULT_ENERGY_DEFER_START_HOUR,
    DEFAULT_ENERGY_ECO_BOILER_TEMP,
    DEFAULT_ENERGY_GRID_EXPORT_POSITIVE,
    DEFAULT_ENERGY_HDO_VT_SCHEDULE,
    DEFAULT_ENERGY_LEGIONELLA_ENABLED,
    DEFAULT_ENERGY_LEGIONELLA_INTERVAL_DAYS,
    DEFAULT_ENERGY_LEGIONELLA_TEMP,
    DEFAULT_ENERGY_MIDDAY_BOILER_BOOST,
    DEFAULT_ENERGY_MIDDAY_BOILER_ENABLED,
    DEFAULT_ENERGY_MIDDAY_END_HOUR,
    DEFAULT_ENERGY_MIDDAY_START_HOUR,
    DEFAULT_ENERGY_MIN_BATTERY_SOC,
    DEFAULT_ENERGY_NIGHT_DHW_ENABLED,
    DEFAULT_ENERGY_NIGHT_DHW_END_HOUR,
    DEFAULT_ENERGY_NIGHT_DHW_MODE,
    DEFAULT_ENERGY_NIGHT_DHW_START_HOUR,
    DEFAULT_ENERGY_PRE_VT_BOOST,
    DEFAULT_ENERGY_PV_FORECAST_MIN_KWH,
    DEFAULT_ENERGY_PV_USE_PRODUCTION,
    DEFAULT_ENERGY_SEASONAL_ENABLED,
    DEFAULT_ENERGY_SOLAR_BOILER_TEMP,
    DEFAULT_ENERGY_SOLAR_HEATING_BOOST,
    DEFAULT_ENERGY_SUMMER_OFF_TEMP,
    DEFAULT_ENERGY_SURPLUS_START_W,
    DEFAULT_ENERGY_SURPLUS_STOP_W,
    DEFAULT_ENERGY_VT_BATTERY_BYPASS_SOC,
    DEFAULT_ENERGY_VT_BOILER_MIN_TEMP,
    DEFAULT_ENERGY_VT_BOILER_OFF,
    DEFAULT_ENERGY_VT_DEFER_BOILER,
    DEFAULT_ENERGY_VT_HEATING_OFFSET,
    DEFAULT_ENERGY_VT_HEATING_PAUSE,
    DEFAULT_ENERGY_VT_PAUSE_MAX_ROOM_DROP,
    DEFAULT_ENERGY_VT_PAUSE_MIN_OUTDOOR_TEMP,
    DEFAULT_ENERGY_WINTER_ON_TEMP,
    ROOM_AGG_OPTIONS,
    DEFAULT_LOCAL_HOST,
    DEFAULT_LOCAL_PORT,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
    MODE_CLOUD,
    MODE_HYBRID,
    MODE_LOCAL_OFFLINE,
    MODE_LOCAL_READ_CLOUD_WRITE,
    NIGHT_DHW_MODE_AUTO,
    NIGHT_DHW_MODE_OFF,
    NIGHT_DHW_MODES,
)

from .energy import has_invalid_time_window, parse_time_windows

_LOGGER = logging.getLogger(__name__)


def _flatten_sections(user_input: dict[str, Any]) -> dict[str, Any]:
    """Flatten HA OptionsFlow section dicts into a flat options dict."""
    flat: dict[str, Any] = {}
    for key, value in user_input.items():
        if isinstance(value, dict):
            flat.update(value)
        else:
            flat[key] = value
    return flat


def _mode_selector() -> SelectSelector:
    return SelectSelector(
        SelectSelectorConfig(
            options=list(CONNECTION_MODES),
            mode=SelectSelectorMode.DROPDOWN,
            translation_key=CONF_CONNECTION_MODE,
        )
    )


def _credentials_schema(default_username: str = "") -> vol.Schema:
    """Return a credentials schema with optional pre-filled username."""
    return vol.Schema(
        {
            vol.Required(CONF_USERNAME, default=default_username): str,
            vol.Required(CONF_PASSWORD): str,
        }
    )


def _local_schema(
    mode: str,
    *,
    host: str = DEFAULT_LOCAL_HOST,
    port: int = DEFAULT_LOCAL_PORT,
    cloud_ip: str = DEFAULT_CLOUD_IP,
    https_relay: bool = DEFAULT_ENABLE_HTTPS_RELAY,
) -> vol.Schema:
    """Return configuration schema for local_offline / hybrid modes."""
    fields: dict[Any, Any] = {
        vol.Required(CONF_LOCAL_HOST, default=host): str,
        vol.Required(CONF_LOCAL_PORT, default=port): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=65535)
        ),
    }
    if mode == MODE_HYBRID:
        fields[vol.Required(CONF_CLOUD_IP, default=cloud_ip)] = str
    fields[vol.Required(CONF_ENABLE_HTTPS_RELAY, default=https_relay)] = bool
    return vol.Schema(fields)


def _local_read_cloud_write_schema(
    *,
    include_creds: bool,
    default_username: str = "",
    host: str = DEFAULT_LOCAL_HOST,
    port: int = DEFAULT_LOCAL_PORT,
    cloud_ip: str = DEFAULT_CLOUD_IP,
    https_relay: bool = True,
) -> vol.Schema:
    """Return schema for local_read_cloud_write mode."""
    fields: dict[Any, Any] = {}
    if include_creds:
        fields[vol.Required(CONF_USERNAME, default=default_username)] = str
        fields[vol.Required(CONF_PASSWORD)] = str
    fields[vol.Required(CONF_LOCAL_HOST, default=host)] = str
    fields[vol.Required(CONF_LOCAL_PORT, default=port)] = vol.All(
        vol.Coerce(int), vol.Range(min=1, max=65535)
    )
    fields[vol.Required(CONF_CLOUD_IP, default=cloud_ip)] = str
    fields[vol.Required(CONF_ENABLE_HTTPS_RELAY, default=https_relay)] = bool
    return vol.Schema(fields)


def _is_valid_ip_literal(value: str) -> bool:
    """Return True only for literal IPv4/IPv6 addresses (reject hostnames)."""
    try:
        ipaddress.ip_address(value.strip())
        return True
    except ValueError:
        return False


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

    def __init__(self) -> None:
        """Initialise step state."""
        self._selected_mode: str = MODE_CLOUD

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> "TngAirOptionsFlow":
        """Return the options flow handler."""
        return TngAirOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 1: choose connection mode."""
        if user_input is not None:
            self._selected_mode = str(user_input[CONF_CONNECTION_MODE])
            if self._selected_mode == MODE_CLOUD:
                return await self.async_step_cloud()
            if self._selected_mode == MODE_LOCAL_READ_CLOUD_WRITE:
                return await self.async_step_local_read_cloud_write()
            return await self.async_step_local()

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_CONNECTION_MODE, default=MODE_CLOUD
                ): _mode_selector()
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema)

    async def async_step_local_read_cloud_write(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Setup local_read_cloud_write: cloud credentials + local HTTP server."""
        errors: dict[str, str] = {}
        default_username = ""
        host = DEFAULT_LOCAL_HOST
        port = DEFAULT_LOCAL_PORT
        cloud_ip = DEFAULT_CLOUD_IP
        https_relay = True

        if user_input is not None:
            username = str(user_input[CONF_USERNAME]).strip()
            password = str(user_input[CONF_PASSWORD])
            default_username = username
            host = str(user_input[CONF_LOCAL_HOST]).strip() or DEFAULT_LOCAL_HOST
            port = int(user_input[CONF_LOCAL_PORT])
            cloud_ip = str(user_input[CONF_CLOUD_IP]).strip()
            https_relay = bool(user_input.get(CONF_ENABLE_HTTPS_RELAY, True))

            if not _is_valid_ip_literal(cloud_ip):
                errors[CONF_CLOUD_IP] = "invalid_ip"
            else:
                errors = await _async_validate_credentials(
                    self.hass, username, password
                )
            if not errors:
                await self.async_set_unique_id(username.lower())
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=username,
                    data={
                        CONF_CONNECTION_MODE: MODE_LOCAL_READ_CLOUD_WRITE,
                        CONF_USERNAME: username,
                        CONF_PASSWORD: password,
                        CONF_LOCAL_HOST: host,
                        CONF_LOCAL_PORT: port,
                        CONF_CLOUD_IP: cloud_ip,
                        CONF_ENABLE_HTTPS_RELAY: https_relay,
                    },
                )

        return self.async_show_form(
            step_id="local_read_cloud_write",
            data_schema=_local_read_cloud_write_schema(
                include_creds=True,
                default_username=default_username,
                host=host,
                port=port,
                cloud_ip=cloud_ip,
                https_relay=https_relay,
            ),
            errors=errors,
        )

    async def async_step_cloud(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Cloud mode setup: collect and verify tngsmart.cz credentials."""
        errors: dict[str, str] = {}

        if user_input is not None:
            await self.async_set_unique_id(user_input[CONF_USERNAME].lower())
            self._abort_if_unique_id_configured()

            errors = await _async_validate_credentials(
                self.hass, user_input[CONF_USERNAME], user_input[CONF_PASSWORD]
            )
            if not errors:
                return self.async_create_entry(
                    title=user_input[CONF_USERNAME],
                    data={
                        CONF_CONNECTION_MODE: MODE_CLOUD,
                        CONF_USERNAME: user_input[CONF_USERNAME],
                        CONF_PASSWORD: user_input[CONF_PASSWORD],
                    },
                )

        return self.async_show_form(
            step_id="cloud", data_schema=_credentials_schema(), errors=errors
        )

    async def async_step_local(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Local/Hybrid setup: configure local HTTP listener without cloud credentials."""
        errors: dict[str, str] = {}

        if user_input is not None:
            host = str(user_input[CONF_LOCAL_HOST]).strip() or DEFAULT_LOCAL_HOST
            port = int(user_input[CONF_LOCAL_PORT])
            cloud_ip = str(user_input.get(CONF_CLOUD_IP, DEFAULT_CLOUD_IP)).strip()
            https_relay = bool(user_input.get(CONF_ENABLE_HTTPS_RELAY, False))

            if self._selected_mode == MODE_HYBRID and not _is_valid_ip_literal(
                cloud_ip
            ):
                errors[CONF_CLOUD_IP] = "invalid_ip"
            else:
                await self.async_set_unique_id(f"local_{host}_{port}")
                self._abort_if_unique_id_configured()
                data: dict[str, Any] = {
                    CONF_CONNECTION_MODE: self._selected_mode,
                    CONF_LOCAL_HOST: host,
                    CONF_LOCAL_PORT: port,
                    CONF_ENABLE_HTTPS_RELAY: https_relay,
                }
                if self._selected_mode == MODE_HYBRID:
                    data[CONF_CLOUD_IP] = cloud_ip
                title = f"TnG-Air ({self._selected_mode})"
                return self.async_create_entry(title=title, data=data)

        return self.async_show_form(
            step_id="local",
            data_schema=_local_schema(self._selected_mode),
            errors=errors,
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
    """Switch connection mode or tune mode-specific options at any time."""

    def __init__(self) -> None:
        """Initialise options flow state."""
        self._selected_mode: str | None = None

    def _cur(self, key: str, default: Any) -> Any:
        if key in self.config_entry.options:
            return self.config_entry.options[key]
        return self.config_entry.data.get(key, default)

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Options menu: connection, adaptive equitherm, or PV/HDO optimization."""
        return self.async_show_menu(
            step_id="init",
            menu_options=["connection", "adaptive", "energy"],
        )

    async def async_step_connection(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pick connection mode."""
        current_mode = str(self._cur(CONF_CONNECTION_MODE, MODE_CLOUD))
        if user_input is not None:
            self._selected_mode = str(user_input[CONF_CONNECTION_MODE])
            if self._selected_mode == MODE_CLOUD:
                return await self.async_step_cloud()
            if self._selected_mode == MODE_LOCAL_READ_CLOUD_WRITE:
                return await self.async_step_local_read_cloud_write()
            return await self.async_step_local()

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_CONNECTION_MODE, default=current_mode
                ): _mode_selector()
            }
        )
        return self.async_show_form(step_id="connection", data_schema=schema)

    async def async_step_adaptive(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Configure sensors and safety limits for adaptive equitherm control."""
        errors: dict[str, str] = {}
        if user_input is not None:
            data = _flatten_sections(user_input)
            min_w = int(data[CONF_ADAPTIVE_MIN_WATER_TEMP])
            max_w = int(data[CONF_ADAPTIVE_MAX_WATER_TEMP])
            if min_w >= max_w:
                errors["base"] = "min_ge_max"
            else:
                raw_room_list = data.get(CONF_ADAPTIVE_ROOM_TEMP_ENTITIES) or []
                room_entities = [
                    str(x).strip() for x in raw_room_list if x and str(x).strip()
                ]
                new_options = {
                    **self.config_entry.options,
                    CONF_ADAPTIVE_OUTDOOR_TEMP_ENTITY: data.get(
                        CONF_ADAPTIVE_OUTDOOR_TEMP_ENTITY
                    )
                    or None,
                    CONF_ADAPTIVE_OUTDOOR_HUMIDITY_ENTITY: data.get(
                        CONF_ADAPTIVE_OUTDOOR_HUMIDITY_ENTITY
                    )
                    or None,
                    CONF_ADAPTIVE_WEATHER_ENTITY: data.get(
                        CONF_ADAPTIVE_WEATHER_ENTITY
                    )
                    or None,
                    CONF_ADAPTIVE_ROOM_TEMP_ENTITIES: room_entities,
                    CONF_ADAPTIVE_ROOM_TEMP_ENTITY: (
                        room_entities[0] if len(room_entities) == 1 else None
                    ),
                    CONF_ADAPTIVE_ROOM_TEMP_AGGREGATION: str(
                        data.get(
                            CONF_ADAPTIVE_ROOM_TEMP_AGGREGATION,
                            DEFAULT_ADAPTIVE_ROOM_TEMP_AGGREGATION,
                        )
                    ),
                    CONF_ADAPTIVE_AGGRESSIVENESS: str(
                        data[CONF_ADAPTIVE_AGGRESSIVENESS]
                    ),
                    CONF_ADAPTIVE_MIN_WATER_TEMP: min_w,
                    CONF_ADAPTIVE_MAX_WATER_TEMP: max_w,
                    CONF_ADAPTIVE_MAX_OFFSET: int(
                        data[CONF_ADAPTIVE_MAX_OFFSET]
                    ),
                    CONF_ADAPTIVE_UPDATE_INTERVAL: int(
                        data[CONF_ADAPTIVE_UPDATE_INTERVAL]
                    ),
                    CONF_ANOMALY_NOTIFICATIONS: bool(
                        data.get(
                            CONF_ANOMALY_NOTIFICATIONS,
                            DEFAULT_ANOMALY_NOTIFICATIONS,
                        )
                    ),
                }
                return self.async_create_entry(data=new_options)

        def _opt_entity(key: str) -> vol.Optional:
            cur = self._cur(key, None)
            if cur:
                return vol.Optional(key, description={"suggested_value": cur})
            return vol.Optional(key)

        cur_rooms_raw = self._cur(CONF_ADAPTIVE_ROOM_TEMP_ENTITIES, None)
        cur_single_room = self._cur(CONF_ADAPTIVE_ROOM_TEMP_ENTITY, None)
        if isinstance(cur_rooms_raw, list) and cur_rooms_raw:
            cur_rooms_default: list[str] = [str(x) for x in cur_rooms_raw if x]
        elif cur_single_room:
            cur_rooms_default = [str(cur_single_room)]
        else:
            cur_rooms_default = []

        schema = vol.Schema(
            {
                vol.Required("sensors"): section(
                    vol.Schema(
                        {
                            _opt_entity(
                                CONF_ADAPTIVE_OUTDOOR_TEMP_ENTITY
                            ): EntitySelector(
                                EntitySelectorConfig(
                                    domain="sensor", device_class="temperature"
                                )
                            ),
                            _opt_entity(
                                CONF_ADAPTIVE_OUTDOOR_HUMIDITY_ENTITY
                            ): EntitySelector(
                                EntitySelectorConfig(
                                    domain="sensor", device_class="humidity"
                                )
                            ),
                            _opt_entity(
                                CONF_ADAPTIVE_WEATHER_ENTITY
                            ): EntitySelector(
                                EntitySelectorConfig(domain="weather")
                            ),
                            vol.Optional(
                                CONF_ADAPTIVE_ROOM_TEMP_ENTITIES,
                                description={"suggested_value": cur_rooms_default}
                                if cur_rooms_default
                                else None,
                            ): EntitySelector(
                                EntitySelectorConfig(
                                    domain="sensor",
                                    device_class="temperature",
                                    multiple=True,
                                )
                            ),
                            vol.Required(
                                CONF_ADAPTIVE_ROOM_TEMP_AGGREGATION,
                                default=str(
                                    self._cur(
                                        CONF_ADAPTIVE_ROOM_TEMP_AGGREGATION,
                                        DEFAULT_ADAPTIVE_ROOM_TEMP_AGGREGATION,
                                    )
                                ),
                            ): SelectSelector(
                                SelectSelectorConfig(
                                    options=list(ROOM_AGG_OPTIONS),
                                    mode=SelectSelectorMode.DROPDOWN,
                                    translation_key=CONF_ADAPTIVE_ROOM_TEMP_AGGREGATION,
                                )
                            ),
                        }
                    ),
                    {"collapsed": False},
                ),
                vol.Required("limits"): section(
                    vol.Schema(
                        {
                            vol.Required(
                                CONF_ADAPTIVE_AGGRESSIVENESS,
                                default=str(
                                    self._cur(
                                        CONF_ADAPTIVE_AGGRESSIVENESS,
                                        DEFAULT_ADAPTIVE_AGGRESSIVENESS,
                                    )
                                ),
                            ): SelectSelector(
                                SelectSelectorConfig(
                                    options=list(ADAPTIVE_AGGRESSIVENESS_OPTIONS),
                                    mode=SelectSelectorMode.DROPDOWN,
                                    translation_key=CONF_ADAPTIVE_AGGRESSIVENESS,
                                )
                            ),
                            vol.Required(
                                CONF_ADAPTIVE_MIN_WATER_TEMP,
                                default=int(
                                    self._cur(
                                        CONF_ADAPTIVE_MIN_WATER_TEMP,
                                        DEFAULT_ADAPTIVE_MIN_WATER_TEMP,
                                    )
                                ),
                            ): NumberSelector(
                                NumberSelectorConfig(
                                    min=15,
                                    max=40,
                                    step=1,
                                    unit_of_measurement="°C",
                                    mode=NumberSelectorMode.BOX,
                                )
                            ),
                            vol.Required(
                                CONF_ADAPTIVE_MAX_WATER_TEMP,
                                default=int(
                                    self._cur(
                                        CONF_ADAPTIVE_MAX_WATER_TEMP,
                                        DEFAULT_ADAPTIVE_MAX_WATER_TEMP,
                                    )
                                ),
                            ): NumberSelector(
                                NumberSelectorConfig(
                                    min=30,
                                    max=55,
                                    step=1,
                                    unit_of_measurement="°C",
                                    mode=NumberSelectorMode.BOX,
                                )
                            ),
                            vol.Required(
                                CONF_ADAPTIVE_MAX_OFFSET,
                                default=int(
                                    self._cur(
                                        CONF_ADAPTIVE_MAX_OFFSET,
                                        DEFAULT_ADAPTIVE_MAX_OFFSET,
                                    )
                                ),
                            ): NumberSelector(
                                NumberSelectorConfig(
                                    min=2,
                                    max=10,
                                    step=1,
                                    unit_of_measurement="°C",
                                    mode=NumberSelectorMode.SLIDER,
                                )
                            ),
                            vol.Required(
                                CONF_ADAPTIVE_UPDATE_INTERVAL,
                                default=int(
                                    self._cur(
                                        CONF_ADAPTIVE_UPDATE_INTERVAL,
                                        DEFAULT_ADAPTIVE_UPDATE_INTERVAL,
                                    )
                                ),
                            ): NumberSelector(
                                NumberSelectorConfig(
                                    min=10,
                                    max=60,
                                    step=5,
                                    unit_of_measurement="min",
                                    mode=NumberSelectorMode.SLIDER,
                                )
                            ),
                            vol.Required(
                                CONF_ANOMALY_NOTIFICATIONS,
                                default=bool(
                                    self._cur(
                                        CONF_ANOMALY_NOTIFICATIONS,
                                        DEFAULT_ANOMALY_NOTIFICATIONS,
                                    )
                                ),
                            ): bool,
                        }
                    ),
                    {"collapsed": True},
                ),
            }
        )
        return self.async_show_form(
            step_id="adaptive", data_schema=schema, errors=errors
        )

    async def async_step_energy(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Configure PV (FVE) surplus, sunny-day deferral, and HDO tariff options."""
        errors: dict[str, str] = {}
        if user_input is not None:
            data = _flatten_sections(user_input)
            vt_sched = str(data.get(CONF_ENERGY_HDO_VT_SCHEDULE) or "").strip()
            eco_t = int(data[CONF_ENERGY_ECO_BOILER_TEMP])
            solar_t = int(data[CONF_ENERGY_SOLAR_BOILER_TEMP])
            midday_enabled = bool(
                data.get(
                    CONF_ENERGY_MIDDAY_BOILER_ENABLED,
                    DEFAULT_ENERGY_MIDDAY_BOILER_ENABLED,
                )
            )
            midday_start = int(data[CONF_ENERGY_MIDDAY_START_HOUR])
            midday_end = int(data[CONF_ENERGY_MIDDAY_END_HOUR])
            if vt_sched and (
                has_invalid_time_window(vt_sched) or not parse_time_windows(vt_sched)
            ):
                errors["base"] = "invalid_time_windows"
            elif int(data[CONF_ENERGY_SURPLUS_STOP_W]) >= int(
                data[CONF_ENERGY_SURPLUS_START_W]
            ):
                errors["base"] = "min_ge_max"
            elif eco_t >= solar_t:
                errors["base"] = "min_ge_max"
            elif midday_enabled and midday_start >= midday_end:
                errors["base"] = "min_ge_max"
            elif bool(
                data.get(CONF_ENERGY_SEASONAL_ENABLED, DEFAULT_ENERGY_SEASONAL_ENABLED)
            ) and float(data[CONF_ENERGY_WINTER_ON_TEMP]) >= float(
                data[CONF_ENERGY_SUMMER_OFF_TEMP]
            ):
                errors["base"] = "min_ge_max"
            else:
                new_options = {
                    **self.config_entry.options,
                    CONF_ENERGY_PV_POWER_ENTITY: data.get(
                        CONF_ENERGY_PV_POWER_ENTITY
                    )
                    or None,
                    CONF_ENERGY_PV_FORECAST_TODAY_ENTITY: data.get(
                        CONF_ENERGY_PV_FORECAST_TODAY_ENTITY
                    )
                    or None,
                    CONF_ENERGY_PV_FORECAST_TOMORROW_ENTITY: data.get(
                        CONF_ENERGY_PV_FORECAST_TOMORROW_ENTITY
                    )
                    or None,
                    CONF_ENERGY_PV_FORECAST_MIN_KWH: float(
                        data[CONF_ENERGY_PV_FORECAST_MIN_KWH]
                    ),
                    CONF_ENERGY_BATTERY_CAPACITY_KWH: float(
                        data[CONF_ENERGY_BATTERY_CAPACITY_KWH]
                    ),
                    CONF_ENERGY_LEGIONELLA_ENABLED: bool(
                        data.get(
                            CONF_ENERGY_LEGIONELLA_ENABLED,
                            DEFAULT_ENERGY_LEGIONELLA_ENABLED,
                        )
                    ),
                    CONF_ENERGY_LEGIONELLA_INTERVAL_DAYS: int(
                        data[CONF_ENERGY_LEGIONELLA_INTERVAL_DAYS]
                    ),
                    CONF_ENERGY_LEGIONELLA_TEMP: int(
                        data[CONF_ENERGY_LEGIONELLA_TEMP]
                    ),
                    CONF_ENERGY_SEASONAL_ENABLED: bool(
                        data.get(
                            CONF_ENERGY_SEASONAL_ENABLED,
                            DEFAULT_ENERGY_SEASONAL_ENABLED,
                        )
                    ),
                    CONF_ENERGY_SUMMER_OFF_TEMP: float(
                        data[CONF_ENERGY_SUMMER_OFF_TEMP]
                    ),
                    CONF_ENERGY_WINTER_ON_TEMP: float(
                        data[CONF_ENERGY_WINTER_ON_TEMP]
                    ),
                    CONF_ENERGY_PV_USE_PRODUCTION: bool(
                        data.get(
                            CONF_ENERGY_PV_USE_PRODUCTION,
                            DEFAULT_ENERGY_PV_USE_PRODUCTION,
                        )
                    ),
                    CONF_ENERGY_GRID_POWER_ENTITY: data.get(
                        CONF_ENERGY_GRID_POWER_ENTITY
                    )
                    or None,
                    CONF_ENERGY_GRID_EXPORT_POSITIVE: bool(
                        data.get(
                            CONF_ENERGY_GRID_EXPORT_POSITIVE,
                            DEFAULT_ENERGY_GRID_EXPORT_POSITIVE,
                        )
                    ),
                    CONF_ENERGY_BATTERY_SOC_ENTITY: data.get(
                        CONF_ENERGY_BATTERY_SOC_ENTITY
                    )
                    or None,
                    CONF_ENERGY_SURPLUS_START_W: int(
                        data[CONF_ENERGY_SURPLUS_START_W]
                    ),
                    CONF_ENERGY_SURPLUS_STOP_W: int(
                        data[CONF_ENERGY_SURPLUS_STOP_W]
                    ),
                    CONF_ENERGY_MIN_BATTERY_SOC: int(
                        data[CONF_ENERGY_MIN_BATTERY_SOC]
                    ),
                    CONF_ENERGY_SOLAR_BOILER_TEMP: solar_t,
                    CONF_ENERGY_SOLAR_HEATING_BOOST: float(
                        data[CONF_ENERGY_SOLAR_HEATING_BOOST]
                    ),
                    CONF_ENERGY_DEFER_ENABLED: bool(
                        data.get(
                            CONF_ENERGY_DEFER_ENABLED, DEFAULT_ENERGY_DEFER_ENABLED
                        )
                    ),
                    CONF_ENERGY_DEFER_START_HOUR: int(
                        data[CONF_ENERGY_DEFER_START_HOUR]
                    ),
                    CONF_ENERGY_DEFER_FALLBACK_HOUR: int(
                        data[CONF_ENERGY_DEFER_FALLBACK_HOUR]
                    ),
                    CONF_ENERGY_ECO_BOILER_TEMP: eco_t,
                    CONF_ENERGY_NIGHT_DHW_MODE: str(
                        data.get(
                            CONF_ENERGY_NIGHT_DHW_MODE,
                            DEFAULT_ENERGY_NIGHT_DHW_MODE,
                        )
                    ),
                    CONF_ENERGY_NIGHT_DHW_ENABLED: (
                        str(
                            data.get(
                                CONF_ENERGY_NIGHT_DHW_MODE,
                                DEFAULT_ENERGY_NIGHT_DHW_MODE,
                            )
                        )
                        != NIGHT_DHW_MODE_OFF
                    ),
                    CONF_ENERGY_NIGHT_DHW_START_HOUR: int(
                        data[CONF_ENERGY_NIGHT_DHW_START_HOUR]
                    ),
                    CONF_ENERGY_NIGHT_DHW_END_HOUR: int(
                        data[CONF_ENERGY_NIGHT_DHW_END_HOUR]
                    ),
                    CONF_ENERGY_MIDDAY_BOILER_ENABLED: midday_enabled,
                    CONF_ENERGY_MIDDAY_START_HOUR: midday_start,
                    CONF_ENERGY_MIDDAY_END_HOUR: midday_end,
                    CONF_ENERGY_MIDDAY_BOILER_BOOST: int(
                        data[CONF_ENERGY_MIDDAY_BOILER_BOOST]
                    ),
                    CONF_ENERGY_HDO_ENTITY: data.get(CONF_ENERGY_HDO_ENTITY)
                    or None,
                    CONF_ENERGY_HDO_VT_SCHEDULE: vt_sched,
                    CONF_ENERGY_VT_HEATING_OFFSET: float(
                        data[CONF_ENERGY_VT_HEATING_OFFSET]
                    ),
                    CONF_ENERGY_PRE_VT_BOOST: float(
                        data[CONF_ENERGY_PRE_VT_BOOST]
                    ),
                    CONF_ENERGY_VT_DEFER_BOILER: bool(
                        data.get(
                            CONF_ENERGY_VT_DEFER_BOILER, DEFAULT_ENERGY_VT_DEFER_BOILER
                        )
                    ),
                    CONF_ENERGY_VT_BOILER_OFF: bool(
                        data.get(
                            CONF_ENERGY_VT_BOILER_OFF, DEFAULT_ENERGY_VT_BOILER_OFF
                        )
                    ),
                    CONF_ENERGY_VT_BOILER_MIN_TEMP: float(
                        data[CONF_ENERGY_VT_BOILER_MIN_TEMP]
                    ),
                    CONF_ENERGY_VT_HEATING_PAUSE: bool(
                        data.get(
                            CONF_ENERGY_VT_HEATING_PAUSE, DEFAULT_ENERGY_VT_HEATING_PAUSE
                        )
                    ),
                    CONF_ENERGY_VT_PAUSE_MIN_OUTDOOR_TEMP: float(
                        data[CONF_ENERGY_VT_PAUSE_MIN_OUTDOOR_TEMP]
                    ),
                    CONF_ENERGY_VT_PAUSE_MAX_ROOM_DROP: float(
                        data[CONF_ENERGY_VT_PAUSE_MAX_ROOM_DROP]
                    ),
                    CONF_ENERGY_VT_BATTERY_BYPASS_SOC: int(
                        data[CONF_ENERGY_VT_BATTERY_BYPASS_SOC]
                    ),
                }
                return self.async_create_entry(data=new_options)

        def _opt_entity(key: str) -> vol.Optional:
            cur = self._cur(key, None)
            if cur:
                return vol.Optional(key, description={"suggested_value": cur})
            return vol.Optional(key)

        schema = vol.Schema(
            {
                vol.Required("pv_sensors"): section(
                    vol.Schema(
                        {
                            _opt_entity(
                                CONF_ENERGY_GRID_POWER_ENTITY
                            ): EntitySelector(
                                EntitySelectorConfig(
                                    domain="sensor", device_class="power"
                                )
                            ),
                            vol.Required(
                                CONF_ENERGY_GRID_EXPORT_POSITIVE,
                                default=bool(
                                    self._cur(
                                        CONF_ENERGY_GRID_EXPORT_POSITIVE,
                                        DEFAULT_ENERGY_GRID_EXPORT_POSITIVE,
                                    )
                                ),
                            ): bool,
                            _opt_entity(
                                CONF_ENERGY_PV_POWER_ENTITY
                            ): EntitySelector(
                                EntitySelectorConfig(
                                    domain="sensor", device_class="power"
                                )
                            ),
                            vol.Required(
                                CONF_ENERGY_PV_USE_PRODUCTION,
                                default=bool(
                                    self._cur(
                                        CONF_ENERGY_PV_USE_PRODUCTION,
                                        DEFAULT_ENERGY_PV_USE_PRODUCTION,
                                    )
                                ),
                            ): bool,
                            _opt_entity(
                                CONF_ENERGY_BATTERY_SOC_ENTITY
                            ): EntitySelector(
                                EntitySelectorConfig(
                                    domain="sensor", device_class="battery"
                                )
                            ),
                            vol.Required(
                                CONF_ENERGY_SURPLUS_START_W,
                                default=int(
                                    self._cur(
                                        CONF_ENERGY_SURPLUS_START_W,
                                        DEFAULT_ENERGY_SURPLUS_START_W,
                                    )
                                ),
                            ): NumberSelector(
                                NumberSelectorConfig(
                                    min=300,
                                    max=10000,
                                    step=100,
                                    unit_of_measurement="W",
                                    mode=NumberSelectorMode.BOX,
                                )
                            ),
                            vol.Required(
                                CONF_ENERGY_SURPLUS_STOP_W,
                                default=int(
                                    self._cur(
                                        CONF_ENERGY_SURPLUS_STOP_W,
                                        DEFAULT_ENERGY_SURPLUS_STOP_W,
                                    )
                                ),
                            ): NumberSelector(
                                NumberSelectorConfig(
                                    min=0,
                                    max=5000,
                                    step=50,
                                    unit_of_measurement="W",
                                    mode=NumberSelectorMode.BOX,
                                )
                            ),
                            vol.Required(
                                CONF_ENERGY_MIN_BATTERY_SOC,
                                default=int(
                                    self._cur(
                                        CONF_ENERGY_MIN_BATTERY_SOC,
                                        DEFAULT_ENERGY_MIN_BATTERY_SOC,
                                    )
                                ),
                            ): NumberSelector(
                                NumberSelectorConfig(
                                    min=10,
                                    max=100,
                                    step=5,
                                    unit_of_measurement="%",
                                    mode=NumberSelectorMode.SLIDER,
                                )
                            ),
                            vol.Required(
                                CONF_ENERGY_SOLAR_BOILER_TEMP,
                                default=int(
                                    self._cur(
                                        CONF_ENERGY_SOLAR_BOILER_TEMP,
                                        DEFAULT_ENERGY_SOLAR_BOILER_TEMP,
                                    )
                                ),
                            ): NumberSelector(
                                NumberSelectorConfig(
                                    min=48,
                                    max=60,
                                    step=1,
                                    unit_of_measurement="°C",
                                    mode=NumberSelectorMode.BOX,
                                )
                            ),
                            vol.Required(
                                CONF_ENERGY_SOLAR_HEATING_BOOST,
                                default=float(
                                    self._cur(
                                        CONF_ENERGY_SOLAR_HEATING_BOOST,
                                        DEFAULT_ENERGY_SOLAR_HEATING_BOOST,
                                    )
                                ),
                            ): NumberSelector(
                                NumberSelectorConfig(
                                    min=0,
                                    max=5,
                                    step=0.5,
                                    unit_of_measurement="°C",
                                    mode=NumberSelectorMode.SLIDER,
                                )
                            ),
                        }
                    ),
                    {"collapsed": True},
                ),
                vol.Required("dhw_solar_defer"): section(
                    vol.Schema(
                        {
                            vol.Required(
                                CONF_ENERGY_DEFER_ENABLED,
                                default=bool(
                                    self._cur(
                                        CONF_ENERGY_DEFER_ENABLED,
                                        DEFAULT_ENERGY_DEFER_ENABLED,
                                    )
                                ),
                            ): bool,
                            _opt_entity(
                                CONF_ENERGY_PV_FORECAST_TODAY_ENTITY
                            ): EntitySelector(
                                EntitySelectorConfig(
                                    domain="sensor", device_class="energy"
                                )
                            ),
                            _opt_entity(
                                CONF_ENERGY_PV_FORECAST_TOMORROW_ENTITY
                            ): EntitySelector(
                                EntitySelectorConfig(
                                    domain="sensor", device_class="energy"
                                )
                            ),
                            vol.Required(
                                CONF_ENERGY_PV_FORECAST_MIN_KWH,
                                default=float(
                                    self._cur(
                                        CONF_ENERGY_PV_FORECAST_MIN_KWH,
                                        DEFAULT_ENERGY_PV_FORECAST_MIN_KWH,
                                    )
                                ),
                            ): NumberSelector(
                                NumberSelectorConfig(
                                    min=1,
                                    max=50,
                                    step=0.5,
                                    unit_of_measurement="kWh",
                                    mode=NumberSelectorMode.BOX,
                                )
                            ),
                            vol.Required(
                                CONF_ENERGY_BATTERY_CAPACITY_KWH,
                                default=float(
                                    self._cur(
                                        CONF_ENERGY_BATTERY_CAPACITY_KWH,
                                        DEFAULT_ENERGY_BATTERY_CAPACITY_KWH,
                                    )
                                ),
                            ): NumberSelector(
                                NumberSelectorConfig(
                                    min=0,
                                    max=50,
                                    step=0.5,
                                    unit_of_measurement="kWh",
                                    mode=NumberSelectorMode.BOX,
                                )
                            ),
                            vol.Required(
                                CONF_ENERGY_DEFER_START_HOUR,
                                default=int(
                                    self._cur(
                                        CONF_ENERGY_DEFER_START_HOUR,
                                        DEFAULT_ENERGY_DEFER_START_HOUR,
                                    )
                                ),
                            ): NumberSelector(
                                NumberSelectorConfig(
                                    min=18,
                                    max=23,
                                    step=1,
                                    unit_of_measurement="h",
                                    mode=NumberSelectorMode.BOX,
                                )
                            ),
                            vol.Required(
                                CONF_ENERGY_DEFER_FALLBACK_HOUR,
                                default=int(
                                    self._cur(
                                        CONF_ENERGY_DEFER_FALLBACK_HOUR,
                                        DEFAULT_ENERGY_DEFER_FALLBACK_HOUR,
                                    )
                                ),
                            ): NumberSelector(
                                NumberSelectorConfig(
                                    min=8,
                                    max=15,
                                    step=1,
                                    unit_of_measurement="h",
                                    mode=NumberSelectorMode.BOX,
                                )
                            ),
                            vol.Required(
                                CONF_ENERGY_ECO_BOILER_TEMP,
                                default=int(
                                    self._cur(
                                        CONF_ENERGY_ECO_BOILER_TEMP,
                                        DEFAULT_ENERGY_ECO_BOILER_TEMP,
                                    )
                                ),
                            ): NumberSelector(
                                NumberSelectorConfig(
                                    min=35,
                                    max=48,
                                    step=1,
                                    unit_of_measurement="°C",
                                    mode=NumberSelectorMode.BOX,
                                )
                            ),
                        }
                    ),
                    {"collapsed": True},
                ),
                vol.Required("dhw_night_midday"): section(
                    vol.Schema(
                        {
                            vol.Required(
                                CONF_ENERGY_NIGHT_DHW_MODE,
                                default=str(
                                    self._cur(
                                        CONF_ENERGY_NIGHT_DHW_MODE,
                                        NIGHT_DHW_MODE_AUTO
                                        if self._cur(
                                            CONF_ENERGY_NIGHT_DHW_ENABLED,
                                            DEFAULT_ENERGY_NIGHT_DHW_ENABLED,
                                        )
                                        else DEFAULT_ENERGY_NIGHT_DHW_MODE,
                                    )
                                ),
                            ): SelectSelector(
                                SelectSelectorConfig(
                                    options=list(NIGHT_DHW_MODES),
                                    mode=SelectSelectorMode.DROPDOWN,
                                    translation_key=CONF_ENERGY_NIGHT_DHW_MODE,
                                )
                            ),
                            vol.Required(
                                CONF_ENERGY_NIGHT_DHW_START_HOUR,
                                default=int(
                                    self._cur(
                                        CONF_ENERGY_NIGHT_DHW_START_HOUR,
                                        DEFAULT_ENERGY_NIGHT_DHW_START_HOUR,
                                    )
                                ),
                            ): NumberSelector(
                                NumberSelectorConfig(
                                    min=18,
                                    max=23,
                                    step=1,
                                    unit_of_measurement="h",
                                    mode=NumberSelectorMode.BOX,
                                )
                            ),
                            vol.Required(
                                CONF_ENERGY_NIGHT_DHW_END_HOUR,
                                default=int(
                                    self._cur(
                                        CONF_ENERGY_NIGHT_DHW_END_HOUR,
                                        DEFAULT_ENERGY_NIGHT_DHW_END_HOUR,
                                    )
                                ),
                            ): NumberSelector(
                                NumberSelectorConfig(
                                    min=4,
                                    max=10,
                                    step=1,
                                    unit_of_measurement="h",
                                    mode=NumberSelectorMode.BOX,
                                )
                            ),
                            vol.Required(
                                CONF_ENERGY_MIDDAY_BOILER_ENABLED,
                                default=bool(
                                    self._cur(
                                        CONF_ENERGY_MIDDAY_BOILER_ENABLED,
                                        DEFAULT_ENERGY_MIDDAY_BOILER_ENABLED,
                                    )
                                ),
                            ): bool,
                            vol.Required(
                                CONF_ENERGY_MIDDAY_START_HOUR,
                                default=int(
                                    self._cur(
                                        CONF_ENERGY_MIDDAY_START_HOUR,
                                        DEFAULT_ENERGY_MIDDAY_START_HOUR,
                                    )
                                ),
                            ): NumberSelector(
                                NumberSelectorConfig(
                                    min=10,
                                    max=15,
                                    step=1,
                                    unit_of_measurement="h",
                                    mode=NumberSelectorMode.BOX,
                                )
                            ),
                            vol.Required(
                                CONF_ENERGY_MIDDAY_END_HOUR,
                                default=int(
                                    self._cur(
                                        CONF_ENERGY_MIDDAY_END_HOUR,
                                        DEFAULT_ENERGY_MIDDAY_END_HOUR,
                                    )
                                ),
                            ): NumberSelector(
                                NumberSelectorConfig(
                                    min=12,
                                    max=18,
                                    step=1,
                                    unit_of_measurement="h",
                                    mode=NumberSelectorMode.BOX,
                                )
                            ),
                            vol.Required(
                                CONF_ENERGY_MIDDAY_BOILER_BOOST,
                                default=int(
                                    self._cur(
                                        CONF_ENERGY_MIDDAY_BOILER_BOOST,
                                        DEFAULT_ENERGY_MIDDAY_BOILER_BOOST,
                                    )
                                ),
                            ): NumberSelector(
                                NumberSelectorConfig(
                                    min=1,
                                    max=5,
                                    step=1,
                                    unit_of_measurement="°C",
                                    mode=NumberSelectorMode.SLIDER,
                                )
                            ),
                        }
                    ),
                    {"collapsed": True},
                ),
                vol.Required("hdo_schedule"): section(
                    vol.Schema(
                        {
                            _opt_entity(
                                CONF_ENERGY_HDO_ENTITY
                            ): EntitySelector(
                                EntitySelectorConfig(domain="binary_sensor")
                            ),
                            vol.Optional(
                                CONF_ENERGY_HDO_VT_SCHEDULE,
                                default=str(
                                    self._cur(
                                        CONF_ENERGY_HDO_VT_SCHEDULE,
                                        DEFAULT_ENERGY_HDO_VT_SCHEDULE,
                                    )
                                    or ""
                                ),
                            ): TextSelector(TextSelectorConfig()),
                            vol.Required(
                                CONF_ENERGY_VT_HEATING_OFFSET,
                                default=float(
                                    self._cur(
                                        CONF_ENERGY_VT_HEATING_OFFSET,
                                        DEFAULT_ENERGY_VT_HEATING_OFFSET,
                                    )
                                ),
                            ): NumberSelector(
                                NumberSelectorConfig(
                                    min=-5,
                                    max=0,
                                    step=0.5,
                                    unit_of_measurement="°C",
                                    mode=NumberSelectorMode.SLIDER,
                                )
                            ),
                            vol.Required(
                                CONF_ENERGY_PRE_VT_BOOST,
                                default=float(
                                    self._cur(
                                        CONF_ENERGY_PRE_VT_BOOST,
                                        DEFAULT_ENERGY_PRE_VT_BOOST,
                                    )
                                ),
                            ): NumberSelector(
                                NumberSelectorConfig(
                                    min=0,
                                    max=3,
                                    step=0.5,
                                    unit_of_measurement="°C",
                                    mode=NumberSelectorMode.SLIDER,
                                )
                            ),
                            vol.Required(
                                CONF_ENERGY_VT_DEFER_BOILER,
                                default=bool(
                                    self._cur(
                                        CONF_ENERGY_VT_DEFER_BOILER,
                                        DEFAULT_ENERGY_VT_DEFER_BOILER,
                                    )
                                ),
                            ): bool,
                            vol.Required(
                                CONF_ENERGY_VT_BATTERY_BYPASS_SOC,
                                default=int(
                                    self._cur(
                                        CONF_ENERGY_VT_BATTERY_BYPASS_SOC,
                                        DEFAULT_ENERGY_VT_BATTERY_BYPASS_SOC,
                                    )
                                ),
                            ): NumberSelector(
                                NumberSelectorConfig(
                                    min=0,
                                    max=100,
                                    step=5,
                                    unit_of_measurement="%",
                                    mode=NumberSelectorMode.SLIDER,
                                )
                            ),
                        }
                    ),
                    {"collapsed": True},
                ),
                vol.Required("hdo_vt_pause"): section(
                    vol.Schema(
                        {
                            vol.Required(
                                CONF_ENERGY_VT_BOILER_OFF,
                                default=bool(
                                    self._cur(
                                        CONF_ENERGY_VT_BOILER_OFF,
                                        DEFAULT_ENERGY_VT_BOILER_OFF,
                                    )
                                ),
                            ): bool,
                            vol.Required(
                                CONF_ENERGY_VT_BOILER_MIN_TEMP,
                                default=float(
                                    self._cur(
                                        CONF_ENERGY_VT_BOILER_MIN_TEMP,
                                        DEFAULT_ENERGY_VT_BOILER_MIN_TEMP,
                                    )
                                ),
                            ): NumberSelector(
                                NumberSelectorConfig(
                                    min=25,
                                    max=45,
                                    step=1,
                                    unit_of_measurement="°C",
                                    mode=NumberSelectorMode.BOX,
                                )
                            ),
                            vol.Required(
                                CONF_ENERGY_VT_HEATING_PAUSE,
                                default=bool(
                                    self._cur(
                                        CONF_ENERGY_VT_HEATING_PAUSE,
                                        DEFAULT_ENERGY_VT_HEATING_PAUSE,
                                    )
                                ),
                            ): bool,
                            vol.Required(
                                CONF_ENERGY_VT_PAUSE_MIN_OUTDOOR_TEMP,
                                default=float(
                                    self._cur(
                                        CONF_ENERGY_VT_PAUSE_MIN_OUTDOOR_TEMP,
                                        DEFAULT_ENERGY_VT_PAUSE_MIN_OUTDOOR_TEMP,
                                    )
                                ),
                            ): NumberSelector(
                                NumberSelectorConfig(
                                    min=-20,
                                    max=5,
                                    step=1,
                                    unit_of_measurement="°C",
                                    mode=NumberSelectorMode.BOX,
                                )
                            ),
                            vol.Required(
                                CONF_ENERGY_VT_PAUSE_MAX_ROOM_DROP,
                                default=float(
                                    self._cur(
                                        CONF_ENERGY_VT_PAUSE_MAX_ROOM_DROP,
                                        DEFAULT_ENERGY_VT_PAUSE_MAX_ROOM_DROP,
                                    )
                                ),
                            ): NumberSelector(
                                NumberSelectorConfig(
                                    min=0.2,
                                    max=2.0,
                                    step=0.1,
                                    unit_of_measurement="°C",
                                    mode=NumberSelectorMode.BOX,
                                )
                            ),
                        }
                    ),
                    {"collapsed": True},
                ),
                vol.Required("seasonal_legionella"): section(
                    vol.Schema(
                        {
                            vol.Required(
                                CONF_ENERGY_LEGIONELLA_ENABLED,
                                default=bool(
                                    self._cur(
                                        CONF_ENERGY_LEGIONELLA_ENABLED,
                                        DEFAULT_ENERGY_LEGIONELLA_ENABLED,
                                    )
                                ),
                            ): bool,
                            vol.Required(
                                CONF_ENERGY_LEGIONELLA_INTERVAL_DAYS,
                                default=int(
                                    self._cur(
                                        CONF_ENERGY_LEGIONELLA_INTERVAL_DAYS,
                                        DEFAULT_ENERGY_LEGIONELLA_INTERVAL_DAYS,
                                    )
                                ),
                            ): NumberSelector(
                                NumberSelectorConfig(
                                    min=7,
                                    max=60,
                                    step=1,
                                    unit_of_measurement="d",
                                    mode=NumberSelectorMode.BOX,
                                )
                            ),
                            vol.Required(
                                CONF_ENERGY_LEGIONELLA_TEMP,
                                default=int(
                                    self._cur(
                                        CONF_ENERGY_LEGIONELLA_TEMP,
                                        DEFAULT_ENERGY_LEGIONELLA_TEMP,
                                    )
                                ),
                            ): NumberSelector(
                                NumberSelectorConfig(
                                    min=58,
                                    max=60,
                                    step=1,
                                    unit_of_measurement="°C",
                                    mode=NumberSelectorMode.BOX,
                                )
                            ),
                            vol.Required(
                                CONF_ENERGY_SEASONAL_ENABLED,
                                default=bool(
                                    self._cur(
                                        CONF_ENERGY_SEASONAL_ENABLED,
                                        DEFAULT_ENERGY_SEASONAL_ENABLED,
                                    )
                                ),
                            ): bool,
                            vol.Required(
                                CONF_ENERGY_SUMMER_OFF_TEMP,
                                default=float(
                                    self._cur(
                                        CONF_ENERGY_SUMMER_OFF_TEMP,
                                        DEFAULT_ENERGY_SUMMER_OFF_TEMP,
                                    )
                                ),
                            ): NumberSelector(
                                NumberSelectorConfig(
                                    min=10,
                                    max=24,
                                    step=0.5,
                                    unit_of_measurement="°C",
                                    mode=NumberSelectorMode.BOX,
                                )
                            ),
                            vol.Required(
                                CONF_ENERGY_WINTER_ON_TEMP,
                                default=float(
                                    self._cur(
                                        CONF_ENERGY_WINTER_ON_TEMP,
                                        DEFAULT_ENERGY_WINTER_ON_TEMP,
                                    )
                                ),
                            ): NumberSelector(
                                NumberSelectorConfig(
                                    min=8,
                                    max=22,
                                    step=0.5,
                                    unit_of_measurement="°C",
                                    mode=NumberSelectorMode.BOX,
                                )
                            ),
                        }
                    ),
                    {"collapsed": True},
                ),
            }
        )
        return self.async_show_form(
            step_id="energy", data_schema=schema, errors=errors
        )

    async def async_step_local_read_cloud_write(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Options for local_read_cloud_write mode."""
        errors: dict[str, str] = {}
        has_creds = bool(
            self.config_entry.data.get(CONF_USERNAME)
            and self.config_entry.data.get(CONF_PASSWORD)
        )
        default_username = str(self.config_entry.data.get(CONF_USERNAME, ""))
        host = str(self._cur(CONF_LOCAL_HOST, DEFAULT_LOCAL_HOST))
        port = int(self._cur(CONF_LOCAL_PORT, DEFAULT_LOCAL_PORT))
        cloud_ip = str(self._cur(CONF_CLOUD_IP, DEFAULT_CLOUD_IP))
        https_relay = bool(self._cur(CONF_ENABLE_HTTPS_RELAY, True))

        if user_input is not None:
            host = str(user_input[CONF_LOCAL_HOST]).strip() or DEFAULT_LOCAL_HOST
            port = int(user_input[CONF_LOCAL_PORT])
            cloud_ip = str(user_input[CONF_CLOUD_IP]).strip()
            https_relay = bool(user_input.get(CONF_ENABLE_HTTPS_RELAY, True))

            if not _is_valid_ip_literal(cloud_ip):
                errors[CONF_CLOUD_IP] = "invalid_ip"
            elif not has_creds:
                username = str(user_input[CONF_USERNAME]).strip()
                password = str(user_input[CONF_PASSWORD])
                default_username = username
                errors = await _async_validate_credentials(
                    self.hass, username, password
                )
                if not errors:
                    self.hass.config_entries.async_update_entry(
                        self.config_entry,
                        data={
                            **self.config_entry.data,
                            CONF_USERNAME: username,
                            CONF_PASSWORD: password,
                        },
                    )
            if not errors:
                return self.async_create_entry(
                    data={
                        **self.config_entry.options,
                        CONF_CONNECTION_MODE: MODE_LOCAL_READ_CLOUD_WRITE,
                        CONF_LOCAL_HOST: host,
                        CONF_LOCAL_PORT: port,
                        CONF_CLOUD_IP: cloud_ip,
                        CONF_ENABLE_HTTPS_RELAY: https_relay,
                    }
                )

        return self.async_show_form(
            step_id="local_read_cloud_write",
            data_schema=_local_read_cloud_write_schema(
                include_creds=not has_creds,
                default_username=default_username,
                host=host,
                port=port,
                cloud_ip=cloud_ip,
                https_relay=https_relay,
            ),
            errors=errors,
        )

    async def async_step_cloud(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Cloud options: polling interval (and credentials if switching from local)."""
        errors: dict[str, str] = {}
        has_creds = bool(
            self.config_entry.data.get(CONF_USERNAME)
            and self.config_entry.data.get(CONF_PASSWORD)
        )
        current_interval = int(
            self._cur(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        )

        if user_input is not None:
            if not has_creds:
                username = user_input[CONF_USERNAME]
                password = user_input[CONF_PASSWORD]
                errors = await _async_validate_credentials(
                    self.hass, username, password
                )
                if not errors:
                    self.hass.config_entries.async_update_entry(
                        self.config_entry,
                        data={
                            **self.config_entry.data,
                            CONF_USERNAME: username,
                            CONF_PASSWORD: password,
                        },
                    )
            if not errors:
                return self.async_create_entry(
                    data={
                        **self.config_entry.options,
                        CONF_CONNECTION_MODE: MODE_CLOUD,
                        CONF_SCAN_INTERVAL: int(user_input[CONF_SCAN_INTERVAL]),
                    }
                )

        fields: dict[Any, Any] = {
            vol.Required(CONF_SCAN_INTERVAL, default=current_interval): vol.All(
                vol.Coerce(int),
                vol.Range(min=MIN_SCAN_INTERVAL, max=MAX_SCAN_INTERVAL),
            )
        }
        if not has_creds:
            fields[
                vol.Required(
                    CONF_USERNAME,
                    default=str(self.config_entry.data.get(CONF_USERNAME, "")),
                )
            ] = str
            fields[vol.Required(CONF_PASSWORD)] = str

        return self.async_show_form(
            step_id="cloud", data_schema=vol.Schema(fields), errors=errors
        )

    async def async_step_local(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Local/Hybrid options: listener host/port, cloud_ip, and HTTPS relay."""
        mode = self._selected_mode or str(
            self._cur(CONF_CONNECTION_MODE, MODE_LOCAL_OFFLINE)
        )
        errors: dict[str, str] = {}

        if user_input is not None:
            host = str(user_input[CONF_LOCAL_HOST]).strip() or DEFAULT_LOCAL_HOST
            port = int(user_input[CONF_LOCAL_PORT])
            cloud_ip = str(
                user_input.get(CONF_CLOUD_IP, self._cur(CONF_CLOUD_IP, DEFAULT_CLOUD_IP))
            ).strip()
            https_relay = bool(user_input.get(CONF_ENABLE_HTTPS_RELAY, False))

            if mode == MODE_HYBRID and not _is_valid_ip_literal(cloud_ip):
                errors[CONF_CLOUD_IP] = "invalid_ip"
            else:
                new_options = {
                    **self.config_entry.options,
                    CONF_CONNECTION_MODE: mode,
                    CONF_LOCAL_HOST: host,
                    CONF_LOCAL_PORT: port,
                    CONF_ENABLE_HTTPS_RELAY: https_relay,
                }
                if mode == MODE_HYBRID:
                    new_options[CONF_CLOUD_IP] = cloud_ip
                return self.async_create_entry(data=new_options)

        schema = _local_schema(
            mode,
            host=str(self._cur(CONF_LOCAL_HOST, DEFAULT_LOCAL_HOST)),
            port=int(self._cur(CONF_LOCAL_PORT, DEFAULT_LOCAL_PORT)),
            cloud_ip=str(self._cur(CONF_CLOUD_IP, DEFAULT_CLOUD_IP)),
            https_relay=bool(
                self._cur(CONF_ENABLE_HTTPS_RELAY, DEFAULT_ENABLE_HTTPS_RELAY)
            ),
        )
        return self.async_show_form(
            step_id="local", data_schema=schema, errors=errors
        )
