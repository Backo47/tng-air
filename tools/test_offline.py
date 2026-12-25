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

# Load api/models.py and api/protocol.py directly, bypassing the package
# __init__ (which pulls in aiohttp). This keeps the offline test runnable
# on a bare python3.
import importlib.util  # noqa: E402
import types  # noqa: E402

_api_dir = Path(__file__).resolve().parent.parent / "custom_components" / "tngair" / "api"
_pkg = types.ModuleType("tngair_api")
_pkg.__path__ = [str(_api_dir)]
sys.modules[_pkg.__name__] = _pkg

_models_spec = importlib.util.spec_from_file_location(
    "tngair_api.models", _api_dir / "models.py"
)
models = importlib.util.module_from_spec(_models_spec)
sys.modules[_models_spec.name] = models  # dataclasses needs the module registered
_models_spec.loader.exec_module(models)

_proto_spec = importlib.util.spec_from_file_location(
    "tngair_api.protocol", _api_dir / "protocol.py"
)
protocol = importlib.util.module_from_spec(_proto_spec)
sys.modules[_proto_spec.name] = protocol
_proto_spec.loader.exec_module(protocol)

_root_pkg = types.ModuleType("tngair_root")
_root_pkg.__path__ = [str(_api_dir.parent)]
sys.modules[_root_pkg.__name__] = _root_pkg
sys.modules["tngair_root.api"] = _pkg
sys.modules["tngair_root.api.models"] = models
_adaptive_spec = importlib.util.spec_from_file_location(
    "tngair_root.adaptive", _api_dir.parent / "adaptive.py"
)
adaptive = importlib.util.module_from_spec(_adaptive_spec)
sys.modules[_adaptive_spec.name] = adaptive
_adaptive_spec.loader.exec_module(adaptive)

_energy_spec = importlib.util.spec_from_file_location(
    "tngair_root.energy", _api_dir.parent / "energy.py"
)
energy = importlib.util.module_from_spec(_energy_spec)
sys.modules[_energy_spec.name] = energy
_energy_spec.loader.exec_module(energy)

SERIES_KEYS = models.SERIES_KEYS
SNAPSHOT_RE = models.SNAPSHOT_RE
HeatPumpSnapshot = models.HeatPumpSnapshot
ThermostatSettings = models.ThermostatSettings
UserIdentity = models.UserIdentity
BasicSettings = models.BasicSettings
interpolate_equitherm = models.interpolate_equitherm

decode_frame = protocol.decode_frame
encode_frame = protocol.encode_frame
decode_telemetry = protocol.decode_telemetry
decode_weekly_schedule = protocol.decode_weekly_schedule
encode_weekly_schedule = protocol.encode_weekly_schedule
build_response_plain = protocol.build_response_plain
LocalCommand = protocol.LocalCommand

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

    custom_weekly = [[h in (7, 8, 19, 20) for h in range(24)] for _ in range(7)]
    body_w = ts.to_write_body(weekly=custom_weekly)
    check("body weekly override Monday", body_w["Monday"], custom_weekly[0])
    check("body weekly override Sunday", body_w["Sunday"], custom_weekly[6])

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

    print("\nbinary protocol vectors (decode + CRC + byte-for-byte round-trip):")
    vec_fri_rsp = bytes.fromhex(
        "3D85A07E8080CC80803D7E8580808080A080BA488980A0A07FA042D8CBA2A080"
        "7F7F880A7F7F7F7F7F7F7F307F7F7F7FF2A0807F857F7E8022A0107FA07E85A0"
        "80A07E8580809A80A08085A0482880807CA922A8AA6494C57D2DCAF225A0D835"
        "7F7F98D97F7F7F7F7F7F7F707F7F7F7F48805D7FA07E80BAD8A0807F7E857F980DAF"
    )
    vec_sat_req = bytes.fromhex(
        "a21a3fe11f1f531f1fa2e11a1f1f1f1f3f1f25d7161f3f3fe03fdd47543d3f1f"
        "e0e017cde0e0e0e0e0e0e0bde0e0e0e06d3f1fe01ae0e11fbd3f8fe03fe11a3f"
        "1f3fe11a1f1f051f3f1f1a3fd7571f1ff136bd3735b60b88f2a2556dba3f477a"
        "e0e01f74e0e0e0e0e0e0e01fe0e0e0e0d71fc2e03fe11f25473f1fe0e11ae007abd7"
    )
    vec_sat_rsp = bytes.fromhex(
        "0391B46A9494D8949C036A9194949494B494AE5C9D94B4B46BB456CCDFB6B494"
        "6B6B9C466B6B6B6B6B6B6B3C6B6B6B6BE6B4946B916B6A9436B4046BB46A91B4"
        "94B46A9194948E94B49491B45CDC94947ABD36BCBE3D80037929DEE631B4CCF1"
        "6B6BACFF6B6B6B6B6B6B6B546B6B6B6B5C94496BB46A94AECCB4946B6A916B8CB650"
    )

    p1, k1 = decode_frame(vec_fri_rsp)
    t1 = decode_telemetry(p1)
    check("fri_rsp k", k1, 0x80)
    check("fri_rsp magic", t1.magic, 0xAA)
    check("fri_rsp plain[127]", p1[127], 0xA6)
    check("fri_rsp dow", t1.day_of_week, 6)
    check("fri_rsp hh:mm", (t1.hour, t1.minute), (21, 53))
    check("fri_rsp uptime_min", t1.uptime_minutes, 42522)
    check("fri_rsp round-trip", encode_frame(p1, k1), vec_fri_rsp)
    check("fri_rsp auto-key round-trip", encode_frame(p1), vec_fri_rsp)
    check("fri_rsp key salt", protocol.derive_key_salt(vec_fri_rsp, k1), 0xB2)

    p2, k2 = decode_frame(vec_sat_req)
    t2 = decode_telemetry(p2)
    check("sat_req k", k2, 0x1F)
    check("sat_req uptime_min", t2.uptime_minutes, 43836)
    check("sat_req air_temp", t2.air_temperature, -3.6)
    check("sat_req boiler_temp", t2.boiler_temperature, 49.9)
    check("sat_req acc_temp", t2.accumulation_temperature, 37.9)
    check("sat_req room_temp", t2.room_temperature, 21.5)
    check("sat_req day_temp", t2.day_temperature, 21.5)
    check("sat_req flag48", t2.handshake_flag, 0)
    check("sat_req comp37", t2.compressor_freq, 34)
    check("sat_req comp37 Hz", t2.compressor_freq_hz, 68)
    check("sat_req equit_curve", t2.equit_curve, 6)
    check("sat_req status_byte", t2.status_byte, 0x0B)
    check("sat_req three_way_valve_boiler False on 0x0B", t2.three_way_valve_boiler, False)
    p2_boiler = bytearray(p2)
    p2_boiler[3] = 0x1F
    check("sat_req three_way_valve_boiler True on 0x1F", decode_telemetry(bytes(p2_boiler)).three_way_valve_boiler, True)
    check("sat_req header_bytes", t2.header_bytes, bytes.fromhex("d1820b090100"))
    exp_wkday = [h in (6, 7, 8, 16, 17, 18, 19, 20, 21, 22) for h in range(24)]
    exp_wkend = [6 <= h <= 22 for h in range(24)]
    check("sat_req weekly Mon", t2.weekly_schedule[0], exp_wkday)
    check("sat_req weekly Fri", t2.weekly_schedule[4], exp_wkday)
    check("sat_req weekly Sat", t2.weekly_schedule[5], exp_wkend)
    check("sat_req weekly Sun", t2.weekly_schedule[6], exp_wkend)
    check("sat_req weekly round-trip", encode_weekly_schedule(t2.weekly_schedule), p2[54:75])
    check("sat_req round-trip", encode_frame(p2, k2), vec_sat_req)
    check("sat_req auto-key round-trip", encode_frame(p2), vec_sat_req)
    check("sat_req key salt", protocol.derive_key_salt(vec_sat_req, k2), 0xB2)

    p3, k3 = decode_frame(vec_sat_rsp)
    t3 = decode_telemetry(p3)
    check("sat_rsp k", k3, 0x94)
    check("sat_rsp dow", t3.day_of_week, 7)
    check("sat_rsp hh:mm", (t3.hour, t3.minute), (19, 48))
    check("sat_rsp flag48", t3.handshake_flag, 2)
    check("sat_rsp day_temp", t3.day_temperature, 22.0)
    check("sat_rsp night_temp", t3.night_temperature, 22.0)
    check("sat_rsp round-trip", encode_frame(p3, k3), vec_sat_rsp)
    check("sat_rsp auto-key round-trip", encode_frame(p3), vec_sat_rsp)
    check("sat_rsp key salt", protocol.derive_key_salt(vec_sat_rsp, k3), 0xB2)

    print("\nbuild_response_plain (thermostat, ACK, basic settings, vacation):")
    # Reproduce exact plaintext of Sat 19:48 RSP from Sat 19:48 REQ!
    sat_dt = datetime(2026, 12, 5, 19, 48)
    built_sat = build_response_plain(
        p2,
        sat_dt,
        LocalCommand(day_temperature=22.0, night_temperature=22.0, day_night_enabled=False),
    )
    check("reproduces sat_rsp plaintext byte-for-byte", built_sat, p3)
    check("preserves uptime bytes", built_sat[126:128], p2[126:128])

    # ACK test (req[48]==1 -> rsp[48]==0)
    ack_req = bytearray(p2)
    ack_req[48] = 1
    ack_rsp = build_response_plain(bytes(ack_req), sat_dt, None)
    check("ACK resets flag48 to 0", ack_rsp[48], 0)

    # Basic settings + curve + boost test
    basic_rsp = build_response_plain(
        p2,
        sat_dt,
        LocalCommand(
            heating_on=True,
            heating_mode=1,
            heating_boost=True,
            heating_temp_const=41,
            boiler_on=False,
            equitherm_p20=20,
            equitherm_p10=28,
            equitherm_p0=36,
            equitherm_m10=44,
            equitherm_m20=49,
        ),
    )
    check("basic flag48==2", basic_rsp[48], 2)
    check("basic b23 clears bit7 & sets boost 0x30", basic_rsp[23], 0x33)
    check("basic const water 41", basic_rsp[25], 41)
    check("basic zeros 26..30", basic_rsp[26:31], b"\x00\x00\x00\x00\x00")
    check("basic boiler off -> 0x02", basic_rsp[31], 0x02)
    check("basic pool default 37", basic_rsp[35], 37)
    check("basic curve 79..83", list(basic_rsp[79:84]), [20, 28, 36, 44, 49])

    # Combined Vacation command (thermostat + boiler off in one frame)
    vac_rsp = build_response_plain(
        p2,
        sat_dt,
        LocalCommand(
            day_temperature=16.0,
            night_temperature=16.0,
            day_night_enabled=False,
            boiler_on=False,
        ),
    )
    vac_tel = decode_telemetry(vac_rsp)
    check("vacation flag48==2", vac_tel.handshake_flag, 2)
    check("vacation day==16.0", vac_tel.day_temperature, 16.0)
    check("vacation night==16.0", vac_tel.night_temperature, 16.0)
    check("vacation boiler_on==False", vac_tel.boiler_on, False)

    # Weekly schedule + equitherm curve selection in local response
    new_weekly = [[(h % 2 == 0) for h in range(24)] for _ in range(7)]
    sched_rsp = build_response_plain(
        p2,
        sat_dt,
        LocalCommand(
            day_night_enabled=True,
            weekly=new_weekly,
            equit_curve=3,
        ),
    )
    sched_tel = decode_telemetry(sched_rsp)
    check("sched flag48==2", sched_tel.handshake_flag, 2)
    check("sched mode49==2", sched_tel.thermostat_mode, 2)
    check("sched equit_curve==3", sched_tel.equit_curve, 3)
    check("sched weekly matches", sched_tel.weekly_schedule, new_weekly)

    # LocalCommand.merge() coalescing tests
    c_a = LocalCommand(day_temperature=22.0, boiler_boost=True)
    c_b = LocalCommand(day_temperature=22.5, heating_on=True, equit_curve=4)
    c_m = c_a.merge(c_b)
    check("merge overrides day_temp", c_m.day_temperature, 22.5)
    check("merge keeps boiler_boost", c_m.boiler_boost, True)
    check("merge adds heating_on", c_m.heating_on, True)
    check("merge adds equit_curve", c_m.equit_curve, 4)
    c_boff = c_m.merge(LocalCommand(boiler_on=False))
    check("merge boiler_on=False clears boiler_boost", (c_boff.boiler_on, c_boff.boiler_boost), (False, False))
    c_bon = c_boff.merge(LocalCommand(boiler_boost=True))
    check("merge boiler_boost=True re-enables boiler_on", (c_bon.boiler_on, c_bon.boiler_boost), (True, True))

    print("\ndiagnostic mutations of a real cloud write frame:")
    check("mutate same key is bit-identical",
          protocol.mutate_frame(vec_sat_rsp, "reencode_same_key"), vec_sat_rsp)
    m_key = protocol.mutate_frame(vec_sat_rsp, "new_key")
    mp, mk = decode_frame(m_key)
    check("mutate new_key keeps plaintext", mp, p3)
    check("mutate new_key changes key", mk != k3, True)
    mp, mk = decode_frame(protocol.mutate_frame(vec_sat_rsp, "tweak_value"))
    check("mutate tweak_value day +0.5", decode_telemetry(mp).day_temperature, 22.5)
    check("mutate tweak_value keeps key", mk, k3)
    mp, _ = decode_frame(protocol.mutate_frame(vec_sat_rsp, "tweak_time"))
    check("mutate tweak_time minute +1", mp[125], 49)
    edge = bytearray(p3)
    edge[125] = 59
    edge[50:52] = b"\xff\xff"
    edge_raw = protocol.encode_frame(bytes(edge), k3)
    mp, _ = decode_frame(protocol.mutate_frame(edge_raw, "tweak_time"))
    check("mutate tweak_time at :59 steps back, hour kept", (mp[124], mp[125]), (edge[124], 58))
    mp, _ = decode_frame(protocol.mutate_frame(edge_raw, "tweak_value"))
    check("mutate tweak_value does not overflow", mp[50:52], b"\xfa\xff")

    # Bridge methods to HA models
    snap_loc = t2.to_snapshot("0000aabbccddeeff", last_data=sat_dt)
    ts_loc = t2.to_thermostat("0000aabbccddeeff", pending=False)
    bs_loc = t2.to_basic_settings("0000aabbccddeeff", mac="AABBCCDDEEFF", pending=False)
    check("bridge snap air", snap_loc.air_temperature, -3.6)
    check("bridge ts day", ts_loc.day_temperature, 21.5)
    check("bridge ts weekly Mon", ts_loc.weekly[0], exp_wkday)
    check("bridge bs equit_curve", bs_loc.equit_curve, 6)
    check("bridge bs curve P0", bs_loc.equitherm_curve["P0"], 38)

    bs_cloud = BasicSettings.from_body(
        "0000aabbccddeeff",
        "CLOUDMAC1234",
        {
            "HeatSet": {
                "Heat": False,
                "HeatingMode": 1,
                "EquitCurve": 3,
                "Boost": False,
                "EmergencyMode": True,
                "ExtendedHeatSet": {"Regulation": 2, "LeadingThermostat": 0},
            },
            "HeatTemp_Const": 35,
            "HeatTempEqCustom_P20": 26,
            "HeatTempEqCustom_P10": 31,
            "HeatTempEqCustom_P0": 34,
            "HeatTempEqCustom_M10": 37,
            "HeatTempEqCustom_M20": 39,
            "BoilerSet": {"Boiler": True, "Boost": False, "Sensor": True},
            "BoilerTemp": 45,
            "PoolSet": {"Pool": True, "Boost": False},
            "PoolTemp": 30,
            "AccSecure": False,
        },
    )
    bs_merged = t2.to_basic_settings(
        "0000aabbccddeeff",
        mac="AABBCCDDEEFF",
        pending=False,
        existing_basic=bs_cloud,
    )
    check("merge updates equit_curve from telemetry", bs_merged.equit_curve, t2.equit_curve)
    check("merge preserves emergency_mode", bs_merged.emergency_mode, True)
    check("merge preserves pool_on", bs_merged.pool_on, True)
    check("merge preserves acc_secure", bs_merged.acc_secure, False)
    check("merge preserves cloud mac", bs_merged.mac, "CLOUDMAC1234")
    check("merge updates boiler_temp from telemetry", bs_merged.boiler_temp, t2.boiler_temp)
    check("merge updates heating_on from telemetry", bs_merged.heating_on, t2.heating_on)

    print("\nadaptive equitherm controller (PI, frost humidity, weather, forecast, learning):")
    base_curve = {"P20": 15, "P10": 25, "P0": 38, "M10": 45, "M20": 50}
    ad_cfg = adaptive.AdaptiveConfig(
        aggressiveness="balanced",
        min_water_temp=18,
        max_water_temp=50,
        max_offset=6.0,
        update_interval_min=20,
    )
    ad_state = adaptive.AdaptiveState(enabled=True, baseline_curve=dict(base_curve), last_eval_ts=1000.0)

    # Cloudy +3 C, 92% RH, windy, cold front -5 C, house lagging at 21.0 vs 21.5 C
    d1 = adaptive.evaluate_adaptive(
        ad_state,
        ad_cfg,
        adaptive.AdaptiveInputs(
            now_ts=1000.0 + 1800.0,  # +30 min
            heating_on=True,
            vacation_active=False,
            boiler_heating_now=False,
            room_temp=21.0,
            target_room_temp=21.5,
            outdoor_temp=3.0,
            outdoor_humidity=92.0,
            weather_condition="cloudy",
            wind_speed_kmh=25.0,
            forecast_delta_c=-5.0,
            current_curve=base_curve,
            current_heating_mode=1,
            current_equit_curve=6,
        ),
    )
    check("adaptive active status", d1.status, "active")
    check("adaptive frost humidity boost > 1.0", d1.humidity_term > 1.0, True)
    check("adaptive weather+wind boost > 0.5", d1.weather_term > 0.5, True)
    check("adaptive cold forecast preheat > 0.5", d1.forecast_term > 0.5, True)
    check("adaptive P+I positive", d1.p_term > 1.0 and d1.i_term > 0.0, True)
    check("adaptive writes positive shift", d1.should_write and d1.applied_offset >= 3, True)
    check("adaptive clamps M20 at max_water_temp=50", d1.target_curve["M20"], 50)
    check("adaptive clamps P20 at min_water_temp=18", d1.target_curve["P20"] >= 18, True)
    ad_state.last_applied_offset = d1.applied_offset
    ad_state.last_write_ts = 2800.0

    # Boiler pause freezes integral and suppresses writes
    i_before = ad_state.integral
    d_boiler = adaptive.evaluate_adaptive(
        ad_state,
        ad_cfg,
        adaptive.AdaptiveInputs(
            now_ts=2800.0 + 1800.0,
            heating_on=True,
            vacation_active=False,
            boiler_heating_now=True,
            room_temp=20.0,
            target_room_temp=21.5,
            outdoor_temp=3.0,
            current_curve=d1.target_curve,
            current_heating_mode=1,
            current_equit_curve=6,
        ),
    )
    check("adaptive pauses on boiler", d_boiler.status, "paused_boiler")
    check("adaptive boiler pause keeps integral", ad_state.integral, i_before)
    check("adaptive boiler pause skips write", d_boiler.should_write, False)

    # Steady-state bumpless self-learning over 60 minutes transfers part of I into bucket
    ad_state.integral = 2.0
    ad_state.steady_minutes = 0.0
    ad_state.last_eval_ts = 5000.0
    d_learn = adaptive.evaluate_adaptive(
        ad_state,
        ad_cfg,
        adaptive.AdaptiveInputs(
            now_ts=5000.0 + 3600.0,
            heating_on=True,
            vacation_active=False,
            boiler_heating_now=False,
            room_temp=21.5,
            target_room_temp=21.5,
            outdoor_temp=3.2,
            outdoor_humidity=88.0,
            weather_condition="cloudy",
            current_curve=d1.target_curve,
            current_heating_mode=1,
            current_equit_curve=6,
        ),
    )
    check("adaptive bucket key +3_humid", d_learn.bucket_key, "+3_humid")
    check("adaptive learned_updated True", d_learn.learned_updated, True)
    check("adaptive bumpless sum I+L preserved", round(d_learn.i_term + d_learn.learned_term, 2), 2.0)
    check("adaptive persisted round-trip", adaptive.AdaptiveState.from_dict(ad_state.to_dict()).learned_buckets["+3_humid"].samples, 1)

    print("\nPV (FVE) + HDO energy optimizer (surplus, sunny deferral + fallback, HDO VT/pre-VT):")
    vt_w = energy.parse_time_windows("07:00-08:00, 12-13, 17:00-18:00, 20:00-21:00")
    check("parse 4 VT windows", len(vt_w), 4)
    check("07:30 in VT", energy.is_minute_in_windows(7 * 60 + 30, vt_w), True)
    check("11:30 not in VT", energy.is_minute_in_windows(11 * 60 + 30, vt_w), False)
    check("11:30 is 30 min before VT", energy.minutes_until_next_window(11 * 60 + 30, vt_w), 30)

    en_cfg = energy.EnergyConfig(
        grid_export_positive=False,
        surplus_start_w=1500,
        surplus_stop_w=300,
        min_battery_soc=80,
        solar_boiler_temp=56,
        solar_heating_boost=2.0,
        defer_enabled=True,
        defer_start_hour=22,
        defer_fallback_hour=11,
        eco_boiler_temp=42,
        hdo_vt_schedule="07:00-08:00,12:00-13:00,17:00-18:00,20:00-21:00",
        vt_heating_offset=-2.0,
        pre_vt_boost=1.0,
        vt_defer_boiler=True,
        vt_battery_bypass_soc=0,
    )
    en_state = energy.EnergyState(enabled=True, baseline_boiler_temp=50)

    # 1. Evening 22:30 before sunny day -> solar_deferral, boiler -> 42 C
    ed_def = energy.evaluate_energy(
        en_state,
        en_cfg,
        energy.EnergyInputs(
            now_ts=1000.0,
            now_local=datetime(2026, 12, 10, 22, 30),
            vacation_active=False,
            boiler_on=True,
            current_boiler_temp=50,
            grid_power_w=500.0,
            battery_soc=40.0,
            sunny_day_expected=True,
        ),
    )
    check("evening sunny deferral mode", ed_def.mode, "solar_deferral")
    check("evening deferral boiler 42", (ed_def.target_boiler_temp, ed_def.should_write_boiler), (42, True))

    # 2. Morning 11:05 fallback when sun never showed up -> restores baseline 50 C!
    ed_fb = energy.evaluate_energy(
        en_state,
        en_cfg,
        energy.EnergyInputs(
            now_ts=2000.0,
            now_local=datetime(2026, 12, 11, 11, 5),
            vacation_active=False,
            boiler_on=True,
            current_boiler_temp=42,
            grid_power_w=600.0,
            battery_soc=35.0,
            sunny_day_expected=True,
        ),
    )
    check("11:05 pre-VT boost active", ed_fb.mode, "pre_high_tariff")
    check("11:05 fallback restores boiler 50", (ed_fb.target_boiler_temp, ed_fb.heating_offset), (50, 1.0))

    # 3. High tariff 12:15 without PV surplus -> high_tariff setback (-2 C, boiler 42 C)
    ed_vt = energy.evaluate_energy(
        en_state,
        en_cfg,
        energy.EnergyInputs(
            now_ts=3000.0,
            now_local=datetime(2026, 12, 11, 12, 15),
            vacation_active=False,
            boiler_on=True,
            current_boiler_temp=50,
            grid_power_w=400.0,
            battery_soc=50.0,
            sunny_day_expected=False,
        ),
    )
    check("12:15 VT mode", ed_vt.mode, "high_tariff")
    check("12:15 VT setback", (ed_vt.heating_offset, ed_vt.target_boiler_temp), (-2.0, 42))

    # 4. PV surplus (-2200 W export, battery 88%) even during VT -> sustain 3 min -> solar_surplus overrides VT!
    ed_pv1 = energy.evaluate_energy(
        en_state,
        en_cfg,
        energy.EnergyInputs(
            now_ts=4000.0,
            now_local=datetime(2026, 12, 11, 12, 20),
            vacation_active=False,
            boiler_on=True,
            current_boiler_temp=50,
            grid_power_w=-2200.0,
            battery_soc=88.0,
        ),
    )
    check("PV surplus waits for 3m sustain", ed_pv1.mode, "high_tariff")
    ed_pv2 = energy.evaluate_energy(
        en_state,
        en_cfg,
        energy.EnergyInputs(
            now_ts=4200.0,  # +200s >= 180s
            now_local=datetime(2026, 12, 11, 12, 23),
            vacation_active=False,
            boiler_on=True,
            current_boiler_temp=50,
            grid_power_w=-2200.0,
            battery_soc=88.0,
        ),
    )
    check("PV surplus activates and overrides VT", ed_pv2.mode, "solar_surplus")
    check("PV surplus boosts boiler 56 & heating +2.0", (ed_pv2.target_boiler_temp, ed_pv2.heating_offset), (56, 2.0))

    # 5. Once active, small cloud / HP consumption (grid = -100 W export) keeps solar_surplus running!
    ed_pv_hold = energy.evaluate_energy(
        en_state,
        en_cfg,
        energy.EnergyInputs(
            now_ts=4500.0,
            now_local=datetime(2026, 12, 11, 12, 28),
            vacation_active=False,
            boiler_on=True,
            current_boiler_temp=56,
            grid_power_w=-100.0,
            battery_soc=85.0,
        ),
    )
    check("PV surplus holds during HP self-consumption", ed_pv_hold.mode, "solar_surplus")

    # 6. Adaptive controller pauses self-learning during temporary energy_offset_c != 0
    ad_state.integral = 2.0
    ad_state.steady_minutes = 0.0
    ad_state.last_eval_ts = 9000.0
    d_en = adaptive.evaluate_adaptive(
        ad_state,
        ad_cfg,
        adaptive.AdaptiveInputs(
            now_ts=9000.0 + 3600.0,
            heating_on=True,
            vacation_active=False,
            boiler_heating_now=False,
            room_temp=21.5,
            target_room_temp=21.5,
            outdoor_temp=3.2,
            outdoor_humidity=88.0,
            weather_condition="sunny",
            energy_offset_c=2.0,
            current_curve=base_curve,
            current_heating_mode=1,
            current_equit_curve=6,
        ),
    )
    check("adaptive includes energy_term +2.0", d_en.energy_term, 2.0)
    check("adaptive pauses learning during energy offset", d_en.learned_updated, False)

    # 7. Hardware pump bits (plain[3]) & reverse-cycle defrost detection + adaptive pause
    print("\nHardware pump bits (plain[3]) & defrost detection:")
    def _tel(status_byte: int, comp_raw: int, op1: float, op4: float, air: float) -> protocol.LocalTelemetry:
        curve = {"P20": 20, "P10": 32, "P0": 42, "M10": 48, "M20": 50}
        return protocol.LocalTelemetry(
            magic=0xAA,
            header_bytes=bytes([0xD1, 0x82, status_byte, 0x09, 0x01, 0x00]),
            status_byte=status_byte,
            boiler_demand=bool(status_byte & 0x02),
            op_temp_1=op1,
            op_temp_2=28.0,
            op_temp_3=5.8,
            op_temp_4=op4,
            air_temperature=air,
            boiler_temperature=50.0,
            accumulation_temperature=36.0,
            room_temperature=21.5,
            heat_byte=0x83,
            heating_on=True,
            mode_equitherm=True,
            heating_boost=False,
            heating_temp_const=36,
            equit_curve=6,
            active_equitherm_curve=curve,
            custom_equitherm_curve=curve,
            boiler_byte=0x03,
            boiler_on=True,
            boiler_sensor=True,
            boiler_boost=False,
            boiler_temp=50,
            pool_temp=37,
            compressor_freq=comp_raw,
            handshake_flag=0,
            thermostat_mode=1,
            day_temperature=21.5,
            night_temperature=21.5,
            weekly_schedule=[[True] * 24 for _ in range(7)],
            day_of_week=1,
            hour=10,
            minute=15,
            uptime_minutes=100,
        )

    t_idle = _tel(0x08, 0, 35.0, 36.0, 0.0)
    t_acc = _tel(0x09, 28, 36.8, 48.5, -0.4)
    t_call = _tel(0x0A, 0, 35.0, 36.0, 0.0)
    t_heat = _tel(0x0B, 28, 36.8, 48.5, -0.4)
    t_boil_only = _tel(0x1D, 29, 53.0, 68.0, 2.0)
    t_boil_house = _tel(0x1F, 29, 53.0, 68.0, 2.0)
    # Real captured defrost cycle (10:13 -> 10:19):
    t_defrost_peak = _tel(0x0B, 41, 30.7, 29.1, -0.7)  # 82 Hz, op4 < op1
    t_defrost_end = _tel(0x0B, 7, 31.3, 30.1, -0.3)    # 14 Hz, op4 < op1
    t_post_defrost = _tel(0x0B, 29, 36.8, 48.5, -0.4)  # 58 Hz, normal heating

    check("0x08 primary=False house=False valve=False", (t_idle.primary_pump_active, t_idle.house_pump_active, t_idle.three_way_valve_boiler), (False, False, False))
    check("0x09 primary=True house=False valve=False", (t_acc.primary_pump_active, t_acc.house_pump_active, t_acc.three_way_valve_boiler), (True, False, False))
    check("0x0A primary=False house=True valve=False", (t_call.primary_pump_active, t_call.house_pump_active, t_call.three_way_valve_boiler), (False, True, False))
    check("0x0B primary=True house=True valve=False", (t_heat.primary_pump_active, t_heat.house_pump_active, t_heat.three_way_valve_boiler), (True, True, False))
    check("0x1D primary=True house=False valve=True", (t_boil_only.primary_pump_active, t_boil_only.house_pump_active, t_boil_only.three_way_valve_boiler), (True, False, True))
    check("0x1F primary=True house=True valve=True", (t_boil_house.primary_pump_active, t_boil_house.house_pump_active, t_boil_house.three_way_valve_boiler), (True, True, True))
    check("defrost detected at 82Hz op4<op1", t_defrost_peak.defrost_active, True)
    check("no defrost at low tail/startup 14Hz op4<op1", t_defrost_end.defrost_active, False)
    check("no defrost at cold startup 26Hz +4C", _tel(0x0B, 13, 35.0, 28.0, 4.0).defrost_active, False)
    check("no defrost at 60Hz +7C", _tel(0x0B, 30, 35.0, 28.0, 7.0).defrost_active, False)
    check("no defrost during normal heating", t_post_defrost.defrost_active, False)
    check("no defrost when compressor idle", t_idle.defrost_active, False)

    d_defrost = adaptive.evaluate_adaptive(
        ad_state,
        ad_cfg,
        adaptive.AdaptiveInputs(
            now_ts=12000.0,
            heating_on=True,
            vacation_active=False,
            boiler_heating_now=False,
            defrost_active=True,
            room_temp=21.0,
            target_room_temp=21.5,
            outdoor_temp=-0.7,
            current_curve=base_curve,
            current_heating_mode=1,
            current_equit_curve=6,
        ),
    )
    check("adaptive pauses during defrost", d_defrost.status, "paused_defrost")
    check("adaptive skips write during defrost", d_defrost.should_write, False)

    # 8. Five new FVE + HDO optimizations (v0.13.0)
    print("\nFVE + HDO v0.13.0 rules (VT boiler/heating pause + guards, battery bypass, PV production, midday COP):")
    en_cfg2 = energy.EnergyConfig(
        grid_export_positive=True,  # GoodWe +W = export, -W = import
        surplus_start_w=1500,
        surplus_stop_w=300,
        min_battery_soc=50,
        pv_use_production=True,
        solar_boiler_temp=54,
        solar_heating_boost=2.0,
        defer_enabled=False,
        midday_boiler_enabled=True,
        midday_start_hour=12,
        midday_end_hour=15,
        midday_boiler_boost=2,
        hdo_vt_schedule="07:00-08:00,17:00-18:00",
        vt_heating_offset=-2.0,
        pre_vt_boost=1.0,
        vt_defer_boiler=True,
        vt_boiler_off=True,
        vt_boiler_min_temp=35.0,
        vt_heating_pause=True,
        vt_pause_min_outdoor_temp=-10.0,
        vt_pause_max_room_drop=0.5,
        vt_battery_bypass_soc=60,
    )
    en_s2 = energy.EnergyState(enabled=True, baseline_boiler_temp=50, baseline_boiler_on=True, baseline_heating_on=True)

    # 8a. VT with low battery (30%) -> pauses both boiler_on and heating_on!
    d_vt_pause = energy.evaluate_energy(
        en_s2,
        en_cfg2,
        energy.EnergyInputs(
            now_ts=1000.0,
            now_local=datetime(2026, 12, 13, 7, 15),
            vacation_active=False,
            boiler_on=True,
            heating_on=True,
            current_boiler_temp=50,
            boiler_temperature=46.0,
            outdoor_temp=-2.0,
            room_temp=21.4,
            target_room_temp=21.5,
            grid_power_w=-400.0,
            pv_power_w=0.0,
            battery_soc=30.0,
        ),
    )
    check("VT pauses boiler_on", (d_vt_pause.target_boiler_on, d_vt_pause.should_write_boiler_on), (False, True))
    check("VT pauses heating_on", (d_vt_pause.target_heating_on, d_vt_pause.should_write_heating_on), (False, True))
    check("VT skips boiler_temp write while turning boiler off", d_vt_pause.should_write_boiler, False)

    # 8b. Safety guard: room drops by 0.5 C during VT -> resumes heating_on immediately!
    d_vt_guard = energy.evaluate_energy(
        en_s2,
        en_cfg2,
        energy.EnergyInputs(
            now_ts=1300.0,
            now_local=datetime(2026, 12, 13, 7, 30),
            vacation_active=False,
            boiler_on=False,
            heating_on=False,
            current_boiler_temp=50,
            boiler_temperature=34.0,  # also below 35 C safety floor!
            outdoor_temp=-2.0,
            room_temp=21.0,
            target_room_temp=21.5,
            grid_power_w=-400.0,
            pv_power_w=0.0,
            battery_soc=30.0,
        ),
    )
    check("VT room-drop guard restores heating_on", (d_vt_guard.target_heating_on, d_vt_guard.should_write_heating_on, d_vt_guard.vt_pause_blocked_reason), (True, True, "room_drop"))
    check("VT boiler safety <35C restores boiler_on", (d_vt_guard.target_boiler_on, d_vt_guard.should_write_boiler_on), (True, True))

    # 8c. VT with charged battery (75% >= 60%) -> battery bypass!
    en_s2.paused_boiler_by_energy = False
    en_s2.paused_heating_by_energy = False
    d_bypass = energy.evaluate_energy(
        en_s2,
        en_cfg2,
        energy.EnergyInputs(
            now_ts=2000.0,
            now_local=datetime(2026, 12, 13, 17, 15),
            vacation_active=False,
            boiler_on=True,
            heating_on=True,
            current_boiler_temp=50,
            boiler_temperature=48.0,
            outdoor_temp=0.0,
            room_temp=21.5,
            target_room_temp=21.5,
            grid_power_w=0.0,
            pv_power_w=0.0,
            battery_soc=75.0,
        ),
    )
    check("VT battery bypass mode", (d_bypass.mode, d_bypass.battery_vt_bypass, d_bypass.heating_offset), ("vt_battery_bypass", True, 0.0))
    check("VT battery bypass does not pause switches", (d_bypass.should_write_boiler_on, d_bypass.should_write_heating_on), (False, False))

    # 8d. Midday COP boost at 13:00 (NT, no PV surplus) -> raises boiler 50 -> 52 C
    d_mid = energy.evaluate_energy(
        en_s2,
        en_cfg2,
        energy.EnergyInputs(
            now_ts=3000.0,
            now_local=datetime(2026, 12, 13, 13, 0),
            vacation_active=False,
            boiler_on=True,
            heating_on=True,
            current_boiler_temp=50,
            grid_power_w=-300.0,
            pv_power_w=200.0,
            battery_soc=40.0,
        ),
    )
    check("midday COP boost mode & boiler 52", (d_mid.mode, d_mid.target_boiler_temp, d_mid.should_write_boiler), ("midday_cop_boost", 52, True))

    # 8e. PV production trigger while battery is charging (grid=0 W, PV=2200 W, battery=55% >= 50%)
    energy.evaluate_energy(
        en_s2,
        en_cfg2,
        energy.EnergyInputs(
            now_ts=4000.0,
            now_local=datetime(2026, 12, 13, 13, 10),
            vacation_active=False,
            boiler_on=True,
            heating_on=True,
            current_boiler_temp=50,
            grid_power_w=0.0,
            pv_power_w=2200.0,
            battery_soc=55.0,
        ),
    )
    d_pv_prod = energy.evaluate_energy(
        en_s2,
        en_cfg2,
        energy.EnergyInputs(
            now_ts=4200.0,
            now_local=datetime(2026, 12, 13, 13, 14),
            vacation_active=False,
            boiler_on=True,
            heating_on=True,
            current_boiler_temp=50,
            grid_power_w=0.0,
            pv_power_w=2200.0,
            battery_soc=58.0,
        ),
    )
    check("pv_use_production starts solar_surplus at 0W export", (d_pv_prod.mode, d_pv_prod.target_boiler_temp), ("solar_surplus", 54))

    # 8f. EnergyState round-trip persistence of pause flags
    en_s2.paused_boiler_by_energy = True
    en_s2.paused_heating_by_energy = True
    rt = energy.EnergyState.from_dict(en_s2.to_dict())
    check("EnergyState persists pause flags", (rt.paused_boiler_by_energy, rt.paused_heating_by_energy), (True, True))

    # 9. Self-learning night DHW setback (15-min slot resolution, v0.14.2)
    print("\nSelf-learning night DHW setback (15-min slots, 1.0C drop, weekday/weekend, HDO shift, live EMA):")
    # Synthesize 7 days (5 weekdays: Mon-Fri Dec 7-11, 2 weekend days: Sat-Sun Dec 12-13, 2026)
    # Realistic user pattern:
    # Weekdays: morning shower 08:50 (-1.1 C), evening shower 20:50 (-1.2 C)
    # Weekends: morning shower 09:30 (-1.1 C), evening shower 21:05 (-1.1 C)
    dhw_samples = []
    for day_offset in range(7):
        day_num = 7 + day_offset  # Dec 7, 2026 is Monday (weekday=0)
        is_we = day_offset >= 5
        m_hr, m_min = (9, 30) if is_we else (8, 50)
        e_hr, e_min = (21, 5) if is_we else (20, 50)
        # Passive gentle cooling through the night (0.1 C/h -> must NOT trigger draw)
        for h in range(24):
            t_base = 50.0 - 0.1 * (h % 4)
            dhw_samples.append((datetime(2026, 12, day_num, h, 0), t_base))
            if h == m_hr:
                dhw_samples.append((datetime(2026, 12, day_num, h, m_min), 49.8))
                dhw_samples.append((datetime(2026, 12, day_num, h, m_min + 4), 48.6))  # -1.2 C
            if h == e_hr:
                dhw_samples.append((datetime(2026, 12, day_num, h, e_min), 49.5))
                dhw_samples.append((datetime(2026, 12, day_num, h, e_min + 5), 48.2))  # -1.3 C

    prof = energy.analyze_dhw_history(dhw_samples, scan_ts=5000.0)
    check("DHW history weekday/weekend day counts", (prof.weekday_days, prof.weekend_days), (5, 2))
    check("DHW history weekday/weekend draw counts", (prof.weekday_draws, prof.weekend_draws), (10, 4))
    slot_0845 = 8 * 4 + 3  # 08:45..09:00
    slot_2045 = 20 * 4 + 3  # 20:45..21:00
    slot_0930 = 9 * 4 + 2  # 09:30..09:45
    slot_2100 = 21 * 4 + 0  # 21:00..21:15
    check("DHW detects weekday 08:45 & 20:45 slots", (prof.weekday_slots[slot_0845], prof.weekday_slots[slot_2045], prof.weekday_slots[8]), (1.0, 1.0, 0.0))
    check("DHW detects weekend 09:30 & 21:00 slots", (prof.weekend_slots[slot_0930], prof.weekend_slots[slot_2100], prof.weekend_slots[slot_0845]), (1.0, 1.0, 0.0))

    wk_win = energy.compute_night_dhw_window(prof, is_weekend=False)
    we_win = energy.compute_night_dhw_window(prof, is_weekend=True)
    # 20:45 slot ends 21:00 + 15m margin = 21:15 (1275); 08:45 - 60m = 07:45 (465)
    check("DHW learned weekday window 21:15->07:45", wk_win, (21 * 60 + 15, 7 * 60 + 45, True))
    # 21:00 slot ends 21:15 + 15m margin = 21:30 (1290); 09:30 - 60m = 08:30 (510)
    check("DHW learned weekend window 21:30->08:30", we_win, (21 * 60 + 30, 8 * 60 + 30, True))

    # HDO smart shift: VT 07:00-08:00 overlaps 07:45, but 08:00..08:45 has >=45m NT -> moves cleanly to 08:00!
    wk_win_vt_after = energy.compute_night_dhw_window(
        prof, is_weekend=False, vt_windows=energy.parse_time_windows("07:00-08:00")
    )
    check("DHW weekday reheat waits for 08:00 NT end of VT (45m left)", wk_win_vt_after, (21 * 60 + 15, 8 * 60, True))
    # If VT 07:30-08:30 leaves only 15m before 08:45 -> shifts earlier to 06:45 (45m of NT before 07:30 VT)!
    wk_win_vt_before = energy.compute_night_dhw_window(
        prof, is_weekend=False, vt_windows=energy.parse_time_windows("07:30-08:30")
    )
    check("DHW weekday reheat shifts before VT when <45m left", wk_win_vt_before, (21 * 60 + 15, 6 * 60 + 45, True))

    # Evaluate energy mode at weekday 21:20 (cloudy) -> night_dhw_eco, boiler -> 42 C
    en_cfg_night = energy.EnergyConfig(
        defer_enabled=True,
        defer_start_hour=22,
        defer_fallback_hour=11,
        eco_boiler_temp=42,
        night_dhw_mode="auto",
        hdo_vt_schedule="07:00-08:00",
        vt_battery_bypass_soc=0,
    )
    en_s_night = energy.EnergyState(
        enabled=True,
        baseline_boiler_temp=50,
        dhw_profile=prof,
    )
    d_night = energy.evaluate_energy(
        en_s_night,
        en_cfg_night,
        energy.EnergyInputs(
            now_ts=10000.0,
            now_local=datetime(2026, 12, 14, 21, 20),  # Monday 21:20
            vacation_active=False,
            boiler_on=True,
            current_boiler_temp=50,
            sunny_day_expected=False,
        ),
    )
    check("weekday 21:20 cloudy -> night_dhw_eco", (d_night.mode, d_night.target_boiler_temp, d_night.should_write_boiler), ("night_dhw_eco", 42, True))
    check("weekday 15-min window strings", (d_night.night_dhw_window_weekday, d_night.night_dhw_window_weekend, d_night.night_dhw_end_time, d_night.night_dhw_learned), ("21:15-08:00", "21:30-08:30", "08:00", True))

    # Weekday 08:05 cloudy -> morning preheat back to 50 C (45m before 08:50 shower!)
    d_morn_cloudy = energy.evaluate_energy(
        en_s_night,
        en_cfg_night,
        energy.EnergyInputs(
            now_ts=12000.0,
            now_local=datetime(2026, 12, 15, 8, 5),  # Tuesday 08:05
            vacation_active=False,
            boiler_on=True,
            current_boiler_temp=42,
            sunny_day_expected=False,
        ),
    )
    check("weekday 08:05 cloudy -> restores 50 C", (d_morn_cloudy.mode, d_morn_cloudy.target_boiler_temp), ("normal", 50))

    # Weekday 08:05 sunny -> seamlessly hands off to solar_deferral (stays 42 C until PV/11:00)!
    d_morn_sunny = energy.evaluate_energy(
        en_s_night,
        en_cfg_night,
        energy.EnergyInputs(
            now_ts=13000.0,
            now_local=datetime(2026, 12, 15, 8, 5),
            vacation_active=False,
            boiler_on=True,
            current_boiler_temp=42,
            sunny_day_expected=True,
        ),
    )
    check("weekday 08:05 sunny -> hands off to solar_deferral", (d_morn_sunny.mode, d_morn_sunny.target_boiler_temp), ("solar_deferral", 42))

    # Live incremental EMA sample detection & persistence round-trip
    live_s = energy.EnergyState(enabled=True)
    energy.record_live_boiler_sample(live_s, 1000.0, datetime(2026, 12, 15, 20, 20), 50.0)
    changed_draw = energy.record_live_boiler_sample(live_s, 1300.0, datetime(2026, 12, 15, 20, 24), 48.8)
    slot_2015 = 20 * 4 + 1
    check("live boiler drop >= 1.0C records slot 20:15", (changed_draw, live_s.dhw_profile.today_draw_slots), (True, [slot_2015]))
    changed_roll = energy.record_live_boiler_sample(live_s, 90000.0, datetime(2026, 12, 16, 0, 5), 49.0)
    check("midnight rollover updates weekday EMA", (changed_roll, live_s.dhw_profile.weekday_days, live_s.dhw_profile.weekday_slots[slot_2015]), (True, 1, 1.0))
    rt_dhw = energy.EnergyState.from_dict(en_s_night.to_dict()).dhw_profile
    check("DHWUsageProfile v2 round-trip persistence", (rt_dhw.weekday_days, rt_dhw.weekend_days, rt_dhw.weekday_slots[slot_2045], rt_dhw.weekday_draws), (5, 2, 1.0, 10))
    # Legacy v1 profile triggers clean upgrade rescan (last_history_scan_ts=None)
    v1_rt = energy.DHWUsageProfile.from_dict({"weekday_hours": [0.0] * 24, "weekday_days": 5, "last_history_scan_ts": 1234.0})
    check("legacy v1 profile triggers auto rescan", v1_rt.last_history_scan_ts, None)
    # Empty v2 profile (e.g. failed v0.14.2 scan) also resets last_history_scan_ts to None
    empty_v2 = energy.DHWUsageProfile.from_dict(
        {
            "version": 2,
            "weekday_slots": [0.0] * 96,
            "weekend_slots": [0.0] * 96,
            "weekday_days": 0,
            "weekend_days": 0,
            "last_history_scan_ts": 9999.0,
        }
    )
    check("empty v2 profile triggers auto rescan", empty_v2.last_history_scan_ts, None)

    # Manual night DHW mode (fixed 21:00-06:00 regardless of learned profile)
    en_cfg_manual = energy.EnergyConfig(
        defer_enabled=False,
        eco_boiler_temp=42,
        night_dhw_mode="manual",
        night_dhw_start_hour=21,
        night_dhw_end_hour=6,
        vt_battery_bypass_soc=0,
    )
    d_man_on = energy.evaluate_energy(
        en_s_night,
        en_cfg_manual,
        energy.EnergyInputs(
            now_ts=15000.0,
            now_local=datetime(2026, 12, 15, 21, 15),
            vacation_active=False,
            boiler_on=True,
            current_boiler_temp=50,
            sunny_day_expected=False,
        ),
    )
    check("manual night DHW active at 21:15", (d_man_on.mode, d_man_on.night_dhw_mode, d_man_on.target_boiler_temp, d_man_on.night_dhw_window_weekday), ("night_dhw_eco", "manual", 42, "21:00-06:00"))
    d_man_off = energy.evaluate_energy(
        en_s_night,
        en_cfg_manual,
        energy.EnergyInputs(
            now_ts=16000.0,
            now_local=datetime(2026, 12, 16, 6, 5),
            vacation_active=False,
            boiler_on=True,
            current_boiler_temp=42,
            sunny_day_expected=False,
        ),
    )
    check("manual night DHW restores 50 C at 06:05", (d_man_off.mode, d_man_off.target_boiler_temp), ("normal", 50))

    # 10. Audit hardening & collision fixes (v0.14.5)
    print("\nAudit hardening & collision fixes (v0.14.5):")

    # 10a. Vacation with turn_off_boiler=True while paused_boiler_by_energy=True must NOT turn boiler ON
    vac_s1 = energy.EnergyState(
        enabled=True,
        baseline_boiler_temp=50,
        baseline_boiler_on=True,
        paused_boiler_by_energy=True,
    )
    d_vac_off = energy.evaluate_energy(
        vac_s1,
        en_cfg2,
        energy.EnergyInputs(
            now_ts=1000.0,
            now_local=datetime(2026, 12, 16, 10, 0),
            vacation_active=True,
            vacation_turn_off_boiler=True,
            boiler_on=False,
            current_boiler_temp=42,
        ),
    )
    check(
        "vacation(turn_off_boiler=True) clears pause without turning boiler ON",
        (d_vac_off.should_write_boiler_on, vac_s1.paused_boiler_by_energy),
        (False, False),
    )

    # 10b. Vacation with turn_off_boiler=False restores both boiler_on AND baseline_boiler_temp
    vac_s2 = energy.EnergyState(
        enabled=True,
        baseline_boiler_temp=50,
        baseline_boiler_on=True,
        paused_boiler_by_energy=True,
    )
    d_vac_keep = energy.evaluate_energy(
        vac_s2,
        en_cfg2,
        energy.EnergyInputs(
            now_ts=1000.0,
            now_local=datetime(2026, 12, 16, 10, 0),
            vacation_active=True,
            vacation_turn_off_boiler=False,
            boiler_on=False,
            current_boiler_temp=42,
        ),
    )
    check(
        "vacation(turn_off_boiler=False) restores boiler_on and baseline_boiler_temp",
        (d_vac_keep.target_boiler_on, d_vac_keep.should_write_boiler_on, d_vac_keep.target_boiler_temp, d_vac_keep.should_write_boiler),
        (True, True, 50, True),
    )

    # 10c. VT guard hysteresis (boiler +2 C, outdoor +1 C, room -0.2 C)
    hyst_s = energy.EnergyState(enabled=True, baseline_boiler_temp=50, baseline_boiler_on=True, baseline_heating_on=True)
    # Trip all three guards inside 07:00-08:00 VT
    d_h_trip = energy.evaluate_energy(
        hyst_s,
        en_cfg2,
        energy.EnergyInputs(
            now_ts=1000.0,
            now_local=datetime(2026, 12, 16, 7, 10),
            vacation_active=False,
            boiler_on=True,
            heating_on=True,
            current_boiler_temp=50,
            boiler_temperature=34.5,   # < 35.0
            outdoor_temp=-10.5,        # < -10.0
            room_temp=21.0,            # drop 0.5 >= 0.5
            target_room_temp=21.5,
            battery_soc=20.0,
        ),
    )
    check("VT guards trip initially", (hyst_s.vt_boiler_guard_active, hyst_s.vt_outdoor_guard_active, hyst_s.vt_room_guard_active, d_h_trip.vt_pause_blocked_reason), (True, True, True, "outdoor_cold"))

    # Inside hysteresis band (35.5 C boiler, -9.5 C outdoor, 0.4 C drop) -> MUST stay latched!
    d_h_hold = energy.evaluate_energy(
        hyst_s,
        en_cfg2,
        energy.EnergyInputs(
            now_ts=1060.0,
            now_local=datetime(2026, 12, 16, 7, 11),
            vacation_active=False,
            boiler_on=True,
            heating_on=True,
            current_boiler_temp=50,
            boiler_temperature=35.5,   # < 37.0 -> stays blocked
            outdoor_temp=-9.5,         # < -9.0 -> stays blocked
            room_temp=21.1,            # drop 0.4 > 0.3 -> stays blocked
            target_room_temp=21.5,
            battery_soc=20.0,
        ),
    )
    check(
        "VT guards hold inside hysteresis band",
        (d_h_hold.should_write_boiler_on, d_h_hold.should_write_heating_on, hyst_s.vt_boiler_guard_active, hyst_s.vt_outdoor_guard_active, hyst_s.vt_room_guard_active),
        (False, False, True, True, True),
    )

    # Clear hysteresis band (37.0 C boiler, -9.0 C outdoor, 0.3 C drop) -> re-pauses!
    d_h_rel = energy.evaluate_energy(
        hyst_s,
        en_cfg2,
        energy.EnergyInputs(
            now_ts=1120.0,
            now_local=datetime(2026, 12, 16, 7, 12),
            vacation_active=False,
            boiler_on=True,
            heating_on=True,
            current_boiler_temp=50,
            boiler_temperature=37.0,
            outdoor_temp=-9.0,
            room_temp=21.2,
            target_room_temp=21.5,
            battery_soc=20.0,
        ),
    )
    check(
        "VT guards release past hysteresis band",
        (d_h_rel.target_boiler_on, d_h_rel.should_write_boiler_on, d_h_rel.target_heating_on, d_h_rel.should_write_heating_on),
        (False, True, False, True),
    )

    # 10d. Boost protection in VT, night DHW eco, and adaptive
    boost_s = energy.EnergyState(enabled=True, baseline_boiler_temp=50)
    d_b_vt = energy.evaluate_energy(
        boost_s,
        en_cfg2,
        energy.EnergyInputs(
            now_ts=2000.0,
            now_local=datetime(2026, 12, 16, 7, 15),
            vacation_active=False,
            boiler_on=True,
            heating_on=True,
            boiler_boost=True,
            heating_boost=True,
            current_boiler_temp=50,
            boiler_temperature=45.0,
            outdoor_temp=2.0,
            room_temp=21.5,
            target_room_temp=21.5,
            battery_soc=20.0,
        ),
    )
    check(
        "Boost blocks VT boiler_off, boiler lowering, and heating_pause",
        (d_b_vt.should_write_boiler_on, d_b_vt.should_write_boiler, d_b_vt.should_write_heating_on, d_b_vt.vt_pause_blocked_reason),
        (False, False, False, "boost"),
    )
    d_b_night = energy.evaluate_energy(
        boost_s,
        en_cfg_manual,
        energy.EnergyInputs(
            now_ts=3000.0,
            now_local=datetime(2026, 12, 16, 21, 30),
            vacation_active=False,
            boiler_on=True,
            boiler_boost=True,
            current_boiler_temp=50,
        ),
    )
    check("boiler_boost prevents lowering target during night_dhw_eco", d_b_night.should_write_boiler, False)

    ad_boost_s = adaptive.AdaptiveState(enabled=True, baseline_curve=dict(base_curve))
    d_ad_boost = adaptive.evaluate_adaptive(
        ad_boost_s,
        ad_cfg,
        adaptive.AdaptiveInputs(
            now_ts=5000.0,
            heating_on=True,
            vacation_active=False,
            boiler_heating_now=False,
            heating_boost=True,
            room_temp=20.5,
            target_room_temp=21.5,
            outdoor_temp=2.0,
            current_curve=base_curve,
            current_heating_mode=1,
            current_equit_curve=6,
        ),
    )
    check("adaptive pauses during heating_boost", (d_ad_boost.status, d_ad_boost.should_write), ("paused_boost", False))

    # 10e. Manual VT overrides hold until VT ends, then auto-reset; manual boiler temp override clears on mode change
    ovr_s = energy.EnergyState(
        enabled=True,
        baseline_boiler_temp=50,
        manual_vt_boiler_override=True,
        manual_vt_heating_override=True,
        manual_boiler_temp_override_mode="high_tariff",
        manual_boiler_temp_override_until=5000.0,
    )
    d_ovr_vt = energy.evaluate_energy(
        ovr_s,
        en_cfg2,
        energy.EnergyInputs(
            now_ts=2000.0,
            now_local=datetime(2026, 12, 16, 7, 20),
            vacation_active=False,
            boiler_on=True,
            heating_on=True,
            current_boiler_temp=50,
            boiler_temperature=45.0,
            outdoor_temp=2.0,
            room_temp=21.5,
            target_room_temp=21.5,
            battery_soc=20.0,
        ),
    )
    check(
        "manual overrides hold during VT",
        (d_ovr_vt.should_write_boiler_on, d_ovr_vt.should_write_heating_on, d_ovr_vt.should_write_boiler, d_ovr_vt.vt_pause_blocked_reason),
        (False, False, False, "manual_override"),
    )
    energy.evaluate_energy(
        ovr_s,
        en_cfg2,
        energy.EnergyInputs(
            now_ts=2060.0,
            now_local=datetime(2026, 12, 16, 8, 5),  # NT
            vacation_active=False,
            boiler_on=True,
            heating_on=True,
            current_boiler_temp=50,
            battery_soc=20.0,
        ),
    )
    check(
        "manual overrides auto-clear on NT",
        (ovr_s.manual_vt_boiler_override, ovr_s.manual_vt_heating_override, ovr_s.manual_boiler_temp_override_mode),
        (False, False, None),
    )

    # 10f. Adaptive freezes PI integral during energy_offset_c != 0 and writes promptly on >=0.5 C shift
    ad_en_s = adaptive.AdaptiveState(
        enabled=True,
        baseline_curve=dict(base_curve),
        integral=0.5,
        last_eval_ts=10000.0,
        last_write_ts=10000.0,
        last_energy_offset=0.0,
    )
    d_ad_en = adaptive.evaluate_adaptive(
        ad_en_s,
        ad_cfg,
        adaptive.AdaptiveInputs(
            now_ts=10120.0,  # only 2 min since last write (< 20 min update_interval_min!)
            heating_on=True,
            vacation_active=False,
            boiler_heating_now=False,
            room_temp=22.5,  # warm room would normally integrate negative!
            target_room_temp=21.5,
            outdoor_temp=2.0,
            energy_offset_c=2.0,
            current_curve=base_curve,
            current_heating_mode=1,
            current_equit_curve=6,
        ),
    )
    check(
        "adaptive freezes integral during energy offset and writes promptly",
        (round(ad_en_s.integral, 2), d_ad_en.should_write),
        (0.5, True),
    )

    # 10g. Nighttime inverted grid sign guard: +4000 W export with 0 W PV must NOT start solar_surplus
    inv_s = energy.EnergyState(enabled=True, baseline_boiler_temp=50)
    energy.evaluate_energy(
        inv_s,
        en_cfg2,
        energy.EnergyInputs(
            now_ts=1000.0,
            now_local=datetime(2026, 12, 16, 23, 0),
            vacation_active=False,
            boiler_on=True,
            current_boiler_temp=50,
            grid_power_w=4000.0,
            pv_power_w=0.0,
            battery_soc=90.0,
        ),
    )
    d_inv = energy.evaluate_energy(
        inv_s,
        en_cfg2,
        energy.EnergyInputs(
            now_ts=1300.0,
            now_local=datetime(2026, 12, 16, 23, 5),
            vacation_active=False,
            boiler_on=True,
            current_boiler_temp=50,
            grid_power_w=4000.0,
            pv_power_w=0.0,
            battery_soc=90.0,
        ),
    )
    check("inverted grid sign blocked at night when PV=0W", d_inv.mode, "normal")

    # 10h. Strict time window validation
    check("has_invalid_time_window rejects malformed second item", energy.has_invalid_time_window("07:00-08:00, 12:00-13:99"), True)
    check("has_invalid_time_window accepts valid schedule", energy.has_invalid_time_window("07:00-08:00, 12:00-13:00"), False)

    # 10i. Small-sample weekend outlier ignored & HDO morning shift moves 06:30 before 07:00 VT to 06:15
    we_slots = [0.0] * energy.DHW_SLOTS_PER_DAY
    we_slots[5 * 4] = 0.5            # 1-of-2 outlier at 05:00 -> ignored!
    we_slots[9 * 4 + 2] = 0.5        # 09:30 day 1
    we_slots[9 * 4 + 3] = 0.5        # 09:45 day 2 -> neighborhood 1.0 -> learned!
    we_prof = energy.DHWUsageProfile(weekend_slots=we_slots, weekend_days=2)
    check("weekend 1-of-2 outlier ignored, 2-day habit learned", energy.compute_night_dhw_window(we_prof, True), (23 * 60, 8 * 60 + 30, True))

    # 3-day weekend case: isolated 05:00 (0.3333) rejected, clustered 07:45/08:00 & 20:45/21:00 learned -> 21:30-07:00
    we3_slots = [0.0] * energy.DHW_SLOTS_PER_DAY
    we3_slots[5 * 4] = 0.3333        # isolated 1/3 outlier at 05:00 -> ignored!
    we3_slots[7 * 4 + 3] = 0.3333    # 07:45
    we3_slots[8 * 4] = 0.3333        # 08:00 -> neighborhood 0.6666 >= 0.5 -> learned!
    we3_slots[20 * 4 + 3] = 0.6667   # 20:45
    we3_slots[21 * 4] = 0.6667       # 21:00 -> ends 21:15 + 15m = 21:30
    we3_prof = energy.DHWUsageProfile(weekend_slots=we3_slots, weekend_days=3)
    check(
        "weekend 3-day isolated 05:00 outlier rejected, VT 06-07 shifts reheat to 07:00",
        energy.compute_night_dhw_window(we3_prof, True, vt_windows=energy.parse_time_windows("06:00-07:00")),
        (21 * 60 + 30, 7 * 60, True),
    )

    wk_slots = [0.0] * energy.DHW_SLOTS_PER_DAY
    wk_slots[7 * 4 + 2] = 1.0        # 07:30 weekday morning draw -> base reheat 06:30
    wk_prof = energy.DHWUsageProfile(weekday_slots=wk_slots, weekday_days=5)
    check(
        "HDO morning shift moves 06:30 before 07:00 VT to 06:15",
        energy.compute_night_dhw_window(wk_prof, False, vt_windows=energy.parse_time_windows("07:00-08:00")),
        (22 * 60, 6 * 60 + 15, True),
    )

    # 11. Smart learning & intelligence suite (v0.15.0)
    print("\nSmart learning & intelligence suite (v0.15.0):")

    # 11a. BoilerHeatProfile learns DHW heat rate (°C/min) and adapts morning preheat lead time
    dhw_rate_s = energy.EnergyState(enabled=True, baseline_boiler_temp=50)
    energy.record_live_boiler_heating(dhw_rate_s, 1000.0, True, 42.0, 2.0)
    rate_learned = energy.record_live_boiler_heating(dhw_rate_s, 2200.0, False, 50.0, 2.0)  # +8 C in 20 min = 0.4 C/min
    check(
        "BoilerHeatProfile learns 0.4 C/min",
        (rate_learned, dhw_rate_s.boiler_heat_profile.get_rate(2.0)),
        (True, 0.4),
    )
    # Deficit 4 C (46 -> 50) at 0.4 C/min = 10 min + 15 min buffer = 25 -> rounded up to 30 min!
    lead_short = energy.estimate_dhw_preheat_lead_min(
        dhw_rate_s.boiler_heat_profile, 46.0, 50.0, 2.0
    )
    check("estimate_dhw_preheat_lead_min shortens 60 -> 30 min", lead_short, 30)
    lead_full = energy.estimate_dhw_preheat_lead_min(
        dhw_rate_s.boiler_heat_profile, 50.0, 50.0, 2.0
    )
    check("estimate_dhw_preheat_lead_min returns 15 when already hot", lead_full, 15)

    # 11b. Dynamic midday COP selects warmest NT hours (skips VT 13-14, picks 14 & 15)
    hourly_t = [(10, 4.0), (11, 6.0), (12, 7.5), (13, 9.0), (14, 8.8), (15, 8.0), (16, 5.0)]
    vt_w = energy.parse_time_windows("06:00-07:00,09:00-10:00,13:00-14:00,16:00-17:00")
    warm_nt = energy.select_warmest_nt_hours(hourly_t, vt_w)
    check("select_warmest_nt_hours skips VT 13-14 and picks 14, 15", warm_nt, [14, 15])
    en_cfg_dyn = energy.EnergyConfig(
        defer_enabled=False,
        midday_boiler_enabled=True,
        midday_start_hour=11,
        midday_end_hour=14,
        midday_boiler_boost=2,
        hdo_vt_schedule="06:00-07:00,09:00-10:00,13:00-14:00,16:00-17:00",
    )
    d_dyn_mid = energy.evaluate_energy(
        energy.EnergyState(enabled=True, baseline_boiler_temp=50),
        en_cfg_dyn,
        energy.EnergyInputs(
            now_ts=1000.0,
            now_local=datetime(2026, 12, 23, 14, 10),
            vacation_active=False,
            boiler_on=True,
            current_boiler_temp=50,
            today_hourly_temps=hourly_t,
        ),
    )
    check(
        "evaluate_energy activates dynamic midday COP boost at 14:10",
        (d_dyn_mid.mode, d_dyn_mid.target_boiler_temp, d_dyn_mid.midday_dynamic_hours),
        ("midday_cop_boost", 52, [14, 15]),
    )

    # 11c. PVYieldProfile + smart deferral (low winter yield skip, early cloudy abort, PV ramp extension)
    pv_s = energy.EnergyState(enabled=True, baseline_boiler_temp=50)
    pv_s.pv_profile.peak_w_by_month["12"] = {"peak_w": 900.0, "days": 5}
    en_cfg_def = energy.EnergyConfig(
        defer_enabled=True,
        defer_start_hour=21,
        defer_fallback_hour=11,
        surplus_start_w=1700,
        eco_boiler_temp=40,
    )
    d_def_low = energy.evaluate_energy(
        pv_s,
        en_cfg_def,
        energy.EnergyInputs(
            now_ts=1000.0,
            now_local=datetime(2026, 12, 20, 21, 30),
            vacation_active=False,
            boiler_on=True,
            current_boiler_temp=50,
            sunny_day_expected=True,
        ),
    )
    check(
        "smart deferral skipped when monthly PV peak < 85% of threshold",
        (d_def_low.mode, d_def_low.defer_reason),
        ("normal", "pv_yield_low"),
    )
    # Morning early cloudy abort at 09:30 when PV < 200 W
    pv_ok_s = energy.EnergyState(enabled=True, baseline_boiler_temp=50)
    d_def_abort = energy.evaluate_energy(
        pv_ok_s,
        en_cfg_def,
        energy.EnergyInputs(
            now_ts=2000.0,
            now_local=datetime(2026, 12, 20, 9, 30),
            vacation_active=False,
            boiler_on=True,
            current_boiler_temp=40,
            pv_power_w=50.0,
            sunny_day_expected=False,
            morning_sunny_ratio=0.6,
        ),
    )
    check(
        "smart deferral aborts early at 09:30 when cloudy and PV < 200 W",
        (d_def_abort.mode, d_def_abort.defer_reason),
        ("normal", "morning_cloudy_abort"),
    )
    # Smart +1h extension at fallback hour 11:00 when PV >= 50% of start threshold
    d_def_ext = energy.evaluate_energy(
        pv_ok_s,
        en_cfg_def,
        energy.EnergyInputs(
            now_ts=3000.0,
            now_local=datetime(2026, 12, 20, 11, 15),
            vacation_active=False,
            boiler_on=True,
            current_boiler_temp=40,
            boiler_temperature=43.0,
            pv_power_w=1000.0,
            sunny_day_expected=True,
        ),
    )
    check(
        "smart deferral extends at fallback hour when PV ramping up",
        (d_def_ext.mode, d_def_ext.defer_reason),
        ("solar_deferral", "morning_pv_extend"),
    )
    # PVYieldProfile records daily peak rollover
    pv_roll_s = energy.EnergyState(enabled=True)
    energy.record_live_pv_sample(pv_roll_s, datetime(2026, 12, 20, 12, 0), 2100.0)
    energy.record_live_pv_sample(pv_roll_s, datetime(2026, 12, 21, 8, 0), 100.0)
    check("PVYieldProfile records monthly peak on rollover", pv_roll_s.pv_profile.peak_w_by_month.get("12"), {"peak_w": 2100.0, "days": 1})

    # 11d. Real defrost-load compensation vs. warmed-up 0-defrost damping
    rh_base = adaptive.compute_humidity_term(2.0, 92.0)
    rh_0_defrost = adaptive.compute_humidity_term(
        2.0, 92.0, defrost_count_3h=0, defrost_duty_3h=0.0, telemetry_available=True, local_warmed_up=True
    )
    rh_3_defrost = adaptive.compute_humidity_term(
        2.0, 92.0, defrost_count_3h=3, defrost_duty_3h=0.12, telemetry_available=True, local_warmed_up=True
    )
    check("0 defrosts after warmup damps humidity term", rh_0_defrost < rh_base, True)
    check("3 defrosts in 3h boosts humidity term", rh_3_defrost > rh_base, True)
    ad_def_s = adaptive.AdaptiveState(enabled=True, baseline_curve=dict(base_curve))
    adaptive.record_defrost_sample(ad_def_s, 1000.0, True)
    rec_def = adaptive.record_defrost_sample(ad_def_s, 1480.0, False)  # 8 min defrost
    check("record_defrost_sample + get_defrost_stats", (rec_def, adaptive.get_defrost_stats(ad_def_s, 2000.0)[0]), (True, 1))

    # 11e. HouseCoolingProfile & adaptive pre-VT boost
    cool_s = energy.EnergyState(enabled=True)
    # Mild weather (+6 C): slow cooling 0.08 C/h -> skips pre-VT boost!
    for idx in range(2):
        energy.record_live_cooling_sample(cool_s, 1000.0 + idx * 10000.0, False, 21.5, 6.0)
        energy.record_live_cooling_sample(cool_s, 4600.0 + idx * 10000.0, True, 21.42, 6.0)
    boost_mild, rate_mild = energy.compute_adaptive_pre_vt_boost(1.0, cool_s.cooling_profile, 6.0, 0.5)
    check("mild cooling skips pre-VT boost", (boost_mild, rate_mild is not None and rate_mild < 0.1), (0.0, True))
    # Cold weather (-9 C): fast cooling 0.75 C/h -> scales pre-VT boost up to 1.5 C!
    for idx in range(2):
        energy.record_live_cooling_sample(cool_s, 30000.0 + idx * 10000.0, False, 21.5, -9.0)
        energy.record_live_cooling_sample(cool_s, 33600.0 + idx * 10000.0, True, 20.75, -9.0)
    boost_cold, rate_cold = energy.compute_adaptive_pre_vt_boost(1.0, cool_s.cooling_profile, -9.0, 0.5)
    check("cold fast cooling scales pre-VT boost to 1.5", (boost_cold, rate_cold is not None and rate_cold >= 0.7), (1.5, True))

    # 11f. Dynamic VT battery bypass SoC
    check("sunny morning bypass lowers 60 -> 45%", energy.compute_effective_vt_bypass_soc(60, 9, True), 45)
    check("cloudy evening bypass raises 60 -> 70%", energy.compute_effective_vt_bypass_soc(60, 16, False), 70)
    check("bypass 0 stays disabled", energy.compute_effective_vt_bypass_soc(0, 9, True), 0)

    # 11g. CompressorHealth short-cycling detection & adaptive damper
    ch = adaptive.CompressorHealth()
    for i in range(3):
        t0 = 1000.0 + i * 900.0
        adaptive.record_compressor_sample(ch, t0, 50, 6.5)
        adaptive.record_compressor_sample(ch, t0 + 480.0, 0, None)  # 8-min cycle
    ch_sum = adaptive.compute_compressor_health_summary(ch, 3500.0)
    check(
        "CompressorHealth detects short-cycling & running ΔT",
        (ch_sum["starts_24h"], ch_sum["starts_last_1h"], ch_sum["short_cycling_detected"], ch_sum["avg_running_delta_t"]),
        (3, 3, True, 6.5),
    )
    ad_sc_s = adaptive.AdaptiveState(
        enabled=True,
        baseline_curve=dict(base_curve),
        learned_buckets={"+6_humid": adaptive.BucketLearning(offset=3.0, samples=20)},
    )
    d_sc = adaptive.evaluate_adaptive(
        ad_sc_s,
        ad_cfg,
        adaptive.AdaptiveInputs(
            now_ts=5000.0,
            heating_on=True,
            vacation_active=False,
            boiler_heating_now=False,
            short_cycling=True,
            room_temp=21.6,
            target_room_temp=21.5,
            outdoor_temp=6.0,
            outdoor_humidity=85.0,
            current_curve=base_curve,
            current_heating_mode=1,
            current_equit_curve=6,
        ),
    )
    check("short-cycling damps positive offset when room satisfied", (d_sc.short_cycling_damped, d_sc.total_offset < 3.0), (True, True))

    # 11h. Auto-calibration curve recommendation (real user bucket profile)
    real_base = {"P20": 15, "P10": 28, "P0": 38, "M10": 45, "M20": 50}
    real_buckets = {
        "-3_humid": adaptive.BucketLearning(offset=-0.003, samples=12),
        "+0_humid": adaptive.BucketLearning(offset=0.816, samples=60),
        "+3_humid": adaptive.BucketLearning(offset=1.511, samples=27),
        "+6_humid": adaptive.BucketLearning(offset=3.381, samples=22),
    }
    rec_curve = adaptive.recommend_calibrated_curve(real_base, real_buckets)
    check(
        "recommend_calibrated_curve raises warm end & keeps M20 untouched",
        (
            rec_curve is not None,
            rec_curve is not None and rec_curve["P10"] > real_base["P10"],
            rec_curve is not None and rec_curve["P0"] >= real_base["P0"],
            rec_curve is not None and rec_curve["M20"] == real_base["M20"],
            rec_curve is not None and rec_curve["P20"] <= rec_curve["P10"] <= rec_curve["P0"] <= rec_curve["M10"] <= rec_curve["M20"],
        ),
        (True, True, True, True, True),
    )

    # 11i. Persistence round-trip & legacy dict backwards-compatibility
    ad_sc_s.defrost_events = [(1500.0, 480.0)]
    ad_sc_s.compressor_health = ch
    ad_rt = adaptive.AdaptiveState.from_dict(ad_sc_s.to_dict())
    check(
        "AdaptiveState v0.15.0 round-trip preserves defrost & compressor health",
        (len(ad_rt.defrost_events), len(ad_rt.compressor_health.cycles), ad_rt.compressor_health.running_delta_t_ema),
        (1, 3, 6.5),
    )
    en_rt = energy.EnergyState.from_dict({**dhw_rate_s.to_dict(), "pv_profile": pv_roll_s.pv_profile.to_dict(), "cooling_profile": cool_s.cooling_profile.to_dict()})
    check(
        "EnergyState v0.15.0 round-trip preserves heat/PV/cooling profiles",
        (en_rt.boiler_heat_profile.get_rate(2.0), en_rt.pv_profile.peak_w_by_month.get("12"), en_rt.cooling_profile.get_rate(6.0) is not None),
        (0.4, {"peak_w": 2100.0, "days": 1}, True),
    )
    legacy_ad = adaptive.AdaptiveState.from_dict({"enabled": True, "baseline_curve": real_base})
    legacy_en = energy.EnergyState.from_dict({"enabled": True, "baseline_boiler_temp": 50})
    check("legacy dicts load cleanly", (legacy_ad.defrost_events, legacy_en.boiler_heat_profile.buckets, legacy_en.pv_profile.peak_w_by_month, legacy_en.cooling_profile.buckets), ([], {}, {}, {}))

    # 12. v0.16.0 features (multi-room, anomalies, Solcast kWh, Anti-Legionella, seasonal)
    print("\nv0.16.0 features (multi-room, anomalies, Solcast kWh, Anti-Legionella, seasonal):")

    # 12a. Multi-room temperature aggregation
    rooms = {"sensor.living": 21.6, "sensor.bedroom": 20.4, "sensor.kitchen": 24.5, "sensor.kids": 21.0}
    check("multi-room average", adaptive.aggregate_room_temperatures(rooms, "average"), 21.88)
    check("multi-room min", adaptive.aggregate_room_temperatures(rooms, "min"), 20.4)
    check("multi-room max", adaptive.aggregate_room_temperatures(rooms, "max"), 24.5)
    check("multi-room median ignores kitchen spike", adaptive.aggregate_room_temperatures(rooms, "median"), 21.3)
    check("multi-room empty -> None", adaptive.aggregate_room_temperatures({}, "average"), None)

    # 12b. Anomaly evaluation (stale, short-cycle, low delta_t, room drop)
    an_bad = adaptive.evaluate_anomalies(
        now_ts=2000.0,
        last_data_ts=1200.0,  # 800s > 600s
        is_local_mode=True,
        short_cycling=True,
        compressor_hz=50,
        compressor_running_min=15.0,
        defrost_active=False,
        delta_t=1.0,
        heating_on=True,
        vacation_active=False,
        room_temp=19.2,
        target_room_temp=21.5,
    )
    check("anomalies detect all 4 conditions", sorted(an_bad["anomalies"]), ["data_stale", "low_delta_t", "room_temp_drop", "short_cycling"])
    an_defrost = adaptive.evaluate_anomalies(
        now_ts=2000.0,
        last_data_ts=1980.0,
        is_local_mode=True,
        short_cycling=False,
        compressor_hz=80,
        compressor_running_min=12.0,
        defrost_active=True,
        delta_t=0.8,
        heating_on=True,
        vacation_active=True,
        room_temp=16.0,
        target_room_temp=21.5,
    )
    check("anomalies suppress low_delta_t in defrost & room_drop in vacation", an_defrost["active"], False)

    # 12c. Solcast / Forecast.Solar kWh deferral + battery recharge deduction + dynamic bypass
    en_cfg_fc = energy.EnergyConfig(
        defer_enabled=True,
        defer_start_hour=21,
        defer_fallback_hour=11,
        min_battery_soc=60,
        battery_capacity_kwh=10.0,
        pv_forecast_min_kwh=8.0,
        vt_battery_bypass_soc=60,
        eco_boiler_temp=40,
    )
    # Tomorrow 12 kWh, battery 20% -> needs 4 kWh to reach 60% -> net 8.0 kWh >= 8.0 -> defer!
    d_fc_ok = energy.evaluate_energy(
        energy.EnergyState(enabled=True, baseline_boiler_temp=50),
        en_cfg_fc,
        energy.EnergyInputs(
            now_ts=1000.0,
            now_local=datetime(2026, 12, 23, 21, 30),
            vacation_active=False,
            boiler_on=True,
            current_boiler_temp=50,
            battery_soc=20.0,
            pv_forecast_tomorrow_kwh=12.0,
            sunny_day_expected=False,  # kWh forecast overrides weather icon!
        ),
    )
    check("Solcast kWh defers boiler with battery deduction", (d_fc_ok.mode, d_fc_ok.defer_reason, d_fc_ok.pv_forecast_net_kwh), ("solar_deferral", "pv_forecast_kwh", 8.0))
    # Tomorrow 10 kWh, battery 20% -> needs 4 kWh -> net 6.0 kWh < 8.0 -> skip deferral!
    d_fc_low = energy.evaluate_energy(
        energy.EnergyState(enabled=True, baseline_boiler_temp=50),
        en_cfg_fc,
        energy.EnergyInputs(
            now_ts=1000.0,
            now_local=datetime(2026, 12, 23, 21, 30),
            vacation_active=False,
            boiler_on=True,
            current_boiler_temp=50,
            battery_soc=20.0,
            pv_forecast_tomorrow_kwh=10.0,
            sunny_day_expected=True,
        ),
    )
    check("Solcast kWh skips deferral when net < threshold", (d_fc_low.mode, d_fc_low.defer_reason, d_fc_low.effective_vt_bypass_soc), ("normal", "pv_forecast_kwh" if False else "pv_forecast_low", 60))

    # 12d. Smart Anti-Legionella cycle (triggers midday NT, clears after 10 min at >=59 C)
    en_cfg_leg = energy.EnergyConfig(
        defer_enabled=False,
        midday_boiler_enabled=True,
        midday_start_hour=12,
        midday_end_hour=15,
        legionella_enabled=True,
        legionella_interval_days=14,
        legionella_temp=60,
    )
    leg_s = energy.EnergyState(enabled=True, baseline_boiler_temp=50, last_legionella_ts=1000.0)
    d_leg_on = energy.evaluate_energy(
        leg_s,
        en_cfg_leg,
        energy.EnergyInputs(
            now_ts=1000.0 + 15 * 86400.0,
            now_local=datetime(2026, 12, 23, 13, 0),
            vacation_active=False,
            boiler_on=True,
            current_boiler_temp=50,
            boiler_temperature=48.0,
        ),
    )
    check("Anti-Legionella triggers 60 C during midday NT", (d_leg_on.mode, d_leg_on.target_boiler_temp, d_leg_on.legionella_active), ("legionella", 60, True))
    energy.evaluate_energy(
        leg_s,
        en_cfg_leg,
        energy.EnergyInputs(
            now_ts=1000.0 + 15 * 86400.0 + 60.0,
            now_local=datetime(2026, 12, 23, 13, 1),
            vacation_active=False,
            boiler_on=True,
            current_boiler_temp=60,
            boiler_temperature=59.2,
        ),
    )
    d_leg_done = energy.evaluate_energy(
        leg_s,
        en_cfg_leg,
        energy.EnergyInputs(
            now_ts=1000.0 + 15 * 86400.0 + 700.0,
            now_local=datetime(2026, 12, 23, 13, 12),
            vacation_active=False,
            boiler_on=True,
            current_boiler_temp=60,
            boiler_temperature=59.3,
        ),
    )
    check("Anti-Legionella clears after 10 min at >=59 C", (d_leg_done.legionella_active, d_leg_done.legionella_due), (False, False))

    # 12e. Automatic Summer / Winter seasonal switch (24h rolling avg)
    en_cfg_sea = energy.EnergyConfig(
        defer_enabled=False,
        hdo_vt_schedule="07:00-08:00",
        seasonal_enabled=True,
        summer_off_temp=16.0,
        winter_on_temp=14.0,
    )
    sea_s = energy.EnergyState(enabled=True, baseline_boiler_temp=50)
    for i in range(25):
        energy.record_outdoor_temp_for_season(sea_s, 10000.0 + i * 1800.0, 17.5)
    t_sea = 10000.0 + 25 * 1800.0
    d_sum = energy.evaluate_energy(
        sea_s,
        en_cfg_sea,
        energy.EnergyInputs(
            now_ts=t_sea,
            now_local=datetime(2026, 5, 15, 10, 0),
            vacation_active=False,
            boiler_on=True,
            heating_on=True,
            current_boiler_temp=50,
        ),
    )
    check("summer standby turns heating OFF at 17.5 C 24h avg", (d_sum.mode, d_sum.summer_standby_active, d_sum.target_heating_on, d_sum.should_write_heating_on), ("summer_standby", True, False, True))
    # Even when VT ends with paused_heating_by_energy=True, summer standby keeps heating OFF!
    sea_s.paused_heating_by_energy = True
    d_sum_hold = energy.evaluate_energy(
        sea_s,
        en_cfg_sea,
        energy.EnergyInputs(
            now_ts=t_sea + 60.0,
            now_local=datetime(2026, 5, 15, 10, 1),
            vacation_active=False,
            boiler_on=True,
            heating_on=False,
            current_boiler_temp=50,
        ),
    )
    check("summer standby keeps heating OFF after VT", (d_sum_hold.target_heating_on, d_sum_hold.should_write_heating_on), (False, False))
    # Drop 24h avg to 12.5 C <= 14.0 -> switches back to winter & turns heating ON!
    sea_s.seasonal.samples = [(t_sea + 2000.0 + i * 1800.0, 12.5) for i in range(25)]
    d_win = energy.evaluate_energy(
        sea_s,
        en_cfg_sea,
        energy.EnergyInputs(
            now_ts=t_sea + 2000.0 + 25 * 1800.0,
            now_local=datetime(2026, 10, 1, 10, 0),
            vacation_active=False,
            boiler_on=True,
            heating_on=False,
            current_boiler_temp=50,
        ),
    )
    check("autumn switch turns heating back ON at 12.5 C 24h avg", (d_win.summer_standby_active, d_win.target_heating_on, d_win.should_write_heating_on), (False, True, True))

    # 12f. Persistence round-trip for legionella & seasonal tracker
    leg_s.seasonal.samples = [(1000.0, 17.0), (2800.0, 17.5)]
    leg_s.seasonal.summer_standby_active = True
    en16_rt = energy.EnergyState.from_dict(leg_s.to_dict())
    check(
        "EnergyState v0.16.0 round-trip preserves legionella & seasonal",
        (en16_rt.last_legionella_ts is not None, en16_rt.seasonal.summer_standby_active, len(en16_rt.seasonal.samples)),
        (True, True, 2),
    )

    # 13. v0.16.1 bugfixes (defrost false positives, Anti-Legionella safety, Czech anomaly details)
    print("\nv0.16.1 bugfixes:")

    # 13a. record_defrost_sample rejects 60s startup spike, accepts 240s; from_dict purges legacy 60s
    ad_def_fix = adaptive.AdaptiveState(enabled=True, baseline_curve=dict(base_curve))
    adaptive.record_defrost_sample(ad_def_fix, 1000.0, True)
    spike_rec = adaptive.record_defrost_sample(ad_def_fix, 1060.0, False)  # 60s < 150s
    adaptive.record_defrost_sample(ad_def_fix, 2000.0, True)
    real_rec = adaptive.record_defrost_sample(ad_def_fix, 2240.0, False)  # 240s >= 150s
    check("record_defrost_sample rejects 60s and accepts 240s", (spike_rec, real_rec, len(ad_def_fix.defrost_events)), (False, True, 1))
    purged_ad = adaptive.AdaptiveState.from_dict({
        "enabled": True,
        "defrost_events": [[1000.0, 60.2], [2000.0, 240.0], [3000.0, 61.0]],
    })
    check("AdaptiveState.from_dict purges legacy 60s defrost spikes", len(purged_ad.defrost_events), 1)

    # 13b. Anti-Legionella aborts immediately on short_cycling (bypasses 10-min rate limit) & enters 24h cooldown
    t_leg0 = 1000.0 + 15 * 86400.0
    leg_sc_s = energy.EnergyState(
        enabled=True,
        baseline_boiler_temp=50,
        last_legionella_ts=1000.0,
        last_boiler_write_ts=t_leg0,
    )
    d_leg_start = energy.evaluate_energy(
        leg_sc_s,
        en_cfg_leg,
        energy.EnergyInputs(
            now_ts=t_leg0,
            now_local=datetime(2026, 12, 24, 12, 1),
            vacation_active=False,
            boiler_on=True,
            current_boiler_temp=50,
            boiler_temperature=50.0,
        ),
    )
    check("Anti-Legionella starts normally", (d_leg_start.mode, d_leg_start.legionella_active), ("legionella", True))
    d_leg_sc_abort = energy.evaluate_energy(
        leg_sc_s,
        en_cfg_leg,
        energy.EnergyInputs(
            now_ts=t_leg0 + 120.0,  # within 10-min rate limit
            now_local=datetime(2026, 12, 24, 12, 3),
            vacation_active=False,
            boiler_on=True,
            current_boiler_temp=60,
            boiler_temperature=52.9,
            short_cycling=True,
        ),
    )
    check(
        "Anti-Legionella aborts immediately on short_cycling",
        (
            d_leg_sc_abort.legionella_active,
            d_leg_sc_abort.legionella_abort_reason,
            d_leg_sc_abort.target_boiler_temp,
            d_leg_sc_abort.should_write_boiler,
        ),
        (False, "short_cycling", 52, True),
    )
    # Cooldown prevents immediate restart within 24 h
    d_leg_cd = energy.evaluate_energy(
        leg_sc_s,
        en_cfg_leg,
        energy.EnergyInputs(
            now_ts=t_leg0 + 3600.0,
            now_local=datetime(2026, 12, 24, 13, 1),
            vacation_active=False,
            boiler_on=True,
            current_boiler_temp=50,
            boiler_temperature=50.0,
            short_cycling=False,
        ),
    )
    check("Anti-Legionella respects 24h cooldown after abort", d_leg_cd.legionella_active, False)

    # 13c. Anti-Legionella aborts on temp_stalled (25 min stuck at 52.9 C)
    leg_stall_s = energy.EnergyState(enabled=True, baseline_boiler_temp=50, last_legionella_ts=1000.0)
    energy.evaluate_energy(
        leg_stall_s,
        en_cfg_leg,
        energy.EnergyInputs(
            now_ts=t_leg0,
            now_local=datetime(2026, 12, 24, 12, 1),
            vacation_active=False,
            boiler_on=True,
            current_boiler_temp=50,
            boiler_temperature=52.9,
        ),
    )
    d_leg_stall = energy.evaluate_energy(
        leg_stall_s,
        en_cfg_leg,
        energy.EnergyInputs(
            now_ts=t_leg0 + 1600.0,
            now_local=datetime(2026, 12, 24, 12, 28),
            vacation_active=False,
            boiler_on=True,
            current_boiler_temp=60,
            boiler_temperature=53.1,  # +0.2 C < 0.5 C required rise
        ),
    )
    check(
        "Anti-Legionella aborts on temp_stalled",
        (d_leg_stall.legionella_active, d_leg_stall.legionella_abort_reason),
        (False, "temp_stalled"),
    )

    # 13d. Anti-Legionella aborts on 90-min hard timeout
    leg_to_s = energy.EnergyState(enabled=True, baseline_boiler_temp=50, last_legionella_ts=1000.0)
    energy.evaluate_energy(
        leg_to_s,
        en_cfg_leg,
        energy.EnergyInputs(
            now_ts=t_leg0,
            now_local=datetime(2026, 12, 24, 12, 1),
            vacation_active=False,
            boiler_on=True,
            current_boiler_temp=50,
            boiler_temperature=42.0,
        ),
    )
    d_leg_to = energy.evaluate_energy(
        leg_to_s,
        en_cfg_leg,
        energy.EnergyInputs(
            now_ts=t_leg0 + 5400.0,
            now_local=datetime(2026, 12, 24, 13, 31),
            vacation_active=False,
            boiler_on=True,
            current_boiler_temp=60,
            boiler_temperature=48.0,
        ),
    )
    check(
        "Anti-Legionella aborts on 90-min timeout",
        (d_leg_to.legionella_active, d_leg_to.legionella_abort_reason),
        (False, "timeout"),
    )

    # 13e. EnergyState round-trip preserves legionella_started_ts, cooldown & abort_reason
    leg_sc_s.legionella_started_ts = t_leg0
    leg_rt2 = energy.EnergyState.from_dict(leg_sc_s.to_dict())
    check(
        "EnergyState v0.16.1 round-trip preserves legionella abort metadata",
        (leg_rt2.legionella_started_ts, leg_rt2.legionella_cooldown_until_ts is not None, leg_rt2.legionella_abort_reason),
        (t_leg0, True, "short_cycling"),
    )

    # 13f. Anomaly details & Czech notification formatting
    an_sc = adaptive.evaluate_anomalies(
        now_ts=2000.0,
        last_data_ts=1990.0,
        is_local_mode=True,
        short_cycling=True,
        compressor_hz=0,
        compressor_running_min=None,
        defrost_active=False,
        delta_t=None,
        heating_on=True,
        vacation_active=False,
        room_temp=21.5,
        target_room_temp=21.5,
        starts_last_1h=3,
        starts_24h=23,
        avg_cycle_minutes=13.4,
    )
    check(
        "evaluate_anomalies populates short_cycling details",
        an_sc["details"],
        {"starts_last_1h": 3, "starts_24h": 23, "avg_cycle_minutes": 13.4},
    )
    msg_cz = adaptive.format_anomaly_message(an_sc["anomalies"], an_sc["details"])
    check(
        "format_anomaly_message produces clean Czech text",
        ("Časté cyklování kompresoru" in msg_cz and "3 starty za 1 h" in msg_cz and "13.4 min" in msg_cz and "{}" not in msg_cz and "short_cycling" not in msg_cz),
        True,
    )

    # 13g. v0.16.2 short-cycling threshold tuning for mild-weather buffer tank operation
    ch_3x12 = adaptive.CompressorHealth(cycles=[(1000.0 + i * 900.0, 720.0) for i in range(3)])
    check("3 x 12-min cycles in 1h not short-cycling", adaptive.compute_compressor_health_summary(ch_3x12, 3500.0)["short_cycling_detected"], False)
    ch_45x118 = adaptive.CompressorHealth(cycles=[(1000.0 + i * 1800.0, 708.0) for i in range(45)])
    check("45 x 11.8-min cycles in 24h not short-cycling", adaptive.compute_compressor_health_summary(ch_45x118, 82000.0)["short_cycling_detected"], False)
    ch_3x3 = adaptive.CompressorHealth(cycles=[(1000.0 + i * 600.0, 180.0) for i in range(3)])
    check("3 x 3-min short cycles in 1h triggers short-cycling", adaptive.compute_compressor_health_summary(ch_3x3, 3000.0)["short_cycling_detected"], True)
    ch_4x12 = adaptive.CompressorHealth(cycles=[(1000.0 + i * 800.0, 720.0) for i in range(4)])
    check("4 x 12-min cycles in 1h triggers short-cycling", adaptive.compute_compressor_health_summary(ch_4x12, 3600.0)["short_cycling_detected"], True)
    ch_48x9 = adaptive.CompressorHealth(cycles=[(1000.0 + i * 1700.0, 540.0) for i in range(48)])
    check("48 x 9-min cycles in 24h triggers short-cycling", adaptive.compute_compressor_health_summary(ch_48x9, 82000.0)["short_cycling_detected"], True)

    print()
    if failures:
        sys.exit(f"{failures} check(s) FAILED")
    print("all checks passed")


if __name__ == "__main__":
    main()
