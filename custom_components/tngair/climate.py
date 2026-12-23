"""Climate platform for TnG-Air (thermostat control)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.climate import (
    ClimateEntity,
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import TngAirConfigEntry
from .api import WEEKDAYS, BasicSettings, ThermostatSettings
from .const import (
    DOMAIN,
    EQUIT_CURVE_CUSTOM,
    EQUIT_CURVE_TO_OPTION,
    HEATING_MODE_TO_OPTION,
    PRESET_BOOST,
    PRESET_SCHEDULE,
    PRESET_STANDARD,
    PRESET_VACATION,
)
from .entity import TngAirEntity

# The portal's day/night setpoints move in half-degree steps.
TEMP_STEP = 0.5
TEMP_MIN = 5.0
TEMP_MAX = 35.0
_HAS_NATIVE_CLIMATE_PROPS = hasattr(ClimateEntity, "native_current_temperature")


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TngAirConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up a climate entity for every heat pump that has a thermostat."""
    coordinator = entry.runtime_data
    known_hashes: set[str] = set()

    @callback
    def _async_add_for_new_pumps() -> None:
        if not coordinator.data:
            return
        entities = []
        for hp_hash, snapshot in coordinator.data.snapshots.items():
            if hp_hash in known_hashes:
                continue
            thermostat_id = snapshot.raw.get("ThermostatId")
            if thermostat_id:
                known_hashes.add(hp_hash)
                entities.append(TngAirClimate(coordinator, hp_hash, thermostat_id))
        if entities:
            async_add_entities(entities)

    _async_add_for_new_pumps()
    entry.async_on_unload(coordinator.async_add_listener(_async_add_for_new_pumps))


class TngAirClimate(TngAirEntity, ClimateEntity):
    """The house thermostat exposed as a climate entity."""

    if _HAS_NATIVE_CLIMATE_PROPS:
        _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    else:
        _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_target_temperature_step = TEMP_STEP
    _attr_min_temp = TEMP_MIN
    _attr_max_temp = TEMP_MAX
    _attr_hvac_modes = [HVACMode.OFF, HVACMode.HEAT]
    _attr_supported_features = (
        ClimateEntityFeature.TARGET_TEMPERATURE
        | ClimateEntityFeature.PRESET_MODE
        | ClimateEntityFeature.TURN_ON
        | ClimateEntityFeature.TURN_OFF
    )
    _attr_preset_modes = [
        PRESET_STANDARD,
        PRESET_VACATION,
        PRESET_BOOST,
        PRESET_SCHEDULE,
    ]
    _enable_turn_on_off_backwards_compatibility = False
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
    def _basic(self) -> BasicSettings | None:
        """The current pump basic settings, if loaded."""
        return self.coordinator.data.basic_settings.get(self._hp_hash)

    @property
    def available(self) -> bool:
        """Available only once the thermostat settings have been read."""
        return super().available and self._thermostat is not None

    @property
    def hvac_mode(self) -> HVACMode:
        """Return HEAT when house heating is enabled, OFF otherwise."""
        basic = self._basic
        if basic is None or basic.heating_on:
            return HVACMode.HEAT
        return HVACMode.OFF

    @property
    def hvac_action(self) -> HVACAction | None:
        """Current heating action based on pump state."""
        if self.hvac_mode == HVACMode.OFF:
            return HVACAction.OFF
        snap = self.snapshot
        if snap is None:
            return None
        return HVACAction.HEATING if snap.heating_on else HVACAction.IDLE

    def _get_current_temperature(self) -> float | None:
        """Measured room temperature."""
        thermostat = self._thermostat
        if thermostat and thermostat.current_temperature is not None:
            return thermostat.current_temperature
        snap = self.snapshot
        return snap.room_temperature if snap else None

    def _get_target_temperature(self) -> float | None:
        """Active setpoint (day or night depending on schedule and current time)."""
        thermostat = self._thermostat
        if thermostat is None:
            return None
        return thermostat.active_target_temperature(dt_util.now())

    if _HAS_NATIVE_CLIMATE_PROPS:

        @property
        def native_current_temperature(self) -> float | None:
            """Measured room temperature (HA 2027.11+ native property)."""
            return self._get_current_temperature()

        @property
        def native_target_temperature(self) -> float | None:
            """Active setpoint (HA 2027.11+ native property)."""
            return self._get_target_temperature()

    else:

        @property
        def current_temperature(self) -> float | None:
            """Measured room temperature."""
            return self._get_current_temperature()

        @property
        def target_temperature(self) -> float | None:
            """Active setpoint (day or night depending on schedule and current time)."""
            return self._get_target_temperature()

    @property
    def preset_mode(self) -> str:
        """Return the active preset mode."""
        vacation = self.coordinator.get_vacation_state(self._hp_hash)
        if vacation.active:
            return PRESET_VACATION
        basic = self._basic
        if basic is not None and basic.heating_boost:
            return PRESET_BOOST
        thermostat = self._thermostat
        if thermostat is not None and thermostat.day_night_enabled:
            return PRESET_SCHEDULE
        return PRESET_STANDARD

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose additional thermostat, curve and vacation attributes for UI/automations."""
        thermostat = self._thermostat
        if thermostat is None:
            return {}
        basic = self._basic
        snap = self.snapshot
        vacation = self.coordinator.get_vacation_state(self._hp_hash)

        if basic and basic.equit_curve == EQUIT_CURVE_CUSTOM and basic.equitherm_curve:
            curve = basic.equitherm_curve
        elif snap and snap.equitherm_curve:
            curve = snap.equitherm_curve
        else:
            curve = basic.equitherm_curve if basic else {}
        heating_mode = (
            HEATING_MODE_TO_OPTION.get(basic.heating_mode)
            if basic and basic.heating_mode is not None
            else None
        )
        equit_curve = (
            EQUIT_CURVE_TO_OPTION.get(basic.equit_curve)
            if basic and basic.equit_curve is not None
            else None
        )

        weekly_schedule = {
            day.lower(): (
                [bool(h) for h in thermostat.weekly[idx][:24]]
                if idx < len(thermostat.weekly) and len(thermostat.weekly[idx]) >= 24
                else [False] * 24
            )
            for idx, day in enumerate(WEEKDAYS)
        }

        sync_info = self.coordinator.get_local_sync_info(self._hp_hash)

        return {
            "heat_pump_hash": self._hp_hash,
            "day_temperature": thermostat.day_temperature,
            "night_temperature": thermostat.night_temperature,
            "day_night_schedule_enabled": thermostat.day_night_enabled,
            "weekly_schedule": weekly_schedule,
            "settings_pending_confirmation": bool(
                thermostat.settings_pending or (basic and basic.pending)
            ),
            "local_queue_supported": sync_info["local_queue_supported"],
            "sync_state": sync_info["sync_state"],
            "next_sync_at": sync_info["next_sync_at"],
            "has_queued_followup": sync_info["has_queued_followup"],
            "vacation_mode": vacation.active,
            "vacation_temperature": vacation.vacation_temp,
            "heating_mode": heating_mode,
            "equit_curve": equit_curve,
            "equitherm_curve": curve,
        }

    async def async_set_temperature(self, **kwargs: Any) -> None:
        """Write a new setpoint via fresh read-modify-write, then refresh."""
        temperature = kwargs.get(ATTR_TEMPERATURE)
        if temperature is None:
            return
        thermostat = self._thermostat
        if thermostat is None:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="not_loaded"
            )

        overrides: dict[str, Any] = {}
        if thermostat.day_night_enabled:
            if thermostat.is_day_period(dt_util.now()):
                overrides["day_temperature"] = temperature
            else:
                overrides["night_temperature"] = temperature
        else:
            # Outside schedule mode, write only day_temperature to match tngsmart.cz.
            overrides["day_temperature"] = temperature

        await self.coordinator.async_update_thermostat(
            self._hp_hash, self._thermostat_id, **overrides
        )

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        """Turn house heating on (HEAT) or off (OFF)."""
        await self.coordinator.async_update_basic_settings(
            self._hp_hash, heating_on=(hvac_mode == HVACMode.HEAT)
        )

    async def async_turn_on(self) -> None:
        """Turn house heating on."""
        await self.async_set_hvac_mode(HVACMode.HEAT)

    async def async_turn_off(self) -> None:
        """Turn house heating off."""
        await self.async_set_hvac_mode(HVACMode.OFF)

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        """Switch between Standard, Vacation, Boost, and Schedule presets."""
        vacation = self.coordinator.get_vacation_state(self._hp_hash)

        if preset_mode == PRESET_VACATION:
            await self.coordinator.async_set_vacation_mode(self._hp_hash, True)
            return

        if vacation.active:
            if preset_mode == PRESET_STANDARD:
                await self.coordinator.async_set_vacation_mode(self._hp_hash, False)
            elif preset_mode == PRESET_BOOST:
                await self.coordinator.async_set_vacation_mode(
                    self._hp_hash, False, override_heating_boost=True
                )
            elif preset_mode == PRESET_SCHEDULE:
                await self.coordinator.async_set_vacation_mode(
                    self._hp_hash, False, override_day_night_enabled=True
                )
            return

        basic = self._basic
        thermostat = self._thermostat

        if preset_mode == PRESET_STANDARD:
            has_boost = basic is not None and basic.heating_boost
            has_sched = thermostat is not None and thermostat.day_night_enabled
            if self.coordinator.uses_local_writes:
                if has_boost:
                    await self.coordinator.async_update_basic_settings(
                        self._hp_hash, heating_boost=False
                    )
                if has_sched:
                    await self.coordinator.async_update_thermostat(
                        self._hp_hash, self._thermostat_id, day_night_enabled=False
                    )
            elif has_boost:
                await self.coordinator.async_update_basic_settings(
                    self._hp_hash, heating_boost=False
                )
            elif has_sched:
                await self.coordinator.async_update_thermostat(
                    self._hp_hash, self._thermostat_id, day_night_enabled=False
                )
        elif preset_mode == PRESET_BOOST:
            await self.coordinator.async_update_basic_settings(
                self._hp_hash, heating_boost=True
            )
        elif preset_mode == PRESET_SCHEDULE:
            await self.coordinator.async_update_thermostat(
                self._hp_hash, self._thermostat_id, day_night_enabled=True
            )
