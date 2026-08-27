"""Number platform for TnG-Air (heating water / boiler / pool setpoints)."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntity,
    NumberEntityDescription,
    NumberMode,
)
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import TngAirConfigEntry
from .api import BasicSettings, TngAirError, TngAirPendingError
from .entity import TngAirEntity

_LOGGER = logging.getLogger(__name__)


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
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TngAirConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up setpoint numbers for every pump whose config could be read."""
    coordinator = entry.runtime_data
    async_add_entities(
        TngAirNumber(coordinator, hp_hash, description)
        for hp_hash in coordinator.data.basic_settings
        for description in NUMBERS
    )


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
        """Read-modify-write the single setpoint this number owns."""
        settings = self._settings
        if settings is None:
            raise HomeAssistantError("heat pump config not loaded yet")
        try:
            await self.coordinator.client.async_set_basic_settings(
                settings, **{self.entity_description.write_key: int(value)}
            )
        except TngAirPendingError as err:
            raise HomeAssistantError(
                "Předchozí změna ještě nebyla potvrzena tepelným čerpadlem. "
                "Vyčkejte na potvrzení."
            ) from err
        except TngAirError as err:
            raise HomeAssistantError(f"could not write setpoint: {err}") from err
        await self.coordinator.async_request_refresh()
