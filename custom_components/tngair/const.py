"""Constants for the TnG-Air integration."""

DOMAIN = "tngair"

CONF_USERNAME = "username"
CONF_PASSWORD = "password"

# Heat pumps are slow; the portal samples once a minute. Poll gently.
DEFAULT_SCAN_INTERVAL = 300  # seconds

MANUFACTURER = "TnG-Air"
