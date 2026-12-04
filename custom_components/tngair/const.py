"""Constants for the TnG-Air integration."""

DOMAIN = "tngair"

CONF_USERNAME = "username"
CONF_PASSWORD = "password"

CONF_SCAN_INTERVAL = "scan_interval"

# The portal samples once a minute; poll a bit slower than that by default.
# Configurable per config entry via the options flow.
DEFAULT_SCAN_INTERVAL = 120  # seconds
MIN_SCAN_INTERVAL = 30
MAX_SCAN_INTERVAL = 1800

MANUFACTURER = "TnG-Air"
VERSION = "0.5.2"

# Heat pump HeatingMode numeric codes on the tngsmart.cz portal.
HEATING_MODE_CONSTANT = 0
HEATING_MODE_EQUITHERM = 1
HEATING_MODE_TO_OPTION: dict[int, str] = {
    HEATING_MODE_CONSTANT: "constant",
    HEATING_MODE_EQUITHERM: "equitherm",
}
OPTION_TO_HEATING_MODE: dict[str, int] = {
    option: code for code, option in HEATING_MODE_TO_OPTION.items()
}

# Heat pump EquitCurve numeric codes (1..5 presets, 6 = custom curve).
EQUIT_CURVE_CUSTOM = 6
EQUIT_CURVE_TO_OPTION: dict[int, str] = {
    1: "curve_1",
    2: "curve_2",
    3: "curve_3",
    4: "curve_4",
    5: "curve_5",
    EQUIT_CURVE_CUSTOM: "custom",
}
OPTION_TO_EQUIT_CURVE: dict[str, int] = {
    option: code for code, option in EQUIT_CURVE_TO_OPTION.items()
}

# Climate presets.
PRESET_STANDARD = "standard"
PRESET_VACATION = "vacation"
PRESET_BOOST = "boost"
PRESET_SCHEDULE = "schedule"

# Vacation mode persistence & defaults.
DEFAULT_VACATION_TEMP = 16.0
MIN_VACATION_TEMP = 10.0
MAX_VACATION_TEMP = 25.0
VACATION_STORE_VERSION = 1

# Domain services.
SERVICE_SET_EQUITHERM_CURVE = "set_equitherm_curve"
SERVICE_UPDATE_SETTINGS = "update_settings"

# Bundled Lovelace card static serving.
FRONTEND_URL_BASE = "/tngair_static"
CARD_FILENAME = "tngair-heatpump-card.js"
