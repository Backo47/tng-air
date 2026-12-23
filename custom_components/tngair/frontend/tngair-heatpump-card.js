/* TnG-Air Custom Lovelace Card (zero external dependencies) */

const CURVE_POINTS = [
  { outside: 20, key: "P20", svcKey: "p20", label: "+20°" },
  { outside: 10, key: "P10", svcKey: "p10", label: "+10°" },
  { outside: 0, key: "P0", svcKey: "p0", label: "0°" },
  { outside: -10, key: "M10", svcKey: "m10", label: "-10°" },
  { outside: -20, key: "M20", svcKey: "m20", label: "-20°" },
];

const CURVE_OPTION_KEYS = [
  { value: "curve_1", labelKey: "curve_1" },
  { value: "curve_2", labelKey: "curve_2" },
  { value: "curve_3", labelKey: "curve_3" },
  { value: "curve_4", labelKey: "curve_4" },
  { value: "curve_5", labelKey: "curve_5" },
  { value: "custom", labelKey: "curve_custom" },
];

const PRESET_KEYS = [
  { key: "standard", labelKey: "preset_standard" },
  { key: "vacation", labelKey: "preset_vacation" },
  { key: "boost", labelKey: "preset_boost" },
  { key: "schedule", labelKey: "preset_schedule" },
];

const SCHEDULE_DAYS = [
  { key: "monday", cs: "Po", en: "Mon" },
  { key: "tuesday", cs: "Út", en: "Tue" },
  { key: "wednesday", cs: "St", en: "Wed" },
  { key: "thursday", cs: "Čt", en: "Thu" },
  { key: "friday", cs: "Pá", en: "Fri" },
  { key: "saturday", cs: "So", en: "Sat" },
  { key: "sunday", cs: "Ne", en: "Sun" },
];

const SERIES_META = [
  { role: "air_temp", labelKey: "series_air", color: "#38bdf8" },
  { role: "water_temp", labelKey: "series_water", color: "#f97316" },
  { role: "eq_target", labelKey: "series_eq_target", color: "#f97316" },
  { role: "acc_temp", labelKey: "series_acc", color: "#a855f7" },
  { role: "room_temp", labelKey: "series_room", color: "#22c55e" },
  { role: "boiler_temp", labelKey: "series_boiler", color: "#ec4899" },
];

const I18N = {
  cs: {
    no_entity:
      "Nenalezena entita tepelného čerpadla TnG-Air. Vyberte entitu termostatu v nastavení karty.",
    comm_error: "Chyba při komunikaci s čerpadlem",
    pending_toast: "Předchozí změna ještě nebyla potvrzena čerpadlem.",
    pending_banner: "⏳ Čerpadlo čeká na potvrzení předchozí změny…",
    sync_queued: "⏳ Odesílám změny čerpadlu za ~{n} s (můžete dál měnit)…",
    sync_queued_soon: "⏳ Odesílám změny čerpadlu (můžete dál měnit)…",
    sync_confirming: "✓ Odesláno čerpadlu · potvrzení za ~{n} s",
    sync_confirming_soon: "✓ Odesláno čerpadlu · čekám na potvrzení…",
    sync_confirming_followup: "✓ Odesláno · další změny ve frontě (potvrzení za ~{n} s)",
    sync_confirming_followup_soon: "✓ Odesláno · další změny ve frontě…",
    data_prefix: "Data",
    ago_sec: "před {n} s",
    ago_min: "před {n} min",
    status_vacation: "Režim Dovolená",
    status_off: "Vypnuto",
    status_heat_boiler: "Topí + Bojler",
    status_heat: "Topí",
    status_boiler: "Ohřívá bojler",
    status_defrost: "❄ Odmrazování",
    status_idle: "Pohotovost",
    sch_aria: "Schéma tepelného čerpadla",
    sch_outside: "VENKOVNÍ",
    sch_indoor: "VNITŘNÍ JEDNOTKA",
    sch_refrigerant: "CHLADIVO",
    sch_water_out: "Výstup: {t}",
    sch_water_ret: "Zp. {t}",
    sch_water_ret_dt: "Zp. {t} · ΔT {dt}",
    sch_valve: "3-C",
    sch_acc: "AKUMULACE",
    sch_house: "DŮM / TOPENÍ",
    sch_boiler: "BOJLER TUV",
    sch_target: "Cíl",
    sch_eq_target: "Ekviterm cíl",
    sch_water_target: "Cíl vody",
    sch_comp_run: "Kompresor: {f}",
    sch_comp_idle: "Kompresor stojí",
    sch_defrost: "❄ Odmraz. ({f})",
    room: "Místnost",
    target: "Cíl",
    toggle_heating: "Zapnout/vypnout topení",
    preset_standard: "Standard",
    preset_vacation: "Dovolená",
    preset_boost: "Boost",
    preset_schedule: "Rozvrh",
    vac_active: "✈ Režim Dovolená aktivní",
    vac_sub: "Udržuje {t} °C · po vypnutí obnoví původní nastavení",
    vac_end: "Ukončit",
    heating_label: "Topení",
    boiler_label: "Bojler",
    pool_label: "Bazén",
    on: "ZAP",
    off: "VYP",
    boiler_boost: "Boost TUV",
    mode_label: "Režim",
    mode_eq: "Ekviterm",
    mode_const: "Konstantní",
    adaptive_label: "Adaptivní",
    adaptive_pi: "PI",
    adaptive_rh: "Vlhkost",
    adaptive_weather: "Počasí",
    adaptive_forecast: "Předpověď",
    adaptive_learned: "Naučeno",
    adaptive_energy: "FVE/HDO",
    adaptive_buckets: "{n} pásem",
    energy_label: "FVE/HDO",
    energy_solar_surplus: "Solární ohřev",
    energy_solar_deferral: "Čeká na slunce",
    energy_night_dhw_eco: "Noční TUV",
    energy_high_tariff: "VT útlum",
    energy_vt_battery_bypass: "VT · baterie",
    energy_pre_high_tariff: "Předehřev NT",
    energy_midday_cop_boost: "Polední ohřev",
    energy_legionella: "Anti-Legionella",
    energy_summer_standby: "Letní režim",
    energy_title_solar_surplus: "☀ Solární přebytek — nahřívám ze slunce",
    energy_title_solar_deferral: "☀ Očekává se slunce — bojler čeká na FVE",
    energy_title_night_dhw_eco: "🌙 Noční útlum TUV — bojler v úsporném režimu",
    energy_title_high_tariff: "⚡ Vysoký tarif (VT) — úsporný útlum",
    energy_title_vt_battery_bypass: "🔋 Vysoký tarif (VT) — běží z nabité baterie",
    energy_title_pre_high_tariff: "⚡ Předehřev před vysokým tarifem",
    energy_title_midday_cop_boost: "☀ Polední ohřev bojleru — nejvyšší COP",
    energy_title_legionella: "🦠 Anti-Legionella — termická dezinfekce TUV",
    energy_title_summer_standby: "🌴 Letní režim — vytápění vypnuto",
    energy_title_paused_vacation: "✈ Optimalizace FVE / HDO pozastavena (Dovolená)",
    energy_title_normal: "☀ Optimalizace FVE / HDO aktivní",
    energy_sub_deferral: "Bojler odložen na {t} °C · pojistka nejpozději v {h}:00",
    energy_sub_night_dhw: "Bojler snížen na {t} °C · ranní dohřev v {time}",
    energy_sub_surplus: "Bojler → {t} °C · topení {off} °C",
    energy_sub_vt: "Útlum topení {off} °C · bojler {t} °C",
    energy_sub_vt_bypass: "Baterie ≥ {soc} % · čerpadlo bez VT omezení",
    energy_sub_pre_vt: "Předehřev topení {off} °C před příchodem VT",
    energy_sub_midday: "Bojler → {t} °C v nejteplejších hodinách dne",
    energy_sub_legionella: "Ohřev bojleru na {t} °C (dezinfekce)",
    energy_sub_summer_standby: "24h průměr {avg} °C · topení vypnuto, TUV běží dál",
    energy_tag_midday_hrs: "🕒 COP hodiny: {hrs}",
    energy_tag_pv_fc: "☀ Předpověď FVE: {tot} kWh (čistý {net} kWh)",
    anomaly_banner: "⚠ Anomálie provozu: {list}",
    anomaly_data_stale: "výpadek dat",
    anomaly_short_cycling: "krátké cyklování",
    anomaly_low_delta_t: "nízké ΔT",
    anomaly_room_temp_drop: "pokles teploty v místnosti",
    health_starts: "Starty 24 h: {n}",
    health_cycle: "Prům. cyklus: {m} min",
    health_defrost: "Defrosty 24 h: {n}",
    health_dt: "Prům. ΔT: {dt} °C",
    health_short_cycle: "krátké cyklování",
    calibrate_title: "Doporučená kalibrovaná křivka: {curve}",
    calibrate_apply: "Použít křivku",
    energy_tag_night_dhw_same: "🌙 Noc TUV: {wk} ({src})",
    energy_tag_night_dhw_split: "🌙 Noc TUV: Po–Pá {wk} · So–Ne {we} ({src})",
    energy_night_src_learned: "naučeno",
    energy_night_src_default: "výchozí",
    energy_night_src_manual: "manuální",
    energy_tag_boiler_paused: "Bojler ve VT vypnut",
    energy_tag_heating_paused: "Topení ve VT pozastaveno",
    energy_tag_vt_guard_outdoor: "Pauza topení blokována (mráz)",
    energy_tag_vt_guard_room: "Pauza topení blokována (pokles teploty)",
    energy_tariff_nt: "NT · nízký tarif",
    energy_tariff_vt: "VT · vysoký tarif",
    energy_fc_sunny: "☀ Předpověď: slunečno (odklad od {h}:00)",
    energy_fc_sunny_now: "☀ Předpověď: slunečno",
    energy_fc_cloudy: "☁ Předpověď: oblačno (bojler bez odkladu)",
    energy_export: "Přetok: +{w} W",
    energy_import: "Odběr: {w} W",
    energy_pv: "FVE: {w} W",
    energy_bat: "Baterie: {soc} %",
    adaptive_paused_boiler: "Pozastaveno (ohřev bojleru)",
    adaptive_paused_defrost: "Pozastaveno (odmrazování)",
    adaptive_paused_vacation: "Pozastaveno (Dovolená)",
    adaptive_paused_off: "Pozastaveno (topení vypnuto)",
    const_water_title: "Konstantní teplota topné vody",
    curve_title: "Ekvitermní křivka",
    curve_target_pill: "Cíl vody: {t}",
    curve_1: "Křivka 1",
    curve_2: "Křivka 2",
    curve_3: "Křivka 3",
    curve_4: "Křivka 4",
    curve_5: "Křivka 5",
    curve_custom: "Vlastní",
    curve_unsaved: "Neuložené změny křivky",
    cancel: "Zrušit",
    save_curve: "Uložit křivku",
    sched_title: "Týdenní rozvrh",
    sched_active: "Aktivní",
    sched_edit: "Upravit",
    sched_hide: "Skrýt",
    sched_day: "Den",
    sched_night: "Noc",
    sched_hint: "Kliknutím nebo tažením přepínejte hodiny (Den / Noc)",
    sched_copy_weekdays: "Po → Po–Pá",
    sched_copy_weekend: "So → So–Ne",
    sched_unsaved: "Neuložené změny rozvrhu",
    sched_save: "Uložit rozvrh",
    history_title: "Průběh teplot (24 h)",
    refresh: "Obnovit graf",
    now: "Teď",
    series_air: "Venkovní",
    series_water: "Topná voda",
    series_eq_target: "Cíl vody (ekviterm)",
    series_acc: "Akumulace",
    series_room: "Místnost",
    series_boiler: "Bojler",
    ed_title: "Název karty (volitelné)",
    ed_title_ph: "TnG-Air Tepelné čerpadlo",
    ed_entity: "Entita termostatu (volitelné — prázdné = automaticky)",
    ed_auto: "Automaticky",
    ed_schematic: "Zobrazit schéma čerpadla",
    ed_schedule: "Zobrazit editor týdenního rozvrhu",
    ed_curve: "Zobrazit interaktivní ekvitermní křivku",
    ed_chart: "Zobrazit 24h graf teplot",
    ed_pool: "Zobrazit ovládání bazénu",
  },
  en: {
    no_entity:
      "No TnG-Air heat pump entity found. Select a thermostat entity in the card configuration.",
    comm_error: "Error communicating with the heat pump",
    pending_toast: "Previous change has not been confirmed by the heat pump yet.",
    pending_banner: "⏳ Heat pump is awaiting confirmation of the previous change…",
    sync_queued: "⏳ Sending changes to heat pump in ~{n}s (you can keep editing)…",
    sync_queued_soon: "⏳ Sending changes to heat pump (you can keep editing)…",
    sync_confirming: "✓ Sent to heat pump · confirmation in ~{n}s",
    sync_confirming_soon: "✓ Sent to heat pump · awaiting confirmation…",
    sync_confirming_followup: "✓ Sent · more changes queued (confirmation in ~{n}s)",
    sync_confirming_followup_soon: "✓ Sent · more changes queued…",
    data_prefix: "Updated",
    ago_sec: "{n}s ago",
    ago_min: "{n}m ago",
    status_vacation: "Vacation mode",
    status_off: "Off",
    status_heat_boiler: "Heating + Boiler",
    status_heat: "Heating",
    status_boiler: "Heating boiler",
    status_defrost: "❄ Defrosting",
    status_idle: "Idle",
    sch_aria: "Heat pump schematic",
    sch_outside: "OUTDOOR",
    sch_indoor: "INDOOR UNIT",
    sch_refrigerant: "REFRIGERANT",
    sch_water_out: "Outlet: {t}",
    sch_water_ret: "Ret. {t}",
    sch_water_ret_dt: "Ret. {t} · ΔT {dt}",
    sch_valve: "3-W",
    sch_acc: "ACCUMULATION",
    sch_house: "HOUSE / HEATING",
    sch_boiler: "DHW BOILER",
    sch_target: "Target",
    sch_eq_target: "Equitherm target",
    sch_water_target: "Water target",
    sch_comp_run: "Compressor: {f}",
    sch_comp_idle: "Compressor idle",
    sch_defrost: "❄ Defrost ({f})",
    room: "Room",
    target: "Target",
    toggle_heating: "Turn heating on/off",
    preset_standard: "Standard",
    preset_vacation: "Vacation",
    preset_boost: "Boost",
    preset_schedule: "Schedule",
    vac_active: "✈ Vacation mode active",
    vac_sub: "Maintaining {t} °C · restores previous settings when turned off",
    vac_end: "Stop",
    heating_label: "Heating",
    boiler_label: "Boiler",
    pool_label: "Pool",
    on: "ON",
    off: "OFF",
    boiler_boost: "DHW Boost",
    mode_label: "Mode",
    mode_eq: "Equitherm",
    mode_const: "Constant",
    adaptive_label: "Adaptive",
    adaptive_pi: "PI",
    adaptive_rh: "Humidity",
    adaptive_weather: "Weather",
    adaptive_forecast: "Forecast",
    adaptive_learned: "Learned",
    adaptive_energy: "PV/HDO",
    adaptive_buckets: "{n} buckets",
    energy_label: "PV/HDO",
    energy_solar_surplus: "Solar boost",
    energy_solar_deferral: "Waiting for sun",
    energy_night_dhw_eco: "Night DHW",
    energy_high_tariff: "High tariff",
    energy_vt_battery_bypass: "VT · battery",
    energy_pre_high_tariff: "Pre-heat NT",
    energy_midday_cop_boost: "Midday COP",
    energy_legionella: "Anti-Legionella",
    energy_summer_standby: "Summer standby",
    energy_title_solar_surplus: "☀ PV surplus — boosting from solar",
    energy_title_solar_deferral: "☀ Sunny forecast — boiler waiting for PV",
    energy_title_night_dhw_eco: "🌙 Night DHW eco — boiler lowered overnight",
    energy_title_high_tariff: "⚡ High tariff (VT) — setback active",
    energy_title_vt_battery_bypass: "🔋 High tariff (VT) — running from charged battery",
    energy_title_pre_high_tariff: "⚡ Pre-heating before high tariff",
    energy_title_midday_cop_boost: "☀ Midday boiler boost — highest outdoor COP",
    energy_title_legionella: "🦠 Anti-Legionella — thermal disinfection",
    energy_title_summer_standby: "🌴 Summer standby — heating off",
    energy_title_paused_vacation: "✈ PV / HDO optimization paused (Vacation)",
    energy_title_normal: "☀ PV / HDO optimization active",
    energy_sub_deferral: "Boiler deferred to {t} °C · fallback at {h}:00",
    energy_sub_night_dhw: "Boiler lowered to {t} °C · reheating at {time}",
    energy_sub_surplus: "Boiler → {t} °C · heating {off} °C",
    energy_sub_vt: "Heating setback {off} °C · boiler {t} °C",
    energy_sub_vt_bypass: "Battery ≥ {soc}% · no VT restriction",
    energy_sub_pre_vt: "Pre-heating {off} °C ahead of high tariff",
    energy_sub_midday: "Boiler → {t} °C during warmest daytime hours",
    energy_sub_legionella: "Heating boiler to {t} °C (disinfection)",
    energy_sub_summer_standby: "24h avg {avg} °C · heating off, DHW active",
    energy_tag_midday_hrs: "🕒 COP hours: {hrs}",
    energy_tag_pv_fc: "☀ PV forecast: {tot} kWh (net {net} kWh)",
    anomaly_banner: "⚠ Operational anomaly: {list}",
    anomaly_data_stale: "stale data",
    anomaly_short_cycling: "short-cycling",
    anomaly_low_delta_t: "low ΔT",
    anomaly_room_temp_drop: "room temp drop",
    health_starts: "Starts 24h: {n}",
    health_cycle: "Avg cycle: {m} min",
    health_defrost: "Defrosts 24h: {n}",
    health_dt: "Avg ΔT: {dt} °C",
    health_short_cycle: "short-cycling",
    calibrate_title: "Recommended calibrated curve: {curve}",
    calibrate_apply: "Apply curve",
    energy_tag_night_dhw_same: "🌙 Night DHW: {wk} ({src})",
    energy_tag_night_dhw_split: "🌙 Night DHW: Mon–Fri {wk} · Sat–Sun {we} ({src})",
    energy_night_src_learned: "learned",
    energy_night_src_default: "default",
    energy_night_src_manual: "manual",
    energy_tag_boiler_paused: "Boiler paused in VT",
    energy_tag_heating_paused: "Heating paused in VT",
    energy_tag_vt_guard_outdoor: "Heating pause blocked (frost)",
    energy_tag_vt_guard_room: "Heating pause blocked (room drop)",
    energy_tariff_nt: "NT · low tariff",
    energy_tariff_vt: "VT · high tariff",
    energy_fc_sunny: "☀ Forecast: sunny (deferral from {h}:00)",
    energy_fc_sunny_now: "☀ Forecast: sunny",
    energy_fc_cloudy: "☁ Forecast: cloudy (no deferral)",
    energy_export: "Export: +{w} W",
    energy_import: "Import: {w} W",
    energy_pv: "PV: {w} W",
    energy_bat: "Battery: {soc} %",
    adaptive_paused_boiler: "Paused (heating boiler)",
    adaptive_paused_defrost: "Paused (defrosting)",
    adaptive_paused_vacation: "Paused (Vacation)",
    adaptive_paused_off: "Paused (heating off)",
    const_water_title: "Constant heating water temperature",
    curve_title: "Equitherm curve",
    curve_target_pill: "Water target: {t}",
    curve_1: "Curve 1",
    curve_2: "Curve 2",
    curve_3: "Curve 3",
    curve_4: "Curve 4",
    curve_5: "Curve 5",
    curve_custom: "Custom",
    curve_unsaved: "Unsaved curve changes",
    cancel: "Cancel",
    save_curve: "Save curve",
    sched_title: "Weekly schedule",
    sched_active: "Active",
    sched_edit: "Edit",
    sched_hide: "Hide",
    sched_day: "Day",
    sched_night: "Night",
    sched_hint: "Click or drag across hours to toggle Day / Night",
    sched_copy_weekdays: "Mon → Mon–Fri",
    sched_copy_weekend: "Sat → Sat–Sun",
    sched_unsaved: "Unsaved schedule changes",
    sched_save: "Save schedule",
    history_title: "Temperature history (24h)",
    refresh: "Refresh chart",
    now: "Now",
    series_air: "Outside",
    series_water: "Heating water",
    series_eq_target: "Water target (equitherm)",
    series_acc: "Accumulation",
    series_room: "Room",
    series_boiler: "Boiler",
    ed_title: "Card title (optional)",
    ed_title_ph: "TnG-Air Heat Pump",
    ed_entity: "Thermostat entity (optional — empty = automatic)",
    ed_auto: "Automatic",
    ed_schematic: "Show heat pump schematic",
    ed_schedule: "Show weekly schedule editor",
    ed_curve: "Show interactive equitherm curve",
    ed_chart: "Show 24h temperature chart",
    ed_pool: "Show pool controls",
  },
};

const HISTORY_TTL_MS = 5 * 60 * 1000;

function getLang(hass) {
  const raw = (hass?.language || navigator?.language || "en").toLowerCase();
  return raw.startsWith("cs") ? "cs" : "en";
}

function t(lang, key, vars = null) {
  const dict = I18N[lang] || I18N.en;
  let str = dict[key] ?? I18N.en[key] ?? key;
  if (vars) {
    for (const [k, v] of Object.entries(vars)) {
      str = str.replaceAll(`{${k}}`, String(v));
    }
  }
  return str;
}

function escapeHtml(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function numVal(stateObj) {
  if (!stateObj || stateObj.state === "unavailable" || stateObj.state === "unknown") {
    return null;
  }
  const v = Number(stateObj.state);
  return Number.isFinite(v) ? v : null;
}

function fmtTemp(val, digits = 1) {
  if (val === null || val === undefined || !Number.isFinite(Number(val))) {
    return "—";
  }
  return `${Number(val).toFixed(digits)} °C`;
}

function clamp(val, min, max) {
  return Math.max(min, Math.min(max, val));
}

function interpolateCurve(airTemp, curve) {
  if (airTemp === null || !curve) return null;
  const pts = CURVE_POINTS
    .map((p) => ({ x: p.outside, y: Number(curve[p.key]) }))
    .filter((p) => Number.isFinite(p.y))
    .sort((a, b) => a.x - b.x);
  if (!pts.length) return null;
  if (airTemp <= pts[0].x) return Math.round(pts[0].y * 10) / 10;
  if (airTemp >= pts[pts.length - 1].x) {
    return Math.round(pts[pts.length - 1].y * 10) / 10;
  }
  for (let i = 0; i < pts.length - 1; i += 1) {
    const a = pts[i];
    const b = pts[i + 1];
    if (airTemp >= a.x && airTemp <= b.x) {
      if (b.x === a.x) return Math.round(a.y * 10) / 10;
      const ratio = (airTemp - a.x) / (b.x - a.x);
      return Math.round((a.y + ratio * (b.y - a.y)) * 10) / 10;
    }
  }
  return null;
}

function formatRelativeTime(isoString, lang) {
  if (!isoString) return "";
  const dt = new Date(isoString);
  if (Number.isNaN(dt.getTime())) return "";
  const diffSec = Math.max(0, Math.round((Date.now() - dt.getTime()) / 1000));
  if (diffSec < 60) return t(lang, "ago_sec", { n: diffSec });
  const diffMin = Math.round(diffSec / 60);
  if (diffMin < 60) return t(lang, "ago_min", { n: diffMin });
  return dt.toLocaleTimeString(lang === "cs" ? "cs-CZ" : "en-GB", {
    hour: "2-digit",
    minute: "2-digit",
  });
}

class TngAirHeatPumpCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {
      show_schematic: true,
      show_schedule: true,
      show_curve: true,
      show_chart: true,
      show_pool: false,
    };
    this._hass = null;
    this._entities = {};
    this._draftCurve = null;
    this._draggingIdx = null;
    this._scheduleOpen = false;
    this._draftSchedule = null;
    this._schedPainting = null;
    this._historyData = null;
    this._historyFetchedAt = 0;
    this._historyLoading = false;
    this._hiddenSeries = new Set();
    this._hoverX = null;
    this._toastMsg = "";
    this._toastTimer = null;
    this._syncTimer = null;
    this._lastSignature = null;
  }

  disconnectedCallback() {
    if (this._toastTimer) {
      clearTimeout(this._toastTimer);
      this._toastTimer = null;
    }
    if (this._syncTimer) {
      clearInterval(this._syncTimer);
      this._syncTimer = null;
    }
  }

  static getConfigElement() {
    return document.createElement("tngair-heatpump-card-editor");
  }

  static getStubConfig() {
    return {
      show_schematic: true,
      show_schedule: true,
      show_curve: true,
      show_chart: true,
      show_pool: false,
    };
  }

  setConfig(config) {
    this._config = {
      show_schematic: true,
      show_schedule: true,
      show_curve: true,
      show_chart: true,
      show_pool: false,
      ...config,
    };
    this._historyFetchedAt = 0;
    this._lastSignature = null;
    this._render();
  }

  getCardSize() {
    let size = 4;
    if (this._config.show_schematic) size += 2;
    if (this._config.show_schedule && this._scheduleOpen) size += 3;
    if (this._config.show_curve) size += 3;
    if (this._config.show_chart) size += 3;
    return size;
  }

  _computeStateSignature() {
    const lang = getLang(this._hass);
    const parts = [
      lang,
      JSON.stringify(this._config),
      String(this._toastMsg),
      String(this._scheduleOpen),
      JSON.stringify(this._draftSchedule || {}),
    ];
    const uniqueIds = [...new Set(Object.values(this._entities).filter(Boolean))].sort();
    for (const eid of uniqueIds) {
      const st = this._hass?.states?.[eid];
      if (!st) {
        parts.push(`${eid}:missing`);
        continue;
      }
      parts.push(`${eid}:${st.state}:${st.last_updated}`);
      if (eid === this._entities.climate && st.attributes) {
        const a = st.attributes;
        parts.push(
          [
            a.temperature,
            a.current_temperature,
            a.hvac_action,
            a.preset_mode,
            a.vacation_mode,
            a.vacation_temperature,
            a.day_temperature,
            a.night_temperature,
            a.heating_mode,
            a.equit_curve,
            a.settings_pending_confirmation,
            a.local_queue_supported,
            a.sync_state,
            a.next_sync_at,
            a.has_queued_followup,
            JSON.stringify(a.equitherm_curve || {}),
            JSON.stringify(a.weekly_schedule || {}),
          ].join("|")
        );
      }
    }
    return parts.join(";");
  }

  set hass(hass) {
    this._hass = hass;
    this._resolveEntities();

    // Never disrupt an active pointer drag on the equitherm SVG or schedule grid.
    if (this._draggingIdx !== null || this._schedPainting !== null) {
      return;
    }

    // Clear draft once pump state catches up or if user hasn't modified anything.
    if (this._draftCurve) {
      const liveCurve = this._readLiveCurve();
      const matches = CURVE_POINTS.every(
        (p) => Number(this._draftCurve[p.key]) === Number(liveCurve[p.key])
      );
      if (matches) {
        this._draftCurve = null;
        this._lastSignature = null;
      }
    }
    if (this._draftSchedule) {
      const liveSched = this._readLiveSchedule();
      if (liveSched && this._schedulesEqual(this._draftSchedule, liveSched)) {
        this._draftSchedule = null;
        this._lastSignature = null;
      }
    }

    if (
      this._config.show_chart &&
      !this._historyLoading &&
      Date.now() - this._historyFetchedAt > HISTORY_TTL_MS
    ) {
      this._fetchHistory();
    }

    // Skip re-rendering while the user interacts with a native <select> or slider.
    const activeTag = this.shadowRoot?.activeElement?.tagName;
    if (activeTag === "INPUT" || activeTag === "SELECT") {
      return;
    }

    const sig = this._computeStateSignature();
    if (sig === this._lastSignature) {
      return;
    }
    this._lastSignature = sig;
    this._render();
  }

  _findClimateEntityId() {
    if (!this._hass) return null;
    if (this._config.entity && this._hass.states[this._config.entity]) {
      return this._config.entity;
    }
    const states = this._hass.states || {};
    for (const [eid, st] of Object.entries(states)) {
      if (eid.startsWith("climate.") && st.attributes?.heat_pump_hash) {
        return eid;
      }
    }
    for (const eid of Object.keys(states)) {
      if (eid.startsWith("climate.") && this._hass.entities?.[eid]?.platform === "tngair") {
        return eid;
      }
    }
    return null;
  }

  _resolveEntities() {
    if (!this._hass) return;
    const climateId = this._findClimateEntityId();
    const map = { climate: climateId };
    if (!climateId) {
      this._entities = map;
      return;
    }

    const reg = this._hass.entities || {};
    const climateEntry = reg[climateId];
    const deviceId = climateEntry?.device_id;

    let candidates = [];
    if (deviceId) {
      candidates = Object.keys(reg).filter(
        (eid) => reg[eid]?.device_id === deviceId && this._hass.states[eid]
      );
    } else {
      const baseSlug = climateId.replace(/^climate\./, "").replace(/_thermostat$/, "");
      candidates = Object.keys(this._hass.states).filter((eid) =>
        eid.includes(baseSlug)
      );
    }

    const byKey = new Map();
    for (const eid of candidates) {
      const entry = reg[eid];
      const st = this._hass.states[eid];
      const domain = eid.split(".")[0];
      const tk = entry?.translation_key || "";
      const icon = st?.attributes?.icon || "";
      const dc = st?.attributes?.device_class || "";
      const slug = eid.split(".")[1] || "";

      const assign = (role) => {
        if (!byKey.has(role)) byKey.set(role, eid);
      };

      if (domain === "sensor") {
        if (tk === "equitherm_target_water_temp" || icon === "mdi:thermometer-auto" || /equitherm_target_water_temp|vypoctena_teplota_topne_vody/.test(slug)) assign("eq_target");
        else if (tk === "air_temperature" || /_(air_temperature|venkovni_teplota)$/.test(slug)) assign("air_temp");
        else if (tk === "room_temperature" || /_(room_temperature|teplota_v_mistnosti)$/.test(slug)) assign("room_temp");
        else if (tk === "heating_water_temperature" || /_(heating_water_temperature|teplota_topne_vody)$/.test(slug)) assign("water_temp");
        else if (tk === "boiler_temperature" || /_(boiler_temperature|teplota_bojleru)$/.test(slug)) assign("boiler_temp");
        else if (tk === "accumulation_temperature" || /_(accumulation_temperature|teplota_akumulace)$/.test(slug)) assign("acc_temp");
        else if (tk === "op_temp_1" || /op_temp_1|provozni_teplota_1/.test(slug)) assign("op_temp_1");
        else if (tk === "op_temp_2" || /op_temp_2|provozni_teplota_2/.test(slug)) assign("op_temp_2");
        else if (tk === "op_temp_4" || /op_temp_4|provozni_teplota_4/.test(slug)) assign("op_temp_4");
        else if (tk === "delta_t" || icon === "mdi:thermometer-lines" || /delta_t|teplotni_spad/.test(slug)) assign("delta_t");
        else if (tk === "compressor_frequency" || icon === "mdi:engine" || /compressor_frequency|frekvence_kompresoru/.test(slug)) assign("compressor_freq");
        else if (tk === "adaptive_water_offset" || icon === "mdi:tune-vertical" || /adaptive_water_offset|adaptivni_korekce/.test(slug)) assign("adaptive_offset");
        else if (tk === "energy_optimization_state" || icon === "mdi:solar-power" || /energy_optimization_state|stav_optimalizace_fve/.test(slug)) assign("energy_state");
        else if (tk === "compressor_starts_24h" || icon === "mdi:counter" || /compressor_starts_24h|starty_kompresoru/.test(slug)) assign("compressor_starts");
        else if (tk === "last_data" || dc === "timestamp") assign("last_data");
      } else if (domain === "binary_sensor") {
        if (tk === "heating_on" || /_(heating_on|topeni)$/.test(slug)) assign("heating_on_bin");
        else if (tk === "boiler_on" || /_(boiler_on|ohrev_bojleru)$/.test(slug)) assign("boiler_on_bin");
        else if (tk === "mode_equitherm" || /_(mode_equitherm|ekvitermni_rezim)$/.test(slug)) assign("mode_eq_bin");
        else if (tk === "compressor_running" || icon === "mdi:fan" || /compressor_running|kompresor_bezi/.test(slug)) assign("compressor_running");
        else if (tk === "three_way_valve_boiler" || icon === "mdi:valve" || /three_way_valve_boiler|3cestny_ventil/.test(slug)) assign("valve_boiler");
        else if (tk === "house_pump" || icon === "mdi:pump" || /house_pump|obehove_cerpadlo/.test(slug)) assign("house_pump");
        else if (tk === "defrost_active" || icon === "mdi:snowflake-melt" || /defrost_active|odmrazovani/.test(slug)) assign("defrost");
        else if (tk === "pump_anomaly" || dc === "problem" || /pump_anomaly|anomalie_provozu/.test(slug)) assign("pump_anomaly");
        else if (tk === "settings_pending" || dc === "running" || /settings_pending|ceka_na_potvrzeni/.test(slug)) assign("pending");
      } else if (domain === "select") {
        if (tk === "heating_mode" || icon === "mdi:heating-coil" || /heating_mode|rezim_vytapeni/.test(slug)) assign("heating_mode");
        else if (tk === "equitherm_curve" || icon === "mdi:chart-bell-curve-cumulative" || /equitherm_curve|ekvitermni_krivka/.test(slug)) assign("equitherm_curve");
      } else if (domain === "switch") {
        if (tk === "heating" || icon === "mdi:radiator") assign("heating_sw");
        else if (tk === "boiler" || icon === "mdi:water-boiler") assign("boiler_sw");
        else if (tk === "pool" || icon === "mdi:pool") assign("pool_sw");
        else if (tk === "heating_boost" || icon === "mdi:fire") assign("heating_boost");
        else if (tk === "boiler_boost" || icon === "mdi:water-boiler-alert") assign("boiler_boost");
        else if (tk === "emergency_mode" || icon === "mdi:alert-octagon") assign("emergency_sw");
        else if (tk === "day_night_schedule" || icon === "mdi:calendar-clock") assign("schedule_sw");
        else if (tk === "vacation_mode" || (icon === "mdi:airplane" && domain === "switch")) assign("vacation_sw");
        else if (tk === "vacation_boiler_off" || icon === "mdi:water-boiler-off") assign("vacation_boiler_sw");
        else if (tk === "adaptive_equitherm" || icon === "mdi:thermostat-auto" || /adaptive_equitherm|adaptivni_ekviterm/.test(slug)) assign("adaptive_sw");
        else if (tk === "energy_optimization" || icon === "mdi:solar-power-variant" || /energy_optimization|optimalizace_fve/.test(slug)) assign("energy_sw");
      } else if (domain === "number") {
        if (tk === "heating_water_temp" || /_(heating_water_temp|teplota_topne_vody)$/.test(slug)) assign("water_setpoint");
        else if (tk === "boiler_temp" || /_(boiler_temp|teplota_bojleru)$/.test(slug)) assign("boiler_setpoint");
        else if (tk === "pool_temp" || /_(pool_temp|teplota_bazenu)$/.test(slug)) assign("pool_setpoint");
        else if (tk === "night_temperature" || icon === "mdi:weather-night") assign("night_temp");
        else if (tk === "vacation_temperature" || icon === "mdi:airplane") assign("vacation_temp");
        else if (tk === "equitherm_p20" || /p20|20_c$/.test(slug)) assign("eq_p20");
        else if (tk === "equitherm_p10" || /p10|10_c$/.test(slug)) assign("eq_p10");
        else if (tk === "equitherm_p0" || /_p0$|_0_c$/.test(slug)) assign("eq_p0");
        else if (tk === "equitherm_m10" || /m10/.test(slug)) assign("eq_m10");
        else if (tk === "equitherm_m20" || /m20/.test(slug)) assign("eq_m20");
      }
    }

    for (const [k, v] of byKey.entries()) {
      map[k] = v;
    }
    this._entities = map;
  }

  _st(role) {
    const eid = this._entities[role];
    return eid && this._hass ? this._hass.states[eid] : null;
  }

  _readLiveCurve() {
    const climate = this._st("climate");
    const attrCurve = climate?.attributes?.equitherm_curve || {};
    const eqTarget = this._st("eq_target");
    const eqAttrCurve = eqTarget?.attributes?.curve || {};

    const curve = {};
    for (const pt of CURVE_POINTS) {
      const fromAttr = attrCurve[pt.key] ?? eqAttrCurve[pt.key];
      const numEntity = this._st(`eq_${pt.key.toLowerCase()}`);
      const fromNum = numVal(numEntity);
      const val =
        fromAttr !== undefined && fromAttr !== null
          ? fromAttr
          : fromNum !== null
            ? fromNum
            : 35;
      curve[pt.key] = clamp(Math.round(Number(val)), 15, 55);
    }
    return curve;
  }

  _activeCurve() {
    return this._draftCurve || this._readLiveCurve();
  }

  _readLiveSchedule() {
    const raw = this._st("climate")?.attributes?.weekly_schedule;
    if (!raw || typeof raw !== "object") return null;
    const sched = {};
    for (const d of SCHEDULE_DAYS) {
      const arr = raw[d.key];
      if (!Array.isArray(arr) || arr.length !== 24) return null;
      sched[d.key] = arr.map(Boolean);
    }
    return sched;
  }

  _cloneSchedule(sched) {
    const out = {};
    for (const d of SCHEDULE_DAYS) {
      out[d.key] = [...sched[d.key]];
    }
    return out;
  }

  _schedulesEqual(a, b) {
    if (!a || !b) return false;
    return SCHEDULE_DAYS.every((d) =>
      a[d.key].every((val, idx) => Boolean(val) === Boolean(b[d.key][idx]))
    );
  }

  _isSyncing() {
    const bin = this._st("pending");
    if (bin && bin.state === "on") return true;
    const climate = this._st("climate");
    return Boolean(climate?.attributes?.settings_pending_confirmation);
  }

  _hasLocalQueue() {
    return Boolean(this._st("climate")?.attributes?.local_queue_supported);
  }

  _isPending() {
    // Only lock controls in cloud / non-queueing modes; local modes coalesce writes.
    return this._isSyncing() && !this._hasLocalQueue();
  }

  _formatSyncBanner(lang) {
    const attrs = this._st("climate")?.attributes || {};
    const state = attrs.sync_state || "queued";
    const hasFollowup = Boolean(attrs.has_queued_followup);
    const nextIso = attrs.next_sync_at;
    let secs = null;
    if (nextIso) {
      const targetMs = new Date(nextIso).getTime();
      if (Number.isFinite(targetMs)) {
        secs = Math.max(0, Math.ceil((targetMs - Date.now()) / 1000));
      }
    }
    if (state === "confirming") {
      if (hasFollowup) {
        return secs && secs > 0
          ? t(lang, "sync_confirming_followup", { n: secs })
          : t(lang, "sync_confirming_followup_soon");
      }
      return secs && secs > 0
        ? t(lang, "sync_confirming", { n: secs })
        : t(lang, "sync_confirming_soon");
    }
    return secs && secs > 0
      ? t(lang, "sync_queued", { n: secs })
      : t(lang, "sync_queued_soon");
  }

  _updateSyncTimer() {
    const active = this._isSyncing() && this._hasLocalQueue();
    if (!active) {
      if (this._syncTimer) {
        clearInterval(this._syncTimer);
        this._syncTimer = null;
      }
      return;
    }
    if (!this._syncTimer) {
      this._syncTimer = setInterval(() => {
        if (!this._isSyncing() || !this._hasLocalQueue()) {
          clearInterval(this._syncTimer);
          this._syncTimer = null;
          return;
        }
        const el = this.shadowRoot?.querySelector(".sync-banner");
        if (el) {
          el.textContent = this._formatSyncBanner(getLang(this._hass));
        }
      }, 1000);
    }
  }

  _isEquitherm() {
    const climate = this._st("climate");
    const heatingMode =
      this._st("heating_mode")?.state || climate?.attributes?.heating_mode || "constant";
    return heatingMode === "equitherm" || this._st("mode_eq_bin")?.state === "on";
  }

  _visibleSeriesMeta(isEquitherm = this._isEquitherm()) {
    return SERIES_META.filter((m) => {
      if (isEquitherm && m.role === "water_temp") return false;
      if (!isEquitherm && m.role === "eq_target") return false;
      return true;
    });
  }

  _showToast(msg) {
    this._toastMsg = msg;
    if (this._toastTimer) clearTimeout(this._toastTimer);
    this._toastTimer = setTimeout(() => {
      this._toastMsg = "";
      this._lastSignature = null;
      this._render();
    }, 3500);
    this._lastSignature = null;
    this._render();
  }

  async _callService(domain, service, data) {
    if (!this._hass) return;
    const lang = getLang(this._hass);
    try {
      await this._hass.callService(domain, service, data);
    } catch (err) {
      this._showToast(err?.message || t(lang, "comm_error"));
    }
  }

  async _fetchHistory() {
    const sensorIds = SERIES_META.map((s) => this._entities[s.role]).filter(Boolean);
    if (!this._hass || !sensorIds.length) return;
    this._historyLoading = true;
    this._historyFetchedAt = Date.now();
    try {
      const start = new Date(Date.now() - 24 * 3600 * 1000).toISOString();
      const end = new Date().toISOString();
      const path =
        `history/period/${encodeURIComponent(start)}` +
        `?filter_entity_id=${encodeURIComponent(sensorIds.join(","))}` +
        `&end_time=${encodeURIComponent(end)}&minimal_response&no_attributes`;
      const result = await this._hass.callApi("GET", path);
      const parsed = {};
      if (Array.isArray(result)) {
        for (const entityHistory of result) {
          if (!Array.isArray(entityHistory) || !entityHistory.length) continue;
          const eid = entityHistory[0].entity_id;
          const meta = SERIES_META.find((s) => this._entities[s.role] === eid);
          if (!meta) continue;
          parsed[meta.role] = entityHistory
            .map((pt) => ({
              t: new Date(pt.last_changed || pt.last_updated).getTime(),
              v: Number(pt.state),
            }))
            .filter((pt) => Number.isFinite(pt.t) && Number.isFinite(pt.v));
        }
      }
      this._historyData = parsed;
    } catch (_err) {
      // Retry transient history errors after 30 seconds instead of 5 minutes.
      this._historyFetchedAt = Date.now() - HISTORY_TTL_MS + 30_000;
    } finally {
      this._historyLoading = false;
      if (this._draggingIdx === null) {
        this._lastSignature = null;
        this._render();
      }
    }
  }

  _svgCoordsForPoint(index, waterTemp) {
    const left = 42;
    const right = 436;
    const top = 18;
    const bottom = 178;
    const x = left + (index / (CURVE_POINTS.length - 1)) * (right - left);
    const y = bottom - ((clamp(waterTemp, 15, 55) - 15) / 40) * (bottom - top);
    return { x, y };
  }

  _svgXForOutsideTemp(outsideTemp) {
    const left = 42;
    const right = 436;
    const ratio = (20 - clamp(outsideTemp, -20, 20)) / 40;
    return left + ratio * (right - left);
  }

  _svgYForWaterTemp(waterTemp) {
    const top = 18;
    const bottom = 178;
    return bottom - ((clamp(waterTemp, 15, 55) - 15) / 40) * (bottom - top);
  }

  _updateCurveSvgInPlace() {
    const svg = this.shadowRoot?.querySelector(".curve-svg");
    if (!svg || !this._draftCurve) return;
    const lang = getLang(this._hass);
    const coords = CURVE_POINTS.map((p, idx) =>
      this._svgCoordsForPoint(idx, this._draftCurve[p.key])
    );
    const linePts = coords.map((c) => `${c.x.toFixed(1)},${c.y.toFixed(1)}`).join(" ");
    const areaPts = `${coords[0].x.toFixed(1)},178 ${linePts} ${coords[coords.length - 1].x.toFixed(1)},178`;

    const poly = svg.querySelector(".curve-line");
    const area = svg.querySelector(".curve-area");
    if (poly) poly.setAttribute("points", linePts);
    if (area) area.setAttribute("points", areaPts);

    coords.forEach((c, idx) => {
      const g = svg.querySelector(`.curve-handle[data-idx="${idx}"]`);
      if (!g) return;
      const circle = g.querySelector("circle.handle-dot");
      const hit = g.querySelector("circle.handle-hit");
      const lbl = g.querySelector("text.handle-val");
      if (circle) {
        circle.setAttribute("cx", c.x.toFixed(1));
        circle.setAttribute("cy", c.y.toFixed(1));
      }
      if (hit) {
        hit.setAttribute("cx", c.x.toFixed(1));
        hit.setAttribute("cy", c.y.toFixed(1));
      }
      if (lbl) {
        lbl.setAttribute("x", c.x.toFixed(1));
        lbl.setAttribute("y", (c.y - 12).toFixed(1));
        lbl.textContent = `${this._draftCurve[CURVE_POINTS[idx].key]}°`;
      }
    });

    const inputs = this.shadowRoot.querySelectorAll(".pt-val");
    inputs.forEach((el, idx) => {
      const pt = CURVE_POINTS[idx];
      if (pt) el.textContent = `${this._draftCurve[pt.key]}°`;
    });

    const airTemp = numVal(this._st("air_temp"));
    const calcWater = interpolateCurve(airTemp, this._draftCurve);
    const calcEl = this.shadowRoot.querySelector(".calc-water-pill");
    if (calcEl && calcWater !== null) {
      calcEl.textContent = t(lang, "curve_target_pill", {
        t: fmtTemp(calcWater),
      });
    }
    const opDot = svg.querySelector(".op-target-dot");
    if (opDot && airTemp !== null && calcWater !== null) {
      opDot.setAttribute("cx", this._svgXForOutsideTemp(airTemp).toFixed(1));
      opDot.setAttribute("cy", this._svgYForWaterTemp(calcWater).toFixed(1));
    }
  }

  _bindEvents() {
    const root = this.shadowRoot;
    if (!root) return;

    root.querySelectorAll("[data-action]").forEach((el) => {
      el.addEventListener("click", (ev) => {
        ev.stopPropagation();
        const action = el.dataset.action;
        this._handleAction(action, el.dataset);
      });
    });

    const curveSelect = root.querySelector(".curve-select");
    if (curveSelect) {
      curveSelect.addEventListener("change", (ev) => {
        const eid = this._entities.equitherm_curve;
        if (eid) {
          this._callService("select", "select_option", {
            entity_id: eid,
            option: ev.target.value,
          });
        }
      });
    }

    const waterSlider = root.querySelector(".const-water-slider");
    if (waterSlider) {
      waterSlider.addEventListener("change", (ev) => {
        const eid = this._entities.water_setpoint;
        if (eid) {
          this._callService("number", "set_value", {
            entity_id: eid,
            value: Number(ev.target.value),
          });
        }
      });
    }

    const svg = root.querySelector(".curve-svg");
    if (svg) {
      svg.querySelectorAll(".curve-handle").forEach((handle) => {
        handle.addEventListener("pointerdown", (ev) => {
          if (this._isPending()) return;
          const idx = Number(handle.dataset.idx);
          if (!Number.isInteger(idx)) return;
          ev.preventDefault();
          handle.setPointerCapture(ev.pointerId);
          this._draggingIdx = idx;
          if (!this._draftCurve) {
            this._draftCurve = { ...this._readLiveCurve() };
          }
        });

        handle.addEventListener("pointermove", (ev) => {
          if (this._draggingIdx === null) return;
          const rect = svg.getBoundingClientRect();
          if (!rect.height) return;
          const viewY = ((ev.clientY - rect.top) / rect.height) * 210;
          const temp = Math.round(15 + ((178 - viewY) / (178 - 18)) * 40);
          const key = CURVE_POINTS[this._draggingIdx].key;
          const clamped = clamp(temp, 15, 55);
          if (this._draftCurve[key] !== clamped) {
            this._draftCurve[key] = clamped;
            this._updateCurveSvgInPlace();
          }
        });

        const endDrag = (ev) => {
          if (this._draggingIdx === null) return;
          try {
            handle.releasePointerCapture(ev.pointerId);
          } catch (_e) {
            // Ignore if capture was already released.
          }
          this._draggingIdx = null;
          this._lastSignature = null;
          this._render();
        };
        handle.addEventListener("pointerup", endDrag);
        handle.addEventListener("pointercancel", endDrag);
      });
    }

    const schedGrid = root.querySelector(".sched-grid");
    if (schedGrid) {
      const applyCell = (cell, value) => {
        if (!cell || !this._draftSchedule) return;
        const day = cell.dataset.day;
        const hour = Number(cell.dataset.hour);
        if (!day || !Number.isInteger(hour) || hour < 0 || hour > 23) return;
        if (this._draftSchedule[day][hour] === value) return;
        this._draftSchedule[day][hour] = value;
        cell.classList.toggle("is-day", value);
        cell.classList.toggle("is-night", !value);
      };

      const finishPaint = () => {
        if (this._schedPainting === null) return;
        this._schedPainting = null;
        window.removeEventListener("pointerup", finishPaint);
        window.removeEventListener("pointercancel", finishPaint);
        const live = this._readLiveSchedule();
        if (live && this._draftSchedule && this._schedulesEqual(this._draftSchedule, live)) {
          this._draftSchedule = null;
        }
        this._lastSignature = null;
        this._render();
      };

      schedGrid.addEventListener("pointerdown", (ev) => {
        if (this._isPending()) return;
        const cell = ev.target?.closest?.(".sched-cell");
        if (!cell) return;
        const live = this._readLiveSchedule();
        if (!live) return;
        ev.preventDefault();
        if (!this._draftSchedule) {
          this._draftSchedule = this._cloneSchedule(live);
        }
        const day = cell.dataset.day;
        const hour = Number(cell.dataset.hour);
        const nextVal = !this._draftSchedule[day][hour];
        this._schedPainting = { value: nextVal };
        applyCell(cell, nextVal);
        window.addEventListener("pointerup", finishPaint);
        window.addEventListener("pointercancel", finishPaint);
      });

      schedGrid.addEventListener("pointermove", (ev) => {
        if (this._schedPainting === null) return;
        const hit = this.shadowRoot?.elementFromPoint(ev.clientX, ev.clientY);
        const cell = hit?.closest?.(".sched-cell");
        if (cell) {
          applyCell(cell, this._schedPainting.value);
        }
      });
    }

    const chartSvg = root.querySelector(".history-svg");
    if (chartSvg) {
      chartSvg.addEventListener("pointermove", (ev) => {
        const rect = chartSvg.getBoundingClientRect();
        if (!rect.width) return;
        const viewX = ((ev.clientX - rect.left) / rect.width) * 460;
        this._hoverX = clamp(viewX, 38, 446);
        this._updateChartCrosshair();
      });
      chartSvg.addEventListener("pointerleave", () => {
        this._hoverX = null;
        this._updateChartCrosshair();
      });
    }
  }

  _updateChartCrosshair() {
    const svg = this.shadowRoot?.querySelector(".history-svg");
    const tooltip = this.shadowRoot?.querySelector(".history-tooltip");
    if (!svg || !tooltip || !this._historyData) return;
    const line = svg.querySelector(".crosshair-line");
    if (this._hoverX === null) {
      if (line) line.setAttribute("opacity", "0");
      tooltip.style.display = "none";
      return;
    }

    const lang = getLang(this._hass);
    const now = Date.now();
    const minT = now - 24 * 3600 * 1000;
    const ratio = (this._hoverX - 38) / (446 - 38);
    const targetT = minT + ratio * (now - minT);

    if (line) {
      line.setAttribute("x1", this._hoverX.toFixed(1));
      line.setAttribute("x2", this._hoverX.toFixed(1));
      line.setAttribute("opacity", "1");
    }

    const items = [];
    for (const meta of this._visibleSeriesMeta()) {
      if (this._hiddenSeries.has(meta.role)) continue;
      const pts = this._historyData[meta.role];
      if (!pts || !pts.length) continue;
      let nearest = pts[0];
      let bestDist = Math.abs(pts[0].t - targetT);
      for (let i = 1; i < pts.length; i += 1) {
        const d = Math.abs(pts[i].t - targetT);
        if (d < bestDist) {
          bestDist = d;
          nearest = pts[i];
        }
      }
      items.push(
        `<span style="color:${meta.color}">●</span> ${escapeHtml(t(lang, meta.labelKey))}: <b>${nearest.v.toFixed(1)}°C</b>`
      );
    }

    const timeStr = new Date(targetT).toLocaleTimeString(lang === "cs" ? "cs-CZ" : "en-GB", {
      hour: "2-digit",
      minute: "2-digit",
    });
    tooltip.innerHTML = `<span class="tt-time">${timeStr}</span> ${items.join(" · ")}`;
    tooltip.style.display = "flex";
  }

  _handleAction(action, dataset) {
    const lang = getLang(this._hass);
    const climateId = this._entities.climate;
    const climate = this._st("climate");
    const hpHash = climate?.attributes?.heat_pump_hash;

    if (action === "toggle-series") {
      const role = dataset.role;
      if (this._hiddenSeries.has(role)) this._hiddenSeries.delete(role);
      else this._hiddenSeries.add(role);
      this._lastSignature = null;
      this._render();
      return;
    }

    if (action === "refresh-history") {
      this._fetchHistory();
      return;
    }

    if (action === "toggle-schedule-panel") {
      this._scheduleOpen = !this._scheduleOpen;
      this._lastSignature = null;
      this._render();
      return;
    }

    if (action === "sched-copy-weekdays") {
      if (this._isPending()) return;
      const base = this._draftSchedule || this._readLiveSchedule();
      if (!base) return;
      const next = this._cloneSchedule(base);
      for (const k of ["tuesday", "wednesday", "thursday", "friday"]) {
        next[k] = [...next.monday];
      }
      this._draftSchedule = next;
      this._lastSignature = null;
      this._render();
      return;
    }

    if (action === "sched-copy-weekend") {
      if (this._isPending()) return;
      const base = this._draftSchedule || this._readLiveSchedule();
      if (!base) return;
      const next = this._cloneSchedule(base);
      next.sunday = [...next.saturday];
      this._draftSchedule = next;
      this._lastSignature = null;
      this._render();
      return;
    }

    if (action === "sched-reset") {
      this._draftSchedule = null;
      this._lastSignature = null;
      this._render();
      return;
    }

    if (action === "sched-save") {
      if (!this._draftSchedule || this._isPending()) return;
      const payload = {};
      if (hpHash) payload.heat_pump_hash = hpHash;
      for (const d of SCHEDULE_DAYS) {
        payload[d.key] = this._draftSchedule[d.key].map(Boolean);
      }
      this._callService("tngair", "set_thermostat_schedule", payload);
      return;
    }

    if (action === "curve-step") {
      if (this._isPending()) return;
      if (!this._draftCurve) this._draftCurve = { ...this._readLiveCurve() };
      const key = dataset.key;
      const delta = Number(dataset.delta);
      this._draftCurve[key] = clamp(Number(this._draftCurve[key]) + delta, 15, 55);
      this._lastSignature = null;
      this._render();
      return;
    }

    if (action === "curve-reset") {
      this._draftCurve = null;
      this._lastSignature = null;
      this._render();
      return;
    }

    if (action === "curve-save") {
      if (!this._draftCurve || this._isPending()) return;
      const payload = { equit_curve: "custom" };
      if (hpHash) payload.heat_pump_hash = hpHash;
      for (const pt of CURVE_POINTS) {
        payload[pt.svcKey] = Number(this._draftCurve[pt.key]);
      }
      this._callService("tngair", "set_equitherm_curve", payload);
      return;
    }

    if (action === "apply-learned-curve") {
      if (this._isPending()) return;
      const payload = hpHash ? { heat_pump_hash: hpHash } : {};
      this._callService("tngair", "apply_learned_curve", payload);
      return;
    }

    if (this._isPending()) {
      this._showToast(t(lang, "pending_toast"));
      return;
    }

    switch (action) {
      case "temp-step": {
        if (!climateId || !climate) break;
        const cur = Number(climate.attributes?.temperature);
        if (!Number.isFinite(cur)) break;
        const next = clamp(Math.round((cur + Number(dataset.delta)) * 2) / 2, 5, 35);
        this._callService("climate", "set_temperature", {
          entity_id: climateId,
          temperature: next,
        });
        break;
      }
      case "toggle-hvac": {
        if (!climateId || !climate) break;
        const nextMode = climate.state === "off" ? "heat" : "off";
        this._callService("climate", "set_hvac_mode", {
          entity_id: climateId,
          hvac_mode: nextMode,
        });
        break;
      }
      case "set-preset": {
        if (!climateId) break;
        this._callService("climate", "set_preset_mode", {
          entity_id: climateId,
          preset_mode: dataset.preset,
        });
        break;
      }
      case "vacation-temp-step": {
        const eid = this._entities.vacation_temp;
        const cur = numVal(this._st("vacation_temp")) ?? 16;
        if (!eid) break;
        const next = clamp(Math.round((cur + Number(dataset.delta)) * 2) / 2, 10, 25);
        this._callService("number", "set_value", { entity_id: eid, value: next });
        break;
      }
      case "toggle-switch": {
        const eid = this._entities[dataset.role];
        if (eid) this._callService("switch", "toggle", { entity_id: eid });
        break;
      }
      case "toggle-equitherm": {
        const eid = this._entities.heating_mode;
        const st = this._st("heating_mode");
        if (!eid || !st) break;
        const next = st.state === "equitherm" ? "constant" : "equitherm";
        this._callService("select", "select_option", { entity_id: eid, option: next });
        break;
      }
      case "number-step": {
        const eid = this._entities[dataset.role];
        const st = this._st(dataset.role);
        const cur = numVal(st);
        if (!eid || cur === null) break;
        const min = Number(st.attributes?.min ?? 15);
        const max = Number(st.attributes?.max ?? 60);
        const step = Number(st.attributes?.step ?? 1) || 1;
        const raw = cur + Number(dataset.delta);
        const snapped = Math.round(raw / step) * step;
        const next = clamp(Number(snapped.toFixed(2)), min, max);
        this._callService("number", "set_value", { entity_id: eid, value: next });
        break;
      }
      default:
        break;
    }
  }

  _renderSchematic(data, lang) {
    const {
      airTemp,
      roomTemp,
      targetTemp,
      waterTemp,
      outletWaterTemp,
      returnWaterTemp,
      refrigerantTemp,
      deltaT,
      waterSetpoint,
      eqTargetWater,
      boilerTemp,
      boilerSetpoint,
      accTemp,
      heatingActive,
      boilerActive,
      isEquitherm,
      hasCompressorInfo,
      isCompressorRunning,
      compFreq,
      heatingBoilerNow,
      hasHardwareHousePump,
      hardwareHousePump,
      defrostActive,
    } = data;

    const fanActive = hasCompressorInfo
      ? isCompressorRunning
      : heatingActive || boilerActive;
    const boilerFlowActive =
      (hasCompressorInfo ? isCompressorRunning : true) && heatingBoilerNow && !defrostActive;
    const accFlowActive = defrostActive
      ? false
      : hasCompressorInfo
        ? isCompressorRunning && heatingActive && !boilerFlowActive
        : heatingActive;
    const houseFlowActive = hasHardwareHousePump
      ? heatingActive && hardwareHousePump
      : hasCompressorInfo
        ? heatingActive &&
          (roomTemp === null || targetTemp === null || roomTemp < targetTemp + 0.1)
        : heatingActive;

    const inactiveStroke = "var(--divider-color, #475569)";
    const refrigerantStroke = defrostActive
      ? "#38bdf8"
      : fanActive
        ? "#22c55e"
        : inactiveStroke;
    const indoorOutStroke = defrostActive
      ? "#38bdf8"
      : boilerFlowActive
        ? "#38bdf8"
        : accFlowActive
          ? "#f97316"
          : inactiveStroke;
    const indoorBoxCls = defrostActive
      ? "sch-defrost"
      : boilerFlowActive
        ? "sch-boiler-on"
        : accFlowActive
          ? "sch-heat-on"
          : fanActive
            ? "sch-active"
            : "";
    const heatStroke = accFlowActive ? "#f97316" : inactiveStroke;
    const houseStroke = houseFlowActive ? "#f97316" : inactiveStroke;
    const boilerStroke = boilerFlowActive ? "#38bdf8" : inactiveStroke;

    const effectiveTargetWater =
      eqTargetWater ?? interpolateCurve(airTemp, this._readLiveCurve());
    const accSubtitle = isEquitherm
      ? `${t(lang, "sch_eq_target")}: ${fmtTemp(effectiveTargetWater)}`
      : `${t(lang, "sch_water_target")}: ${fmtTemp(waterSetpoint ?? waterTemp, 0)}`;

    const compUnit = this._st("compressor_freq")?.attributes?.unit_of_measurement || "";
    const compText = compUnit ? `${compFreq ?? 1} ${compUnit}` : `${compFreq ?? 1}`;
    const compBadge = hasCompressorInfo
      ? defrostActive
        ? t(lang, "sch_defrost", { f: compText })
        : isCompressorRunning
          ? t(lang, "sch_comp_run", { f: compText })
          : t(lang, "sch_comp_idle")
      : "";

    const indoorOutVal = outletWaterTemp ?? waterTemp;
    const indoorSubtitle =
      returnWaterTemp !== null && deltaT !== null
        ? t(lang, "sch_water_ret_dt", {
            t: fmtTemp(returnWaterTemp),
            dt: `${deltaT.toFixed(1)} °C`,
          })
        : returnWaterTemp !== null
          ? t(lang, "sch_water_ret", { t: fmtTemp(returnWaterTemp) })
          : "";

    const refFlowCls = defrostActive ? "flow-line-rev" : fanActive ? "flow-line" : "";
    const indoorOutFlowCls = defrostActive
      ? "flow-line-rev"
      : boilerFlowActive || accFlowActive
        ? "flow-line"
        : "";
    const refValCls = defrostActive
      ? "sch-defrost-lbl"
      : fanActive
        ? "sch-comp-on"
        : "";

    return `
      <div class="schematic-wrap">
        <svg viewBox="0 0 460 194" class="schematic-svg" aria-label="${escapeHtml(t(lang, "sch_aria"))}">
          <!-- Left-top: Outdoor unit -->
          <rect x="6" y="8" width="144" height="72" rx="12" class="sch-box ${defrostActive ? "sch-defrost" : fanActive ? "sch-active" : ""}" />
          <circle cx="30" cy="44" r="15" class="sch-fan-ring" />
          <g class="sch-fan ${fanActive ? "spinning" : ""} ${defrostActive ? "is-defrost" : ""}" style="transform-origin: 30px 44px">
            <path d="M30 44 C25 34, 35 32, 30 44 C40 39, 42 49, 30 44 C35 54, 25 56, 30 44 C20 49, 18 39, 30 44 Z" fill="currentColor" />
          </g>
          <text x="98" y="25" class="sch-lbl">${escapeHtml(t(lang, "sch_outside"))}</text>
          <text x="98" y="46" class="sch-val-lg">${fmtTemp(airTemp)}</text>
          ${compBadge ? `<text x="98" y="65" class="sch-sub ${defrostActive ? "sch-defrost-lbl" : fanActive ? "sch-comp-on" : ""}">${escapeHtml(compBadge)}</text>` : ""}

          <!-- Vertical refrigerant pipe: Outdoor -> Indoor -->
          <line x1="78" y1="80" x2="78" y2="114" stroke="${refrigerantStroke}" stroke-width="3" class="${refFlowCls}" />
          <text x="42" y="100" class="sch-valve-lbl">${escapeHtml(t(lang, "sch_refrigerant"))}</text>
          ${
            refrigerantTemp !== null
              ? `<text x="112" y="101" class="sch-pipe-val ${refValCls}">${fmtTemp(refrigerantTemp)}</text>`
              : ""
          }

          <!-- Left-bottom: Indoor unit (heat exchanger) -->
          <rect x="6" y="114" width="144" height="72" rx="12" class="sch-box ${indoorBoxCls}" />
          <text x="78" y="131" class="sch-lbl">${escapeHtml(t(lang, "sch_indoor"))}</text>
          <text x="78" y="152" class="sch-val">${escapeHtml(t(lang, "sch_water_out", { t: fmtTemp(indoorOutVal) }))}</text>
          ${indoorSubtitle ? `<text x="78" y="171" class="sch-sub">${escapeHtml(indoorSubtitle)}</text>` : ""}

          <!-- Water pipe: Indoor unit -> 3-way valve -->
          <path d="M150 150 L184 150 L184 114" fill="none" stroke="${indoorOutStroke}" stroke-width="3" class="${indoorOutFlowCls}" />

          <!-- 3-way valve -->
          <circle cx="184" cy="98" r="16" class="sch-box sch-valve" />
          <path d="M184 110 L184 98" stroke="${indoorOutStroke}" stroke-width="2.5" stroke-linecap="round" />
          <path d="M184 98 L184 86" stroke="${heatStroke}" stroke-width="2.5" stroke-linecap="round" />
          <path d="M184 98 L196 98" stroke="${boilerStroke}" stroke-width="2.5" stroke-linecap="round" />
          <circle cx="184" cy="98" r="2.8" fill="var(--primary-text-color, #e2e8f0)" />
          <text x="184" y="75" class="sch-valve-lbl">${escapeHtml(t(lang, "sch_valve"))}</text>

          <!-- Upper branch: 3-way valve -> Accumulation -->
          <path d="M184 82 L184 44 L220 44" fill="none" stroke="${heatStroke}" stroke-width="3" class="${accFlowActive ? "flow-line" : ""}" />
          <rect x="220" y="8" width="114" height="72" rx="12" class="sch-box ${accFlowActive ? "sch-heat-on" : ""}" />
          <text x="277" y="25" class="sch-lbl">${escapeHtml(t(lang, "sch_acc"))}</text>
          <text x="277" y="47" class="sch-val-lg">${fmtTemp(accTemp)}</text>
          <text x="277" y="66" class="sch-sub">${escapeHtml(accSubtitle)}</text>

          <!-- Pipe: Accumulation -> House / Heating -->
          <line x1="334" y1="44" x2="356" y2="44" stroke="${houseStroke}" stroke-width="3" class="${houseFlowActive ? "flow-line" : ""}" />
          <rect x="356" y="8" width="98" height="72" rx="12" class="sch-box ${houseFlowActive ? "sch-heat-on" : ""}" />
          <text x="405" y="25" class="sch-lbl">${escapeHtml(t(lang, "sch_house"))}</text>
          <text x="405" y="47" class="sch-val-lg">${fmtTemp(roomTemp)}</text>
          <text x="405" y="66" class="sch-sub">${escapeHtml(t(lang, "sch_target"))}: ${fmtTemp(targetTemp)}</text>

          <!-- Lower branch: 3-way valve -> Boiler -->
          <path d="M200 98 L208 98 L208 150 L220 150" fill="none" stroke="${boilerStroke}" stroke-width="3" class="${boilerFlowActive ? "flow-line" : ""}" />
          <rect x="220" y="114" width="114" height="72" rx="12" class="sch-box ${boilerFlowActive ? "sch-boiler-on" : ""}" />
          <text x="277" y="131" class="sch-lbl">${escapeHtml(t(lang, "sch_boiler"))}</text>
          <text x="277" y="153" class="sch-val-lg">${fmtTemp(boilerTemp)}</text>
          <text x="277" y="172" class="sch-sub">${escapeHtml(t(lang, "sch_target"))}: ${fmtTemp(boilerSetpoint, 0)}</text>
        </svg>
      </div>
    `;
  }

  _renderCurveEditor(data, lang) {
    const curve = this._activeCurve();
    const liveCurve = this._readLiveCurve();
    const isDirty = CURVE_POINTS.some(
      (p) => Number(curve[p.key]) !== Number(liveCurve[p.key])
    );
    const { airTemp, accTemp } = data;
    const calcWater = interpolateCurve(airTemp, curve);
    const curveSelect = this._st("equitherm_curve")?.state || "custom";
    const pending = this._isPending();
    const adaptiveSw = this._st("adaptive_sw");
    const adaptiveOn = adaptiveSw?.state === "on";
    const adaptiveOffSt = this._st("adaptive_offset");
    const adaptiveAttrs = adaptiveOffSt?.attributes || {};
    const adaptiveStatus = adaptiveAttrs.status || (adaptiveOn ? "active" : "disabled");
    const adaptiveOffset = Number(adaptiveOffSt?.state ?? adaptiveAttrs.applied_offset ?? 0);
    const baselineCurve = adaptiveOn
      ? adaptiveAttrs.baseline_curve || adaptiveSw?.attributes?.baseline_curve || null
      : null;

    let baselineLinePts = "";
    if (baselineCurve && CURVE_POINTS.every((p) => Number.isFinite(Number(baselineCurve[p.key])))) {
      baselineLinePts = CURVE_POINTS.map((p, idx) =>
        this._svgCoordsForPoint(idx, Number(baselineCurve[p.key]))
      )
        .map((c) => `${c.x.toFixed(1)},${c.y.toFixed(1)}`)
        .join(" ");
    }

    let adaptiveBarHtml = "";
    if (adaptiveOn) {
      const fmtSigned = (v, digits = 1) => {
        const n = Number(v || 0);
        return `${n >= 0 ? "+" : ""}${n.toFixed(digits)}`;
      };
      let detail = "";
      if (adaptiveStatus === "paused_boiler") detail = t(lang, "adaptive_paused_boiler");
      else if (adaptiveStatus === "paused_defrost") detail = t(lang, "adaptive_paused_defrost");
      else if (adaptiveStatus === "paused_vacation") detail = t(lang, "adaptive_paused_vacation");
      else if (adaptiveStatus === "paused_off") detail = t(lang, "adaptive_paused_off");
      else {
        const parts = [];
        const piSum = Number(adaptiveAttrs.p_term || 0) + Number(adaptiveAttrs.i_term || 0);
        if (Math.abs(piSum) >= 0.05) parts.push(`${t(lang, "adaptive_pi")} ${fmtSigned(piSum)}`);
        if (Math.abs(Number(adaptiveAttrs.humidity_term || 0)) >= 0.05)
          parts.push(`${t(lang, "adaptive_rh")} ${fmtSigned(adaptiveAttrs.humidity_term)}`);
        if (Math.abs(Number(adaptiveAttrs.weather_term || 0)) >= 0.05)
          parts.push(`${t(lang, "adaptive_weather")} ${fmtSigned(adaptiveAttrs.weather_term)}`);
        if (Math.abs(Number(adaptiveAttrs.forecast_term || 0)) >= 0.05)
          parts.push(`${t(lang, "adaptive_forecast")} ${fmtSigned(adaptiveAttrs.forecast_term)}`);
        if (Math.abs(Number(adaptiveAttrs.learned_term || 0)) >= 0.05)
          parts.push(`${t(lang, "adaptive_learned")} ${fmtSigned(adaptiveAttrs.learned_term)}`);
        if (Math.abs(Number(adaptiveAttrs.energy_term || 0)) >= 0.05)
          parts.push(`${t(lang, "adaptive_energy")} ${fmtSigned(adaptiveAttrs.energy_term)}`);
        const bCount = Number(adaptiveAttrs.learned_buckets_count || 0);
        if (bCount > 0) parts.push(t(lang, "adaptive_buckets", { n: bCount }));
        detail = parts.join(" · ");
      }
      const offBadge = `${adaptiveOffset >= 0 ? "+" : ""}${Math.round(adaptiveOffset)} °C`;
      adaptiveBarHtml = `
        <div class="adaptive-bar">
          <span class="adaptive-badge">${escapeHtml(t(lang, "adaptive_label"))} ${escapeHtml(offBadge)}</span>
          ${detail ? `<span class="adaptive-detail">${escapeHtml(detail)}</span>` : ""}
        </div>
      `;
    }

    const recCurve = adaptiveAttrs.recommended_curve;
    const calibrateBarHtml =
      recCurve && CURVE_POINTS.every((p) => Number.isFinite(Number(recCurve[p.key])))
        ? `
        <div class="calibrate-bar">
          <span class="calibrate-text">${escapeHtml(
            t(lang, "calibrate_title", {
              curve: CURVE_POINTS.map((p) => `${recCurve[p.key]}°`).join(" / "),
            })
          )}</span>
          <button class="btn btn-primary btn-sm" data-action="apply-learned-curve" ${pending ? "disabled" : ""}>${escapeHtml(
            t(lang, "calibrate_apply")
          )}</button>
        </div>
      `
        : "";

    const coords = CURVE_POINTS.map((p, idx) =>
      this._svgCoordsForPoint(idx, curve[p.key])
    );
    const linePts = coords.map((c) => `${c.x.toFixed(1)},${c.y.toFixed(1)}`).join(" ");
    const areaPts = `${coords[0].x.toFixed(1)},178 ${linePts} ${coords[coords.length - 1].x.toFixed(1)},178`;

    const yTicks = [20, 30, 40, 50];
    const opX = airTemp !== null ? this._svgXForOutsideTemp(airTemp) : null;
    const opTargetY = calcWater !== null ? this._svgYForWaterTemp(calcWater) : null;
    const opAccY = accTemp !== null ? this._svgYForWaterTemp(accTemp) : null;

    return `
      <div class="section">
        <div class="section-head">
          <div class="section-title">${escapeHtml(t(lang, "curve_title"))}</div>
          <div class="curve-head-right">
            <span class="pill pill-soft calc-water-pill">${escapeHtml(t(lang, "curve_target_pill", { t: fmtTemp(calcWater) }))}</span>
            ${
              this._entities.equitherm_curve
                ? `<select class="curve-select" ${pending ? "disabled" : ""}>
                    ${CURVE_OPTION_KEYS.map(
                      (o) =>
                        `<option value="${o.value}" ${curveSelect === o.value ? "selected" : ""}>${escapeHtml(t(lang, o.labelKey))}</option>`
                    ).join("")}
                   </select>`
                : ""
            }
          </div>
        </div>

        ${adaptiveBarHtml}
        ${calibrateBarHtml}

        <svg viewBox="0 0 460 210" class="curve-svg ${pending ? "is-disabled" : ""}">
          <defs>
            <linearGradient id="eqGrad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stop-color="#f97316" stop-opacity="0.34" />
              <stop offset="100%" stop-color="#f97316" stop-opacity="0.02" />
            </linearGradient>
          </defs>

          ${yTicks
            .map((tick) => {
              const y = this._svgYForWaterTemp(tick);
              return `
                <line x1="42" y1="${y}" x2="436" y2="${y}" class="grid-line" />
                <text x="34" y="${y + 4}" class="axis-lbl axis-y">${tick}°</text>
              `;
            })
            .join("")}

          ${CURVE_POINTS.map((p, idx) => {
            const c = coords[idx];
            return `
              <line x1="${c.x}" y1="18" x2="${c.x}" y2="178" class="grid-line" />
              <text x="${c.x}" y="198" class="axis-lbl axis-x">${p.label}</text>
            `;
          }).join("")}

          <polygon points="${areaPts}" fill="url(#eqGrad)" class="curve-area" />
          ${
            baselineLinePts
              ? `<polyline points="${baselineLinePts}" fill="none" stroke="var(--secondary-text-color, #94a3b8)" stroke-width="1.8" stroke-dasharray="5 4" opacity="0.7" />`
              : ""
          }
          <polyline points="${linePts}" fill="none" stroke="#f97316" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" class="curve-line" />

          ${
            opX !== null
              ? `<line x1="${opX.toFixed(1)}" y1="18" x2="${opX.toFixed(1)}" y2="178" class="op-guide" />`
              : ""
          }
          ${
            opX !== null && opAccY !== null
              ? `<circle cx="${opX.toFixed(1)}" cy="${opAccY.toFixed(1)}" r="5" class="op-actual-dot" />`
              : ""
          }
          ${
            opX !== null && opTargetY !== null
              ? `<circle cx="${opX.toFixed(1)}" cy="${opTargetY.toFixed(1)}" r="6" class="op-target-dot" />`
              : ""
          }

          ${coords
            .map(
              (c, idx) => `
              <g class="curve-handle" data-idx="${idx}">
                <circle class="handle-hit" cx="${c.x.toFixed(1)}" cy="${c.y.toFixed(1)}" r="18" fill="transparent" />
                <circle class="handle-dot" cx="${c.x.toFixed(1)}" cy="${c.y.toFixed(1)}" r="7" />
                <text class="handle-val" x="${c.x.toFixed(1)}" y="${(c.y - 12).toFixed(1)}">${curve[CURVE_POINTS[idx].key]}°</text>
              </g>
            `
            )
            .join("")}
        </svg>

        <div class="curve-points-grid">
          ${CURVE_POINTS.map(
            (p) => `
            <div class="pt-box">
              <div class="pt-lbl">${p.label}</div>
              <div class="pt-ctrl">
                <button class="mini-btn" data-action="curve-step" data-key="${p.key}" data-delta="-1" ${pending ? "disabled" : ""}>−</button>
                <span class="pt-val">${curve[p.key]}°</span>
                <button class="mini-btn" data-action="curve-step" data-key="${p.key}" data-delta="1" ${pending ? "disabled" : ""}>+</button>
              </div>
            </div>
          `
          ).join("")}
        </div>

        ${
          isDirty
            ? `
            <div class="save-bar">
              <span>${escapeHtml(t(lang, "curve_unsaved"))}</span>
              <div class="save-actions">
                <button class="btn btn-ghost" data-action="curve-reset">${escapeHtml(t(lang, "cancel"))}</button>
                <button class="btn btn-primary" data-action="curve-save" ${pending ? "disabled" : ""}>${escapeHtml(t(lang, "save_curve"))}</button>
              </div>
            </div>
          `
            : ""
        }
      </div>
    `;
  }

  _renderHistoryChart(isEquitherm, lang) {
    const history = this._historyData || {};
    const visibleMeta = this._visibleSeriesMeta(isEquitherm);
    const now = Date.now();
    const minT = now - 24 * 3600 * 1000;

    let minV = Infinity;
    let maxV = -Infinity;
    for (const meta of visibleMeta) {
      if (this._hiddenSeries.has(meta.role)) continue;
      for (const pt of history[meta.role] || []) {
        if (pt.v < minV) minV = pt.v;
        if (pt.v > maxV) maxV = pt.v;
      }
    }
    if (!Number.isFinite(minV) || !Number.isFinite(maxV)) {
      minV = 0;
      maxV = 50;
    } else if (maxV - minV < 6) {
      minV = Math.floor(minV - 3);
      maxV = Math.ceil(maxV + 3);
    } else {
      minV = Math.floor(minV - 2);
      maxV = Math.ceil(maxV + 2);
    }

    const left = 38;
    const right = 446;
    const top = 12;
    const bottom = 136;

    const mapX = (ts) => left + ((ts - minT) / (now - minT)) * (right - left);
    const mapY = (v) => bottom - ((v - minV) / (maxV - minV)) * (bottom - top);

    const yGrid = [minV, Math.round((minV + maxV) / 2), maxV];
    const timeLabels = [-24, -18, -12, -6, 0].map((h) => {
      const ts = now + h * 3600 * 1000;
      const lbl =
        h === 0
          ? t(lang, "now")
          : new Date(ts).toLocaleTimeString(lang === "cs" ? "cs-CZ" : "en-GB", {
              hour: "2-digit",
              minute: "2-digit",
            });
      return { x: mapX(ts), lbl };
    });

    const paths = visibleMeta
      .map((meta) => {
        if (this._hiddenSeries.has(meta.role)) return "";
        const pts = history[meta.role];
        if (!pts || pts.length < 2) return "";
        const poly = pts
          .map((p) => `${mapX(p.t).toFixed(1)},${mapY(p.v).toFixed(1)}`)
          .join(" ");
        return `<polyline points="${poly}" fill="none" stroke="${meta.color}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" />`;
      })
      .join("");

    return `
      <div class="section">
        <div class="section-head">
          <div class="section-title">${escapeHtml(t(lang, "history_title"))}</div>
          <button class="icon-btn" title="${escapeHtml(t(lang, "refresh"))}" data-action="refresh-history">↻</button>
        </div>

        <div class="legend-row">
          ${visibleMeta
            .filter((m) => this._entities[m.role])
            .map((m) => {
              const hidden = this._hiddenSeries.has(m.role);
              return `
                <button class="legend-chip ${hidden ? "is-hidden" : ""}" data-action="toggle-series" data-role="${m.role}">
                  <span class="dot" style="background:${m.color}"></span>
                  ${escapeHtml(t(lang, m.labelKey))}
                </button>
              `;
            })
            .join("")}
        </div>

        <div class="history-tooltip" style="display:none"></div>

        <svg viewBox="0 0 460 156" class="history-svg">
          ${yGrid
            .map((val) => {
              const y = mapY(val);
              return `
                <line x1="${left}" y1="${y}" x2="${right}" y2="${y}" class="grid-line" />
                <text x="32" y="${y + 4}" class="axis-lbl axis-y">${val}°</text>
              `;
            })
            .join("")}
          ${timeLabels
            .map(
              (tl) => `<text x="${tl.x.toFixed(1)}" y="151" class="axis-lbl axis-x">${escapeHtml(tl.lbl)}</text>`
            )
            .join("")}
          ${paths}
          <line x1="0" y1="${top}" x2="0" y2="${bottom}" class="crosshair-line" opacity="0" />
        </svg>
      </div>
    `;
  }

  _renderEnergyPanel(lang) {
    const enSw = this._st("energy_sw");
    if (!enSw || enSw.state !== "on") return "";
    const enSt = this._st("energy_state");
    const mode = enSt?.state || "normal";
    if (mode === "disabled") return "";
    const a = enSt?.attributes || {};

    const titleKey = `energy_title_${mode}`;
    const title = t(lang, I18N[lang]?.[titleKey] ? titleKey : "energy_title_normal");

    const fmtSigned = (v) => {
      const n = Number(v || 0);
      return `${n >= 0 ? "+" : ""}${n.toFixed(1)}`;
    };

    let subtitle = "";
    const targetB = a.target_boiler_temp ?? a.eco_boiler_temp ?? "—";
    if (mode === "solar_deferral") {
      subtitle = t(lang, "energy_sub_deferral", {
        t: targetB,
        h: a.defer_fallback_hour ?? 11,
      });
    } else if (mode === "night_dhw_eco") {
      subtitle = t(lang, "energy_sub_night_dhw", {
        t: targetB,
        time: a.night_dhw_end_time ?? `${a.night_dhw_end_hour ?? 5}:00`,
      });
    } else if (mode === "solar_surplus") {
      subtitle = t(lang, "energy_sub_surplus", {
        t: targetB,
        off: fmtSigned(a.heating_offset),
      });
    } else if (mode === "high_tariff") {
      subtitle = t(lang, "energy_sub_vt", {
        off: fmtSigned(a.heating_offset),
        t: targetB,
      });
    } else if (mode === "vt_battery_bypass") {
      subtitle = t(lang, "energy_sub_vt_bypass", {
        soc: a.vt_battery_bypass_soc ?? 60,
      });
    } else if (mode === "pre_high_tariff") {
      subtitle = t(lang, "energy_sub_pre_vt", {
        off: fmtSigned(a.heating_offset),
      });
    } else if (mode === "midday_cop_boost") {
      subtitle = t(lang, "energy_sub_midday", {
        t: targetB,
      });
    } else if (mode === "legionella") {
      subtitle = t(lang, "energy_sub_legionella", { t: targetB });
    } else if (mode === "summer_standby") {
      subtitle = t(lang, "energy_sub_summer_standby", {
        avg:
          a.outdoor_avg_24h !== null && a.outdoor_avg_24h !== undefined
            ? Number(a.outdoor_avg_24h).toFixed(1)
            : "—",
      });
    }

    const tariffPill = a.hdo_configured
      ? `<span class="energy-pill ${a.is_high_tariff ? "is-vt" : "is-nt"}">${escapeHtml(
          t(lang, a.is_high_tariff ? "energy_tariff_vt" : "energy_tariff_nt")
        )}</span>`
      : "";

    const metaPills = [];
    if (a.defer_enabled && a.sunny_day_expected !== null && a.sunny_day_expected !== undefined) {
      if (a.sunny_day_expected) {
        metaPills.push(
          mode === "solar_deferral"
            ? t(lang, "energy_fc_sunny_now")
            : t(lang, "energy_fc_sunny", { h: a.defer_start_hour ?? 22 })
        );
      } else {
        metaPills.push(t(lang, "energy_fc_cloudy"));
      }
    }
    if (a.grid_export_w !== null && a.grid_export_w !== undefined) {
      const gw = Math.round(Number(a.grid_export_w));
      metaPills.push(
        gw >= 0
          ? t(lang, "energy_export", { w: gw })
          : t(lang, "energy_import", { w: Math.abs(gw) })
      );
    }
    if (a.pv_power_w !== null && a.pv_power_w !== undefined && Number(a.pv_power_w) > 0) {
      metaPills.push(t(lang, "energy_pv", { w: Math.round(Number(a.pv_power_w)) }));
    }
    if (a.battery_soc !== null && a.battery_soc !== undefined) {
      metaPills.push(t(lang, "energy_bat", { soc: Math.round(Number(a.battery_soc)) }));
    }
    if (a.night_dhw_enabled && a.night_dhw_window_weekday) {
      const srcKey =
        a.night_dhw_mode === "manual"
          ? "energy_night_src_manual"
          : a.night_dhw_learned
            ? "energy_night_src_learned"
            : "energy_night_src_default";
      const src = t(lang, srcKey);
      if (
        a.night_dhw_window_weekend &&
        a.night_dhw_window_weekend !== a.night_dhw_window_weekday
      ) {
        metaPills.push(
          t(lang, "energy_tag_night_dhw_split", {
            wk: a.night_dhw_window_weekday,
            we: a.night_dhw_window_weekend,
            src,
          })
        );
      } else {
        metaPills.push(
          t(lang, "energy_tag_night_dhw_same", {
            wk: a.night_dhw_window_weekday,
            src,
          })
        );
      }
    }
    if (Array.isArray(a.midday_dynamic_hours) && a.midday_dynamic_hours.length > 0) {
      metaPills.push(
        t(lang, "energy_tag_midday_hrs", {
          hrs: a.midday_dynamic_hours.map((h) => `${h}:00`).join(", "),
        })
      );
    }
    if (
      a.pv_forecast_target_kwh !== null &&
      a.pv_forecast_target_kwh !== undefined
    ) {
      metaPills.push(
        t(lang, "energy_tag_pv_fc", {
          tot: Number(a.pv_forecast_target_kwh).toFixed(1),
          net: Number(a.pv_forecast_net_kwh ?? a.pv_forecast_target_kwh).toFixed(1),
        })
      );
    }
    if (a.paused_boiler) {
      metaPills.push(t(lang, "energy_tag_boiler_paused"));
    }
    if (a.paused_heating) {
      metaPills.push(t(lang, "energy_tag_heating_paused"));
    } else if (a.vt_pause_blocked_reason === "outdoor_cold") {
      metaPills.push(t(lang, "energy_tag_vt_guard_outdoor"));
    } else if (a.vt_pause_blocked_reason === "room_drop") {
      metaPills.push(t(lang, "energy_tag_vt_guard_room"));
    }

    const boxCls =
      mode === "solar_surplus" || mode === "vt_battery_bypass" || mode === "midday_cop_boost"
        ? "is-solar"
        : mode === "high_tariff"
          ? "is-vt"
          : mode === "solar_deferral" || mode === "pre_high_tariff" || mode === "night_dhw_eco"
            ? "is-defer"
            : "";

    return `
      <div class="energy-box ${boxCls}">
        <div class="energy-head">
          <div class="energy-title">${escapeHtml(title)}</div>
          ${tariffPill}
        </div>
        ${subtitle ? `<div class="energy-sub">${escapeHtml(subtitle)}</div>` : ""}
        ${
          metaPills.length
            ? `<div class="energy-meta">${metaPills
                .map((p) => `<span class="energy-tag">${escapeHtml(p)}</span>`)
                .join("")}</div>`
            : ""
        }
      </div>
    `;
  }

  _renderScheduleEditor(lang, pending, climate, presetMode) {
    const liveSched = this._readLiveSchedule();
    if (!liveSched) return "";
    const sched = this._draftSchedule || liveSched;
    const dirty = this._draftSchedule !== null;
    const expanded = this._scheduleOpen || dirty;
    const isActive = presetMode === "schedule" || this._st("schedule_sw")?.state === "on";

    const dayTemp = climate?.attributes?.day_temperature ?? climate?.attributes?.temperature ?? null;
    const nightTemp = numVal(this._st("night_temp")) ?? climate?.attributes?.night_temperature ?? null;

    const now = new Date();
    const jsDay = now.getDay(); // 0=Sun..6=Sat
    const nowDayIdx = jsDay === 0 ? 6 : jsDay - 1;
    const nowHour = now.getHours();

    if (!expanded) {
      return `
        <div class="section">
          <div class="section-head">
            <div class="section-title-group">
              <div class="section-title">${escapeHtml(t(lang, "sched_title"))}</div>
              ${isActive ? `<span class="mini-pill pill-active">${escapeHtml(t(lang, "sched_active"))}</span>` : ""}
            </div>
            <button class="btn btn-ghost btn-sm" data-action="toggle-schedule-panel">${escapeHtml(t(lang, "sched_edit"))} ▾</button>
          </div>
        </div>
      `;
    }

    const hourHeaders = Array.from({ length: 24 }, (_, h) =>
      h % 3 === 0 ? `<span class="sched-hr">${h}</span>` : `<span class="sched-hr"></span>`
    ).join("");

    const rowsHtml = SCHEDULE_DAYS.map((d, dIdx) => {
      const cells = sched[d.key]
        .map((isDay, h) => {
          const isNow = dIdx === nowDayIdx && h === nowHour;
          const lbl = `${d[lang]} ${String(h).padStart(2, "0")}:00 · ${t(lang, isDay ? "sched_day" : "sched_night")}`;
          return `<div class="sched-cell ${isDay ? "is-day" : "is-night"} ${isNow ? "is-now" : ""}" data-day="${d.key}" data-hour="${h}" title="${escapeHtml(lbl)}"></div>`;
        })
        .join("");
      return `
        <div class="sched-row">
          <span class="sched-day-lbl ${dIdx === nowDayIdx ? "is-today" : ""}">${escapeHtml(d[lang])}</span>
          <div class="sched-cells">${cells}</div>
        </div>
      `;
    }).join("");

    return `
      <div class="section ${pending ? "is-disabled" : ""}">
        <div class="section-head">
          <div class="section-title-group">
            <div class="section-title">${escapeHtml(t(lang, "sched_title"))}</div>
            ${isActive ? `<span class="mini-pill pill-active">${escapeHtml(t(lang, "sched_active"))}</span>` : ""}
          </div>
          <button class="btn btn-ghost btn-sm" data-action="toggle-schedule-panel">${escapeHtml(t(lang, "sched_hide"))} ▴</button>
        </div>

        <div class="sched-meta-row">
          <div class="sched-legend">
            <span class="sched-leg-item"><span class="sched-swatch is-day"></span>${escapeHtml(t(lang, "sched_day"))}: <b>${fmtTemp(dayTemp)}</b></span>
            <span class="sched-leg-item">
              <span class="sched-swatch is-night"></span>${escapeHtml(t(lang, "sched_night"))}:
              ${
                this._entities.night_temp && nightTemp !== null
                  ? `<span class="chip-stepper">
                      <button class="mini-btn" data-action="number-step" data-role="night_temp" data-delta="-0.5" ${pending ? "disabled" : ""}>−</button>
                      <b>${nightTemp.toFixed(1)}°</b>
                      <button class="mini-btn" data-action="number-step" data-role="night_temp" data-delta="0.5" ${pending ? "disabled" : ""}>+</button>
                    </span>`
                  : `<b>${fmtTemp(nightTemp)}</b>`
              }
            </span>
          </div>
          <div class="sched-quick">
            <button class="btn btn-ghost btn-xs" data-action="sched-copy-weekdays" ${pending ? "disabled" : ""}>${escapeHtml(t(lang, "sched_copy_weekdays"))}</button>
            <button class="btn btn-ghost btn-xs" data-action="sched-copy-weekend" ${pending ? "disabled" : ""}>${escapeHtml(t(lang, "sched_copy_weekend"))}</button>
          </div>
        </div>

        <div class="sched-hint">${escapeHtml(t(lang, "sched_hint"))}</div>

        <div class="sched-grid">
          <div class="sched-row sched-row-head">
            <span class="sched-day-lbl"></span>
            <div class="sched-cells">${hourHeaders}</div>
          </div>
          ${rowsHtml}
        </div>

        ${
          dirty
            ? `
            <div class="save-bar">
              <span>${escapeHtml(t(lang, "sched_unsaved"))}</span>
              <div class="save-actions">
                <button class="btn btn-ghost" data-action="sched-reset">${escapeHtml(t(lang, "cancel"))}</button>
                <button class="btn btn-primary" data-action="sched-save" ${pending ? "disabled" : ""}>${escapeHtml(t(lang, "sched_save"))}</button>
              </div>
            </div>
          `
            : ""
        }
      </div>
    `;
  }

  _render() {
    if (!this.shadowRoot) return;
    const lang = getLang(this._hass);
    const climate = this._st("climate");

    if (!this._hass || !climate) {
      this.shadowRoot.innerHTML = `
        <ha-card>
          <div class="empty-state">
            ${escapeHtml(t(lang, "no_entity"))}
          </div>
        </ha-card>
        <style>${this._styles()}</style>
      `;
      return;
    }

    const title = this._config.title || climate.attributes?.friendly_name || "TnG-Air";
    const pending = this._isPending();
    const localSyncing = this._isSyncing() && this._hasLocalQueue();
    const syncState = climate.attributes?.sync_state || "idle";
    const airTemp = numVal(this._st("air_temp"));
    const roomTemp = numVal(this._st("room_temp")) ?? climate.attributes?.current_temperature ?? null;
    const targetTemp = climate.attributes?.temperature ?? null;
    const waterTemp = numVal(this._st("water_temp"));
    const outletWaterTemp = numVal(this._st("op_temp_1")) ?? waterTemp;
    const returnWaterTemp = numVal(this._st("op_temp_2"));
    const refrigerantTemp = numVal(this._st("op_temp_4"));
    const deltaT =
      numVal(this._st("delta_t")) ??
      (outletWaterTemp !== null && returnWaterTemp !== null
        ? Number((outletWaterTemp - returnWaterTemp).toFixed(1))
        : null);
    const boilerTemp = numVal(this._st("boiler_temp"));
    const accTemp = numVal(this._st("acc_temp"));
    const eqTargetWater = numVal(this._st("eq_target"));

    const heatingActive =
      this._st("heating_on_bin")?.state === "on" ||
      climate.attributes?.hvac_action === "heating";
    const boilerActive = this._st("boiler_on_bin")?.state === "on";
    const heatingSwOn = this._st("heating_sw")?.state === "on" || climate.state !== "off";
    const boilerSwOn = this._st("boiler_sw")?.state === "on";
    const poolSwOn = this._st("pool_sw")?.state === "on";
    const boilerBoostOn = this._st("boiler_boost")?.state === "on";
    const isEquitherm = this._isEquitherm();

    const waterSetpoint = numVal(this._st("water_setpoint"));
    const boilerSetpoint = numVal(this._st("boiler_setpoint"));
    const poolSetpoint = numVal(this._st("pool_setpoint"));
    const vacationTemp = numVal(this._st("vacation_temp")) ?? climate.attributes?.vacation_temperature ?? 16;
    const presetMode = climate.attributes?.preset_mode || "standard";
    const isVacation = presetMode === "vacation" || this._st("vacation_sw")?.state === "on";
    const lastDataIso = this._st("last_data")?.state;

    const compFreq = numVal(this._st("compressor_freq"));
    const compRunningBin = this._st("compressor_running");
    const compBinAvail =
      compRunningBin !== null &&
      compRunningBin.state !== "unavailable" &&
      compRunningBin.state !== "unknown";
    const hasCompressorInfo = compBinAvail || compFreq !== null;
    const isCompressorRunning = hasCompressorInfo
      ? (compBinAvail && compRunningBin.state === "on") || (compFreq !== null && compFreq > 0)
      : false;
    const boilerDemand =
      compBinAvail && compRunningBin.attributes?.boiler_demand !== undefined
        ? Boolean(compRunningBin.attributes.boiler_demand)
        : boilerActive;

    const valveBoilerBin = this._st("valve_boiler");
    const valveBinAvail =
      valveBoilerBin !== null &&
      valveBoilerBin.state !== "unavailable" &&
      valveBoilerBin.state !== "unknown";
    const hasHardwareValve =
      valveBinAvail ||
      (compBinAvail && compRunningBin.attributes?.three_way_valve_boiler !== undefined);
    const hardwareValveBoiler = valveBinAvail
      ? valveBoilerBin.state === "on"
      : Boolean(compRunningBin?.attributes?.three_way_valve_boiler);

    const heatingBoilerNow = hasHardwareValve
      ? (hasCompressorInfo ? isCompressorRunning && hardwareValveBoiler : hardwareValveBoiler)
      : hasCompressorInfo
        ? isCompressorRunning &&
          boilerActive &&
          (!heatingActive ||
            boilerBoostOn ||
            ((boilerSetpoint === null || boilerTemp === null || boilerTemp < boilerSetpoint) &&
              (waterTemp !== null && boilerTemp !== null
                ? waterTemp >= boilerTemp + 0.5
                : boilerDemand)))
        : boilerActive;

    const housePumpBin = this._st("house_pump");
    const housePumpAvail =
      housePumpBin !== null &&
      housePumpBin.state !== "unavailable" &&
      housePumpBin.state !== "unknown";
    const hasHardwareHousePump =
      housePumpAvail ||
      (compBinAvail && compRunningBin.attributes?.house_pump_active !== undefined);
    const hardwareHousePump = housePumpAvail
      ? housePumpBin.state === "on"
      : Boolean(compRunningBin?.attributes?.house_pump_active);

    const defrostBin = this._st("defrost");
    const defrostBinAvail =
      defrostBin !== null &&
      defrostBin.state !== "unavailable" &&
      defrostBin.state !== "unknown";
    const defrostActive = defrostBinAvail
      ? defrostBin.state === "on"
      : Boolean(compRunningBin?.attributes?.defrost_active);

    let statusText = t(lang, "status_idle");
    let statusClass = "status-idle";
    if (isVacation) {
      statusText = t(lang, "status_vacation");
      statusClass = "status-vacation";
    } else if (!heatingSwOn && !boilerActive) {
      statusText = t(lang, "status_off");
      statusClass = "status-off";
    } else if (defrostActive) {
      statusText = t(lang, "status_defrost");
      statusClass = "status-defrost";
    } else if (hasCompressorInfo) {
      const heatingHouseNow = hasHardwareHousePump
        ? heatingActive && hardwareHousePump
        : heatingActive &&
          (roomTemp === null || targetTemp === null || roomTemp < targetTemp + 0.1);
      if (heatingBoilerNow && heatingHouseNow) {
        statusText = t(lang, "status_heat_boiler");
        statusClass = "status-heat";
      } else if (heatingBoilerNow) {
        statusText = t(lang, "status_boiler");
        statusClass = "status-boiler";
      } else if (isCompressorRunning && heatingActive) {
        statusText = t(lang, "status_heat");
        statusClass = "status-heat";
      }
    } else if (heatingActive && boilerActive) {
      statusText = t(lang, "status_heat_boiler");
      statusClass = "status-heat";
    } else if (heatingActive) {
      statusText = t(lang, "status_heat");
      statusClass = "status-heat";
    } else if (boilerActive) {
      statusText = t(lang, "status_boiler");
      statusClass = "status-boiler";
    }

    const schematicData = {
      airTemp,
      roomTemp,
      targetTemp,
      waterTemp,
      outletWaterTemp,
      returnWaterTemp,
      refrigerantTemp,
      deltaT,
      waterSetpoint,
      eqTargetWater,
      boilerTemp,
      boilerSetpoint,
      accTemp,
      heatingActive,
      boilerActive,
      isEquitherm,
      hasCompressorInfo,
      isCompressorRunning,
      compFreq,
      heatingBoilerNow,
      hasHardwareHousePump,
      hardwareHousePump,
      defrostActive,
    };

    const onOff = (flag) => t(lang, flag ? "on" : "off");

    this.shadowRoot.innerHTML = `
      <ha-card>
        <div class="card-root">
          <div class="header">
            <div class="header-left">
              <div class="title">${escapeHtml(title)}</div>
              ${lastDataIso ? `<div class="subtitle">${escapeHtml(t(lang, "data_prefix"))} ${escapeHtml(formatRelativeTime(lastDataIso, lang))}</div>` : ""}
            </div>
            <div class="status-pill ${statusClass}">${escapeHtml(statusText)}</div>
          </div>

          ${
            (() => {
              const anSt = this._st("pump_anomaly");
              if (!anSt || anSt.state !== "on") return "";
              const codes = Array.isArray(anSt.attributes?.anomalies)
                ? anSt.attributes.anomalies
                : [];
              const labels = codes.map((c) => {
                const k = `anomaly_${c}`;
                return I18N[lang]?.[k] ? t(lang, k) : c;
              });
              return `<div class="anomaly-banner">${escapeHtml(
                t(lang, "anomaly_banner", { list: labels.join(", ") })
              )}</div>`;
            })()
          }
          ${
            pending
              ? `<div class="pending-banner">${escapeHtml(t(lang, "pending_banner"))}</div>`
              : localSyncing
                ? `<div class="sync-banner ${syncState === "confirming" ? "is-confirming" : ""}">${escapeHtml(this._formatSyncBanner(lang))}</div>`
                : ""
          }
          ${this._toastMsg ? `<div class="toast-banner">${escapeHtml(this._toastMsg)}</div>` : ""}

          ${this._config.show_schematic ? this._renderSchematic(schematicData, lang) : ""}

          <div class="thermostat-bar ${pending ? "is-disabled" : ""}">
            <div class="thermo-room">
              <span class="thermo-lbl">${escapeHtml(t(lang, "room"))}</span>
              <span class="thermo-cur">${fmtTemp(roomTemp)}</span>
            </div>
            <div class="thermo-target">
              <button class="round-btn" data-action="temp-step" data-delta="-0.5" ${pending ? "disabled" : ""}>−</button>
              <div class="target-readout">
                <span class="thermo-lbl">${escapeHtml(t(lang, "target"))}</span>
                <span class="target-val">${fmtTemp(targetTemp)}</span>
              </div>
              <button class="round-btn" data-action="temp-step" data-delta="0.5" ${pending ? "disabled" : ""}>+</button>
            </div>
            <button class="power-btn ${heatingSwOn ? "is-on" : ""}" data-action="toggle-hvac" ${pending ? "disabled" : ""} title="${escapeHtml(t(lang, "toggle_heating"))}" aria-label="${escapeHtml(t(lang, "toggle_heating"))}">
              <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                <path d="M12 3v8" />
                <path d="M18.36 6.64a9 9 0 1 1-12.73 0" />
              </svg>
            </button>
          </div>

          <div class="presets-row ${pending ? "is-disabled" : ""}">
            ${PRESET_KEYS.map(
              (p) => `
              <button class="preset-btn ${presetMode === p.key ? "is-active" : ""} ${p.key === "vacation" && isVacation ? "is-vacation" : ""}" data-action="set-preset" data-preset="${p.key}" ${pending ? "disabled" : ""}>
                ${p.key === "vacation" ? "✈ " : ""}${escapeHtml(t(lang, p.labelKey))}
              </button>
            `
            ).join("")}
          </div>

          ${
            isVacation
              ? `
              <div class="vacation-box">
                <div>
                  <div class="vac-title">${escapeHtml(t(lang, "vac_active"))}</div>
                  <div class="vac-sub">${escapeHtml(t(lang, "vac_sub", { t: vacationTemp.toFixed(1) }))}</div>
                </div>
                <div class="vac-controls">
                  <button class="mini-btn" data-action="vacation-temp-step" data-delta="-0.5" ${pending ? "disabled" : ""}>−</button>
                  <span class="vac-temp">${vacationTemp.toFixed(1)}°</span>
                  <button class="mini-btn" data-action="vacation-temp-step" data-delta="0.5" ${pending ? "disabled" : ""}>+</button>
                  <button class="btn btn-primary" data-action="set-preset" data-preset="standard" ${pending ? "disabled" : ""}>${escapeHtml(t(lang, "vac_end"))}</button>
                </div>
              </div>
            `
              : ""
          }

          <div class="chips-grid ${pending ? "is-disabled" : ""}">
            ${
              this._entities.heating_sw
                ? `<button class="chip ${heatingSwOn ? "chip-heat" : ""}" data-action="toggle-switch" data-role="heating_sw" ${pending ? "disabled" : ""}>${escapeHtml(t(lang, "heating_label"))}: ${escapeHtml(onOff(heatingSwOn))}</button>`
                : ""
            }
            ${
              this._entities.boiler_sw
                ? `<div class="chip-group">
                    <button class="chip ${boilerSwOn ? "chip-boiler" : ""}" data-action="toggle-switch" data-role="boiler_sw" ${pending ? "disabled" : ""}>${escapeHtml(t(lang, "boiler_label"))}: ${escapeHtml(onOff(boilerSwOn))}</button>
                    ${
                      boilerSetpoint !== null
                        ? `<div class="chip-stepper">
                            <button class="mini-btn" data-action="number-step" data-role="boiler_setpoint" data-delta="-1" ${pending ? "disabled" : ""}>−</button>
                            <span>${boilerSetpoint}°</span>
                            <button class="mini-btn" data-action="number-step" data-role="boiler_setpoint" data-delta="1" ${pending ? "disabled" : ""}>+</button>
                          </div>`
                        : ""
                    }
                   </div>`
                : ""
            }
            ${
              this._entities.boiler_boost
                ? `<button class="chip ${boilerBoostOn ? "chip-warn" : ""}" data-action="toggle-switch" data-role="boiler_boost" ${pending ? "disabled" : ""}>${escapeHtml(t(lang, "boiler_boost"))}: ${escapeHtml(onOff(boilerBoostOn))}</button>`
                : ""
            }
            ${
              this._entities.heating_mode
                ? `<button class="chip ${isEquitherm ? "chip-eq" : ""}" data-action="toggle-equitherm" ${pending ? "disabled" : ""}>${escapeHtml(t(lang, "mode_label"))}: ${escapeHtml(t(lang, isEquitherm ? "mode_eq" : "mode_const"))}</button>`
                : ""
            }
            ${
              this._entities.adaptive_sw
                ? (() => {
                    const adOn = this._st("adaptive_sw")?.state === "on";
                    const adOff = numVal(this._st("adaptive_offset"));
                    const adSuffix =
                      adOn && adOff !== null
                        ? ` (${adOff >= 0 ? "+" : ""}${Math.round(adOff)}°)`
                        : "";
                    return `<button class="chip ${adOn ? "chip-adaptive" : ""}" data-action="toggle-switch" data-role="adaptive_sw" ${pending ? "disabled" : ""}>${escapeHtml(t(lang, "adaptive_label"))}: ${escapeHtml(onOff(adOn))}${escapeHtml(adSuffix)}</button>`;
                  })()
                : ""
            }
            ${
              this._entities.energy_sw
                ? (() => {
                    const enOn = this._st("energy_sw")?.state === "on";
                    const enMode = this._st("energy_state")?.state || "normal";
                    const modeKey = `energy_${enMode}`;
                    const modeLabel =
                      enOn && I18N[lang]?.[modeKey] ? ` (${t(lang, modeKey)})` : "";
                    const cls = !enOn
                      ? ""
                      : enMode === "solar_surplus"
                        ? "chip-solar"
                        : enMode === "high_tariff"
                          ? "chip-warn"
                          : "chip-eq";
                    return `<button class="chip ${cls}" data-action="toggle-switch" data-role="energy_sw" ${pending ? "disabled" : ""}>☀ ${escapeHtml(t(lang, "energy_label"))}: ${escapeHtml(onOff(enOn))}${escapeHtml(modeLabel)}</button>`;
                  })()
                : ""
            }
            ${
              this._config.show_pool && this._entities.pool_sw
                ? `<div class="chip-group">
                    <button class="chip ${poolSwOn ? "chip-boiler" : ""}" data-action="toggle-switch" data-role="pool_sw" ${pending ? "disabled" : ""}>${escapeHtml(t(lang, "pool_label"))}: ${escapeHtml(onOff(poolSwOn))}</button>
                    ${
                      poolSetpoint !== null
                        ? `<div class="chip-stepper">
                            <button class="mini-btn" data-action="number-step" data-role="pool_setpoint" data-delta="-1" ${pending ? "disabled" : ""}>−</button>
                            <span>${poolSetpoint}°</span>
                            <button class="mini-btn" data-action="number-step" data-role="pool_setpoint" data-delta="1" ${pending ? "disabled" : ""}>+</button>
                          </div>`
                        : ""
                    }
                   </div>`
                : ""
            }
          </div>

          ${this._renderEnergyPanel(lang)}

          ${
            (() => {
              const cs = this._st("compressor_starts");
              if (!cs || cs.state === "unavailable" || cs.state === "unknown") return "";
              const ca = cs.attributes || {};
              const items = [t(lang, "health_starts", { n: ca.starts_24h ?? cs.state })];
              if (ca.avg_cycle_minutes !== null && ca.avg_cycle_minutes !== undefined)
                items.push(t(lang, "health_cycle", { m: ca.avg_cycle_minutes }));
              if (ca.defrost_count_24h !== null && ca.defrost_count_24h !== undefined)
                items.push(t(lang, "health_defrost", { n: ca.defrost_count_24h }));
              if (ca.avg_running_delta_t !== null && ca.avg_running_delta_t !== undefined)
                items.push(t(lang, "health_dt", { dt: ca.avg_running_delta_t }));
              if (ca.short_cycling_detected)
                items.push(`⚠ ${t(lang, "health_short_cycle")}`);
              return `<div class="health-strip ${ca.short_cycling_detected ? "is-warn" : ""}">${items
                .map((s) => `<span class="health-item">${escapeHtml(s)}</span>`)
                .join("")}</div>`;
            })()
          }

          ${
            !isEquitherm && waterSetpoint !== null
              ? `
              <div class="const-water-box ${pending ? "is-disabled" : ""}">
                <div class="const-head">
                  <span>${escapeHtml(t(lang, "const_water_title"))}</span>
                  <strong>${waterSetpoint} °C</strong>
                </div>
                <input class="const-water-slider" type="range" min="15" max="55" step="1" value="${waterSetpoint}" ${pending ? "disabled" : ""} />
              </div>
            `
              : ""
          }

          ${this._config.show_schedule !== false ? this._renderScheduleEditor(lang, pending, climate, presetMode) : ""}
          ${this._config.show_curve ? this._renderCurveEditor(schematicData, lang) : ""}
          ${this._config.show_chart ? this._renderHistoryChart(isEquitherm, lang) : ""}
        </div>
      </ha-card>
      <style>${this._styles()}</style>
    `;

    this._bindEvents();
    this._updateSyncTimer();
  }

  _styles() {
    return `
      :host {
        display: block;
      }
      .card-root {
        padding: 16px;
        display: flex;
        flex-direction: column;
        gap: 14px;
        color: var(--primary-text-color);
        font-family: var(--paper-font-body1_-_font-family, inherit);
      }
      .empty-state {
        padding: 20px;
        text-align: center;
        color: var(--secondary-text-color);
      }
      .header {
        display: flex;
        justify-content: space-between;
        align-items: center;
        gap: 12px;
      }
      .title {
        font-size: 1.15rem;
        font-weight: 600;
        line-height: 1.2;
      }
      .subtitle {
        font-size: 0.78rem;
        color: var(--secondary-text-color);
        margin-top: 2px;
      }
      .status-pill {
        padding: 5px 12px;
        border-radius: 999px;
        font-size: 0.78rem;
        font-weight: 600;
        white-space: nowrap;
      }
      .status-heat { background: rgba(249, 115, 22, 0.18); color: #f97316; }
      .status-boiler { background: rgba(56, 189, 248, 0.18); color: #38bdf8; }
      .status-defrost { background: rgba(56, 189, 248, 0.24); color: #7dd3fc; }
      .status-vacation { background: rgba(168, 85, 247, 0.2); color: #a855f7; }
      .status-idle { background: var(--secondary-background-color, rgba(148, 163, 184, 0.15)); color: var(--secondary-text-color); }
      .status-off { background: rgba(239, 68, 68, 0.15); color: #ef4444; }

      .pending-banner {
        padding: 8px 12px;
        border-radius: 10px;
        background: rgba(245, 158, 11, 0.16);
        border: 1px solid rgba(245, 158, 11, 0.4);
        color: #f59e0b;
        font-size: 0.84rem;
        font-weight: 500;
        animation: pulseOpacity 1.8s ease-in-out infinite;
      }
      .sync-banner {
        padding: 7px 12px;
        border-radius: 10px;
        background: rgba(56, 189, 248, 0.14);
        border: 1px solid rgba(56, 189, 248, 0.35);
        color: #38bdf8;
        font-size: 0.82rem;
        font-weight: 500;
      }
      .sync-banner.is-confirming {
        background: rgba(34, 197, 94, 0.14);
        border-color: rgba(34, 197, 94, 0.35);
        color: #4ade80;
      }
      .toast-banner {
        padding: 8px 12px;
        border-radius: 10px;
        background: rgba(239, 68, 68, 0.16);
        border: 1px solid rgba(239, 68, 68, 0.4);
        color: #ef4444;
        font-size: 0.84rem;
      }
      .is-disabled { opacity: 0.6; }

      .schematic-wrap {
        background: var(--secondary-background-color, rgba(148, 163, 184, 0.08));
        border-radius: 14px;
        padding: 8px;
      }
      .schematic-svg { width: 100%; height: auto; display: block; }
      .sch-box {
        fill: var(--card-background-color, #1e293b);
        stroke: var(--divider-color, rgba(148, 163, 184, 0.28));
        stroke-width: 1.5;
      }
      .sch-heat-on { stroke: #f97316; }
      .sch-boiler-on { stroke: #38bdf8; }
      .sch-active { stroke: #22c55e; }
      .sch-defrost { stroke: #38bdf8; }
      .sch-fan-ring { fill: none; stroke: var(--divider-color, rgba(148, 163, 184, 0.3)); stroke-width: 1.5; }
      .sch-fan { color: var(--secondary-text-color); }
      .sch-fan.spinning { color: #22c55e; animation: spinFan 2.4s linear infinite; }
      .sch-fan.spinning.is-defrost { color: #38bdf8; }
      .flow-line { stroke-dasharray: 6 5; animation: flowDash 1s linear infinite; }
      .flow-line-rev { stroke-dasharray: 6 5; animation: flowDashRev 1s linear infinite; }
      .sch-lbl { font-size: 9px; font-weight: 700; fill: var(--secondary-text-color); text-anchor: middle; letter-spacing: 0.04em; }
      .sch-val { font-size: 13px; font-weight: 700; fill: var(--primary-text-color); text-anchor: middle; }
      .sch-val-lg { font-size: 16px; font-weight: 700; fill: var(--primary-text-color); text-anchor: middle; }
      .sch-sub { font-size: 9.5px; fill: var(--secondary-text-color); text-anchor: middle; }
      .sch-pipe-val { font-size: 11px; font-weight: 700; fill: var(--primary-text-color); text-anchor: middle; }
      .sch-valve { stroke: var(--divider-color, rgba(148, 163, 184, 0.45)); }
      .sch-valve-lbl { font-size: 7.5px; font-weight: 700; fill: var(--secondary-text-color); text-anchor: middle; letter-spacing: 0.03em; }
      .sch-comp-on { fill: #22c55e; font-weight: 600; }
      .sch-defrost-lbl { fill: #7dd3fc; font-weight: 600; }

      .thermostat-bar {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 10px;
        background: var(--secondary-background-color, rgba(148, 163, 184, 0.08));
        border-radius: 14px;
        padding: 10px 14px;
      }
      .thermo-room { display: flex; flex-direction: column; }
      .thermo-lbl { font-size: 0.72rem; color: var(--secondary-text-color); text-transform: uppercase; letter-spacing: 0.04em; }
      .thermo-cur { font-size: 1.1rem; font-weight: 600; }
      .thermo-target { display: flex; align-items: center; gap: 12px; }
      .target-readout { display: flex; flex-direction: column; align-items: center; min-width: 68px; }
      .target-val { font-size: 1.35rem; font-weight: 700; }
      .round-btn {
        width: 34px; height: 34px; border-radius: 50%;
        border: 1px solid var(--divider-color, rgba(148, 163, 184, 0.35));
        background: var(--card-background-color, transparent);
        color: var(--primary-text-color);
        font-size: 1.15rem; cursor: pointer;
        display: flex; align-items: center; justify-content: center;
        flex-shrink: 0; padding: 0; box-sizing: border-box;
      }
      .power-btn {
        width: 38px; height: 38px; border-radius: 12px;
        border: 1px solid var(--divider-color, rgba(148, 163, 184, 0.35));
        background: var(--card-background-color, transparent);
        color: var(--secondary-text-color);
        cursor: pointer;
        display: inline-flex; align-items: center; justify-content: center;
        flex-shrink: 0; padding: 0; box-sizing: border-box;
      }
      .power-btn.is-on {
        background: rgba(249, 115, 22, 0.2);
        border-color: #f97316;
        color: #f97316;
      }

      .presets-row {
        display: grid;
        grid-template-columns: repeat(4, 1fr);
        gap: 6px;
      }
      .preset-btn {
        padding: 8px 6px;
        border-radius: 10px;
        border: 1px solid var(--divider-color, rgba(148, 163, 184, 0.25));
        background: transparent;
        color: var(--primary-text-color);
        font-size: 0.82rem;
        font-weight: 500;
        cursor: pointer;
      }
      .preset-btn.is-active {
        background: var(--primary-color, #03a9f4);
        border-color: var(--primary-color, #03a9f4);
        color: #fff;
      }
      .preset-btn.is-vacation.is-active {
        background: #9333ea;
        border-color: #9333ea;
      }

      .vacation-box {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        justify-content: space-between;
        gap: 10px;
        padding: 10px 12px;
        border-radius: 12px;
        background: rgba(168, 85, 247, 0.14);
        border: 1px solid rgba(168, 85, 247, 0.38);
      }
      .vac-title { font-weight: 600; font-size: 0.9rem; color: #c084fc; }
      .vac-sub { font-size: 0.78rem; color: var(--secondary-text-color); }
      .vac-controls { display: flex; align-items: center; gap: 8px; }
      .vac-temp { font-weight: 700; min-width: 44px; text-align: center; }

      .chips-grid {
        display: flex;
        flex-wrap: wrap;
        gap: 8px;
      }
      .chip-group { display: inline-flex; align-items: center; gap: 4px; }
      .chip {
        padding: 6px 11px;
        border-radius: 999px;
        border: 1px solid var(--divider-color, rgba(148, 163, 184, 0.3));
        background: transparent;
        color: var(--primary-text-color);
        font-size: 0.8rem;
        font-weight: 500;
        cursor: pointer;
      }
      .chip-heat { background: rgba(249, 115, 22, 0.16); border-color: rgba(249, 115, 22, 0.5); color: #f97316; }
      .chip-boiler { background: rgba(56, 189, 248, 0.16); border-color: rgba(56, 189, 248, 0.5); color: #38bdf8; }
      .chip-warn { background: rgba(245, 158, 11, 0.18); border-color: rgba(245, 158, 11, 0.5); color: #f59e0b; }
      .chip-eq { background: rgba(34, 197, 94, 0.16); border-color: rgba(34, 197, 94, 0.5); color: #22c55e; }
      .chip-adaptive { background: rgba(168, 85, 247, 0.18); border-color: rgba(168, 85, 247, 0.5); color: #c084fc; }
      .chip-solar { background: rgba(250, 204, 21, 0.18); border-color: rgba(250, 204, 21, 0.55); color: #facc15; }
      .energy-box {
        display: flex;
        flex-direction: column;
        gap: 6px;
        padding: 10px 12px;
        border-radius: 12px;
        background: rgba(34, 197, 94, 0.09);
        border: 1px solid rgba(34, 197, 94, 0.3);
      }
      .energy-box.is-solar {
        background: rgba(250, 204, 21, 0.12);
        border-color: rgba(250, 204, 21, 0.45);
      }
      .energy-box.is-vt {
        background: rgba(245, 158, 11, 0.12);
        border-color: rgba(245, 158, 11, 0.42);
      }
      .energy-box.is-defer {
        background: rgba(56, 189, 248, 0.1);
        border-color: rgba(56, 189, 248, 0.38);
      }
      .energy-head {
        display: flex;
        justify-content: space-between;
        align-items: center;
        gap: 8px;
        flex-wrap: wrap;
      }
      .energy-title { font-size: 0.84rem; font-weight: 600; }
      .energy-sub { font-size: 0.78rem; color: var(--secondary-text-color); }
      .energy-pill {
        font-size: 0.72rem;
        font-weight: 700;
        padding: 2px 8px;
        border-radius: 999px;
        white-space: nowrap;
      }
      .energy-pill.is-nt { background: rgba(34, 197, 94, 0.18); color: #4ade80; }
      .energy-pill.is-vt { background: rgba(245, 158, 11, 0.2); color: #fbbf24; }
      .energy-meta { display: flex; flex-wrap: wrap; gap: 6px; }
      .energy-tag {
        font-size: 0.73rem;
        padding: 2px 8px;
        border-radius: 999px;
        background: var(--secondary-background-color, rgba(148, 163, 184, 0.14));
        color: var(--primary-text-color);
      }
      .adaptive-bar {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        gap: 8px;
        padding: 6px 10px;
        border-radius: 10px;
        background: rgba(168, 85, 247, 0.12);
        border: 1px solid rgba(168, 85, 247, 0.3);
        font-size: 0.76rem;
      }
      .adaptive-badge { font-weight: 700; color: #c084fc; white-space: nowrap; }
      .adaptive-detail { color: var(--secondary-text-color); }
      .anomaly-banner {
        padding: 8px 12px;
        border-radius: 10px;
        background: rgba(239, 68, 68, 0.14);
        border: 1px solid rgba(239, 68, 68, 0.42);
        color: #f87171;
        font-size: 0.82rem;
        font-weight: 600;
      }
      .health-strip {
        display: flex;
        flex-wrap: wrap;
        gap: 6px;
        padding: 6px 10px;
        border-radius: 10px;
        background: var(--secondary-background-color, rgba(148, 163, 184, 0.08));
        color: var(--secondary-text-color);
        font-size: 0.74rem;
      }
      .health-strip.is-warn {
        background: rgba(245, 158, 11, 0.14);
        border: 1px solid rgba(245, 158, 11, 0.35);
        color: #fbbf24;
      }
      .health-item { white-space: nowrap; }
      .calibrate-bar {
        display: flex;
        flex-wrap: wrap;
        justify-content: space-between;
        align-items: center;
        gap: 8px;
        padding: 7px 10px;
        border-radius: 10px;
        background: rgba(56, 189, 248, 0.12);
        border: 1px solid rgba(56, 189, 248, 0.35);
        font-size: 0.78rem;
      }
      .calibrate-text { color: #7dd3fc; font-weight: 500; }
      .chip-stepper {
        display: inline-flex;
        align-items: center;
        gap: 4px;
        padding: 2px 6px;
        border-radius: 999px;
        background: var(--secondary-background-color, rgba(148, 163, 184, 0.12));
        font-size: 0.8rem;
        font-weight: 600;
      }

      .const-water-box {
        padding: 10px 12px;
        border-radius: 12px;
        background: var(--secondary-background-color, rgba(148, 163, 184, 0.08));
      }
      .const-head { display: flex; justify-content: space-between; font-size: 0.85rem; margin-bottom: 6px; }
      .const-water-slider { width: 100%; accent-color: #f97316; }

      .section {
        border-top: 1px solid var(--divider-color, rgba(148, 163, 184, 0.18));
        padding-top: 12px;
        display: flex;
        flex-direction: column;
        gap: 8px;
      }
      .section-head {
        display: flex;
        justify-content: space-between;
        align-items: center;
        gap: 8px;
        flex-wrap: wrap;
      }
      .section-title { font-size: 0.95rem; font-weight: 600; }
      .curve-head-right { display: flex; align-items: center; gap: 8px; }
      .pill-soft {
        padding: 3px 9px;
        border-radius: 999px;
        font-size: 0.78rem;
        font-weight: 600;
        background: rgba(249, 115, 22, 0.15);
        color: #f97316;
      }
      .curve-select {
        padding: 4px 8px;
        border-radius: 8px;
        border: 1px solid var(--divider-color, rgba(148, 163, 184, 0.35));
        background: var(--card-background-color, transparent);
        color: var(--primary-text-color);
        font-size: 0.8rem;
      }

      .curve-svg, .history-svg { width: 100%; height: auto; display: block; touch-action: none; }
      .grid-line { stroke: var(--divider-color, rgba(148, 163, 184, 0.2)); stroke-width: 1; }
      .axis-lbl { font-size: 10px; fill: var(--secondary-text-color); }
      .axis-y { text-anchor: end; }
      .axis-x { text-anchor: middle; }
      .curve-handle { cursor: ns-resize; }
      .handle-dot { fill: #f97316; stroke: #fff; stroke-width: 2; }
      .handle-val { font-size: 10.5px; font-weight: 700; fill: var(--primary-text-color); text-anchor: middle; pointer-events: none; }
      .op-guide { stroke: #38bdf8; stroke-width: 1.5; stroke-dasharray: 4 3; opacity: 0.7; }
      .op-target-dot { fill: #38bdf8; stroke: #fff; stroke-width: 2; }
      .op-actual-dot { fill: none; stroke: #22c55e; stroke-width: 2; }

      .curve-points-grid {
        display: grid;
        grid-template-columns: repeat(5, 1fr);
        gap: 6px;
      }
      .pt-box {
        background: var(--secondary-background-color, rgba(148, 163, 184, 0.08));
        border-radius: 10px;
        padding: 6px 4px;
        text-align: center;
      }
      .pt-lbl { font-size: 0.72rem; color: var(--secondary-text-color); margin-bottom: 3px; }
      .pt-ctrl { display: flex; align-items: center; justify-content: center; gap: 4px; }
      .pt-val { font-size: 0.84rem; font-weight: 700; min-width: 24px; }

      .mini-btn {
        width: 22px; height: 22px; border-radius: 6px;
        border: 1px solid var(--divider-color, rgba(148, 163, 184, 0.3));
        background: var(--card-background-color, transparent);
        color: var(--primary-text-color);
        font-size: 0.9rem; line-height: 1; cursor: pointer;
        padding: 0;
      }
      .save-bar {
        display: flex;
        justify-content: space-between;
        align-items: center;
        padding: 8px 12px;
        border-radius: 10px;
        background: rgba(249, 115, 22, 0.14);
        border: 1px solid rgba(249, 115, 22, 0.4);
        font-size: 0.84rem;
        font-weight: 500;
      }
      .save-actions { display: flex; gap: 8px; }
      .btn {
        padding: 6px 12px;
        border-radius: 8px;
        font-size: 0.8rem;
        font-weight: 600;
        cursor: pointer;
        border: none;
      }
      .btn-primary { background: #f97316; color: #fff; }
      .btn-ghost { background: transparent; color: var(--primary-text-color); border: 1px solid var(--divider-color, rgba(148, 163, 184, 0.35)); }
      .btn-sm { padding: 4px 10px; font-size: 0.76rem; }
      .btn-xs { padding: 3px 8px; font-size: 0.72rem; }
      .section-title-group { display: flex; align-items: center; gap: 8px; }
      .mini-pill {
        font-size: 0.72rem;
        font-weight: 600;
        padding: 2px 8px;
        border-radius: 999px;
      }
      .pill-active {
        background: rgba(34, 197, 94, 0.18);
        color: #4ade80;
        border: 1px solid rgba(34, 197, 94, 0.35);
      }
      .sched-meta-row {
        display: flex;
        flex-wrap: wrap;
        justify-content: space-between;
        align-items: center;
        gap: 8px;
        font-size: 0.78rem;
      }
      .sched-legend { display: flex; flex-wrap: wrap; gap: 12px; align-items: center; }
      .sched-leg-item { display: inline-flex; align-items: center; gap: 5px; }
      .sched-swatch { width: 11px; height: 11px; border-radius: 3px; display: inline-block; }
      .sched-swatch.is-day { background: #f59e0b; }
      .sched-swatch.is-night { background: rgba(99, 102, 241, 0.38); border: 1px solid rgba(129, 140, 248, 0.45); }
      .sched-quick { display: flex; gap: 6px; }
      .sched-hint { font-size: 0.72rem; color: var(--secondary-text-color); }
      .sched-grid {
        display: flex;
        flex-direction: column;
        gap: 4px;
        user-select: none;
        touch-action: none;
      }
      .sched-row {
        display: grid;
        grid-template-columns: 28px 1fr;
        align-items: center;
        gap: 6px;
      }
      .sched-day-lbl {
        font-size: 0.74rem;
        font-weight: 600;
        color: var(--secondary-text-color);
        text-align: right;
      }
      .sched-day-lbl.is-today { color: #f97316; }
      .sched-cells {
        display: grid;
        grid-template-columns: repeat(24, minmax(0, 1fr));
        gap: 2px;
      }
      .sched-hr {
        font-size: 0.65rem;
        color: var(--secondary-text-color);
        text-align: left;
      }
      .sched-cell {
        height: 20px;
        border-radius: 3px;
        cursor: pointer;
        transition: background-color 0.08s ease;
      }
      .sched-cell.is-day { background: #f59e0b; }
      .sched-cell.is-night { background: rgba(99, 102, 241, 0.25); }
      .sched-cell.is-now { outline: 2px solid var(--primary-text-color, #fff); outline-offset: -1px; }

      .icon-btn {
        background: transparent;
        border: 1px solid var(--divider-color, rgba(148, 163, 184, 0.3));
        color: var(--primary-text-color);
        border-radius: 8px;
        padding: 2px 8px;
        cursor: pointer;
      }
      .legend-row { display: flex; flex-wrap: wrap; gap: 6px; }
      .legend-chip {
        display: inline-flex;
        align-items: center;
        gap: 5px;
        padding: 3px 8px;
        border-radius: 999px;
        border: 1px solid var(--divider-color, rgba(148, 163, 184, 0.28));
        background: transparent;
        color: var(--primary-text-color);
        font-size: 0.76rem;
        cursor: pointer;
      }
      .legend-chip.is-hidden { opacity: 0.4; }
      .legend-chip .dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; }
      .crosshair-line { stroke: var(--secondary-text-color); stroke-width: 1; stroke-dasharray: 3 3; }
      .history-tooltip {
        display: flex;
        flex-wrap: wrap;
        gap: 8px;
        font-size: 0.76rem;
        padding: 5px 8px;
        border-radius: 8px;
        background: var(--secondary-background-color, rgba(148, 163, 184, 0.12));
      }
      .tt-time { font-weight: 700; }

      @media (max-width: 440px) {
        .curve-points-grid { grid-template-columns: repeat(3, 1fr); }
        .presets-row { grid-template-columns: repeat(2, 1fr); }
        .thermostat-bar { padding: 10px; gap: 6px; }
        .thermo-target { gap: 8px; }
        .target-readout { min-width: 58px; }
        .target-val { font-size: 1.15rem; }
        .thermo-cur { font-size: 0.98rem; }
        .round-btn { width: 30px; height: 30px; }
        .power-btn { width: 36px; height: 36px; }
      }
      @keyframes spinFan {
        from { transform: rotate(0deg); }
        to { transform: rotate(360deg); }
      }
      @keyframes flowDash {
        from { stroke-dashoffset: 22; }
        to { stroke-dashoffset: 0; }
      }
      @keyframes flowDashRev {
        from { stroke-dashoffset: 0; }
        to { stroke-dashoffset: 22; }
      }
      @keyframes pulseOpacity {
        0%, 100% { opacity: 1; }
        50% { opacity: 0.65; }
      }
    `;
  }
}

class TngAirHeatPumpCardEditor extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {};
    this._hass = null;
    this._rendered = false;
    this._lastEditorKey = "";
  }

  _climateOptions() {
    return Object.keys(this._hass?.states || {})
      .filter((eid) => eid.startsWith("climate."))
      .sort();
  }

  _editorKey() {
    return `${getLang(this._hass)}|${this._climateOptions().join(",")}`;
  }

  setConfig(config) {
    this._config = {
      show_schematic: true,
      show_schedule: true,
      show_curve: true,
      show_chart: true,
      show_pool: false,
      ...config,
    };
    this._rendered = false;
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    const activeTag = this.shadowRoot?.activeElement?.tagName;
    if (activeTag === "INPUT" || activeTag === "SELECT") {
      return;
    }
    const key = this._editorKey();
    if (this._rendered && key === this._lastEditorKey) {
      return;
    }
    this._render();
  }

  _emit(updated) {
    this._config = { ...this._config, ...updated };
    this.dispatchEvent(
      new CustomEvent("config-changed", {
        detail: { config: this._config },
        bubbles: true,
        composed: true,
      })
    );
  }

  _render() {
    if (!this.shadowRoot) return;
    const lang = getLang(this._hass);
    const climateOptions = this._climateOptions();
    this._rendered = true;
    this._lastEditorKey = this._editorKey();

    this.shadowRoot.innerHTML = `
      <div class="editor">
        <label>
          <span>${escapeHtml(t(lang, "ed_title"))}</span>
          <input type="text" data-key="title" value="${escapeHtml(this._config.title || "")}" placeholder="${escapeHtml(t(lang, "ed_title_ph"))}" />
        </label>
        <label>
          <span>${escapeHtml(t(lang, "ed_entity"))}</span>
          <select data-key="entity">
            <option value="">${escapeHtml(t(lang, "ed_auto"))}</option>
            ${climateOptions
              .map(
                (eid) =>
                  `<option value="${escapeHtml(eid)}" ${this._config.entity === eid ? "selected" : ""}>${escapeHtml(eid)}</option>`
              )
              .join("")}
          </select>
        </label>
        <label class="chk">
          <input type="checkbox" data-key="show_schematic" ${this._config.show_schematic !== false ? "checked" : ""} />
          <span>${escapeHtml(t(lang, "ed_schematic"))}</span>
        </label>
        <label class="chk">
          <input type="checkbox" data-key="show_schedule" ${this._config.show_schedule !== false ? "checked" : ""} />
          <span>${escapeHtml(t(lang, "ed_schedule"))}</span>
        </label>
        <label class="chk">
          <input type="checkbox" data-key="show_curve" ${this._config.show_curve !== false ? "checked" : ""} />
          <span>${escapeHtml(t(lang, "ed_curve"))}</span>
        </label>
        <label class="chk">
          <input type="checkbox" data-key="show_chart" ${this._config.show_chart !== false ? "checked" : ""} />
          <span>${escapeHtml(t(lang, "ed_chart"))}</span>
        </label>
        <label class="chk">
          <input type="checkbox" data-key="show_pool" ${this._config.show_pool ? "checked" : ""} />
          <span>${escapeHtml(t(lang, "ed_pool"))}</span>
        </label>
      </div>
      <style>
        .editor { display: flex; flex-direction: column; gap: 12px; padding: 8px 0; }
        label { display: flex; flex-direction: column; gap: 4px; font-size: 0.9rem; }
        label.chk { flex-direction: row; align-items: center; gap: 8px; }
        input[type="text"], select {
          padding: 8px; border-radius: 8px;
          border: 1px solid var(--divider-color, #64748b);
          background: var(--card-background-color, transparent);
          color: var(--primary-text-color);
        }
      </style>
    `;

    this.shadowRoot.querySelectorAll("input, select").forEach((el) => {
      el.addEventListener("change", (ev) => {
        const key = el.dataset.key;
        if (el.type === "checkbox") {
          this._emit({ [key]: el.checked });
        } else {
          const val = ev.target.value.trim();
          this._emit({ [key]: val || undefined });
        }
      });
    });
  }
}

if (!customElements.get("tngair-heatpump-card")) {
  customElements.define("tngair-heatpump-card", TngAirHeatPumpCard);
}
if (!customElements.get("tngair-heatpump-card-editor")) {
  customElements.define("tngair-heatpump-card-editor", TngAirHeatPumpCardEditor);
}

window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === "tngair-heatpump-card")) {
  const isCs = getLang(null) === "cs";
  window.customCards.push({
    type: "tngair-heatpump-card",
    name: isCs ? "TnG-Air Tepelné čerpadlo" : "TnG-Air Heat Pump",
    description: isCs
      ? "Schéma tepelného čerpadla, ovládání termostatu a režimu Dovolená, interaktivní ekvitermní křivka a 24h graf."
      : "Heat pump schematic, thermostat & Vacation mode controls, interactive equitherm curve, and 24h chart.",
    preview: true,
  });
}
