"""Sensor platform for TnG-Air."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import TngAirConfigEntry
from .api import HeatPumpSnapshot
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
    async_add_entities(
        TngAirSensor(coordinator, hp_hash, description)
        for hp_hash in coordinator.data.snapshots
        for description in SENSORS
    )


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
