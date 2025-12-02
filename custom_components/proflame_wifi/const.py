"""Constants for the Proflame WiFi integration."""
from __future__ import annotations

from typing import Final

DOMAIN: Final = "proflame_wifi"

# Configuration keys
CONF_HOST: Final = "host"
CONF_PORT: Final = "port"
CONF_SERIAL: Final = "serial"

# Default values
DEFAULT_PORT: Final = 88
DEFAULT_SCAN_INTERVAL: Final = 5

# Device attributes
ATTR_POWER: Final = "power"
ATTR_PILOT: Final = "pilot"
ATTR_FLAME_LEVEL: Final = "flame_level"
ATTR_FAN_LEVEL: Final = "fan_level"
ATTR_LIGHT_LEVEL: Final = "light_level"
ATTR_AUX: Final = "aux"
ATTR_FRONT_FLAME: Final = "front_flame"
ATTR_THERMOSTAT: Final = "thermostat"
ATTR_THERMOSTAT_SETPOINT: Final = "thermostat_setpoint"
ATTR_ROOM_TEMP: Final = "room_temperature"
ATTR_LED_COLOR: Final = "led_color"
ATTR_LED_BRIGHTNESS: Final = "led_brightness"
ATTR_SPLIT_FLOW: Final = "split_flow"

# Command types
CMD_GET_STATUS: Final = 0x01
CMD_SET_POWER: Final = 0x02
CMD_SET_FLAME: Final = 0x03
CMD_SET_FAN: Final = 0x04
CMD_SET_LIGHT: Final = 0x05
CMD_SET_PILOT: Final = 0x06
CMD_SET_AUX: Final = 0x07
CMD_SET_THERMOSTAT: Final = 0x08
CMD_SET_LED: Final = 0x09

# Value ranges
MIN_FLAME_LEVEL: Final = 0
MAX_FLAME_LEVEL: Final = 6
MIN_FAN_LEVEL: Final = 0
MAX_FAN_LEVEL: Final = 6
MIN_LIGHT_LEVEL: Final = 0
MAX_LIGHT_LEVEL: Final = 6
MIN_TEMP: Final = 50
MAX_TEMP: Final = 90

# Platforms
PLATFORMS: Final = ["switch", "fan", "light", "number", "climate", "binary_sensor", "sensor"]

# Services
SERVICE_SET_FLAME_LEVEL: Final = "set_flame_level"
SERVICE_SET_LED_COLOR: Final = "set_led_color"
