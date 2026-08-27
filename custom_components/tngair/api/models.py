"""Pure data models and parsers for the TnG-Air portal.

No third-party imports live here, so this module is usable both inside Home
Assistant and from a plain ``python3`` (see ``tools/test_offline.py``).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

DEFAULT_BASE_URL = "https://tngsmart.cz"
LOGIN_PATH = "/Pages/Login"
CROSSROAD_PATH = "/Pages/Account/CrossRoad"

FIELD_USERNAME = "ctl00$MainContent$UserName"
FIELD_PASSWORD = "ctl00$MainContent$Password"
FIELD_SUBMIT = "ctl00$MainContent$ctl01"

# Inline JSON literals rendered into the CrossRoad page.
SNAPSHOT_RE = re.compile(r"var\s+HpAndThermostatData\s*=\s*(\[.*?\]);", re.DOTALL)
INSTALLATIONS_RE = re.compile(r"setInstallations\(\s*(\[.*?\])\s*\)", re.DOTALL)

# ASP.NET serialises DateTime as "/Date(1787767706000)/".
_ASP_DATE_RE = re.compile(r"/Date\((\d+)(?:[+-]\d+)?\)/")

# Time-series keys -> stable names. Values arrive as tenths of a degree.
SERIES_KEYS = {
    "t": "outside_air",
    "tw": "output_water",
    "tb": "boiler",
    "tt": "room",
}


def asp_date(value: str | None) -> datetime | None:
    """Parse an ASP.NET ``/Date(ms)/`` string into an aware datetime."""
    if not value:
        return None
    match = _ASP_DATE_RE.search(value)
    if not match:
        return None
    return datetime.fromtimestamp(int(match.group(1)) / 1000, tz=timezone.utc)


@dataclass(frozen=True)
class Installation:
    """One installation (account -> menu entry)."""

    id: str
    label: str

    @classmethod
    def from_json(cls, raw: dict[str, Any]) -> Installation:
        """Build from the ``setInstallations`` JSON shape."""
        address = raw.get("Address") or {}
        parts = [address.get("Street"), address.get("City"), address.get("ZipCode")]
        label = ", ".join(p for p in parts if p) or f"Installation {raw.get('Id')}"
        return cls(id=str(raw.get("Id")), label=label)


@dataclass
class HeatPumpSnapshot:
    """Decoded live snapshot for one heat pump + thermostat pair."""

    hash: str
    heat_pump_id: int
    description: str
    thermostat_description: str | None
    air_temperature: float | None
    room_temperature: float | None
    current_heating_water_temp: float | None
    current_boiler_temp: float | None
    current_accumulation_temp: float | None
    heating_on: bool
    boiler_on: bool
    mode_equitherm: bool
    equitherm_curve: dict[str, float]
    last_data: datetime | None
    no_data: bool
    raw: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_json(cls, raw: dict[str, Any]) -> HeatPumpSnapshot:
        """Build a snapshot from one ``HpAndThermostatData`` entry."""
        curve = {
            key: raw[key]
            for key in ("P20", "P10", "P0", "M10", "M20")
            if raw.get(key) is not None
        }
        return cls(
            hash=raw["HeatPumpHash"],
            heat_pump_id=raw.get("HeatPumpId"),
            description=raw.get("HeatPumpDescription", "TnG-Air"),
            thermostat_description=raw.get("ThermostatDescription"),
            air_temperature=raw.get("AirTemperature"),
            room_temperature=raw.get("RoomTemperature"),
            current_heating_water_temp=raw.get("CurrentHeatingWaterTemp"),
            current_boiler_temp=raw.get("CurrentBoilerTemp"),
            current_accumulation_temp=raw.get("CurrentAccumulationTemp"),
            heating_on=bool(raw.get("HeatingOn")),
            boiler_on=bool(raw.get("BoilerOn")),
            mode_equitherm=bool(raw.get("ModeEquit")),
            equitherm_curve=curve,
            last_data=asp_date(raw.get("LastReceivedData")),
            no_data=bool(raw.get("NoDataAvailable") or raw.get("NoData24hours")),
            raw=raw,
        )


# --- Thermostat control ---------------------------------------------------

MYTHERMOSTAT_PATH = "/Pages/Account/MyThermostat"

# The account identity the write endpoint wants, rendered into every authed page.
_USERID_RE = re.compile(r"UserId\s*=\s*(\d+)\s*;")
_USERNAME_RE = re.compile(r'UserName\s*=\s*"([^"]+)"\s*;')
_USERIDHASH_RE = re.compile(r'UserIdHash\s*=\s*"([^"]+)"\s*;')

# The full thermostat object rendered inline on the MyThermostat page.
THERMOSTAT_RE = re.compile(r"thermostat\s*=\s*(\{.*?\});", re.DOTALL)

# Body keys for the weekly schedule, in the order the portal expects.
WEEKDAYS = (
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
)


@dataclass(frozen=True)
class UserIdentity:
    """Account identity needed to address the settings write endpoint."""

    user_id: str
    user_name: str
    user_id_hash: str

    @classmethod
    def from_html(cls, html: str) -> "UserIdentity | None":
        """Parse the identity from an authenticated page, if present."""
        uid = _USERID_RE.search(html)
        name = _USERNAME_RE.search(html)
        uidhash = _USERIDHASH_RE.search(html)
        if not (uid and name and uidhash):
            return None
        return cls(uid.group(1), name.group(1), uidhash.group(1))


@dataclass
class ThermostatSettings:
    """Decoded thermostat state + settings from the MyThermostat page."""

    thermostat_id: int
    heat_pump_hash: str
    description: str
    current_temperature: float | None
    day_temperature: float | None
    night_temperature: float | None
    day_night_enabled: bool
    weekly: list[list[bool]]  # 7 x 24 booleans, Monday-first
    settings_pending: bool
    raw: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_json(cls, raw: dict[str, Any]) -> "ThermostatSettings":
        """Build from one inline ``thermostat`` object."""
        settings = raw.get("Settings") or {}

        def _temp(node: Any) -> float | None:
            if isinstance(node, dict):
                return node.get("FloatValue")
            return node

        weekly_raw = ((settings.get("DayNightSettings") or {}).get("Settings")) or []
        weekly = [list(day.get("Hours") or []) for day in weekly_raw]

        return cls(
            thermostat_id=raw.get("ThermostatId"),
            heat_pump_hash=raw.get("HeatPumpHash"),
            description=raw.get("Description", "smart"),
            current_temperature=(raw.get("Data") or {}).get("Temperature"),
            day_temperature=_temp(settings.get("DayTemperature")),
            night_temperature=_temp(settings.get("NightTemperature")),
            day_night_enabled=bool(settings.get("DayNightEnabled")),
            weekly=weekly,
            settings_pending=bool(raw.get("LastSettingsNotConfirmed")),
            raw=raw,
        )

    def to_write_body(
        self,
        *,
        day_temperature: float | None = None,
        night_temperature: float | None = None,
        day_night_enabled: bool | None = None,
    ) -> dict[str, Any]:
        """Build the settings POST body, overriding only what is given.

        Unspecified fields keep their current values -- a read-modify-write so a
        temperature change never wipes the weekly schedule.
        """
        day = self.day_temperature if day_temperature is None else day_temperature
        night = self.night_temperature if night_temperature is None else night_temperature
        mode = self.day_night_enabled if day_night_enabled is None else day_night_enabled

        body: dict[str, Any] = {
            "DayTemperature": day,
            "NightTemperature": night,
            "DayNightMode": mode,
        }
        for index, name in enumerate(WEEKDAYS):
            hours = self.weekly[index] if index < len(self.weekly) else [False] * 24
            # Normalise to exactly 24 entries.
            body[name] = (hours + [False] * 24)[:24]
        return body


# --- Heat pump basic settings (heating / boiler / pool) -------------------

MYINSTALLATIONS_PATH = "/Pages/Account/MyInstallations"

# The full config object rendered inline on the MyInstallations page.
HEATPUMP_RE = re.compile(r"HeatPump\s*=\s*(\{.*?\});", re.DOTALL)

# The full-config write endpoint (v3). The URL carries the pump's MAC too.
BASIC_SETTINGS_ENDPOINT = "/api/HeatPumpInsertBasicSettings_v3"

# Equitherm curve keys, in body order.
EQUITHERM_KEYS = (
    "HeatTempEqCustom_P20",
    "HeatTempEqCustom_P10",
    "HeatTempEqCustom_P0",
    "HeatTempEqCustom_M10",
    "HeatTempEqCustom_M20",
)


@dataclass
class BasicSettings:
    """Full heat pump configuration for the ``_v3`` write endpoint.

    The endpoint replaces the whole config in one POST, so the source of truth
    is the complete body dict.  :meth:`to_write_body` reproduces it exactly and
    applies only the requested overrides -- a strict read-modify-write, so a
    single change never disturbs the rest of the configuration.
    """

    heat_pump_hash: str
    mac: str
    body: dict[str, Any] = field(default_factory=dict)
    pending: bool = False

    # --- typed views over the body (read-only convenience) ---

    @property
    def heating_on(self) -> bool:
        return bool(self.body.get("HeatSet", {}).get("Heat"))

    @property
    def heating_temp_const(self) -> float | None:
        return self.body.get("HeatTemp_Const")

    @property
    def heating_mode(self) -> int | None:
        return self.body.get("HeatSet", {}).get("HeatingMode")

    @property
    def boiler_on(self) -> bool:
        return bool(self.body.get("BoilerSet", {}).get("Boiler"))

    @property
    def boiler_temp(self) -> float | None:
        return self.body.get("BoilerTemp")

    @property
    def pool_on(self) -> bool:
        return bool(self.body.get("PoolSet", {}).get("Pool"))

    @property
    def pool_temp(self) -> float | None:
        return self.body.get("PoolTemp")

    @classmethod
    def from_body(
        cls,
        heat_pump_hash: str,
        mac: str,
        body: dict[str, Any],
        *,
        pending: bool = False,
    ) -> "BasicSettings":
        """Wrap a full config body (e.g. read back from MyInstallations)."""
        return cls(heat_pump_hash=heat_pump_hash, mac=mac, body=dict(body), pending=pending)

    @classmethod
    def from_read_model(cls, heatpump: dict[str, Any]) -> "BasicSettings":
        """Build from the ``HeatPump`` object on the MyInstallations page.

        Maps the portal's read model onto the exact ``_v3`` write body.  The
        mapping is verified byte-for-byte against a captured POST in
        ``tools/test_offline.py``.
        """
        settings = heatpump.get("Settings") or {}
        heat_set = settings.get("HeatSet") or {}
        extended = heat_set.get("ExtendedHeatSet") or {}
        boiler_set = settings.get("BoilerSet") or {}
        pool_set = settings.get("PoolSet") or {}

        def _fv(node: Any) -> Any:
            return node.get("FloatValue") if isinstance(node, dict) else node

        body: dict[str, Any] = {
            "HeatSet": {
                "Heat": heat_set.get("Heat"),
                "HeatingMode": heat_set.get("HeatingMode"),
                "EquitCurve": settings.get("EquitCurve"),
                "Boost": bool(heat_set.get("Boost")),
                "EmergencyMode": heat_set.get("EmergencyMode"),
                "ExtendedHeatSet": {
                    "Regulation": extended.get("Regulation"),
                    "LeadingThermostat": extended.get("LeadingThermostat"),
                },
            },
            "HeatTemp_Const": _fv(settings.get("HeatTemp_Const")),
            "HeatTempEqCustom_P20": _fv(settings.get("HeatTempCustom_P20")),
            "HeatTempEqCustom_P10": _fv(settings.get("HeatTempCustom_P10")),
            "HeatTempEqCustom_P0": _fv(settings.get("HeatTempCustom_0")),
            "HeatTempEqCustom_M10": _fv(settings.get("HeatTempCustom_M10")),
            "HeatTempEqCustom_M20": _fv(settings.get("HeatTempCustom_M20")),
            "BoilerSet": {
                "Boiler": boiler_set.get("Boiler"),
                "Boost": boiler_set.get("Boost"),
                "Sensor": boiler_set.get("Sensor"),
            },
            "BoilerTemp": _fv(settings.get("BoilerTemp")),
            "PoolSet": {
                "Pool": pool_set.get("Pool"),
                "Boost": pool_set.get("Boost"),
            },
            "PoolTemp": _fv(settings.get("PoolTemp")),
            "AccSecure": settings.get("AccumulationSecure"),
        }
        pending = bool(
            heatpump.get("LastSettingsNotConfirmed")
            or heatpump.get("AdvancedSettingsNotConfirmed")
        )
        return cls(
            heat_pump_hash=heatpump.get("HeatPumpHash"),
            mac=heatpump.get("MacAddress"),
            body=body,
            pending=pending,
        )

    def to_write_body(
        self,
        *,
        heating_on: bool | None = None,
        heating_temp_const: float | None = None,
        heating_mode: int | None = None,
        boiler_on: bool | None = None,
        boiler_temp: float | None = None,
        pool_on: bool | None = None,
        pool_temp: float | None = None,
    ) -> dict[str, Any]:
        """Return a deep copy of the config with only the given fields changed."""
        import copy

        out = copy.deepcopy(self.body)
        if heating_on is not None:
            out.setdefault("HeatSet", {})["Heat"] = heating_on
        if heating_mode is not None:
            out.setdefault("HeatSet", {})["HeatingMode"] = heating_mode
        if heating_temp_const is not None:
            out["HeatTemp_Const"] = heating_temp_const
        if boiler_on is not None:
            out.setdefault("BoilerSet", {})["Boiler"] = boiler_on
        if boiler_temp is not None:
            out["BoilerTemp"] = boiler_temp
        if pool_on is not None:
            out.setdefault("PoolSet", {})["Pool"] = pool_on
        if pool_temp is not None:
            out["PoolTemp"] = pool_temp
        return out
