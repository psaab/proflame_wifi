"""DataUpdateCoordinator for Proflame WiFi integration."""
from __future__ import annotations

import logging
from datetime import timedelta
from typing import TYPE_CHECKING

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import FireplaceState, ProflameWiFiClient, ProflameWiFiError
from .const import DEFAULT_SCAN_INTERVAL, DOMAIN

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry

_LOGGER = logging.getLogger(__name__)


class ProflameDataUpdateCoordinator(DataUpdateCoordinator[FireplaceState]):
    """Class to manage fetching Proflame data."""

    config_entry: ConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        client: ProflameWiFiClient,
        entry: ConfigEntry,
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=DEFAULT_SCAN_INTERVAL),
        )
        self.client = client
        self.config_entry = entry

    async def _async_update_data(self) -> FireplaceState:
        """Fetch data from the Proflame WiFi dongle."""
        try:
            return await self.client.get_status()
        except ProflameWiFiError as err:
            raise UpdateFailed(f"Error communicating with fireplace: {err}") from err
        except Exception as err:
            raise UpdateFailed(f"Unexpected error: {err}") from err

    async def async_set_power(self, on: bool) -> None:
        """Turn fireplace on or off."""
        try:
            await self.client.set_power(on)
            await self.async_request_refresh()
        except ProflameWiFiError as err:
            _LOGGER.error("Failed to set power: %s", err)
            raise

    async def async_set_flame_level(self, level: int) -> None:
        """Set flame level."""
        try:
            await self.client.set_flame_level(level)
            await self.async_request_refresh()
        except ProflameWiFiError as err:
            _LOGGER.error("Failed to set flame level: %s", err)
            raise

    async def async_set_fan_level(self, level: int) -> None:
        """Set fan level."""
        try:
            await self.client.set_fan_level(level)
            await self.async_request_refresh()
        except ProflameWiFiError as err:
            _LOGGER.error("Failed to set fan level: %s", err)
            raise

    async def async_set_light_level(self, level: int) -> None:
        """Set light level."""
        try:
            await self.client.set_light_level(level)
            await self.async_request_refresh()
        except ProflameWiFiError as err:
            _LOGGER.error("Failed to set light level: %s", err)
            raise

    async def async_set_pilot(self, on: bool) -> None:
        """Set pilot mode."""
        try:
            await self.client.set_pilot(on)
            await self.async_request_refresh()
        except ProflameWiFiError as err:
            _LOGGER.error("Failed to set pilot: %s", err)
            raise

    async def async_set_aux(self, on: bool) -> None:
        """Set auxiliary output."""
        try:
            await self.client.set_aux(on)
            await self.async_request_refresh()
        except ProflameWiFiError as err:
            _LOGGER.error("Failed to set aux: %s", err)
            raise

    async def async_set_thermostat(
        self, enabled: bool, setpoint: float | None = None
    ) -> None:
        """Set thermostat mode and temperature."""
        try:
            await self.client.set_thermostat(enabled, setpoint)
            await self.async_request_refresh()
        except ProflameWiFiError as err:
            _LOGGER.error("Failed to set thermostat: %s", err)
            raise

    async def async_set_front_flame(self, on: bool) -> None:
        """Set front flame / split flow."""
        try:
            await self.client.set_front_flame(on)
            await self.async_request_refresh()
        except ProflameWiFiError as err:
            _LOGGER.error("Failed to set front flame: %s", err)
            raise

    async def async_set_led(
        self,
        brightness: int | None = None,
        color: tuple[int, int, int] | None = None,
    ) -> None:
        """Set LED strip settings."""
        try:
            await self.client.set_led(brightness, color)
            await self.async_request_refresh()
        except ProflameWiFiError as err:
            _LOGGER.error("Failed to set LED: %s", err)
            raise

    async def async_set_mode(self, mode: int) -> None:
        """Set operating mode (0=Off, 1=Standby, 5=Manual, 6=Smart, 7=Eco)."""
        try:
            await self.client.set_mode(mode)
            await self.async_request_refresh()
        except ProflameWiFiError as err:
            _LOGGER.error("Failed to set mode: %s", err)
            raise

    async def async_set_timer(self, minutes: int) -> None:
        """Set auto-off timer in minutes (0 to disable, max 360 = 6 hours)."""
        try:
            await self.client.set_timer(minutes)
            await self.async_request_refresh()
        except ProflameWiFiError as err:
            _LOGGER.error("Failed to set timer: %s", err)
            raise
