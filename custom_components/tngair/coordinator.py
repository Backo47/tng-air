"""Data update coordinator for TnG-Air (Cloud, Hybrid Proxy, and Local Offline)."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
import logging
import time
from typing import Any, TypeVar

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .adaptive import (
    AdaptiveConfig,
    AdaptiveDecision,
    AdaptiveInputs,
    AdaptiveState,
    aggregate_room_temperatures,
    compute_compressor_health_summary,
    evaluate_adaptive,
    evaluate_anomalies,
    format_anomaly_message,
    normalize_curve,
    recommend_calibrated_curve,
    record_compressor_sample,
    record_defrost_sample,
    shift_curve,
)
from .energy import (
    DHW_HISTORY_RESCAN_S,
    MANUAL_BOILER_TEMP_OVERRIDE_S,
    SUNNY_FORECAST_CONDITIONS,
    EnergyConfig,
    EnergyDecision,
    EnergyInputs,
    EnergyState,
    analyze_dhw_history,
    compute_night_dhw_window,
    evaluate_energy,
    format_minute_window,
    parse_time_windows,
    record_live_boiler_heating,
    record_live_boiler_sample,
    record_live_cooling_sample,
    record_live_pv_sample,
    record_outdoor_temp_for_season,
)
from .api import (
    BasicSettings,
    HeatPumpSnapshot,
    LocalCommand,
    LocalTelemetry,
    ThermostatSettings,
    TngAirAuthError,
    TngAirClient,
    TngAirError,
    TngAirPendingError,
    build_response_plain,
    decode_frame,
    decode_telemetry,
    encode_frame,
)
from .api.protocol import HANDSHAKE_CONFIRMED, HANDSHAKE_IDLE, derive_key_salt
from .const import (
    ADAPTIVE_STORE_VERSION,
    CONF_ADAPTIVE_AGGRESSIVENESS,
    CONF_ADAPTIVE_MAX_OFFSET,
    CONF_ADAPTIVE_MAX_WATER_TEMP,
    CONF_ADAPTIVE_MIN_WATER_TEMP,
    CONF_ADAPTIVE_OUTDOOR_HUMIDITY_ENTITY,
    CONF_ADAPTIVE_OUTDOOR_TEMP_ENTITY,
    CONF_ADAPTIVE_ROOM_TEMP_AGGREGATION,
    CONF_ADAPTIVE_ROOM_TEMP_ENTITIES,
    CONF_ADAPTIVE_ROOM_TEMP_ENTITY,
    CONF_ADAPTIVE_UPDATE_INTERVAL,
    CONF_ADAPTIVE_WEATHER_ENTITY,
    CONF_ANOMALY_NOTIFICATIONS,
    CONF_CLOUD_IP,
    CONF_CONNECTION_MODE,
    CONF_ENABLE_HTTPS_RELAY,
    CONF_ENERGY_BATTERY_CAPACITY_KWH,
    CONF_ENERGY_BATTERY_SOC_ENTITY,
    CONF_ENERGY_DEFER_ENABLED,
    CONF_ENERGY_DEFER_FALLBACK_HOUR,
    CONF_ENERGY_DEFER_START_HOUR,
    CONF_ENERGY_ECO_BOILER_TEMP,
    CONF_ENERGY_GRID_EXPORT_POSITIVE,
    CONF_ENERGY_GRID_POWER_ENTITY,
    CONF_ENERGY_HDO_ENTITY,
    CONF_ENERGY_HDO_VT_SCHEDULE,
    CONF_ENERGY_LEGIONELLA_ENABLED,
    CONF_ENERGY_LEGIONELLA_INTERVAL_DAYS,
    CONF_ENERGY_LEGIONELLA_TEMP,
    CONF_ENERGY_MIDDAY_BOILER_BOOST,
    CONF_ENERGY_MIDDAY_BOILER_ENABLED,
    CONF_ENERGY_MIDDAY_END_HOUR,
    CONF_ENERGY_MIDDAY_START_HOUR,
    CONF_ENERGY_MIN_BATTERY_SOC,
    CONF_ENERGY_NIGHT_DHW_ENABLED,
    CONF_ENERGY_NIGHT_DHW_END_HOUR,
    CONF_ENERGY_NIGHT_DHW_MODE,
    CONF_ENERGY_NIGHT_DHW_START_HOUR,
    CONF_ENERGY_PRE_VT_BOOST,
    CONF_ENERGY_PV_FORECAST_MIN_KWH,
    CONF_ENERGY_PV_FORECAST_TODAY_ENTITY,
    CONF_ENERGY_PV_FORECAST_TOMORROW_ENTITY,
    CONF_ENERGY_PV_POWER_ENTITY,
    CONF_ENERGY_PV_USE_PRODUCTION,
    CONF_ENERGY_SEASONAL_ENABLED,
    CONF_ENERGY_SOLAR_BOILER_TEMP,
    CONF_ENERGY_SOLAR_HEATING_BOOST,
    CONF_ENERGY_SUMMER_OFF_TEMP,
    CONF_ENERGY_SURPLUS_START_W,
    CONF_ENERGY_SURPLUS_STOP_W,
    CONF_ENERGY_VT_BATTERY_BYPASS_SOC,
    CONF_ENERGY_VT_BOILER_MIN_TEMP,
    CONF_ENERGY_VT_BOILER_OFF,
    CONF_ENERGY_VT_DEFER_BOILER,
    CONF_ENERGY_VT_HEATING_OFFSET,
    CONF_ENERGY_VT_HEATING_PAUSE,
    CONF_ENERGY_VT_PAUSE_MAX_ROOM_DROP,
    CONF_ENERGY_VT_PAUSE_MIN_OUTDOOR_TEMP,
    CONF_ENERGY_WINTER_ON_TEMP,
    CONF_LOCAL_HOST,
    CONF_LOCAL_PORT,
    CONF_PASSWORD,
    CONF_SCAN_INTERVAL,
    CONF_USERNAME,
    DEFAULT_ADAPTIVE_AGGRESSIVENESS,
    DEFAULT_ADAPTIVE_MAX_OFFSET,
    DEFAULT_ADAPTIVE_MAX_WATER_TEMP,
    DEFAULT_ADAPTIVE_MIN_WATER_TEMP,
    DEFAULT_ADAPTIVE_ROOM_TEMP_AGGREGATION,
    DEFAULT_ADAPTIVE_UPDATE_INTERVAL,
    DEFAULT_ANOMALY_NOTIFICATIONS,
    DEFAULT_CLOUD_IP,
    DEFAULT_ENABLE_HTTPS_RELAY,
    DEFAULT_ENERGY_BATTERY_CAPACITY_KWH,
    DEFAULT_ENERGY_DEFER_ENABLED,
    DEFAULT_ENERGY_DEFER_FALLBACK_HOUR,
    DEFAULT_ENERGY_DEFER_START_HOUR,
    DEFAULT_ENERGY_ECO_BOILER_TEMP,
    DEFAULT_ENERGY_GRID_EXPORT_POSITIVE,
    DEFAULT_ENERGY_HDO_VT_SCHEDULE,
    DEFAULT_ENERGY_LEGIONELLA_ENABLED,
    DEFAULT_ENERGY_LEGIONELLA_INTERVAL_DAYS,
    DEFAULT_ENERGY_LEGIONELLA_TEMP,
    DEFAULT_ENERGY_MIDDAY_BOILER_BOOST,
    DEFAULT_ENERGY_MIDDAY_BOILER_ENABLED,
    DEFAULT_ENERGY_MIDDAY_END_HOUR,
    DEFAULT_ENERGY_MIDDAY_START_HOUR,
    DEFAULT_ENERGY_MIN_BATTERY_SOC,
    DEFAULT_ENERGY_NIGHT_DHW_ENABLED,
    DEFAULT_ENERGY_NIGHT_DHW_END_HOUR,
    DEFAULT_ENERGY_NIGHT_DHW_MODE,
    DEFAULT_ENERGY_NIGHT_DHW_START_HOUR,
    DEFAULT_ENERGY_PRE_VT_BOOST,
    DEFAULT_ENERGY_PV_FORECAST_MIN_KWH,
    DEFAULT_ENERGY_PV_USE_PRODUCTION,
    DEFAULT_ENERGY_SEASONAL_ENABLED,
    DEFAULT_ENERGY_SOLAR_BOILER_TEMP,
    DEFAULT_ENERGY_SOLAR_HEATING_BOOST,
    DEFAULT_ENERGY_SUMMER_OFF_TEMP,
    DEFAULT_ENERGY_SURPLUS_START_W,
    DEFAULT_ENERGY_SURPLUS_STOP_W,
    DEFAULT_ENERGY_VT_BATTERY_BYPASS_SOC,
    DEFAULT_ENERGY_VT_BOILER_MIN_TEMP,
    DEFAULT_ENERGY_VT_BOILER_OFF,
    DEFAULT_ENERGY_VT_DEFER_BOILER,
    DEFAULT_ENERGY_VT_HEATING_OFFSET,
    DEFAULT_ENERGY_VT_HEATING_PAUSE,
    DEFAULT_ENERGY_VT_PAUSE_MAX_ROOM_DROP,
    DEFAULT_ENERGY_VT_PAUSE_MIN_OUTDOOR_TEMP,
    DEFAULT_ENERGY_WINTER_ON_TEMP,
    DEFAULT_LOCAL_HOST,
    DEFAULT_LOCAL_PORT,
    DEFAULT_POOL_TEMP,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_VACATION_TEMP,
    DOMAIN,
    ENERGY_STORE_VERSION,
    EQUIT_CURVE_CUSTOM,
    EVENT_ANOMALY,
    HEATING_MODE_EQUITHERM,
    LOCAL_PENDING_MAX_CYCLES,
    LOCAL_STATE_STORE_VERSION,
    MODE_CLOUD,
    MODE_HYBRID,
    MODE_LOCAL_OFFLINE,
    MODE_LOCAL_READ_CLOUD_WRITE,
    NIGHT_DHW_MODE_AUTO,
    VACATION_STORE_VERSION,
)
from .local_server import LocalDiagnostics, TngAirLocalServer

_LOGGER = logging.getLogger(__name__)

_T = TypeVar("_T")
_LOCAL_SAVE_INTERVAL_S = 600.0  # Throttle periodic plaintext cache writes to disk.
_CLOUD_WRITE_PENDING_TTL_S = 180.0
_PUMP_POLL_INTERVAL_S = 60.0
_FORECAST_CACHE_TTL_S = 1800.0  # Refresh hourly weather forecast every 30 min.
_SUNNY_CACHE_TTL_S = 3600.0  # Refresh daily sunny forecast every 60 min.


@dataclass
class VacationState:
    """Persisted Vacation mode state and saved pre-vacation values per pump."""

    active: bool = False
    vacation_temp: float = DEFAULT_VACATION_TEMP
    turn_off_boiler: bool = True
    saved_day_temp: float | None = None
    saved_night_temp: float | None = None
    saved_day_night_enabled: bool | None = None
    saved_boiler_on: bool | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize to JSON-compatible dict for HA Store."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> VacationState:
        """Restore from HA Store dict, falling back safely on missing keys."""
        return cls(
            active=bool(data.get("active", False)),
            vacation_temp=float(data.get("vacation_temp", DEFAULT_VACATION_TEMP)),
            turn_off_boiler=bool(data.get("turn_off_boiler", True)),
            saved_day_temp=data.get("saved_day_temp"),
            saved_night_temp=data.get("saved_night_temp"),
            saved_day_night_enabled=data.get("saved_day_night_enabled"),
            saved_boiler_on=data.get("saved_boiler_on"),
        )


@dataclass
class PendingLocalCommand:
    """A queued or in-flight local write awaiting pump confirmation."""

    command: LocalCommand
    state: str = "queued"  # "queued" | "sent"
    sent_cycles: int = 0


def _format_local_command(cmd: LocalCommand) -> str:
    """Return a compact string representation of non-None command overrides."""
    parts = [
        "weekly=<7x24>" if key == "weekly" else f"{key}={val}"
        for key, val in asdict(cmd).items()
        if val is not None
    ]
    return ", ".join(parts) if parts else "<empty>"


class TngAirData:
    """One snapshot of all pump views, keyed for entity lookup."""

    def __init__(
        self,
        snapshots: dict[str, HeatPumpSnapshot],
        thermostats: dict[int, ThermostatSettings],
        basic_settings: dict[str, BasicSettings],
        local_telemetry: dict[str, LocalTelemetry] | None = None,
    ) -> None:
        """Store the views by heat-pump hash / thermostat id."""
        self.snapshots = snapshots
        self.thermostats = thermostats
        self.basic_settings = basic_settings
        self.local_telemetry = local_telemetry if local_telemetry is not None else {}


class TngAirCoordinator(DataUpdateCoordinator[TngAirData]):
    """Coordinates cloud polling or local push/proxy server and serialized writes."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialise the coordinator from a config entry."""
        self.entry = entry
        self.connection_mode = str(
            self._opt_or_data(CONF_CONNECTION_MODE, MODE_CLOUD)
        )
        self.local_host = str(
            self._opt_or_data(CONF_LOCAL_HOST, DEFAULT_LOCAL_HOST)
        )
        self.local_port = int(
            self._opt_or_data(CONF_LOCAL_PORT, DEFAULT_LOCAL_PORT)
        )
        self.cloud_ip = str(self._opt_or_data(CONF_CLOUD_IP, DEFAULT_CLOUD_IP))
        self.enable_https_relay = bool(
            self._opt_or_data(CONF_ENABLE_HTTPS_RELAY, DEFAULT_ENABLE_HTTPS_RELAY)
        )

        scan_interval = int(
            self._opt_or_data(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        )
        update_interval = (
            timedelta(seconds=scan_interval)
            if self.connection_mode == MODE_CLOUD
            else None
        )
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=update_interval,
        )

        username = entry.data.get(CONF_USERNAME)
        password = entry.data.get(CONF_PASSWORD)
        self.client: TngAirClient | None = (
            TngAirClient(async_get_clientsession(hass), username, password)
            if username and password
            else None
        )
        self._login_lock = asyncio.Lock()
        self._login_generation = 0
        self._write_locks: dict[str, asyncio.Lock] = {}

        self._vacation_store: Store[dict[str, dict[str, Any]]] = Store(
            hass, VACATION_STORE_VERSION, f"{DOMAIN}.{entry.entry_id}.vacation"
        )
        self._vacation: dict[str, VacationState] = {}

        self._adaptive_store: Store[dict[str, dict[str, Any]]] = Store(
            hass, ADAPTIVE_STORE_VERSION, f"{DOMAIN}.{entry.entry_id}.adaptive"
        )
        self._adaptive: dict[str, AdaptiveState] = {}
        self._adaptive_decisions: dict[str, AdaptiveDecision] = {}
        self._adaptive_locks: dict[str, asyncio.Lock] = {}
        self._forecast_cache: tuple[float, str, float | None] | None = None
        self._hourly_forecast_cache: tuple[float, str, list[dict[str, Any]]] | None = None

        self._energy_store: Store[dict[str, dict[str, Any]]] = Store(
            hass, ENERGY_STORE_VERSION, f"{DOMAIN}.{entry.entry_id}.energy"
        )
        self._energy: dict[str, EnergyState] = {}
        self._energy_decisions: dict[str, EnergyDecision] = {}
        self._energy_locks: dict[str, asyncio.Lock] = {}
        self._sunny_cache: tuple[float, str, str, bool | None] | None = None
        self._room_sensors_used: dict[str, dict[str, float]] = {}
        self._anomalies: dict[str, dict[str, Any]] = {}
        self._notified_anomalies: dict[str, set[str]] = {}

        self._local_store: Store[dict[str, Any]] = Store(
            hass, LOCAL_STATE_STORE_VERSION, f"{DOMAIN}.{entry.entry_id}.local"
        )
        self._mac_to_hash: dict[str, str] = {}
        self._known_pumps: dict[str, dict[str, Any]] = {}
        self._software_cache: dict[str, dict[str, Any]] = {}
        self._pending_local: dict[str, PendingLocalCommand] = {}
        self._queued_local: dict[str, LocalCommand] = {}
        self._last_frame_utc: dict[str, datetime] = {}
        self._cloud_write_pending: dict[str, float] = {}
        self._local_dirty = False
        self._last_local_save = 0.0
        self._local_server: TngAirLocalServer | None = None
        self.diagnostics = LocalDiagnostics()

    def _opt_or_data(self, key: str, default: Any) -> Any:
        if key in self.entry.options:
            return self.entry.options[key]
        return self.entry.data.get(key, default)

    @property
    def is_local_mode(self) -> bool:
        """True when running the local HTTP listener to ingest 60s frames."""
        return self.connection_mode in (
            MODE_LOCAL_READ_CLOUD_WRITE,
            MODE_HYBRID,
            MODE_LOCAL_OFFLINE,
        )

    @property
    def uses_local_writes(self) -> bool:
        """True when control writes are queued locally rather than sent via cloud."""
        return self.connection_mode in (MODE_HYBRID, MODE_LOCAL_OFFLINE)

    def _lock_for(self, hp_hash: str) -> asyncio.Lock:
        """Return the per-pump write lock."""
        lock = self._write_locks.get(hp_hash)
        if lock is None:
            lock = asyncio.Lock()
            self._write_locks[hp_hash] = lock
        return lock

    async def async_load_state(self) -> None:
        """Load persisted Vacation mode and local pump metadata/cache."""
        raw_vac = await self._vacation_store.async_load()
        if isinstance(raw_vac, dict):
            self._vacation = {
                hp_hash: VacationState.from_dict(item)
                for hp_hash, item in raw_vac.items()
                if isinstance(item, dict)
            }

        raw_adaptive = await self._adaptive_store.async_load()
        if isinstance(raw_adaptive, dict):
            self._adaptive = {
                hp_hash: AdaptiveState.from_dict(item)
                for hp_hash, item in raw_adaptive.items()
                if isinstance(item, dict)
            }

        raw_energy = await self._energy_store.async_load()
        if isinstance(raw_energy, dict):
            self._energy = {
                hp_hash: EnergyState.from_dict(item)
                for hp_hash, item in raw_energy.items()
                if isinstance(item, dict)
            }

        raw_local = await self._local_store.async_load()
        if isinstance(raw_local, dict):
            mac_map = raw_local.get("mac_to_hash")
            if isinstance(mac_map, dict):
                self._mac_to_hash = {
                    str(k).upper(): str(v) for k, v in mac_map.items()
                }
            pumps = raw_local.get("known_pumps")
            if isinstance(pumps, dict):
                self._known_pumps = {
                    str(k): dict(v)
                    for k, v in pumps.items()
                    if isinstance(v, dict)
                }
            sw_cache = raw_local.get("software_cache")
            if isinstance(sw_cache, dict):
                self._software_cache = {
                    str(k): dict(v)
                    for k, v in sw_cache.items()
                    if isinstance(v, dict)
                }

        if self.is_local_mode and self._known_pumps:
            restored = self._restore_local_data_from_cache()
            if restored.snapshots:
                self.async_set_updated_data(restored)

    def _restore_local_data_from_cache(self) -> TngAirData:
        """Rebuild TngAirData from the last cached frames on HA startup."""
        snapshots: dict[str, HeatPumpSnapshot] = {}
        thermostats: dict[int, ThermostatSettings] = {}
        basic_settings: dict[str, BasicSettings] = {}
        local_telemetry: dict[str, LocalTelemetry] = {}

        for hp_hash, meta in self._known_pumps.items():
            plain_hex = meta.get("last_plain_hex")
            if not isinstance(plain_hex, str):
                continue
            try:
                plain = bytes.fromhex(plain_hex)
                telemetry = decode_telemetry(plain)
            except ValueError:
                continue

            thermostat_id = int(meta.get("thermostat_id") or 1)
            description = str(meta.get("description") or "TnG-Air")
            mac = str(meta.get("mac") or "")
            last_iso = meta.get("last_data_iso")
            last_dt: datetime | None = None
            if isinstance(last_iso, str):
                try:
                    last_dt = datetime.fromisoformat(last_iso)
                except ValueError:
                    last_dt = None

            snapshots[hp_hash] = telemetry.to_snapshot(
                hp_hash,
                description=description,
                thermostat_id=thermostat_id,
                last_data=last_dt,
            )
            thermostats[thermostat_id] = telemetry.to_thermostat(
                hp_hash, thermostat_id=thermostat_id, pending=False
            )
            basic_settings[hp_hash] = telemetry.to_basic_settings(
                hp_hash, mac=mac, pending=False, default_pool_temp=DEFAULT_POOL_TEMP
            )
            local_telemetry[hp_hash] = telemetry

        return TngAirData(
            snapshots=snapshots,
            thermostats=thermostats,
            basic_settings=basic_settings,
            local_telemetry=local_telemetry,
        )

    async def _async_save_local_state(self, *, force: bool = False) -> None:
        """Persist local pump mappings, software cache, and latest frames."""
        now = time.monotonic()
        if not force and (
            not self._local_dirty or (now - self._last_local_save) < _LOCAL_SAVE_INTERVAL_S
        ):
            return
        payload = {
            "mac_to_hash": self._mac_to_hash,
            "known_pumps": self._known_pumps,
            "software_cache": self._software_cache,
        }
        await self._local_store.async_save(payload)
        self._local_dirty = False
        self._last_local_save = now

    async def _async_on_software_cache_update(self) -> None:
        """Persist updated firmware check cache immediately."""
        self._local_dirty = True
        await self._async_save_local_state(force=True)

    def get_vacation_state(self, hp_hash: str) -> VacationState:
        """Return the Vacation state for ``hp_hash``, initializing if absent."""
        state = self._vacation.get(hp_hash)
        if state is None:
            state = VacationState()
            self._vacation[hp_hash] = state
        return state

    async def _async_save_vacation_state(self) -> None:
        """Persist Vacation mode states to HA storage."""
        payload = {
            hp_hash: state.to_dict() for hp_hash, state in self._vacation.items()
        }
        await self._vacation_store.async_save(payload)

    # --- Local server lifecycle -------------------------------------------

    async def async_start_local_server(self) -> None:
        """Start the local HTTP listener (and optional 443 relay)."""
        if not self.is_local_mode or self._local_server is not None:
            return
        server = TngAirLocalServer(
            self.hass,
            host=self.local_host,
            port=self.local_port,
            mode=self.connection_mode,
            cloud_ip=self.cloud_ip,
            enable_https_relay=self.enable_https_relay,
            on_frame=self._async_handle_local_frame,
            software_cache=self._software_cache,
            on_software_cache_update=self._async_on_software_cache_update,
            diagnostics=self.diagnostics,
        )
        await server.async_start()
        self._local_server = server

    async def async_shutdown(self) -> None:
        """Stop the local HTTP listener and flush cached local metadata."""
        if self._local_server is not None:
            await self._local_server.async_stop()
            self._local_server = None
        if self._local_dirty:
            await self._async_save_local_state(force=True)
        if self._adaptive:
            await self._async_save_adaptive_state()
        if self._energy:
            await self._async_save_energy_state()

    # --- Local frame handling ---------------------------------------------

    def _resolve_local_pump(self, device_id: str) -> tuple[str, str] | None:
        """Resolve ``(hp_hash, mac)`` for an incoming local device_id."""
        mac = (
            device_id[-12:].upper()
            if len(device_id) >= 12
            else device_id.upper()
        )

        hp_hash = self._mac_to_hash.get(mac)
        if hp_hash is None:
            if self.data and len(self.data.snapshots) == 1:
                hp_hash = next(iter(self.data.snapshots))
            elif len(self._known_pumps) == 1:
                hp_hash = next(iter(self._known_pumps))
            else:
                # Preserve existing cloud device unique_id when migrating cloud -> local.
                dev_reg = dr.async_get(self.hass)
                entry_devices = dr.async_entries_for_config_entry(
                    dev_reg, self.entry.entry_id
                )
                tng_hashes = [
                    ident
                    for dev in entry_devices
                    for dom, ident in dev.identifiers
                    if dom == DOMAIN
                ]
                if len(tng_hashes) == 1:
                    hp_hash = tng_hashes[0]
                elif self.connection_mode == MODE_LOCAL_READ_CLOUD_WRITE:
                    # Cloud snapshot has not finished loading yet; forward without
                    # creating a temporary duplicate device under device_id.
                    return None
                else:
                    hp_hash = device_id
            self._mac_to_hash[mac] = hp_hash
            self._local_dirty = True

        meta = self._known_pumps.get(hp_hash)
        if meta is None:
            used_tids = {
                int(m.get("thermostat_id") or 0)
                for m in self._known_pumps.values()
            }
            next_tid = max(used_tids, default=0) + 1
            self._known_pumps[hp_hash] = {
                "description": "TnG-Air",
                "mac": mac,
                "device_id": device_id,
                "thermostat_id": next_tid,
            }
            self._local_dirty = True
            meta = self._known_pumps[hp_hash]
        else:
            if not meta.get("mac"):
                meta["mac"] = mac
                self._local_dirty = True
            if meta.get("device_id") != device_id:
                meta["device_id"] = device_id
                self._local_dirty = True

        return hp_hash, str(meta.get("mac") or mac)

    async def _async_handle_local_frame(
        self, device_id: str, raw: bytes
    ) -> tuple[bytes, bool]:
        """Decode an incoming 130B frame, push to HA, and return ``(rsp_raw, forward)``."""
        req_plain, req_k = decode_frame(raw)
        key_salt = derive_key_salt(raw, req_k)
        telemetry = decode_telemetry(req_plain)
        now_local = dt_util.now() + timedelta(
            minutes=self.diagnostics.time_offset_min
        )
        now_utc = dt_util.utcnow()

        resolved = self._resolve_local_pump(device_id)
        if resolved is None:
            rsp_plain = build_response_plain(
                req_plain,
                now_local,
                None,
                default_pool_temp=DEFAULT_POOL_TEMP,
            )
            return encode_frame(rsp_plain, key_salt=key_salt), True
        hp_hash, mac = resolved
        meta = self._known_pumps[hp_hash]
        thermostat_id = int(meta.get("thermostat_id") or 1)
        description = str(meta.get("description") or "TnG-Air")

        should_forward = True
        command_to_send: LocalCommand | None = None
        state_changed = False

        async with self._lock_for(hp_hash):
            self._last_frame_utc[hp_hash] = now_utc
            pending_cmd = self._pending_local.get(hp_hash)

            if telemetry.handshake_flag == HANDSHAKE_CONFIRMED:
                self._cloud_write_pending.pop(hp_hash, None)
                if pending_cmd is not None:
                    self._pending_local.pop(hp_hash, None)
                    state_changed = True
                    # ACK our local command with flag48=0 without confusing cloud.
                    should_forward = False
                    _LOGGER.info(
                        "Heat pump %s confirmed local command (flag48=1 -> ACK 0)",
                        hp_hash,
                    )
                    queued_next = self._queued_local.pop(hp_hash, None)
                    if queued_next is not None and not queued_next.is_empty:
                        self._pending_local[hp_hash] = PendingLocalCommand(
                            command=queued_next,
                            state="queued",
                            sent_cycles=0,
                        )
                        _LOGGER.info(
                            "Promoted follow-up local command for %s: %s",
                            hp_hash,
                            _format_local_command(queued_next),
                        )
            elif (
                telemetry.handshake_flag == HANDSHAKE_IDLE
                and pending_cmd is not None
            ):
                if pending_cmd.sent_cycles >= LOCAL_PENDING_MAX_CYCLES:
                    _LOGGER.warning(
                        "Local command for %s timed out after %s cycles without confirmation "
                        "(rx flag48=%s, day=%s, night=%s, cmd=%s)",
                        hp_hash,
                        pending_cmd.sent_cycles,
                        telemetry.handshake_flag,
                        telemetry.day_temperature,
                        telemetry.night_temperature,
                        _format_local_command(pending_cmd.command),
                    )
                    self._pending_local.pop(hp_hash, None)
                    state_changed = True
                    queued_next = self._queued_local.pop(hp_hash, None)
                    if queued_next is not None and not queued_next.is_empty:
                        pending_cmd = PendingLocalCommand(
                            command=queued_next,
                            state="sent",
                            sent_cycles=1,
                        )
                        self._pending_local[hp_hash] = pending_cmd
                        command_to_send = pending_cmd.command
                        should_forward = False
                        _LOGGER.info(
                            "Sending promoted follow-up local command to %s (attempt 1/%s, flag48=2): %s",
                            hp_hash,
                            LOCAL_PENDING_MAX_CYCLES,
                            _format_local_command(command_to_send),
                        )
                else:
                    command_to_send = pending_cmd.command
                    pending_cmd.state = "sent"
                    pending_cmd.sent_cycles += 1
                    should_forward = False
                    _LOGGER.info(
                        "Sending local command to %s (attempt %s/%s, flag48=2): %s",
                        hp_hash,
                        pending_cmd.sent_cycles,
                        LOCAL_PENDING_MAX_CYCLES,
                        _format_local_command(command_to_send),
                    )

            rsp_plain = build_response_plain(
                req_plain,
                now_local,
                command_to_send,
                default_pool_temp=DEFAULT_POOL_TEMP,
            )
            cloud_pending_ts = self._cloud_write_pending.get(hp_hash)
            if (
                cloud_pending_ts is not None
                and (time.monotonic() - cloud_pending_ts) >= _CLOUD_WRITE_PENDING_TTL_S
            ):
                self._cloud_write_pending.pop(hp_hash, None)
                cloud_pending_ts = None
            is_pending = (
                hp_hash in self._pending_local
                or hp_hash in self._queued_local
                or cloud_pending_ts is not None
            )
            overlay_cmd = self._effective_local_overlay(hp_hash)

        meta["last_plain_hex"] = req_plain.hex()
        meta["last_data_iso"] = now_utc.isoformat()
        self._local_dirty = True
        await self._async_save_local_state(force=state_changed)

        current = self.data
        snapshots = dict(current.snapshots) if current else {}
        thermostats = dict(current.thermostats) if current else {}
        basic_settings = dict(current.basic_settings) if current else {}
        local_telemetry = dict(current.local_telemetry) if current else {}

        existing_ts = thermostats.get(thermostat_id)
        existing_weekly = existing_ts.weekly if existing_ts else None
        existing_basic = basic_settings.get(hp_hash)

        snapshots[hp_hash] = telemetry.to_snapshot(
            hp_hash,
            description=description,
            thermostat_id=thermostat_id,
            last_data=now_utc,
        )
        thermostats[thermostat_id] = telemetry.to_thermostat(
            hp_hash,
            thermostat_id=thermostat_id,
            pending=is_pending,
            existing_weekly=existing_weekly,
        )
        basic_settings[hp_hash] = telemetry.to_basic_settings(
            hp_hash,
            mac=mac,
            pending=is_pending,
            default_pool_temp=DEFAULT_POOL_TEMP,
            existing_basic=existing_basic,
        )
        if overlay_cmd is not None:
            self._apply_local_overlay(
                snapshots[hp_hash],
                thermostats[thermostat_id],
                basic_settings[hp_hash],
                overlay_cmd,
            )
        local_telemetry[hp_hash] = telemetry

        self.async_set_updated_data(
            TngAirData(
                snapshots=snapshots,
                thermostats=thermostats,
                basic_settings=basic_settings,
                local_telemetry=local_telemetry,
            )
        )

        self._record_local_health(hp_hash, telemetry)

        if (
            self.get_adaptive_state(hp_hash).enabled
            or self.get_energy_state(hp_hash).enabled
        ):
            self.hass.async_create_task(self._async_evaluate_controllers(hp_hash))

        return encode_frame(rsp_plain, key_salt=key_salt), should_forward

    def _record_local_health(self, hp_hash: str, telemetry: LocalTelemetry) -> None:
        """Record defrost and compressor cycle health once per incoming local frame."""
        now_ts = time.time()
        ad_state = self.get_adaptive_state(hp_hash)
        defrost_changed = record_defrost_sample(
            ad_state, now_ts, bool(telemetry.defrost_active)
        )
        delta_t = round(telemetry.op_temp_1 - telemetry.op_temp_2, 1)
        comp_changed = record_compressor_sample(
            ad_state.compressor_health, now_ts, telemetry.compressor_freq_hz, delta_t
        )
        if defrost_changed or comp_changed:
            self.hass.async_create_task(self._async_save_adaptive_state())
        self.hass.async_create_task(self._async_check_anomalies(hp_hash))

    def get_room_sensors_used(self, hp_hash: str) -> dict[str, float]:
        """Return the last aggregated external room temperature sensor readings."""
        return dict(self._room_sensors_used.get(hp_hash, {}))

    def get_anomalies(self, hp_hash: str) -> dict[str, Any]:
        """Return the latest operational anomaly evaluation for ``hp_hash``."""
        return dict(
            self._anomalies.get(hp_hash)
            or {"active": False, "anomalies": [], "details": {}}
        )

    async def _async_check_anomalies(
        self, hp_hash: str, *, data_override: TngAirData | None = None
    ) -> None:
        """Evaluate operational anomalies and emit edge-triggered HA event/notification."""
        data = data_override or self.data
        if data is None:
            return
        snap = data.snapshots.get(hp_hash)
        if snap is None:
            return
        basic = data.basic_settings.get(hp_hash)
        tel = data.local_telemetry.get(hp_hash)
        tid = snap.raw.get("ThermostatId")
        thermostat = data.thermostats.get(tid) if tid else None
        ad_cfg = self.get_adaptive_config()
        ad_state = self.get_adaptive_state(hp_hash)
        now_ts = time.time()

        room_temp, _ = self._read_aggregated_room_temp(ad_cfg)
        if room_temp is None:
            room_temp = (
                thermostat.current_temperature
                if thermostat is not None
                else snap.room_temperature
            )
        target_room = (
            thermostat.active_target_temperature(dt_util.now())
            if thermostat is not None
            else None
        )
        health = compute_compressor_health_summary(ad_state.compressor_health, now_ts)
        running_min: float | None = None
        if ad_state.compressor_health.running_since_ts is not None:
            running_min = (now_ts - ad_state.compressor_health.running_since_ts) / 60.0

        last_ts = snap.last_data.timestamp() if snap.last_data is not None else None
        result = evaluate_anomalies(
            now_ts=now_ts,
            last_data_ts=last_ts,
            is_local_mode=self.is_local_mode,
            short_cycling=bool(health["short_cycling_detected"]),
            compressor_hz=tel.compressor_freq_hz if tel is not None else None,
            compressor_running_min=running_min,
            defrost_active=bool(tel.defrost_active) if tel is not None else False,
            delta_t=round(tel.op_temp_1 - tel.op_temp_2, 1) if tel is not None else None,
            heating_on=bool(basic.heating_on) if basic is not None else snap.heating_on,
            vacation_active=self.get_vacation_state(hp_hash).active,
            room_temp=room_temp,
            target_room_temp=target_room,
            starts_last_1h=health["starts_last_1h"],
            starts_24h=health["starts_24h"],
            avg_cycle_minutes=health["avg_cycle_minutes"],
        )
        self._anomalies[hp_hash] = result

        cur_set = set(result["anomalies"])
        prev_set = self._notified_anomalies.get(hp_hash, set())
        if cur_set == prev_set:
            return
        self._notified_anomalies[hp_hash] = cur_set

        new_items = sorted(cur_set - prev_set)
        if new_items:
            self.hass.bus.async_fire(
                EVENT_ANOMALY,
                {
                    "heat_pump_hash": hp_hash,
                    "anomalies": sorted(cur_set),
                    "new_anomalies": new_items,
                    "details": result["details"],
                },
            )

        if bool(
            self._opt_or_data(CONF_ANOMALY_NOTIFICATIONS, DEFAULT_ANOMALY_NOTIFICATIONS)
        ):
            notif_id = f"tngair_anomaly_{hp_hash[:8]}"
            try:
                if cur_set:
                    self.hass.async_create_task(
                        self.hass.services.async_call(
                            "persistent_notification",
                            "create",
                            {
                                "notification_id": notif_id,
                                "title": f"TnG-Air ({snap.description.strip()}): anomálie provozu",
                                "message": format_anomaly_message(
                                    sorted(cur_set), result["details"]
                                ),
                            },
                            blocking=False,
                        )
                    )
                else:
                    self.hass.async_create_task(
                        self.hass.services.async_call(
                            "persistent_notification",
                            "dismiss",
                            {"notification_id": notif_id},
                            blocking=False,
                        )
                    )
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("Could not update anomaly notification: %s", err)

    # --- Cloud polling & auth ---------------------------------------------

    async def _async_ensure_login(
        self, failed_generation: int | None = None
    ) -> None:
        """Log in if not authenticated or if the caller observed an expired session."""
        if self.client is None:
            raise ConfigEntryAuthFailed("Missing cloud credentials")
        async with self._login_lock:
            needs_login = not self.client.logged_in or (
                failed_generation is not None
                and self._login_generation == failed_generation
            )
            if needs_login:
                await self.client.async_login()
                self._login_generation += 1

    async def _async_with_reauth(self, fn: Callable[[], Awaitable[_T]]) -> _T:
        """Run an API call, transparently re-authenticating once on session expiry."""
        if self.client is None:
            raise ConfigEntryAuthFailed("Missing cloud credentials")
        await self._async_ensure_login()
        gen = self._login_generation
        try:
            return await fn()
        except TngAirAuthError:
            self.client.invalidate_session()
            await self._async_ensure_login(failed_generation=gen)
            return await fn()

    async def _async_update_data(self) -> TngAirData:
        """Fetch snapshots + thermostats + basic settings (cloud / local+cloud)."""
        if self.uses_local_writes:
            return (
                self.data
                if self.data is not None
                else TngAirData({}, {}, {}, {})
            )
        if (
            self.connection_mode == MODE_LOCAL_READ_CLOUD_WRITE
            and self.client is None
        ):
            return (
                self.data
                if self.data is not None
                else TngAirData({}, {}, {}, {})
            )

        try:
            snapshots = await self._async_with_reauth(self._fetch_snapshots)
        except TngAirAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except TngAirError as err:
            if (
                self.connection_mode == MODE_LOCAL_READ_CLOUD_WRITE
                and self.data
                and self.data.snapshots
            ):
                _LOGGER.warning(
                    "Transient cloud read failed in local_read_cloud_write mode (%s); keeping local data",
                    err,
                )
                return self.data
            raise UpdateFailed(str(err)) from err

        return await self._collect(snapshots)

    async def _collect(
        self, snapshots: dict[str, HeatPumpSnapshot]
    ) -> TngAirData:
        """Assemble the full cloud dataset in parallel; sub-fetch failures degrade gracefully."""
        assert self.client is not None
        client = self.client

        thermostat_ids = [
            tid
            for snap in snapshots.values()
            if (tid := snap.raw.get("ThermostatId"))
        ]
        hp_hashes = list(snapshots.keys())

        thermostat_tasks = [
            self._async_with_reauth(
                lambda tid=tid: client.async_get_thermostat(tid)
            )
            for tid in thermostat_ids
        ]
        basic_tasks = [
            self._async_with_reauth(
                lambda hp_hash=hp_hash: client.async_get_basic_settings(hp_hash)
            )
            for hp_hash in hp_hashes
        ]

        results = await asyncio.gather(
            *thermostat_tasks, *basic_tasks, return_exceptions=True
        )
        t_count = len(thermostat_ids)
        thermostat_results = results[:t_count]
        basic_results = results[t_count:]

        thermostats: dict[int, ThermostatSettings] = {}
        for tid, res in zip(thermostat_ids, thermostat_results):
            if isinstance(res, Exception):
                _LOGGER.debug("thermostat %s unavailable: %s", tid, res)
            else:
                thermostats[tid] = res

        for hp_hash, snap in snapshots.items():
            meta = self._known_pumps.setdefault(hp_hash, {})
            if meta.get("description") != snap.description:
                meta["description"] = snap.description
                self._local_dirty = True
            tid = snap.raw.get("ThermostatId")
            if tid and meta.get("thermostat_id") != tid:
                meta["thermostat_id"] = tid
                self._local_dirty = True

        basic_settings: dict[str, BasicSettings] = {}
        for hp_hash, res in zip(hp_hashes, basic_results):
            if isinstance(res, Exception):
                _LOGGER.debug("basic settings for %s unavailable: %s", hp_hash, res)
            else:
                basic_settings[hp_hash] = res
                if res.mac:
                    mac_u = res.mac.upper()
                    if self._mac_to_hash.get(mac_u) != hp_hash:
                        self._mac_to_hash[mac_u] = hp_hash
                        self._local_dirty = True
                    meta = self._known_pumps.setdefault(hp_hash, {})
                    if meta.get("mac") != mac_u:
                        meta["mac"] = mac_u
                        self._local_dirty = True

        if self._local_dirty:
            await self._async_save_local_state(force=True)

        existing_local: dict[str, LocalTelemetry] = {}
        if self.is_local_mode and self.data is not None:
            existing_local = dict(self.data.local_telemetry)
            for hp_hash, snap in snapshots.items():
                if hp_hash not in existing_local or hp_hash not in self.data.snapshots:
                    continue
                local_snap = self.data.snapshots[hp_hash]
                local_tel = existing_local[hp_hash]
                local_is_newer = local_snap.last_data is not None and (
                    snap.last_data is None or local_snap.last_data >= snap.last_data
                )
                if local_is_newer or snap.current_heating_water_temp is None:
                    snap.air_temperature = local_snap.air_temperature
                    snap.room_temperature = local_snap.room_temperature
                    snap.current_heating_water_temp = local_tel.op_temp_1
                    snap.current_boiler_temp = local_snap.current_boiler_temp
                    snap.current_accumulation_temp = local_snap.current_accumulation_temp
                    snap.last_data = local_snap.last_data

        now_mono = time.monotonic()
        for hp_hash in list(self._cloud_write_pending):
            if (now_mono - self._cloud_write_pending[hp_hash]) >= _CLOUD_WRITE_PENDING_TTL_S:
                self._cloud_write_pending.pop(hp_hash, None)
                continue
            if hp_hash in basic_settings:
                basic_settings[hp_hash].pending = True
            snap = snapshots.get(hp_hash)
            tid = snap.raw.get("ThermostatId") if snap else None
            if tid and tid in thermostats:
                thermostats[tid].settings_pending = True

        data = TngAirData(
            snapshots=snapshots,
            thermostats=thermostats,
            basic_settings=basic_settings,
            local_telemetry=existing_local,
        )
        if self.connection_mode == MODE_CLOUD:
            for hp_hash in snapshots:
                self.hass.async_create_task(
                    self._async_check_anomalies(hp_hash, data_override=data)
                )
                if (
                    self.get_adaptive_state(hp_hash).enabled
                    or self.get_energy_state(hp_hash).enabled
                ):
                    self.hass.async_create_task(
                        self._async_evaluate_controllers(hp_hash, data_override=data)
                    )
        return data

    async def _fetch_snapshots(self) -> dict[str, HeatPumpSnapshot]:
        """Return live snapshots keyed by hash."""
        assert self.client is not None
        snapshots = await self.client.async_get_snapshots()
        return {snap.hash: snap for snap in snapshots}

    # --- Serialized fresh read-modify-write / local queue helpers ---------

    def _mark_local_pending(self, hp_hash: str) -> None:
        """Mark pending flags immediately in current TngAirData for responsive UI."""
        if not self.data:
            return
        basic = self.data.basic_settings.get(hp_hash)
        if basic is not None:
            basic.pending = True
        snap = self.data.snapshots.get(hp_hash)
        tid = snap.raw.get("ThermostatId") if snap else None
        thermostat = self.data.thermostats.get(tid) if tid else None
        if thermostat is not None:
            thermostat.settings_pending = True

    def _effective_local_overlay(self, hp_hash: str) -> LocalCommand | None:
        """Return merged pending + queued follow-up overrides for optimistic UI."""
        pending = self._pending_local.get(hp_hash)
        queued = self._queued_local.get(hp_hash)
        if pending is None and queued is None:
            return None
        if pending is not None and queued is not None:
            return pending.command.merge(queued)
        return pending.command if pending is not None else queued

    @staticmethod
    def _apply_local_overlay(
        snap: HeatPumpSnapshot | None,
        thermostat: ThermostatSettings | None,
        basic: BasicSettings | None,
        cmd: LocalCommand,
    ) -> None:
        """Overlay queued/in-flight control overrides onto cached HA models."""
        if thermostat is not None:
            if cmd.day_temperature is not None:
                thermostat.day_temperature = cmd.day_temperature
            if cmd.night_temperature is not None:
                thermostat.night_temperature = cmd.night_temperature
            if cmd.day_night_enabled is not None:
                thermostat.day_night_enabled = cmd.day_night_enabled
            if cmd.weekly is not None:
                thermostat.weekly = [list(day) for day in cmd.weekly]

        if basic is not None and cmd.has_basic_changes:
            basic.body = basic.to_write_body(
                heating_on=cmd.heating_on,
                heating_mode=cmd.heating_mode,
                equit_curve=cmd.equit_curve,
                heating_boost=cmd.heating_boost,
                heating_temp_const=cmd.heating_temp_const,
                boiler_on=cmd.boiler_on,
                boiler_boost=cmd.boiler_boost,
                boiler_temp=cmd.boiler_temp,
                pool_temp=cmd.pool_temp,
                equitherm_p20=cmd.equitherm_p20,
                equitherm_p10=cmd.equitherm_p10,
                equitherm_p0=cmd.equitherm_p0,
                equitherm_m10=cmd.equitherm_m10,
                equitherm_m20=cmd.equitherm_m20,
            )

        if snap is not None and cmd.has_basic_changes:
            if cmd.heating_on is not None:
                snap.heating_on = cmd.heating_on
            if cmd.heating_mode is not None:
                snap.mode_equitherm = bool(cmd.heating_mode)
            if cmd.boiler_on is not None:
                snap.boiler_on = cmd.boiler_on
            elif cmd.boiler_boost is True:
                snap.boiler_on = True
            for key, val in (
                ("P20", cmd.equitherm_p20),
                ("P10", cmd.equitherm_p10),
                ("P0", cmd.equitherm_p0),
                ("M10", cmd.equitherm_m10),
                ("M20", cmd.equitherm_m20),
            ):
                if val is not None:
                    snap.equitherm_curve[key] = float(val)

    def _enqueue_local_command(self, hp_hash: str, cmd: LocalCommand) -> None:
        """Coalesce a local command into the pump's queue and update optimistic state."""
        if cmd.is_empty:
            return
        existing = self._pending_local.get(hp_hash)
        if existing is None:
            self._pending_local[hp_hash] = PendingLocalCommand(command=cmd)
            _LOGGER.info(
                "Queued local command for %s: %s",
                hp_hash,
                _format_local_command(cmd),
            )
        elif existing.state == "queued":
            existing.command = existing.command.merge(cmd)
            _LOGGER.info(
                "Coalesced local command for %s: %s",
                hp_hash,
                _format_local_command(existing.command),
            )
        else:
            prev_queued = self._queued_local.get(hp_hash)
            merged_next = prev_queued.merge(cmd) if prev_queued is not None else cmd
            self._queued_local[hp_hash] = merged_next
            _LOGGER.info(
                "Queued follow-up local command for %s (while in-flight awaits confirmation): %s",
                hp_hash,
                _format_local_command(merged_next),
            )

        self._mark_local_pending(hp_hash)
        if self.data:
            snap = self.data.snapshots.get(hp_hash)
            tid = snap.raw.get("ThermostatId") if snap else None
            thermostat = self.data.thermostats.get(tid) if tid else None
            basic = self.data.basic_settings.get(hp_hash)
            overlay = self._effective_local_overlay(hp_hash)
            if overlay is not None:
                self._apply_local_overlay(snap, thermostat, basic, overlay)

    def get_local_sync_info(self, hp_hash: str) -> dict[str, Any]:
        """Return sync state, next expected 60s poll timestamp, and queued summary."""
        if not self.uses_local_writes:
            return {
                "local_queue_supported": False,
                "sync_state": "idle",
                "next_sync_at": None,
                "has_queued_followup": False,
                "pending_changes": None,
            }

        pending = self._pending_local.get(hp_hash)
        queued = self._queued_local.get(hp_hash)
        if pending is None:
            sync_state = "idle"
        elif pending.state == "sent":
            sync_state = "confirming"
        else:
            sync_state = "queued"

        last_utc = self._last_frame_utc.get(hp_hash)
        if last_utc is None and self.data:
            snap = self.data.snapshots.get(hp_hash)
            if snap and snap.last_data is not None:
                last_utc = snap.last_data
        next_sync_at: str | None = None
        if last_utc is not None and sync_state != "idle":
            next_sync_at = (
                last_utc + timedelta(seconds=_PUMP_POLL_INTERVAL_S)
            ).isoformat()

        overlay = self._effective_local_overlay(hp_hash)
        return {
            "local_queue_supported": True,
            "sync_state": sync_state,
            "next_sync_at": next_sync_at,
            "has_queued_followup": queued is not None and not queued.is_empty,
            "pending_changes": _format_local_command(overlay) if overlay else None,
        }

    async def async_update_basic_settings(
        self,
        hp_hash: str,
        *,
        force: bool = False,
        from_adaptive: bool = False,
        **overrides: Any,
    ) -> None:
        """Update basic settings via cloud RMW or local command queue."""
        manual_curve_override = not from_adaptive and any(
            overrides.get(k) is not None
            for k in (
                "equitherm_p20",
                "equitherm_p10",
                "equitherm_p0",
                "equitherm_m10",
                "equitherm_m20",
            )
        )
        if manual_curve_override:
            self._sync_adaptive_baseline_from_manual_edit(hp_hash, overrides)
        if not from_adaptive and overrides.get("boiler_temp") is not None:
            self._sync_energy_baseline_from_manual_edit(
                hp_hash, int(round(float(overrides["boiler_temp"])))
            )
        if not from_adaptive and (
            overrides.get("boiler_on") is not None
            or overrides.get("heating_on") is not None
        ):
            self._sync_energy_switches_from_manual_edit(
                hp_hash,
                boiler_on=overrides.get("boiler_on"),
                heating_on=overrides.get("heating_on"),
            )

        if self.uses_local_writes:
            async with self._lock_for(hp_hash):
                cmd = LocalCommand(
                    heating_on=overrides.get("heating_on"),
                    heating_mode=overrides.get("heating_mode"),
                    equit_curve=overrides.get("equit_curve"),
                    heating_boost=overrides.get("heating_boost"),
                    heating_temp_const=overrides.get("heating_temp_const"),
                    boiler_on=overrides.get("boiler_on"),
                    boiler_boost=overrides.get("boiler_boost"),
                    boiler_temp=overrides.get("boiler_temp"),
                    pool_temp=overrides.get("pool_temp"),
                    equitherm_p20=overrides.get("equitherm_p20"),
                    equitherm_p10=overrides.get("equitherm_p10"),
                    equitherm_p0=overrides.get("equitherm_p0"),
                    equitherm_m10=overrides.get("equitherm_m10"),
                    equitherm_m20=overrides.get("equitherm_m20"),
                )
                if cmd.is_empty:
                    return
                self._enqueue_local_command(hp_hash, cmd)
            self.async_update_listeners()
            return

        if self.client is None:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="write_failed",
                translation_placeholders={"error": "Missing cloud credentials"},
            )
        client = self.client

        async with self._lock_for(hp_hash):
            try:
                fresh = await self._async_with_reauth(
                    lambda: client.async_get_basic_settings(hp_hash)
                )
                await self._async_with_reauth(
                    lambda: client.async_set_basic_settings(
                        fresh, force=force, **overrides
                    )
                )
            except TngAirPendingError as err:
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="settings_pending",
                ) from err
            except TngAirError as err:
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="write_failed",
                    translation_placeholders={"error": str(err)},
                ) from err
        if self.connection_mode == MODE_LOCAL_READ_CLOUD_WRITE:
            self._cloud_write_pending[hp_hash] = time.monotonic()
            self._mark_local_pending(hp_hash)
        await self.async_request_refresh()

    async def async_update_thermostat(
        self,
        hp_hash: str,
        thermostat_id: int,
        *,
        force: bool = False,
        **overrides: Any,
    ) -> None:
        """Update thermostat settings via cloud RMW or local command queue."""
        if self.uses_local_writes:
            async with self._lock_for(hp_hash):
                cmd = LocalCommand(
                    day_temperature=overrides.get("day_temperature"),
                    night_temperature=overrides.get("night_temperature"),
                    day_night_enabled=overrides.get("day_night_enabled"),
                    weekly=overrides.get("weekly"),
                )
                if cmd.is_empty:
                    return
                self._enqueue_local_command(hp_hash, cmd)
            self.async_update_listeners()
            return

        if self.client is None:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="write_failed",
                translation_placeholders={"error": "Missing cloud credentials"},
            )
        client = self.client

        async with self._lock_for(hp_hash):
            try:
                fresh = await self._async_with_reauth(
                    lambda: client.async_get_thermostat(thermostat_id)
                )
                await self._async_with_reauth(
                    lambda: client.async_set_thermostat(
                        fresh, force=force, **overrides
                    )
                )
            except TngAirPendingError as err:
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="settings_pending",
                ) from err
            except TngAirError as err:
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="write_failed",
                    translation_placeholders={"error": str(err)},
                ) from err
        if self.connection_mode == MODE_LOCAL_READ_CLOUD_WRITE:
            self._cloud_write_pending[hp_hash] = time.monotonic()
            self._mark_local_pending(hp_hash)
        await self.async_request_refresh()

    # --- Vacation mode -----------------------------------------------------

    async def async_set_vacation_temp(self, hp_hash: str, temp: float) -> None:
        """Update the Vacation target temperature; apply immediately if active."""
        state = self.get_vacation_state(hp_hash)
        state.vacation_temp = temp
        await self._async_save_vacation_state()

        if state.active:
            snap = self.data.snapshots.get(hp_hash) if self.data else None
            thermostat_id = snap.raw.get("ThermostatId") if snap else None
            if thermostat_id:
                await self.async_update_thermostat(
                    hp_hash,
                    thermostat_id,
                    day_temperature=temp,
                    night_temperature=temp,
                    day_night_enabled=False,
                )
                return
        self.async_update_listeners()

    async def async_set_vacation_boiler_off(
        self, hp_hash: str, enabled: bool
    ) -> None:
        """Configure whether Vacation mode also turns off the boiler."""
        state = self.get_vacation_state(hp_hash)
        state.turn_off_boiler = enabled
        await self._async_save_vacation_state()
        self.async_update_listeners()

    async def async_set_vacation_mode(
        self,
        hp_hash: str,
        enable: bool,
        *,
        override_day_night_enabled: bool | None = None,
        override_heating_boost: bool | None = None,
    ) -> None:
        """Activate or deactivate Vacation mode, saving/restoring prior settings."""
        if self.uses_local_writes:
            await self._async_set_vacation_mode_local(
                hp_hash,
                enable,
                override_day_night_enabled=override_day_night_enabled,
                override_heating_boost=override_heating_boost,
            )
            return

        if self.client is None:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="write_failed",
                translation_placeholders={"error": "Missing cloud credentials"},
            )
        client = self.client

        async with self._lock_for(hp_hash):
            state = self.get_vacation_state(hp_hash)
            if enable == state.active:
                return

            snap = self.data.snapshots.get(hp_hash) if self.data else None
            thermostat_id = snap.raw.get("ThermostatId") if snap else None
            energy_state = self.get_energy_state(hp_hash)
            need_basic = (
                (state.turn_off_boiler or energy_state.paused_boiler_by_energy)
                if enable
                else (state.saved_boiler_on is True)
                or (override_heating_boost is not None)
            )

            try:
                fresh_thermostat: ThermostatSettings | None = None
                fresh_basic: BasicSettings | None = None

                if thermostat_id:
                    fresh_thermostat = await self._async_with_reauth(
                        lambda: client.async_get_thermostat(thermostat_id)
                    )
                if need_basic:
                    fresh_basic = await self._async_with_reauth(
                        lambda: client.async_get_basic_settings(hp_hash)
                    )

                # Pre-check pending flags on both targets before issuing any write.
                if (fresh_thermostat and fresh_thermostat.settings_pending) or (
                    fresh_basic and fresh_basic.pending
                ):
                    raise HomeAssistantError(
                        translation_domain=DOMAIN,
                        translation_key="settings_pending",
                    )

                if enable:
                    if fresh_thermostat is not None and state.saved_day_temp is None:
                        state.saved_day_temp = fresh_thermostat.day_temperature
                        state.saved_night_temp = fresh_thermostat.night_temperature
                        state.saved_day_night_enabled = (
                            fresh_thermostat.day_night_enabled
                        )
                    if state.saved_boiler_on is None:
                        if energy_state.paused_boiler_by_energy:
                            state.saved_boiler_on = (
                                energy_state.baseline_boiler_on
                                if energy_state.baseline_boiler_on is not None
                                else True
                            )
                            energy_state.paused_boiler_by_energy = False
                            await self._async_save_energy_state()
                        elif fresh_basic is not None:
                            state.saved_boiler_on = fresh_basic.boiler_on

                    if fresh_thermostat is not None:
                        await self._async_with_reauth(
                            lambda: client.async_set_thermostat(
                                fresh_thermostat,
                                day_temperature=state.vacation_temp,
                                night_temperature=state.vacation_temp,
                                day_night_enabled=False,
                            )
                        )
                        await self._async_save_vacation_state()

                    if (
                        state.turn_off_boiler
                        and fresh_basic is not None
                        and fresh_basic.boiler_on
                    ):
                        await self._async_with_reauth(
                            lambda: client.async_set_basic_settings(
                                fresh_basic, boiler_on=False
                            )
                        )

                    state.active = True
                else:
                    if fresh_thermostat is not None and (
                        state.saved_day_temp is not None
                        or override_day_night_enabled is not None
                    ):
                        target_day_night = (
                            override_day_night_enabled
                            if override_day_night_enabled is not None
                            else state.saved_day_night_enabled
                        )
                        await self._async_with_reauth(
                            lambda: client.async_set_thermostat(
                                fresh_thermostat,
                                day_temperature=state.saved_day_temp,
                                night_temperature=state.saved_night_temp,
                                day_night_enabled=target_day_night,
                            )
                        )

                    basic_overrides: dict[str, Any] = {}
                    if (
                        state.saved_boiler_on is True
                        and fresh_basic is not None
                        and not fresh_basic.boiler_on
                    ):
                        basic_overrides["boiler_on"] = True
                    if override_heating_boost is not None:
                        basic_overrides["heating_boost"] = override_heating_boost

                    if basic_overrides and fresh_basic is not None:
                        await self._async_with_reauth(
                            lambda: client.async_set_basic_settings(
                                fresh_basic, **basic_overrides
                            )
                        )

                    state.active = False
                    state.saved_day_temp = None
                    state.saved_night_temp = None
                    state.saved_day_night_enabled = None
                    state.saved_boiler_on = None

                await self._async_save_vacation_state()
            except TngAirPendingError as err:
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="settings_pending",
                ) from err
            except TngAirError as err:
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="write_failed",
                    translation_placeholders={"error": str(err)},
                ) from err

        if self.connection_mode == MODE_LOCAL_READ_CLOUD_WRITE:
            self._cloud_write_pending[hp_hash] = time.monotonic()
            self._mark_local_pending(hp_hash)
        await self.async_request_refresh()

    async def _async_set_vacation_mode_local(
        self,
        hp_hash: str,
        enable: bool,
        *,
        override_day_night_enabled: bool | None = None,
        override_heating_boost: bool | None = None,
    ) -> None:
        """Activate/deactivate Vacation mode in local/hybrid mode in one atomic frame."""
        async with self._lock_for(hp_hash):
            state = self.get_vacation_state(hp_hash)
            if enable == state.active:
                return

            snap = self.data.snapshots.get(hp_hash) if self.data else None
            tid = snap.raw.get("ThermostatId") if snap else None
            thermostat = self.data.thermostats.get(tid) if (self.data and tid) else None
            basic = self.data.basic_settings.get(hp_hash) if self.data else None

            if enable:
                energy_state = self.get_energy_state(hp_hash)
                if thermostat is not None and state.saved_day_temp is None:
                    state.saved_day_temp = thermostat.day_temperature
                    state.saved_night_temp = thermostat.night_temperature
                    state.saved_day_night_enabled = thermostat.day_night_enabled
                if state.saved_boiler_on is None:
                    if energy_state.paused_boiler_by_energy:
                        state.saved_boiler_on = (
                            energy_state.baseline_boiler_on
                            if energy_state.baseline_boiler_on is not None
                            else True
                        )
                        energy_state.paused_boiler_by_energy = False
                        await self._async_save_energy_state()
                    elif basic is not None:
                        state.saved_boiler_on = basic.boiler_on

                boiler_off = (
                    False
                    if (state.turn_off_boiler and basic is not None and basic.boiler_on)
                    else None
                )
                cmd = LocalCommand(
                    day_temperature=state.vacation_temp,
                    night_temperature=state.vacation_temp,
                    day_night_enabled=False,
                    boiler_on=boiler_off,
                )
                state.active = True
            else:
                target_day_night = (
                    override_day_night_enabled
                    if override_day_night_enabled is not None
                    else state.saved_day_night_enabled
                )
                boiler_restore = (
                    True
                    if (
                        state.saved_boiler_on is True
                        and basic is not None
                        and not basic.boiler_on
                    )
                    else None
                )
                cmd = LocalCommand(
                    day_temperature=state.saved_day_temp,
                    night_temperature=state.saved_night_temp,
                    day_night_enabled=target_day_night,
                    boiler_on=boiler_restore,
                    heating_boost=override_heating_boost,
                )
                state.active = False
                state.saved_day_temp = None
                state.saved_night_temp = None
                state.saved_day_night_enabled = None
                state.saved_boiler_on = None

            if not cmd.is_empty:
                self._enqueue_local_command(hp_hash, cmd)
            await self._async_save_vacation_state()

        self.async_update_listeners()

    # --- Adaptive equitherm control ---------------------------------------

    def _read_aggregated_room_temp(
        self, config: AdaptiveConfig
    ) -> tuple[float | None, dict[str, float]]:
        """Read and aggregate one or more configured external room temperature sensors."""
        entities: list[str] = list(config.room_temp_entities or [])
        if not entities and config.room_temp_entity:
            entities = [config.room_temp_entity]
        readings: dict[str, float] = {}
        for eid in entities:
            val = self._read_ha_float(eid)
            if val is not None:
                readings[eid] = round(val, 2)
        agg = aggregate_room_temperatures(readings, config.room_temp_aggregation)
        return agg, readings

    def _read_ha_energy_kwh(self, entity_id: str | None) -> float | None:
        """Read a HA energy sensor and normalize Wh/kWh/MWh to kWh."""
        if not entity_id:
            return None
        st = self.hass.states.get(entity_id)
        if st is None or st.state in ("unknown", "unavailable", "none", ""):
            return None
        try:
            val = float(st.state)
        except (TypeError, ValueError):
            return None
        unit = (
            str((st.attributes or {}).get("unit_of_measurement") or "kWh")
            .strip()
            .lower()
        )
        if unit == "wh":
            return val / 1000.0
        if unit == "mwh":
            return val * 1000.0
        return val

    def get_adaptive_config(self) -> AdaptiveConfig:
        """Read adaptive equitherm configuration from config entry options."""
        raw_rooms = self._opt_or_data(CONF_ADAPTIVE_ROOM_TEMP_ENTITIES, None)
        single_room = self._opt_or_data(CONF_ADAPTIVE_ROOM_TEMP_ENTITY, None) or None
        room_list: list[str] = []
        if isinstance(raw_rooms, list):
            room_list = [str(x).strip() for x in raw_rooms if x and str(x).strip()]
        elif isinstance(raw_rooms, str) and raw_rooms.strip():
            room_list = [raw_rooms.strip()]
        if not room_list and single_room:
            room_list = [single_room]
        return AdaptiveConfig(
            outdoor_temp_entity=self._opt_or_data(
                CONF_ADAPTIVE_OUTDOOR_TEMP_ENTITY, None
            )
            or None,
            outdoor_humidity_entity=self._opt_or_data(
                CONF_ADAPTIVE_OUTDOOR_HUMIDITY_ENTITY, None
            )
            or None,
            weather_entity=self._opt_or_data(CONF_ADAPTIVE_WEATHER_ENTITY, None)
            or None,
            room_temp_entity=single_room or (room_list[0] if len(room_list) == 1 else None),
            room_temp_entities=room_list,
            room_temp_aggregation=str(
                self._opt_or_data(
                    CONF_ADAPTIVE_ROOM_TEMP_AGGREGATION,
                    DEFAULT_ADAPTIVE_ROOM_TEMP_AGGREGATION,
                )
            ),
            aggressiveness=str(
                self._opt_or_data(
                    CONF_ADAPTIVE_AGGRESSIVENESS, DEFAULT_ADAPTIVE_AGGRESSIVENESS
                )
            ),
            min_water_temp=int(
                self._opt_or_data(
                    CONF_ADAPTIVE_MIN_WATER_TEMP, DEFAULT_ADAPTIVE_MIN_WATER_TEMP
                )
            ),
            max_water_temp=int(
                self._opt_or_data(
                    CONF_ADAPTIVE_MAX_WATER_TEMP, DEFAULT_ADAPTIVE_MAX_WATER_TEMP
                )
            ),
            max_offset=float(
                self._opt_or_data(CONF_ADAPTIVE_MAX_OFFSET, DEFAULT_ADAPTIVE_MAX_OFFSET)
            ),
            update_interval_min=int(
                self._opt_or_data(
                    CONF_ADAPTIVE_UPDATE_INTERVAL, DEFAULT_ADAPTIVE_UPDATE_INTERVAL
                )
            ),
        )

    def get_adaptive_state(self, hp_hash: str) -> AdaptiveState:
        """Return (creating if needed) the per-pump adaptive controller state."""
        state = self._adaptive.get(hp_hash)
        if state is None:
            state = AdaptiveState()
            self._adaptive[hp_hash] = state
        return state

    def get_adaptive_decision(self, hp_hash: str) -> AdaptiveDecision | None:
        """Return the most recent adaptive evaluation breakdown for a pump."""
        return self._adaptive_decisions.get(hp_hash)

    def _adaptive_lock_for(self, hp_hash: str) -> asyncio.Lock:
        lock = self._adaptive_locks.get(hp_hash)
        if lock is None:
            lock = asyncio.Lock()
            self._adaptive_locks[hp_hash] = lock
        return lock

    async def _async_save_adaptive_state(self) -> None:
        """Persist adaptive state (baseline curves & learned buckets) to HA Store."""
        await self._adaptive_store.async_save(
            {hp_hash: state.to_dict() for hp_hash, state in self._adaptive.items()}
        )

    def _current_pump_curve(
        self, hp_hash: str, data: TngAirData | None = None
    ) -> dict[str, int] | None:
        """Extract the current 5-point equitherm curve for ``hp_hash``."""
        src = data or self.data
        if src is None:
            return None
        basic = src.basic_settings.get(hp_hash)
        snap = src.snapshots.get(hp_hash)
        if basic and basic.equit_curve == EQUIT_CURVE_CUSTOM and basic.equitherm_curve:
            norm = normalize_curve(basic.equitherm_curve)
            if norm is not None:
                return norm
        if snap and snap.equitherm_curve:
            norm = normalize_curve(snap.equitherm_curve)
            if norm is not None:
                return norm
        if basic and basic.equitherm_curve:
            return normalize_curve(basic.equitherm_curve)
        return None

    def _sync_adaptive_baseline_from_manual_edit(
        self, hp_hash: str, overrides: dict[str, Any]
    ) -> None:
        """Adopt a user's manual equitherm curve edit as the new adaptive baseline."""
        state = self._adaptive.get(hp_hash)
        if state is None or not state.enabled:
            return
        cur_off = state.last_applied_offset or 0
        cfg = self.get_adaptive_config()
        base = dict(state.baseline_curve or self._current_pump_curve(hp_hash) or {})
        displayed = (
            shift_curve(
                state.baseline_curve,
                cur_off,
                min_water_temp=cfg.min_water_temp,
                max_water_temp=cfg.max_water_temp,
            )
            if state.baseline_curve is not None and cur_off != 0
            else None
        )
        edited_any = False
        for opt_key, short in (
            ("equitherm_p20", "P20"),
            ("equitherm_p10", "P10"),
            ("equitherm_p0", "P0"),
            ("equitherm_m10", "M10"),
            ("equitherm_m20", "M20"),
        ):
            val = overrides.get(opt_key)
            if val is None:
                continue
            int_val = int(round(float(val)))
            if displayed is not None and int_val == displayed[short]:
                continue
            base[short] = max(15, min(55, int_val - cur_off))
            edited_any = True
        if not edited_any:
            return
        norm = normalize_curve(base)
        if norm is not None:
            state.baseline_curve = norm
            state.integral = 0.0
            state.steady_minutes = 0.0
            state.last_applied_offset = cur_off
            state.last_write_ts = time.time()
            self.hass.async_create_task(self._async_save_adaptive_state())
            _LOGGER.info(
                "Updated adaptive baseline curve for %s from manual edit (offset=%+d): %s",
                hp_hash,
                cur_off,
                norm,
            )

    def _read_ha_float(self, entity_id: str | None) -> float | None:
        """Read a numeric state from another Home Assistant entity safely."""
        if not entity_id:
            return None
        st = self.hass.states.get(entity_id)
        if st is None or st.state in ("unknown", "unavailable", "none", ""):
            return None
        try:
            return float(st.state)
        except (TypeError, ValueError):
            return None

    def _read_ha_weather(
        self, entity_id: str | None
    ) -> tuple[str | None, float | None, float | None]:
        """Return ``(condition, humidity_pct, wind_speed_kmh)`` from a weather entity."""
        if not entity_id:
            return None, None, None
        st = self.hass.states.get(entity_id)
        if st is None or st.state in ("unknown", "unavailable", "none", ""):
            return None, None, None
        condition = str(st.state).strip().lower()
        attrs = st.attributes or {}

        humidity: float | None = None
        raw_hum = attrs.get("humidity")
        if raw_hum is not None:
            try:
                humidity = float(raw_hum)
            except (TypeError, ValueError):
                humidity = None

        wind_kmh: float | None = None
        raw_wind = attrs.get("wind_speed")
        if raw_wind is not None:
            try:
                wind_val = float(raw_wind)
                unit = str(attrs.get("wind_speed_unit") or "km/h").lower()
                if unit == "m/s":
                    wind_val *= 3.6
                elif unit == "mph":
                    wind_val *= 1.60934
                elif unit in ("kn", "kt", "knots"):
                    wind_val *= 1.852
                wind_kmh = round(wind_val, 1)
            except (TypeError, ValueError):
                wind_kmh = None

        return condition, humidity, wind_kmh

    async def _async_get_hourly_forecast(
        self, weather_entity: str | None
    ) -> list[dict[str, Any]]:
        """Fetch and cache hourly weather forecast items for 30 minutes."""
        if not weather_entity:
            return []
        now_mono = time.monotonic()
        if (
            self._hourly_forecast_cache is not None
            and self._hourly_forecast_cache[1] == weather_entity
            and (now_mono - self._hourly_forecast_cache[0]) < _FORECAST_CACHE_TTL_S
        ):
            return self._hourly_forecast_cache[2]

        items: list[dict[str, Any]] = []
        try:
            response = await self.hass.services.async_call(
                "weather",
                "get_forecasts",
                {"entity_id": weather_entity, "type": "hourly"},
                blocking=True,
                return_response=True,
            )
            raw = (
                response.get(weather_entity, {}).get("forecast", [])
                if isinstance(response, dict)
                else []
            )
            if isinstance(raw, list):
                items = [item for item in raw if isinstance(item, dict)]
        except Exception as err:  # noqa: BLE001 - optional weather service
            _LOGGER.debug(
                "Hourly weather forecast unavailable for %s: %s",
                weather_entity,
                err,
            )
        self._hourly_forecast_cache = (now_mono, weather_entity, items)
        return items

    @staticmethod
    def _extract_today_hourly_temps(
        forecasts: list[dict[str, Any]], now_local: datetime
    ) -> list[tuple[int, float]]:
        """Extract ``(hour, temperature_c)`` pairs for the current local date."""
        today = now_local.date()
        out: list[tuple[int, float]] = []
        for item in forecasts:
            temp = item.get("temperature")
            dt_str = item.get("datetime")
            if temp is None or not dt_str:
                continue
            parsed = dt_util.parse_datetime(dt_str)
            if parsed is None:
                continue
            loc = dt_util.as_local(parsed)
            if loc.date() == today:
                out.append((loc.hour, float(temp)))
        return out

    @staticmethod
    def _extract_morning_sunny_ratio(
        forecasts: list[dict[str, Any]], target_date: Any
    ) -> float | None:
        """Compute fraction of sunny/partlycloudy hours between 08:00 and 13:00."""
        conds: list[str] = []
        for item in forecasts:
            dt_str = item.get("datetime")
            if not dt_str:
                continue
            parsed = dt_util.parse_datetime(dt_str)
            if parsed is None:
                continue
            loc = dt_util.as_local(parsed)
            if loc.date() == target_date and 8 <= loc.hour <= 13:
                cond = str(item.get("condition") or "").strip().lower()
                if cond:
                    conds.append(cond)
        if not conds:
            return None
        sunny_hrs = sum(1 for c in conds if c in SUNNY_FORECAST_CONDITIONS)
        return round(sunny_hrs / len(conds), 3)

    async def _async_get_forecast_delta(
        self, weather_entity: str | None, current_outdoor_temp: float | None
    ) -> float | None:
        """Return predicted outdoor temp change over the next 3-6 hours (cached 30 min)."""
        if not weather_entity or current_outdoor_temp is None:
            return None
        forecasts = await self._async_get_hourly_forecast(weather_entity)
        avg_temp: float | None = None
        if forecasts:
            now_utc = dt_util.utcnow()
            window_temps: list[float] = []
            for item in forecasts:
                temp = item.get("temperature")
                if temp is None:
                    continue
                dt_str = item.get("datetime")
                parsed = dt_util.parse_datetime(dt_str) if dt_str else None
                if parsed is not None:
                    if parsed.tzinfo is None:
                        parsed = parsed.replace(tzinfo=now_utc.tzinfo)
                    ahead_h = (parsed - now_utc).total_seconds() / 3600.0
                    if 2.0 <= ahead_h <= 6.5:
                        window_temps.append(float(temp))
            if not window_temps:
                window_temps = [
                    float(item["temperature"])
                    for item in forecasts[2:6]
                    if item.get("temperature") is not None
                ]
            if window_temps:
                avg_temp = sum(window_temps) / len(window_temps)
        if avg_temp is None:
            return None
        return round(avg_temp - current_outdoor_temp, 2)

    async def async_set_adaptive_enabled(self, hp_hash: str, enable: bool) -> None:
        """Enable or disable adaptive equitherm control, saving/restoring baseline curve."""
        async with self._adaptive_lock_for(hp_hash):
            state = self.get_adaptive_state(hp_hash)
            if enable == state.enabled:
                return

            if enable:
                if state.restore_pending and state.baseline_curve is not None:
                    # Keep the original pre-adaptive baseline after a failed restore.
                    _LOGGER.info(
                        "Re-enabled adaptive equitherm for %s keeping saved baseline=%s",
                        hp_hash,
                        state.baseline_curve,
                    )
                else:
                    cur_curve = self._current_pump_curve(hp_hash)
                    if cur_curve is None:
                        raise HomeAssistantError(
                            translation_domain=DOMAIN, translation_key="not_loaded"
                        )
                    state.baseline_curve = dict(cur_curve)
                    _LOGGER.info(
                        "Enabled adaptive equitherm for %s (saved baseline=%s)",
                        hp_hash,
                        state.baseline_curve,
                    )
                state.enabled = True
                state.restore_pending = False
                state.last_energy_offset = 0.0
                state.last_eval_ts = time.time()
                state.last_write_ts = None
                state.steady_minutes = 0.0
                await self._async_save_adaptive_state()
            else:
                baseline = dict(state.baseline_curve) if state.baseline_curve else None
                state.enabled = False
                state.last_applied_offset = None
                state.last_energy_offset = 0.0
                state.last_eval_ts = None
                state.steady_minutes = 0.0
                state.restore_pending = False
                await self._async_save_adaptive_state()
                _LOGGER.info(
                    "Disabled adaptive equitherm for %s (restoring baseline=%s)",
                    hp_hash,
                    baseline,
                )
                if baseline is not None:
                    try:
                        await self.async_update_basic_settings(
                            hp_hash,
                            from_adaptive=True,
                            equitherm_p20=baseline["P20"],
                            equitherm_p10=baseline["P10"],
                            equitherm_p0=baseline["P0"],
                            equitherm_m10=baseline["M10"],
                            equitherm_m20=baseline["M20"],
                        )
                    except HomeAssistantError as err:
                        state.restore_pending = True
                        _LOGGER.warning(
                            "Could not immediately restore baseline curve for %s: %s",
                            hp_hash,
                            err,
                        )

        await self._async_evaluate_adaptive(hp_hash)

    async def async_reset_adaptive_learning(
        self, hp_hash: str | None = None
    ) -> None:
        """Clear learned bucket offsets and integral term for one or all pumps."""
        targets = (
            [hp_hash]
            if hp_hash
            else list(
                self._adaptive.keys()
                or (self.data.snapshots.keys() if self.data else [])
            )
        )
        for target in targets:
            async with self._adaptive_lock_for(target):
                state = self.get_adaptive_state(target)
                state.reset_learning()
                state.last_write_ts = None
                _LOGGER.info("Reset adaptive equitherm learning for %s", target)
        await self._async_save_adaptive_state()
        for target in targets:
            await self._async_evaluate_adaptive(target)

    async def async_apply_learned_curve(self, hp_hash: str) -> dict[str, int]:
        """Write the auto-calibrated curve into the pump and reset learned offsets."""
        cfg = self.get_adaptive_config()
        async with self._adaptive_lock_for(hp_hash):
            state = self.get_adaptive_state(hp_hash)
            rec = recommend_calibrated_curve(
                state.baseline_curve,
                state.learned_buckets,
                min_water_temp=cfg.min_water_temp,
                max_water_temp=cfg.max_water_temp,
            )
            if rec is None:
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="no_learned_curve",
                )
            await self.async_update_basic_settings(
                hp_hash,
                from_adaptive=True,
                heating_mode=HEATING_MODE_EQUITHERM,
                equit_curve=EQUIT_CURVE_CUSTOM,
                equitherm_p20=rec["P20"],
                equitherm_p10=rec["P10"],
                equitherm_p0=rec["P0"],
                equitherm_m10=rec["M10"],
                equitherm_m20=rec["M20"],
            )
            state.baseline_curve = dict(rec)
            state.reset_learning()
            state.last_applied_offset = 0
            state.last_energy_offset = 0.0
            state.last_write_ts = time.time()
            await self._async_save_adaptive_state()
            _LOGGER.info(
                "Applied auto-calibrated equitherm curve for %s: %s",
                hp_hash,
                rec,
            )
        await self._async_evaluate_adaptive(hp_hash)
        return rec

    async def _async_evaluate_adaptive(
        self, hp_hash: str, *, data_override: TngAirData | None = None
    ) -> None:
        """Run one adaptive equitherm tick and write shifted curve if needed."""
        data = data_override or self.data
        if data is None:
            return
        snap = data.snapshots.get(hp_hash)
        if snap is None:
            return
        tid = snap.raw.get("ThermostatId")
        thermostat = data.thermostats.get(tid) if tid else None
        basic = data.basic_settings.get(hp_hash)
        telemetry = data.local_telemetry.get(hp_hash)
        config = self.get_adaptive_config()

        async with self._adaptive_lock_for(hp_hash):
            state = self.get_adaptive_state(hp_hash)

            # Determine active room temperature (supports multi-room aggregation).
            ext_room, room_readings = self._read_aggregated_room_temp(config)
            self._room_sensors_used[hp_hash] = room_readings
            room_temp = (
                ext_room
                if ext_room is not None
                else (
                    thermostat.current_temperature
                    if thermostat is not None
                    else snap.room_temperature
                )
            )
            target_room = (
                thermostat.active_target_temperature(dt_util.now())
                if thermostat is not None
                else None
            )

            # Determine outdoor temp, humidity, weather condition, wind, forecast.
            ext_outdoor = self._read_ha_float(config.outdoor_temp_entity)
            outdoor_temp = (
                ext_outdoor if ext_outdoor is not None else snap.air_temperature
            )
            weather_cond, weather_hum, wind_kmh = self._read_ha_weather(
                config.weather_entity
            )
            ext_hum = self._read_ha_float(config.outdoor_humidity_entity)
            outdoor_humidity = ext_hum if ext_hum is not None else weather_hum
            forecast_delta = (
                await self._async_get_forecast_delta(
                    config.weather_entity, outdoor_temp
                )
                if state.enabled
                else None
            )

            # Determine if the pump is currently busy heating the DHW boiler.
            heating_on = bool(basic.heating_on) if basic is not None else snap.heating_on
            boiler_on = bool(basic.boiler_on) if basic is not None else snap.boiler_on
            if telemetry is not None:
                boiler_heating_now = (
                    telemetry.compressor_freq > 0 and telemetry.three_way_valve_boiler
                )
            else:
                boiler_heating_now = boiler_on and not heating_on

            energy_dec = self._energy_decisions.get(hp_hash)
            energy_offset = (
                energy_dec.heating_offset
                if energy_dec is not None and self.get_energy_state(hp_hash).enabled
                else 0.0
            )

            now_ts = time.time()
            health_summary = compute_compressor_health_summary(
                state.compressor_health, now_ts
            )
            inputs = AdaptiveInputs(
                now_ts=now_ts,
                heating_on=heating_on,
                vacation_active=self.get_vacation_state(hp_hash).active,
                boiler_heating_now=boiler_heating_now,
                defrost_active=bool(telemetry.defrost_active) if telemetry is not None else False,
                heating_boost=bool(basic.heating_boost) if basic is not None else False,
                telemetry_available=(telemetry is not None),
                local_uptime_min=(telemetry.uptime_minutes if telemetry is not None else None),
                short_cycling=bool(health_summary["short_cycling_detected"]),
                room_temp=room_temp,
                target_room_temp=target_room,
                outdoor_temp=outdoor_temp,
                outdoor_humidity=outdoor_humidity,
                weather_condition=weather_cond,
                wind_speed_kmh=wind_kmh,
                forecast_delta_c=forecast_delta,
                energy_offset_c=energy_offset,
                current_curve=self._current_pump_curve(hp_hash, data),
                current_heating_mode=basic.heating_mode if basic else None,
                current_equit_curve=basic.equit_curve if basic else None,
            )
            decision = evaluate_adaptive(state, config, inputs)
            self._adaptive_decisions[hp_hash] = decision

            wrote = False
            if decision.should_write and decision.target_curve is not None:
                try:
                    await self.async_update_basic_settings(
                        hp_hash,
                        from_adaptive=True,
                        heating_mode=HEATING_MODE_EQUITHERM,
                        equit_curve=EQUIT_CURVE_CUSTOM,
                        equitherm_p20=decision.target_curve["P20"],
                        equitherm_p10=decision.target_curve["P10"],
                        equitherm_p0=decision.target_curve["P0"],
                        equitherm_m10=decision.target_curve["M10"],
                        equitherm_m20=decision.target_curve["M20"],
                    )
                    state.last_applied_offset = decision.applied_offset
                    state.last_energy_offset = decision.energy_term
                    state.last_write_ts = inputs.now_ts
                    wrote = True
                    _LOGGER.info(
                        "Adaptive equitherm %s: offset %+d °C (total=%+.2f: P=%+.2f, I=%+.2f, RH=%+.2f, W=%+.2f, F=%+.2f, L=%+.2f, E=%+.2f [%s]) -> curve=%s",
                        hp_hash,
                        decision.applied_offset,
                        decision.total_offset,
                        decision.p_term,
                        decision.i_term,
                        decision.humidity_term,
                        decision.weather_term,
                        decision.forecast_term,
                        decision.learned_term,
                        decision.energy_term,
                        decision.bucket_key or "-",
                        decision.target_curve,
                    )
                except HomeAssistantError as err:
                    _LOGGER.debug(
                        "Adaptive equitherm write deferred for %s: %s",
                        hp_hash,
                        err,
                    )

            if wrote or decision.learned_updated:
                await self._async_save_adaptive_state()

        self.async_update_listeners()

    # --- PV (FVE) + HDO energy optimization -------------------------------

    def get_energy_config(self) -> EnergyConfig:
        """Read FVE + HDO optimization configuration from entry options."""
        return EnergyConfig(
            pv_power_entity=self._opt_or_data(CONF_ENERGY_PV_POWER_ENTITY, None)
            or None,
            grid_power_entity=self._opt_or_data(CONF_ENERGY_GRID_POWER_ENTITY, None)
            or None,
            grid_export_positive=bool(
                self._opt_or_data(
                    CONF_ENERGY_GRID_EXPORT_POSITIVE,
                    DEFAULT_ENERGY_GRID_EXPORT_POSITIVE,
                )
            ),
            battery_soc_entity=self._opt_or_data(CONF_ENERGY_BATTERY_SOC_ENTITY, None)
            or None,
            weather_entity=self._opt_or_data(CONF_ADAPTIVE_WEATHER_ENTITY, None)
            or None,
            surplus_start_w=int(
                self._opt_or_data(
                    CONF_ENERGY_SURPLUS_START_W, DEFAULT_ENERGY_SURPLUS_START_W
                )
            ),
            surplus_stop_w=int(
                self._opt_or_data(
                    CONF_ENERGY_SURPLUS_STOP_W, DEFAULT_ENERGY_SURPLUS_STOP_W
                )
            ),
            min_battery_soc=int(
                self._opt_or_data(
                    CONF_ENERGY_MIN_BATTERY_SOC, DEFAULT_ENERGY_MIN_BATTERY_SOC
                )
            ),
            pv_use_production=bool(
                self._opt_or_data(
                    CONF_ENERGY_PV_USE_PRODUCTION, DEFAULT_ENERGY_PV_USE_PRODUCTION
                )
            ),
            solar_boiler_temp=int(
                self._opt_or_data(
                    CONF_ENERGY_SOLAR_BOILER_TEMP, DEFAULT_ENERGY_SOLAR_BOILER_TEMP
                )
            ),
            solar_heating_boost=float(
                self._opt_or_data(
                    CONF_ENERGY_SOLAR_HEATING_BOOST, DEFAULT_ENERGY_SOLAR_HEATING_BOOST
                )
            ),
            defer_enabled=bool(
                self._opt_or_data(
                    CONF_ENERGY_DEFER_ENABLED, DEFAULT_ENERGY_DEFER_ENABLED
                )
            ),
            defer_start_hour=int(
                self._opt_or_data(
                    CONF_ENERGY_DEFER_START_HOUR, DEFAULT_ENERGY_DEFER_START_HOUR
                )
            ),
            defer_fallback_hour=int(
                self._opt_or_data(
                    CONF_ENERGY_DEFER_FALLBACK_HOUR, DEFAULT_ENERGY_DEFER_FALLBACK_HOUR
                )
            ),
            eco_boiler_temp=int(
                self._opt_or_data(
                    CONF_ENERGY_ECO_BOILER_TEMP, DEFAULT_ENERGY_ECO_BOILER_TEMP
                )
            ),
            night_dhw_enabled=bool(
                self._opt_or_data(
                    CONF_ENERGY_NIGHT_DHW_ENABLED, DEFAULT_ENERGY_NIGHT_DHW_ENABLED
                )
            ),
            night_dhw_mode=str(
                self._opt_or_data(
                    CONF_ENERGY_NIGHT_DHW_MODE,
                    NIGHT_DHW_MODE_AUTO
                    if self._opt_or_data(
                        CONF_ENERGY_NIGHT_DHW_ENABLED, DEFAULT_ENERGY_NIGHT_DHW_ENABLED
                    )
                    else DEFAULT_ENERGY_NIGHT_DHW_MODE,
                )
            ),
            night_dhw_start_hour=int(
                self._opt_or_data(
                    CONF_ENERGY_NIGHT_DHW_START_HOUR,
                    DEFAULT_ENERGY_NIGHT_DHW_START_HOUR,
                )
            ),
            night_dhw_end_hour=int(
                self._opt_or_data(
                    CONF_ENERGY_NIGHT_DHW_END_HOUR,
                    DEFAULT_ENERGY_NIGHT_DHW_END_HOUR,
                )
            ),
            midday_boiler_enabled=bool(
                self._opt_or_data(
                    CONF_ENERGY_MIDDAY_BOILER_ENABLED,
                    DEFAULT_ENERGY_MIDDAY_BOILER_ENABLED,
                )
            ),
            midday_start_hour=int(
                self._opt_or_data(
                    CONF_ENERGY_MIDDAY_START_HOUR, DEFAULT_ENERGY_MIDDAY_START_HOUR
                )
            ),
            midday_end_hour=int(
                self._opt_or_data(
                    CONF_ENERGY_MIDDAY_END_HOUR, DEFAULT_ENERGY_MIDDAY_END_HOUR
                )
            ),
            midday_boiler_boost=int(
                self._opt_or_data(
                    CONF_ENERGY_MIDDAY_BOILER_BOOST, DEFAULT_ENERGY_MIDDAY_BOILER_BOOST
                )
            ),
            hdo_entity=self._opt_or_data(CONF_ENERGY_HDO_ENTITY, None) or None,
            hdo_vt_schedule=str(
                self._opt_or_data(
                    CONF_ENERGY_HDO_VT_SCHEDULE, DEFAULT_ENERGY_HDO_VT_SCHEDULE
                )
                or ""
            ),
            vt_heating_offset=float(
                self._opt_or_data(
                    CONF_ENERGY_VT_HEATING_OFFSET, DEFAULT_ENERGY_VT_HEATING_OFFSET
                )
            ),
            pre_vt_boost=float(
                self._opt_or_data(CONF_ENERGY_PRE_VT_BOOST, DEFAULT_ENERGY_PRE_VT_BOOST)
            ),
            vt_defer_boiler=bool(
                self._opt_or_data(
                    CONF_ENERGY_VT_DEFER_BOILER, DEFAULT_ENERGY_VT_DEFER_BOILER
                )
            ),
            vt_boiler_off=bool(
                self._opt_or_data(
                    CONF_ENERGY_VT_BOILER_OFF, DEFAULT_ENERGY_VT_BOILER_OFF
                )
            ),
            vt_boiler_min_temp=float(
                self._opt_or_data(
                    CONF_ENERGY_VT_BOILER_MIN_TEMP, DEFAULT_ENERGY_VT_BOILER_MIN_TEMP
                )
            ),
            vt_heating_pause=bool(
                self._opt_or_data(
                    CONF_ENERGY_VT_HEATING_PAUSE, DEFAULT_ENERGY_VT_HEATING_PAUSE
                )
            ),
            vt_pause_min_outdoor_temp=float(
                self._opt_or_data(
                    CONF_ENERGY_VT_PAUSE_MIN_OUTDOOR_TEMP,
                    DEFAULT_ENERGY_VT_PAUSE_MIN_OUTDOOR_TEMP,
                )
            ),
            vt_pause_max_room_drop=float(
                self._opt_or_data(
                    CONF_ENERGY_VT_PAUSE_MAX_ROOM_DROP,
                    DEFAULT_ENERGY_VT_PAUSE_MAX_ROOM_DROP,
                )
            ),
            vt_battery_bypass_soc=int(
                self._opt_or_data(
                    CONF_ENERGY_VT_BATTERY_BYPASS_SOC,
                    DEFAULT_ENERGY_VT_BATTERY_BYPASS_SOC,
                )
            ),
            pv_forecast_today_entity=self._opt_or_data(
                CONF_ENERGY_PV_FORECAST_TODAY_ENTITY, None
            )
            or None,
            pv_forecast_tomorrow_entity=self._opt_or_data(
                CONF_ENERGY_PV_FORECAST_TOMORROW_ENTITY, None
            )
            or None,
            pv_forecast_min_kwh=float(
                self._opt_or_data(
                    CONF_ENERGY_PV_FORECAST_MIN_KWH,
                    DEFAULT_ENERGY_PV_FORECAST_MIN_KWH,
                )
            ),
            battery_capacity_kwh=float(
                self._opt_or_data(
                    CONF_ENERGY_BATTERY_CAPACITY_KWH,
                    DEFAULT_ENERGY_BATTERY_CAPACITY_KWH,
                )
            ),
            legionella_enabled=bool(
                self._opt_or_data(
                    CONF_ENERGY_LEGIONELLA_ENABLED,
                    DEFAULT_ENERGY_LEGIONELLA_ENABLED,
                )
            ),
            legionella_interval_days=int(
                self._opt_or_data(
                    CONF_ENERGY_LEGIONELLA_INTERVAL_DAYS,
                    DEFAULT_ENERGY_LEGIONELLA_INTERVAL_DAYS,
                )
            ),
            legionella_temp=int(
                self._opt_or_data(
                    CONF_ENERGY_LEGIONELLA_TEMP,
                    DEFAULT_ENERGY_LEGIONELLA_TEMP,
                )
            ),
            seasonal_enabled=bool(
                self._opt_or_data(
                    CONF_ENERGY_SEASONAL_ENABLED,
                    DEFAULT_ENERGY_SEASONAL_ENABLED,
                )
            ),
            summer_off_temp=float(
                self._opt_or_data(
                    CONF_ENERGY_SUMMER_OFF_TEMP,
                    DEFAULT_ENERGY_SUMMER_OFF_TEMP,
                )
            ),
            winter_on_temp=float(
                self._opt_or_data(
                    CONF_ENERGY_WINTER_ON_TEMP,
                    DEFAULT_ENERGY_WINTER_ON_TEMP,
                )
            ),
        )

    def get_energy_state(self, hp_hash: str) -> EnergyState:
        """Return (creating if needed) the per-pump FVE/HDO optimizer state."""
        state = self._energy.get(hp_hash)
        if state is None:
            state = EnergyState()
            self._energy[hp_hash] = state
        return state

    def get_energy_decision(self, hp_hash: str) -> EnergyDecision | None:
        """Return the most recent FVE/HDO optimization decision for a pump."""
        return self._energy_decisions.get(hp_hash)

    def _energy_lock_for(self, hp_hash: str) -> asyncio.Lock:
        lock = self._energy_locks.get(hp_hash)
        if lock is None:
            lock = asyncio.Lock()
            self._energy_locks[hp_hash] = lock
        return lock

    async def _async_save_energy_state(self) -> None:
        """Persist FVE/HDO optimizer state to HA Store."""
        await self._energy_store.async_save(
            {hp_hash: state.to_dict() for hp_hash, state in self._energy.items()}
        )

    def _sync_energy_baseline_from_manual_edit(
        self, hp_hash: str, boiler_temp: int
    ) -> None:
        """Adopt manual boiler setpoint as baseline, or hold override during eco/solar/VT."""
        state = self._energy.get(hp_hash)
        if state is None or not state.enabled:
            return
        cur_dec = self._energy_decisions.get(hp_hash)
        cur_mode = cur_dec.mode if cur_dec else "normal"
        if cur_mode in ("night_dhw_eco", "solar_deferral", "high_tariff", "solar_surplus"):
            state.manual_boiler_temp_override_mode = cur_mode
            state.manual_boiler_temp_override_until = (
                time.time() + MANUAL_BOILER_TEMP_OVERRIDE_S
            )
            _LOGGER.info(
                "Holding manual boiler temp %s °C for %s during %s (baseline remains %s °C)",
                boiler_temp,
                hp_hash,
                cur_mode,
                state.baseline_boiler_temp,
            )
            return
        state.baseline_boiler_temp = int(boiler_temp)
        state.manual_boiler_temp_override_mode = None
        state.manual_boiler_temp_override_until = None
        state.last_boiler_write_ts = time.time()
        self.hass.async_create_task(self._async_save_energy_state())
        _LOGGER.info(
            "Updated FVE/HDO baseline boiler temp for %s from manual edit: %s °C",
            hp_hash,
            boiler_temp,
        )

    def _sync_energy_switches_from_manual_edit(
        self,
        hp_hash: str,
        *,
        boiler_on: bool | None = None,
        heating_on: bool | None = None,
    ) -> None:
        """Respect manual boiler_on / heating_on toggles by clearing energy pause flags."""
        state = self._energy.get(hp_hash)
        if state is None or not state.enabled:
            return
        cur_dec = self._energy_decisions.get(hp_hash)
        in_vt = cur_dec is not None and cur_dec.mode == "high_tariff"
        changed = False
        if boiler_on is not None:
            state.baseline_boiler_on = bool(boiler_on)
            state.paused_boiler_by_energy = False
            if boiler_on is True and in_vt:
                state.manual_vt_boiler_override = True
            elif boiler_on is False:
                state.manual_vt_boiler_override = False
            changed = True
        if heating_on is not None:
            state.baseline_heating_on = bool(heating_on)
            state.paused_heating_by_energy = False
            if heating_on is True and state.seasonal.summer_standby_active:
                state.seasonal.summer_standby_active = False
                state.seasonal.manual_override_until = time.time() + 86400.0
            if heating_on is True and in_vt:
                state.manual_vt_heating_override = True
            elif heating_on is False:
                state.manual_vt_heating_override = False
            changed = True
        if changed:
            self.hass.async_create_task(self._async_save_energy_state())

    def _read_ha_power_w(self, entity_id: str | None) -> float | None:
        """Read a HA power sensor and normalize kW/MW to Watts."""
        if not entity_id:
            return None
        st = self.hass.states.get(entity_id)
        if st is None or st.state in ("unknown", "unavailable", "none", ""):
            return None
        try:
            val = float(st.state)
        except (TypeError, ValueError):
            return None
        unit = str((st.attributes or {}).get("unit_of_measurement") or "W").strip().lower()
        if unit == "kw":
            return val * 1000.0
        if unit == "mw":
            return val * 1_000_000.0
        return val

    def _read_ha_bool(self, entity_id: str | None) -> bool | None:
        """Read a HA binary_sensor state as bool (None if unavailable)."""
        if not entity_id:
            return None
        st = self.hass.states.get(entity_id)
        if st is None or st.state in ("unknown", "unavailable", "none", ""):
            return None
        return st.state.lower() in ("on", "true", "1")

    async def _async_is_sunny_day_expected(
        self, weather_entity: str | None, now_local: datetime, defer_start_hour: int
    ) -> bool | None:
        """Return True if daily/hourly weather forecast predicts sun for the target day."""
        if not weather_entity:
            return None
        target_date = (
            (now_local + timedelta(days=1)).date()
            if now_local.hour >= defer_start_hour
            else now_local.date()
        )
        target_iso = target_date.isoformat()
        now_mono = time.monotonic()
        if (
            self._sunny_cache is not None
            and self._sunny_cache[1] == weather_entity
            and self._sunny_cache[2] == target_iso
            and (now_mono - self._sunny_cache[0]) < _SUNNY_CACHE_TTL_S
        ):
            return self._sunny_cache[3]

        sunny: bool | None = None
        # 1. Try daily forecast first.
        try:
            response = await self.hass.services.async_call(
                "weather",
                "get_forecasts",
                {"entity_id": weather_entity, "type": "daily"},
                blocking=True,
                return_response=True,
            )
            forecasts = (
                response.get(weather_entity, {}).get("forecast", [])
                if isinstance(response, dict)
                else []
            )
            if isinstance(forecasts, list) and forecasts:
                matched_cond: str | None = None
                for item in forecasts:
                    if not isinstance(item, dict):
                        continue
                    dt_str = item.get("datetime")
                    parsed = dt_util.parse_datetime(dt_str) if dt_str else None
                    if parsed is not None:
                        local_d = dt_util.as_local(parsed).date()
                        if local_d == target_date:
                            matched_cond = str(item.get("condition") or "").strip().lower()
                            break
                if matched_cond is None:
                    idx = 1 if now_local.hour >= defer_start_hour else 0
                    if idx < len(forecasts) and isinstance(forecasts[idx], dict):
                        matched_cond = (
                            str(forecasts[idx].get("condition") or "").strip().lower()
                        )
                if matched_cond:
                    sunny = matched_cond in SUNNY_FORECAST_CONDITIONS
        except Exception as err:  # noqa: BLE001 - optional weather service
            _LOGGER.debug(
                "Daily weather forecast unavailable for %s: %s", weather_entity, err
            )

        # 2. Fallback to hourly forecast daytime ratio if daily was unavailable.
        if sunny is None:
            try:
                response = await self.hass.services.async_call(
                    "weather",
                    "get_forecasts",
                    {"entity_id": weather_entity, "type": "hourly"},
                    blocking=True,
                    return_response=True,
                )
                forecasts = (
                    response.get(weather_entity, {}).get("forecast", [])
                    if isinstance(response, dict)
                    else []
                )
                if isinstance(forecasts, list) and forecasts:
                    day_conds: list[str] = []
                    for item in forecasts:
                        if not isinstance(item, dict):
                            continue
                        dt_str = item.get("datetime")
                        parsed = dt_util.parse_datetime(dt_str) if dt_str else None
                        if parsed is None:
                            continue
                        loc = dt_util.as_local(parsed)
                        if loc.date() == target_date and 8 <= loc.hour <= 16:
                            cond = str(item.get("condition") or "").strip().lower()
                            if cond:
                                day_conds.append(cond)
                    if day_conds:
                        sunny_hrs = sum(
                            1 for c in day_conds if c in SUNNY_FORECAST_CONDITIONS
                        )
                        sunny = (sunny_hrs / len(day_conds)) >= 0.4
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug(
                    "Hourly sunny fallback unavailable for %s: %s",
                    weather_entity,
                    err,
                )

        self._sunny_cache = (now_mono, weather_entity, target_iso, sunny)
        return sunny

    async def _async_learn_dhw_from_history(self, hp_hash: str) -> None:
        """Analyze last 14 days of HA Recorder boiler_temperature history to seed DHW night window."""
        ent_reg = er.async_get(self.hass)
        entity_id = ent_reg.async_get_entity_id(
            "sensor", DOMAIN, f"{hp_hash}_boiler_temperature"
        )
        if not entity_id:
            return
        try:
            from homeassistant.components.recorder import get_instance
            from homeassistant.components.recorder.history import (
                state_changes_during_period,
            )

            end_utc = dt_util.utcnow()
            start_utc = end_utc - timedelta(days=14)
            recorder = get_instance(self.hass)
            history_map = await recorder.async_add_executor_job(
                lambda: state_changes_during_period(
                    self.hass,
                    start_utc,
                    end_utc,
                    entity_id,
                    no_attributes=True,
                )
            )
            raw_states = (
                history_map.get(entity_id, [])
                if isinstance(history_map, dict)
                else []
            )
            samples: list[tuple[datetime, float]] = []
            for st in raw_states:
                raw_val = (
                    st.get("s")
                    if isinstance(st, dict)
                    else getattr(st, "state", None)
                )
                if raw_val in (None, "", "unknown", "unavailable", "none"):
                    continue
                try:
                    temp_c = float(raw_val)
                except (TypeError, ValueError):
                    continue
                if isinstance(st, dict):
                    raw_ts = st.get("lu") or st.get("lc")
                    if raw_ts is None:
                        continue
                    dt_utc = dt_util.utc_from_timestamp(float(raw_ts))
                else:
                    dt_utc = getattr(st, "last_updated", None) or getattr(
                        st, "last_changed", None
                    )
                    if dt_utc is None:
                        continue
                samples.append((dt_util.as_local(dt_utc), temp_c))

            if not samples:
                return

            now_ts = time.time()
            learned = analyze_dhw_history(samples, scan_ts=now_ts)
            if learned.total_days <= 0:
                return

            async with self._energy_lock_for(hp_hash):
                state = self.get_energy_state(hp_hash)
                if (
                    state.dhw_profile.last_day_iso == learned.last_day_iso
                    and state.dhw_profile.today_draw_slots
                ):
                    learned.today_draw_slots = sorted(
                        set(learned.today_draw_slots)
                        | set(state.dhw_profile.today_draw_slots)
                    )
                state.dhw_profile = learned
                await self._async_save_energy_state()

            cfg = self.get_energy_config()
            vt_w = parse_time_windows(cfg.hdo_vt_schedule)
            wk_s, wk_e, wk_ok = compute_night_dhw_window(learned, False, vt_w)
            we_s, we_e, we_ok = compute_night_dhw_window(learned, True, vt_w)
            _LOGGER.info(
                "Learned DHW night setback for %s from 14d history (%d samples, %d wd/%d we days, %d/%d draws, learned=%s): weekday=%s, weekend=%s",
                hp_hash,
                len(samples),
                learned.weekday_days,
                learned.weekend_days,
                learned.weekday_draws,
                learned.weekend_draws,
                wk_ok or we_ok,
                format_minute_window(wk_s, wk_e),
                format_minute_window(we_s, we_e),
            )
            await self._async_evaluate_energy(hp_hash)
        except Exception as err:  # noqa: BLE001 - optional recorder component
            _LOGGER.warning(
                "DHW 14-day history learning failed for %s: %s", hp_hash, err
            )
            async with self._energy_lock_for(hp_hash):
                state = self.get_energy_state(hp_hash)
                if state.dhw_profile.total_days == 0:
                    state.dhw_profile.last_history_scan_ts = (
                        time.time() - DHW_HISTORY_RESCAN_S + 300.0
                    )

    async def async_set_energy_enabled(self, hp_hash: str, enable: bool) -> None:
        """Enable/disable FVE + HDO optimization, saving/restoring boiler setpoint."""
        async with self._energy_lock_for(hp_hash):
            state = self.get_energy_state(hp_hash)
            if enable == state.enabled:
                return
            basic = self.data.basic_settings.get(hp_hash) if self.data else None
            if enable:
                if basic is not None:
                    if not (state.restore_pending and state.baseline_boiler_temp is not None):
                        if basic.boiler_temp is not None:
                            state.baseline_boiler_temp = int(round(basic.boiler_temp))
                    state.baseline_boiler_on = bool(basic.boiler_on)
                    state.baseline_heating_on = bool(basic.heating_on)
                state.enabled = True
                state.restore_pending = False
                state.paused_boiler_by_energy = False
                state.paused_heating_by_energy = False
                state.vt_bypass_active = False
                state.vt_boiler_guard_active = False
                state.vt_outdoor_guard_active = False
                state.vt_room_guard_active = False
                state.manual_vt_boiler_override = False
                state.manual_vt_heating_override = False
                state.manual_boiler_temp_override_mode = None
                state.manual_boiler_temp_override_until = None
                state.last_boiler_write_ts = None
                await self._async_save_energy_state()
                _LOGGER.info(
                    "Enabled FVE/HDO optimization for %s (baseline boiler=%s °C)",
                    hp_hash,
                    state.baseline_boiler_temp,
                )
            else:
                baseline_boiler = state.baseline_boiler_temp
                restore_overrides: dict[str, Any] = {}
                if (
                    baseline_boiler is not None
                    and basic is not None
                    and basic.boiler_temp is not None
                    and int(round(basic.boiler_temp)) != baseline_boiler
                ):
                    restore_overrides["boiler_temp"] = baseline_boiler
                if state.paused_boiler_by_energy:
                    restore_b = (
                        state.baseline_boiler_on
                        if state.baseline_boiler_on is not None
                        else True
                    )
                    if basic is None or basic.boiler_on != restore_b:
                        restore_overrides["boiler_on"] = restore_b
                if state.paused_heating_by_energy:
                    restore_h = (
                        state.baseline_heating_on
                        if state.baseline_heating_on is not None
                        else True
                    )
                    if basic is None or basic.heating_on != restore_h:
                        restore_overrides["heating_on"] = restore_h

                state.enabled = False
                state.solar_active = False
                state.vt_bypass_active = False
                state.paused_boiler_by_energy = False
                state.paused_heating_by_energy = False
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
                state.surplus_since_ts = None
                state.deficit_since_ts = None
                state.restore_pending = False
                await self._async_save_energy_state()
                _LOGGER.info(
                    "Disabled FVE/HDO optimization for %s (restoring=%s)",
                    hp_hash,
                    restore_overrides or "none",
                )
                if restore_overrides:
                    try:
                        await self.async_update_basic_settings(
                            hp_hash,
                            from_adaptive=True,
                            **restore_overrides,
                        )
                    except HomeAssistantError as err:
                        state.restore_pending = True
                        _LOGGER.warning(
                            "Could not restore FVE/HDO baseline settings for %s: %s",
                            hp_hash,
                            err,
                        )

        await self._async_evaluate_controllers(hp_hash)

    async def _async_evaluate_controllers(
        self, hp_hash: str, *, data_override: TngAirData | None = None
    ) -> None:
        """Evaluate FVE/HDO optimizer first, then Adaptive Equitherm with its offset."""
        await self._async_evaluate_energy(hp_hash, data_override=data_override)
        if self.get_adaptive_state(hp_hash).enabled:
            await self._async_evaluate_adaptive(hp_hash, data_override=data_override)

    async def _async_evaluate_energy(
        self, hp_hash: str, *, data_override: TngAirData | None = None
    ) -> None:
        """Run one FVE + HDO optimization tick and adjust boiler setpoint if needed."""
        data = data_override or self.data
        if data is None:
            return
        snap = data.snapshots.get(hp_hash)
        if snap is None:
            return
        basic = data.basic_settings.get(hp_hash)
        config = self.get_energy_config()
        now_local = dt_util.now()

        async with self._energy_lock_for(hp_hash):
            state = self.get_energy_state(hp_hash)
            pv_w = self._read_ha_power_w(config.pv_power_entity)
            grid_w = self._read_ha_power_w(config.grid_power_entity)
            bat_soc = self._read_ha_float(config.battery_soc_entity)
            hdo_nt = self._read_ha_bool(config.hdo_entity)
            sunny_expected = (
                await self._async_is_sunny_day_expected(
                    config.weather_entity, now_local, config.defer_start_hour
                )
                if state.enabled and config.defer_enabled
                else None
            )

            boiler_on = bool(basic.boiler_on) if basic is not None else snap.boiler_on
            heating_on = (
                bool(basic.heating_on) if basic is not None else snap.heating_on
            )
            cur_boiler_set = (
                int(round(basic.boiler_temp))
                if basic is not None and basic.boiler_temp is not None
                else None
            )
            tid = snap.raw.get("ThermostatId")
            thermostat = data.thermostats.get(tid) if tid else None
            adaptive_cfg = self.get_adaptive_config()
            ext_outdoor = self._read_ha_float(adaptive_cfg.outdoor_temp_entity)
            outdoor_temp = (
                ext_outdoor if ext_outdoor is not None else snap.air_temperature
            )
            ext_room, room_readings = self._read_aggregated_room_temp(adaptive_cfg)
            self._room_sensors_used[hp_hash] = room_readings
            room_temp = (
                ext_room
                if ext_room is not None
                else (
                    thermostat.current_temperature
                    if thermostat is not None
                    else snap.room_temperature
                )
            )
            target_room = (
                thermostat.active_target_temperature(now_local)
                if thermostat is not None
                else None
            )

            now_ts = time.time()
            dhw_profile_changed = False
            if snap.current_boiler_temp is not None:
                dhw_profile_changed = record_live_boiler_sample(
                    state, now_ts, now_local, float(snap.current_boiler_temp)
                )
            telemetry = data.local_telemetry.get(hp_hash)
            if telemetry is not None:
                boiler_heating_now = (
                    telemetry.compressor_freq > 0 and telemetry.three_way_valve_boiler
                )
            else:
                boiler_heating_now = boiler_on and not heating_on
            dhw_profile_changed = (
                record_live_boiler_heating(
                    state,
                    now_ts,
                    boiler_heating_now,
                    snap.current_boiler_temp,
                    outdoor_temp,
                )
                or dhw_profile_changed
            )
            dhw_profile_changed = (
                record_live_pv_sample(state, now_local, pv_w)
                or dhw_profile_changed
            )
            dhw_profile_changed = (
                record_live_cooling_sample(
                    state, now_ts, heating_on, room_temp, outdoor_temp
                )
                or dhw_profile_changed
            )
            dhw_profile_changed = (
                record_outdoor_temp_for_season(state, now_ts, outdoor_temp)
                or dhw_profile_changed
            )
            pv_fc_today = self._read_ha_energy_kwh(config.pv_forecast_today_entity)
            pv_fc_tomorrow = self._read_ha_energy_kwh(
                config.pv_forecast_tomorrow_entity
            )

            today_hourly_temps: list[tuple[int, float]] | None = None
            morning_sunny_ratio: float | None = None
            if state.enabled and config.weather_entity and (
                config.midday_boiler_enabled or config.defer_enabled
            ):
                hourly_items = await self._async_get_hourly_forecast(
                    config.weather_entity
                )
                if hourly_items:
                    if config.midday_boiler_enabled:
                        today_hourly_temps = (
                            self._extract_today_hourly_temps(hourly_items, now_local)
                            or None
                        )
                    if config.defer_enabled:
                        target_date = (
                            (now_local + timedelta(days=1)).date()
                            if now_local.hour >= config.defer_start_hour
                            else now_local.date()
                        )
                        morning_sunny_ratio = self._extract_morning_sunny_ratio(
                            hourly_items, target_date
                        )

            if state.enabled and config.night_dhw_mode == NIGHT_DHW_MODE_AUTO:
                last_scan = state.dhw_profile.last_history_scan_ts
                if last_scan is None or (now_ts - last_scan) >= DHW_HISTORY_RESCAN_S:
                    state.dhw_profile.last_history_scan_ts = now_ts
                    dhw_profile_changed = True
                    self.hass.async_create_task(
                        self._async_learn_dhw_from_history(hp_hash)
                    )

            prev_sig = (
                state.solar_active,
                state.paused_boiler_by_energy,
                state.paused_heating_by_energy,
                state.legionella_active,
                state.legionella_abort_reason,
            )
            prev_leg_abort = state.legionella_abort_reason
            ad_health = compute_compressor_health_summary(
                self.get_adaptive_state(hp_hash).compressor_health, now_ts
            )
            vac_state = self.get_vacation_state(hp_hash)
            inputs = EnergyInputs(
                now_ts=now_ts,
                now_local=now_local,
                vacation_active=vac_state.active,
                vacation_turn_off_boiler=vac_state.turn_off_boiler,
                boiler_on=boiler_on,
                current_boiler_temp=cur_boiler_set,
                heating_on=heating_on,
                boiler_boost=bool(basic.boiler_boost) if basic is not None else False,
                heating_boost=bool(basic.heating_boost) if basic is not None else False,
                boiler_temperature=snap.current_boiler_temp,
                outdoor_temp=outdoor_temp,
                room_temp=room_temp,
                target_room_temp=target_room,
                pv_power_w=pv_w,
                grid_power_w=grid_w,
                battery_soc=bat_soc,
                hdo_low_tariff=hdo_nt,
                sunny_day_expected=sunny_expected,
                today_hourly_temps=today_hourly_temps,
                morning_sunny_ratio=morning_sunny_ratio,
                pv_forecast_today_kwh=pv_fc_today,
                pv_forecast_tomorrow_kwh=pv_fc_tomorrow,
                short_cycling=bool(ad_health["short_cycling_detected"]),
            )
            decision = evaluate_energy(state, config, inputs)
            self._energy_decisions[hp_hash] = decision
            if (
                state.legionella_abort_reason is not None
                and state.legionella_abort_reason != prev_leg_abort
            ):
                _LOGGER.warning(
                    "Anti-Legionella aborted for %s (reason=%s); restoring boiler target to %s °C",
                    hp_hash,
                    state.legionella_abort_reason,
                    decision.target_boiler_temp,
                )

            write_overrides: dict[str, Any] = {}
            if decision.should_write_boiler and decision.target_boiler_temp is not None:
                write_overrides["boiler_temp"] = decision.target_boiler_temp
            if (
                decision.should_write_boiler_on
                and decision.target_boiler_on is not None
            ):
                write_overrides["boiler_on"] = decision.target_boiler_on
            if (
                decision.should_write_heating_on
                and decision.target_heating_on is not None
            ):
                write_overrides["heating_on"] = decision.target_heating_on

            wrote = False
            if write_overrides:
                try:
                    await self.async_update_basic_settings(
                        hp_hash,
                        from_adaptive=True,
                        **write_overrides,
                    )
                    if "boiler_temp" in write_overrides:
                        state.last_boiler_write_ts = inputs.now_ts
                    if write_overrides.get("boiler_on") is True:
                        state.paused_boiler_by_energy = False
                    if write_overrides.get("heating_on") is True:
                        state.paused_heating_by_energy = False
                    wrote = True
                    _LOGGER.info(
                        "FVE/HDO %s (%s): applied %s (heating_offset=%+.1f °C, export=%s W, bat=%s%%, VT=%s, bypass=%s, sunny=%s)",
                        hp_hash,
                        decision.mode,
                        write_overrides,
                        decision.heating_offset,
                        decision.grid_export_w,
                        decision.battery_soc,
                        decision.is_high_tariff,
                        decision.battery_vt_bypass,
                        decision.sunny_day_expected,
                    )
                except HomeAssistantError as err:
                    _LOGGER.debug(
                        "FVE/HDO write deferred for %s: %s", hp_hash, err
                    )

            cur_sig = (
                state.solar_active,
                state.paused_boiler_by_energy,
                state.paused_heating_by_energy,
                state.legionella_active,
                state.legionella_abort_reason,
            )
            if wrote or cur_sig != prev_sig or dhw_profile_changed:
                await self._async_save_energy_state()

        self.async_update_listeners()
