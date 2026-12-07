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
from .protocol import (
    LocalCommand,
    LocalTelemetry,
    build_response_plain,
    crc16_modbus,
    decode_frame,
    decode_telemetry,
    encode_frame,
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
    "LocalCommand",
    "LocalTelemetry",
    "build_response_plain",
    "crc16_modbus",
    "decode_frame",
    "decode_telemetry",
    "encode_frame",
    "TngAirAuthError",
    "TngAirClient",
    "TngAirConnectionError",
    "TngAirError",
    "TngAirParseError",
    "TngAirPendingError",
]
