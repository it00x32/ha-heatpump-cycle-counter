"""Constants for the Heat Pump Cycle Counter integration."""

from __future__ import annotations

DOMAIN = "heatpump_cycle_counter"

# Configuration keys
CONF_NAME = "name"
CONF_FLOW_TEMP_ENTITY = "flow_temp_entity"
CONF_SETPOINT_ENTITY = "setpoint_entity"
CONF_POWER_ENTITY = "power_entity"
CONF_POWER_MODE = "power_mode"
CONF_DETECTION_MODE = "detection_mode"

CONF_TEMP_ON = "temp_on"
CONF_TEMP_OFF = "temp_off"
CONF_DELTA_RISE = "delta_rise"
CONF_DELTA_FALL = "delta_fall"
CONF_SETPOINT_OFFSET_ON = "setpoint_offset_on"
CONF_SETPOINT_OFFSET_OFF = "setpoint_offset_off"

CONF_DHW_ENABLED = "dhw_enabled"
CONF_DHW_TEMP_THRESHOLD = "dhw_temp_threshold"

CONF_POWER_ON_W = "power_on_w"
CONF_POWER_OFF_W = "power_off_w"
CONF_MIN_PAUSE_MINUTES = "min_pause_minutes"

# Detection modes
DETECTION_MODE_HYSTERESIS = "hysteresis"
DETECTION_MODE_DELTA = "delta"
DETECTION_MODE_SETPOINT = "setpoint"

DETECTION_MODES = [
    DETECTION_MODE_HYSTERESIS,
    DETECTION_MODE_DELTA,
    DETECTION_MODE_SETPOINT,
]

# Power sensor modes
POWER_MODE_NONE = "none"
POWER_MODE_DEDICATED = "dedicated"
POWER_MODE_HOUSE_TOTAL = "house_total"

POWER_MODES = [
    POWER_MODE_NONE,
    POWER_MODE_DEDICATED,
    POWER_MODE_HOUSE_TOTAL,
]

# Operating modes
MODE_IDLE = "idle"
MODE_HEATING = "heating"
MODE_DHW = "dhw"

# Default values
DEFAULT_NAME = "Heat Pump"
DEFAULT_DETECTION_MODE = DETECTION_MODE_HYSTERESIS
DEFAULT_POWER_MODE = POWER_MODE_NONE

DEFAULT_TEMP_ON = 29.0
DEFAULT_TEMP_OFF = 27.5
DEFAULT_DELTA_RISE = 2.0
DEFAULT_DELTA_FALL = 2.0
DEFAULT_SETPOINT_OFFSET_ON = 0.5
DEFAULT_SETPOINT_OFFSET_OFF = 1.0

DEFAULT_DHW_ENABLED = True
DEFAULT_DHW_TEMP_THRESHOLD = 40.0

DEFAULT_POWER_ON_W = 800.0
DEFAULT_POWER_OFF_W = 300.0
DEFAULT_MIN_PAUSE_MINUTES = 0

# Services
SERVICE_RESET_COUNTERS = "reset_counters"
SERVICE_SET_COUNTERS = "set_counters"
