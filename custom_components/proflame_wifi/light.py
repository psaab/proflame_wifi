"""Light platform for Proflame WiFi integration."""
from __future__ import annotations

import math
from typing import Any

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_RGB_COLOR,
    ColorMode,
    LightEntity,
    LightEntityFeature,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, MAX_LIGHT_LEVEL
from .coordinator import ProflameDataUpdateCoordinator
from .entity import ProflameEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Proflame light entities."""
    coordinator: ProflameDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([
        ProflameLight(coordinator),
        ProflameLEDLight(coordinator),
    ])


class ProflameLight(ProflameEntity, LightEntity):
    """Representation of the Proflame accent light."""

    _attr_name = "Accent Light"
    _attr_icon = "mdi:lightbulb-outline"
    _attr_color_mode = ColorMode.BRIGHTNESS
    _attr_supported_color_modes = {ColorMode.BRIGHTNESS}

    def __init__(self, coordinator: ProflameDataUpdateCoordinator) -> None:
        """Initialize the light."""
        super().__init__(coordinator, "light")

    @property
    def is_on(self) -> bool:
        """Return true if light is on."""
        if self.coordinator.data is None:
            return False
        return self.coordinator.data.light_level > 0

    @property
    def brightness(self) -> int | None:
        """Return the brightness of the light (0-255)."""
        if self.coordinator.data is None:
            return None
        level = self.coordinator.data.light_level
        # Convert 0-6 to 0-255
        return int((level / MAX_LIGHT_LEVEL) * 255)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn on the light."""
        if ATTR_BRIGHTNESS in kwargs:
            # Convert 0-255 to 0-6
            level = math.ceil((kwargs[ATTR_BRIGHTNESS] / 255) * MAX_LIGHT_LEVEL)
            level = max(1, min(MAX_LIGHT_LEVEL, level))
        else:
            # Default to max brightness if light was off
            level = MAX_LIGHT_LEVEL if not self.is_on else self.coordinator.data.light_level
            if level == 0:
                level = MAX_LIGHT_LEVEL
        await self.coordinator.async_set_light_level(level)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn off the light."""
        await self.coordinator.async_set_light_level(0)


class ProflameLEDLight(ProflameEntity, LightEntity):
    """Representation of the Proflame LED strip light (if equipped)."""

    _attr_name = "LED Strip"
    _attr_icon = "mdi:led-strip"
    _attr_color_mode = ColorMode.RGB
    _attr_supported_color_modes = {ColorMode.RGB}

    def __init__(self, coordinator: ProflameDataUpdateCoordinator) -> None:
        """Initialize the LED light."""
        super().__init__(coordinator, "led")

    @property
    def is_on(self) -> bool:
        """Return true if LED is on."""
        if self.coordinator.data is None:
            return False
        return self.coordinator.data.led_brightness > 0

    @property
    def brightness(self) -> int | None:
        """Return the brightness of the LED (0-255)."""
        if self.coordinator.data is None:
            return None
        # Convert 0-100 to 0-255
        return int((self.coordinator.data.led_brightness / 100) * 255)

    @property
    def rgb_color(self) -> tuple[int, int, int] | None:
        """Return the RGB color of the LED."""
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.led_color

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn on the LED."""
        brightness = None
        color = None

        if ATTR_BRIGHTNESS in kwargs:
            # Convert 0-255 to 0-100
            brightness = int((kwargs[ATTR_BRIGHTNESS] / 255) * 100)

        if ATTR_RGB_COLOR in kwargs:
            color = tuple(kwargs[ATTR_RGB_COLOR])

        if brightness is None and not self.is_on:
            brightness = 100  # Default to full brightness

        await self.coordinator.async_set_led(brightness=brightness, color=color)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn off the LED."""
        await self.coordinator.async_set_led(brightness=0)
