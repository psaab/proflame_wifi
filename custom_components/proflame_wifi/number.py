"""Number platform for Proflame WiFi integration."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Coroutine, Any

from homeassistant.components.number import (
    NumberEntity,
    NumberEntityDescription,
    NumberMode,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import FireplaceState
from .const import (
    DOMAIN,
    MAX_FAN_LEVEL,
    MAX_FLAME_LEVEL,
    MIN_FAN_LEVEL,
    MIN_FLAME_LEVEL,
)
from .coordinator import ProflameDataUpdateCoordinator
from .entity import ProflameEntity


@dataclass(frozen=True, kw_only=True)
class ProflameNumberEntityDescription(NumberEntityDescription):
    """Describes a Proflame number entity."""

    value_fn: Callable[[FireplaceState], float | None]
    set_fn: Callable[[ProflameDataUpdateCoordinator, float], Coroutine[Any, Any, None]]


NUMBER_DESCRIPTIONS: tuple[ProflameNumberEntityDescription, ...] = (
    ProflameNumberEntityDescription(
        key="flame_level",
        translation_key="flame_level",
        name="Flame Level",
        icon="mdi:fire",
        native_min_value=MIN_FLAME_LEVEL,
        native_max_value=MAX_FLAME_LEVEL,
        native_step=1,
        mode=NumberMode.SLIDER,
        value_fn=lambda state: state.flame_level,
        set_fn=lambda coord, val: coord.async_set_flame_level(int(val)),
    ),
    ProflameNumberEntityDescription(
        key="fan_level",
        translation_key="fan_level",
        name="Fan Level",
        icon="mdi:fan",
        native_min_value=MIN_FAN_LEVEL,
        native_max_value=MAX_FAN_LEVEL,
        native_step=1,
        mode=NumberMode.SLIDER,
        value_fn=lambda state: state.fan_level,
        set_fn=lambda coord, val: coord.async_set_fan_level(int(val)),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Proflame number entities."""
    coordinator: ProflameDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]

    async_add_entities(
        ProflameNumber(coordinator, description)
        for description in NUMBER_DESCRIPTIONS
    )


class ProflameNumber(ProflameEntity, NumberEntity):
    """Representation of a Proflame number entity."""

    entity_description: ProflameNumberEntityDescription

    def __init__(
        self,
        coordinator: ProflameDataUpdateCoordinator,
        description: ProflameNumberEntityDescription,
    ) -> None:
        """Initialize the number entity."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> float | None:
        """Return the current value."""
        if self.coordinator.data is None:
            return None
        return self.entity_description.value_fn(self.coordinator.data)

    async def async_set_native_value(self, value: float) -> None:
        """Set the value."""
        await self.entity_description.set_fn(self.coordinator, value)
