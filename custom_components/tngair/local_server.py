"""Local HTTP server (Local Push / Hybrid Proxy) and optional HTTPS TCP relay."""

from __future__ import annotations

import asyncio
import base64
import logging
from collections.abc import Awaitable, Callable
from typing import Any

import aiohttp
from aiohttp import web
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api.protocol import FRAME_LEN
from .const import HYBRID_FORWARD_TIMEOUT, MODE_HYBRID

_LOGGER = logging.getLogger(__name__)


def _format_ip_url(ip: str, port: int = 80) -> str:
    """Format an explicit IP literal for HTTP URLs (no DNS lookup)."""
    host = f"[{ip}]" if ":" in ip and not ip.startswith("[") else ip
    return f"http://{host}:{port}"


class TngAirLocalServer:
    """Lightweight aiohttp.web server receiving heat pump POSTs on port 80."""

    def __init__(
        self,
        hass: HomeAssistant,
        *,
        host: str,
        port: int,
        mode: str,
        cloud_ip: str,
        enable_https_relay: bool,
        on_frame: Callable[[str, bytes], Awaitable[tuple[bytes, bool]]],
        software_cache: dict[str, dict[str, Any]],
        on_software_cache_update: Callable[[], Awaitable[None]],
    ) -> None:
        """Initialize server configuration and callbacks."""
        self._hass = hass
        self._host = host
        self._port = port
        self._mode = mode
        self._cloud_ip = cloud_ip
        self._enable_https_relay = enable_https_relay
        self._on_frame = on_frame
        self._software_cache = software_cache
        self._on_software_cache_update = on_software_cache_update

        self._runner: web.AppRunner | None = None
        self._site: web.TCPSite | None = None
        self._https_server: asyncio.Server | None = None
        self._relay_tasks: set[asyncio.Task[Any]] = set()

    async def async_start(self) -> None:
        """Start the HTTP server (and optional 443 TCP relay)."""
        app = web.Application()
        app.router.add_post("/api/Communication/{device_id}", self._handle_comm)
        app.router.add_get(
            "/api/software_eth/{device_id}/{version}", self._handle_software
        )

        runner = web.AppRunner(app, access_log=None)
        await runner.setup()
        try:
            site = web.TCPSite(
                runner, self._host, self._port, reuse_address=True
            )
            await site.start()
        except OSError:
            await runner.cleanup()
            raise

        self._runner = runner
        self._site = site
        _LOGGER.info(
            "TnG-Air local server listening on %s:%s (mode=%s)",
            self._host,
            self._port,
            self._mode,
        )

        if self._enable_https_relay and self._cloud_ip:
            await self._async_start_https_relay()

    async def async_stop(self) -> None:
        """Cleanly stop the HTTPS relay and HTTP server."""
        if self._https_server is not None:
            self._https_server.close()
            try:
                await self._https_server.wait_closed()
            except Exception:  # noqa: BLE001
                pass
            self._https_server = None

        for task in list(self._relay_tasks):
            task.cancel()
        if self._relay_tasks:
            await asyncio.gather(*self._relay_tasks, return_exceptions=True)
            self._relay_tasks.clear()

        if self._runner is not None:
            await self._runner.cleanup()
            self._runner = None
            self._site = None

    async def _handle_comm(self, request: web.Request) -> web.StreamResponse:
        """Handle ``POST /api/Communication/<device_id>`` (130B binary frame)."""
        device_id = request.match_info["device_id"]
        raw = await request.read()
        if len(raw) != FRAME_LEN:
            return web.Response(
                status=400, text=f"Expected {FRAME_LEN} bytes, got {len(raw)}"
            )

        try:
            local_rsp_raw, should_forward = await self._on_frame(device_id, raw)
        except ValueError as err:
            _LOGGER.warning("Invalid frame from %s: %s", device_id, err)
            return web.Response(status=400, text=str(err))

        if self._mode == MODE_HYBRID and should_forward and self._cloud_ip:
            upstream_body = await self._forward_comm(device_id, raw)
            if upstream_body is not None:
                return web.Response(
                    status=200,
                    body=upstream_body,
                    content_type="application/json",
                    charset="utf-8",
                    headers={
                        "Cache-Control": "no-cache",
                        "Connection": "close",
                    },
                )

        hex_payload = f'"{local_rsp_raw.hex().upper()}"'
        return web.Response(
            status=200,
            body=hex_payload.encode("ascii"),
            content_type="application/json",
            charset="utf-8",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "close",
            },
        )

    async def _forward_comm(self, device_id: str, raw: bytes) -> bytes | None:
        """Forward a 130B frame directly to explicit cloud_ip (never DNS)."""
        url = f"{_format_ip_url(self._cloud_ip, 80)}/api/Communication/{device_id}"
        session = async_get_clientsession(self._hass)
        try:
            async with session.post(
                url,
                data=raw,
                headers={
                    "Host": "tngsmart.cz",
                    "Content-Type": "application/binary",
                    "Connection": "close",
                },
                timeout=aiohttp.ClientTimeout(total=HYBRID_FORWARD_TIMEOUT),
            ) as resp:
                if resp.status == 200:
                    body = await resp.read()
                    if body:
                        return body
                _LOGGER.debug(
                    "Cloud forward for %s returned status %s; using local fallback",
                    device_id,
                    resp.status,
                )
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            _LOGGER.debug(
                "Cloud forward for %s failed (%s); using local fallback",
                device_id,
                err,
            )
        return None

    async def _handle_software(self, request: web.Request) -> web.StreamResponse:
        """Handle ``GET /api/software_eth/<device_id>/<version>`` safely."""
        device_id = request.match_info["device_id"]
        version = request.match_info["version"]
        cache_key = f"{device_id}/{version}"

        if self._mode == MODE_HYBRID and self._cloud_ip:
            url = (
                f"{_format_ip_url(self._cloud_ip, 80)}"
                f"/api/software_eth/{device_id}/{version}"
            )
            session = async_get_clientsession(self._hass)
            try:
                async with session.get(
                    url,
                    headers={"Host": "tngsmart.cz", "Connection": "close"},
                    timeout=aiohttp.ClientTimeout(total=HYBRID_FORWARD_TIMEOUT),
                ) as resp:
                    if resp.status == 200:
                        body = await resp.read()
                        ctype = resp.headers.get(
                            "Content-Type", "application/octet-stream"
                        )
                        self._software_cache[cache_key] = {
                            "body_b64": base64.b64encode(body).decode("ascii"),
                            "content_type": ctype,
                        }
                        await self._on_software_cache_update()
                        return web.Response(
                            status=200,
                            body=body,
                            headers={"Content-Type": ctype, "Connection": "close"},
                        )
                    if resp.status == 204:
                        return web.Response(status=204)
            except (aiohttp.ClientError, asyncio.TimeoutError) as err:
                _LOGGER.debug(
                    "Cloud software_eth check failed (%s); checking cache", err
                )

        cached = self._software_cache.get(cache_key)
        if cached and isinstance(cached.get("body_b64"), str):
            try:
                body = base64.b64decode(cached["body_b64"])
                ctype = cached.get("content_type", "application/octet-stream")
                return web.Response(
                    status=200,
                    body=body,
                    headers={"Content-Type": ctype, "Connection": "close"},
                )
            except Exception:  # noqa: BLE001
                pass

        return web.Response(status=204)

    async def _async_start_https_relay(self) -> None:
        """Optionally forward TCP 443 -> <cloud_ip>:443 so browsers still load tngsmart.cz."""
        try:
            self._https_server = await asyncio.start_server(
                self._handle_https_client,
                host=self._host,
                port=443,
                reuse_address=True,
            )
            _LOGGER.info(
                "TnG-Air HTTPS TCP relay listening on %s:443 -> %s:443",
                self._host,
                self._cloud_ip,
            )
        except OSError as err:
            _LOGGER.warning(
                "Could not bind optional HTTPS relay on %s:443 (%s); continuing without relay",
                self._host,
                err,
            )

    async def _handle_https_client(
        self,
        client_reader: asyncio.StreamReader,
        client_writer: asyncio.StreamWriter,
    ) -> None:
        """Bidirectional TCP pipe from local client to <cloud_ip>:443."""
        task = asyncio.current_task()
        if task is not None:
            self._relay_tasks.add(task)

        upstream_writer: asyncio.StreamWriter | None = None
        try:
            upstream_reader, upstream_writer = await asyncio.wait_for(
                asyncio.open_connection(self._cloud_ip, 443),
                timeout=5.0,
            )
            await asyncio.gather(
                self._pipe(client_reader, upstream_writer),
                self._pipe(upstream_reader, client_writer),
                return_exceptions=True,
            )
        except (OSError, asyncio.TimeoutError, asyncio.CancelledError):
            pass
        finally:
            for writer in (client_writer, upstream_writer):
                if writer is not None:
                    writer.close()
                    try:
                        await writer.wait_closed()
                    except Exception:  # noqa: BLE001
                        pass
            if task is not None:
                self._relay_tasks.discard(task)

    @staticmethod
    async def _pipe(
        reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        """Copy bytes until EOF or error."""
        try:
            while True:
                chunk = await reader.read(16384)
                if not chunk:
                    break
                writer.write(chunk)
                await writer.drain()
        except (OSError, asyncio.CancelledError):
            pass
