"""Climate platform for Proflame WiFi integration."""
from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.climate import (
    ClimateEntity,
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, MAX_TEMP, MIN_TEMP
from .coordinator import ProflameDataUpdateCoordinator
from .entity import ProflameEntity

_LOGGER = logging.getLogger(__name__)

# Fireplace mode constants
MODE_OFF = 0
MODE_STANDBY = 1
MODE_MANUAL = 5      # Manual flame control - no thermostat
MODE_SMART = 6       # Smart/Auto - thermostat controls flame
MODE_ECO = 7         # Eco - energy-saving thermostat

# Preset definitions
# Using lowercase for HA convention
PRESET_SMART = "smart"      # Thermostat mode - auto flame adjustment
PRESET_ECO = "eco"          # Energy-saving thermostat
PRESET_MANUAL = "manual"    # Fixed flame - no thermostat

PRESET_TO_MODE = {
    PRESET_SMART: MODE_SMART,
    PRESET_ECO: MODE_ECO,
    PRESET_MANUAL: MODE_MANUAL,
}

MODE_TO_PRESET = {
    MODE_SMART: PRESET_SMART,
    MODE_ECO: PRESET_ECO,
    MODE_MANUAL: PRESET_MANUAL,
}

# Modes where thermostat is active (flame adjusts to reach temperature)
THERMOSTAT_MODES = {MODE_SMART, MODE_ECO}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Proflame climate entity."""
    coordinator: ProflameDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([ProflameClimate(coordinator)])


class ProflameClimate(ProflameEntity, ClimateEntity):
    """Representation of the Proflame fireplace as a climate device.
    
    This climate entity supports three operating presets:
    - Smart: Thermostat mode where flame auto-adjusts to reach target temperature
    - Eco: Energy-saving thermostat mode
    - Manual: Fixed flame level (use Flame Level control to adjust)
    
    Temperature control only affects Smart and Eco modes. In Manual mode,
    the flame stays at whatever level you set via the Flame Level control.
    """

    _attr_name = "Thermostat"
    _attr_icon = "mdi:fireplace"
    _attr_translation_key = "fireplace_thermostat"
    
    # Supported HVAC modes
    _attr_hvac_modes = [HVACMode.OFF, HVACMode.HEAT]
    
    # Supported presets
    _attr_preset_modes = [PRESET_SMART, PRESET_ECO, PRESET_MANUAL]
    
    # Features we support
    _attr_supported_features = (
        ClimateEntityFeature.TARGET_TEMPERATURE |
        ClimateEntityFeature.PRESET_MODE |
        ClimateEntityFeature.TURN_ON |
        ClimateEntityFeature.TURN_OFF
    )
    
    # Temperature settings
    _attr_temperature_unit = UnitOfTemperature.FAHRENHEIT
    _attr_min_temp = MIN_TEMP
    _attr_max_temp = MAX_TEMP
    _attr_target_temperature_step = 1
    
    # Store last active preset for restoring when turning on
    _last_preset: str = PRESET_SMART

    def __init__(self, coordinator: ProflameDataUpdateCoordinator) -> None:
        """Initialize the climate entity."""
        super().__init__(coordinator, "climate")

    @property
    def hvac_mode(self) -> HVACMode:
        """Return the current HVAC mode.
        
        OFF: Fireplace is off (mode 0 or 1)
        HEAT: Fireplace is heating (mode 5, 6, or 7)
        """
        if self.coordinator.data is None:
            return HVACMode.OFF
        
        mode = self.coordinator.data.main_mode
        
        # Off or Standby = OFF
        if mode in (MODE_OFF, MODE_STANDBY):
            return HVACMode.OFF
        
        # Any heating mode = HEAT
        if mode in (MODE_MANUAL, MODE_SMART, MODE_ECO):
            return HVACMode.HEAT
        
        # Unknown mode, assume off
        return HVACMode.OFF

    @property
    def hvac_action(self) -> HVACAction | None:
        """Return the current HVAC action.
        
        OFF: Not running
        HEATING: Actively producing heat
        IDLE: Thermostat satisfied, flame at minimum or off
        """
        if self.coordinator.data is None:
            return None
        
        mode = self.coordinator.data.main_mode
        
        # Off or Standby
        if mode in (MODE_OFF, MODE_STANDBY):
            return HVACAction.OFF
        
        # Manual mode - always heating (no thermostat control)
        if mode == MODE_MANUAL:
            return HVACAction.HEATING
        
        # Smart or Eco mode - check if thermostat is satisfied
        if mode in THERMOSTAT_MODES:
            room_temp = self.coordinator.data.room_temperature
            setpoint = self.coordinator.data.thermostat_setpoint
            
            # If we have room temperature, check if we've reached setpoint
            if room_temp is not None and setpoint is not None:
                if room_temp >= setpoint:
                    return HVACAction.IDLE
            
            return HVACAction.HEATING
        
        return HVACAction.OFF

    @property
    def preset_mode(self) -> str | None:
        """Return the current preset mode."""
        if self.coordinator.data is None:
            return None
        
        mode = self.coordinator.data.main_mode
        preset = MODE_TO_PRESET.get(mode)
        
        # Track last active preset for restoration
        if preset is not None:
            self._last_preset = preset
        
        return preset

    @property
    def current_temperature(self) -> float | None:
        """Return the current room temperature if available."""
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.room_temperature

    @property
    def target_temperature(self) -> float | None:
        """Return the target temperature.
        
        Note: In Manual mode, this value is stored but doesn't affect operation.
        Switch to Smart or Eco mode for thermostat control.
        """
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.thermostat_setpoint

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        """Set the HVAC mode.
        
        OFF: Turn fireplace off
        HEAT: Turn on using last active preset (defaults to Smart)
        """
        if hvac_mode == HVACMode.OFF:
            await self.coordinator.async_set_mode(MODE_OFF)
        elif hvac_mode == HVACMode.HEAT:
            # Restore last used preset, default to Smart for thermostat control
            target_mode = PRESET_TO_MODE.get(self._last_preset, MODE_SMART)
            await self.coordinator.async_set_mode(target_mode)

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        """Set the preset mode.
        
        smart: Thermostat mode - flame auto-adjusts to reach target temperature
        eco: Energy-saving thermostat mode  
        manual: Fixed flame level - adjust with Flame Level control
        """
        if preset_mode not in PRESET_TO_MODE:
            _LOGGER.warning("Unknown preset mode: %s", preset_mode)
            return
        
        mode = PRESET_TO_MODE[preset_mode]
        self._last_preset = preset_mode
        await self.coordinator.async_set_mode(mode)

    async def async_set_temperature(self, **kwargs: Any) -> None:
        """Set the target temperature.
        
        If currently in Manual mode, this will switch to Smart mode
        so the thermostat can actually control the flame.
        """
        temperature = kwargs.get(ATTR_TEMPERATURE)
        if temperature is None:
            return
        
        # If in manual mode, switch to smart mode so temp setting has effect
        if self.coordinator.data and self.coordinator.data.main_mode == MODE_MANUAL:
            _LOGGER.debug("Switching from Manual to Smart mode for temperature control")
            await self.coordinator.async_set_mode(MODE_SMART)
            self._last_preset = PRESET_SMART
        
        # Set the temperature
        await self.coordinator.async_set_thermostat(True, temperature)

    async def async_turn_on(self) -> None:
        """Turn the fireplace on.
        
        Restores the last active preset (defaults to Smart).
        """
        target_mode = PRESET_TO_MODE.get(self._last_preset, MODE_SMART)
        await self.coordinator.async_set_mode(target_mode)

    async def async_turn_off(self) -> None:
        """Turn the fireplace off."""
        await self.coordinator.async_set_mode(MODE_OFF)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return additional state attributes."""
        attrs = {}
        
        if self.coordinator.data:
            # Show the raw mode value for debugging
            attrs["fireplace_mode"] = self.coordinator.data.main_mode
            attrs["flame_level"] = self.coordinator.data.flame_level
            attrs["fan_level"] = self.coordinator.data.fan_level
            
            # Indicate if thermostat is active
            mode = self.coordinator.data.main_mode
            attrs["thermostat_active"] = mode in THERMOSTAT_MODES
            
            # Show mode name
            mode_names = {
                0: "Off",
                1: "Standby", 
                5: "Manual",
                6: "Smart",
                7: "Eco",
            }
            attrs["mode_name"] = mode_names.get(mode, f"Unknown ({mode})")
        
        return attrs
