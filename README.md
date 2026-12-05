# TnG-Air — Home Assistant integrace

Neoficiální integrace tepelných čerpadel **TnG-Air** (např. HE 1000si) přes cloudový
portál [tngsmart.cz](https://tngsmart.cz). Vzniklo reverse-engineeringem provozu portálu.

> Interoperabilita s vlastním zařízením je v EU legální (směrnice 2009/24/ES, čl. 6).
> Nepublikuj přihlašovací údaje ani session cookies.

## Stav

| Funkce | Stav |
|---|---|
| Přihlášení (ASP.NET Web Forms) | ✅ |
| Čtení živých hodnot (teploty, stavy) | ✅ |
| Časové řady z `/api/HeatPumpData` | ✅ (klient hotov, entita zatím ne) |
| **Ovládání cílové teploty** (climate entita) | ✅ |
| **Ovládání topení/bojleru/bazénu + teploty** | ✅ |
| **Ekvitermní režim a uživatelská křivka** | ✅ |
| **Režim Dovolená + vlastní Lovelace karta** | ✅ |
| **Lokální push (`local_offline`) + Hybrid Proxy (`hybrid`)** | ✅ |

## Entity (na každé čerpadlo)

**Climate:** termostat domu — nastavení cílové teploty (krok 0,5 °C, respektuje denní/noční rozvrh), zapnutí/vypnutí topení (`HEAT` / `OFF`) a předvolby (`Standard`, `Dovolená`, `Boost`, `Rozvrh`).
**Sensor:** venkovní teplota, teplota v místnosti, teplota topné vody, teplota bojleru, teplota akumulace, vypočtená cílová teplota topné vody podle ekvitermní křivky, čas posledních dat (diagnostika) — a v lokálním/hybridním režimu navíc 4 provozní teploty (`op_temp_1..4`), **frekvence kompresoru** a **doba běhu čerpadla (uptime)**.
**Binary sensor:** topení, ohřev bojleru, ekvitermní režim, „Čeká na potvrzení" (diagnostika) a v lokálním/hybridním režimu **Kompresor běží**.
**Select:** režim vytápění (`Konstantní teplota` / `Ekviterm`), ekvitermní křivka (`Křivka 1`–`5` / `Vlastní`).
**Switch:** vytápění domu, ohřev bojleru, ohřev bazénu, boost vytápění, boost bojleru, nouzový režim, denní/noční rozvrh, režim Dovolená, vypnutí bojleru při dovolené.
**Number:** teplota topné vody (konstantní režim), teplota bojleru, teplota bazénu, noční teplota, teplota pro dovolenou a 5 bodů uživatelské ekvitermní křivky (`+20`, `+10`, `0`, `-10`, `-20 °C`).

## Vlastní Lovelace karta (UI)

Integrace automaticky registruje vlastní kartu `custom:tngair-heatpump-card` (bez nutnosti ruční instalace do HACS frontendu). Po přidání na dashboard (v editoru karet pod **TnG-Air Tepelné čerpadlo**, případně přes YAML `type: custom:tngair-heatpump-card`) získáš:
- Živé SVG schéma toku tepla (venkovní jednotka, 3cestný ventil, akumulace, dům a bojler)
- Ovládání termostatu, režimu **Dovolená** (uloží původní teploty i stav bojleru a po vypnutí je obnoví), boostů a ohřevu bojleru
- **Interaktivní editor ekvitermní křivky** s tažením bodů a hromadným uložením v jednom požadavku
- 24h graf průběhu teplot s přepínáním jednotlivých křivek

## Služby

- `tngair.set_equitherm_curve` — nastaví všechny body ekvitermní křivky (`p20`, `p10`, `p0`, `m10`, `m20`), volitelně i `heating_mode` a `equit_curve`, v jediném read-modify-write požadavku.
- `tngair.update_settings` — hromadně změní více parametrů čerpadla najednou bez rizika `TngAirPendingError` mezi jednotlivými změnami.

## Instalace a režimy připojení

Přes HACS jako custom repository, nebo zkopíruj `custom_components/tngair/` do
konfigurace HA. Pak *Nastavení → Zařízení a služby → Přidat integraci → TnG-Air*
a vyber jeden ze tří režimů (lze kdykoliv přepnout v *Konfigurovat*):

1. **`cloud`** — stávající režim přes webový portál `tngsmart.cz` (vyžaduje jméno a heslo).
2. **`hybrid` (Local-First Proxy)** — čtení i ovládání z HA běží okamžitě lokálně přes 130B binární protokol; když z HA nečeká žádný lokální příkaz, pasivně přepošle rámec na explicitní `cloud_ip` (`81.2.194.227`, s hlavičkou `Host: tngsmart.cz`, bez DNS překladu). Při výpadku internetu plynule funguje dál lokálně.
3. **`local_offline`** — 100 % lokální provoz bez přístupu k internetu a bez zadávání hesla k `tngsmart.cz`.

### Nasazení lokálního / hybridního režimu (Docker + Pi-hole)

1. **Síť Home Assistantu (port `80`):**
   - Čerpadlo se připojuje na `http://tngsmart.cz:80` (čisté HTTP/1.0).
   - Pokud HA běží v Dockeru s `network_mode: host`, nastav `local_port: 80` (výchozí).
   - Pokud používáš bridge síť s mapováním portů (např. `-p 80:8088`), nastav v integraci `local_port: 8088`, aby hostitelský port `80` směřoval na kontejner.
2. **Pi-hole Local DNS:**
   - V Pi-hole přidej Local DNS záznam `tngsmart.cz` → `<IP adresa HA serveru>` a restartuj DNS resolver (`pihole restartdns`).
   - *Volitelně (jen pro MAC čerpadla, aby ostatní počítače v síti chodily na web `tngsmart.cz` napřímo):* v `/etc/dnsmasq.d/99-tngair.conf` můžeš nastavit `dhcp-mac=set:heatpump,fc:0f:e7:e3:2a:21` a tagovat odpověď, případně nechat globální záznam v Pi-hole a v integraci zapnout **`enable_https_relay: true`** (přepošle port `443` na `<cloud_ip>:443`, takže `https://tngsmart.cz` v prohlížeči dál funguje).

## Vývoj / průzkum

Bez instalace čehokoli — jen `python3` ze systému:

```bash
python3 tools/test_offline.py                              # offline test parserů (bez sítě)
TNG_USER=… TNG_PASS=… python3 tools/probe_stdlib.py        # živý dotaz + capture stránek
```

`test_offline.py` používá klienta z `custom_components/tngair/api/`, který uvnitř
Home Assistantu běží na `aiohttp` (HA ho má vestavěný). `probe_stdlib.py` je psaný
čistě na standardní knihovně, takže na testování mimo HA nic instalovat nemusíš.
Samotná integrace **nemá žádné externí závislosti** (`requirements: []`).

## Zjištěný protokol

Portál je **ASP.NET Web Forms** (IIS, `__VIEWSTATE` postbacky). Data ale tečou čistě:

### Přihlášení
`POST /Pages/Login` s poli `ctl00$MainContent$UserName`, `…$Password`, `…$ctl01`
plus hidden `__VIEWSTATE*`. Úspěch = redirect pryč z login stránky, session cookie.

### Živý snímek (primární čtení)
Stránka `GET /Pages/Account/CrossRoad` má v inline `<script>` literál
`var HpAndThermostatData = [ … ];` s kompletním stavem:

| Pole | Význam |
|---|---|
| `HeatPumpHash` | identifikátor pro `/api/*` |
| `HeatPumpDescription` | model, např. `HE 1000si` |
| `AirTemperature` / `RoomTemperature` | venkovní / pokojová (°C) |
| `CurrentHeatingWaterTemp` | teplota topné vody |
| `CurrentBoilerTemp` / `BoilerOn` | bojler |
| `CurrentAccumulationTemp` | akumulace |
| `HeatingOn` / `ModeEquit` | topí / ekvitermní režim |
| `P20,P10,P0,M10,M20` | body ekvitermní křivky |
| `LastReceivedData` | `/Date(ms)/` — čas posledních dat |

### Časové řady
```
GET /api/HeatPumpData/{hash}-{fromMs}-{toMs}-{0|1}
GET /api/HeatPumpData/{hash}-{fromMs}-{toMs}-{fromMs2}-{toMs2}-{0|1}
```
`fromMs/toMs` = epoch ms **mínus** timezone offset. Poslední segment `0`=první
načtení, `1`=dokreslení. Odpověď `{"First":[…dnes…],"Second":[…včera…]}`, vzorky
po minutě. **Hodnoty jsou desetiny °C** (`139` → `13,9`).

| Klíč | Význam |
|---|---|
| `t` | venkovní vzduch |
| `tw` | výstupní voda |
| `tb` | bojler |
| `tt` | pokojová (termostat) |

```
GET /api/HeatPumpTimeZoneOffset/{hash}   → offset v minutách
```

### Nastavení termostatu (čtení)
`GET /Pages/Account/MyThermostat?ThermostatId={id}` má inline literál
`thermostat = { … };`:

| Cesta | Význam |
|---|---|
| `Data.Temperature` | aktuální pokojová teplota |
| `Settings.DayTemperature.FloatValue` | denní setpoint (°C) |
| `Settings.NightTemperature.FloatValue` | noční setpoint (°C) |
| `Settings.DayNightEnabled` | zapnutý denní/noční rozvrh |
| `Settings.DayNightSettings.Settings[0..6].Hours[24]` | týdenní rozvrh (po–ne, 24 h) |
| `LastSettingsNotConfirmed` | čerpadlo změnu ještě nepotvrdilo |
| `Mac` | MAC termostatu (= zařízení na LAN) |

Identitu účtu pro zápis (`UserId`, `UserName`, `UserIdHash`) portál renderuje do
každé přihlášené stránky jako JS proměnné.

### Nastavení termostatu (zápis)
```
POST /api/HeatPumpInsertThermostatSettings/{UserId}-{ThermostatId}-{UserName}-{UserIdHash}
Content-Type: application/json
```
Tělo — **read-modify-write**, posílá se kompletní stav (změna teploty nesmí
smazat rozvrh):
```json
{
  "DayTemperature": 23,
  "NightTemperature": 23,
  "DayNightMode": false,
  "Monday":  [false,…,true,…,false],   // 24 hodnot
  "Tuesday": [ … ], "…": [ … ], "Sunday": [ … ]
}
```
Odpověď `204 No Content`. Čerpadlo změnu potvrdí asynchronně
(`LastSettingsNotConfirmed` → `false`).

### Čekání na potvrzení čerpadlem
Read-model (termostat i `MyInstallations`) nese `LastSettingsNotConfirmed`
(a `AdvancedSettingsNotConfirmed`). Dokud je `true`, webové UI blokuje další
změnu. Integrace se chová stejně: klient vyhodí `TngAirPendingError` a entita
(`switch`/`number`/`climate`) odmítne zápis s hláškou *„Předchozí změna ještě
nebyla potvrzena…"*. Stav je vidět na binary senzoru **Čeká na potvrzení**.
Po potvrzení čerpadlem (asynchronně, obvykle minuty) příznak spadne na `false`
a zápis je zase možný. Programově lze blokaci obejít `force=True`.

Mimo režim rozvrhu (`DayNightMode:false`) portál řídí jediný setpoint, proto se
cílová teplota zapisuje do `DayTemperature` i `NightTemperature` zároveň — přesně
jako to dělá webové UI.

### Konfigurace čerpadla — topení / bojler / bazén (zápis)
```
POST /api/HeatPumpInsertBasicSettings_v3/{UserId}-{HeatPumpHash}-{Mac}-{UserName}-{UserIdHash}
Content-Type: application/json   →   204 No Content
```
**Přepisuje celou konfiguraci naráz.** Proto výhradně read-modify-write —
přečti kompletní stav, změň jedno pole, zbytek pošli beze změny. Tělo:
```json
{
  "HeatSet": {"Heat": true, "HeatingMode": 0, "EquitCurve": 6, "Boost": false,
              "EmergencyMode": false,
              "ExtendedHeatSet": {"Regulation": 3, "LeadingThermostat": 1}},
  "HeatTemp_Const": 37,
  "HeatTempEqCustom_P20": 26, "…_P10": 31, "…_P0": 34, "…_M10": 37, "…_M20": 39,
  "BoilerSet": {"Boiler": true, "Boost": false, "Sensor": true},
  "BoilerTemp": 51,
  "PoolSet": {"Pool": false, "Boost": false},
  "PoolTemp": 37,
  "AccSecure": true
}
```
`Mac` (`FCC23D3E9264`) je v datech termostatu (`thermostat.Mac`).
`HeatingMode: 0` = konstantní teplota topné vody (`HeatTemp_Const`); ekvitermní
režim používá `HeatTempEqCustom_*`.

Čtení konfigurace: stránka `GET /Pages/Account/MyInstallations?HeatPumpHash={hash}`
má inline `HeatPump = { … };` s celým modelem (`Settings.HeatSet`, `HeatTemp_Const`,
`HeatTempCustom_*`, `EquitCurve`, `BoilerSet`, `PoolSet`, `AccumulationSecure`…).
Mapování read-model → `_v3` tělo je ověřené **bajt na bajt** proti zachycenému
POSTu (`test_offline.py`).

### Co zbývá (volitelné)
- Historické grafy z `/api/HeatPumpData` a `/api/HeatPumpThermostatData` jako entity (karta zatím zobrazuje 24h historii z HA recorderu).
- Rozšířená pole `ExtendedHeatSet` (`Regulation`, `LeadingThermostat`) a týdenní editor rozvrhu termostatu.