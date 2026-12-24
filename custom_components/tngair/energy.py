"""PV (FVE) surplus, sunny-day boiler deferral, and HDO tariff optimizer (pure stdlib).

Designed to layer cleanly on top of the adaptive equitherm controller and
TnG-Air boiler setpoint control:

1. PV surplus boost: raises DHW boiler setpoint and adds a positive equitherm
   water-temp offset while excess solar power is available and battery SoC is
   above the configured floor (with sustain & import-hysteresis anti-chatter).
2. Evening boiler deferral: if tomorrow's weather forecast promises sun, lowers
   the boiler target to a safe eco minimum from a configurable evening hour and
   automatically falls back to the normal target by a configurable morning
   deadline if the sun does not arrive.
3. HDO (NT / VT) tariff awareness: supports either a Home Assistant binary
   sensor or explicit High-Tariff (VT) time windows, gently pre-heating before
   VT and reducing water/boiler demand during VT (always overridden by free PV).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import math
from typing import Any

ENERGY_MODES: list[str] = [
    "disabled",
    "normal",
    "solar_surplus",
    "solar_deferral",
    "night_dhw_eco",
    "high_tariff",
    "vt_battery_bypass",
    "pre_high_tariff",
    "midday_cop_boost",
    "legionella",
    "summer_standby",
    "paused_vacation",
]

SUNNY_FORECAST_CONDITIONS: frozenset[str] = frozenset(
    {
        "sunny",
        "partlycloudy",
    }
)

SOLAR_START_SUSTAIN_S = 180.0  # Require 3 min of surplus before activating.
SOLAR_STOP_HOLD_S = 600.0  # Require 10 min of import/deficit before stopping.
BATTERY_HYSTERESIS_PCT = 8.0
VT_BYPASS_HYSTERESIS_PCT = 5.0
PV_SOLAR_MIN_PROD_W = 100.0  # Guard against inverted grid sign triggering at night.
VT_BOILER_GUARD_HYSTERESIS_C = 2.0
VT_OUTDOOR_GUARD_HYSTERESIS_C = 1.0
VT_ROOM_GUARD_HYSTERESIS_C = 0.2
MANUAL_BOILER_TEMP_OVERRIDE_S = 7200.0  # Hold manual boiler setpoint up to 2h per mode.
BOILER_WRITE_MIN_INTERVAL_S = 600.0  # Min 10 min between automatic boiler writes.
PRE_VT_LOOKAHEAD_MIN = 60
MAX_BOILER_TEMP_C = 60

# Self-learning night DHW setback constants (15-minute slot resolution).
DHW_SLOTS_PER_DAY = 96  # 96 × 15-minute slots per day (00:00 .. 23:45).
DHW_SLOT_MINUTES = 15
DHW_DRAW_DROP_C = 1.0  # Min boiler temp drop within 15 min to count as real draw.
DHW_DRAW_WINDOW_S = 900.0  # 15-minute rolling window for sharp draw detection.
DHW_MAX_GAP_S = 1800.0  # Ignore gaps > 30 min when scanning history.
DHW_ACTIVE_SLOT_PROB = 0.15  # 30-min neighborhood draw probability threshold.
DHW_MIN_SLOT_OCCURRENCES = 1.5  # Require >=2 draws in 30m window when >=2 days recorded.
DHW_MIN_LEARN_DAYS = 3  # Min weekday samples before switching from defaults.
DHW_MIN_WEEKEND_DAYS = 2  # Min weekend samples before separate weekend window.
DHW_PREHEAT_LEAD_MIN = 60  # Start reheating 60 min before first morning draw.
DHW_MIN_POST_VT_PREHEAT_MIN = 45  # Min NT minutes after VT before morning draw.
DHW_DEFAULT_WEEKDAY_WINDOW_MIN = (22 * 60, 5 * 60)
DHW_DEFAULT_WEEKEND_WINDOW_MIN = (23 * 60, 6 * 60)
DHW_HISTORY_RESCAN_S = 86400.0  # Refresh from HA recorder once every 24 hours.

# Smart Anti-Legionella & automatic Summer/Winter seasonal switch (v0.16.0).
LEGIONELLA_HOLD_S = 600.0  # 10 min at >= target - 1 °C confirms disinfection.
LEGIONELLA_OVERDUE_GRACE_DAYS = 3
LEGIONELLA_MAX_DURATION_S = 5400.0  # 90 min hard timeout.
LEGIONELLA_STALL_WINDOW_S = 1500.0  # 25 min without >=0.5 °C rise at >=50 °C.
LEGIONELLA_STALL_MIN_RISE_C = 0.5
LEGIONELLA_ABORT_COOLDOWN_S = 86400.0  # 24 h cooldown after abort.
SEASONAL_SAMPLE_INTERVAL_S = 1800.0
SEASONAL_WINDOW_S = 86400.0
SEASONAL_MIN_SAMPLES = 12
SEASONAL_MIN_SPAN_S = 43200.0


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


def parse_time_windows(spec: str | None) -> list[tuple[int, int]]:
    """Parse comma-separated time ranges into ``(start_min, end_min)`` pairs.

    Accepts formats like:
    - ``"07:00-08:00, 12:00-13:00, 17:00-18:00"``
    - ``"7-8,12-13,17-18,20-21"``
    - Wrap-around midnight ranges like ``"22:00-06:00"``.
    """
    if not spec or not spec.strip():
        return []
    windows: list[tuple[int, int]] = []
    for raw_part in spec.replace(";", ",").split(","):
        part = raw_part.strip()
        if not part or "-" not in part:
            continue
        start_s, end_s = part.split("-", 1)
        start_m = _parse_hhmm(start_s.strip())
        end_m = _parse_hhmm(end_s.strip())
        if start_m is None or end_m is None or start_m == end_m:
            continue
        windows.append((start_m, end_m))
    return windows


def has_invalid_time_window(spec: str | None) -> bool:
    """Return True if any non-empty comma/semicolon-separated entry is malformed."""
    if not spec or not spec.strip():
        return False
    for raw_part in spec.replace(";", ",").split(","):
        part = raw_part.strip()
        if not part:
            continue
        if "-" not in part:
            return True
        start_s, end_s = part.split("-", 1)
        start_m = _parse_hhmm(start_s.strip())
        end_m = _parse_hhmm(end_s.strip())
        if start_m is None or end_m is None or start_m == end_m:
            return True
    return False


def _parse_hhmm(token: str) -> int | None:
    """Parse ``H``, ``HH``, or ``HH:MM`` into minutes since midnight (0..1440)."""
    if not token:
        return None
    try:
        if ":" in token:
            h_s, m_s = token.split(":", 1)
            h, m = int(h_s), int(m_s)
        else:
            h, m = int(token), 0
    except ValueError:
        return None
    if h == 24 and m == 0:
        return 1440
    if 0 <= h <= 23 and 0 <= m <= 59:
        return h * 60 + m
    return None


def is_minute_in_windows(minute_of_day: int, windows: list[tuple[int, int]]) -> bool:
    """Return True if ``minute_of_day`` (0..1439) falls inside any time window."""
    m = minute_of_day % 1440
    for start_m, end_m in windows:
        if start_m < end_m:
            if start_m <= m < end_m:
                return True
        else:
            # Wrap-around midnight (e.g. 22:00-06:00).
            if m >= start_m or m < end_m:
                return True
    return False


def minutes_until_next_window(
    minute_of_day: int, windows: list[tuple[int, int]]
) -> int | None:
    """Return minutes until the next window starts (None if no windows or inside one)."""
    if not windows:
        return None
    m = minute_of_day % 1440
    if is_minute_in_windows(m, windows):
        return 0
    best: int | None = None
    for start_m, _ in windows:
        delta = (start_m - m) % 1440
        if delta == 0:
            delta = 1440
        if best is None or delta < best:
            best = delta
    return best


def is_in_deferral_window(hour: int, start_hour: int, fallback_hour: int) -> bool:
    """Return True when ``hour`` (0..23) lies in the evening->morning deferral span."""
    if start_hour == fallback_hour:
        return False
    if start_hour > fallback_hour:
        return hour >= start_hour or hour < fallback_hour
    return start_hour <= hour < fallback_hour


@dataclass
class EnergyConfig:
    """User-configurable parameters for PV (FVE) + HDO optimization."""

    pv_power_entity: str | None = None
    grid_power_entity: str | None = None
    grid_export_positive: bool = False  # False = negative is export (GoodWe/SEMS default)
    battery_soc_entity: str | None = None
    weather_entity: str | None = None

    surplus_start_w: int = 1500
    surplus_stop_w: int = 300
    min_battery_soc: int = 80
    pv_use_production: bool = False
    solar_boiler_temp: int = 56
    solar_heating_boost: float = 2.0

    defer_enabled: bool = True
    defer_start_hour: int = 22
    defer_fallback_hour: int = 11
    eco_boiler_temp: int = 42
    night_dhw_enabled: bool = False  # legacy flag; mapped to "auto" if mode == "off"
    night_dhw_mode: str = "off"  # "off" | "auto" | "manual"
    night_dhw_start_hour: int = 22
    night_dhw_end_hour: int = 5

    midday_boiler_enabled: bool = False
    midday_start_hour: int = 12
    midday_end_hour: int = 15
    midday_boiler_boost: int = 2

    hdo_entity: str | None = None  # binary_sensor: on = NT (low tariff), off = VT (high)
    hdo_vt_schedule: str = ""
    vt_heating_offset: float = -2.0
    pre_vt_boost: float = 1.0
    vt_defer_boiler: bool = True
    vt_boiler_off: bool = False
    vt_boiler_min_temp: float = 35.0
    vt_heating_pause: bool = False
    vt_pause_min_outdoor_temp: float = -10.0
    vt_pause_max_room_drop: float = 0.5
    vt_battery_bypass_soc: int = 60

    pv_forecast_today_entity: str | None = None
    pv_forecast_tomorrow_entity: str | None = None
    pv_forecast_min_kwh: float = 8.0
    battery_capacity_kwh: float = 10.0

    legionella_enabled: bool = False
    legionella_interval_days: int = 14
    legionella_temp: int = 55

    seasonal_enabled: bool = False
    summer_off_temp: float = 16.0
    winter_on_temp: float = 14.0


@dataclass
class EnergyInputs:
    """Live measurements passed into one energy optimizer evaluation tick."""

    now_ts: float
    now_local: datetime
    vacation_active: bool
    boiler_on: bool
    current_boiler_temp: int | None
    heating_on: bool = True
    boiler_temperature: float | None = None
    outdoor_temp: float | None = None
    room_temp: float | None = None
    target_room_temp: float | None = None
    pv_power_w: float | None = None
    grid_power_w: float | None = None
    battery_soc: float | None = None
    hdo_low_tariff: bool | None = None  # from HA binary_sensor if configured
    sunny_day_expected: bool | None = None
    vacation_turn_off_boiler: bool = True
    boiler_boost: bool = False
    heating_boost: bool = False
    today_hourly_temps: list[tuple[int, float]] | None = None
    morning_sunny_ratio: float | None = None
    pv_forecast_today_kwh: float | None = None
    pv_forecast_tomorrow_kwh: float | None = None
    short_cycling: bool = False


@dataclass
class EnergyDecision:
    """Transparent output of one FVE + HDO evaluation tick."""

    mode: str  # one of ENERGY_MODES
    heating_offset: float
    target_boiler_temp: int | None
    should_write_boiler: bool
    target_boiler_on: bool | None = None
    should_write_boiler_on: bool = False
    target_heating_on: bool | None = None
    should_write_heating_on: bool = False
    grid_export_w: float | None = None
    pv_power_w: float | None = None
    battery_soc: float | None = None
    is_high_tariff: bool = False
    battery_vt_bypass: bool = False
    vt_pause_blocked_reason: str | None = None
    sunny_day_expected: bool | None = None
    night_dhw_mode: str = "off"
    night_dhw_active: bool = False
    night_dhw_end_hour: int | None = None
    night_dhw_end_time: str | None = None
    night_dhw_window_weekday: str | None = None
    night_dhw_window_weekend: str | None = None
    night_dhw_learned: bool = False
    night_dhw_days: int = 0
    night_dhw_draws_weekday: int = 0
    night_dhw_draws_weekend: int = 0
    # v0.15.0 smart learning diagnostics
    effective_vt_bypass_soc: int = 0
    effective_pre_vt_boost: float = 0.0
    learned_cooling_rate_c_per_h: float | None = None
    dhw_heat_rate_c_per_min: float | None = None
    night_dhw_lead_min: int | None = None
    midday_dynamic_hours: list[int] | None = None
    defer_reason: str | None = None
    # v0.16.0 Solcast/Forecast.Solar, Anti-Legionella & seasonal switch diagnostics
    pv_forecast_target_kwh: float | None = None
    pv_forecast_net_kwh: float | None = None
    legionella_active: bool = False
    legionella_due: bool = False
    legionella_abort_reason: str | None = None
    days_since_legionella: float | None = None
    summer_standby_active: bool = False
    outdoor_avg_24h: float | None = None


def format_minute_time(minute_of_day: int) -> str:
    """Format minutes since midnight as ``'HH:MM'``."""
    m = int(minute_of_day) % 1440
    return f"{m // 60:02d}:{m % 60:02d}"


def format_minute_window(start_min: int, end_min: int) -> str:
    """Format an overnight minute window such as ``'21:15-07:45'``."""
    return f"{format_minute_time(start_min)}-{format_minute_time(end_min)}"


def format_hour_window(start_hour: int, end_hour: int) -> str:
    """Format an overnight hour window such as ``'22:00-05:00'``."""
    return format_minute_window(int(start_hour) * 60, int(end_hour) * 60)


def _dt_to_slot(dt_local: datetime) -> int:
    return (dt_local.hour * 60 + dt_local.minute) // DHW_SLOT_MINUTES


@dataclass
class DHWUsageProfile:
    """Self-learned 15-minute DHW draw probability profile (weekday vs. weekend)."""

    weekday_slots: list[float] = field(default_factory=lambda: [0.0] * DHW_SLOTS_PER_DAY)
    weekend_slots: list[float] = field(default_factory=lambda: [0.0] * DHW_SLOTS_PER_DAY)
    weekday_days: int = 0
    weekend_days: int = 0
    weekday_draws: int = 0
    weekend_draws: int = 0
    last_history_scan_ts: float | None = None
    last_day_iso: str | None = None
    last_day_weekend: bool = False
    today_draw_slots: list[int] = field(default_factory=list)

    @property
    def total_days(self) -> int:
        return self.weekday_days + self.weekend_days

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": 2,
            "weekday_slots": [round(float(x), 4) for x in self.weekday_slots[:DHW_SLOTS_PER_DAY]],
            "weekend_slots": [round(float(x), 4) for x in self.weekend_slots[:DHW_SLOTS_PER_DAY]],
            "weekday_days": int(self.weekday_days),
            "weekend_days": int(self.weekend_days),
            "weekday_draws": int(self.weekday_draws),
            "weekend_draws": int(self.weekend_draws),
            "last_history_scan_ts": self.last_history_scan_ts,
            "last_day_iso": self.last_day_iso,
            "last_day_weekend": bool(self.last_day_weekend),
            "today_draw_slots": sorted(
                {int(s) for s in self.today_draw_slots if 0 <= int(s) < DHW_SLOTS_PER_DAY}
            ),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> DHWUsageProfile:
        if not isinstance(data, dict):
            return cls()
        # Force an immediate history rescan when upgrading from v1 (24h slots) to v2 (96×15m).
        if data.get("version") != 2 or not isinstance(data.get("weekday_slots"), list):
            return cls()

        def _norm_slots(raw: Any) -> list[float]:
            if isinstance(raw, list) and len(raw) == DHW_SLOTS_PER_DAY:
                return [max(0.0, min(1.0, float(v))) for v in raw]
            return [0.0] * DHW_SLOTS_PER_DAY

        raw_today = data.get("today_draw_slots") or []
        today_slots = sorted(
            {
                int(s)
                for s in raw_today
                if isinstance(s, (int, float)) and 0 <= int(s) < DHW_SLOTS_PER_DAY
            }
        )
        weekday_days = max(0, int(data.get("weekday_days", 0)))
        weekend_days = max(0, int(data.get("weekend_days", 0)))
        # Force an immediate rescan when loading an empty profile (e.g. after a failed v0.14.2 scan).
        last_scan_ts = (
            float(data["last_history_scan_ts"])
            if (
                data.get("last_history_scan_ts") is not None
                and (weekday_days > 0 or weekend_days > 0)
            )
            else None
        )
        return cls(
            weekday_slots=_norm_slots(data.get("weekday_slots")),
            weekend_slots=_norm_slots(data.get("weekend_slots")),
            weekday_days=weekday_days,
            weekend_days=weekend_days,
            weekday_draws=max(0, int(data.get("weekday_draws", 0))),
            weekend_draws=max(0, int(data.get("weekend_draws", 0))),
            last_history_scan_ts=last_scan_ts,
            last_day_iso=(
                str(data["last_day_iso"])
                if data.get("last_day_iso") is not None
                else None
            ),
            last_day_weekend=bool(data.get("last_day_weekend", False)),
            today_draw_slots=today_slots,
        )


def analyze_dhw_history(
    samples: list[tuple[datetime, float]],
    *,
    scan_ts: float | None = None,
) -> DHWUsageProfile:
    """Learn weekday & weekend 15-min DHW draw probabilities from boiler temp history.

    Expects ``samples`` as ``(local_datetime, boiler_temp_c)``.
    A drop ``>= DHW_DRAW_DROP_C`` (1.0 °C) within ``DHW_DRAW_WINDOW_S`` (15 min)
    distinguishes active hot-water draw (shower/bath/washing) from slow passive
    standby loss (~0.05-0.1 °C per 15 min).
    """
    if not samples:
        return DHWUsageProfile(last_history_scan_ts=scan_ts)

    ordered = sorted(samples, key=lambda item: item[0].timestamp())
    weekday_day_draws: dict[str, set[int]] = {}
    weekend_day_draws: dict[str, set[int]] = {}
    weekday_draw_events = 0
    weekend_draw_events = 0

    window: list[tuple[float, float]] = []
    prev_ts: float | None = None

    for dt_local, temp in ordered:
        ts = dt_local.timestamp()
        day_iso = dt_local.date().isoformat()
        is_wknd = dt_local.weekday() >= 5
        bucket = weekend_day_draws if is_wknd else weekday_day_draws
        bucket.setdefault(day_iso, set())

        if prev_ts is not None and (ts - prev_ts) > DHW_MAX_GAP_S:
            window.clear()
        prev_ts = ts

        cutoff = ts - DHW_DRAW_WINDOW_S
        window = [(w_ts, w_t) for (w_ts, w_t) in window if w_ts >= cutoff]
        if window:
            peak_t = max(w_t for _, w_t in window)
            if (peak_t - temp) >= DHW_DRAW_DROP_C:
                slot = _dt_to_slot(dt_local)
                if slot not in bucket[day_iso]:
                    bucket[day_iso].add(slot)
                    if is_wknd:
                        weekend_draw_events += 1
                    else:
                        weekday_draw_events += 1
                window = [(ts, temp)]
                continue
        window.append((ts, temp))

    def _aggregate(day_map: dict[str, set[int]]) -> tuple[list[float], int]:
        n_days = len(day_map)
        if n_days == 0:
            return [0.0] * DHW_SLOTS_PER_DAY, 0
        counts = [0] * DHW_SLOTS_PER_DAY
        for slots in day_map.values():
            for s in slots:
                if 0 <= s < DHW_SLOTS_PER_DAY:
                    counts[s] += 1
        return [round(c / n_days, 4) for c in counts], n_days

    wk_probs, wk_days = _aggregate(weekday_day_draws)
    we_probs, we_days = _aggregate(weekend_day_draws)

    last_dt = ordered[-1][0]
    last_iso = last_dt.date().isoformat()
    last_wknd = last_dt.weekday() >= 5
    today_draws = sorted(
        (weekend_day_draws if last_wknd else weekday_day_draws).get(last_iso, set())
    )
    return DHWUsageProfile(
        weekday_slots=wk_probs,
        weekend_slots=we_probs,
        weekday_days=wk_days,
        weekend_days=we_days,
        weekday_draws=weekday_draw_events,
        weekend_draws=weekend_draw_events,
        last_history_scan_ts=scan_ts,
        last_day_iso=last_iso,
        last_day_weekend=last_wknd,
        today_draw_slots=today_draws,
    )


def record_live_boiler_sample(
    state: EnergyState,
    now_ts: float,
    now_local: datetime,
    boiler_temp: float,
) -> bool:
    """Incrementally update ``state.dhw_profile`` from live 1-minute boiler samples.

    Returns True when persistent profile state changed (new draw slot or midnight rollover).
    """
    profile = state.dhw_profile
    changed = False
    day_iso = now_local.date().isoformat()
    is_wknd = now_local.weekday() >= 5

    if profile.last_day_iso is None:
        profile.last_day_iso = day_iso
        profile.last_day_weekend = is_wknd
        changed = True
    elif profile.last_day_iso != day_iso:
        if profile.last_day_weekend:
            profile.weekend_days = min(60, profile.weekend_days + 1)
            alpha = 1.0 / min(profile.weekend_days, 14)
            target = profile.weekend_slots
        else:
            profile.weekday_days = min(60, profile.weekday_days + 1)
            alpha = 1.0 / min(profile.weekday_days, 14)
            target = profile.weekday_slots
        draws = set(profile.today_draw_slots)
        for s in range(DHW_SLOTS_PER_DAY):
            obs = 1.0 if s in draws else 0.0
            target[s] = round((1.0 - alpha) * target[s] + alpha * obs, 4)
        profile.today_draw_slots = []
        profile.last_day_iso = day_iso
        profile.last_day_weekend = is_wknd
        changed = True

    buf = state.recent_boiler_samples
    if buf and (now_ts - buf[-1][0]) > DHW_MAX_GAP_S:
        buf.clear()
    cutoff = now_ts - DHW_DRAW_WINDOW_S
    buf[:] = [(t_s, val) for (t_s, val) in buf if t_s >= cutoff]

    if buf:
        peak_t = max(val for _, val in buf)
        if (peak_t - boiler_temp) >= DHW_DRAW_DROP_C:
            slot = _dt_to_slot(now_local)
            if slot not in profile.today_draw_slots:
                profile.today_draw_slots.append(slot)
                profile.today_draw_slots.sort()
                if is_wknd:
                    profile.weekend_draws += 1
                else:
                    profile.weekday_draws += 1
                changed = True
            buf[:] = [(now_ts, boiler_temp)]
            return changed

    buf.append((now_ts, boiler_temp))
    return changed


def _heat_bucket_key(outdoor_temp: float | None) -> str:
    if outdoor_temp is None:
        return "default"
    b = int(round(outdoor_temp / 5.0) * 5)
    b = max(-10, min(15, b))
    return f"{b:+d}"


@dataclass
class BoilerHeatProfile:
    """Learned DHW boiler heating speed (°C/min) bucketed by outdoor temperature."""

    buckets: dict[str, dict[str, Any]] = field(default_factory=dict)

    def get_rate(self, outdoor_temp: float | None) -> float | None:
        key = _heat_bucket_key(outdoor_temp)
        entry = self.buckets.get(key)
        if entry and int(entry.get("samples", 0)) >= 1:
            return float(entry["rate_c_per_min"])
        fallback = self.buckets.get("default")
        if fallback and int(fallback.get("samples", 0)) >= 1:
            return float(fallback["rate_c_per_min"])
        return None

    def update(self, outdoor_temp: float | None, rate_c_per_min: float) -> None:
        rate = _clamp(rate_c_per_min, 0.05, 1.5)
        for key in {_heat_bucket_key(outdoor_temp), "default"}:
            entry = self.buckets.get(key)
            if entry is None:
                self.buckets[key] = {"rate_c_per_min": round(rate, 3), "samples": 1}
            else:
                n = int(entry.get("samples", 0)) + 1
                alpha = 0.25 if n > 4 else 1.0 / n
                new_r = (1.0 - alpha) * float(entry["rate_c_per_min"]) + alpha * rate
                self.buckets[key] = {"rate_c_per_min": round(new_r, 3), "samples": n}

    def to_dict(self) -> dict[str, Any]:
        return {"buckets": dict(self.buckets)}

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> BoilerHeatProfile:
        if not isinstance(data, dict) or not isinstance(data.get("buckets"), dict):
            return cls()
        buckets: dict[str, dict[str, Any]] = {}
        for k, v in data["buckets"].items():
            if isinstance(v, dict) and isinstance(v.get("rate_c_per_min"), (int, float)):
                buckets[str(k)] = {
                    "rate_c_per_min": float(v["rate_c_per_min"]),
                    "samples": max(0, int(v.get("samples", 0))),
                }
        return cls(buckets=buckets)


def record_live_boiler_heating(
    state: EnergyState,
    now_ts: float,
    boiler_heating_now: bool,
    boiler_temp: float | None,
    outdoor_temp: float | None,
) -> bool:
    """Learn boiler heating speed (°C/min) from active DHW runs. Returns True on update."""
    if boiler_heating_now:
        if state.dhw_heat_start_ts is None and boiler_temp is not None:
            state.dhw_heat_start_ts = now_ts
            state.dhw_heat_start_temp = float(boiler_temp)
            state.dhw_heat_outdoor_temp = outdoor_temp
        return False

    if state.dhw_heat_start_ts is not None and state.dhw_heat_start_temp is not None:
        dur_s = now_ts - state.dhw_heat_start_ts
        start_t = state.dhw_heat_start_temp
        out_t = state.dhw_heat_outdoor_temp
        state.dhw_heat_start_ts = None
        state.dhw_heat_start_temp = None
        state.dhw_heat_outdoor_temp = None
        if boiler_temp is not None and 300.0 <= dur_s <= 5400.0:
            delta_c = float(boiler_temp) - start_t
            if delta_c >= 2.0:
                rate = delta_c / (dur_s / 60.0)
                state.boiler_heat_profile.update(out_t, rate)
                return True
    return False


def estimate_dhw_preheat_lead_min(
    profile: BoilerHeatProfile,
    current_boiler_temp: float | None,
    target_boiler_temp: float | None,
    outdoor_temp: float | None,
) -> int:
    """Estimate minutes before first morning draw to start DHW reheating."""
    rate = profile.get_rate(outdoor_temp)
    if rate is None or current_boiler_temp is None or target_boiler_temp is None:
        return DHW_PREHEAT_LEAD_MIN
    deficit = float(target_boiler_temp) - float(current_boiler_temp)
    if deficit <= 0.0:
        return 15
    needed_min = deficit / rate + 15.0  # 15 min buffer before shower
    rounded_up = int(math.ceil(needed_min / DHW_SLOT_MINUTES) * DHW_SLOT_MINUTES)
    return int(_clamp(rounded_up, 30, 90))


@dataclass
class PVYieldProfile:
    """Learned daily peak PV production (W) per calendar month."""

    peak_w_by_month: dict[str, dict[str, Any]] = field(default_factory=dict)
    last_day_iso: str | None = None
    today_peak_w: float = 0.0

    def expected_peak_w(self, month: int) -> float | None:
        entry = self.peak_w_by_month.get(f"{int(month):02d}")
        if entry and int(entry.get("days", 0)) >= 3:
            return float(entry["peak_w"])
        return None

    def to_dict(self) -> dict[str, Any]:
        return {
            "peak_w_by_month": dict(self.peak_w_by_month),
            "last_day_iso": self.last_day_iso,
            "today_peak_w": round(float(self.today_peak_w), 1),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> PVYieldProfile:
        if not isinstance(data, dict):
            return cls()
        raw_map = data.get("peak_w_by_month") or {}
        peaks: dict[str, dict[str, Any]] = {}
        if isinstance(raw_map, dict):
            for k, v in raw_map.items():
                if isinstance(v, dict) and isinstance(v.get("peak_w"), (int, float)):
                    peaks[str(k)] = {
                        "peak_w": float(v["peak_w"]),
                        "days": max(0, int(v.get("days", 0))),
                    }
        return cls(
            peak_w_by_month=peaks,
            last_day_iso=(
                str(data["last_day_iso"])
                if data.get("last_day_iso") is not None
                else None
            ),
            today_peak_w=max(0.0, float(data.get("today_peak_w", 0.0))),
        )


def record_live_pv_sample(
    state: EnergyState,
    now_local: datetime,
    pv_power_w: float | None,
) -> bool:
    """Track daily peak PV power and fold completed days into monthly profile."""
    if pv_power_w is None:
        return False
    prof = state.pv_profile
    day_iso = now_local.date().isoformat()
    changed = False

    if prof.last_day_iso is None:
        prof.last_day_iso = day_iso
        prof.today_peak_w = max(0.0, float(pv_power_w))
        return True

    if prof.last_day_iso != day_iso:
        if prof.today_peak_w >= 200.0:
            try:
                prev_month = f"{int(prof.last_day_iso[5:7]):02d}"
            except (ValueError, IndexError):
                prev_month = f"{now_local.month:02d}"
            entry = prof.peak_w_by_month.get(prev_month)
            if entry is None:
                prof.peak_w_by_month[prev_month] = {
                    "peak_w": round(prof.today_peak_w, 1),
                    "days": 1,
                }
            else:
                days = min(60, int(entry.get("days", 0)) + 1)
                alpha = 0.2 if days > 5 else 1.0 / days
                new_peak = (1.0 - alpha) * float(entry["peak_w"]) + alpha * prof.today_peak_w
                prof.peak_w_by_month[prev_month] = {
                    "peak_w": round(new_peak, 1),
                    "days": days,
                }
        prof.last_day_iso = day_iso
        prof.today_peak_w = max(0.0, float(pv_power_w))
        return True

    if float(pv_power_w) > prof.today_peak_w + 50.0:
        prof.today_peak_w = float(pv_power_w)
        changed = True
    return changed


def _cooling_bucket_key(outdoor_temp: float) -> tuple[str, int]:
    b = int(round(outdoor_temp / 3.0) * 3)
    b = max(-12, min(12, b))
    return f"{b:+d}", b


@dataclass
class HouseCoolingProfile:
    """Learned room cooling speed (°C/h) while heating is paused/off, by 3°C buckets."""

    buckets: dict[str, dict[str, Any]] = field(default_factory=dict)

    def get_rate(self, outdoor_temp: float | None) -> float | None:
        if outdoor_temp is None or not self.buckets:
            return None
        exact_key, b = _cooling_bucket_key(outdoor_temp)
        for cand_key in (exact_key, f"{b - 3:+d}", f"{b + 3:+d}"):
            entry = self.buckets.get(cand_key)
            if entry and int(entry.get("samples", 0)) >= 2:
                return float(entry["rate_c_per_h"])
        return None

    def update(self, outdoor_temp: float, rate_c_per_h: float) -> None:
        key, _ = _cooling_bucket_key(outdoor_temp)
        rate = _clamp(rate_c_per_h, 0.0, 2.0)
        entry = self.buckets.get(key)
        if entry is None:
            self.buckets[key] = {"rate_c_per_h": round(rate, 3), "samples": 1}
        else:
            n = min(60, int(entry.get("samples", 0)) + 1)
            alpha = 0.25 if n > 4 else 1.0 / n
            new_r = (1.0 - alpha) * float(entry["rate_c_per_h"]) + alpha * rate
            self.buckets[key] = {"rate_c_per_h": round(new_r, 3), "samples": n}

    def to_dict(self) -> dict[str, Any]:
        return {"buckets": dict(self.buckets)}

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> HouseCoolingProfile:
        if not isinstance(data, dict) or not isinstance(data.get("buckets"), dict):
            return cls()
        buckets: dict[str, dict[str, Any]] = {}
        for k, v in data["buckets"].items():
            if isinstance(v, dict) and isinstance(v.get("rate_c_per_h"), (int, float)):
                buckets[str(k)] = {
                    "rate_c_per_h": float(v["rate_c_per_h"]),
                    "samples": max(0, int(v.get("samples", 0))),
                }
        return cls(buckets=buckets)


def record_live_cooling_sample(
    state: EnergyState,
    now_ts: float,
    heating_on: bool,
    room_temp: float | None,
    outdoor_temp: float | None,
) -> bool:
    """Learn house cooling rate (°C/h) during off/VT-pause windows."""
    if not heating_on:
        if state.cool_track_start_ts is None and room_temp is not None and outdoor_temp is not None:
            state.cool_track_start_ts = now_ts
            state.cool_track_start_room = float(room_temp)
            state.cool_track_outdoor = float(outdoor_temp)
            return False
        if (
            state.cool_track_start_ts is not None
            and (now_ts - state.cool_track_start_ts) >= 10800.0
            and room_temp is not None
        ):
            dur_s = now_ts - state.cool_track_start_ts
            drop = (state.cool_track_start_room or float(room_temp)) - float(room_temp)
            out_t = state.cool_track_outdoor
            state.cool_track_start_ts = now_ts
            state.cool_track_start_room = float(room_temp)
            state.cool_track_outdoor = outdoor_temp
            if out_t is not None and 0.0 <= drop <= 2.5:
                state.cooling_profile.update(out_t, drop / (dur_s / 3600.0))
                return True
        return False

    if state.cool_track_start_ts is not None and state.cool_track_start_room is not None:
        dur_s = now_ts - state.cool_track_start_ts
        start_r = state.cool_track_start_room
        out_t = state.cool_track_outdoor
        state.cool_track_start_ts = None
        state.cool_track_start_room = None
        state.cool_track_outdoor = None
        if room_temp is not None and out_t is not None and 1800.0 <= dur_s <= 10800.0:
            drop = start_r - float(room_temp)
            if 0.0 <= drop <= 2.5:
                state.cooling_profile.update(out_t, drop / (dur_s / 3600.0))
                return True
    return False


def compute_adaptive_pre_vt_boost(
    base_boost: float,
    profile: HouseCoolingProfile,
    outdoor_temp: float | None,
    max_room_drop: float,
) -> tuple[float, float | None]:
    """Scale pre-VT boost by learned house cooling rate vs. allowed room drop."""
    if base_boost <= 0.0:
        return 0.0, profile.get_rate(outdoor_temp)
    rate = profile.get_rate(outdoor_temp)
    if rate is None:
        return round(_clamp(base_boost, 0.0, 3.0), 2), None
    ratio = rate / max(0.2, float(max_room_drop))
    if ratio < 0.25:
        return 0.0, round(rate, 3)
    scaled = _clamp(base_boost * _clamp(ratio, 0.5, 1.5), 0.0, 3.0)
    return round(scaled * 2.0) / 2.0, round(rate, 3)


def compute_effective_vt_bypass_soc(
    base_soc: int, hour: int, sunny_expected: bool | None
) -> int:
    """Dynamically adjust VT battery bypass SoC based on time of day & sun forecast."""
    if base_soc <= 0:
        return 0
    if hour < 12 and sunny_expected is True:
        return max(20, int(base_soc) - 15)
    if hour >= 15 and sunny_expected is False:
        return min(95, int(base_soc) + 10)
    return int(base_soc)


def select_warmest_nt_hours(
    hourly_temps: list[tuple[int, float]],
    vt_windows: list[tuple[int, int]],
    *,
    count: int = 2,
    min_hour: int = 9,
    max_hour: int = 17,
) -> list[int]:
    """Select the ``count`` warmest non-VT daytime hours from hourly forecast."""
    candidates = [
        (int(h), float(t))
        for h, t in hourly_temps
        if min_hour <= int(h) <= max_hour
        and not is_minute_in_windows(int(h) * 60 + 30, vt_windows)
    ]
    if not candidates:
        return []
    candidates.sort(key=lambda item: (-item[1], item[0]))
    return sorted({h for h, _ in candidates[: max(1, count)]})


def _slot_is_active(
    slots: list[float],
    idx: int,
    *,
    min_prob: float = DHW_ACTIVE_SLOT_PROB,
) -> bool:
    """True when ``idx`` has direct draws and >=min_prob density in its 30-min neighborhood."""
    if slots[idx] <= 0.0:
        return False
    if slots[idx] >= min_prob:
        return True
    prev_p = slots[idx - 1] if idx > 0 else 0.0
    next_p = slots[idx + 1] if idx + 1 < DHW_SLOTS_PER_DAY else 0.0
    return (slots[idx] + max(prev_p, next_p)) >= min_prob


def compute_night_dhw_window(
    profile: DHWUsageProfile,
    is_weekend: bool,
    vt_windows: list[tuple[int, int]] | None = None,
    *,
    preheat_lead_min: int = DHW_PREHEAT_LEAD_MIN,
) -> tuple[int, int, bool]:
    """Compute ``(start_min, end_min, learned)`` in minutes since midnight (15-min steps).

    - Evening start: 15 min after the end of the last active evening slot
      (18:00..23:45), clamped to ``19:30..23:30``.
    - Morning end: ``preheat_lead_min`` BEFORE the first active morning slot
      (04:30..11:00) so the boiler finishes reheating before the first shower,
      clamped to ``04:00..10:00``.
    - HDO awareness: if the morning reheat overlaps a high-tariff (VT) window,
      prefers starting right when VT ends if >=45 min remain before the first
      draw; otherwise shifts reheat ahead of VT into cheap NT.
    - ``learned`` is True only when real evening or morning draws were detected.
    """
    default_start, default_end = (
        DHW_DEFAULT_WEEKEND_WINDOW_MIN if is_weekend else DHW_DEFAULT_WEEKDAY_WINDOW_MIN
    )
    slots: list[float] | None = None
    n_days = 0
    if is_weekend and profile.weekend_days >= DHW_MIN_WEEKEND_DAYS:
        slots = profile.weekend_slots
        n_days = profile.weekend_days
    elif not is_weekend and profile.weekday_days >= DHW_MIN_LEARN_DAYS:
        slots = profile.weekday_slots
        n_days = profile.weekday_days
    elif profile.weekday_days >= DHW_MIN_LEARN_DAYS:
        slots = profile.weekday_slots
        n_days = profile.weekday_days

    learned = False
    first_morning_draw_min: int | None = None
    if slots is None:
        start_min, end_min = default_start, default_end
    else:
        min_prob = (
            max(DHW_ACTIVE_SLOT_PROB, DHW_MIN_SLOT_OCCURRENCES / n_days)
            if n_days >= 2
            else DHW_ACTIVE_SLOT_PROB
        )
        # Evening window: slots 72..95 (18:00 .. 23:45)
        evening_active = [
            s for s in range(72, 96) if _slot_is_active(slots, s, min_prob=min_prob)
        ]
        if evening_active:
            # Last active slot ends at (s + 1) * 15; add 15 min settling margin -> (s + 2) * 15.
            start_min = int(_clamp((max(evening_active) + 2) * DHW_SLOT_MINUTES, 19 * 60 + 30, 23 * 60 + 30))
            learned = True
        else:
            start_min = default_start

        # Morning window: slots 18..44 (04:30 .. 11:00)
        morning_active = [
            s for s in range(18, 45) if _slot_is_active(slots, s, min_prob=min_prob)
        ]
        if morning_active:
            first_morning_draw_min = min(morning_active) * DHW_SLOT_MINUTES
            end_min = int(
                _clamp(first_morning_draw_min - preheat_lead_min, 4 * 60, 10 * 60)
            )
            learned = True
        else:
            end_min = default_end

    # HDO awareness: avoid starting morning boiler reheat inside a high-tariff window.
    if vt_windows and (
        is_minute_in_windows(end_min, vt_windows)
        or is_minute_in_windows(end_min + 15, vt_windows)
        or is_minute_in_windows(end_min + 30, vt_windows)
    ):
        # First check if waiting until VT ends still leaves >= 45 min before first draw.
        after_vt: int | None = None
        for vt_s, vt_e in vt_windows:
            if vt_s < vt_e and (
                vt_s <= end_min < vt_e
                or vt_s <= (end_min + 15) < vt_e
                or vt_s <= (end_min + 30) < vt_e
            ):
                after_vt = vt_e
                break
        if (
            after_vt is not None
            and first_morning_draw_min is not None
            and (first_morning_draw_min - after_vt) >= DHW_MIN_POST_VT_PREHEAT_MIN
            and after_vt <= 10 * 60
        ):
            end_min = after_vt
        else:
            # Otherwise shift reheat earlier in 15-min steps so 45 min of NT precede VT.
            while end_min > 4 * 60 and (
                is_minute_in_windows(end_min, vt_windows)
                or is_minute_in_windows(end_min + 30, vt_windows)
            ):
                end_min -= DHW_SLOT_MINUTES

    return start_min, end_min, learned


@dataclass
class SeasonalTracker:
    """Rolling 24-hour outdoor temperature average for automatic Summer/Winter switch."""

    samples: list[tuple[float, float]] = field(default_factory=list)
    summer_standby_active: bool = False
    # Runtime-only manual override latch (not persisted).
    manual_override_until: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "samples": [
                [round(float(ts), 1), round(float(t), 2)]
                for ts, t in self.samples[-48:]
            ],
            "summer_standby_active": bool(self.summer_standby_active),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> SeasonalTracker:
        if not isinstance(data, dict):
            return cls()
        raw = data.get("samples") or []
        samples: list[tuple[float, float]] = []
        if isinstance(raw, list):
            for item in raw[-48:]:
                if (
                    isinstance(item, (list, tuple))
                    and len(item) == 2
                    and isinstance(item[0], (int, float))
                    and isinstance(item[1], (int, float))
                ):
                    samples.append((float(item[0]), float(item[1])))
        return cls(
            samples=samples,
            summer_standby_active=bool(data.get("summer_standby_active", False)),
        )


def record_outdoor_temp_for_season(
    state: EnergyState, now_ts: float, outdoor_temp: float | None
) -> bool:
    """Sample outdoor temperature every 30 min for the rolling 24h seasonal average."""
    if outdoor_temp is None:
        return False
    tr = state.seasonal
    if tr.samples and (now_ts - tr.samples[-1][0]) < SEASONAL_SAMPLE_INTERVAL_S:
        return False
    cutoff = now_ts - SEASONAL_WINDOW_S
    tr.samples = [(ts, t) for ts, t in tr.samples if ts >= cutoff][-47:]
    tr.samples.append((round(now_ts, 1), round(float(outdoor_temp), 2)))
    return True


def compute_24h_avg_outdoor_temp(
    state: EnergyState, now_ts: float
) -> float | None:
    """Return 24h average outdoor temperature once >=12 samples span >=12 h."""
    cutoff = now_ts - SEASONAL_WINDOW_S
    valid = [(ts, t) for ts, t in state.seasonal.samples if ts >= cutoff]
    if len(valid) < SEASONAL_MIN_SAMPLES:
        return None
    if (valid[-1][0] - valid[0][0]) < SEASONAL_MIN_SPAN_S:
        return None
    return round(sum(t for _, t in valid) / len(valid), 2)


@dataclass
class EnergyState:
    """Persisted per-pump FVE + HDO optimizer state."""

    enabled: bool = False
    baseline_boiler_temp: int | None = None
    baseline_boiler_on: bool | None = None
    baseline_heating_on: bool | None = None
    paused_boiler_by_energy: bool = False
    paused_heating_by_energy: bool = False
    solar_active: bool = False
    vt_bypass_active: bool = False
    surplus_since_ts: float | None = None
    deficit_since_ts: float | None = None
    last_boiler_write_ts: float | None = None
    dhw_profile: DHWUsageProfile = field(default_factory=DHWUsageProfile)
    boiler_heat_profile: BoilerHeatProfile = field(default_factory=BoilerHeatProfile)
    pv_profile: PVYieldProfile = field(default_factory=PVYieldProfile)
    cooling_profile: HouseCoolingProfile = field(default_factory=HouseCoolingProfile)
    last_legionella_ts: float | None = None
    legionella_active: bool = False
    legionella_started_ts: float | None = None
    legionella_cooldown_until_ts: float | None = None
    legionella_abort_reason: str | None = None
    seasonal: SeasonalTracker = field(default_factory=SeasonalTracker)
    recent_boiler_samples: list[tuple[float, float]] = field(default_factory=list)
    # Runtime-only guard hysteresis, learning trackers & manual override state (not persisted).
    legionella_hot_since_ts: float | None = None
    legionella_progress_temp: float | None = None
    legionella_progress_ts: float | None = None
    dhw_heat_start_ts: float | None = None
    dhw_heat_start_temp: float | None = None
    dhw_heat_outdoor_temp: float | None = None
    cool_track_start_ts: float | None = None
    cool_track_start_room: float | None = None
    cool_track_outdoor: float | None = None
    vt_boiler_guard_active: bool = False
    vt_outdoor_guard_active: bool = False
    vt_room_guard_active: bool = False
    manual_vt_boiler_override: bool = False
    manual_vt_heating_override: bool = False
    manual_boiler_temp_override_mode: str | None = None
    manual_boiler_temp_override_until: float | None = None
    restore_pending: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "baseline_boiler_temp": self.baseline_boiler_temp,
            "baseline_boiler_on": self.baseline_boiler_on,
            "baseline_heating_on": self.baseline_heating_on,
            "paused_boiler_by_energy": self.paused_boiler_by_energy,
            "paused_heating_by_energy": self.paused_heating_by_energy,
            "solar_active": self.solar_active,
            "last_boiler_write_ts": self.last_boiler_write_ts,
            "dhw_profile": self.dhw_profile.to_dict(),
            "boiler_heat_profile": self.boiler_heat_profile.to_dict(),
            "pv_profile": self.pv_profile.to_dict(),
            "cooling_profile": self.cooling_profile.to_dict(),
            "last_legionella_ts": self.last_legionella_ts,
            "legionella_active": bool(self.legionella_active),
            "legionella_started_ts": self.legionella_started_ts,
            "legionella_cooldown_until_ts": self.legionella_cooldown_until_ts,
            "legionella_abort_reason": self.legionella_abort_reason,
            "seasonal": self.seasonal.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> EnergyState:
        return cls(
            enabled=bool(data.get("enabled", False)),
            baseline_boiler_temp=(
                int(data["baseline_boiler_temp"])
                if data.get("baseline_boiler_temp") is not None
                else None
            ),
            baseline_boiler_on=(
                bool(data["baseline_boiler_on"])
                if data.get("baseline_boiler_on") is not None
                else None
            ),
            baseline_heating_on=(
                bool(data["baseline_heating_on"])
                if data.get("baseline_heating_on") is not None
                else None
            ),
            paused_boiler_by_energy=bool(data.get("paused_boiler_by_energy", False)),
            paused_heating_by_energy=bool(data.get("paused_heating_by_energy", False)),
            solar_active=bool(data.get("solar_active", False)),
            last_boiler_write_ts=(
                float(data["last_boiler_write_ts"])
                if data.get("last_boiler_write_ts") is not None
                else None
            ),
            dhw_profile=DHWUsageProfile.from_dict(data.get("dhw_profile")),
            boiler_heat_profile=BoilerHeatProfile.from_dict(
                data.get("boiler_heat_profile")
            ),
            pv_profile=PVYieldProfile.from_dict(data.get("pv_profile")),
            cooling_profile=HouseCoolingProfile.from_dict(data.get("cooling_profile")),
            last_legionella_ts=(
                float(data["last_legionella_ts"])
                if data.get("last_legionella_ts") is not None
                else None
            ),
            legionella_active=bool(data.get("legionella_active", False)),
            legionella_started_ts=(
                float(data["legionella_started_ts"])
                if data.get("legionella_started_ts") is not None
                else None
            ),
            legionella_cooldown_until_ts=(
                float(data["legionella_cooldown_until_ts"])
                if data.get("legionella_cooldown_until_ts") is not None
                else None
            ),
            legionella_abort_reason=(
                str(data["legionella_abort_reason"])
                if data.get("legionella_abort_reason") is not None
                else None
            ),
            seasonal=SeasonalTracker.from_dict(data.get("seasonal")),
        )


def evaluate_energy(
    state: EnergyState,
    config: EnergyConfig,
    inputs: EnergyInputs,
) -> EnergyDecision:
    """Evaluate PV surplus, sunny-day deferral, and HDO tariff state."""
    grid_export_w: float | None = None
    if inputs.grid_power_w is not None:
        grid_export_w = (
            inputs.grid_power_w if config.grid_export_positive else -inputs.grid_power_w
        )

    if not state.enabled:
        state.solar_active = False
        state.vt_bypass_active = False
        state.surplus_since_ts = None
        state.deficit_since_ts = None
        return EnergyDecision(
            mode="disabled",
            heating_offset=0.0,
            target_boiler_temp=None,
            should_write_boiler=False,
            grid_export_w=round(grid_export_w, 1) if grid_export_w is not None else None,
            pv_power_w=inputs.pv_power_w,
            battery_soc=inputs.battery_soc,
            is_high_tariff=False,
            sunny_day_expected=inputs.sunny_day_expected,
        )

    if inputs.vacation_active:
        state.solar_active = False
        state.vt_bypass_active = False
        state.surplus_since_ts = None
        state.deficit_since_ts = None
        state.vt_boiler_guard_active = False
        state.vt_outdoor_guard_active = False
        state.vt_room_guard_active = False
        state.manual_vt_boiler_override = False
        state.manual_vt_heating_override = False
        state.manual_boiler_temp_override_mode = None
        state.manual_boiler_temp_override_until = None
        state.legionella_active = False
        state.legionella_started_ts = None
        state.legionella_hot_since_ts = None
        state.legionella_progress_temp = None
        state.legionella_progress_ts = None

        # Restore any switches paused during VT unless Vacation itself turns boiler off.
        vac_boiler_on: bool | None = None
        vac_write_boiler_on = False
        if state.paused_boiler_by_energy:
            if inputs.vacation_turn_off_boiler:
                # Vacation owns keeping the boiler OFF; never turn it back ON mid-vacation.
                state.paused_boiler_by_energy = False
            else:
                restore_b = (
                    state.baseline_boiler_on
                    if state.baseline_boiler_on is not None
                    else True
                )
                vac_boiler_on = restore_b
                vac_write_boiler_on = inputs.boiler_on != restore_b
                if not vac_write_boiler_on:
                    state.paused_boiler_by_energy = False

        vac_heating_on: bool | None = None
        vac_write_heating_on = False
        if state.paused_heating_by_energy:
            restore_h = (
                state.baseline_heating_on
                if state.baseline_heating_on is not None
                else True
            )
            vac_heating_on = restore_h
            vac_write_heating_on = inputs.heating_on != restore_h
            if not vac_write_heating_on:
                state.paused_heating_by_energy = False

        # When Vacation keeps DHW running, restore boiler setpoint to baseline so
        # it does not stay stuck at an eco/solar temp (e.g. 40 °C or 56 °C).
        vac_target_boiler: int | None = None
        vac_write_boiler = False
        if (
            not inputs.vacation_turn_off_boiler
            and state.baseline_boiler_temp is not None
            and inputs.current_boiler_temp is not None
            and int(inputs.current_boiler_temp) != state.baseline_boiler_temp
        ):
            rate_ok = (
                state.last_boiler_write_ts is None
                or (inputs.now_ts - state.last_boiler_write_ts)
                >= BOILER_WRITE_MIN_INTERVAL_S
            )
            vac_target_boiler = state.baseline_boiler_temp
            vac_write_boiler = rate_ok

        return EnergyDecision(
            mode="paused_vacation",
            heating_offset=0.0,
            target_boiler_temp=vac_target_boiler,
            should_write_boiler=vac_write_boiler,
            target_boiler_on=vac_boiler_on,
            should_write_boiler_on=vac_write_boiler_on,
            target_heating_on=vac_heating_on,
            should_write_heating_on=vac_write_heating_on,
            grid_export_w=round(grid_export_w, 1) if grid_export_w is not None else None,
            pv_power_w=inputs.pv_power_w,
            battery_soc=inputs.battery_soc,
            is_high_tariff=False,
            sunny_day_expected=inputs.sunny_day_expected,
        )

    if state.baseline_boiler_temp is None and inputs.current_boiler_temp is not None:
        state.baseline_boiler_temp = int(inputs.current_boiler_temp)

    # --- 1. PV Surplus evaluation with sustain & import hysteresis ---------
    has_pv_source = grid_export_w is not None or inputs.pv_power_w is not None
    if has_pv_source:
        soc_ok_start = (
            inputs.battery_soc is None
            or inputs.battery_soc >= float(config.min_battery_soc)
        )
        soc_ok_hold = (
            inputs.battery_soc is None
            or inputs.battery_soc
            >= float(config.min_battery_soc) - BATTERY_HYSTERESIS_PCT
        )

        pv_allows_solar = (
            inputs.pv_power_w is None or inputs.pv_power_w >= PV_SOLAR_MIN_PROD_W
        )
        if grid_export_w is not None and config.pv_use_production and inputs.pv_power_w is not None:
            # Hybrid battery inverters (GoodWe, etc.) hold grid export ~0 W while
            # charging the battery. Allow triggering directly from PV production
            # once battery SoC >= min_battery_soc, while still stopping if the
            # grid starts importing or PV production collapses.
            power_start = pv_allows_solar and (
                grid_export_w >= float(config.surplus_start_w)
                or inputs.pv_power_w >= float(config.surplus_start_w)
            )
            power_deficit = (
                grid_export_w < -float(config.surplus_stop_w)
                or (
                    inputs.pv_power_w < float(config.surplus_stop_w)
                    and grid_export_w < float(config.surplus_stop_w)
                )
            )
        elif grid_export_w is not None:
            power_start = pv_allows_solar and grid_export_w >= float(config.surplus_start_w)
            # While running on solar boost, heat pump consumes part of surplus:
            # only treat as deficit once grid is actually importing > surplus_stop_w.
            power_deficit = grid_export_w < -float(config.surplus_stop_w)
        else:
            assert inputs.pv_power_w is not None
            power_start = inputs.pv_power_w >= float(config.surplus_start_w)
            power_deficit = inputs.pv_power_w < float(config.surplus_stop_w)

        if not state.solar_active:
            state.deficit_since_ts = None
            if soc_ok_start and power_start:
                if state.surplus_since_ts is None:
                    state.surplus_since_ts = inputs.now_ts
                if (inputs.now_ts - state.surplus_since_ts) >= SOLAR_START_SUSTAIN_S:
                    state.solar_active = True
                    state.surplus_since_ts = None
            else:
                state.surplus_since_ts = None
        else:
            state.surplus_since_ts = None
            if not soc_ok_hold or power_deficit:
                if state.deficit_since_ts is None:
                    state.deficit_since_ts = inputs.now_ts
                if (inputs.now_ts - state.deficit_since_ts) >= SOLAR_STOP_HOLD_S:
                    state.solar_active = False
                    state.deficit_since_ts = None
            else:
                state.deficit_since_ts = None
    else:
        state.solar_active = False
        state.surplus_since_ts = None
        state.deficit_since_ts = None

    # --- 2. HDO Tariff (NT / VT), Solcast/Forecast.Solar kWh & battery bypass
    target_pv_kwh = (
        inputs.pv_forecast_tomorrow_kwh
        if inputs.now_local.hour >= config.defer_start_hour
        else inputs.pv_forecast_today_kwh
    )
    bat_need_kwh = (
        max(
            0.0,
            (float(config.min_battery_soc) - inputs.battery_soc)
            / 100.0
            * float(config.battery_capacity_kwh),
        )
        if config.battery_capacity_kwh > 0.0 and inputs.battery_soc is not None
        else 0.0
    )
    net_pv_kwh = (
        round(max(0.0, target_pv_kwh - bat_need_kwh), 2)
        if target_pv_kwh is not None
        else None
    )

    vt_windows = parse_time_windows(config.hdo_vt_schedule)
    minute_of_day = inputs.now_local.hour * 60 + inputs.now_local.minute
    if inputs.hdo_low_tariff is not None:
        is_high_tariff = not inputs.hdo_low_tariff
    else:
        is_high_tariff = is_minute_in_windows(minute_of_day, vt_windows)

    if inputs.now_local.hour < 12 and inputs.pv_forecast_today_kwh is not None:
        bypass_sunny: bool | None = (
            inputs.pv_forecast_today_kwh >= float(config.pv_forecast_min_kwh)
        )
    elif inputs.now_local.hour >= 15 and inputs.pv_forecast_tomorrow_kwh is not None:
        bypass_sunny = (
            inputs.pv_forecast_tomorrow_kwh >= float(config.pv_forecast_min_kwh)
        )
    else:
        bypass_sunny = inputs.sunny_day_expected

    effective_vt_bypass_soc = compute_effective_vt_bypass_soc(
        config.vt_battery_bypass_soc,
        inputs.now_local.hour,
        bypass_sunny,
    )
    if (
        is_high_tariff
        and effective_vt_bypass_soc > 0
        and inputs.battery_soc is not None
    ):
        if not state.vt_bypass_active:
            if inputs.battery_soc >= float(effective_vt_bypass_soc):
                state.vt_bypass_active = True
        else:
            if inputs.battery_soc < float(effective_vt_bypass_soc) - VT_BYPASS_HYSTERESIS_PCT:
                state.vt_bypass_active = False
    else:
        state.vt_bypass_active = False
    battery_vt_bypass = is_high_tariff and state.vt_bypass_active

    effective_pre_vt_boost, learned_cooling_rate = compute_adaptive_pre_vt_boost(
        config.pre_vt_boost,
        state.cooling_profile,
        inputs.outdoor_temp,
        config.vt_pause_max_room_drop,
    )
    mins_to_vt = minutes_until_next_window(minute_of_day, vt_windows)
    is_pre_vt = (
        not is_high_tariff
        and mins_to_vt is not None
        and 0 < mins_to_vt <= PRE_VT_LOOKAHEAD_MIN
        and effective_pre_vt_boost > 0.0
    )

    # --- 3. Sunny-day deferral, self-learning night DHW eco, midday COP ----
    in_defer_span = is_in_deferral_window(
        inputs.now_local.hour, config.defer_start_hour, config.defer_fallback_hour
    )
    target_month = (
        (inputs.now_local.month % 12) + 1
        if (
            inputs.now_local.hour >= config.defer_start_hour
            and inputs.now_local.day >= 28
        )
        else inputs.now_local.month
    )
    expected_pv_peak = state.pv_profile.expected_peak_w(target_month)
    pv_yield_low = (
        expected_pv_peak is not None
        and expected_pv_peak < 0.85 * float(config.surplus_start_w)
    )
    sunny_ok = (
        inputs.morning_sunny_ratio >= 0.4
        if inputs.morning_sunny_ratio is not None
        else inputs.sunny_day_expected is True
    )
    early_morning_abort = (
        9 <= inputs.now_local.hour < config.defer_fallback_hour
        and inputs.sunny_day_expected is False
        and (inputs.pv_power_w is None or inputs.pv_power_w < 200.0)
    )
    smart_extend = (
        config.defer_enabled
        and inputs.now_local.hour == config.defer_fallback_hour
        and inputs.pv_power_w is not None
        and inputs.pv_power_w >= float(config.surplus_start_w) * 0.5
        and (
            inputs.boiler_temperature is None
            or inputs.boiler_temperature >= float(config.eco_boiler_temp) + 2.0
        )
    )
    defer_reason: str | None = None
    if not config.defer_enabled:
        solar_deferral_active = False
    elif smart_extend:
        solar_deferral_active = True
        defer_reason = "morning_pv_extend"
    elif in_defer_span:
        if net_pv_kwh is not None:
            if net_pv_kwh >= float(config.pv_forecast_min_kwh):
                solar_deferral_active = True
                defer_reason = "pv_forecast_kwh"
            else:
                solar_deferral_active = False
                defer_reason = "pv_forecast_low"
        elif pv_yield_low:
            solar_deferral_active = False
            defer_reason = "pv_yield_low"
        elif early_morning_abort:
            solar_deferral_active = False
            defer_reason = "morning_cloudy_abort"
        elif sunny_ok:
            solar_deferral_active = True
            defer_reason = (
                "morning_sunny"
                if inputs.morning_sunny_ratio is not None
                else "sunny_forecast"
            )
        else:
            solar_deferral_active = False
    else:
        solar_deferral_active = False

    eff_night_mode = (
        config.night_dhw_mode
        if config.night_dhw_mode in ("off", "auto", "manual")
        else "off"
    )
    if eff_night_mode == "off" and config.night_dhw_enabled:
        eff_night_mode = "auto"

    dhw_heat_rate = state.boiler_heat_profile.get_rate(inputs.outdoor_temp)
    preheat_lead_min = estimate_dhw_preheat_lead_min(
        state.boiler_heat_profile,
        inputs.boiler_temperature,
        state.baseline_boiler_temp,
        inputs.outdoor_temp,
    )
    if eff_night_mode == "manual":
        wk_start = we_start = int(_clamp(config.night_dhw_start_hour, 18, 23)) * 60
        wk_end = we_end = int(_clamp(config.night_dhw_end_hour, 4, 10)) * 60
        night_dhw_learned = False
    elif eff_night_mode == "auto":
        wk_start, wk_end, wk_learned = compute_night_dhw_window(
            state.dhw_profile, False, vt_windows, preheat_lead_min=preheat_lead_min
        )
        we_start, we_end, we_learned = compute_night_dhw_window(
            state.dhw_profile, True, vt_windows, preheat_lead_min=preheat_lead_min
        )
        night_dhw_learned = wk_learned or we_learned
    else:
        wk_start, wk_end = DHW_DEFAULT_WEEKDAY_WINDOW_MIN
        we_start, we_end = DHW_DEFAULT_WEEKEND_WINDOW_MIN
        night_dhw_learned = False

    is_weekend_now = inputs.now_local.weekday() >= 5
    cur_night_start = we_start if is_weekend_now else wk_start
    cur_night_end = we_end if is_weekend_now else wk_end
    in_night_dhw_span = (
        minute_of_day >= cur_night_start or minute_of_day < cur_night_end
    )
    night_dhw_active = eff_night_mode != "off" and in_night_dhw_span
    night_dhw_window_weekday = (
        format_minute_window(wk_start, wk_end) if eff_night_mode != "off" else None
    )
    night_dhw_window_weekend = (
        format_minute_window(we_start, we_end) if eff_night_mode != "off" else None
    )

    midday_dynamic_hours: list[int] | None = None
    if config.midday_boiler_enabled and inputs.today_hourly_temps:
        midday_dynamic_hours = (
            select_warmest_nt_hours(inputs.today_hourly_temps, vt_windows) or None
        )
    if midday_dynamic_hours:
        in_midday_span = inputs.now_local.hour in midday_dynamic_hours
    else:
        in_midday_span = is_in_deferral_window(
            inputs.now_local.hour, config.midday_start_hour, config.midday_end_hour
        )
    midday_cop_active = (
        config.midday_boiler_enabled
        and in_midday_span
        and config.midday_boiler_boost > 0
    )

    # --- 4. Resolve priority mode, heating offset, and boiler setpoint -----
    baseline_boiler = state.baseline_boiler_temp
    eco_boiler = (
        min(int(config.eco_boiler_temp), baseline_boiler)
        if baseline_boiler is not None
        else int(config.eco_boiler_temp)
    )
    solar_boiler = (
        max(int(config.solar_boiler_temp), baseline_boiler)
        if baseline_boiler is not None
        else int(config.solar_boiler_temp)
    )
    midday_boiler = (
        min(MAX_BOILER_TEMP_C, baseline_boiler + int(config.midday_boiler_boost))
        if baseline_boiler is not None
        else None
    )

    if state.solar_active:
        mode = "solar_surplus"
        heating_offset = round(_clamp(config.solar_heating_boost, 0.0, 5.0), 2)
        target_boiler = solar_boiler
    elif battery_vt_bypass:
        mode = "vt_battery_bypass"
        heating_offset = 0.0
        target_boiler = (
            eco_boiler
            if (solar_deferral_active or night_dhw_active)
            else baseline_boiler
        )
    elif is_high_tariff:
        mode = "high_tariff"
        heating_offset = round(_clamp(config.vt_heating_offset, -5.0, 0.0), 2)
        target_boiler = (
            eco_boiler
            if (config.vt_defer_boiler or solar_deferral_active or night_dhw_active)
            else baseline_boiler
        )
    elif solar_deferral_active:
        mode = "solar_deferral"
        heating_offset = (
            effective_pre_vt_boost if is_pre_vt else 0.0
        )
        target_boiler = eco_boiler
    elif night_dhw_active:
        mode = "night_dhw_eco"
        heating_offset = (
            effective_pre_vt_boost if is_pre_vt else 0.0
        )
        target_boiler = eco_boiler
    elif is_pre_vt:
        mode = "pre_high_tariff"
        heating_offset = effective_pre_vt_boost
        target_boiler = midday_boiler if midday_cop_active else baseline_boiler
    elif midday_cop_active:
        mode = "midday_cop_boost"
        heating_offset = 0.0
        target_boiler = midday_boiler
    else:
        mode = "normal"
        heating_offset = 0.0
        target_boiler = baseline_boiler

    # --- 4b. Smart Anti-Legionella disinfection cycle ---------------------
    legionella_due = False
    legionella_just_aborted = False
    days_since_legionella: float | None = None
    if config.legionella_enabled:
        leg_target = min(MAX_BOILER_TEMP_C, int(config.legionella_temp))
        completed = False
        if inputs.boiler_temperature is not None:
            if inputs.boiler_temperature >= float(leg_target):
                completed = True
            elif inputs.boiler_temperature >= float(leg_target) - 1.0:
                if state.legionella_hot_since_ts is None:
                    state.legionella_hot_since_ts = inputs.now_ts
                elif (inputs.now_ts - state.legionella_hot_since_ts) >= LEGIONELLA_HOLD_S:
                    completed = True
            else:
                state.legionella_hot_since_ts = None

        if completed:
            state.last_legionella_ts = inputs.now_ts
            state.legionella_active = False
            state.legionella_started_ts = None
            state.legionella_hot_since_ts = None
            state.legionella_progress_temp = None
            state.legionella_progress_ts = None
            state.legionella_abort_reason = None
            state.legionella_cooldown_until_ts = None

        if state.last_legionella_ts is not None:
            days_since_legionella = round(
                (inputs.now_ts - state.last_legionella_ts) / 86400.0, 1
            )
        legionella_due = (
            state.last_legionella_ts is None
            or (inputs.now_ts - state.last_legionella_ts)
            >= float(config.legionella_interval_days) * 86400.0
        )
        legionella_overdue = (
            state.last_legionella_ts is not None
            and (inputs.now_ts - state.last_legionella_ts)
            >= float(config.legionella_interval_days + LEGIONELLA_OVERDUE_GRACE_DAYS)
            * 86400.0
        )
        in_legionella_cooldown = (
            state.legionella_cooldown_until_ts is not None
            and inputs.now_ts < state.legionella_cooldown_until_ts
        )
        if (
            not state.legionella_active
            and legionella_due
            and not in_legionella_cooldown
            and not inputs.short_cycling
            and not is_high_tariff
            and inputs.boiler_on
            and (
                state.solar_active
                or midday_cop_active
                or (legionella_overdue and 10 <= inputs.now_local.hour <= 16)
            )
        ):
            state.legionella_active = True
            state.legionella_started_ts = inputs.now_ts
            state.legionella_abort_reason = None
            state.legionella_progress_temp = (
                float(inputs.boiler_temperature)
                if inputs.boiler_temperature is not None
                else None
            )
            state.legionella_progress_ts = inputs.now_ts

        if state.legionella_active:
            if state.legionella_started_ts is None:
                state.legionella_started_ts = inputs.now_ts
            if inputs.boiler_temperature is not None:
                if (
                    state.legionella_progress_temp is None
                    or inputs.boiler_temperature
                    >= state.legionella_progress_temp + LEGIONELLA_STALL_MIN_RISE_C
                ):
                    state.legionella_progress_temp = float(inputs.boiler_temperature)
                    state.legionella_progress_ts = inputs.now_ts

            abort_reason: str | None = None
            if inputs.short_cycling:
                abort_reason = "short_cycling"
            elif (
                inputs.now_ts - state.legionella_started_ts
            ) >= LEGIONELLA_MAX_DURATION_S:
                abort_reason = "timeout"
            elif (
                not is_high_tariff
                and inputs.boiler_temperature is not None
                and inputs.boiler_temperature >= 50.0
                and state.legionella_progress_ts is not None
                and (inputs.now_ts - state.legionella_progress_ts)
                >= LEGIONELLA_STALL_WINDOW_S
            ):
                abort_reason = "temp_stalled"

            if abort_reason is not None:
                state.legionella_active = False
                state.legionella_started_ts = None
                state.legionella_hot_since_ts = None
                state.legionella_progress_temp = None
                state.legionella_progress_ts = None
                state.legionella_cooldown_until_ts = (
                    inputs.now_ts + LEGIONELLA_ABORT_COOLDOWN_S
                )
                state.legionella_abort_reason = abort_reason
                legionella_just_aborted = True

        if state.legionella_active and (
            not is_high_tariff or state.solar_active or battery_vt_bypass
        ):
            target_boiler = leg_target
            if mode != "solar_surplus":
                mode = "legionella"
    else:
        state.legionella_active = False
        state.legionella_started_ts = None
        state.legionella_hot_since_ts = None
        state.legionella_progress_temp = None
        state.legionella_progress_ts = None
        state.legionella_abort_reason = None
        state.legionella_cooldown_until_ts = None

    # --- 5. High-tariff switch pausing (boiler_on / heating_on) + safety ---
    target_boiler_on: bool | None = None
    should_write_boiler_on = False
    target_heating_on: bool | None = None
    should_write_heating_on = False
    vt_pause_blocked_reason: str | None = None

    if mode == "high_tariff":
        # 5a. Boiler pause during VT (with hysteresis, Boost, and manual override guards).
        if inputs.boiler_temperature is not None:
            if inputs.boiler_temperature < float(config.vt_boiler_min_temp):
                state.vt_boiler_guard_active = True
            elif inputs.boiler_temperature >= float(config.vt_boiler_min_temp) + VT_BOILER_GUARD_HYSTERESIS_C:
                state.vt_boiler_guard_active = False

        boiler_pause_blocked = (
            state.vt_boiler_guard_active
            or inputs.boiler_boost
            or state.manual_vt_boiler_override
        )
        if config.vt_boiler_off:
            if not boiler_pause_blocked:
                if inputs.boiler_on or state.paused_boiler_by_energy:
                    if not state.paused_boiler_by_energy:
                        state.baseline_boiler_on = inputs.boiler_on
                    state.paused_boiler_by_energy = True
                    target_boiler_on = False
                    should_write_boiler_on = inputs.boiler_on is True
            elif state.paused_boiler_by_energy:
                restore_b = (
                    state.baseline_boiler_on
                    if state.baseline_boiler_on is not None
                    else True
                )
                target_boiler_on = restore_b
                should_write_boiler_on = inputs.boiler_on != restore_b
                if not should_write_boiler_on:
                    state.paused_boiler_by_energy = False
        elif state.paused_boiler_by_energy:
            restore_b = (
                state.baseline_boiler_on
                if state.baseline_boiler_on is not None
                else True
            )
            target_boiler_on = restore_b
            should_write_boiler_on = inputs.boiler_on != restore_b
            if not should_write_boiler_on:
                state.paused_boiler_by_energy = False

        # 5b. Heating pause during VT (with hysteresis, Boost, and manual override guards).
        if inputs.outdoor_temp is not None:
            if inputs.outdoor_temp < float(config.vt_pause_min_outdoor_temp):
                state.vt_outdoor_guard_active = True
            elif inputs.outdoor_temp >= float(config.vt_pause_min_outdoor_temp) + VT_OUTDOOR_GUARD_HYSTERESIS_C:
                state.vt_outdoor_guard_active = False

        if inputs.room_temp is not None and inputs.target_room_temp is not None:
            room_drop = round(inputs.target_room_temp - inputs.room_temp, 4)
            if room_drop >= float(config.vt_pause_max_room_drop):
                state.vt_room_guard_active = True
            elif room_drop <= round(
                max(0.0, float(config.vt_pause_max_room_drop) - VT_ROOM_GUARD_HYSTERESIS_C),
                4,
            ):
                state.vt_room_guard_active = False

        if config.vt_heating_pause:
            if state.vt_outdoor_guard_active:
                vt_pause_blocked_reason = "outdoor_cold"
            elif state.vt_room_guard_active:
                vt_pause_blocked_reason = "room_drop"
            elif inputs.heating_boost:
                vt_pause_blocked_reason = "boost"
            elif state.manual_vt_heating_override:
                vt_pause_blocked_reason = "manual_override"

            if vt_pause_blocked_reason is None:
                if inputs.heating_on or state.paused_heating_by_energy:
                    if not state.paused_heating_by_energy:
                        state.baseline_heating_on = inputs.heating_on
                    state.paused_heating_by_energy = True
                    target_heating_on = False
                    should_write_heating_on = inputs.heating_on is True
            elif state.paused_heating_by_energy:
                restore_h = (
                    state.baseline_heating_on
                    if state.baseline_heating_on is not None
                    else True
                )
                target_heating_on = restore_h
                should_write_heating_on = inputs.heating_on != restore_h
                if not should_write_heating_on:
                    state.paused_heating_by_energy = False
        elif state.paused_heating_by_energy:
            restore_h = (
                state.baseline_heating_on
                if state.baseline_heating_on is not None
                else True
            )
            target_heating_on = restore_h
            should_write_heating_on = inputs.heating_on != restore_h
            if not should_write_heating_on:
                state.paused_heating_by_energy = False
    else:
        # Outside active VT restriction (NT, solar surplus, or battery bypass):
        # reset VT guard/override latches and restore any switches paused by optimizer.
        state.vt_boiler_guard_active = False
        state.vt_outdoor_guard_active = False
        state.vt_room_guard_active = False
        state.manual_vt_boiler_override = False
        state.manual_vt_heating_override = False

        if state.paused_boiler_by_energy:
            restore_b = (
                state.baseline_boiler_on
                if state.baseline_boiler_on is not None
                else True
            )
            target_boiler_on = restore_b
            should_write_boiler_on = inputs.boiler_on != restore_b
            if not should_write_boiler_on:
                state.paused_boiler_by_energy = False

        if state.paused_heating_by_energy:
            restore_h = (
                state.baseline_heating_on
                if state.baseline_heating_on is not None
                else True
            )
            target_heating_on = restore_h
            should_write_heating_on = inputs.heating_on != restore_h
            if not should_write_heating_on:
                state.paused_heating_by_energy = False

    # --- 5c. Automatic Summer / Winter seasonal switch ---------------------
    outdoor_avg_24h = compute_24h_avg_outdoor_temp(state, inputs.now_ts)
    if config.seasonal_enabled:
        if outdoor_avg_24h is not None:
            if (
                not state.seasonal.summer_standby_active
                and outdoor_avg_24h >= float(config.summer_off_temp)
                and (
                    state.seasonal.manual_override_until is None
                    or inputs.now_ts >= state.seasonal.manual_override_until
                )
            ):
                state.seasonal.summer_standby_active = True
                state.paused_heating_by_energy = False
            elif (
                state.seasonal.summer_standby_active
                and outdoor_avg_24h <= float(config.winter_on_temp)
            ):
                state.seasonal.summer_standby_active = False
                target_heating_on = True
                should_write_heating_on = inputs.heating_on is False
        if state.seasonal.summer_standby_active:
            target_heating_on = False
            should_write_heating_on = inputs.heating_on is True
            heating_offset = 0.0
            if mode == "normal":
                mode = "summer_standby"
    elif state.seasonal.summer_standby_active:
        state.seasonal.summer_standby_active = False

    # --- 6. Boiler setpoint write decision (when enabled, changed, & rate-safe)
    if state.manual_boiler_temp_override_mode is not None:
        if mode != state.manual_boiler_temp_override_mode or (
            state.manual_boiler_temp_override_until is not None
            and inputs.now_ts >= state.manual_boiler_temp_override_until
        ):
            state.manual_boiler_temp_override_mode = None
            state.manual_boiler_temp_override_until = None

    effective_boiler_on = (
        target_boiler_on if target_boiler_on is not None else inputs.boiler_on
    )
    boost_blocks_lowering = (
        inputs.boiler_boost
        and target_boiler is not None
        and inputs.current_boiler_temp is not None
        and int(target_boiler) < int(inputs.current_boiler_temp)
    )
    should_write_boiler = False
    if (
        effective_boiler_on
        and state.manual_boiler_temp_override_mode is None
        and not boost_blocks_lowering
        and target_boiler is not None
        and inputs.current_boiler_temp is not None
        and int(target_boiler) != int(inputs.current_boiler_temp)
    ):
        rate_ok = (
            state.last_boiler_write_ts is None
            or (inputs.now_ts - state.last_boiler_write_ts)
            >= BOILER_WRITE_MIN_INTERVAL_S
        )
        should_write_boiler = rate_ok or legionella_just_aborted

    return EnergyDecision(
        mode=mode,
        heating_offset=heating_offset,
        target_boiler_temp=int(target_boiler) if target_boiler is not None else None,
        should_write_boiler=should_write_boiler,
        target_boiler_on=target_boiler_on,
        should_write_boiler_on=should_write_boiler_on,
        target_heating_on=target_heating_on,
        should_write_heating_on=should_write_heating_on,
        grid_export_w=round(grid_export_w, 1) if grid_export_w is not None else None,
        pv_power_w=round(inputs.pv_power_w, 1) if inputs.pv_power_w is not None else None,
        battery_soc=round(inputs.battery_soc, 1) if inputs.battery_soc is not None else None,
        is_high_tariff=is_high_tariff,
        battery_vt_bypass=battery_vt_bypass,
        vt_pause_blocked_reason=vt_pause_blocked_reason,
        sunny_day_expected=inputs.sunny_day_expected,
        night_dhw_mode=eff_night_mode,
        night_dhw_active=night_dhw_active,
        night_dhw_end_hour=(cur_night_end // 60) if eff_night_mode != "off" else None,
        night_dhw_end_time=(
            format_minute_time(cur_night_end) if eff_night_mode != "off" else None
        ),
        night_dhw_window_weekday=night_dhw_window_weekday,
        night_dhw_window_weekend=night_dhw_window_weekend,
        night_dhw_learned=night_dhw_learned,
        night_dhw_days=state.dhw_profile.total_days,
        night_dhw_draws_weekday=state.dhw_profile.weekday_draws,
        night_dhw_draws_weekend=state.dhw_profile.weekend_draws,
        effective_vt_bypass_soc=effective_vt_bypass_soc,
        effective_pre_vt_boost=effective_pre_vt_boost,
        learned_cooling_rate_c_per_h=learned_cooling_rate,
        dhw_heat_rate_c_per_min=round(dhw_heat_rate, 3) if dhw_heat_rate is not None else None,
        night_dhw_lead_min=preheat_lead_min if eff_night_mode == "auto" else None,
        midday_dynamic_hours=midday_dynamic_hours,
        defer_reason=defer_reason,
        pv_forecast_target_kwh=(
            round(target_pv_kwh, 2) if target_pv_kwh is not None else None
        ),
        pv_forecast_net_kwh=net_pv_kwh,
        legionella_active=state.legionella_active,
        legionella_due=legionella_due,
        legionella_abort_reason=state.legionella_abort_reason,
        days_since_legionella=days_since_legionella,
        summer_standby_active=state.seasonal.summer_standby_active,
        outdoor_avg_24h=outdoor_avg_24h,
    )
