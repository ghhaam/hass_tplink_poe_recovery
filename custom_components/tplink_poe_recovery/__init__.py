"""TP-Link PoE Auto Recovery — Integration für Home Assistant."""

from datetime import timedelta
import logging

from homeassistant.core import HomeAssistant

from .client import TpLinkPoeClient
from .const import (
    CONF_CREATE_PORT_SENSORS,
    CONF_CREATE_PORT_SWITCHES,
    CONF_HOST,
    CONF_PASSWORD,
    CONF_SCAN_INTERVAL,
    CONF_USERNAME,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_TIMEOUT,
    PLATFORMS,
)
from .coordinator import TpLinkPoeConfigEntry, TpLinkPoeCoordinator, TpLinkPoeRuntimeData

_LOGGER = logging.getLogger(__name__)


def _flags(entry: TpLinkPoeConfigEntry) -> tuple[bool, bool]:
    """Die Optionen für Schalter und Sensoren als Tuple."""
    return (
        bool(entry.options.get(CONF_CREATE_PORT_SWITCHES, True)),
        bool(entry.options.get(CONF_CREATE_PORT_SENSORS, True)),
    )


async def async_setup_entry(hass: HomeAssistant, entry: TpLinkPoeConfigEntry) -> bool:
    """Client und Koordinator anlegen und die Plattformen laden."""
    client = TpLinkPoeClient(
        entry.data[CONF_HOST],
        entry.data[CONF_USERNAME],
        entry.data[CONF_PASSWORD],
        DEFAULT_TIMEOUT,
    )
    coordinator = TpLinkPoeCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = TpLinkPoeRuntimeData(client, coordinator, _flags(entry))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    _LOGGER.debug(
        "Switch %s eingerichtet: PoE Auto Recovery %s, %d PoE-Ports",
        entry.data[CONF_HOST],
        "an" if coordinator.data.global_enabled else "aus",
        len(coordinator.data.ports),
    )
    return True


async def _async_update_listener(hass: HomeAssistant, entry: TpLinkPoeConfigEntry) -> None:
    """Mit den geänderten Optionen umgehen."""
    flags = _flags(entry)
    coordinator = entry.runtime_data.coordinator
    coordinator.update_interval = timedelta(
        seconds=entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
    )
    if flags != entry.runtime_data.flags:
        entry.runtime_data.flags = flags
        # Schalter und Sensoren entstehen bei der Einrichtung, also neu laden.
        await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: TpLinkPoeConfigEntry) -> bool:
    """Plattformen entfernen und die Sitzung schließen."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        entry.runtime_data.client.close()
    return unload_ok
