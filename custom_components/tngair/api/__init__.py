"""Standalone client + models for the TnG-Air Smart portal."""

from .client import TngAirClient
from .exceptions import (
    TngAirAuthError,
    TngAirConnectionError,
    TngAirError,
    TngAirParseError,
    TngAirPendingError,
)
from .models import (
    DEFAULT_BASE_URL,
    SERIES_KEYS,
    HeatPumpSnapshot,
    Installation,
    ThermostatSettings,
    UserIdentity,
    BasicSettings,
)

__all__ = [
    "DEFAULT_BASE_URL",
    "SERIES_KEYS",
    "HeatPumpSnapshot",
    "Installation",
    "BasicSettings",
    "ThermostatSettings",
    "UserIdentity",
    "TngAirAuthError",
    "TngAirClient",
    "TngAirConnectionError",
    "TngAirError",
    "TngAirParseError",
    "TngAirPendingError",
]
