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
from homeassistant.const import UnitOfTemperature, UnitOfTime
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import TngAirConfigEntry
from .api import HeatPumpSnapshot, LocalTelemetry, interpolate_equitherm
from .const import EQUIT_CURVE_CUSTOM, EQUIT_CURVE_TO_OPTION
from .entity import TngAirEntity


@dataclass(frozen=True, kw_only=True)
class TngAirSensorDescription(SensorEntityDescription):
    """Sensor description with a value extractor."""

    value_fn: Callable[[HeatPumpSnapshot], float | None]


@dataclass(frozen=True, kw_only=True)
class TngAirLocalSensorDescription(SensorEntityDescription):
    """Sensor description for extra metrics only available in local binary frames."""

    value_fn: Callable[[LocalTelemetry], float | int | None]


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

LOCAL_SENSORS: tuple[TngAirLocalSensorDescription, ...] = (
    TngAirLocalSensorDescription(
        key="op_temp_1",
        translation_key="op_temp_1",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda t: t.op_temp_1,
    ),
    TngAirLocalSensorDescription(
        key="op_temp_2",
        translation_key="op_temp_2",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda t: t.op_temp_2,
    ),
    TngAirLocalSensorDescription(
        key="op_temp_3",
        translation_key="op_temp_3",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda t: t.op_temp_3,
    ),
    TngAirLocalSensorDescription(
        key="op_temp_4",
        translation_key="op_temp_4",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda t: t.op_temp_4,
    ),
    TngAirLocalSensorDescription(
        key="compressor_frequency",
        translation_key="compressor_frequency",
        icon="mdi:engine",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda t: t.compressor_freq,
    ),
    TngAirLocalSensorDescription(
        key="uptime",
        translation_key="uptime",
        icon="mdi:timer-outline",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda t: t.uptime_minutes,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TngAirConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up TnG-Air sensors and dynamically register newly discovered local pumps."""
    coordinator = entry.runtime_data
    known_snapshots: set[str] = set()
    known_local: set[str] = set()

    @callback
    def _async_add_for_new_pumps() -> None:
        if not coordinator.data:
            return
        new_entities: list[SensorEntity] = []
        for hp_hash in coordinator.data.snapshots:
            if hp_hash not in known_snapshots:
                known_snapshots.add(hp_hash)
                new_entities.extend(
                    TngAirSensor(coordinator, hp_hash, description)
                    for description in SENSORS
                )
                new_entities.append(TngAirEquithermTargetSensor(coordinator, hp_hash))
                new_entities.append(TngAirLastDataSensor(coordinator, hp_hash))

        for hp_hash in coordinator.data.local_telemetry:
            if hp_hash not in known_local:
                known_local.add(hp_hash)
                new_entities.extend(
                    TngAirLocalSensor(coordinator, hp_hash, description)
                    for description in LOCAL_SENSORS
                )

        if new_entities:
            async_add_entities(new_entities)

    _async_add_for_new_pumps()
    entry.async_on_unload(coordinator.async_add_listener(_async_add_for_new_pumps))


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


class TngAirLocalSensor(TngAirEntity, SensorEntity):
    """A sensor backed directly by the 130-byte local binary telemetry."""

    entity_description: TngAirLocalSensorDescription

    def __init__(
        self, coordinator, hp_hash: str, description: TngAirLocalSensorDescription
    ) -> None:
        """Initialise the local telemetry sensor."""
        super().__init__(coordinator, hp_hash)
        self.entity_description = description
        self._attr_unique_id = f"{hp_hash}_{description.key}"

    @property
    def native_value(self) -> float | int | None:
        """Return the decoded value from local telemetry."""
        telemetry = (
            self.coordinator.data.local_telemetry.get(self._hp_hash)
            if self.coordinator.data
            else None
        )
        return self.entity_description.value_fn(telemetry) if telemetry else None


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
