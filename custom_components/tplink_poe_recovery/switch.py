"""Schalter für die PoE Auto Recovery des TP-Link Switches."""

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .client import PortRecovery, TpLinkPoeError
from .const import CONF_CREATE_PORT_SWITCHES
from .coordinator import TpLinkPoeConfigEntry, TpLinkPoeCoordinator
from .entity import TpLinkPoeEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TpLinkPoeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Den globalen Schalter und die Portschalter anlegen."""
    coordinator = entry.runtime_data.coordinator

    created: set[int] = set()

    @callback
    def _async_add_port_switches() -> None:
        """Portschalter für neu aufgetauchte PoE-Ports nachtragen."""
        data = coordinator.data
        if data is None or not entry.options.get(CONF_CREATE_PORT_SWITCHES, True):
            return
        new = [
            TpLinkPortRecoverySwitch(coordinator, port.number)
            for port in data.ports
            if port.number not in created
        ]
        created.update(port.number for port in data.ports)
        if new:
            async_add_entities(new)

    async_add_entities([TpLinkGlobalRecoverySwitch(coordinator)])
    _async_add_port_switches()
    entry.async_on_unload(coordinator.async_add_listener(_async_add_port_switches))


class TpLinkGlobalRecoverySwitch(TpLinkPoeEntity, SwitchEntity):
    """PoE Auto Recovery des ganzen Switches."""

    def __init__(self, coordinator: TpLinkPoeCoordinator) -> None:
        """Schalter auf den globalen Status legen."""
        super().__init__(coordinator, "global_recovery")
        self._attr_name = "PoE Auto Recovery"
        self._attr_icon = "mdi:autorenew"

    @property
    def is_on(self) -> bool | None:
        """Der globale Status der PoE Auto Recovery."""
        data = self.coordinator.data
        return data.global_enabled if data else None

    async def async_turn_on(self, **kwargs) -> None:
        """PoE Auto Recovery einschalten."""
        await self._async_turn(True)

    async def async_turn_off(self, **kwargs) -> None:
        """PoE Auto Recovery ausschalten."""
        await self._async_turn(False)

    async def _async_turn(self, enabled: bool) -> None:
        """Schreibbefehl senden und den gelesenen Zustand übernehmen."""
        client = self.coordinator.client
        try:
            await self.async_apply(lambda: client.set_global_recovery(enabled))
        except TpLinkPoeError as err:
            raise HomeAssistantError(str(err)) from err


class TpLinkPortRecoverySwitch(TpLinkPoeEntity, SwitchEntity):
    """PoE Auto Recovery eines einzelnen Ports."""

    def __init__(self, coordinator: TpLinkPoeCoordinator, number: int) -> None:
        """Schalter auf einen Port legen."""
        super().__init__(coordinator, f"port_{number}_recovery")
        self._number = number
        self._attr_name = f"Port {number} PoE Auto Recovery"
        self._attr_icon = "mdi:power-plug"

    @property
    def _port(self) -> PortRecovery | None:
        """Die zuletzt gelesene Zeile dieses Ports."""
        data = self.coordinator.data
        return data.port(self._number) if data else None

    @property
    def is_on(self) -> bool | None:
        """Der Status dieses Ports."""
        return self._port.enabled if self._port else None

    async def async_turn_on(self, **kwargs) -> None:
        """PoE Auto Recovery dieses Ports einschalten."""
        port = self._port
        if port is None:
            raise HomeAssistantError(f"Port {self._number} fehlt in der Antwort des Switches.")
        if not port.ping_ip:
            raise HomeAssistantError(
                f"Port {self._number} hat keine Ping-IP konfiguriert. PoE Auto Recovery "
                "kann für diesen Port erst aktiviert werden, nachdem in der "
                "Switch-Weboberfläche eine Ping-IP eingetragen ist."
            )
        await self._async_turn(True)

    async def async_turn_off(self, **kwargs) -> None:
        """PoE Auto Recovery dieses Ports ausschalten."""
        await self._async_turn(False)

    async def _async_turn(self, enabled: bool) -> None:
        """Schreibbefehl senden und den gelesenen Zustand übernehmen."""
        port = self._port
        if port is None:
            raise HomeAssistantError(f"Port {self._number} fehlt in der Antwort des Switches.")
        client = self.coordinator.client
        try:
            await self.async_apply(lambda: client.set_port_recovery(port, enabled))
        except TpLinkPoeError as err:
            raise HomeAssistantError(str(err)) from err
