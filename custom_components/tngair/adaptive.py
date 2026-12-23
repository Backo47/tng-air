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
    outdoor_temp: float | None, outdoor_humidity: float | None
) -> float:
    """Feed-forward boost (°C) for high humidity in the air-source frost/defrost zone."""
    if outdoor_temp is None or outdoor_humidity is None:
        return 0.0
    if outdoor_temp <= -4.0 or outdoor_temp >= 9.0:
        return 0.0
    if 0.0 <= outdoor_temp <= 5.0:
        temp_factor = 1.0
    elif outdoor_temp < 0.0:
        temp_factor = (outdoor_temp + 4.0) / 4.0
    else:
        temp_factor = (9.0 - outdoor_temp) / 4.0

    rh_factor = _clamp((outdoor_humidity - 75.0) / 20.0, 0.0, 1.0)
    return round(1.8 * temp_factor * rh_factor, 2)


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
    # Runtime-only fields (not persisted).
    last_energy_offset: float = 0.0
    restore_pending: bool = False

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
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AdaptiveState:
        raw_buckets = data.get("learned_buckets") or {}
        buckets: dict[str, BucketLearning] = {}
        if isinstance(raw_buckets, dict):
            for key, val in raw_buckets.items():
                if isinstance(val, dict):
                    buckets[str(key)] = BucketLearning.from_dict(val)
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

    # Layer 2 & 3 feed-forward terms
    humidity_term = compute_humidity_term(inputs.outdoor_temp, inputs.outdoor_humidity)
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
    )
