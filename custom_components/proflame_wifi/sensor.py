"""Sensor platform for Proflame WiFi integration."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import FireplaceState
from .const import DOMAIN
from .coordinator import ProflameDataUpdateCoordinator
from .entity import ProflameEntity


@dataclass(frozen=True, kw_only=True)
class ProflameSensorDescription(SensorEntityDescription):
    """Describes a Proflame sensor entity."""

    value_fn: Callable[[FireplaceState], float | str | None]


def _format_timer_remaining(state: FireplaceState) -> str | None:
    """Format timer remaining as human-readable string.

    Timer values are in milliseconds.
    Returns format like "1h30m", "45m", "Off".
    """
    if state.timer_status != 1:
        return "Off"

    ms = state.timer_count
    if ms <= 0:
        return "Off"

    minutes = int(ms / 60000)
    if minutes <= 0:
        return "Off"
    elif minutes >= 60:
        hours = minutes // 60
        mins = minutes % 60
        if mins > 0:
            return f"{hours}h{mins}m"
        return f"{hours}h"
    return f"{minutes}m"


SENSOR_DESCRIPTIONS: tuple[ProflameSensorDescription, ...] = (
    ProflameSensorDescription(
        key="room_temperature",
        translation_key="room_temperature",
        name="Room Temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.FAHRENHEIT,
        value_fn=lambda state: state.room_temperature,
    ),
    ProflameSensorDescription(
        key="flame_level_display",
        translation_key="flame_level_display",
        name="Flame Level",
        icon="mdi:fire",
        value_fn=lambda state: state.flame_level,
    ),
    ProflameSensorDescription(
        key="fan_level_display",
        translation_key="fan_level_display",
        name="Fan Level",
        icon="mdi:fan",
        value_fn=lambda state: state.fan_level,
    ),
    ProflameSensorDescription(
        key="wifi_signal",
        translation_key="wifi_signal",
        name="WiFi Signal",
        device_class=SensorDeviceClass.SIGNAL_STRENGTH,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement="dBm",
        icon="mdi:wifi",
        value_fn=lambda state: -state.wifi_signal if state.wifi_signal else None,
    ),
    ProflameSensorDescription(
        key="main_mode",
        translation_key="main_mode",
        name="Operating Mode",
        icon="mdi:fire-circle",
        value_fn=lambda state: {
            0: "Off",
            1: "Standby",
            5: "Manual",
            6: "Smart",
            7: "Eco",
        }.get(state.main_mode, f"Mode {state.main_mode}"),
    ),
    ProflameSensorDescription(
        key="firmware_version",
        translation_key="firmware_version",
        name="Firmware Version",
        icon="mdi:information-outline",
        value_fn=lambda state: state.firmware_version or "Unknown",
    ),
    ProflameSensorDescription(
        key="timer_remaining",
        translation_key="timer_remaining",
        name="Timer Remaining",
        icon="mdi:timer-outline",
        value_fn=_format_timer_remaining,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Proflame sensor entities."""
    coordinator: ProflameDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]

    async_add_entities(
        ProflameSensor(coordinator, description)
        for description in SENSOR_DESCRIPTIONS
    )


class ProflameSensor(ProflameEntity, SensorEntity):
    """Representation of a Proflame sensor."""

    entity_description: ProflameSensorDescription

    def __init__(
        self,
        coordinator: ProflameDataUpdateCoordinator,
        description: ProflameSensorDescription,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> float | str | None:
        """Return the sensor value."""
        if self.coordinator.data is None:
            return None
        return self.entity_description.value_fn(self.coordinator.data)
