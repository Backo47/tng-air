"""Number platform for TnG-Air (setpoints, equitherm curve, night & vacation temps)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntity,
    NumberEntityDescription,
    NumberMode,
)
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import TngAirConfigEntry
from .api import BasicSettings, ThermostatSettings
from .const import DEFAULT_VACATION_TEMP, MAX_VACATION_TEMP, MIN_VACATION_TEMP
from .entity import TngAirEntity


@dataclass(frozen=True, kw_only=True)
class TngAirNumberDescription(NumberEntityDescription):
    """Number description: how to read the value and which field to write."""

    value_fn: Callable[[BasicSettings], float | None]
    write_key: str


# Ranges mirror the +/- button limits enforced by the portal UI.
NUMBERS: tuple[TngAirNumberDescription, ...] = (
    TngAirNumberDescription(
        key="heating_water_temp",
        translation_key="heating_water_temp",
        device_class=NumberDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        native_min_value=15,
        native_max_value=55,
        native_step=1,
        mode=NumberMode.BOX,
        value_fn=lambda s: s.heating_temp_const,
        write_key="heating_temp_const",
    ),
    TngAirNumberDescription(
        key="boiler_temp",
        translation_key="boiler_temp",
        device_class=NumberDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        native_min_value=18,
        native_max_value=60,
        native_step=1,
        mode=NumberMode.BOX,
        value_fn=lambda s: s.boiler_temp,
        write_key="boiler_temp",
    ),
    TngAirNumberDescription(
        key="pool_temp",
        translation_key="pool_temp",
        device_class=NumberDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        native_min_value=18,
        native_max_value=40,
        native_step=1,
        mode=NumberMode.BOX,
        value_fn=lambda s: s.pool_temp,
        write_key="pool_temp",
    ),
    TngAirNumberDescription(
        key="equitherm_p20",
        translation_key="equitherm_p20",
        icon="mdi:chart-line",
        entity_category=EntityCategory.CONFIG,
        device_class=NumberDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        native_min_value=15,
        native_max_value=55,
        native_step=1,
        mode=NumberMode.BOX,
        value_fn=lambda s: s.equitherm_curve.get("P20"),
        write_key="equitherm_p20",
    ),
    TngAirNumberDescription(
        key="equitherm_p10",
        translation_key="equitherm_p10",
        icon="mdi:chart-line",
        entity_category=EntityCategory.CONFIG,
        device_class=NumberDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        native_min_value=15,
        native_max_value=55,
        native_step=1,
        mode=NumberMode.BOX,
        value_fn=lambda s: s.equitherm_curve.get("P10"),
        write_key="equitherm_p10",
    ),
    TngAirNumberDescription(
        key="equitherm_p0",
        translation_key="equitherm_p0",
        icon="mdi:chart-line",
        entity_category=EntityCategory.CONFIG,
        device_class=NumberDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        native_min_value=15,
        native_max_value=55,
        native_step=1,
        mode=NumberMode.BOX,
        value_fn=lambda s: s.equitherm_curve.get("P0"),
        write_key="equitherm_p0",
    ),
    TngAirNumberDescription(
        key="equitherm_m10",
        translation_key="equitherm_m10",
        icon="mdi:chart-line",
        entity_category=EntityCategory.CONFIG,
        device_class=NumberDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        native_min_value=15,
        native_max_value=55,
        native_step=1,
        mode=NumberMode.BOX,
        value_fn=lambda s: s.equitherm_curve.get("M10"),
        write_key="equitherm_m10",
    ),
    TngAirNumberDescription(
        key="equitherm_m20",
        translation_key="equitherm_m20",
        icon="mdi:chart-line",
        entity_category=EntityCategory.CONFIG,
        device_class=NumberDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        native_min_value=15,
        native_max_value=55,
        native_step=1,
        mode=NumberMode.BOX,
        value_fn=lambda s: s.equitherm_curve.get("M20"),
        write_key="equitherm_m20",
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TngAirConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up setpoint numbers and dynamically register newly discovered local pumps."""
    coordinator = entry.runtime_data
    known_basic: set[str] = set()
    known_snapshots: set[str] = set()

    @callback
    def _async_add_for_new_pumps() -> None:
        if not coordinator.data:
            return
        entities: list[NumberEntity] = []
        for hp_hash in coordinator.data.basic_settings:
            if hp_hash not in known_basic:
                known_basic.add(hp_hash)
                entities.extend(
                    TngAirNumber(coordinator, hp_hash, description)
                    for description in NUMBERS
                )
        for hp_hash, snap in coordinator.data.snapshots.items():
            if hp_hash not in known_snapshots:
                known_snapshots.add(hp_hash)
                thermostat_id = snap.raw.get("ThermostatId")
                if thermostat_id:
                    entities.append(
                        TngAirThermostatNightTempNumber(
                            coordinator, hp_hash, thermostat_id
                        )
                    )
                entities.append(TngAirVacationTempNumber(coordinator, hp_hash))
        if entities:
            async_add_entities(entities)

    _async_add_for_new_pumps()
    entry.async_on_unload(coordinator.async_add_listener(_async_add_for_new_pumps))


class TngAirNumber(TngAirEntity, NumberEntity):
    """A setpoint backed by the full-config write endpoint."""

    entity_description: TngAirNumberDescription

    def __init__(self, coordinator, hp_hash, description) -> None:
        """Initialise the number entity."""
        super().__init__(coordinator, hp_hash)
        self.entity_description = description
        self._attr_unique_id = f"{hp_hash}_{description.key}"

    @property
    def _settings(self) -> BasicSettings | None:
        """Current full config for this pump, if loaded."""
        return self.coordinator.data.basic_settings.get(self._hp_hash)

    @property
    def available(self) -> bool:
        """Available only when the config has been read."""
        return super().available and self._settings is not None

    @property
    def native_value(self) -> float | None:
        """Current setpoint."""
        settings = self._settings
        return self.entity_description.value_fn(settings) if settings else None

    async def async_set_native_value(self, value: float) -> None:
        """Fresh read-modify-write the single setpoint this number owns."""
        await self.coordinator.async_update_basic_settings(
            self._hp_hash, **{self.entity_description.write_key: int(value)}
        )


class TngAirThermostatNightTempNumber(TngAirEntity, NumberEntity):
    """Night setpoint for the house thermostat (used when Day/Night schedule is active)."""

    _attr_translation_key = "night_temperature"
    _attr_icon = "mdi:weather-night"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_device_class = NumberDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_native_min_value = 5.0
    _attr_native_max_value = 35.0
    _attr_native_step = 0.5
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator, hp_hash: str, thermostat_id: int) -> None:
        """Initialise the night temperature entity."""
        super().__init__(coordinator, hp_hash)
        self._thermostat_id = thermostat_id
        self._attr_unique_id = f"{hp_hash}_night_temperature"

    @property
    def _thermostat(self) -> ThermostatSettings | None:
        return self.coordinator.data.thermostats.get(self._thermostat_id)

    @property
    def available(self) -> bool:
        return super().available and self._thermostat is not None

    @property
    def native_value(self) -> float | None:
        thermostat = self._thermostat
        return thermostat.night_temperature if thermostat else None

    async def async_set_native_value(self, value: float) -> None:
        """Write night setpoint via fresh read-modify-write."""
        await self.coordinator.async_update_thermostat(
            self._hp_hash, self._thermostat_id, night_temperature=value
        )


class TngAirVacationTempNumber(TngAirEntity, NumberEntity):
    """Target room temperature used when Vacation mode is activated."""

    _attr_translation_key = "vacation_temperature"
    _attr_icon = "mdi:airplane"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_device_class = NumberDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_native_min_value = MIN_VACATION_TEMP
    _attr_native_max_value = MAX_VACATION_TEMP
    _attr_native_step = 0.5
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator, hp_hash: str) -> None:
        """Initialise the vacation temperature number."""
        super().__init__(coordinator, hp_hash)
        self._attr_unique_id = f"{hp_hash}_vacation_temperature"

    @property
    def native_value(self) -> float:
        """Configured vacation room temperature."""
        state = self.coordinator.get_vacation_state(self._hp_hash)
        return state.vacation_temp if state else DEFAULT_VACATION_TEMP

    async def async_set_native_value(self, value: float) -> None:
        """Save the vacation target temperature (and apply if Vacation is active)."""
        await self.coordinator.async_set_vacation_temp(self._hp_hash, value)
