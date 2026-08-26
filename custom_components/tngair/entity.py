"""Shared base entity for TnG-Air."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import HeatPumpSnapshot
from .const import DOMAIN, MANUFACTURER
from .coordinator import TngAirCoordinator


class TngAirEntity(CoordinatorEntity[TngAirCoordinator]):
    """Base entity keyed by heat pump hash."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: TngAirCoordinator, hp_hash: str) -> None:
        """Bind the entity to one heat pump."""
        super().__init__(coordinator)
        self._hp_hash = hp_hash
        snapshot = self.snapshot
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, hp_hash)},
            manufacturer=MANUFACTURER,
            name=snapshot.description if snapshot else "TnG-Air",
            model=snapshot.description if snapshot else None,
        )

    @property
    def snapshot(self) -> HeatPumpSnapshot | None:
        """The current snapshot for this heat pump, if present."""
        return self.coordinator.data.snapshots.get(self._hp_hash)

    @property
    def available(self) -> bool:
        """Available when the coordinator has fresh, non-stale data."""
        snap = self.snapshot
        return super().available and snap is not None and not snap.no_data
