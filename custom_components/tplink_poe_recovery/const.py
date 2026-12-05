"""Konstanten der TP-Link PoE Auto Recovery Integration."""

from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME, Platform

DOMAIN = "tplink_poe_recovery"

# Zusatzangaben der Integration.
CONF_SCAN_INTERVAL = "scan_interval"
CONF_CREATE_PORT_SWITCHES = "create_port_switches"
CONF_CREATE_PORT_SENSORS = "create_port_sensors"

DEFAULT_SCAN_INTERVAL = 30
DEFAULT_TIMEOUT = 10.0

PLATFORMS = [Platform.SENSOR, Platform.SWITCH]

MANUFACTURER = "TP-Link"
