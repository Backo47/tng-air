"""Diagnostics support for TnG-Air (anonymized one-click export from HA UI)."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .adaptive import compute_compressor_health_summary, get_defrost_stats, recommend_calibrated_curve
import time

TO_REDACT = {
    "username",
    "password",
    "mac",
    "device_id",
    "heat_pump_hash",
    "cloud_ip",
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    """Return anonymized diagnostics for a TnG-Air config entry."""
    coordinator = entry.runtime_data
    now_ts = time.time()
    data = coordinator.data

    pumps: dict[str, Any] = {}
    hp_hashes = list(data.snapshots.keys()) if data else []
    ad_cfg = coordinator.get_adaptive_config()

    for idx, hp_hash in enumerate(hp_hashes, start=1):
        label = f"pump_{idx}"
        snap = data.snapshots.get(hp_hash) if data else None
        basic = data.basic_settings.get(hp_hash) if data else None
        tel = data.local_telemetry.get(hp_hash) if data else None

        ad_state = coordinator.get_adaptive_state(hp_hash)
        ad_dec = coordinator.get_adaptive_decision(hp_hash)
        en_state = coordinator.get_energy_state(hp_hash)
        en_dec = coordinator.get_energy_decision(hp_hash)
        vac_state = coordinator.get_vacation_state(hp_hash)

        health = compute_compressor_health_summary(ad_state.compressor_health, now_ts)
        d3, _, d24 = get_defrost_stats(ad_state, now_ts)
        health["defrost_count_3h"] = d3
        health["defrost_count_24h"] = d24

        pumps[label] = {
            "snapshot": {
                "description": snap.description if snap else None,
                "air_temperature": snap.air_temperature if snap else None,
                "room_temperature": snap.room_temperature if snap else None,
                "heating_water_temp": snap.current_heating_water_temp if snap else None,
                "boiler_temp": snap.current_boiler_temp if snap else None,
                "accumulation_temp": snap.current_accumulation_temp if snap else None,
                "heating_on": snap.heating_on if snap else None,
                "boiler_on": snap.boiler_on if snap else None,
                "mode_equitherm": snap.mode_equitherm if snap else None,
                "last_data": snap.last_data.isoformat() if snap and snap.last_data else None,
            },
            "basic": {
                "heating_on": basic.heating_on if basic else None,
                "boiler_on": basic.boiler_on if basic else None,
                "heating_mode": basic.heating_mode if basic else None,
                "equit_curve": basic.equit_curve if basic else None,
                "boiler_temp": basic.boiler_temp if basic else None,
                "pending": basic.pending if basic else None,
            },
            "local_telemetry": (
                {
                    "compressor_freq_hz": tel.compressor_freq_hz,
                    "op_temp_1": tel.op_temp_1,
                    "op_temp_2": tel.op_temp_2,
                    "op_temp_3": tel.op_temp_3,
                    "op_temp_4": tel.op_temp_4,
                    "delta_t": round(tel.op_temp_1 - tel.op_temp_2, 1),
                    "status_byte": f"0x{tel.status_byte:02X}",
                    "three_way_valve_boiler": tel.three_way_valve_boiler,
                    "house_pump_active": tel.house_pump_active,
                    "defrost_active": tel.defrost_active,
                    "uptime_minutes": tel.uptime_minutes,
                }
                if tel is not None
                else None
            ),
            "adaptive": {
                "state": ad_state.to_dict(),
                "decision": asdict(ad_dec) if ad_dec is not None else None,
                "recommended_curve": recommend_calibrated_curve(
                    ad_state.baseline_curve,
                    ad_state.learned_buckets,
                    min_water_temp=ad_cfg.min_water_temp,
                    max_water_temp=ad_cfg.max_water_temp,
                ),
                "room_temp_sensors_used": coordinator.get_room_sensors_used(hp_hash),
            },
            "energy": {
                "state": en_state.to_dict(),
                "decision": asdict(en_dec) if en_dec is not None else None,
            },
            "vacation": vac_state.to_dict(),
            "compressor_health": health,
            "anomalies": coordinator.get_anomalies(hp_hash),
        }

    return {
        "entry": {
            "connection_mode": coordinator.connection_mode,
            "data": async_redact_data(dict(entry.data), TO_REDACT),
            "options": async_redact_data(dict(entry.options), TO_REDACT),
        },
        "pumps": pumps,
    }
