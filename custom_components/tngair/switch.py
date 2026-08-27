"""Switch platform for TnG-Air (heating / boiler / pool on-off)."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.switch import (
    SwitchEntity,
    SwitchEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import TngAirConfigEntry
from .api import BasicSettings, TngAirError, TngAirPendingError
from .entity import TngAirEntity

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True, kw_only=True)
class TngAirSwitchDescription(SwitchEntityDescription):
    """Switch description: how to read state and which field to write."""

    value_fn: Callable[[BasicSettings], bool]
    write_key: str  # keyword for BasicSettings.to_write_body / async_set_basic_settings


SWITCHES: tuple[TngAirSwitchDescription, ...] = (
    TngAirSwitchDescription(
        key="heating",
        translation_key="heating",
        icon="mdi:radiator",
        value_fn=lambda s: s.heating_on,
        write_key="heating_on",
    ),
    TngAirSwitchDescription(
        key="boiler",
        translation_key="boiler",
        icon="mdi:water-boiler",
        value_fn=lambda s: s.boiler_on,
        write_key="boiler_on",
    ),
    TngAirSwitchDescription(
        key="pool",
        translation_key="pool",
        icon="mdi:pool",
        value_fn=lambda s: s.pool_on,
        write_key="pool_on",
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TngAirConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up on/off switches for every pump whose config could be read."""
    coordinator = entry.runtime_data
    async_add_entities(
        TngAirSwitch(coordinator, hp_hash, description)
        for hp_hash in coordinator.data.basic_settings
        for description in SWITCHES
    )


class TngAirSwitch(TngAirEntity, SwitchEntity):
    """An on/off toggle backed by the full-config write endpoint."""

    entity_description: TngAirSwitchDescription

    def __init__(self, coordinator, hp_hash, description) -> None:
        """Initialise the switch."""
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
    def is_on(self) -> bool | None:
        """Whether this function is currently on."""
        settings = self._settings
        return self.entity_description.value_fn(settings) if settings else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the function on."""
        await self._write(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the function off."""
        await self._write(False)

    async def _write(self, value: bool) -> None:
        """Read-modify-write the single field this switch owns."""
        settings = self._settings
        if settings is None:
            raise HomeAssistantError("heat pump config not loaded yet")
        try:
            await self.coordinator.client.async_set_basic_settings(
                settings, **{self.entity_description.write_key: value}
            )
        except TngAirPendingError as err:
            raise HomeAssistantError(
                "Předchozí změna ještě nebyla potvrzena tepelným čerpadlem. "
                "Vyčkejte na potvrzení."
            ) from err
        except TngAirError as err:
            raise HomeAssistantError(f"could not write setting: {err}") from err
        await self.coordinator.async_request_refresh()
