"""Data update coordinator for TnG-Air."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass
from datetime import timedelta
from typing import Any, TypeVar

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    BasicSettings,
    HeatPumpSnapshot,
    ThermostatSettings,
    TngAirAuthError,
    TngAirClient,
    TngAirError,
    TngAirPendingError,
)
from .const import (
    CONF_PASSWORD,
    CONF_SCAN_INTERVAL,
    CONF_USERNAME,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_VACATION_TEMP,
    DOMAIN,
    VACATION_STORE_VERSION,
)

_LOGGER = logging.getLogger(__name__)

_T = TypeVar("_T")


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


class TngAirData:
    """One refresh: snapshots + thermostat settings + basic settings, keyed for lookup."""

    def __init__(
        self,
        snapshots: dict[str, HeatPumpSnapshot],
        thermostats: dict[int, ThermostatSettings],
        basic_settings: dict[str, BasicSettings],
    ) -> None:
        """Store the views by heat-pump hash / thermostat id."""
        self.snapshots = snapshots
        self.thermostats = thermostats
        self.basic_settings = basic_settings


class TngAirCoordinator(DataUpdateCoordinator[TngAirData]):
    """Fetches all heat pump data and serializes writes per pump."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialise the coordinator from a config entry."""
        scan_interval = entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=scan_interval),
        )
        self.entry = entry
        self.client = TngAirClient(
            async_get_clientsession(hass),
            entry.data[CONF_USERNAME],
            entry.data[CONF_PASSWORD],
        )
        self._login_lock = asyncio.Lock()
        self._login_generation = 0
        self._write_locks: dict[str, asyncio.Lock] = {}
        self._store: Store[dict[str, dict[str, Any]]] = Store(
            hass, VACATION_STORE_VERSION, f"{DOMAIN}.{entry.entry_id}.vacation"
        )
        self._vacation: dict[str, VacationState] = {}

    def _lock_for(self, hp_hash: str) -> asyncio.Lock:
        """Return the per-pump write lock."""
        lock = self._write_locks.get(hp_hash)
        if lock is None:
            lock = asyncio.Lock()
            self._write_locks[hp_hash] = lock
        return lock

    async def async_load_state(self) -> None:
        """Load persisted Vacation mode states from HA storage."""
        raw = await self._store.async_load()
        if isinstance(raw, dict):
            self._vacation = {
                hp_hash: VacationState.from_dict(item)
                for hp_hash, item in raw.items()
                if isinstance(item, dict)
            }

    def get_vacation_state(self, hp_hash: str) -> VacationState:
        """Return the Vacation state for ``hp_hash``, initializing if absent."""
        state = self._vacation.get(hp_hash)
        if state is None:
            state = VacationState()
            self._vacation[hp_hash] = state
        return state

    async def _async_save_vacation_state(self) -> None:
        """Persist Vacation mode states to HA storage."""
        payload = {hp_hash: state.to_dict() for hp_hash, state in self._vacation.items()}
        await self._store.async_save(payload)

    async def _async_ensure_login(self, failed_generation: int | None = None) -> None:
        """Log in if not authenticated or if the caller observed an expired session."""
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
        await self._async_ensure_login()
        gen = self._login_generation
        try:
            return await fn()
        except TngAirAuthError:
            self.client.invalidate_session()
            await self._async_ensure_login(failed_generation=gen)
            return await fn()

    async def _async_update_data(self) -> TngAirData:
        """Fetch snapshots + thermostats + basic settings, re-authenticating if needed."""
        try:
            snapshots = await self._async_with_reauth(self._fetch_snapshots)
        except TngAirAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except TngAirError as err:
            raise UpdateFailed(str(err)) from err

        return await self._collect(snapshots)

    async def _collect(self, snapshots: dict[str, HeatPumpSnapshot]) -> TngAirData:
        """Assemble the full dataset in parallel; sub-fetch failures degrade gracefully."""
        thermostat_ids = [
            tid
            for snap in snapshots.values()
            if (tid := snap.raw.get("ThermostatId"))
        ]
        hp_hashes = list(snapshots.keys())

        thermostat_tasks = [
            self._async_with_reauth(
                lambda tid=tid: self.client.async_get_thermostat(tid)
            )
            for tid in thermostat_ids
        ]
        basic_tasks = [
            self._async_with_reauth(
                lambda hp_hash=hp_hash: self.client.async_get_basic_settings(hp_hash)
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

        basic_settings: dict[str, BasicSettings] = {}
        for hp_hash, res in zip(hp_hashes, basic_results):
            if isinstance(res, Exception):
                _LOGGER.debug("basic settings for %s unavailable: %s", hp_hash, res)
            else:
                basic_settings[hp_hash] = res

        return TngAirData(
            snapshots=snapshots,
            thermostats=thermostats,
            basic_settings=basic_settings,
        )

    async def _fetch_snapshots(self) -> dict[str, HeatPumpSnapshot]:
        """Return live snapshots keyed by hash."""
        snapshots = await self.client.async_get_snapshots()
        return {snap.hash: snap for snap in snapshots}

    # --- Serialized fresh read-modify-write helpers ------------------------

    async def async_update_basic_settings(
        self, hp_hash: str, *, force: bool = False, **overrides: Any
    ) -> None:
        """Fresh-read BasicSettings, apply overrides in one POST, and refresh."""
        async with self._lock_for(hp_hash):
            try:
                fresh = await self._async_with_reauth(
                    lambda: self.client.async_get_basic_settings(hp_hash)
                )
                await self._async_with_reauth(
                    lambda: self.client.async_set_basic_settings(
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
        await self.async_request_refresh()

    async def async_update_thermostat(
        self,
        hp_hash: str,
        thermostat_id: int,
        *,
        force: bool = False,
        **overrides: Any,
    ) -> None:
        """Fresh-read ThermostatSettings, apply overrides in one POST, and refresh."""
        async with self._lock_for(hp_hash):
            try:
                fresh = await self._async_with_reauth(
                    lambda: self.client.async_get_thermostat(thermostat_id)
                )
                await self._async_with_reauth(
                    lambda: self.client.async_set_thermostat(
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
        async with self._lock_for(hp_hash):
            state = self.get_vacation_state(hp_hash)
            if enable == state.active:
                return

            snap = self.data.snapshots.get(hp_hash) if self.data else None
            thermostat_id = snap.raw.get("ThermostatId") if snap else None
            need_basic = (
                state.turn_off_boiler
                if enable
                else (state.saved_boiler_on is True)
                or (override_heating_boost is not None)
            )

            try:
                fresh_thermostat: ThermostatSettings | None = None
                fresh_basic: BasicSettings | None = None

                if thermostat_id:
                    fresh_thermostat = await self._async_with_reauth(
                        lambda: self.client.async_get_thermostat(thermostat_id)
                    )
                if need_basic:
                    fresh_basic = await self._async_with_reauth(
                        lambda: self.client.async_get_basic_settings(hp_hash)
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
                    # Preserve any previously saved pre-vacation values on partial-failure retry.
                    if fresh_thermostat is not None and state.saved_day_temp is None:
                        state.saved_day_temp = fresh_thermostat.day_temperature
                        state.saved_night_temp = fresh_thermostat.night_temperature
                        state.saved_day_night_enabled = (
                            fresh_thermostat.day_night_enabled
                        )
                    if fresh_basic is not None and state.saved_boiler_on is None:
                        state.saved_boiler_on = fresh_basic.boiler_on

                    if fresh_thermostat is not None:
                        await self._async_with_reauth(
                            lambda: self.client.async_set_thermostat(
                                fresh_thermostat,
                                day_temperature=state.vacation_temp,
                                night_temperature=state.vacation_temp,
                                day_night_enabled=False,
                            )
                        )
                        # Persist backup immediately so a subsequent boiler failure never loses originals.
                        await self._async_save_vacation_state()

                    if (
                        state.turn_off_boiler
                        and fresh_basic is not None
                        and fresh_basic.boiler_on
                    ):
                        await self._async_with_reauth(
                            lambda: self.client.async_set_basic_settings(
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
                            lambda: self.client.async_set_thermostat(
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
                            lambda: self.client.async_set_basic_settings(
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

        await self.async_request_refresh()
