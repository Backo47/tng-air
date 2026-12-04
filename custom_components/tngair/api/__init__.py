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
    EQUITHERM_POINTS,
    SERIES_KEYS,
    BasicSettings,
    HeatPumpSnapshot,
    Installation,
    ThermostatSettings,
    UserIdentity,
    interpolate_equitherm,
)

__all__ = [
    "DEFAULT_BASE_URL",
    "EQUITHERM_POINTS",
    "SERIES_KEYS",
    "HeatPumpSnapshot",
    "Installation",
    "BasicSettings",
    "ThermostatSettings",
    "UserIdentity",
    "interpolate_equitherm",
    "TngAirAuthError",
    "TngAirClient",
    "TngAirConnectionError",
    "TngAirError",
    "TngAirParseError",
    "TngAirPendingError",
]
