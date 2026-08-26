"""Binary sensor platform for TnG-Air."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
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
    async_add_entities(
        TngAirBinarySensor(coordinator, hp_hash, description)
        for hp_hash in coordinator.data.snapshots
        for description in BINARY_SENSORS
    )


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
