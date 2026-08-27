"""Data update coordinator for TnG-Air."""

from __future__ import annotations

import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    BasicSettings,
    HeatPumpSnapshot,
    ThermostatSettings,
    TngAirAuthError,
    TngAirClient,
    TngAirError,
)
from .const import (
    CONF_PASSWORD,
    CONF_SCAN_INTERVAL,
    CONF_USERNAME,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)


class TngAirData:
    """One refresh: snapshots + thermostat settings, keyed for lookup."""

    def __init__(
        self,
        snapshots: dict[str, HeatPumpSnapshot],
        thermostats: dict[int, ThermostatSettings],
        basic_settings: dict[str, BasicSettings],
    ) -> None:
        """Store the views by heat-pump hash / thermostat id."""
        self.snapshots = snapshots
        self.thermostats = thermostats
        self.basic_settings = basic_settings


class TngAirCoordinator(DataUpdateCoordinator[TngAirData]):
    """Fetches all heat pump snapshots for one account on a schedule."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialise the coordinator from a config entry."""
        scan_interval = entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=scan_interval),
        )
        self.entry = entry
        self.client = TngAirClient(
            async_get_clientsession(hass),
            entry.data[CONF_USERNAME],
            entry.data[CONF_PASSWORD],
        )
        self._logged_in = False

    async def _async_update_data(self) -> TngAirData:
        """Fetch snapshots + thermostats, re-authenticating if needed."""
        try:
            snapshots = await self._fetch_snapshots()
        except TngAirAuthError as err:
            # Try one clean re-login before giving up; the session may have aged.
            self._logged_in = False
            try:
                snapshots = await self._fetch_snapshots()
            except TngAirAuthError as err2:
                raise ConfigEntryAuthFailed(str(err2)) from err2
            except TngAirError as err2:
                raise UpdateFailed(str(err2)) from err2
        except TngAirError as err:
            raise UpdateFailed(str(err)) from err

        return await self._collect(snapshots)

    async def _collect(self, snapshots: dict[str, HeatPumpSnapshot]) -> TngAirData:
        """Assemble the full dataset; sub-fetch failures degrade gracefully."""
        # Thermostat settings are per-pump and optional; a failure here should
        # not take down the (already fetched) sensor data.
        thermostats: dict[int, ThermostatSettings] = {}
        for snap in snapshots.values():
            thermostat_id = snap.raw.get("ThermostatId")
            if not thermostat_id:
                continue
            try:
                thermostats[thermostat_id] = await self.client.async_get_thermostat(
                    thermostat_id
                )
            except TngAirError as err:
                _LOGGER.debug("thermostat %s unavailable: %s", thermostat_id, err)

        # Full config per pump (heating / boiler / pool); optional, isolated.
        basic_settings: dict[str, BasicSettings] = {}
        for hp_hash in snapshots:
            try:
                basic_settings[hp_hash] = await self.client.async_get_basic_settings(
                    hp_hash
                )
            except TngAirError as err:
                _LOGGER.debug("basic settings for %s unavailable: %s", hp_hash, err)

        return TngAirData(
            snapshots=snapshots,
            thermostats=thermostats,
            basic_settings=basic_settings,
        )

    async def _fetch_snapshots(self) -> dict[str, HeatPumpSnapshot]:
        """Log in if needed and return snapshots keyed by hash."""
        if not self._logged_in:
            await self.client.async_login()
            self._logged_in = True
        snapshots = await self.client.async_get_snapshots()
        return {snap.hash: snap for snap in snapshots}
