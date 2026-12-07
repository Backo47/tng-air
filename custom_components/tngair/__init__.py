"""The TnG-Air integration."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STOP, Platform
from homeassistant.core import Event, HomeAssistant, ServiceCall
from homeassistant.exceptions import ConfigEntryNotReady, HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr

from .const import (
    DOMAIN,
    OPTION_TO_EQUIT_CURVE,
    OPTION_TO_HEATING_MODE,
    SERVICE_SET_DIAGNOSTICS,
    SERVICE_SET_EQUITHERM_CURVE,
    SERVICE_UPDATE_SETTINGS,
)
from .api.protocol import FRAME_LEN, MUTATION_NONE, MUTATIONS, decode_frame
from .coordinator import TngAirCoordinator
from .frontend import async_register_frontend

PLATFORMS: list[Platform] = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.CLIMATE,
    Platform.SWITCH,
    Platform.NUMBER,
    Platform.SELECT,
]

type TngAirConfigEntry = ConfigEntry[TngAirCoordinator]

_CURVE_POINT_VALIDATOR = vol.All(vol.Coerce(int), vol.Range(min=15, max=55))

SET_EQUITHERM_CURVE_SCHEMA = vol.Schema(
    {
        vol.Optional("device_id"): vol.Any(cv.string, [cv.string]),
        vol.Optional("heat_pump_hash"): cv.string,
        vol.Optional("p20"): _CURVE_POINT_VALIDATOR,
        vol.Optional("p10"): _CURVE_POINT_VALIDATOR,
        vol.Optional("p0"): _CURVE_POINT_VALIDATOR,
        vol.Optional("m10"): _CURVE_POINT_VALIDATOR,
        vol.Optional("m20"): _CURVE_POINT_VALIDATOR,
        vol.Optional("heating_mode"): vol.Any(
            vol.In(OPTION_TO_HEATING_MODE.keys()), vol.All(vol.Coerce(int), vol.In((0, 1)))
        ),
        vol.Optional("equit_curve"): vol.Any(
            vol.In(OPTION_TO_EQUIT_CURVE.keys()),
            vol.All(vol.Coerce(int), vol.Range(min=1, max=6)),
        ),
        vol.Optional("force", default=False): cv.boolean,
    }
)

UPDATE_SETTINGS_SCHEMA = vol.Schema(
    {
        vol.Optional("device_id"): vol.Any(cv.string, [cv.string]),
        vol.Optional("heat_pump_hash"): cv.string,
        vol.Optional("heating_on"): cv.boolean,
        vol.Optional("heating_mode"): vol.Any(
            vol.In(OPTION_TO_HEATING_MODE.keys()), vol.All(vol.Coerce(int), vol.In((0, 1)))
        ),
        vol.Optional("equit_curve"): vol.Any(
            vol.In(OPTION_TO_EQUIT_CURVE.keys()),
            vol.All(vol.Coerce(int), vol.Range(min=1, max=6)),
        ),
        vol.Optional("heating_temp_const"): vol.All(
            vol.Coerce(int), vol.Range(min=15, max=55)
        ),
        vol.Optional("heating_boost"): cv.boolean,
        vol.Optional("emergency_mode"): cv.boolean,
        vol.Optional("boiler_on"): cv.boolean,
        vol.Optional("boiler_boost"): cv.boolean,
        vol.Optional("boiler_temp"): vol.All(
            vol.Coerce(int), vol.Range(min=18, max=60)
        ),
        vol.Optional("pool_on"): cv.boolean,
        vol.Optional("pool_boost"): cv.boolean,
        vol.Optional("pool_temp"): vol.All(
            vol.Coerce(int), vol.Range(min=18, max=40)
        ),
        vol.Optional("acc_secure"): cv.boolean,
        vol.Optional("equitherm_p20"): _CURVE_POINT_VALIDATOR,
        vol.Optional("equitherm_p10"): _CURVE_POINT_VALIDATOR,
        vol.Optional("equitherm_p0"): _CURVE_POINT_VALIDATOR,
        vol.Optional("equitherm_m10"): _CURVE_POINT_VALIDATOR,
        vol.Optional("equitherm_m20"): _CURVE_POINT_VALIDATOR,
        vol.Optional("force", default=False): cv.boolean,
    }
)


DEFAULT_MUTATION_CYCLES = 5

SET_DIAGNOSTICS_SCHEMA = vol.Schema(
    {
        vol.Optional("raw_log"): cv.boolean,
        vol.Optional("mutation"): vol.In(MUTATIONS),
        vol.Optional("mutation_cycles"): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=60)
        ),
        vol.Optional("time_offset_min"): vol.All(
            vol.Coerce(int), vol.Range(min=-1440, max=1440)
        ),
        vol.Optional("inject_frame_hex"): cv.string,
    }
)


def _coerce_heating_mode(value: str | int) -> int:
    if isinstance(value, str) and value in OPTION_TO_HEATING_MODE:
        return OPTION_TO_HEATING_MODE[value]
    return int(value)


def _coerce_equit_curve(value: str | int) -> int:
    if isinstance(value, str) and value in OPTION_TO_EQUIT_CURVE:
        return OPTION_TO_EQUIT_CURVE[value]
    return int(value)


def _loaded_coordinators(hass: HomeAssistant) -> list[TngAirCoordinator]:
    return [
        entry.runtime_data
        for entry in hass.config_entries.async_loaded_entries(DOMAIN)
        if getattr(entry, "runtime_data", None) is not None
    ]


def _resolve_target_pump(
    hass: HomeAssistant, data: dict[str, Any]
) -> tuple[TngAirCoordinator, str]:
    """Resolve ``(coordinator, heat_pump_hash)`` from service data."""
    coordinators = _loaded_coordinators(hass)
    target_hash: str | None = data.get("heat_pump_hash")

    if target_hash is None and (device_id := data.get("device_id")) is not None:
        if isinstance(device_id, list):
            device_id = device_id[0] if device_id else None
        if device_id:
            device = dr.async_get(hass).async_get(device_id)
            if device is not None:
                for domain, ident in device.identifiers:
                    if domain == DOMAIN:
                        target_hash = ident
                        break

    if target_hash is not None:
        for coordinator in coordinators:
            if coordinator.data and target_hash in coordinator.data.snapshots:
                return coordinator, target_hash
        raise HomeAssistantError(
            translation_domain=DOMAIN, translation_key="pump_not_found"
        )

    # Fallback when there is exactly one heat pump across all loaded entries.
    all_pumps: list[tuple[TngAirCoordinator, str]] = [
        (coordinator, hp_hash)
        for coordinator in coordinators
        if coordinator.data
        for hp_hash in coordinator.data.snapshots
    ]
    if len(all_pumps) == 1:
        return all_pumps[0]

    raise HomeAssistantError(
        translation_domain=DOMAIN, translation_key="pump_not_found"
    )


def _register_services(hass: HomeAssistant) -> None:
    """Register domain services once."""

    async def _handle_set_equitherm_curve(call: ServiceCall) -> None:
        coordinator, hp_hash = _resolve_target_pump(hass, call.data)
        overrides: dict[str, Any] = {}
        for short_key, override_key in (
            ("p20", "equitherm_p20"),
            ("p10", "equitherm_p10"),
            ("p0", "equitherm_p0"),
            ("m10", "equitherm_m10"),
            ("m20", "equitherm_m20"),
        ):
            if short_key in call.data:
                overrides[override_key] = int(call.data[short_key])
        if "heating_mode" in call.data:
            overrides["heating_mode"] = _coerce_heating_mode(
                call.data["heating_mode"]
            )
        if "equit_curve" in call.data:
            overrides["equit_curve"] = _coerce_equit_curve(call.data["equit_curve"])
        if not overrides:
            return
        await coordinator.async_update_basic_settings(
            hp_hash, force=bool(call.data.get("force", False)), **overrides
        )

    async def _handle_update_settings(call: ServiceCall) -> None:
        coordinator, hp_hash = _resolve_target_pump(hass, call.data)
        overrides: dict[str, Any] = {}
        passthrough_keys = (
            "heating_on",
            "heating_temp_const",
            "heating_boost",
            "emergency_mode",
            "boiler_on",
            "boiler_boost",
            "boiler_temp",
            "pool_on",
            "pool_boost",
            "pool_temp",
            "acc_secure",
            "equitherm_p20",
            "equitherm_p10",
            "equitherm_p0",
            "equitherm_m10",
            "equitherm_m20",
        )
        for key in passthrough_keys:
            if key in call.data:
                overrides[key] = call.data[key]
        if "heating_mode" in call.data:
            overrides["heating_mode"] = _coerce_heating_mode(
                call.data["heating_mode"]
            )
        if "equit_curve" in call.data:
            overrides["equit_curve"] = _coerce_equit_curve(call.data["equit_curve"])
        if not overrides:
            return
        await coordinator.async_update_basic_settings(
            hp_hash, force=bool(call.data.get("force", False)), **overrides
        )

    async def _handle_set_diagnostics(call: ServiceCall) -> None:
        """Set reverse-engineering switches on every local-mode entry."""
        targets = [c for c in _loaded_coordinators(hass) if c.is_local_mode]
        if not targets:
            raise HomeAssistantError("No TnG-Air entry runs a local server")
        inject: bytes | None = None
        if "inject_frame_hex" in call.data:
            try:
                inject = bytes.fromhex(
                    call.data["inject_frame_hex"].strip().strip('"')
                )
                decode_frame(inject)
            except ValueError as err:
                raise HomeAssistantError(
                    f"inject_frame_hex is not a valid {FRAME_LEN}-byte frame: {err}"
                ) from err
        for coordinator in targets:
            diag = coordinator.diagnostics
            if "raw_log" in call.data:
                diag.raw_log = call.data["raw_log"]
            cycles = call.data.get("mutation_cycles")
            if "mutation" in call.data:
                restarted = (
                    call.data["mutation"] != diag.mutation
                    or diag.mutation_cycles_left <= 0
                )
                diag.mutation = call.data["mutation"]
                if cycles is None and restarted:
                    cycles = DEFAULT_MUTATION_CYCLES
            if diag.mutation == MUTATION_NONE:
                diag.mutation_cycles_left = 0
            elif cycles is not None:
                diag.mutation_cycles_left = cycles
            if "time_offset_min" in call.data:
                diag.time_offset_min = call.data["time_offset_min"]
            if inject is not None:
                diag.inject_frame = inject

    if not hass.services.has_service(DOMAIN, SERVICE_SET_DIAGNOSTICS):
        hass.services.async_register(
            DOMAIN,
            SERVICE_SET_DIAGNOSTICS,
            _handle_set_diagnostics,
            schema=SET_DIAGNOSTICS_SCHEMA,
        )
    if not hass.services.has_service(DOMAIN, SERVICE_SET_EQUITHERM_CURVE):
        hass.services.async_register(
            DOMAIN,
            SERVICE_SET_EQUITHERM_CURVE,
            _handle_set_equitherm_curve,
            schema=SET_EQUITHERM_CURVE_SCHEMA,
        )
    if not hass.services.has_service(DOMAIN, SERVICE_UPDATE_SETTINGS):
        hass.services.async_register(
            DOMAIN,
            SERVICE_UPDATE_SETTINGS,
            _handle_update_settings,
            schema=UPDATE_SETTINGS_SCHEMA,
        )


async def async_setup_entry(hass: HomeAssistant, entry: TngAirConfigEntry) -> bool:
    """Set up TnG-Air from a config entry."""
    coordinator = TngAirCoordinator(hass, entry)
    await coordinator.async_load_state()

    if coordinator.is_local_mode:
        try:
            await coordinator.async_start_local_server()
        except OSError as err:
            raise ConfigEntryNotReady(
                f"Could not bind local TnG-Air listener on "
                f"{coordinator.local_host}:{coordinator.local_port}: {err}"
            ) from err

    try:
        await coordinator.async_config_entry_first_refresh()
        entry.runtime_data = coordinator

        await async_register_frontend(hass)
        _register_services(hass)

        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except BaseException:
        await coordinator.async_shutdown()
        raise

    if coordinator.is_local_mode:

        async def _async_stop_local(_event: Event) -> None:
            await coordinator.async_shutdown()

        entry.async_on_unload(
            hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, _async_stop_local)
        )

    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: TngAirConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    await entry.runtime_data.async_shutdown()
    if unload_ok:
        other_loaded = [
            item
            for item in hass.config_entries.async_loaded_entries(DOMAIN)
            if item.entry_id != entry.entry_id
        ]
        if not other_loaded:
            hass.services.async_remove(DOMAIN, SERVICE_SET_EQUITHERM_CURVE)
            hass.services.async_remove(DOMAIN, SERVICE_UPDATE_SETTINGS)
            hass.services.async_remove(DOMAIN, SERVICE_SET_DIAGNOSTICS)
    return unload_ok


async def _async_reload(hass: HomeAssistant, entry: TngAirConfigEntry) -> None:
    """Reload the entry when its options change."""
    await hass.config_entries.async_reload(entry.entry_id)
