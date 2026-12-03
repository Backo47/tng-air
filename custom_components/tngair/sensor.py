"""Sensor platform for TnG-Air."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import TngAirConfigEntry
from .api import HeatPumpSnapshot, interpolate_equitherm
from .const import EQUIT_CURVE_CUSTOM, EQUIT_CURVE_TO_OPTION
from .entity import TngAirEntity


@dataclass(frozen=True, kw_only=True)
class TngAirSensorDescription(SensorEntityDescription):
    """Sensor description with a value extractor."""

    value_fn: Callable[[HeatPumpSnapshot], float | None]


SENSORS: tuple[TngAirSensorDescription, ...] = (
    TngAirSensorDescription(
        key="air_temperature",
        translation_key="air_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda s: s.air_temperature,
    ),
    TngAirSensorDescription(
        key="room_temperature",
        translation_key="room_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda s: s.room_temperature,
    ),
    TngAirSensorDescription(
        key="heating_water_temperature",
        translation_key="heating_water_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda s: s.current_heating_water_temp,
    ),
    TngAirSensorDescription(
        key="boiler_temperature",
        translation_key="boiler_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda s: s.current_boiler_temp,
    ),
    TngAirSensorDescription(
        key="accumulation_temperature",
        translation_key="accumulation_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda s: s.current_accumulation_temp,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TngAirConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up TnG-Air sensors for every heat pump on the account."""
    coordinator = entry.runtime_data
    entities: list[SensorEntity] = [
        TngAirSensor(coordinator, hp_hash, description)
        for hp_hash in coordinator.data.snapshots
        for description in SENSORS
    ]
    for hp_hash in coordinator.data.snapshots:
        entities.append(TngAirEquithermTargetSensor(coordinator, hp_hash))
        entities.append(TngAirLastDataSensor(coordinator, hp_hash))
    async_add_entities(entities)


class TngAirSensor(TngAirEntity, SensorEntity):
    """A single TnG-Air measurement."""

    entity_description: TngAirSensorDescription

    def __init__(self, coordinator, hp_hash, description) -> None:
        """Initialise the sensor."""
        super().__init__(coordinator, hp_hash)
        self.entity_description = description
        self._attr_unique_id = f"{hp_hash}_{description.key}"

    @property
    def native_value(self) -> float | None:
        """Return the current value from the snapshot."""
        snap = self.snapshot
        return self.entity_description.value_fn(snap) if snap else None


class TngAirEquithermTargetSensor(TngAirEntity, SensorEntity):
    """Calculated target heating water temperature from the current equitherm curve."""

    _attr_translation_key = "equitherm_target_water_temp"
    _attr_icon = "mdi:thermometer-auto"
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, hp_hash: str) -> None:
        """Initialise the equitherm target water sensor."""
        super().__init__(coordinator, hp_hash)
        self._attr_unique_id = f"{hp_hash}_equitherm_target_water_temp"

    def _curve(self) -> dict[str, float]:
        basic = self.coordinator.data.basic_settings.get(self._hp_hash)
        snap = self.snapshot
        if basic and basic.equit_curve == EQUIT_CURVE_CUSTOM and basic.equitherm_curve:
            return basic.equitherm_curve
        if snap and snap.equitherm_curve:
            return snap.equitherm_curve
        return basic.equitherm_curve if basic else {}

    @property
    def native_value(self) -> float | None:
        """Interpolate target water temperature for the current outside air temp."""
        snap = self.snapshot
        if snap is None:
            return None
        return interpolate_equitherm(snap.air_temperature, self._curve())

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose curve points and active equitherm state."""
        snap = self.snapshot
        basic = self.coordinator.data.basic_settings.get(self._hp_hash)
        equit_curve = (
            EQUIT_CURVE_TO_OPTION.get(basic.equit_curve)
            if basic and basic.equit_curve is not None
            else None
        )
        return {
            "curve": self._curve(),
            "equit_curve": equit_curve,
            "mode_equitherm": snap.mode_equitherm if snap else None,
        }


class TngAirLastDataSensor(TngAirEntity, SensorEntity):
    """Diagnostic timestamp of the last data packet received from the heat pump."""

    _attr_translation_key = "last_data"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator, hp_hash: str) -> None:
        """Initialise the last-data timestamp sensor."""
        super().__init__(coordinator, hp_hash)
        self._attr_unique_id = f"{hp_hash}_last_data"

    @property
    def native_value(self) -> datetime | None:
        """Return UTC timestamp of the last pump report."""
        snap = self.snapshot
        return snap.last_data if snap else None
