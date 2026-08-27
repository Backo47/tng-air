"""Exceptions raised by the TnG-Air Smart client."""


class TngAirError(Exception):
    """Base class for all errors raised by this client."""


class TngAirConnectionError(TngAirError):
    """The portal could not be reached."""


class TngAirAuthError(TngAirError):
    """Login was rejected, or the session expired."""


class TngAirParseError(TngAirError):
    """The portal answered, but not with anything we recognise."""


class TngAirPendingError(TngAirError):
    """A previous change is still awaiting confirmation by the heat pump.

    Mirrors the web UI, which blocks further changes until the pump confirms.
    """
