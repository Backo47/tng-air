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
from homeassistant.const import UnitOfFrequency, UnitOfTemperature, UnitOfTime
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import TngAirConfigEntry
from .adaptive import (
    compute_compressor_health_summary,
    get_defrost_stats,
    recommend_calibrated_curve,
)
from .api import HeatPumpSnapshot, LocalTelemetry, interpolate_equitherm
from .const import EQUIT_CURVE_CUSTOM, EQUIT_CURVE_TO_OPTION
from .energy import ENERGY_MODES, parse_time_windows
from .entity import TngAirEntity

_TEMP_DELTA_DEVICE_CLASS = getattr(SensorDeviceClass, "TEMPERATURE_DELTA", None)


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
        key="delta_t",
        translation_key="delta_t",
        icon="mdi:thermometer-lines",
        device_class=_TEMP_DELTA_DEVICE_CLASS,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda t: round(t.op_temp_1 - t.op_temp_2, 1),
    ),
    TngAirLocalSensorDescription(
        key="compressor_frequency",
        translation_key="compressor_frequency",
        icon="mdi:engine",
        device_class=SensorDeviceClass.FREQUENCY,
        native_unit_of_measurement=UnitOfFrequency.HERTZ,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda t: t.compressor_freq_hz,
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
                new_entities.append(TngAirAdaptiveOffsetSensor(coordinator, hp_hash))
                new_entities.append(TngAirEnergyStateSensor(coordinator, hp_hash))
                new_entities.append(TngAirOperatingStateSensor(coordinator, hp_hash))
                new_entities.append(TngAirLastDataSensor(coordinator, hp_hash))

        for hp_hash in coordinator.data.local_telemetry:
            if hp_hash not in known_local:
                known_local.add(hp_hash)
                new_entities.extend(
                    TngAirLocalSensor(coordinator, hp_hash, description)
                    for description in LOCAL_SENSORS
                )
                new_entities.append(TngAirStatusFlagsSensor(coordinator, hp_hash))
                new_entities.append(
                    TngAirCompressorHealthSensor(coordinator, hp_hash)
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


OPERATING_STATES: list[str] = [
    "off",
    "idle",
    "heating",
    "boiler",
    "heating_and_boiler",
    "defrost",
    "vacation",
]


class TngAirOperatingStateSensor(TngAirEntity, SensorEntity):
    """High-level operating state of the heat pump (off/idle/heating/boiler/vacation)."""

    _attr_translation_key = "operating_state"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = OPERATING_STATES
    _attr_icon = "mdi:state-machine"

    def __init__(self, coordinator, hp_hash: str) -> None:
        """Initialise the operating state sensor."""
        super().__init__(coordinator, hp_hash)
        self._attr_unique_id = f"{hp_hash}_operating_state"

    @property
    def native_value(self) -> str | None:
        """Return the current operating mode derived from live telemetry or snapshot."""
        snap = self.snapshot
        if snap is None:
            return None

        vacation = self.coordinator.get_vacation_state(self._hp_hash)
        if vacation.active:
            return "vacation"

        data = self.coordinator.data
        basic = data.basic_settings.get(self._hp_hash) if data else None
        telemetry = data.local_telemetry.get(self._hp_hash) if data else None

        heating_enabled = basic.heating_on if basic is not None else snap.heating_on
        boiler_enabled = basic.boiler_on if basic is not None else snap.boiler_on
        if not heating_enabled and not boiler_enabled:
            return "off"

        if telemetry is not None:
            if telemetry.defrost_active:
                return "defrost"
            comp_running = telemetry.compressor_freq > 0
            heating_boiler_now = comp_running and telemetry.three_way_valve_boiler
            heating_house_now = heating_enabled and telemetry.house_pump_active
            if heating_boiler_now and heating_house_now:
                return "heating_and_boiler"
            if heating_boiler_now:
                return "boiler"
            if comp_running and heating_enabled:
                return "heating"
            return "idle"

        if snap.heating_on and snap.boiler_on:
            return "heating_and_boiler"
        if snap.heating_on:
            return "heating"
        if snap.boiler_on:
            return "boiler"
        return "idle"


class TngAirStatusFlagsSensor(TngAirEntity, SensorEntity):
    """Diagnostic bitmask sensor exposing raw pump status/relay byte ``plain[3]``."""

    _attr_translation_key = "status_flags"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:chip"

    def __init__(self, coordinator, hp_hash: str) -> None:
        """Initialise the status flags diagnostic sensor."""
        super().__init__(coordinator, hp_hash)
        self._attr_unique_id = f"{hp_hash}_status_flags"

    @property
    def _telemetry(self) -> LocalTelemetry | None:
        return (
            self.coordinator.data.local_telemetry.get(self._hp_hash)
            if self.coordinator.data
            else None
        )

    @property
    def native_value(self) -> str | None:
        """Hex representation of ``plain[3]`` (e.g. ``0x0B``) so HA records every flip."""
        telemetry = self._telemetry
        return f"0x{telemetry.status_byte:02X}" if telemetry is not None else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose individual bits (bit0..bit7) and header bytes for live analysis."""
        telemetry = self._telemetry
        if telemetry is None:
            return {}
        b3 = telemetry.status_byte
        return {
            "raw_int": b3,
            "binary": f"{b3:08b}",
            **{f"bit{i}": bool((b3 >> i) & 1) for i in range(8)},
            "heat_byte": f"0x{telemetry.heat_byte:02X}",
            "boiler_byte": f"0x{telemetry.boiler_byte:02X}",
            "header_b1_b6": telemetry.header_bytes.hex(),
            "primary_pump_active": telemetry.primary_pump_active,
            "house_pump_active": telemetry.house_pump_active,
            "three_way_valve_boiler": telemetry.three_way_valve_boiler,
            "defrost_active": telemetry.defrost_active,
        }


class TngAirCompressorHealthSensor(TngAirEntity, SensorEntity):
    """Diagnostic sensor tracking compressor starts, average cycle duration & defrosts."""

    _attr_translation_key = "compressor_starts_24h"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:counter"

    def __init__(self, coordinator, hp_hash: str) -> None:
        """Initialise the compressor health diagnostic sensor."""
        super().__init__(coordinator, hp_hash)
        self._attr_unique_id = f"{hp_hash}_compressor_starts_24h"

    @property
    def _summary(self) -> dict[str, Any]:
        import time as _time

        now_ts = _time.time()
        state = self.coordinator.get_adaptive_state(self._hp_hash)
        summary = compute_compressor_health_summary(state.compressor_health, now_ts)
        d3, _, d24 = get_defrost_stats(state, now_ts)
        summary["defrost_count_3h"] = d3
        summary["defrost_count_24h"] = d24
        return summary

    @property
    def native_value(self) -> int:
        """Number of completed compressor cycles in the last 24 hours."""
        return int(self._summary["starts_24h"])

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose short-cycling indicator, average cycle length, ΔT and defrost counts."""
        return self._summary


class TngAirAdaptiveOffsetSensor(TngAirEntity, SensorEntity):
    """Current parallel shift (°C) applied by the adaptive equitherm controller."""

    _attr_translation_key = "adaptive_water_offset"
    _attr_device_class = _TEMP_DELTA_DEVICE_CLASS
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 1
    _attr_icon = "mdi:tune-vertical"

    def __init__(self, coordinator, hp_hash: str) -> None:
        """Initialise the adaptive water offset sensor."""
        super().__init__(coordinator, hp_hash)
        self._attr_unique_id = f"{hp_hash}_adaptive_water_offset"

    @property
    def native_value(self) -> float:
        """Return the current applied curve shift in °C (0.0 when disabled)."""
        state = self.coordinator.get_adaptive_state(self._hp_hash)
        if not state.enabled:
            return 0.0
        decision = self.coordinator.get_adaptive_decision(self._hp_hash)
        if decision is not None:
            return float(decision.applied_offset)
        return float(state.last_applied_offset or 0)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose full transparent breakdown of every adaptive control layer."""
        state = self.coordinator.get_adaptive_state(self._hp_hash)
        decision = self.coordinator.get_adaptive_decision(self._hp_hash)
        learned_map = {
            key: round(bucket.offset, 2)
            for key, bucket in sorted(state.learned_buckets.items())
        }
        cfg = self.coordinator.get_adaptive_config()
        recommended_curve = recommend_calibrated_curve(
            state.baseline_curve,
            state.learned_buckets,
            min_water_temp=cfg.min_water_temp,
            max_water_temp=cfg.max_water_temp,
        )
        attrs: dict[str, Any] = {
            "enabled": state.enabled,
            "status": decision.status if decision else ("active" if state.enabled else "disabled"),
            "baseline_curve": state.baseline_curve,
            "recommended_curve": recommended_curve,
            "room_temp_aggregation": cfg.room_temp_aggregation,
            "room_temp_sensors_used": self.coordinator.get_room_sensors_used(self._hp_hash),
            "learned_buckets_count": len(state.learned_buckets),
            "learned_buckets": learned_map,
        }
        if decision is not None:
            attrs.update(
                {
                    "total_offset": decision.total_offset,
                    "applied_offset": decision.applied_offset,
                    "base_water_temp": decision.base_water_temp,
                    "effective_water_temp": decision.effective_water_temp,
                    "p_term": decision.p_term,
                    "i_term": decision.i_term,
                    "humidity_term": decision.humidity_term,
                    "weather_term": decision.weather_term,
                    "forecast_term": decision.forecast_term,
                    "learned_term": decision.learned_term,
                    "energy_term": decision.energy_term,
                    "bucket_key": decision.bucket_key,
                    "room_temp": decision.room_temp,
                    "target_room_temp": decision.target_room_temp,
                    "outdoor_temp": decision.outdoor_temp,
                    "outdoor_humidity": decision.outdoor_humidity,
                    "weather_condition": decision.weather_condition,
                    "wind_speed_kmh": decision.wind_speed_kmh,
                    "forecast_delta_c": decision.forecast_delta_c,
                    "defrost_count_3h": decision.defrost_count_3h,
                    "defrost_count_24h": decision.defrost_count_24h,
                    "short_cycling_damped": decision.short_cycling_damped,
                }
            )
        return attrs


class TngAirEnergyStateSensor(TngAirEntity, SensorEntity):
    """Current operating mode of the PV (FVE) + HDO energy optimizer."""

    _attr_translation_key = "energy_optimization_state"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = ENERGY_MODES
    _attr_icon = "mdi:solar-power"

    def __init__(self, coordinator, hp_hash: str) -> None:
        """Initialise the energy optimization state sensor."""
        super().__init__(coordinator, hp_hash)
        self._attr_unique_id = f"{hp_hash}_energy_optimization_state"

    @property
    def native_value(self) -> str:
        """Return the active energy optimization mode."""
        state = self.coordinator.get_energy_state(self._hp_hash)
        if not state.enabled:
            return "disabled"
        decision = self.coordinator.get_energy_decision(self._hp_hash)
        return decision.mode if decision is not None else "normal"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose live PV surplus, HDO tariff, forecast, and boiler target details."""
        state = self.coordinator.get_energy_state(self._hp_hash)
        decision = self.coordinator.get_energy_decision(self._hp_hash)
        cfg = self.coordinator.get_energy_config()
        hdo_configured = bool(cfg.hdo_entity or parse_time_windows(cfg.hdo_vt_schedule))
        attrs: dict[str, Any] = {
            "enabled": state.enabled,
            "baseline_boiler_temp": state.baseline_boiler_temp,
            "solar_active": state.solar_active,
            "paused_boiler": state.paused_boiler_by_energy,
            "paused_heating": state.paused_heating_by_energy,
            "hdo_configured": hdo_configured,
            "defer_enabled": cfg.defer_enabled,
            "defer_start_hour": cfg.defer_start_hour,
            "defer_fallback_hour": cfg.defer_fallback_hour,
            "eco_boiler_temp": cfg.eco_boiler_temp,
            "night_dhw_enabled": cfg.night_dhw_mode != "off" or cfg.night_dhw_enabled,
            "night_dhw_mode": cfg.night_dhw_mode,
            "midday_boiler_enabled": cfg.midday_boiler_enabled,
            "vt_boiler_off": cfg.vt_boiler_off,
            "vt_heating_pause": cfg.vt_heating_pause,
            "vt_battery_bypass_soc": cfg.vt_battery_bypass_soc,
            "heating_offset_applied": bool(
                self.coordinator.get_adaptive_state(self._hp_hash).enabled
            ),
        }
        if decision is not None:
            attrs.update(
                {
                    "heating_offset": decision.heating_offset,
                    "target_boiler_temp": decision.target_boiler_temp,
                    "grid_export_w": decision.grid_export_w,
                    "pv_power_w": decision.pv_power_w,
                    "battery_soc": decision.battery_soc,
                    "is_high_tariff": decision.is_high_tariff,
                    "battery_vt_bypass": decision.battery_vt_bypass,
                    "vt_pause_blocked_reason": decision.vt_pause_blocked_reason,
                    "sunny_day_expected": decision.sunny_day_expected,
                    "night_dhw_mode": decision.night_dhw_mode,
                    "night_dhw_active": decision.night_dhw_active,
                    "night_dhw_end_hour": decision.night_dhw_end_hour,
                    "night_dhw_end_time": decision.night_dhw_end_time,
                    "night_dhw_window_weekday": decision.night_dhw_window_weekday,
                    "night_dhw_window_weekend": decision.night_dhw_window_weekend,
                    "night_dhw_learned": decision.night_dhw_learned,
                    "night_dhw_days": decision.night_dhw_days,
                    "night_dhw_draws_weekday": decision.night_dhw_draws_weekday,
                    "night_dhw_draws_weekend": decision.night_dhw_draws_weekend,
                    "effective_vt_bypass_soc": decision.effective_vt_bypass_soc,
                    "effective_pre_vt_boost": decision.effective_pre_vt_boost,
                    "learned_cooling_rate_c_per_h": decision.learned_cooling_rate_c_per_h,
                    "dhw_heat_rate_c_per_min": decision.dhw_heat_rate_c_per_min,
                    "night_dhw_lead_min": decision.night_dhw_lead_min,
                    "midday_dynamic_hours": decision.midday_dynamic_hours,
                    "defer_reason": decision.defer_reason,
                    "pv_forecast_target_kwh": decision.pv_forecast_target_kwh,
                    "pv_forecast_net_kwh": decision.pv_forecast_net_kwh,
                    "legionella_active": decision.legionella_active,
                    "legionella_due": decision.legionella_due,
                    "legionella_abort_reason": decision.legionella_abort_reason,
                    "days_since_legionella": decision.days_since_legionella,
                    "summer_standby_active": decision.summer_standby_active,
                    "outdoor_avg_24h": decision.outdoor_avg_24h,
                }
            )
        return attrs
