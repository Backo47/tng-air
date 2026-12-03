#!/usr/bin/env python3
"""Offline check: run the real captured payloads through the parsers.

No network, no credentials -- proves the decoders match what the portal
actually sent in the HAR capture.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

# Load api/models.py directly, bypassing the package __init__ (which pulls in
# aiohttp).  This keeps the offline test runnable on a bare python3.
import importlib.util  # noqa: E402

_models_path = (
    Path(__file__).resolve().parent.parent
    / "custom_components" / "tngair" / "api" / "models.py"
)
_spec = importlib.util.spec_from_file_location("tngair_models", _models_path)
models = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = models  # dataclasses needs the module registered
_spec.loader.exec_module(models)

SERIES_KEYS = models.SERIES_KEYS
SNAPSHOT_RE = models.SNAPSHOT_RE
HeatPumpSnapshot = models.HeatPumpSnapshot
ThermostatSettings = models.ThermostatSettings
UserIdentity = models.UserIdentity
BasicSettings = models.BasicSettings
interpolate_equitherm = models.interpolate_equitherm

# The inline snapshot exactly as rendered on the CrossRoad page.
CROSSROAD_JS = '''
var HpAndThermostatData = [{"HeatPumpId":2376,"HeatPumpHash":"A7F43739CD988509DCA867E2B3FA4567B754E2CE8181F0FC3F781C2E8E36EDE1","HeatPumpDescription":"HE 1000si","AirTemperature":13.8,"ThermostatId":2196,"ThermostatDescription":"smart","RoomTemperature":22.8,"AccessValidTimeout":false,"NoDataAvailable":false,"NoData24hours":false,"LastReceivedData":"/Date(1787767706000)/","HeatingOn":false,"ModeEquit":false,"P20":26,"P10":31,"P0":34,"M10":37,"M20":39,"CurrentHeatingWaterTemp":35,"BoilerOn":true,"CurrentBoilerTemp":49.3,"CurrentAccumulationTemp":24.2}];
'''

# One real /api/HeatPumpData response body.
SERIES_JSON = '{"First":[],"Second":[{"time":"2026-08-26T18:07:25Z","t":139,"tw":257,"tb":493,"tt":228},{"time":"2026-08-26T18:08:26Z","t":138,"tw":258,"tb":493,"tt":228}]}'

failures = 0


def check(label: str, got, expected) -> None:
    global failures
    ok = got == expected
    print(f"  [{'OK ' if ok else 'FAIL'}] {label}: {got!r}")
    if not ok:
        print(f"        expected {expected!r}")
        failures += 1


def main() -> None:
    print("snapshot parsing:")
    match = SNAPSHOT_RE.search(CROSSROAD_JS)
    assert match, "snapshot regex did not match"
    snap = HeatPumpSnapshot.from_json(json.loads(match.group(1))[0])
    check("description", snap.description, "HE 1000si")
    check("air_temperature", snap.air_temperature, 13.8)
    check("room_temperature", snap.room_temperature, 22.8)
    check("boiler_temp", snap.current_boiler_temp, 49.3)
    check("boiler_on", snap.boiler_on, True)
    check("heating_on", snap.heating_on, False)
    check("equitherm_curve", snap.equitherm_curve, {"P20": 26, "P10": 31, "P0": 34, "M10": 37, "M20": 39})
    check("last_data ISO", snap.last_data.isoformat(), "2026-08-26T18:08:26+00:00")

    print("\nseries decoding (tenths -> °C):")
    series = json.loads(SERIES_JSON)
    latest = series["Second"][-1]
    decoded = {SERIES_KEYS[k]: v / 10 for k, v in latest.items() if k != "time"}
    check("outside_air", decoded["outside_air"], 13.8)
    check("output_water", decoded["output_water"], 25.8)
    check("boiler", decoded["boiler"], 49.3)
    check("room", decoded["room"], 22.8)

    print("\nthermostat parse + write-body (proti reálnému POST z HARu):")
    thermostat_json = {
        "ThermostatId": 2196,
        "HeatPumpHash": "A7F4",
        "Description": "smart",
        "LastSettingsNotConfirmed": False,
        "Data": {"Temperature": 22.9},
        "Settings": {
            "DayTemperature": {"FloatValue": 22.5, "ByteArray": [225, 0]},
            "NightTemperature": {"FloatValue": 23, "ByteArray": [230, 0]},
            "DayNightEnabled": False,
            "DayNightSettings": {"Settings": [
                {"Hours": [False]*7 + [True]*13 + [False]*4} for _ in range(7)
            ]},
        },
    }
    ts = ThermostatSettings.from_json(thermostat_json)
    check("current_temperature", ts.current_temperature, 22.9)
    check("day_temperature", ts.day_temperature, 22.5)
    check("night_temperature", ts.night_temperature, 23)
    check("day_night_enabled", ts.day_night_enabled, False)
    check("weekly shape", (len(ts.weekly), len(ts.weekly[0])), (7, 24))

    # Setting target 23 with schedule off -> both day+night become 23, schedule kept.
    body = ts.to_write_body(day_temperature=23, night_temperature=23)
    expected_hours = [False]*7 + [True]*13 + [False]*4
    check("body DayTemperature", body["DayTemperature"], 23)
    check("body NightTemperature", body["NightTemperature"], 23)
    check("body DayNightMode", body["DayNightMode"], False)
    check("body has 7 weekdays", sorted(k for k in body if k in models.WEEKDAYS), sorted(models.WEEKDAYS))
    check("body Monday preserved", body["Monday"], expected_hours)
    check("body Monday len", len(body["Monday"]), 24)

    print("\nuser identity parse:")
    page = 'x UserId = 2255; y UserName = "SobekM"; z UserIdHash = "B9B8AA760101E4";'
    ident = UserIdentity.from_html(page)
    check("user_id", ident.user_id, "2255")
    check("user_name", ident.user_name, "SobekM")
    check("user_id_hash", ident.user_id_hash, "B9B8AA760101E4")

    print("\nbasic settings write-body (round-trip proti reálnému POSTu z HARu):")
    # Přesné tělo zachycené při "zapni topení 37 °C".
    captured = {
        "HeatSet": {"Heat": True, "HeatingMode": 0, "EquitCurve": 6, "Boost": False,
                    "EmergencyMode": False,
                    "ExtendedHeatSet": {"Regulation": 3, "LeadingThermostat": 1}},
        "HeatTemp_Const": 37,
        "HeatTempEqCustom_P20": 26, "HeatTempEqCustom_P10": 31, "HeatTempEqCustom_P0": 34,
        "HeatTempEqCustom_M10": 37, "HeatTempEqCustom_M20": 39,
        "BoilerSet": {"Boiler": True, "Boost": False, "Sensor": True},
        "BoilerTemp": 51,
        "PoolSet": {"Pool": False, "Boost": False},
        "PoolTemp": 37,
        "AccSecure": True,
    }
    bs = BasicSettings.from_body("A7F4", "FCC23D3E9264", captured)
    # Bez override -> tělo musí být identické se zachyceným.
    check("body round-trip identical", bs.to_write_body(), captured)
    check("typed heating_on", bs.heating_on, True)
    check("typed heating_temp_const", bs.heating_temp_const, 37)
    check("typed boiler_temp", bs.boiler_temp, 51)

    # Surgická změna: vypnout topení -> změní se JEN HeatSet.Heat, nic jiného.
    off = bs.to_write_body(heating_on=False)
    check("override Heat=False", off["HeatSet"]["Heat"], False)
    check("override keeps EquitCurve", off["HeatSet"]["EquitCurve"], 6)
    check("override keeps HeatTemp_Const", off["HeatTemp_Const"], 37)
    check("override keeps BoilerTemp", off["BoilerTemp"], 51)
    check("original body untouched", bs.body["HeatSet"]["Heat"], True)

    # Změna teploty topné vody.
    warm = bs.to_write_body(heating_temp_const=40)
    check("override HeatTemp_Const=40", warm["HeatTemp_Const"], 40)
    check("override keeps Heat=True", warm["HeatSet"]["Heat"], True)

    print("\nbasic settings from_read_model (MyInstallations -> _v3 write body):")
    read_model = {
        "HeatPumpHash": "A7F4", "MacAddress": "FCC23D3E9264",
        "Settings": {
            "HeatSet": {"Heat": False, "HeatingMode": 0, "Boost": 0,
                        "EmergencyMode": False,
                        "ExtendedHeatSet": {"Regulation": 3, "LeadingThermostat": 1}},
            "EquitCurve": 6,
            "HeatTemp_Const": {"FloatValue": 42},
            "HeatTempCustom_P20": {"FloatValue": 26}, "HeatTempCustom_P10": {"FloatValue": 31},
            "HeatTempCustom_0": {"FloatValue": 34}, "HeatTempCustom_M10": {"FloatValue": 37},
            "HeatTempCustom_M20": {"FloatValue": 39},
            "BoilerSet": {"Boiler": True, "Sensor": True, "Boost": False},
            "BoilerTemp": {"FloatValue": 51},
            "PoolSet": {"Pool": False, "Boost": False},
            "PoolTemp": {"FloatValue": 37},
            "AccumulationSecure": True,
        },
    }
    bs2 = BasicSettings.from_read_model(read_model)
    check("read mac", bs2.mac, "FCC23D3E9264")
    check("read heating_on", bs2.heating_on, False)
    check("read heating_temp_const", bs2.heating_temp_const, 42)
    check("read boiler_temp", bs2.boiler_temp, 51)

    # Reproduce the captured "turn heating on, 37 C" POST exactly.
    produced = bs2.to_write_body(heating_on=True, heating_temp_const=37)
    check("reproduces captured POST", produced, captured)

    print("\npending (blokace zápisu dokud čerpadlo nepotvrdí):")
    pend_model = dict(read_model)
    pend_model["LastSettingsNotConfirmed"] = True
    bs_pend = BasicSettings.from_read_model(pend_model)
    check("read pending flag", bs_pend.pending, True)
    check("non-pending stays false", bs2.pending, False)

    print("\nextended BasicSettings properties + batch equitherm write:")
    check("typed equit_curve", bs.equit_curve, 6)
    check("typed heating_boost", bs.heating_boost, False)
    check("typed emergency_mode", bs.emergency_mode, False)
    check("typed boiler_boost", bs.boiler_boost, False)
    check("typed pool_boost", bs.pool_boost, False)
    check("typed acc_secure", bs.acc_secure, True)
    check(
        "typed equitherm_curve",
        bs.equitherm_curve,
        {"P20": 26, "P10": 31, "P0": 34, "M10": 37, "M20": 39},
    )
    batch = bs.to_write_body(
        heating_mode=1,
        equit_curve=6,
        heating_boost=True,
        boiler_boost=True,
        equitherm_p20=24,
        equitherm_p10=29,
        equitherm_p0=35,
        equitherm_m10=40,
        equitherm_m20=44,
    )
    check("batch heating_mode", batch["HeatSet"]["HeatingMode"], 1)
    check("batch equit_curve", batch["HeatSet"]["EquitCurve"], 6)
    check("batch heating_boost", batch["HeatSet"]["Boost"], True)
    check("batch boiler_boost", batch["BoilerSet"]["Boost"], True)
    check("batch P20", batch["HeatTempEqCustom_P20"], 24)
    check("batch P10", batch["HeatTempEqCustom_P10"], 29)
    check("batch P0", batch["HeatTempEqCustom_P0"], 35)
    check("batch M10", batch["HeatTempEqCustom_M10"], 40)
    check("batch M20", batch["HeatTempEqCustom_M20"], 44)
    check("batch keeps BoilerTemp", batch["BoilerTemp"], 51)
    check("batch keeps AccSecure", batch["AccSecure"], True)

    print("\nequitherm interpolation:")
    curve = {"P20": 26, "P10": 30, "P0": 34, "M10": 38, "M20": 42}
    check("exact P0", interpolate_equitherm(0.0, curve), 34.0)
    check("midpoint +5 C", interpolate_equitherm(5.0, curve), 32.0)
    check("midpoint -5 C", interpolate_equitherm(-5.0, curve), 36.0)
    check("clamp +25 C", interpolate_equitherm(25.0, curve), 26.0)
    check("clamp -25 C", interpolate_equitherm(-25.0, curve), 42.0)
    check("none air temp", interpolate_equitherm(None, curve), None)

    print("\nthermostat day/night schedule active target:")
    # 2026-08-26 is Wednesday; expected_hours has True for 7..19, False otherwise.
    day_dt = datetime(2026, 8, 26, 12, 0, tzinfo=timezone.utc)
    night_dt = datetime(2026, 8, 26, 22, 0, tzinfo=timezone.utc)
    check("schedule off -> always day", ts.active_target_temperature(night_dt), 22.5)
    sched_json = json.loads(json.dumps(thermostat_json))
    sched_json["Settings"]["DayNightEnabled"] = True
    ts_sched = ThermostatSettings.from_json(sched_json)
    check("schedule on, 12:00 is day", ts_sched.is_day_period(day_dt), True)
    check("schedule on, 22:00 is night", ts_sched.is_day_period(night_dt), False)
    check("schedule on, day target", ts_sched.active_target_temperature(day_dt), 22.5)
    check("schedule on, night target", ts_sched.active_target_temperature(night_dt), 23)

    print()
    if failures:
        sys.exit(f"{failures} check(s) FAILED")
    print("all checks passed")


if __name__ == "__main__":
    main()
