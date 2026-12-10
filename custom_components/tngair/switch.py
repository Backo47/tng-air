"""Switch platform for TnG-Air (heating, boiler, pool, boosts, schedule, vacation)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import TngAirConfigEntry
from .api import BasicSettings, ThermostatSettings
from .entity import TngAirEntity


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
    TngAirSwitchDescription(
        key="heating_boost",
        translation_key="heating_boost",
        icon="mdi:fire",
        value_fn=lambda s: s.heating_boost,
        write_key="heating_boost",
    ),
    TngAirSwitchDescription(
        key="boiler_boost",
        translation_key="boiler_boost",
        icon="mdi:water-boiler-alert",
        value_fn=lambda s: s.boiler_boost,
        write_key="boiler_boost",
    ),
    TngAirSwitchDescription(
        key="pool_boost",
        translation_key="pool_boost",
        icon="mdi:pool-thermometer",
        value_fn=lambda s: s.pool_boost,
        write_key="pool_boost",
    ),
    TngAirSwitchDescription(
        key="acc_secure",
        translation_key="acc_secure",
        icon="mdi:shield-check",
        entity_category=EntityCategory.CONFIG,
        value_fn=lambda s: s.acc_secure,
        write_key="acc_secure",
    ),
    TngAirSwitchDescription(
        key="emergency_mode",
        translation_key="emergency_mode",
        icon="mdi:alert-octagon",
        entity_category=EntityCategory.CONFIG,
        value_fn=lambda s: s.emergency_mode,
        write_key="emergency_mode",
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TngAirConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up on/off switches and dynamically register newly discovered local pumps."""
    coordinator = entry.runtime_data
    known_basic: set[str] = set()
    known_snapshots: set[str] = set()

    @callback
    def _async_add_for_new_pumps() -> None:
        if not coordinator.data:
            return
        entities: list[SwitchEntity] = []
        for hp_hash in coordinator.data.basic_settings:
            if hp_hash not in known_basic:
                known_basic.add(hp_hash)
                entities.extend(
                    TngAirSwitch(coordinator, hp_hash, description)
                    for description in SWITCHES
                )
        for hp_hash, snap in coordinator.data.snapshots.items():
            if hp_hash not in known_snapshots:
                known_snapshots.add(hp_hash)
                thermostat_id = snap.raw.get("ThermostatId")
                if thermostat_id:
                    entities.append(
                        TngAirDayNightScheduleSwitch(
                            coordinator, hp_hash, thermostat_id
                        )
                    )
                entities.append(TngAirVacationSwitch(coordinator, hp_hash))
                entities.append(TngAirVacationBoilerOffSwitch(coordinator, hp_hash))
                entities.append(TngAirAdaptiveSwitch(coordinator, hp_hash))
                entities.append(TngAirEnergySwitch(coordinator, hp_hash))
        if entities:
            async_add_entities(entities)

    _async_add_for_new_pumps()
    entry.async_on_unload(coordinator.async_add_listener(_async_add_for_new_pumps))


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
        """Fresh read-modify-write the single field this switch owns."""
        await self.coordinator.async_update_basic_settings(
            self._hp_hash, **{self.entity_description.write_key: value}
        )


class TngAirDayNightScheduleSwitch(TngAirEntity, SwitchEntity):
    """Enable/disable the weekly Day/Night thermostat schedule."""

    _attr_translation_key = "day_night_schedule"
    _attr_icon = "mdi:calendar-clock"

    def __init__(self, coordinator, hp_hash: str, thermostat_id: int) -> None:
        """Initialise the schedule switch."""
        super().__init__(coordinator, hp_hash)
        self._thermostat_id = thermostat_id
        self._attr_unique_id = f"{hp_hash}_day_night_schedule"

    @property
    def _thermostat(self) -> ThermostatSettings | None:
        return self.coordinator.data.thermostats.get(self._thermostat_id)

    @property
    def available(self) -> bool:
        return super().available and self._thermostat is not None

    @property
    def is_on(self) -> bool | None:
        thermostat = self._thermostat
        return thermostat.day_night_enabled if thermostat else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_update_thermostat(
            self._hp_hash, self._thermostat_id, day_night_enabled=True
        )

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_update_thermostat(
            self._hp_hash, self._thermostat_id, day_night_enabled=False
        )


class TngAirVacationSwitch(TngAirEntity, SwitchEntity):
    """Toggle Vacation mode (setback room temperature + optional boiler off)."""

    _attr_translation_key = "vacation_mode"
    _attr_icon = "mdi:airplane"

    def __init__(self, coordinator, hp_hash: str) -> None:
        """Initialise the vacation switch."""
        super().__init__(coordinator, hp_hash)
        self._attr_unique_id = f"{hp_hash}_vacation_mode"

    @property
    def is_on(self) -> bool:
        return self.coordinator.get_vacation_state(self._hp_hash).active

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_vacation_mode(self._hp_hash, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_vacation_mode(self._hp_hash, False)


class TngAirVacationBoilerOffSwitch(TngAirEntity, SwitchEntity):
    """Configure whether Vacation mode also disables domestic hot water heating."""

    _attr_translation_key = "vacation_boiler_off"
    _attr_icon = "mdi:water-boiler-off"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator, hp_hash: str) -> None:
        """Initialise the vacation boiler-off option switch."""
        super().__init__(coordinator, hp_hash)
        self._attr_unique_id = f"{hp_hash}_vacation_boiler_off"

    @property
    def is_on(self) -> bool:
        return self.coordinator.get_vacation_state(self._hp_hash).turn_off_boiler

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_vacation_boiler_off(self._hp_hash, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_vacation_boiler_off(self._hp_hash, False)


class TngAirAdaptiveSwitch(TngAirEntity, SwitchEntity):
    """Enable/disable self-learning adaptive equitherm water temperature control."""

    _attr_translation_key = "adaptive_equitherm"
    _attr_icon = "mdi:thermostat-auto"

    def __init__(self, coordinator, hp_hash: str) -> None:
        """Initialise the adaptive equitherm switch."""
        super().__init__(coordinator, hp_hash)
        self._attr_unique_id = f"{hp_hash}_adaptive_equitherm"

    @property
    def is_on(self) -> bool:
        return self.coordinator.get_adaptive_state(self._hp_hash).enabled

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        state = self.coordinator.get_adaptive_state(self._hp_hash)
        decision = self.coordinator.get_adaptive_decision(self._hp_hash)
        return {
            "status": decision.status if decision else ("active" if state.enabled else "disabled"),
            "applied_offset": state.last_applied_offset or 0,
            "baseline_curve": state.baseline_curve,
            "learned_buckets_count": len(state.learned_buckets),
        }

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_adaptive_enabled(self._hp_hash, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_adaptive_enabled(self._hp_hash, False)


class TngAirEnergySwitch(TngAirEntity, SwitchEntity):
    """Enable/disable PV (FVE) surplus, sunny-day boiler deferral, and HDO optimization."""

    _attr_translation_key = "energy_optimization"
    _attr_icon = "mdi:solar-power-variant"

    def __init__(self, coordinator, hp_hash: str) -> None:
        """Initialise the FVE/HDO optimization switch."""
        super().__init__(coordinator, hp_hash)
        self._attr_unique_id = f"{hp_hash}_energy_optimization"

    @property
    def is_on(self) -> bool:
        return self.coordinator.get_energy_state(self._hp_hash).enabled

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        state = self.coordinator.get_energy_state(self._hp_hash)
        decision = self.coordinator.get_energy_decision(self._hp_hash)
        return {
            "mode": decision.mode if decision else ("normal" if state.enabled else "disabled"),
            "baseline_boiler_temp": state.baseline_boiler_temp,
            "solar_active": state.solar_active,
        }

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_energy_enabled(self._hp_hash, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_energy_enabled(self._hp_hash, False)
