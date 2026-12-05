"""Sensoren für die Statistik der PoE Auto Recovery."""

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import CONF_CREATE_PORT_SENSORS
from .coordinator import TpLinkPoeConfigEntry, TpLinkPoeCoordinator
from .entity import TpLinkPoeEntity

PARALLEL_UPDATES = 0

# (Feldname in PortRecovery, Name der Entity, Zustandsklasse, Symbol)
PORT_STATS = (
    ("failures", "PoE Recovery Failures", SensorStateClass.MEASUREMENT, "mdi:counter"),
    ("reboots", "PoE Recovery Reboots", SensorStateClass.TOTAL, "mdi:restart"),
    ("total_pings", "PoE Recovery Pings", SensorStateClass.TOTAL, "mdi:ping"),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TpLinkPoeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Statistik-Sensoren für die PoE-Ports anlegen."""
    coordinator = entry.runtime_data.coordinator

    created: set[tuple[int, str]] = set()

    @callback
    def _async_add_port_sensors() -> None:
        """Sensoren für neu aufgetauchte PoE-Ports nachtragen."""
        data = coordinator.data
        if data is None or not entry.options.get(CONF_CREATE_PORT_SENSORS, True):
            return
        new = []
        for port in data.ports:
            for attribute, label, state_class, icon in PORT_STATS:
                if (port.number, attribute) in created:
                    continue
                created.add((port.number, attribute))
                new.append(
                    TpLinkPortStatSensor(coordinator, port.number, attribute, label, state_class, icon)
                )
        if new:
            async_add_entities(new)

    _async_add_port_sensors()
    entry.async_on_unload(coordinator.async_add_listener(_async_add_port_sensors))


class TpLinkPortStatSensor(TpLinkPoeEntity, SensorEntity):
    """Eine Statistik-Spalte eines PoE-Ports."""

    def __init__(
        self,
        coordinator: TpLinkPoeCoordinator,
        number: int,
        attribute: str,
        label: str,
        state_class: SensorStateClass,
        icon: str,
    ) -> None:
        """Sensor auf eine Spalte eines Ports legen."""
        super().__init__(coordinator, f"port_{number}_{attribute}")
        self._number = number
        self._attribute = attribute
        self._attr_name = f"Port {number} {label}"
        self._attr_state_class = state_class
        self._attr_icon = icon

    @property
    def native_value(self) -> int | None:
        """Der Zahlenwert dieser Spalte."""
        data = self.coordinator.data
        port = data.port(self._number) if data else None
        return getattr(port, self._attribute) if port else None
