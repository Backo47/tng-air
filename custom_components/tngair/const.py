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
