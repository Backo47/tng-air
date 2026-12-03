"""Minimal driver for ASP.NET Web Forms postbacks.

tngsmart.cz is a classic Web Forms application: no JSON API for actions, every
form submit must echo back the hidden ``__VIEWSTATE`` family from the page that
rendered it.  This isolates that mechanic.  Parsing is done with regexes rather
than an HTML library so the integration carries no extra dependency -- the pages
involved are ASP.NET-generated and stable in shape.
"""

from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urljoin

import aiohttp

from .exceptions import TngAirConnectionError, TngAirParseError

_LOGGER = logging.getLogger(__name__)

# A hidden <input>, tolerant of attribute order.
_HIDDEN_NAME_FIRST = re.compile(
    r'<input\b[^>]*\btype="hidden"[^>]*\bname="([^"]+)"[^>]*\bvalue="([^"]*)"',
    re.IGNORECASE,
)
_HIDDEN_VALUE_FIRST = re.compile(
    r'<input\b[^>]*\bname="([^"]+)"[^>]*\bvalue="([^"]*)"[^>]*\btype="hidden"',
    re.IGNORECASE,
)
_FORM_ACTION = re.compile(r'<form\b[^>]*\baction="([^"]*)"', re.IGNORECASE)


@dataclass
class AspNetForm:
    """A parsed form plus the hidden fields needed to post it back."""

    url: str
    action: str
    fields: dict[str, str] = field(default_factory=dict)

    def payload(self, **overrides: str) -> dict[str, str]:
        """Return the fields with `overrides` applied."""
        data = dict(self.fields)
        data.update(overrides)
        return data


def parse_form(html: str, url: str) -> AspNetForm:
    """Extract the hidden fields and form action from a rendered page."""
    fields = dict(_HIDDEN_NAME_FIRST.findall(html))
    fields.update(dict(_HIDDEN_VALUE_FIRST.findall(html)))
    if not fields:
        raise TngAirParseError(f"no hidden form fields found on {url}")
    action_match = _FORM_ACTION.search(html)
    action = urljoin(url, action_match.group(1)) if action_match else url
    return AspNetForm(url=url, action=action, fields=fields)


class AspNetSession:
    """Cookie-backed session that round-trips Web Forms pages."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        base_url: str,
        *,
        timeout: int = 30,
        on_page: Any = None,
    ) -> None:
        """`on_page(url, html)` is called for every page fetched, for capture."""
        self._session = session
        self._base_url = base_url.rstrip("/")
        self._timeout = aiohttp.ClientTimeout(total=timeout)
        self._on_page = on_page

    @property
    def base_url(self) -> str:
        """Portal base URL for this session."""
        return self._base_url

    def url_for(self, path: str) -> str:
        """Resolve `path` against the portal base URL."""
        return path if path.startswith("http") else f"{self._base_url}/{path.lstrip('/')}"

    async def get_json_text(self, path: str) -> tuple[int, str]:
        """GET a JSON endpoint, returning ``(status, body)`` (401/403 passed through)."""
        url = self.url_for(path)
        try:
            async with self._session.get(
                url,
                headers={
                    "X-Requested-With": "XMLHttpRequest",
                    "Accept": "application/json, text/javascript, */*; q=0.01",
                },
                timeout=self._timeout,
            ) as response:
                if response.status in (401, 403):
                    return response.status, ""
                response.raise_for_status()
                return response.status, await response.text()
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise TngAirConnectionError(f"GET {url} failed: {err}") from err

    async def post_json_text(self, path: str, body: Any) -> tuple[int, str | None]:
        """POST a JSON payload, returning ``(status, body)`` (401/403 passed through)."""
        url = self.url_for(path)
        try:
            async with self._session.post(
                url,
                json=body,
                headers={
                    "X-Requested-With": "XMLHttpRequest",
                    "Accept": "application/json, text/javascript, */*; q=0.01",
                    "Origin": self._base_url,
                },
                timeout=self._timeout,
            ) as response:
                if response.status in (401, 403):
                    return response.status, None
                response.raise_for_status()
                if response.status == 204 or not response.content_length:
                    return response.status, None
                return response.status, await response.text()
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise TngAirConnectionError(f"POST {url} failed: {err}") from err

    async def get(self, path: str) -> tuple[str, str]:
        """GET a page, returning its final URL and body."""
        url = self.url_for(path)
        try:
            async with self._session.get(url, timeout=self._timeout) as response:
                response.raise_for_status()
                html = await response.text()
                final_url = str(response.url)
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise TngAirConnectionError(f"GET {url} failed: {err}") from err
        if self._on_page:
            self._on_page(final_url, html)
        return final_url, html

    async def get_form(self, path: str) -> AspNetForm:
        """GET a page and parse its form."""
        url, html = await self.get(path)
        return parse_form(html, url)

    async def submit(
        self,
        form: AspNetForm,
        values: dict[str, str] | None = None,
        *,
        event_target: str = "",
        event_argument: str = "",
    ) -> tuple[str, str]:
        """Post `form` back with `values` applied, returning final URL and body."""
        payload = form.payload(**(values or {}))
        payload.setdefault("__EVENTTARGET", "")
        payload.setdefault("__EVENTARGUMENT", "")
        if event_target:
            payload["__EVENTTARGET"] = event_target
        if event_argument:
            payload["__EVENTARGUMENT"] = event_argument
        try:
            async with self._session.post(
                form.action,
                data=payload,
                timeout=self._timeout,
                headers={"Referer": form.url},
            ) as response:
                response.raise_for_status()
                html = await response.text()
                final_url = str(response.url)
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise TngAirConnectionError(f"POST {form.action} failed: {err}") from err
        if self._on_page:
            self._on_page(final_url, html)
        return final_url, html
