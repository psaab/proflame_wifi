"""Base entity for Proflame WiFi integration."""
from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import ProflameDataUpdateCoordinator


class ProflameEntity(CoordinatorEntity[ProflameDataUpdateCoordinator]):
    """Base class for Proflame entities."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: ProflameDataUpdateCoordinator,
        entity_key: str,
    ) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        self._entity_key = entity_key
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{entity_key}"

    @property
    def device_info(self) -> DeviceInfo:
        """Return device information."""
        return DeviceInfo(
            identifiers={(DOMAIN, self.coordinator.config_entry.entry_id)},
            name=self.coordinator.config_entry.title,
            manufacturer="SIT Group",
            model="Proflame 2 WiFi",
            sw_version=self.coordinator.data.firmware_version if self.coordinator.data else None,
            serial_number=self.coordinator.data.serial_number if self.coordinator.data else None,
        )

    @property
    def available(self) -> bool:
        """Return if entity is available."""
        return super().available and (
            self.coordinator.data is not None and self.coordinator.data.connected
        )
