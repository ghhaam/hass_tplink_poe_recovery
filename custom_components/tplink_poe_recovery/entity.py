"""Gemeinsame Basis aller Entitaeten dieser Integration."""

import asyncio

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .client import RecoveryState
from .const import DOMAIN, MANUFACTURER
from .coordinator import TpLinkPoeCoordinator


class TpLinkPoeEntity(CoordinatorEntity[TpLinkPoeCoordinator]):
    """Entity, die an einem TP-Link-Switch haengt."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: TpLinkPoeCoordinator, key: str) -> None:
        """Schluessel und Geraet fuer diese Entity setzen."""
        super().__init__(coordinator)
        entry = coordinator.config_entry
        info = coordinator.device_info
        mac = entry.unique_id or ""
        self._attr_unique_id = f"{entry.unique_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, mac)},
            name=info.description if info and info.description else "TP-Link Switch",
            manufacturer=MANUFACTURER,
            model=info.hardware if info else None,
            sw_version=info.firmware if info else None,
            serial_number=mac,
            configuration_url=(
                f"http://{info.ip}/" if info and info.ip else f"http://{entry.data['host']}/"
            ),
        )

    async def async_apply(self, action) -> None:
        """Schreibenden Client-Aufruf im Ausführungsthread ausführen und nachziehen."""
        state: RecoveryState = await asyncio.to_thread(action)
        self.coordinator.async_set_updated_data(state)
