"""Binary sensor platform for TnG-Air."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import TngAirConfigEntry
from .api import HeatPumpSnapshot
from .entity import TngAirEntity


@dataclass(frozen=True, kw_only=True)
class TngAirBinaryDescription(BinarySensorEntityDescription):
    """Binary sensor description with a state extractor."""

    value_fn: Callable[[HeatPumpSnapshot], bool]


BINARY_SENSORS: tuple[TngAirBinaryDescription, ...] = (
    TngAirBinaryDescription(
        key="heating_on",
        translation_key="heating_on",
        device_class=BinarySensorDeviceClass.HEAT,
        value_fn=lambda s: s.heating_on,
    ),
    TngAirBinaryDescription(
        key="boiler_on",
        translation_key="boiler_on",
        device_class=BinarySensorDeviceClass.HEAT,
        value_fn=lambda s: s.boiler_on,
    ),
    TngAirBinaryDescription(
        key="mode_equitherm",
        translation_key="mode_equitherm",
        value_fn=lambda s: s.mode_equitherm,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TngAirConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up TnG-Air binary sensors and listen for newly discovered local pumps."""
    coordinator = entry.runtime_data
    known_snapshots: set[str] = set()
    known_local: set[str] = set()

    @callback
    def _async_add_for_new_pumps() -> None:
        if not coordinator.data:
            return
        new_entities: list[BinarySensorEntity] = []
        for hp_hash in coordinator.data.snapshots:
            if hp_hash not in known_snapshots:
                known_snapshots.add(hp_hash)
                new_entities.extend(
                    TngAirBinarySensor(coordinator, hp_hash, description)
                    for description in BINARY_SENSORS
                )
                new_entities.append(TngAirPendingBinarySensor(coordinator, hp_hash))
                new_entities.append(TngAirAnomalyBinarySensor(coordinator, hp_hash))

        for hp_hash in coordinator.data.local_telemetry:
            if hp_hash not in known_local:
                known_local.add(hp_hash)
                new_entities.append(
                    TngAirCompressorRunningBinarySensor(coordinator, hp_hash)
                )
                new_entities.append(
                    TngAirThreeWayValveBinarySensor(coordinator, hp_hash)
                )
                new_entities.append(
                    TngAirHousePumpBinarySensor(coordinator, hp_hash)
                )
                new_entities.append(
                    TngAirDefrostBinarySensor(coordinator, hp_hash)
                )

        if new_entities:
            async_add_entities(new_entities)

    _async_add_for_new_pumps()
    entry.async_on_unload(coordinator.async_add_listener(_async_add_for_new_pumps))


class TngAirBinarySensor(TngAirEntity, BinarySensorEntity):
    """A single TnG-Air on/off state."""

    entity_description: TngAirBinaryDescription

    def __init__(self, coordinator, hp_hash, description) -> None:
        """Initialise the binary sensor."""
        super().__init__(coordinator, hp_hash)
        self.entity_description = description
        self._attr_unique_id = f"{hp_hash}_{description.key}"

    @property
    def is_on(self) -> bool | None:
        """Return the current boolean state from the snapshot."""
        snap = self.snapshot
        return self.entity_description.value_fn(snap) if snap else None


class TngAirAnomalyBinarySensor(TngAirEntity, BinarySensorEntity):
    """Diagnostic problem sensor flagging stale data, short-cycling, low ΔT, or room drop."""

    _attr_translation_key = "pump_anomaly"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator, hp_hash: str) -> None:
        """Initialise the anomaly binary sensor."""
        super().__init__(coordinator, hp_hash)
        self._attr_unique_id = f"{hp_hash}_pump_anomaly"

    def _effective(self) -> dict[str, Any]:
        info = self.coordinator.get_anomalies(self._hp_hash)
        anomalies = list(info.get("anomalies", []))
        details = dict(info.get("details", {}))
        snap = self.snapshot
        if (
            self.coordinator.is_local_mode
            and snap is not None
            and snap.last_data is not None
        ):
            age_s = (dt_util.utcnow() - snap.last_data).total_seconds()
            if age_s > 600.0 and "data_stale" not in anomalies:
                anomalies.append("data_stale")
                details["data_stale_minutes"] = round(age_s / 60.0, 1)
        return {
            "active": bool(anomalies),
            "anomalies": anomalies,
            "details": details,
        }

    @property
    def is_on(self) -> bool:
        """True when any operational anomaly is active."""
        return bool(self._effective()["active"])

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose active anomaly codes and diagnostic details."""
        eff = self._effective()
        return {
            "anomalies": eff["anomalies"],
            "details": eff["details"],
        }


class TngAirPendingBinarySensor(TngAirEntity, BinarySensorEntity):
    """On while a change is awaiting confirmation by the heat pump."""

    _attr_translation_key = "settings_pending"
    _attr_device_class = BinarySensorDeviceClass.RUNNING
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator, hp_hash: str) -> None:
        """Initialise the pending sensor."""
        super().__init__(coordinator, hp_hash)
        self._attr_unique_id = f"{hp_hash}_settings_pending"

    @property
    def is_on(self) -> bool:
        """True while any pending change is unconfirmed."""
        data = self.coordinator.data
        basic = data.basic_settings.get(self._hp_hash)
        if basic is not None and basic.pending:
            return True
        snap = self.snapshot
        thermostat_id = snap.raw.get("ThermostatId") if snap else None
        thermostat = data.thermostats.get(thermostat_id) if thermostat_id else None
        return bool(thermostat and thermostat.settings_pending)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose individual basic-settings, thermostat, and local queue sync details."""
        data = self.coordinator.data
        basic = data.basic_settings.get(self._hp_hash)
        snap = self.snapshot
        thermostat_id = snap.raw.get("ThermostatId") if snap else None
        thermostat = data.thermostats.get(thermostat_id) if thermostat_id else None
        sync_info = self.coordinator.get_local_sync_info(self._hp_hash)
        attrs: dict[str, Any] = {
            "basic_settings_pending": bool(basic and basic.pending),
            "thermostat_pending": bool(thermostat and thermostat.settings_pending),
            "sync_state": sync_info["sync_state"],
        }
        if sync_info["next_sync_at"] is not None:
            attrs["next_sync_at"] = sync_info["next_sync_at"]
        if sync_info["has_queued_followup"]:
            attrs["has_queued_followup"] = True
        if sync_info["pending_changes"]:
            attrs["pending_changes"] = sync_info["pending_changes"]
        return attrs


class TngAirCompressorRunningBinarySensor(TngAirEntity, BinarySensorEntity):
    """True when the outdoor compressor is running (local/hybrid binary telemetry)."""

    _attr_translation_key = "compressor_running"
    _attr_device_class = BinarySensorDeviceClass.RUNNING
    _attr_icon = "mdi:fan"

    def __init__(self, coordinator, hp_hash: str) -> None:
        """Initialise the compressor running sensor."""
        super().__init__(coordinator, hp_hash)
        self._attr_unique_id = f"{hp_hash}_compressor_running"

    @property
    def is_on(self) -> bool | None:
        """True when compressor frequency > 0."""
        telemetry = (
            self.coordinator.data.local_telemetry.get(self._hp_hash)
            if self.coordinator.data
            else None
        )
        return telemetry.compressor_freq > 0 if telemetry else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose compressor frequency and boiler demand flag."""
        telemetry = (
            self.coordinator.data.local_telemetry.get(self._hp_hash)
            if self.coordinator.data
            else None
        )
        if telemetry is None:
            return {}
        return {
            "compressor_frequency": telemetry.compressor_freq_hz,
            "compressor_raw": telemetry.compressor_freq,
            "primary_pump_active": telemetry.primary_pump_active,
            "house_pump_active": telemetry.house_pump_active,
            "boiler_demand": telemetry.boiler_demand,
            "three_way_valve_boiler": telemetry.three_way_valve_boiler,
            "defrost_active": telemetry.defrost_active,
        }


class TngAirThreeWayValveBinarySensor(TngAirEntity, BinarySensorEntity):
    """True when the 3-way valve is switched to DHW boiler (plain[3] bits 0x14)."""

    _attr_translation_key = "three_way_valve_boiler"
    _attr_icon = "mdi:valve"

    def __init__(self, coordinator, hp_hash: str) -> None:
        """Initialise the 3-way valve binary sensor."""
        super().__init__(coordinator, hp_hash)
        self._attr_unique_id = f"{hp_hash}_three_way_valve_boiler"

    @property
    def is_on(self) -> bool | None:
        """True when the 3-way valve is routing flow to the DHW boiler."""
        telemetry = (
            self.coordinator.data.local_telemetry.get(self._hp_hash)
            if self.coordinator.data
            else None
        )
        return telemetry.three_way_valve_boiler if telemetry else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose symbolic valve position and raw status byte."""
        telemetry = (
            self.coordinator.data.local_telemetry.get(self._hp_hash)
            if self.coordinator.data
            else None
        )
        if telemetry is None:
            return {}
        return {
            "position": "boiler" if telemetry.three_way_valve_boiler else "heating",
            "status_byte": f"0x{telemetry.status_byte:02X}",
        }


class TngAirHousePumpBinarySensor(TngAirEntity, BinarySensorEntity):
    """True when the house heating circulation pump / thermostat demand bit is ON."""

    _attr_translation_key = "house_pump"
    _attr_device_class = BinarySensorDeviceClass.RUNNING
    _attr_icon = "mdi:pump"

    def __init__(self, coordinator, hp_hash: str) -> None:
        """Initialise the house circulation pump binary sensor."""
        super().__init__(coordinator, hp_hash)
        self._attr_unique_id = f"{hp_hash}_house_pump"

    @property
    def is_on(self) -> bool | None:
        """True when ``plain[3]`` bit1 (0x02) indicates active house circulation."""
        telemetry = (
            self.coordinator.data.local_telemetry.get(self._hp_hash)
            if self.coordinator.data
            else None
        )
        return telemetry.house_pump_active if telemetry else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose primary pump flag and raw status byte."""
        telemetry = (
            self.coordinator.data.local_telemetry.get(self._hp_hash)
            if self.coordinator.data
            else None
        )
        if telemetry is None:
            return {}
        return {
            "primary_pump_active": telemetry.primary_pump_active,
            "status_byte": f"0x{telemetry.status_byte:02X}",
        }


class TngAirDefrostBinarySensor(TngAirEntity, BinarySensorEntity):
    """True during reverse-cycle outdoor defrost (high Hz with op_temp_4 < op_temp_1)."""

    _attr_translation_key = "defrost_active"
    _attr_device_class = BinarySensorDeviceClass.RUNNING
    _attr_icon = "mdi:snowflake-melt"

    def __init__(self, coordinator, hp_hash: str) -> None:
        """Initialise the outdoor unit defrost binary sensor."""
        super().__init__(coordinator, hp_hash)
        self._attr_unique_id = f"{hp_hash}_defrost_active"

    @property
    def is_on(self) -> bool | None:
        """True when telemetry matches the reverse-cycle defrost thermal signature."""
        telemetry = (
            self.coordinator.data.local_telemetry.get(self._hp_hash)
            if self.coordinator.data
            else None
        )
        return telemetry.defrost_active if telemetry else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose the temperatures and compressor Hz used to detect defrost."""
        telemetry = (
            self.coordinator.data.local_telemetry.get(self._hp_hash)
            if self.coordinator.data
            else None
        )
        if telemetry is None:
            return {}
        return {
            "compressor_frequency": telemetry.compressor_freq_hz,
            "op_temp_1": telemetry.op_temp_1,
            "op_temp_4": telemetry.op_temp_4,
            "air_temperature": telemetry.air_temperature,
        }
