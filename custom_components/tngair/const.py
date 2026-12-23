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
VERSION = "0.16.0"

# Connection modes & local/hybrid server configuration.
CONF_CONNECTION_MODE = "connection_mode"
MODE_CLOUD = "cloud"
MODE_LOCAL_READ_CLOUD_WRITE = "local_read_cloud_write"
MODE_HYBRID = "hybrid"
MODE_LOCAL_OFFLINE = "local_offline"
CONNECTION_MODES = (
    MODE_CLOUD,
    MODE_LOCAL_READ_CLOUD_WRITE,
    MODE_HYBRID,
    MODE_LOCAL_OFFLINE,
)

CONF_LOCAL_HOST = "local_host"
DEFAULT_LOCAL_HOST = "0.0.0.0"

CONF_LOCAL_PORT = "local_port"
DEFAULT_LOCAL_PORT = 80

CONF_CLOUD_IP = "cloud_ip"
DEFAULT_CLOUD_IP = "81.2.194.227"

CONF_ENABLE_HTTPS_RELAY = "enable_https_relay"
DEFAULT_ENABLE_HTTPS_RELAY = False

HYBRID_FORWARD_TIMEOUT = 3  # seconds
LOCAL_PENDING_MAX_CYCLES = 3
LOCAL_STATE_STORE_VERSION = 1
DEFAULT_POOL_TEMP = 37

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

# Adaptive equitherm control configuration & persistence.
ADAPTIVE_STORE_VERSION = 1
CONF_ADAPTIVE_OUTDOOR_TEMP_ENTITY = "adaptive_outdoor_temp_entity"
CONF_ADAPTIVE_OUTDOOR_HUMIDITY_ENTITY = "adaptive_outdoor_humidity_entity"
CONF_ADAPTIVE_WEATHER_ENTITY = "adaptive_weather_entity"
CONF_ADAPTIVE_ROOM_TEMP_ENTITY = "adaptive_room_temp_entity"
CONF_ADAPTIVE_ROOM_TEMP_ENTITIES = "adaptive_room_temp_entities"
CONF_ADAPTIVE_ROOM_TEMP_AGGREGATION = "adaptive_room_temp_aggregation"
CONF_ADAPTIVE_AGGRESSIVENESS = "adaptive_aggressiveness"
CONF_ADAPTIVE_MIN_WATER_TEMP = "adaptive_min_water_temp"
CONF_ADAPTIVE_MAX_WATER_TEMP = "adaptive_max_water_temp"
CONF_ADAPTIVE_MAX_OFFSET = "adaptive_max_offset"
CONF_ADAPTIVE_UPDATE_INTERVAL = "adaptive_update_interval"
CONF_ANOMALY_NOTIFICATIONS = "anomaly_notifications"

ROOM_AGG_AVERAGE = "average"
ROOM_AGG_MIN = "min"
ROOM_AGG_MAX = "max"
ROOM_AGG_MEDIAN = "median"
ROOM_AGG_OPTIONS = (ROOM_AGG_AVERAGE, ROOM_AGG_MIN, ROOM_AGG_MAX, ROOM_AGG_MEDIAN)
DEFAULT_ADAPTIVE_ROOM_TEMP_AGGREGATION = ROOM_AGG_AVERAGE
DEFAULT_ANOMALY_NOTIFICATIONS = True
EVENT_ANOMALY = "tngair_anomaly"

ADAPTIVE_AGGRESSIVENESS_OPTIONS = ("gentle", "balanced", "responsive")
DEFAULT_ADAPTIVE_AGGRESSIVENESS = "balanced"
DEFAULT_ADAPTIVE_MIN_WATER_TEMP = 20
DEFAULT_ADAPTIVE_MAX_WATER_TEMP = 50
DEFAULT_ADAPTIVE_MAX_OFFSET = 6
DEFAULT_ADAPTIVE_UPDATE_INTERVAL = 20  # minutes

# PV (FVE) + HDO energy optimization configuration & persistence.
ENERGY_STORE_VERSION = 1
CONF_ENERGY_PV_POWER_ENTITY = "energy_pv_power_entity"
CONF_ENERGY_GRID_POWER_ENTITY = "energy_grid_power_entity"
CONF_ENERGY_GRID_EXPORT_POSITIVE = "energy_grid_export_positive"
CONF_ENERGY_BATTERY_SOC_ENTITY = "energy_battery_soc_entity"
CONF_ENERGY_SURPLUS_START_W = "energy_surplus_start_w"
CONF_ENERGY_SURPLUS_STOP_W = "energy_surplus_stop_w"
CONF_ENERGY_MIN_BATTERY_SOC = "energy_min_battery_soc"
CONF_ENERGY_PV_USE_PRODUCTION = "energy_pv_use_production"
CONF_ENERGY_SOLAR_BOILER_TEMP = "energy_solar_boiler_temp"
CONF_ENERGY_SOLAR_HEATING_BOOST = "energy_solar_heating_boost"
CONF_ENERGY_DEFER_ENABLED = "energy_defer_enabled"
CONF_ENERGY_DEFER_START_HOUR = "energy_defer_start_hour"
CONF_ENERGY_DEFER_FALLBACK_HOUR = "energy_defer_fallback_hour"
CONF_ENERGY_ECO_BOILER_TEMP = "energy_eco_boiler_temp"
CONF_ENERGY_NIGHT_DHW_ENABLED = "energy_night_dhw_enabled"  # legacy bool (migrated to mode)
CONF_ENERGY_NIGHT_DHW_MODE = "energy_night_dhw_mode"
CONF_ENERGY_NIGHT_DHW_START_HOUR = "energy_night_dhw_start_hour"
CONF_ENERGY_NIGHT_DHW_END_HOUR = "energy_night_dhw_end_hour"
CONF_ENERGY_MIDDAY_BOILER_ENABLED = "energy_midday_boiler_enabled"
CONF_ENERGY_MIDDAY_START_HOUR = "energy_midday_start_hour"
CONF_ENERGY_MIDDAY_END_HOUR = "energy_midday_end_hour"
CONF_ENERGY_MIDDAY_BOILER_BOOST = "energy_midday_boiler_boost"
CONF_ENERGY_HDO_ENTITY = "energy_hdo_entity"
CONF_ENERGY_HDO_VT_SCHEDULE = "energy_hdo_vt_schedule"
CONF_ENERGY_VT_HEATING_OFFSET = "energy_vt_heating_offset"
CONF_ENERGY_PRE_VT_BOOST = "energy_pre_vt_boost"
CONF_ENERGY_VT_DEFER_BOILER = "energy_vt_defer_boiler"
CONF_ENERGY_VT_BOILER_OFF = "energy_vt_boiler_off"
CONF_ENERGY_VT_BOILER_MIN_TEMP = "energy_vt_boiler_min_temp"
CONF_ENERGY_VT_HEATING_PAUSE = "energy_vt_heating_pause"
CONF_ENERGY_VT_PAUSE_MIN_OUTDOOR_TEMP = "energy_vt_pause_min_outdoor_temp"
CONF_ENERGY_VT_PAUSE_MAX_ROOM_DROP = "energy_vt_pause_max_room_drop"
CONF_ENERGY_VT_BATTERY_BYPASS_SOC = "energy_vt_battery_bypass_soc"
CONF_ENERGY_PV_FORECAST_TODAY_ENTITY = "energy_pv_forecast_today_entity"
CONF_ENERGY_PV_FORECAST_TOMORROW_ENTITY = "energy_pv_forecast_tomorrow_entity"
CONF_ENERGY_PV_FORECAST_MIN_KWH = "energy_pv_forecast_min_kwh"
CONF_ENERGY_BATTERY_CAPACITY_KWH = "energy_battery_capacity_kwh"
CONF_ENERGY_LEGIONELLA_ENABLED = "energy_legionella_enabled"
CONF_ENERGY_LEGIONELLA_INTERVAL_DAYS = "energy_legionella_interval_days"
CONF_ENERGY_LEGIONELLA_TEMP = "energy_legionella_temp"
CONF_ENERGY_SEASONAL_ENABLED = "energy_seasonal_enabled"
CONF_ENERGY_SUMMER_OFF_TEMP = "energy_summer_off_temp"
CONF_ENERGY_WINTER_ON_TEMP = "energy_winter_on_temp"

DEFAULT_ENERGY_GRID_EXPORT_POSITIVE = False
DEFAULT_ENERGY_SURPLUS_START_W = 1500
DEFAULT_ENERGY_SURPLUS_STOP_W = 300
DEFAULT_ENERGY_MIN_BATTERY_SOC = 80
DEFAULT_ENERGY_PV_USE_PRODUCTION = False
DEFAULT_ENERGY_SOLAR_BOILER_TEMP = 56
DEFAULT_ENERGY_SOLAR_HEATING_BOOST = 2.0
DEFAULT_ENERGY_DEFER_ENABLED = True
DEFAULT_ENERGY_DEFER_START_HOUR = 22
NIGHT_DHW_MODE_OFF = "off"
NIGHT_DHW_MODE_AUTO = "auto"
NIGHT_DHW_MODE_MANUAL = "manual"
NIGHT_DHW_MODES = (NIGHT_DHW_MODE_OFF, NIGHT_DHW_MODE_AUTO, NIGHT_DHW_MODE_MANUAL)

DEFAULT_ENERGY_DEFER_FALLBACK_HOUR = 11
DEFAULT_ENERGY_ECO_BOILER_TEMP = 42
DEFAULT_ENERGY_NIGHT_DHW_ENABLED = False
DEFAULT_ENERGY_NIGHT_DHW_MODE = NIGHT_DHW_MODE_OFF
DEFAULT_ENERGY_NIGHT_DHW_START_HOUR = 22
DEFAULT_ENERGY_NIGHT_DHW_END_HOUR = 5
DEFAULT_ENERGY_MIDDAY_BOILER_ENABLED = False
DEFAULT_ENERGY_MIDDAY_START_HOUR = 12
DEFAULT_ENERGY_MIDDAY_END_HOUR = 15
DEFAULT_ENERGY_MIDDAY_BOILER_BOOST = 2
DEFAULT_ENERGY_HDO_VT_SCHEDULE = ""
DEFAULT_ENERGY_VT_HEATING_OFFSET = -2.0
DEFAULT_ENERGY_PRE_VT_BOOST = 1.0
DEFAULT_ENERGY_VT_DEFER_BOILER = True
DEFAULT_ENERGY_VT_BOILER_OFF = False
DEFAULT_ENERGY_VT_BOILER_MIN_TEMP = 35
DEFAULT_ENERGY_VT_HEATING_PAUSE = False
DEFAULT_ENERGY_VT_PAUSE_MIN_OUTDOOR_TEMP = -10
DEFAULT_ENERGY_VT_PAUSE_MAX_ROOM_DROP = 0.5
DEFAULT_ENERGY_VT_BATTERY_BYPASS_SOC = 60
DEFAULT_ENERGY_PV_FORECAST_MIN_KWH = 8.0
DEFAULT_ENERGY_BATTERY_CAPACITY_KWH = 10.0
DEFAULT_ENERGY_LEGIONELLA_ENABLED = False
DEFAULT_ENERGY_LEGIONELLA_INTERVAL_DAYS = 14
DEFAULT_ENERGY_LEGIONELLA_TEMP = 60
DEFAULT_ENERGY_SEASONAL_ENABLED = False
DEFAULT_ENERGY_SUMMER_OFF_TEMP = 16.0
DEFAULT_ENERGY_WINTER_ON_TEMP = 14.0

# Domain services.
SERVICE_SET_EQUITHERM_CURVE = "set_equitherm_curve"
SERVICE_SET_THERMOSTAT_SCHEDULE = "set_thermostat_schedule"
SERVICE_UPDATE_SETTINGS = "update_settings"
SERVICE_SET_DIAGNOSTICS = "set_diagnostics"
SERVICE_RESET_ADAPTIVE_LEARNING = "reset_adaptive_learning"
SERVICE_APPLY_LEARNED_CURVE = "apply_learned_curve"

# Bundled Lovelace card static serving.
FRONTEND_URL_BASE = "/tngair_static"
CARD_FILENAME = "tngair-heatpump-card.js"
