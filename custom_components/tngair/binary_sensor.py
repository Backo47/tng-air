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
from homeassistant.helpers.entity import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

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
    """Set up TnG-Air binary sensors for every heat pump on the account."""
    coordinator = entry.runtime_data
    entities: list[BinarySensorEntity] = [
        TngAirBinarySensor(coordinator, hp_hash, description)
        for hp_hash in coordinator.data.snapshots
        for description in BINARY_SENSORS
    ]
    entities.extend(
        TngAirPendingBinarySensor(coordinator, hp_hash)
        for hp_hash in coordinator.data.snapshots
    )
    async_add_entities(entities)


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


class TngAirPendingBinarySensor(TngAirEntity, BinarySensorEntity):
    """On while a change is awaiting confirmation by the heat pump.

    Combines the basic-config and thermostat pending flags so automations can
    wait for the pump to confirm before issuing the next change -- the same
    lock the web UI enforces.
    """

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
        """Expose individual basic-settings and thermostat pending flags."""
        data = self.coordinator.data
        basic = data.basic_settings.get(self._hp_hash)
        snap = self.snapshot
        thermostat_id = snap.raw.get("ThermostatId") if snap else None
        thermostat = data.thermostats.get(thermostat_id) if thermostat_id else None
        return {
            "basic_settings_pending": bool(basic and basic.pending),
            "thermostat_pending": bool(thermostat and thermostat.settings_pending),
        }
