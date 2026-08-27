"""Networked client for the TnG-Air Smart portal (https://tngsmart.cz).

The portal is an ASP.NET Web Forms app, but the useful data is reachable two
clean ways:

* ``/Pages/Account/CrossRoad`` embeds a full live snapshot as an inline
  ``HpAndThermostatData`` JSON literal -- the primary read path.
* ``/api/HeatPumpData/...`` returns per-minute time series as JSON.

Login uses the Web Forms postback (see :mod:`.aspnet`); everything after it is
plain JSON over the authenticated session cookie.  All pure parsing lives in
:mod:`.models` so it can be exercised without ``aiohttp``.
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

import aiohttp

from .aspnet import AspNetSession
from .exceptions import (
    TngAirAuthError,
    TngAirConnectionError,
    TngAirParseError,
    TngAirPendingError,
)
from .models import (
    CROSSROAD_PATH,
    DEFAULT_BASE_URL,
    FIELD_PASSWORD,
    FIELD_SUBMIT,
    FIELD_USERNAME,
    INSTALLATIONS_RE,
    LOGIN_PATH,
    BASIC_SETTINGS_ENDPOINT,
    HEATPUMP_RE,
    MYINSTALLATIONS_PATH,
    MYTHERMOSTAT_PATH,
    SNAPSHOT_RE,
    THERMOSTAT_RE,
    HeatPumpSnapshot,
    Installation,
    ThermostatSettings,
    UserIdentity,
    BasicSettings,
)

_LOGGER = logging.getLogger(__name__)


class TngAirClient:
    """Authenticates against tngsmart.cz and reads its data endpoints."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        username: str,
        password: str,
        *,
        base_url: str = DEFAULT_BASE_URL,
        on_page: Any = None,
    ) -> None:
        """`on_page(url, html)` receives every fetched page, for capture."""
        self._username = username
        self._password = password
        self._http = AspNetSession(session, base_url, on_page=on_page)
        self._logged_in = False
        self._identity: UserIdentity | None = None

    @property
    def http(self) -> AspNetSession:
        """The underlying Web Forms session, for exploratory fetches."""
        return self._http

    async def async_login(self) -> None:
        """Authenticate; the session cookie is kept for subsequent calls."""
        form = await self._http.get_form(LOGIN_PATH)
        _, html = await self._http.submit(
            form,
            {
                FIELD_USERNAME: self._username,
                FIELD_PASSWORD: self._password,
                FIELD_SUBMIT: "Log In",
            },
        )
        # A rejected login re-renders the password field; success redirects away.
        if f'name="{FIELD_PASSWORD}"' in html:
            raise TngAirAuthError("login rejected by tngsmart.cz")
        self._logged_in = True
        _LOGGER.debug("logged into tngsmart.cz as %s", self._username)

    async def _crossroad_html(self) -> str:
        """Fetch the CrossRoad landing page (carries the live snapshot)."""
        _, html = await self._http.get(CROSSROAD_PATH)
        if f'name="{FIELD_PASSWORD}"' in html:
            self._logged_in = False
            raise TngAirAuthError("session expired")
        identity = UserIdentity.from_html(html)
        if identity:
            self._identity = identity
        return html

    async def async_get_snapshots(self) -> list[HeatPumpSnapshot]:
        """Return the live snapshot for every heat pump on the account."""
        html = await self._crossroad_html()
        match = SNAPSHOT_RE.search(html)
        if not match:
            raise TngAirParseError("HpAndThermostatData not found on CrossRoad page")
        try:
            entries = json.loads(match.group(1))
        except ValueError as err:
            raise TngAirParseError(f"could not decode snapshot: {err}") from err
        return [HeatPumpSnapshot.from_json(entry) for entry in entries]

    async def async_get_installations(self) -> list[Installation]:
        """List the installations available to the account."""
        _, html = await self._http.get("/")
        match = INSTALLATIONS_RE.search(html)
        if not match:
            return []
        try:
            return [Installation.from_json(item) for item in json.loads(match.group(1))]
        except (ValueError, TypeError) as err:
            raise TngAirParseError(f"could not read installation list: {err}") from err

    async def async_get_series(
        self,
        heat_pump_hash: str,
        start_ms: int,
        end_ms: int,
        *,
        initial: bool = True,
    ) -> dict[str, list[dict[str, Any]]]:
        """Fetch the time-series for a window.

        `start_ms`/`end_ms` are epoch milliseconds already adjusted by the
        installation's timezone offset (see :meth:`async_get_timezone_offset`).
        Raw sample values are tenths of a degree; callers divide by 10.
        """
        suffix = "0" if initial else "1"
        path = f"/api/HeatPumpData/{heat_pump_hash}-{start_ms}-{end_ms}-{suffix}"
        return await self._get_json(path)

    async def async_get_timezone_offset(self, heat_pump_hash: str) -> int:
        """Return the installation's timezone offset in minutes."""
        data = await self._get_json(f"/api/HeatPumpTimeZoneOffset/{heat_pump_hash}")
        if isinstance(data, dict):
            data = data.get("offset") or data.get("Offset") or 0
        try:
            return int(data)
        except (TypeError, ValueError):
            return 0

    async def _get_json(self, path: str) -> Any:
        """GET a JSON endpoint on the authenticated session."""
        url = self._http.url_for(path)
        try:
            async with self._http._session.get(  # noqa: SLF001 - deliberate reuse
                url,
                headers={
                    "X-Requested-With": "XMLHttpRequest",
                    "Accept": "application/json, text/javascript, */*; q=0.01",
                },
                timeout=aiohttp.ClientTimeout(total=30),
            ) as response:
                if response.status in (401, 403):
                    self._logged_in = False
                    raise TngAirAuthError(f"{path} returned {response.status}")
                response.raise_for_status()
                text = await response.text()
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise TngAirConnectionError(f"GET {url} failed: {err}") from err

        if f'name="{FIELD_PASSWORD}"' in text:
            self._logged_in = False
            raise TngAirAuthError("session expired (login page returned for JSON call)")
        try:
            return json.loads(text)
        except ValueError as err:
            raise TngAirParseError(f"{path} did not return JSON: {err}") from err

    # --- Thermostat control ------------------------------------------------

    async def async_get_thermostat(self, thermostat_id: int | str) -> ThermostatSettings:
        """Read the current thermostat settings for `thermostat_id`."""
        _, html = await self._http.get(
            f"{MYTHERMOSTAT_PATH}?ThermostatId={thermostat_id}"
        )
        if f'name="{FIELD_PASSWORD}"' in html:
            self._logged_in = False
            raise TngAirAuthError("session expired")
        identity = UserIdentity.from_html(html)
        if identity:
            self._identity = identity
        match = THERMOSTAT_RE.search(html)
        if not match:
            raise TngAirParseError("thermostat object not found on MyThermostat page")
        try:
            return ThermostatSettings.from_json(json.loads(match.group(1)))
        except ValueError as err:
            raise TngAirParseError(f"could not decode thermostat: {err}") from err

    async def async_set_thermostat(
        self,
        settings: ThermostatSettings,
        *,
        day_temperature: float | None = None,
        night_temperature: float | None = None,
        day_night_enabled: bool | None = None,
        force: bool = False,
    ) -> None:
        """Write thermostat settings via read-modify-write.

        Pass `settings` from :meth:`async_get_thermostat` so the weekly schedule
        and untouched fields are preserved.  Returns once the portal accepts the
        change (HTTP 204); the heat pump confirms it asynchronously.

        Raises :class:`TngAirPendingError` when a previous change is still
        awaiting confirmation, mirroring the web UI which blocks until the pump
        confirms.  Pass ``force=True`` to bypass the guard.
        """
        if settings.settings_pending and not force:
            raise TngAirPendingError(
                "thermostat change still awaiting confirmation by the heat pump"
            )
        if self._identity is None:
            # Identity is embedded in authed pages; fetch one to capture it.
            await self.async_get_snapshots()
        if self._identity is None:
            raise TngAirParseError("could not determine account identity for write")

        body = settings.to_write_body(
            day_temperature=day_temperature,
            night_temperature=night_temperature,
            day_night_enabled=day_night_enabled,
        )
        ident = self._identity
        path = (
            f"/api/HeatPumpInsertThermostatSettings/"
            f"{ident.user_id}-{settings.thermostat_id}-{ident.user_name}-{ident.user_id_hash}"
        )
        await self._post_json(path, body)

    async def async_get_basic_settings(self, heat_pump_hash: str) -> BasicSettings:
        """Read the full heat pump configuration from the MyInstallations page."""
        _, html = await self._http.get(
            f"{MYINSTALLATIONS_PATH}?HeatPumpHash={heat_pump_hash}"
        )
        if f'name="{FIELD_PASSWORD}"' in html:
            self._logged_in = False
            raise TngAirAuthError("session expired")
        identity = UserIdentity.from_html(html)
        if identity:
            self._identity = identity
        match = HEATPUMP_RE.search(html)
        if not match:
            raise TngAirParseError("HeatPump object not found on MyInstallations page")
        try:
            return BasicSettings.from_read_model(json.loads(match.group(1)))
        except ValueError as err:
            raise TngAirParseError(f"could not decode HeatPump config: {err}") from err

    async def async_set_basic_settings(
        self,
        settings: BasicSettings,
        **overrides: Any,
    ) -> None:
        """Write the full heat pump config via read-modify-write.

        `settings` must come from a real read so every field is a genuine
        current value; `overrides` are the surgical changes (e.g.
        ``heating_on=True, heating_temp_const=37``).  Returns on HTTP 204; the
        pump confirms asynchronously.

        Raises :class:`TngAirPendingError` when a previous change is still
        awaiting confirmation.  Pass ``force=True`` to bypass the guard.
        """
        force = overrides.pop("force", False)
        if settings.pending and not force:
            raise TngAirPendingError(
                "heat pump change still awaiting confirmation"
            )
        if self._identity is None:
            await self.async_get_snapshots()
        if self._identity is None:
            raise TngAirParseError("could not determine account identity for write")

        body = settings.to_write_body(**overrides)
        ident = self._identity
        path = (
            f"{BASIC_SETTINGS_ENDPOINT}/"
            f"{ident.user_id}-{settings.heat_pump_hash}-{settings.mac}"
            f"-{ident.user_name}-{ident.user_id_hash}"
        )
        await self._post_json(path, body)

    async def _post_json(self, path: str, body: Any) -> Any:
        """POST a JSON body on the authenticated session; return decoded JSON or None."""
        url = self._http.url_for(path)
        try:
            async with self._http._session.post(  # noqa: SLF001 - deliberate reuse
                url,
                json=body,
                headers={
                    "X-Requested-With": "XMLHttpRequest",
                    "Accept": "application/json, text/javascript, */*; q=0.01",
                    "Origin": DEFAULT_BASE_URL,
                },
                timeout=aiohttp.ClientTimeout(total=30),
            ) as response:
                if response.status in (401, 403):
                    self._logged_in = False
                    raise TngAirAuthError(f"{path} returned {response.status}")
                response.raise_for_status()
                if response.status == 204 or not response.content_length:
                    return None
                text = await response.text()
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise TngAirConnectionError(f"POST {url} failed: {err}") from err
        try:
            return json.loads(text) if text else None
        except ValueError:
            return None
