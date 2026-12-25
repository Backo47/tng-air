"""Adaptive equitherm heating controller (pure stdlib, HA-independent).

Computes a bounded parallel shift (in °C) around a saved 5-point baseline
equitherm curve using four transparent layers:

1. Room feedback (PI controller with deadband & anti-windup)
2. Outdoor humidity feed-forward in the air-source frost/defrost zone
3. Current weather & wind feed-forward + short-term forecast lookahead
4. Bumpless per-bucket self-learning (outdoor temperature × humidity/cloud regime)

Because the pump stays in native Equitherm mode with a bounded custom curve,
it remains completely fail-safe even if Home Assistant goes offline.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import math
import statistics
from typing import Any

from .api.models import EQUITHERM_POINTS, interpolate_equitherm

CURVE_SHORT_KEYS: tuple[str, ...] = tuple(short for _, short, _ in EQUITHERM_POINTS)

# Aggressiveness presets: (kp [°C_water / °C_room], ki [°C_water / (°C_room * h)], max_i [°C])
AGGRESSIVENESS_PRESETS: dict[str, tuple[float, float, float]] = {
    "gentle": (2.5, 0.45, 3.5),
    "balanced": (3.5, 0.70, 4.5),
    "responsive": (5.0, 1.00, 5.5),
}

# Weather conditions mapped to feed-forward water temperature offset (°C).
WEATHER_CONDITION_OFFSETS: dict[str, float] = {
    "sunny": -0.8,
    "clear-night": 0.2,
    "partlycloudy": -0.2,
    "cloudy": 0.6,
    "fog": 0.7,
    "windy": 0.6,
    "windy-variant": 0.7,
    "rainy": 0.9,
    "pouring": 1.0,
    "snowy": 0.9,
    "snowy-rainy": 1.0,
    "hail": 0.9,
    "lightning": 0.6,
    "lightning-rainy": 0.9,
    "exceptional": 0.5,
}

HUMID_WEATHER_CONDITIONS: frozenset[str] = frozenset(
    {
        "cloudy",
        "fog",
        "rainy",
        "pouring",
        "snowy",
        "snowy-rainy",
        "hail",
        "lightning-rainy",
    }
)

ROOM_DEADBAND_C = 0.1
STEADY_ERROR_THRESHOLD_C = 0.3
STEADY_RESET_THRESHOLD_C = 0.35
STEADY_LEARN_MINUTES = 60.0
LEARN_ALPHA = 0.15
LEARN_MAX_STEP_C = 0.5
LEARN_MAX_BUCKET_OFFSET_C = 4.0
HYSTERESIS_THRESHOLD_C = 0.75
BUCKET_WIDTH_C = 3.0
BUCKET_MIN_C = -18
BUCKET_MAX_C = 15

# Real defrost compensation, compressor health & curve auto-calibration (v0.15.0).
DEFROST_WINDOW_3H_S = 10800.0
DEFROST_WINDOW_24H_S = 86400.0
DEFROST_MIN_DURATION_S = 150.0
DEFROST_MAX_DURATION_S = 3600.0
SHORT_CYCLE_MAX_STARTS_1H = 4
SHORT_CYCLE_MAX_SHORT_1H = 3
SHORT_CYCLE_SHORT_RUN_S = 480.0
SHORT_CYCLE_MAX_STARTS_24H = 48
SHORT_CYCLE_MIN_AVG_MIN = 10.0
SHORT_CYCLE_MIN_DURATION_S = 30.0
COMPRESSOR_HEALTH_MAX_CYCLES = 200
CALIBRATION_MIN_BUCKETS = 3
CALIBRATION_MIN_SAMPLES = 10
CALIBRATION_MAX_DIST_C = 12.0
CURVE_ANCHOR_TEMPS: dict[str, float] = {
    "P20": 20.0,
    "P10": 10.0,
    "P0": 0.0,
    "M10": -10.0,
    "M20": -20.0,
}


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


def _apply_deadband(error: float, deadband: float) -> float:
    if abs(error) <= deadband:
        return 0.0
    return error - math.copysign(deadband, error)


def normalize_curve(curve: dict[str, Any] | None) -> dict[str, int] | None:
    """Return a clean integer 5-point curve dict or None if incomplete."""
    if not curve:
        return None
    out: dict[str, int] = {}
    for key in CURVE_SHORT_KEYS:
        val = curve.get(key)
        if val is None:
            return None
        try:
            out[key] = int(round(float(val)))
        except (TypeError, ValueError):
            return None
    return out


def compute_bucket_key(
    outdoor_temp: float | None,
    outdoor_humidity: float | None = None,
    weather_condition: str | None = None,
) -> str | None:
    """Map outdoor temp + humidity/weather into a discrete learning bucket key."""
    if outdoor_temp is None:
        return None
    bucket_t = int(round(outdoor_temp / BUCKET_WIDTH_C) * BUCKET_WIDTH_C)
    bucket_t = max(BUCKET_MIN_C, min(BUCKET_MAX_C, bucket_t))
    cond = (weather_condition or "").strip().lower()
    is_humid = (
        (outdoor_humidity is not None and outdoor_humidity >= 80.0)
        or cond in HUMID_WEATHER_CONDITIONS
    )
    regime = "humid" if is_humid else "dry"
    return f"{bucket_t:+d}_{regime}"


def compute_humidity_term(
    outdoor_temp: float | None,
    outdoor_humidity: float | None,
    *,
    defrost_count_3h: int | None = None,
    defrost_duty_3h: float | None = None,
    telemetry_available: bool = False,
    local_warmed_up: bool = False,
) -> float:
    """Feed-forward boost (°C) for frost/defrost load (real telemetry when available)."""
    base = 0.0
    if (
        outdoor_temp is not None
        and outdoor_humidity is not None
        and -4.0 < outdoor_temp < 9.0
    ):
        if 0.0 <= outdoor_temp <= 5.0:
            temp_factor = 1.0
        elif outdoor_temp < 0.0:
            temp_factor = (outdoor_temp + 4.0) / 4.0
        else:
            temp_factor = (9.0 - outdoor_temp) / 4.0

        rh_factor = _clamp((outdoor_humidity - 75.0) / 20.0, 0.0, 1.0)
        base = round(1.8 * temp_factor * rh_factor, 2)

    if telemetry_available:
        cnt = int(defrost_count_3h or 0)
        if cnt >= 1:
            duty = float(defrost_duty_3h or 0.0)
            defrost_boost = _clamp(duty * 12.0 + 0.35 * cnt, 0.4, 2.2)
            return round(max(base * 0.5, defrost_boost), 2)
        if local_warmed_up:
            return round(base * 0.4, 2)

    return base


def compute_weather_term(
    outdoor_temp: float | None,
    weather_condition: str | None,
    wind_speed_kmh: float | None,
) -> float:
    """Feed-forward adjustment (°C) for current cloudiness/solar gains and wind chill."""
    cond = (weather_condition or "").strip().lower()
    cloud_adj = WEATHER_CONDITION_OFFSETS.get(cond, 0.0)

    wind_bonus = 0.0
    if (
        wind_speed_kmh is not None
        and wind_speed_kmh > 15.0
        and (outdoor_temp is None or outdoor_temp < 12.0)
    ):
        wind_bonus = _clamp((wind_speed_kmh - 15.0) / 25.0, 0.0, 1.0) * 1.0

    return round(_clamp(cloud_adj + wind_bonus, -1.2, 1.8), 2)


def compute_forecast_term(forecast_delta_c: float | None) -> float:
    """Feed-forward pre-heat / pre-cool adjustment (°C) for 3-6h temp swings."""
    if forecast_delta_c is None or abs(forecast_delta_c) <= 2.0:
        return 0.0
    effective_swing = forecast_delta_c - math.copysign(2.0, forecast_delta_c)
    return round(_clamp(-0.25 * effective_swing, -1.5, 1.5), 2)


def shift_curve(
    baseline: dict[str, int],
    offset: int,
    *,
    min_water_temp: int = 20,
    max_water_temp: int = 50,
) -> dict[str, int]:
    """Shift every point of a 5-point equitherm curve by ``offset`` within hard limits."""
    return {
        key: max(min_water_temp, min(max_water_temp, int(baseline[key]) + int(offset)))
        for key in CURVE_SHORT_KEYS
    }


@dataclass
class AdaptiveConfig:
    """User-configurable parameters for adaptive equitherm control."""

    outdoor_temp_entity: str | None = None
    outdoor_humidity_entity: str | None = None
    weather_entity: str | None = None
    room_temp_entity: str | None = None
    room_temp_entities: list[str] = field(default_factory=list)
    room_temp_aggregation: str = "average"
    aggressiveness: str = "balanced"
    min_water_temp: int = 20
    max_water_temp: int = 50
    max_offset: float = 6.0
    update_interval_min: int = 20

    @property
    def pi_gains(self) -> tuple[float, float, float]:
        """Return ``(kp, ki, max_i)`` for the selected aggressiveness preset."""
        return AGGRESSIVENESS_PRESETS.get(
            self.aggressiveness, AGGRESSIVENESS_PRESETS["balanced"]
        )


@dataclass
class BucketLearning:
    """Learned persistent water-temp offset for one (outdoor_temp, regime) bucket."""

    offset: float = 0.0
    samples: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {"offset": round(self.offset, 3), "samples": int(self.samples)}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> BucketLearning:
        return cls(
            offset=float(data.get("offset", 0.0)),
            samples=int(data.get("samples", 0)),
        )


@dataclass
class CompressorHealth:
    """Rolling 24-hour compressor cycle & running ΔT diagnostics (pure stdlib)."""

    cycles: list[tuple[float, float]] = field(default_factory=list)  # (stop_ts, duration_s)
    running_delta_t_ema: float | None = None
    running_delta_t_samples: int = 0
    # Runtime-only tracking (not persisted across restarts).
    running_since_ts: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "cycles": [
                [round(float(ts), 1), round(float(dur), 1)]
                for ts, dur in self.cycles[-COMPRESSOR_HEALTH_MAX_CYCLES:]
            ],
            "running_delta_t_ema": (
                round(self.running_delta_t_ema, 2)
                if self.running_delta_t_ema is not None
                else None
            ),
            "running_delta_t_samples": int(self.running_delta_t_samples),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> CompressorHealth:
        if not isinstance(data, dict):
            return cls()
        raw_cycles = data.get("cycles") or []
        cycles: list[tuple[float, float]] = []
        if isinstance(raw_cycles, list):
            for item in raw_cycles[-COMPRESSOR_HEALTH_MAX_CYCLES:]:
                if (
                    isinstance(item, (list, tuple))
                    and len(item) == 2
                    and isinstance(item[0], (int, float))
                    and isinstance(item[1], (int, float))
                ):
                    cycles.append((float(item[0]), float(item[1])))
        ema = data.get("running_delta_t_ema")
        return cls(
            cycles=cycles,
            running_delta_t_ema=float(ema) if isinstance(ema, (int, float)) else None,
            running_delta_t_samples=max(0, int(data.get("running_delta_t_samples", 0))),
        )


def record_compressor_sample(
    health: CompressorHealth,
    now_ts: float,
    compressor_hz: int,
    delta_t: float | None = None,
) -> bool:
    """Update compressor cycle history & running ΔT EMA. Returns True on new cycle."""
    if compressor_hz > 0:
        if health.running_since_ts is None:
            health.running_since_ts = now_ts
        if delta_t is not None and 0.5 <= delta_t <= 25.0:
            if health.running_delta_t_ema is None:
                health.running_delta_t_ema = float(delta_t)
            else:
                health.running_delta_t_ema = (
                    0.9 * health.running_delta_t_ema + 0.1 * float(delta_t)
                )
            health.running_delta_t_samples += 1
        return False

    if health.running_since_ts is not None:
        dur = now_ts - health.running_since_ts
        health.running_since_ts = None
        cutoff = now_ts - DEFROST_WINDOW_24H_S
        health.cycles = [
            (ts, d) for ts, d in health.cycles if ts >= cutoff
        ][-COMPRESSOR_HEALTH_MAX_CYCLES:]
        if SHORT_CYCLE_MIN_DURATION_S <= dur <= DEFROST_WINDOW_24H_S:
            health.cycles.append((round(now_ts, 1), round(dur, 1)))
            return True
    return False


def compute_compressor_health_summary(
    health: CompressorHealth, now_ts: float
) -> dict[str, Any]:
    """Return 24h/1h starts, avg cycle minutes, running ΔT, and short-cycle flag."""
    cutoff_24h = now_ts - DEFROST_WINDOW_24H_S
    cutoff_1h = now_ts - 3600.0
    recent_24h = [(ts, dur) for ts, dur in health.cycles if ts >= cutoff_24h]
    recent_1h = [item for item in recent_24h if item[0] >= cutoff_1h]
    starts_24h = len(recent_24h)
    starts_last_1h = len(recent_1h)
    avg_cycle_min = (
        round((sum(dur for _, dur in recent_24h) / starts_24h) / 60.0, 1)
        if starts_24h > 0
        else None
    )
    short_runs_1h = sum(1 for _, dur in recent_1h if dur <= SHORT_CYCLE_SHORT_RUN_S)
    short_cycling = (
        starts_last_1h >= SHORT_CYCLE_MAX_STARTS_1H
        or short_runs_1h >= SHORT_CYCLE_MAX_SHORT_1H
        or (
            starts_24h >= SHORT_CYCLE_MAX_STARTS_24H
            and avg_cycle_min is not None
            and avg_cycle_min < SHORT_CYCLE_MIN_AVG_MIN
        )
    )
    return {
        "starts_24h": starts_24h,
        "starts_last_1h": starts_last_1h,
        "avg_cycle_minutes": avg_cycle_min,
        "short_cycling_detected": short_cycling,
        "avg_running_delta_t": (
            round(health.running_delta_t_ema, 1)
            if health.running_delta_t_ema is not None
            else None
        ),
    }


def record_defrost_sample(
    state: AdaptiveState, now_ts: float, defrost_active: bool
) -> bool:
    """Track reverse-cycle defrost durations over the last 24 h."""
    if defrost_active:
        if state.in_defrost_since_ts is None:
            state.in_defrost_since_ts = now_ts
        return False

    if state.in_defrost_since_ts is not None:
        dur = now_ts - state.in_defrost_since_ts
        state.in_defrost_since_ts = None
        cutoff = now_ts - DEFROST_WINDOW_24H_S
        state.defrost_events = [
            (ts, d) for ts, d in state.defrost_events if ts >= cutoff
        ][-COMPRESSOR_HEALTH_MAX_CYCLES:]
        if DEFROST_MIN_DURATION_S <= dur <= DEFROST_MAX_DURATION_S:
            state.defrost_events.append((round(now_ts, 1), round(dur, 1)))
            return True
    return False


def get_defrost_stats(
    state: AdaptiveState, now_ts: float
) -> tuple[int, float, int]:
    """Return ``(count_3h, duty_3h, count_24h)`` including any active defrost."""
    cutoff_3h = now_ts - DEFROST_WINDOW_3H_S
    cutoff_24h = now_ts - DEFROST_WINDOW_24H_S
    events_24h = [(ts, d) for ts, d in state.defrost_events if ts >= cutoff_24h]
    events_3h = [(ts, d) for ts, d in events_24h if ts >= cutoff_3h]
    count_3h = len(events_3h)
    dur_3h = sum(d for _, d in events_3h)
    count_24h = len(events_24h)
    if state.in_defrost_since_ts is not None:
        ongoing = max(0.0, min(DEFROST_MAX_DURATION_S, now_ts - state.in_defrost_since_ts))
        if ongoing >= DEFROST_MIN_DURATION_S:
            count_3h += 1
            count_24h += 1
        dur_3h += ongoing
    duty_3h = _clamp(dur_3h / DEFROST_WINDOW_3H_S, 0.0, 1.0)
    return count_3h, round(duty_3h, 4), count_24h


def recommend_calibrated_curve(
    baseline: dict[str, int] | None,
    learned_buckets: dict[str, BucketLearning],
    *,
    min_water_temp: int = 20,
    max_water_temp: int = 50,
    min_buckets: int = CALIBRATION_MIN_BUCKETS,
    min_samples_per_bucket: int = CALIBRATION_MIN_SAMPLES,
) -> dict[str, int] | None:
    """Compute a monotonic 5-point curve absorbing mature ``learned_buckets`` offsets."""
    base = normalize_curve(baseline)
    if base is None or not learned_buckets:
        return None

    # Merge humid/dry regimes at identical outdoor temperatures via sample-weighted mean.
    temp_sums: dict[int, float] = {}
    temp_counts: dict[int, int] = {}
    for key, bucket in learned_buckets.items():
        if bucket.samples < min_samples_per_bucket or "_" not in key:
            continue
        t_part = key.split("_", 1)[0]
        try:
            temp_c = int(t_part)
        except ValueError:
            continue
        temp_sums[temp_c] = temp_sums.get(temp_c, 0.0) + bucket.offset * bucket.samples
        temp_counts[temp_c] = temp_counts.get(temp_c, 0) + bucket.samples

    total_samples = sum(temp_counts.values())
    if len(temp_counts) < min_buckets and not (
        len(temp_counts) >= 2 and total_samples >= 40
    ):
        return None

    merged = [(t, temp_sums[t] / temp_counts[t], temp_counts[t]) for t in temp_counts]
    out: dict[str, int] = {}
    for key in CURVE_SHORT_KEYS:
        anchor_t = CURVE_ANCHOR_TEMPS[key]
        nearby = [
            (t, off, cnt)
            for t, off, cnt in merged
            if abs(t - anchor_t) <= CALIBRATION_MAX_DIST_C
        ]
        if not nearby:
            out[key] = max(min_water_temp, min(max_water_temp, base[key]))
            continue
        min_dist = min(abs(t - anchor_t) for t, _, _ in nearby)
        proximity = 1.0 - min_dist / (CALIBRATION_MAX_DIST_C + 1.0)
        weighted_sum = 0.0
        weight_total = 0.0
        for t, off, cnt in nearby:
            w = cnt * (1.0 - abs(t - anchor_t) / (CALIBRATION_MAX_DIST_C + 1.0))
            weighted_sum += off * w
            weight_total += w
        adj = (weighted_sum / weight_total) * proximity if weight_total > 0 else 0.0
        out[key] = max(
            min_water_temp, min(max_water_temp, int(round(base[key] + adj)))
        )

    # Enforce monotonic non-decreasing water temp as outdoor temp drops.
    for i in range(1, len(CURVE_SHORT_KEYS)):
        prev_k, cur_k = CURVE_SHORT_KEYS[i - 1], CURVE_SHORT_KEYS[i]
        if out[cur_k] < out[prev_k]:
            out[cur_k] = out[prev_k]

    if out == base:
        return None
    return out


def aggregate_room_temperatures(
    readings: dict[str, float],
    mode: str = "average",
) -> float | None:
    """Aggregate multiple room temperature sensors (average/min/max/median)."""
    if not readings:
        return None
    vals = [float(v) for v in readings.values()]
    if mode == "min":
        return round(min(vals), 2)
    if mode == "max":
        return round(max(vals), 2)
    if mode == "median":
        return round(float(statistics.median(vals)), 2)
    return round(sum(vals) / len(vals), 2)


def evaluate_anomalies(
    *,
    now_ts: float,
    last_data_ts: float | None,
    is_local_mode: bool,
    short_cycling: bool,
    compressor_hz: int | None,
    compressor_running_min: float | None,
    defrost_active: bool,
    delta_t: float | None,
    heating_on: bool,
    vacation_active: bool,
    room_temp: float | None,
    target_room_temp: float | None,
    starts_last_1h: int | None = None,
    starts_24h: int | None = None,
    avg_cycle_minutes: float | None = None,
) -> dict[str, Any]:
    """Detect operational anomalies from live telemetry without external sensors."""
    anomalies: list[str] = []
    details: dict[str, Any] = {}

    if is_local_mode and last_data_ts is not None and (now_ts - last_data_ts) > 600.0:
        stale_min = round((now_ts - last_data_ts) / 60.0, 1)
        anomalies.append("data_stale")
        details["data_stale_minutes"] = stale_min

    if short_cycling:
        anomalies.append("short_cycling")
        if starts_last_1h is not None:
            details["starts_last_1h"] = int(starts_last_1h)
        if starts_24h is not None:
            details["starts_24h"] = int(starts_24h)
        if avg_cycle_minutes is not None:
            details["avg_cycle_minutes"] = round(float(avg_cycle_minutes), 1)

    if (
        compressor_hz is not None
        and compressor_hz >= 40
        and compressor_running_min is not None
        and compressor_running_min >= 10.0
        and not defrost_active
        and delta_t is not None
        and delta_t < 1.5
    ):
        anomalies.append("low_delta_t")
        details["delta_t"] = round(delta_t, 2)
        details["compressor_hz"] = compressor_hz

    if (
        heating_on
        and not vacation_active
        and room_temp is not None
        and target_room_temp is not None
        and (target_room_temp - room_temp) >= 2.0
    ):
        anomalies.append("room_temp_drop")
        details["room_drop_c"] = round(target_room_temp - room_temp, 2)

    return {
        "active": bool(anomalies),
        "anomalies": anomalies,
        "details": details,
    }


def format_anomaly_message(anomalies: list[str], details: dict[str, Any]) -> str:
    """Format detected anomalies as human-readable Czech lines."""
    lines: list[str] = []
    for code in anomalies:
        if code == "data_stale":
            mins = details.get("data_stale_minutes")
            if isinstance(mins, (int, float)):
                lines.append(f"• Výpadek lokálních dat z čerpadla ({mins:.0f} min bez rámce)")
            else:
                lines.append("• Výpadek lokálních dat z čerpadla")
        elif code == "short_cycling":
            parts: list[str] = []
            s1h = details.get("starts_last_1h")
            if isinstance(s1h, int):
                if s1h == 1:
                    parts.append("1 start za 1 h")
                elif 2 <= s1h <= 4:
                    parts.append(f"{s1h} starty za 1 h")
                else:
                    parts.append(f"{s1h} startů za 1 h")
            s24h = details.get("starts_24h")
            if isinstance(s24h, int):
                parts.append(f"{s24h}× za 24 h")
            avg_m = details.get("avg_cycle_minutes")
            if isinstance(avg_m, (int, float)):
                parts.append(f"průměrný cyklus {avg_m:.1f} min")
            suffix = f" ({', '.join(parts)})" if parts else ""
            lines.append(f"• Časté cyklování kompresoru{suffix}")
        elif code == "low_delta_t":
            dt = details.get("delta_t")
            hz = details.get("compressor_hz")
            if isinstance(dt, (int, float)) and isinstance(hz, int):
                lines.append(
                    f"• Nízký teplotní spád ΔT při běhu kompresoru (ΔT {dt:.1f} °C při {hz} Hz)"
                )
            else:
                lines.append("• Nízký teplotní spád ΔT při běhu kompresoru")
        elif code == "room_temp_drop":
            drop = details.get("room_drop_c")
            if isinstance(drop, (int, float)):
                lines.append(f"• Výrazný pokles teploty v místnosti (−{drop:.1f} °C pod cíl)")
            else:
                lines.append("• Výrazný pokles teploty v místnosti")
        else:
            lines.append(f"• {code}")
    return "\n".join(lines)


@dataclass
class AdaptiveInputs:
    """All live measurements passed into one evaluation cycle."""

    now_ts: float
    heating_on: bool
    vacation_active: bool
    boiler_heating_now: bool
    room_temp: float | None
    target_room_temp: float | None
    outdoor_temp: float | None
    outdoor_humidity: float | None = None
    weather_condition: str | None = None
    wind_speed_kmh: float | None = None
    forecast_delta_c: float | None = None
    energy_offset_c: float = 0.0
    defrost_active: bool = False
    heating_boost: bool = False
    telemetry_available: bool = False
    local_uptime_min: int | None = None
    short_cycling: bool = False
    current_curve: dict[str, int] | None = None
    current_heating_mode: int | None = None
    current_equit_curve: int | None = None


@dataclass
class AdaptiveDecision:
    """Transparent breakdown of one adaptive evaluation cycle."""

    status: str  # "disabled" | "paused_off" | "paused_vacation" | "paused_boiler" | "active"
    should_write: bool
    target_curve: dict[str, int] | None
    applied_offset: int
    total_offset: float
    base_water_temp: float | None
    effective_water_temp: float | None
    p_term: float = 0.0
    i_term: float = 0.0
    humidity_term: float = 0.0
    weather_term: float = 0.0
    forecast_term: float = 0.0
    learned_term: float = 0.0
    energy_term: float = 0.0
    bucket_key: str | None = None
    room_temp: float | None = None
    target_room_temp: float | None = None
    outdoor_temp: float | None = None
    outdoor_humidity: float | None = None
    weather_condition: str | None = None
    wind_speed_kmh: float | None = None
    forecast_delta_c: float | None = None
    learned_updated: bool = False
    defrost_count_3h: int = 0
    defrost_count_24h: int = 0
    short_cycling_damped: bool = False


@dataclass
class AdaptiveState:
    """Persisted per-pump adaptive controller state."""

    enabled: bool = False
    baseline_curve: dict[str, int] | None = None
    integral: float = 0.0
    last_applied_offset: int | None = None
    last_write_ts: float | None = None
    last_eval_ts: float | None = None
    steady_minutes: float = 0.0
    learned_buckets: dict[str, BucketLearning] = field(default_factory=dict)
    defrost_events: list[tuple[float, float]] = field(default_factory=list)
    compressor_health: CompressorHealth = field(default_factory=CompressorHealth)
    # Runtime-only fields (not persisted).
    last_energy_offset: float = 0.0
    restore_pending: bool = False
    in_defrost_since_ts: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "baseline_curve": dict(self.baseline_curve) if self.baseline_curve else None,
            "integral": round(self.integral, 4),
            "last_applied_offset": self.last_applied_offset,
            "last_write_ts": self.last_write_ts,
            "steady_minutes": round(self.steady_minutes, 2),
            "learned_buckets": {
                k: v.to_dict() for k, v in self.learned_buckets.items()
            },
            "defrost_events": [
                [round(float(ts), 1), round(float(dur), 1)]
                for ts, dur in self.defrost_events[-COMPRESSOR_HEALTH_MAX_CYCLES:]
            ],
            "compressor_health": self.compressor_health.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AdaptiveState:
        raw_buckets = data.get("learned_buckets") or {}
        buckets: dict[str, BucketLearning] = {}
        if isinstance(raw_buckets, dict):
            for key, val in raw_buckets.items():
                if isinstance(val, dict):
                    buckets[str(key)] = BucketLearning.from_dict(val)
        raw_defrost = data.get("defrost_events") or []
        defrost_events: list[tuple[float, float]] = []
        if isinstance(raw_defrost, list):
            for item in raw_defrost[-COMPRESSOR_HEALTH_MAX_CYCLES:]:
                if (
                    isinstance(item, (list, tuple))
                    and len(item) == 2
                    and isinstance(item[0], (int, float))
                    and isinstance(item[1], (int, float))
                    and DEFROST_MIN_DURATION_S <= float(item[1]) <= DEFROST_MAX_DURATION_S
                ):
                    defrost_events.append((float(item[0]), float(item[1])))
        return cls(
            enabled=bool(data.get("enabled", False)),
            baseline_curve=normalize_curve(data.get("baseline_curve")),
            integral=float(data.get("integral", 0.0)),
            last_applied_offset=(
                int(data["last_applied_offset"])
                if data.get("last_applied_offset") is not None
                else None
            ),
            last_write_ts=(
                float(data["last_write_ts"])
                if data.get("last_write_ts") is not None
                else None
            ),
            steady_minutes=float(data.get("steady_minutes", 0.0)),
            learned_buckets=buckets,
            defrost_events=defrost_events,
            compressor_health=CompressorHealth.from_dict(data.get("compressor_health")),
        )

    def reset_learning(self) -> None:
        """Clear all learned bucket offsets and integral accumulator."""
        self.learned_buckets.clear()
        self.integral = 0.0
        self.steady_minutes = 0.0


def evaluate_adaptive(
    state: AdaptiveState,
    config: AdaptiveConfig,
    inputs: AdaptiveInputs,
) -> AdaptiveDecision:
    """Run one evaluation tick, mutating ``state`` in-place and returning a decision."""
    base_curve = state.baseline_curve or normalize_curve(inputs.current_curve)
    base_water = (
        interpolate_equitherm(inputs.outdoor_temp, base_curve)
        if base_curve is not None
        else None
    )
    bucket_key = compute_bucket_key(
        inputs.outdoor_temp, inputs.outdoor_humidity, inputs.weather_condition
    )
    learned_term = (
        round(state.learned_buckets[bucket_key].offset, 2)
        if bucket_key and bucket_key in state.learned_buckets
        else 0.0
    )

    defrost_count_3h, defrost_duty_3h, defrost_count_24h = get_defrost_stats(
        state, inputs.now_ts
    )

    def _paused(status: str) -> AdaptiveDecision:
        state.last_eval_ts = inputs.now_ts
        cur_off = state.last_applied_offset or 0
        eff_curve = (
            shift_curve(
                base_curve,
                cur_off,
                min_water_temp=config.min_water_temp,
                max_water_temp=config.max_water_temp,
            )
            if base_curve and state.enabled
            else base_curve
        )
        eff_water = (
            interpolate_equitherm(inputs.outdoor_temp, eff_curve)
            if eff_curve is not None
            else None
        )
        return AdaptiveDecision(
            status=status,
            should_write=False,
            target_curve=eff_curve,
            applied_offset=cur_off if state.enabled else 0,
            total_offset=float(cur_off) if state.enabled else 0.0,
            base_water_temp=base_water,
            effective_water_temp=eff_water,
            i_term=round(state.integral, 2),
            learned_term=learned_term,
            bucket_key=bucket_key,
            room_temp=inputs.room_temp,
            target_room_temp=inputs.target_room_temp,
            outdoor_temp=inputs.outdoor_temp,
            outdoor_humidity=inputs.outdoor_humidity,
            weather_condition=inputs.weather_condition,
            wind_speed_kmh=inputs.wind_speed_kmh,
            forecast_delta_c=inputs.forecast_delta_c,
            defrost_count_3h=defrost_count_3h,
            defrost_count_24h=defrost_count_24h,
        )

    if not state.enabled:
        return _paused("disabled")
    if inputs.vacation_active:
        return _paused("paused_vacation")
    if not inputs.heating_on:
        return _paused("paused_off")
    if inputs.boiler_heating_now:
        return _paused("paused_boiler")
    if inputs.defrost_active:
        return _paused("paused_defrost")
    if inputs.heating_boost:
        return _paused("paused_boost")
    if base_curve is None:
        return _paused("paused_off")

    if state.baseline_curve is None:
        state.baseline_curve = dict(base_curve)

    # Compute elapsed time since previous evaluation (capped at 1h across restarts).
    dt_sec = (
        max(0.0, inputs.now_ts - state.last_eval_ts)
        if state.last_eval_ts is not None
        else 0.0
    )
    dt_hours = min(dt_sec / 3600.0, 1.0)
    dt_minutes = dt_hours * 60.0
    state.last_eval_ts = inputs.now_ts

    kp, ki, max_i = config.pi_gains
    max_offset = float(config.max_offset)

    # Layer 2 & 3 feed-forward terms (uses real defrost history when local telemetry is available)
    local_warmed_up = (
        inputs.local_uptime_min is not None and inputs.local_uptime_min >= 120
    )
    humidity_term = compute_humidity_term(
        inputs.outdoor_temp,
        inputs.outdoor_humidity,
        defrost_count_3h=defrost_count_3h,
        defrost_duty_3h=defrost_duty_3h,
        telemetry_available=inputs.telemetry_available,
        local_warmed_up=local_warmed_up,
    )
    weather_term = compute_weather_term(
        inputs.outdoor_temp, inputs.weather_condition, inputs.wind_speed_kmh
    )
    forecast_term = compute_forecast_term(inputs.forecast_delta_c)
    energy_term = round(float(inputs.energy_offset_c), 2)

    # Layer 1: Room feedback PI controller with anti-windup
    p_term = 0.0
    learned_updated = False
    if inputs.room_temp is not None and inputs.target_room_temp is not None:
        raw_error = inputs.target_room_temp - inputs.room_temp
        eff_error = _apply_deadband(raw_error, ROOM_DEADBAND_C)
        p_term = round(_clamp(kp * eff_error, -4.0, 4.0), 2)

        pre_total = (
            p_term
            + state.integral
            + humidity_term
            + weather_term
            + forecast_term
            + learned_term
            + energy_term
        )
        # Anti-windup: do not integrate during temporary PV/HDO offsets or into saturation.
        energy_active = abs(energy_term) >= 0.05
        can_integrate = not energy_active and not (
            (pre_total >= max_offset and eff_error > 0)
            or (pre_total <= -max_offset and eff_error < 0)
        )
        if can_integrate and dt_hours > 0.0 and eff_error != 0.0:
            state.integral = _clamp(
                state.integral + ki * eff_error * dt_hours, -max_i, max_i
            )

        # Layer 4: Bumpless steady-state self-learning into outdoor/regime bucket
        # (paused during temporary PV/HDO offsets so tariff shifts do not bias learning).
        if (
            bucket_key is not None
            and abs(energy_term) < 0.05
            and abs(raw_error) <= STEADY_ERROR_THRESHOLD_C
        ):
            state.steady_minutes += dt_minutes
            if state.steady_minutes >= STEADY_LEARN_MINUTES:
                bucket = state.learned_buckets.get(bucket_key) or BucketLearning()
                delta_learn = _clamp(
                    LEARN_ALPHA * state.integral, -LEARN_MAX_STEP_C, LEARN_MAX_STEP_C
                )
                new_bucket_off = _clamp(
                    bucket.offset + delta_learn,
                    -LEARN_MAX_BUCKET_OFFSET_C,
                    LEARN_MAX_BUCKET_OFFSET_C,
                )
                actual_transfer = new_bucket_off - bucket.offset
                bucket.offset = round(new_bucket_off, 3)
                bucket.samples += 1
                state.learned_buckets[bucket_key] = bucket
                # Bumpless transfer: subtract what moved into learned_buckets from I.
                state.integral = _clamp(state.integral - actual_transfer, -max_i, max_i)
                state.steady_minutes = 0.0
                learned_term = round(bucket.offset, 2)
                learned_updated = True
        elif abs(raw_error) > STEADY_RESET_THRESHOLD_C:
            state.steady_minutes = 0.0

    i_term = round(state.integral, 2)
    raw_total = (
        p_term
        + i_term
        + humidity_term
        + weather_term
        + forecast_term
        + learned_term
        + energy_term
    )
    total_offset = round(_clamp(raw_total, -max_offset, max_offset), 2)

    # Gentle short-cycling damper when room is satisfied in mild weather.
    short_cycling_damped = False
    if (
        inputs.short_cycling
        and abs(energy_term) < 0.05
        and inputs.room_temp is not None
        and inputs.target_room_temp is not None
        and inputs.room_temp >= inputs.target_room_temp
        and inputs.outdoor_temp is not None
        and inputs.outdoor_temp >= 4.0
        and total_offset > 0.0
    ):
        total_offset = round(max(0.0, total_offset - 1.0), 2)
        short_cycling_damped = True

    # Integer rounding with hysteresis to prevent ±1 °C oscillation around .5 boundaries.
    if state.last_applied_offset is not None:
        if abs(total_offset - state.last_applied_offset) >= HYSTERESIS_THRESHOLD_C:
            applied_offset = int(round(total_offset))
        else:
            applied_offset = state.last_applied_offset
    else:
        applied_offset = int(round(total_offset))

    target_curve = shift_curve(
        state.baseline_curve,
        applied_offset,
        min_water_temp=config.min_water_temp,
        max_water_temp=config.max_water_temp,
    )
    effective_water = interpolate_equitherm(inputs.outdoor_temp, target_curve)

    # Determine whether a write to the heat pump is needed and allowed by rate limit.
    cur_norm = normalize_curve(inputs.current_curve)
    mode_mismatch = (
        inputs.current_heating_mode != 1 or inputs.current_equit_curve != 6
    )
    curve_mismatch = cur_norm != target_curve
    min_interval_s = max(60.0, float(config.update_interval_min) * 60.0)
    rate_ok = (
        state.last_write_ts is None
        or (inputs.now_ts - state.last_write_ts) >= min_interval_s
    )
    energy_changed = abs(energy_term - state.last_energy_offset) >= 0.5
    fast_rate_ok = (
        state.last_write_ts is None
        or (inputs.now_ts - state.last_write_ts) >= 60.0
    )
    should_write = (curve_mismatch or mode_mismatch) and (
        rate_ok or (energy_changed and fast_rate_ok)
    )

    return AdaptiveDecision(
        status="active",
        should_write=should_write,
        target_curve=target_curve,
        applied_offset=applied_offset,
        total_offset=total_offset,
        base_water_temp=base_water,
        effective_water_temp=effective_water,
        p_term=p_term,
        i_term=i_term,
        humidity_term=humidity_term,
        weather_term=weather_term,
        forecast_term=forecast_term,
        learned_term=learned_term,
        energy_term=energy_term,
        bucket_key=bucket_key,
        room_temp=inputs.room_temp,
        target_room_temp=inputs.target_room_temp,
        outdoor_temp=inputs.outdoor_temp,
        outdoor_humidity=inputs.outdoor_humidity,
        weather_condition=inputs.weather_condition,
        wind_speed_kmh=inputs.wind_speed_kmh,
        forecast_delta_c=inputs.forecast_delta_c,
        learned_updated=learned_updated,
        defrost_count_3h=defrost_count_3h,
        defrost_count_24h=defrost_count_24h,
        short_cycling_damped=short_cycling_damped,
    )
