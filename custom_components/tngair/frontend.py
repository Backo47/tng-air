"""Frontend resource registration for the bundled TnG-Air Lovelace card."""

from __future__ import annotations

import logging
from pathlib import Path

from homeassistant.core import HomeAssistant

from .const import CARD_FILENAME, DOMAIN, FRONTEND_URL_BASE, VERSION

_LOGGER = logging.getLogger(__name__)


async def async_register_frontend(hass: HomeAssistant) -> None:
    """Serve the bundled custom card JS and register it as a frontend module."""
    domain_data = hass.data.setdefault(DOMAIN, {})
    if domain_data.get("frontend_registered"):
        return

    frontend_dir = Path(__file__).parent / "frontend"
    card_path = frontend_dir / CARD_FILENAME
    if not card_path.is_file():
        _LOGGER.warning("Bundled card %s not found; skipping frontend setup", card_path)
        return

    if getattr(hass, "http", None) is None:
        _LOGGER.debug("hass.http not available; skipping static path registration")
        return

    try:
        from homeassistant.components.http import StaticPathConfig

        await hass.http.async_register_static_paths(
            [
                StaticPathConfig(
                    FRONTEND_URL_BASE,
                    str(frontend_dir),
                    cache_headers=False,
                )
            ]
        )
    except Exception as err:  # noqa: BLE001
        _LOGGER.debug("Failed to register static path for TnG-Air card: %s", err)
        return

    try:
        from homeassistant.components.frontend import add_extra_js_url

        add_extra_js_url(hass, f"{FRONTEND_URL_BASE}/{CARD_FILENAME}?v={VERSION}")
    except Exception as err:  # noqa: BLE001
        _LOGGER.debug("Failed to register TnG-Air card JS URL: %s", err)
        return

    domain_data["frontend_registered"] = True
