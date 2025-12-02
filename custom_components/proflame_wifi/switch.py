"""Switch platform for Proflame WiFi integration."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Coroutine

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import FireplaceState
from .const import DOMAIN
from .coordinator import ProflameDataUpdateCoordinator
from .entity import ProflameEntity


@dataclass(frozen=True, kw_only=True)
class ProflameSwitchEntityDescription(SwitchEntityDescription):
    """Describes a Proflame switch entity."""

    value_fn: Callable[[FireplaceState], bool]
    set_fn: Callable[[ProflameDataUpdateCoordinator, bool], Coroutine[Any, Any, None]]


SWITCH_DESCRIPTIONS: tuple[ProflameSwitchEntityDescription, ...] = (
    ProflameSwitchEntityDescription(
        key="power",
        translation_key="power",
        name="Power",
        icon="mdi:fire",
        value_fn=lambda state: state.power,
        set_fn=lambda coord, val: coord.async_set_power(val),
    ),
    ProflameSwitchEntityDescription(
        key="pilot",
        translation_key="pilot",
        name="Continuous Pilot",
        icon="mdi:flame",
        value_fn=lambda state: state.pilot,
        set_fn=lambda coord, val: coord.async_set_pilot(val),
    ),
    ProflameSwitchEntityDescription(
        key="aux",
        translation_key="aux",
        name="Auxiliary Output",
        icon="mdi:power-plug",
        value_fn=lambda state: state.aux,
        set_fn=lambda coord, val: coord.async_set_aux(val),
    ),
    ProflameSwitchEntityDescription(
        key="front_flame",
        translation_key="front_flame",
        name="Front Flame / Split Flow",
        icon="mdi:fire-circle",
        value_fn=lambda state: state.front_flame,
        set_fn=lambda coord, val: coord.async_set_front_flame(val),
    ),
    ProflameSwitchEntityDescription(
        key="thermostat",
        translation_key="thermostat_mode",
        name="Thermostat Mode",
        icon="mdi:thermostat",
        value_fn=lambda state: state.thermostat_enabled,
        set_fn=lambda coord, val: coord.async_set_thermostat(val),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Proflame switch entities."""
    coordinator: ProflameDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]

    async_add_entities(
        ProflameSwitch(coordinator, description) for description in SWITCH_DESCRIPTIONS
    )


class ProflameSwitch(ProflameEntity, SwitchEntity):
    """Representation of a Proflame switch."""

    entity_description: ProflameSwitchEntityDescription

    def __init__(
        self,
        coordinator: ProflameDataUpdateCoordinator,
        description: ProflameSwitchEntityDescription,
    ) -> None:
        """Initialize the switch."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool:
        """Return true if the switch is on."""
        if self.coordinator.data is None:
            return False
        return self.entity_description.value_fn(self.coordinator.data)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the switch on."""
        await self.entity_description.set_fn(self.coordinator, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the switch off."""
        await self.entity_description.set_fn(self.coordinator, False)
