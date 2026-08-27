"""Climate platform for TnG-Air (thermostat control)."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.climate import (
    ClimateEntity,
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import TngAirConfigEntry
from .api import ThermostatSettings, TngAirError, TngAirPendingError
from .const import MANUFACTURER
from .entity import TngAirEntity

_LOGGER = logging.getLogger(__name__)

# The portal's day/night setpoints move in half-degree steps.
TEMP_STEP = 0.5
TEMP_MIN = 5.0
TEMP_MAX = 35.0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TngAirConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up a climate entity for every heat pump that has a thermostat."""
    coordinator = entry.runtime_data
    entities = []
    for hp_hash, snapshot in coordinator.data.snapshots.items():
        thermostat_id = snapshot.raw.get("ThermostatId")
        if thermostat_id:
            entities.append(TngAirClimate(coordinator, hp_hash, thermostat_id))
    async_add_entities(entities)


class TngAirClimate(TngAirEntity, ClimateEntity):
    """The house thermostat exposed as a climate entity.

    The portal has no on/off for the thermostat itself, so a single HEAT mode is
    exposed; the setpoint is what users actually change.  With the day/night
    schedule disabled the portal drives one setpoint, so a target change is
    written to both day and night -- matching the web UI's own behaviour.
    """

    _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_target_temperature_step = TEMP_STEP
    _attr_min_temp = TEMP_MIN
    _attr_max_temp = TEMP_MAX
    _attr_hvac_modes = [HVACMode.HEAT]
    _attr_hvac_mode = HVACMode.HEAT
    _attr_supported_features = ClimateEntityFeature.TARGET_TEMPERATURE
    _attr_translation_key = "thermostat"
    _attr_name = None  # the device is the thermostat; use the device name

    def __init__(self, coordinator, hp_hash: str, thermostat_id: int) -> None:
        """Bind the climate entity to a thermostat id."""
        super().__init__(coordinator, hp_hash)
        self._thermostat_id = thermostat_id
        self._attr_unique_id = f"{hp_hash}_thermostat"

    @property
    def _thermostat(self) -> ThermostatSettings | None:
        """The current thermostat settings, if loaded."""
        return self.coordinator.data.thermostats.get(self._thermostat_id)

    @property
    def available(self) -> bool:
        """Available only once the thermostat settings have been read."""
        return super().available and self._thermostat is not None

    @property
    def current_temperature(self) -> float | None:
        """Measured room temperature."""
        thermostat = self._thermostat
        if thermostat and thermostat.current_temperature is not None:
            return thermostat.current_temperature
        snap = self.snapshot
        return snap.room_temperature if snap else None

    @property
    def target_temperature(self) -> float | None:
        """The active setpoint (day setpoint outside schedule mode)."""
        thermostat = self._thermostat
        return thermostat.day_temperature if thermostat else None

    @property
    def hvac_action(self) -> HVACAction | None:
        """Whether the heat pump is currently heating."""
        snap = self.snapshot
        if snap is None:
            return None
        return HVACAction.HEATING if snap.heating_on else HVACAction.IDLE

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose the parts of the thermostat model HA has no slot for."""
        thermostat = self._thermostat
        if thermostat is None:
            return {}
        return {
            "night_temperature": thermostat.night_temperature,
            "day_night_schedule_enabled": thermostat.day_night_enabled,
            "settings_pending_confirmation": thermostat.settings_pending,
        }

    async def async_set_temperature(self, **kwargs: Any) -> None:
        """Write a new setpoint via read-modify-write, then refresh."""
        temperature = kwargs.get(ATTR_TEMPERATURE)
        if temperature is None:
            return
        thermostat = self._thermostat
        if thermostat is None:
            raise HomeAssistantError("thermostat settings not loaded yet")

        # Outside schedule mode the portal uses a single setpoint; mirror it to
        # both day and night so the value takes effect immediately.
        overrides: dict[str, Any] = {"day_temperature": temperature}
        if not thermostat.day_night_enabled:
            overrides["night_temperature"] = temperature

        try:
            await self.coordinator.client.async_set_thermostat(thermostat, **overrides)
        except TngAirPendingError as err:
            raise HomeAssistantError(
                "Předchozí změna ještě nebyla potvrzena tepelným čerpadlem. "
                "Vyčkejte na potvrzení."
            ) from err
        except TngAirError as err:
            raise HomeAssistantError(f"could not set temperature: {err}") from err

        await self.coordinator.async_request_refresh()
