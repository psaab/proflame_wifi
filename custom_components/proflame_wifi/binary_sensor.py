"""Binary sensor platform for Proflame WiFi integration."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import FireplaceState
from .const import DOMAIN
from .coordinator import ProflameDataUpdateCoordinator
from .entity import ProflameEntity


@dataclass(frozen=True, kw_only=True)
class ProflameBinarySensorDescription(BinarySensorEntityDescription):
    """Describes a Proflame binary sensor entity."""

    value_fn: Callable[[FireplaceState], bool]


BINARY_SENSOR_DESCRIPTIONS: tuple[ProflameBinarySensorDescription, ...] = (
    ProflameBinarySensorDescription(
        key="connected",
        translation_key="connected",
        name="Connected",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        value_fn=lambda state: state.connected,
    ),
    ProflameBinarySensorDescription(
        key="flame_active",
        translation_key="flame_active",
        name="Flame Active",
        device_class=BinarySensorDeviceClass.HEAT,
        icon="mdi:fire",
        value_fn=lambda state: state.power and state.flame_level > 0,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Proflame binary sensor entities."""
    coordinator: ProflameDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]

    async_add_entities(
        ProflameBinarySensor(coordinator, description)
        for description in BINARY_SENSOR_DESCRIPTIONS
    )


class ProflameBinarySensor(ProflameEntity, BinarySensorEntity):
    """Representation of a Proflame binary sensor."""

    entity_description: ProflameBinarySensorDescription

    def __init__(
        self,
        coordinator: ProflameDataUpdateCoordinator,
        description: ProflameBinarySensorDescription,
    ) -> None:
        """Initialize the binary sensor."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool:
        """Return true if the binary sensor is on."""
        if self.coordinator.data is None:
            return False
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def available(self) -> bool:
        """Return if entity is available.
        
        Override for connectivity sensor to always be available.
        """
        if self.entity_description.key == "connected":
            return True
        return super().available
