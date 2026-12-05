"""Select platform for TnG-Air (heating mode & equitherm curve selection)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import TngAirConfigEntry
from .api import BasicSettings
from .const import (
    EQUIT_CURVE_TO_OPTION,
    HEATING_MODE_TO_OPTION,
    OPTION_TO_EQUIT_CURVE,
    OPTION_TO_HEATING_MODE,
)
from .entity import TngAirEntity


@dataclass(frozen=True, kw_only=True)
class TngAirSelectDescription(SelectEntityDescription):
    """Select description: maps BasicSettings integer codes to option keys."""

    value_fn: Callable[[BasicSettings], int | None]
    value_to_option: dict[int, str]
    option_to_value: dict[str, int]
    write_key: str


SELECTS: tuple[TngAirSelectDescription, ...] = (
    TngAirSelectDescription(
        key="heating_mode",
        translation_key="heating_mode",
        icon="mdi:heating-coil",
        options=list(OPTION_TO_HEATING_MODE.keys()),
        value_fn=lambda s: s.heating_mode,
        value_to_option=HEATING_MODE_TO_OPTION,
        option_to_value=OPTION_TO_HEATING_MODE,
        write_key="heating_mode",
    ),
    TngAirSelectDescription(
        key="equitherm_curve",
        translation_key="equitherm_curve",
        icon="mdi:chart-bell-curve-cumulative",
        entity_category=EntityCategory.CONFIG,
        options=list(OPTION_TO_EQUIT_CURVE.keys()),
        value_fn=lambda s: s.equit_curve,
        value_to_option=EQUIT_CURVE_TO_OPTION,
        option_to_value=OPTION_TO_EQUIT_CURVE,
        write_key="equit_curve",
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TngAirConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up select entities and dynamically register newly discovered local pumps."""
    coordinator = entry.runtime_data
    known_basic: set[str] = set()

    @callback
    def _async_add_for_new_pumps() -> None:
        if not coordinator.data:
            return
        entities: list[SelectEntity] = []
        for hp_hash in coordinator.data.basic_settings:
            if hp_hash not in known_basic:
                known_basic.add(hp_hash)
                entities.extend(
                    TngAirSelect(coordinator, hp_hash, description)
                    for description in SELECTS
                )
        if entities:
            async_add_entities(entities)

    _async_add_for_new_pumps()
    entry.async_on_unload(coordinator.async_add_listener(_async_add_for_new_pumps))


class TngAirSelect(TngAirEntity, SelectEntity):
    """A select entity backed by BasicSettings."""

    entity_description: TngAirSelectDescription

    def __init__(self, coordinator, hp_hash: str, description: TngAirSelectDescription) -> None:
        """Initialise the select entity."""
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
    def current_option(self) -> str | None:
        """Return the currently selected option key."""
        settings = self._settings
        if settings is None:
            return None
        raw_val = self.entity_description.value_fn(settings)
        if raw_val is None:
            return None
        return self.entity_description.value_to_option.get(raw_val)

    async def async_select_option(self, option: str) -> None:
        """Write the selected option via fresh read-modify-write."""
        raw_val = self.entity_description.option_to_value[option]
        await self.coordinator.async_update_basic_settings(
            self._hp_hash, **{self.entity_description.write_key: raw_val}
        )
