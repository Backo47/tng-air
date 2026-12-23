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
BOILER_WRITE_MIN_INTERVAL_S = 600.0  # Min 10 min between automatic boiler writes.
PRE_VT_LOOKAHEAD_MIN = 60
MAX_BOILER_TEMP_C = 60

# Self-learning night DHW setback constants.
DHW_DRAW_DROP_C = 1.5  # Min boiler temp drop within window to count as real draw.
DHW_DRAW_WINDOW_S = 900.0  # 15-minute rolling window for sharp draw detection.
DHW_MAX_GAP_S = 1800.0  # Ignore gaps > 30 min when scanning history.
DHW_ACTIVE_HOUR_PROB = 0.15  # Hour counts as active if draws happen on >= 15% of days.
DHW_MIN_LEARN_DAYS = 3  # Min weekday samples before switching from defaults.
DHW_MIN_WEEKEND_DAYS = 2  # Min weekend samples before separate weekend window.
DHW_DEFAULT_WEEKDAY_WINDOW = (22, 5)
DHW_DEFAULT_WEEKEND_WINDOW = (23, 6)
DHW_HISTORY_RESCAN_S = 86400.0  # Refresh from HA recorder once every 24 hours.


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
    night_dhw_window_weekday: str | None = None
    night_dhw_window_weekend: str | None = None
    night_dhw_learned: bool = False
    night_dhw_days: int = 0


def format_hour_window(start_hour: int, end_hour: int) -> str:
    """Format an overnight hour window such as ``'22:00-05:00'``."""
    return f"{int(start_hour) % 24:02d}:00-{int(end_hour) % 24:02d}:00"


@dataclass
class DHWUsageProfile:
    """Self-learned hourly DHW draw probability profile (weekday vs. weekend)."""

    weekday_hours: list[float] = field(default_factory=lambda: [0.0] * 24)
    weekend_hours: list[float] = field(default_factory=lambda: [0.0] * 24)
    weekday_days: int = 0
    weekend_days: int = 0
    last_history_scan_ts: float | None = None
    last_day_iso: str | None = None
    last_day_weekend: bool = False
    today_draw_hours: list[int] = field(default_factory=list)

    @property
    def total_days(self) -> int:
        return self.weekday_days + self.weekend_days

    def to_dict(self) -> dict[str, Any]:
        return {
            "weekday_hours": [round(float(x), 4) for x in self.weekday_hours[:24]],
            "weekend_hours": [round(float(x), 4) for x in self.weekend_hours[:24]],
            "weekday_days": int(self.weekday_days),
            "weekend_days": int(self.weekend_days),
            "last_history_scan_ts": self.last_history_scan_ts,
            "last_day_iso": self.last_day_iso,
            "last_day_weekend": bool(self.last_day_weekend),
            "today_draw_hours": sorted({int(h) for h in self.today_draw_hours if 0 <= int(h) <= 23}),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> DHWUsageProfile:
        if not isinstance(data, dict):
            return cls()

        def _norm_hours(raw: Any) -> list[float]:
            if isinstance(raw, list) and len(raw) == 24:
                return [max(0.0, min(1.0, float(v))) for v in raw]
            return [0.0] * 24

        raw_today = data.get("today_draw_hours") or []
        today_hours = sorted(
            {int(h) for h in raw_today if isinstance(h, (int, float)) and 0 <= int(h) <= 23}
        )
        return cls(
            weekday_hours=_norm_hours(data.get("weekday_hours")),
            weekend_hours=_norm_hours(data.get("weekend_hours")),
            weekday_days=max(0, int(data.get("weekday_days", 0))),
            weekend_days=max(0, int(data.get("weekend_days", 0))),
            last_history_scan_ts=(
                float(data["last_history_scan_ts"])
                if data.get("last_history_scan_ts") is not None
                else None
            ),
            last_day_iso=(
                str(data["last_day_iso"])
                if data.get("last_day_iso") is not None
                else None
            ),
            last_day_weekend=bool(data.get("last_day_weekend", False)),
            today_draw_hours=today_hours,
        )


def analyze_dhw_history(
    samples: list[tuple[datetime, float]],
    *,
    scan_ts: float | None = None,
) -> DHWUsageProfile:
    """Learn weekday & weekend hourly DHW draw probabilities from boiler temp history.

    Expects ``samples`` as ``(local_datetime, boiler_temp_c)`` sorted ascending.
    A sharp drop ``>= DHW_DRAW_DROP_C`` within ``DHW_DRAW_WINDOW_S`` (15 min)
    distinguishes active hot-water draw (shower/bath/washing) from slow passive
    tank standby loss (~0.1-0.3 °C/h).
    """
    if not samples:
        return DHWUsageProfile(last_history_scan_ts=scan_ts)

    ordered = sorted(samples, key=lambda item: item[0].timestamp())
    weekday_day_draws: dict[str, set[int]] = {}
    weekend_day_draws: dict[str, set[int]] = {}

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
                bucket[day_iso].add(dt_local.hour)
                # Reset window peak after registering draw to avoid double-triggering
                # across adjacent hours from a single long cooldown tail.
                window = [(ts, temp)]
                continue
        window.append((ts, temp))

    def _aggregate(day_map: dict[str, set[int]]) -> tuple[list[float], int]:
        n_days = len(day_map)
        if n_days == 0:
            return [0.0] * 24, 0
        counts = [0] * 24
        for hours in day_map.values():
            for h in hours:
                if 0 <= h <= 23:
                    counts[h] += 1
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
        weekday_hours=wk_probs,
        weekend_hours=we_probs,
        weekday_days=wk_days,
        weekend_days=we_days,
        last_history_scan_ts=scan_ts,
        last_day_iso=last_iso,
        last_day_weekend=last_wknd,
        today_draw_hours=today_draws,
    )


def record_live_boiler_sample(
    state: EnergyState,
    now_ts: float,
    now_local: datetime,
    boiler_temp: float,
) -> bool:
    """Incrementally update ``state.dhw_profile`` from live 1-minute boiler samples.

    Returns True when persistent profile state changed (new draw hour or midnight rollover).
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
        # Roll previous day's detected draw hours into the EMA hourly profile.
        if profile.last_day_weekend:
            profile.weekend_days = min(60, profile.weekend_days + 1)
            alpha = 1.0 / min(profile.weekend_days, 14)
            target = profile.weekend_hours
        else:
            profile.weekday_days = min(60, profile.weekday_days + 1)
            alpha = 1.0 / min(profile.weekday_days, 14)
            target = profile.weekday_hours
        draws = set(profile.today_draw_hours)
        for h in range(24):
            obs = 1.0 if h in draws else 0.0
            target[h] = round((1.0 - alpha) * target[h] + alpha * obs, 4)
        profile.today_draw_hours = []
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
            if now_local.hour not in profile.today_draw_hours:
                profile.today_draw_hours.append(now_local.hour)
                profile.today_draw_hours.sort()
                changed = True
            buf[:] = [(now_ts, boiler_temp)]
            return changed

    buf.append((now_ts, boiler_temp))
    return changed


def compute_night_dhw_window(
    profile: DHWUsageProfile,
    is_weekend: bool,
    vt_windows: list[tuple[int, int]] | None = None,
) -> tuple[int, int, bool]:
    """Compute ``(start_hour, end_hour, learned)`` for the night DHW eco window.

    - Evening start: 1 hour after the last active evening draw hour (18..23),
      clamped to ``20..23`` (fallback 22 weekday / 23 weekend).
    - Morning end: 1 hour BEFORE the first active morning draw hour (4..10) so
      the heat pump has ~60 min to reheat the tank before the first shower,
      clamped to ``4..9`` (fallback 5 weekday / 6 weekend).
    - HDO awareness: if the calculated morning reheat hour overlaps a high-tariff
      (VT) window, shift reheat 1 hour earlier into cheap low tariff (NT).
    """
    default_start, default_end = (
        DHW_DEFAULT_WEEKEND_WINDOW if is_weekend else DHW_DEFAULT_WEEKDAY_WINDOW
    )
    hours: list[float] | None = None
    learned = False
    if is_weekend and profile.weekend_days >= DHW_MIN_WEEKEND_DAYS:
        hours = profile.weekend_hours
        learned = True
    elif not is_weekend and profile.weekday_days >= DHW_MIN_LEARN_DAYS:
        hours = profile.weekday_hours
        learned = True
    elif profile.weekday_days >= DHW_MIN_LEARN_DAYS:
        # Weekend not enough days yet -> fall back to learned weekday pattern.
        hours = profile.weekday_hours
        learned = True

    if hours is None:
        start_h, end_h = default_start, default_end
    else:
        evening_active = [
            h for h in range(18, 24) if hours[h] >= DHW_ACTIVE_HOUR_PROB
        ]
        if evening_active:
            start_h = int(_clamp(max(evening_active) + 1, 20, 23))
        else:
            start_h = default_start

        morning_active = [
            h for h in range(4, 11) if hours[h] >= DHW_ACTIVE_HOUR_PROB
        ]
        if morning_active:
            # Subtract 1 hour preheat buffer so boiler reaches target before first draw.
            end_h = int(_clamp(min(morning_active) - 1, 4, 9))
        else:
            end_h = default_end

    # Shift morning reheat earlier if the reheat hour itself falls into HDO VT.
    if vt_windows:
        while end_h > 4 and is_minute_in_windows(end_h * 60 + 30, vt_windows):
            end_h -= 1

    return start_h, end_h, learned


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
    recent_boiler_samples: list[tuple[float, float]] = field(default_factory=list)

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
        # Restore any switches paused during VT so vacation never leaves them stuck OFF.
        vac_boiler_on: bool | None = None
        vac_write_boiler_on = False
        if state.paused_boiler_by_energy:
            restore_b = (
                state.baseline_boiler_on if state.baseline_boiler_on is not None else True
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

        return EnergyDecision(
            mode="paused_vacation",
            heating_offset=0.0,
            target_boiler_temp=None,
            should_write_boiler=False,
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

        if grid_export_w is not None and config.pv_use_production and inputs.pv_power_w is not None:
            # Hybrid battery inverters (GoodWe, etc.) hold grid export ~0 W while
            # charging the battery. Allow triggering directly from PV production
            # once battery SoC >= min_battery_soc, while still stopping if the
            # grid starts importing or PV production collapses.
            power_start = (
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
            power_start = grid_export_w >= float(config.surplus_start_w)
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

    # --- 2. HDO Tariff (NT / VT) & battery VT bypass evaluation ------------
    vt_windows = parse_time_windows(config.hdo_vt_schedule)
    minute_of_day = inputs.now_local.hour * 60 + inputs.now_local.minute
    if inputs.hdo_low_tariff is not None:
        is_high_tariff = not inputs.hdo_low_tariff
    else:
        is_high_tariff = is_minute_in_windows(minute_of_day, vt_windows)

    if (
        is_high_tariff
        and config.vt_battery_bypass_soc > 0
        and inputs.battery_soc is not None
    ):
        if not state.vt_bypass_active:
            if inputs.battery_soc >= float(config.vt_battery_bypass_soc):
                state.vt_bypass_active = True
        else:
            if inputs.battery_soc < float(config.vt_battery_bypass_soc) - VT_BYPASS_HYSTERESIS_PCT:
                state.vt_bypass_active = False
    else:
        state.vt_bypass_active = False
    battery_vt_bypass = is_high_tariff and state.vt_bypass_active

    mins_to_vt = minutes_until_next_window(minute_of_day, vt_windows)
    is_pre_vt = (
        not is_high_tariff
        and mins_to_vt is not None
        and 0 < mins_to_vt <= PRE_VT_LOOKAHEAD_MIN
        and config.pre_vt_boost > 0.0
    )

    # --- 3. Sunny-day deferral, self-learning night DHW eco, midday COP ----
    in_defer_span = is_in_deferral_window(
        inputs.now_local.hour, config.defer_start_hour, config.defer_fallback_hour
    )
    solar_deferral_active = (
        config.defer_enabled
        and in_defer_span
        and inputs.sunny_day_expected is True
    )

    eff_night_mode = (
        config.night_dhw_mode
        if config.night_dhw_mode in ("off", "auto", "manual")
        else "off"
    )
    if eff_night_mode == "off" and config.night_dhw_enabled:
        eff_night_mode = "auto"

    if eff_night_mode == "manual":
        wk_start = we_start = int(_clamp(config.night_dhw_start_hour, 18, 23))
        wk_end = we_end = int(_clamp(config.night_dhw_end_hour, 4, 10))
        night_dhw_learned = False
    elif eff_night_mode == "auto":
        wk_start, wk_end, wk_learned = compute_night_dhw_window(
            state.dhw_profile, False, vt_windows
        )
        we_start, we_end, we_learned = compute_night_dhw_window(
            state.dhw_profile, True, vt_windows
        )
        night_dhw_learned = wk_learned or we_learned
    else:
        wk_start, wk_end = DHW_DEFAULT_WEEKDAY_WINDOW
        we_start, we_end = DHW_DEFAULT_WEEKEND_WINDOW
        night_dhw_learned = False

    is_weekend_now = inputs.now_local.weekday() >= 5
    cur_night_start = we_start if is_weekend_now else wk_start
    cur_night_end = we_end if is_weekend_now else wk_end
    in_night_dhw_span = (
        inputs.now_local.hour >= cur_night_start
        or inputs.now_local.hour < cur_night_end
    )
    night_dhw_active = eff_night_mode != "off" and in_night_dhw_span
    night_dhw_window_weekday = (
        format_hour_window(wk_start, wk_end) if eff_night_mode != "off" else None
    )
    night_dhw_window_weekend = (
        format_hour_window(we_start, we_end) if eff_night_mode != "off" else None
    )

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
            round(_clamp(config.pre_vt_boost, 0.0, 3.0), 2) if is_pre_vt else 0.0
        )
        target_boiler = eco_boiler
    elif night_dhw_active:
        mode = "night_dhw_eco"
        heating_offset = (
            round(_clamp(config.pre_vt_boost, 0.0, 3.0), 2) if is_pre_vt else 0.0
        )
        target_boiler = eco_boiler
    elif is_pre_vt:
        mode = "pre_high_tariff"
        heating_offset = round(_clamp(config.pre_vt_boost, 0.0, 3.0), 2)
        target_boiler = midday_boiler if midday_cop_active else baseline_boiler
    elif midday_cop_active:
        mode = "midday_cop_boost"
        heating_offset = 0.0
        target_boiler = midday_boiler
    else:
        mode = "normal"
        heating_offset = 0.0
        target_boiler = baseline_boiler

    # --- 5. High-tariff switch pausing (boiler_on / heating_on) + safety ---
    target_boiler_on: bool | None = None
    should_write_boiler_on = False
    target_heating_on: bool | None = None
    should_write_heating_on = False
    vt_pause_blocked_reason: str | None = None

    if mode == "high_tariff":
        # 5a. Boiler pause during VT (with minimum tank temperature safety floor).
        if config.vt_boiler_off:
            boiler_too_cold = (
                inputs.boiler_temperature is not None
                and inputs.boiler_temperature < float(config.vt_boiler_min_temp)
            )
            if not boiler_too_cold:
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

        # 5b. Heating pause during VT (with outdoor frost & room-drop safety guards).
        if config.vt_heating_pause:
            outdoor_too_cold = (
                inputs.outdoor_temp is not None
                and inputs.outdoor_temp < float(config.vt_pause_min_outdoor_temp)
            )
            room_too_cold = (
                inputs.room_temp is not None
                and inputs.target_room_temp is not None
                and (inputs.target_room_temp - inputs.room_temp)
                >= float(config.vt_pause_max_room_drop)
            )
            if outdoor_too_cold:
                vt_pause_blocked_reason = "outdoor_cold"
            elif room_too_cold:
                vt_pause_blocked_reason = "room_drop"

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
        # immediately restore any switches paused by the optimizer.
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

    # --- 6. Boiler setpoint write decision (when enabled, changed, & rate-safe)
    effective_boiler_on = (
        target_boiler_on if target_boiler_on is not None else inputs.boiler_on
    )
    should_write_boiler = False
    if (
        effective_boiler_on
        and target_boiler is not None
        and inputs.current_boiler_temp is not None
        and int(target_boiler) != int(inputs.current_boiler_temp)
    ):
        rate_ok = (
            state.last_boiler_write_ts is None
            or (inputs.now_ts - state.last_boiler_write_ts)
            >= BOILER_WRITE_MIN_INTERVAL_S
        )
        should_write_boiler = rate_ok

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
        night_dhw_end_hour=cur_night_end if eff_night_mode != "off" else None,
        night_dhw_window_weekday=night_dhw_window_weekday,
        night_dhw_window_weekend=night_dhw_window_weekend,
        night_dhw_learned=night_dhw_learned,
        night_dhw_days=state.dhw_profile.total_days,
    )
