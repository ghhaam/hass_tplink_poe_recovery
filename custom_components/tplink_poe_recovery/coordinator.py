"""Aktualisierungskoordinator der Integration."""

import asyncio
from dataclasses import dataclass
from datetime import timedelta
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .client import DeviceInfo, RecoveryState, TpLinkAuthError, TpLinkPoeClient, TpLinkPoeError
from .const import CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL

_LOGGER = logging.getLogger(__name__)


@dataclass
class TpLinkPoeRuntimeData:
    """Client, Koordinator und die bei der Einrichtung verwendeten Optionen."""

    client: TpLinkPoeClient
    coordinator: "TpLinkPoeCoordinator"
    flags: tuple[bool, bool]


type TpLinkPoeConfigEntry = ConfigEntry[TpLinkPoeRuntimeData]


class TpLinkPoeCoordinator(DataUpdateCoordinator[RecoveryState]):
    """Liest die PoE-Auto-Recovery-Seite des Switches in festen Abstaenden."""

    def __init__(self, hass: HomeAssistant, config_entry: TpLinkPoeConfigEntry, client: TpLinkPoeClient) -> None:
        """Koordinator fuer einen Switch anlegen."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name="TP-Link PoE Auto Recovery",
            update_interval=timedelta(
                seconds=config_entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
            ),
        )
        self.client = client
        self.device_info: DeviceInfo | None = None

    async def _async_update_data(self) -> RecoveryState:
        """Eine Runde lesen; Fehler als UpdateFailed bzw. ConfigEntryAuthFailed."""
        try:
            state = await asyncio.to_thread(self.client.get_recovery_state)
            if self.device_info is None:
                self.device_info = await asyncio.to_thread(self.client.get_device_info)
            return state
        except TpLinkAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except TpLinkPoeError as err:
            raise UpdateFailed(str(err)) from err
