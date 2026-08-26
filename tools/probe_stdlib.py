#!/usr/bin/env python3
"""Zero-dependency probe for tngsmart.cz -- uses only the Python stdlib.

    TNG_USER=... TNG_PASS=... python3 tools/probe_stdlib.py

No venv, no pip.  Logs in via the ASP.NET Web Forms postback, reads the live
snapshot and one hour of time series, and prints them.  Pages are saved under
tools/captures/ for further digging.
"""

from __future__ import annotations

import http.cookiejar
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE = "https://tngsmart.cz"
LOGIN_PATH = "/Pages/Login"
CROSSROAD = "/Pages/Account/CrossRoad"
UA = "Mozilla/5.0 (probe)"

CAPTURE = Path(__file__).resolve().parent / "captures"

HIDDEN_RE = re.compile(
    r'<input[^>]*type="hidden"[^>]*name="([^"]+)"[^>]*value="([^"]*)"', re.I
)
# name= and value= can appear in either order:
HIDDEN_RE2 = re.compile(
    r'<input[^>]*name="([^"]+)"[^>]*value="([^"]*)"[^>]*type="hidden"', re.I
)
SNAPSHOT_RE = re.compile(r"var\s+HpAndThermostatData\s*=\s*(\[.*?\]);", re.DOTALL)
ASP_DATE_RE = re.compile(r"/Date\((\d+)")
SERIES_KEYS = {"t": "venkovní", "tw": "výstup.voda", "tb": "bojler", "tt": "místnost"}

FIELD_USER = "ctl00$MainContent$UserName"
FIELD_PASS = "ctl00$MainContent$Password"
FIELD_SUBMIT = "ctl00$MainContent$ctl01"


def build_opener() -> urllib.request.OpenerDirector:
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    opener.addheaders = [("User-Agent", UA)]
    return opener


def get(opener, path: str, save: bool = True) -> str:
    url = path if path.startswith("http") else BASE + path
    with opener.open(url, timeout=30) as resp:
        html = resp.read().decode("utf-8", "replace")
    if save:
        CAPTURE.mkdir(exist_ok=True)
        name = url.split("://", 1)[-1].replace("/", "_")[:120] + ".html"
        (CAPTURE / name).write_text(html, encoding="utf-8")
    return html


def get_json(opener, path: str):
    url = BASE + path
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": UA,
            "X-Requested-With": "XMLHttpRequest",
            "Accept": "application/json, */*; q=0.01",
        },
    )
    with opener.open(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def hidden_fields(html: str) -> dict[str, str]:
    fields = dict(HIDDEN_RE.findall(html))
    fields.update(dict(HIDDEN_RE2.findall(html)))
    return fields


def login(opener, user: str, password: str) -> None:
    html = get(opener, LOGIN_PATH)
    fields = hidden_fields(html)
    fields[FIELD_USER] = user
    fields[FIELD_PASS] = password
    fields[FIELD_SUBMIT] = "Log In"
    fields.setdefault("__EVENTTARGET", "")
    fields.setdefault("__EVENTARGUMENT", "")
    data = urllib.parse.urlencode(fields).encode()
    req = urllib.request.Request(
        BASE + LOGIN_PATH,
        data=data,
        headers={"User-Agent": UA, "Content-Type": "application/x-www-form-urlencoded",
                 "Referer": BASE + LOGIN_PATH},
    )
    with opener.open(req, timeout=30) as resp:
        result = resp.read().decode("utf-8", "replace")
    if f'name="{FIELD_PASS}"' in result:
        sys.exit("přihlášení odmítnuto (špatné jméno/heslo?)")


def main() -> None:
    user = os.environ.get("TNG_USER")
    password = os.environ.get("TNG_PASS")
    if not user or not password:
        sys.exit("nastav TNG_USER a TNG_PASS")

    opener = build_opener()
    print("přihlašuji...")
    login(opener, user, password)
    print("  ok\n")

    html = get(opener, CROSSROAD)
    match = SNAPSHOT_RE.search(html)
    if not match:
        sys.exit("HpAndThermostatData na stránce nenalezeno")
    pumps = json.loads(match.group(1))
    print(f"nalezeno {len(pumps)} čerpadel:\n")

    for hp in pumps:
        h = hp["HeatPumpHash"]
        last = ASP_DATE_RE.search(hp.get("LastReceivedData", "") or "")
        last_iso = (
            datetime.fromtimestamp(int(last.group(1)) / 1000, tz=timezone.utc).isoformat()
            if last else "?"
        )
        print(f"  {hp.get('HeatPumpDescription')}  (hash {h[:12]}...)")
        print(f"    venkovní   : {hp.get('AirTemperature')} °C")
        print(f"    místnost   : {hp.get('RoomTemperature')} °C")
        print(f"    topná voda : {hp.get('CurrentHeatingWaterTemp')} °C")
        print(f"    bojler     : {hp.get('CurrentBoilerTemp')} °C (on={hp.get('BoilerOn')})")
        print(f"    akumulace  : {hp.get('CurrentAccumulationTemp')} °C")
        print(f"    topí       : {hp.get('HeatingOn')}   ekviterm: {hp.get('ModeEquit')}")
        print(f"    poslední   : {last_iso}\n")

        try:
            offset = get_json(opener, f"/api/HeatPumpTimeZoneOffset/{h}")
            offset_min = int(offset if not isinstance(offset, dict)
                             else offset.get("offset", 0))
        except (urllib.error.URLError, ValueError):
            offset_min = 0
        now = datetime.now(tz=timezone.utc)
        off_ms = offset_min * 60_000
        start = int((now - timedelta(hours=1)).timestamp() * 1000) - off_ms
        end = int(now.timestamp() * 1000) - off_ms
        series = get_json(opener, f"/api/HeatPumpData/{h}-{start}-{end}-0")
        for group, samples in series.items():
            if not samples:
                continue
            latest = samples[-1]
            decoded = {SERIES_KEYS.get(k, k): (v / 10 if isinstance(v, (int, float)) else v)
                       for k, v in latest.items() if k != "time"}
            print(f"    řada[{group}] {len(samples)} vzorků, poslední {latest.get('time')}: {decoded}")
        print()

    print(f"stránky uloženy v {CAPTURE}")


if __name__ == "__main__":
    main()
