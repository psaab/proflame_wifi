"""
Proflame WiFi Dongle API Client

Protocol: WebSocket over TCP port 88
Commands use JSON format: {"control0":"<type>","value0":"<val>"}
Status uses JSON format: {"status0":"<type>","value0":"<val>"}
"""
from __future__ import annotations

import asyncio
import hashlib
import base64
import json
import logging
import os
import struct
from dataclasses import dataclass, field
from typing import Any, Callable

_LOGGER = logging.getLogger(__name__)

# Protocol constants
DEFAULT_PORT = 88
PING_INTERVAL = 5  # seconds - spec recommends 5s for reliable keep-alive
PING_MESSAGE = "PROFLAMEPING"
PONG_MESSAGE = "PROFLAMEPONG"
CONNECTION_ANNOUNCE = "PROFLAMECONNECTION"
CONNECTION_OPEN = "PROFLAMECONNECTIONOPEN"


@dataclass
class FireplaceState:
    """Represents the current state of the fireplace."""
    
    power: bool = False
    pilot: bool = False
    flame_level: int = 0  # 0-6
    fan_level: int = 0  # 0-6
    light_level: int = 0  # 0-6
    aux: bool = False
    front_flame: bool = False
    thermostat_enabled: bool = False
    thermostat_setpoint: float = 70.0
    room_temperature: float | None = None
    timer_status: int = 0
    timer_set: int = 0
    timer_count: int = 0
    burner_status: int = 0
    led_color: tuple[int, int, int] = (255, 100, 0)
    led_brightness: int = 100
    connected: bool = False
    firmware_version: str = ""
    serial_number: str = ""
    wifi_signal: int = 0
    main_mode: int = 0  # 0=off, 1=standby, 5=manual, 6=smart, 7=eco
    
    # Raw status codes for debugging
    raw_burner_status: str = ""


class ProflameWiFiError(Exception):
    """Base exception for Proflame WiFi errors."""


class ProflameConnectionError(ProflameWiFiError):
    """Connection error."""


class ProflameCommandError(ProflameWiFiError):
    """Command execution error."""


class WebSocketFrame:
    """WebSocket frame encoder/decoder."""
    
    OPCODE_TEXT = 0x1
    OPCODE_BINARY = 0x2
    OPCODE_CLOSE = 0x8
    OPCODE_PING = 0x9
    OPCODE_PONG = 0xA
    
    @staticmethod
    def encode(payload: str | bytes, masked: bool = True) -> bytes:
        """Encode a WebSocket text frame."""
        if isinstance(payload, str):
            payload = payload.encode('utf-8')
        
        # First byte: FIN=1, opcode=1 (text)
        frame = bytearray([0x81])
        
        # Second byte: mask bit + length
        length = len(payload)
        if length <= 125:
            if masked:
                frame.append(0x80 | length)
            else:
                frame.append(length)
        elif length <= 65535:
            if masked:
                frame.append(0x80 | 126)
            else:
                frame.append(126)
            frame.extend(struct.pack('>H', length))
        else:
            if masked:
                frame.append(0x80 | 127)
            else:
                frame.append(127)
            frame.extend(struct.pack('>Q', length))
        
        # Masking key and masked payload (for client->server)
        if masked:
            mask_key = os.urandom(4)
            frame.extend(mask_key)
            masked_payload = bytearray(len(payload))
            for i, b in enumerate(payload):
                masked_payload[i] = b ^ mask_key[i % 4]
            frame.extend(masked_payload)
        else:
            frame.extend(payload)
        
        return bytes(frame)
    
    @staticmethod
    def decode(data: bytes) -> tuple[str | bytes | None, int]:
        """Decode a WebSocket frame. Returns (payload, bytes_consumed)."""
        if len(data) < 2:
            return None, 0
        
        opcode = data[0] & 0x0f
        mask_bit = (data[1] >> 7) & 1
        payload_len = data[1] & 0x7f
        
        offset = 2
        
        if payload_len == 126:
            if len(data) < 4:
                return None, 0
            payload_len = struct.unpack('>H', data[2:4])[0]
            offset = 4
        elif payload_len == 127:
            if len(data) < 10:
                return None, 0
            payload_len = struct.unpack('>Q', data[2:10])[0]
            offset = 10
        
        mask_key = None
        if mask_bit:
            if len(data) < offset + 4:
                return None, 0
            mask_key = data[offset:offset+4]
            offset += 4
        
        if len(data) < offset + payload_len:
            return None, 0
        
        payload = data[offset:offset+payload_len]
        
        if mask_key:
            unmasked = bytearray(len(payload))
            for i, b in enumerate(payload):
                unmasked[i] = b ^ mask_key[i % 4]
            payload = bytes(unmasked)
        
        total_consumed = offset + payload_len
        
        if opcode == WebSocketFrame.OPCODE_TEXT:
            try:
                return payload.decode('utf-8'), total_consumed
            except:
                return payload, total_consumed
        
        return payload, total_consumed


class ProflameWiFiClient:
    """WebSocket client for Proflame WiFi dongle."""

    def __init__(
        self,
        host: str,
        port: int = DEFAULT_PORT,
        timeout: float = 10.0,
    ) -> None:
        """Initialize the client."""
        self._host = host
        self._port = port
        self._timeout = timeout
        self._state = FireplaceState()
        self._lock = asyncio.Lock()
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._connected = False
        self._ping_task: asyncio.Task | None = None
        self._receive_task: asyncio.Task | None = None
        self._callbacks: list[Callable[[FireplaceState], None]] = []
        self._buffer = bytearray()

    @property
    def host(self) -> str:
        """Return the host address."""
        return self._host

    @property
    def state(self) -> FireplaceState:
        """Return the current fireplace state."""
        return self._state

    @property
    def connected(self) -> bool:
        """Return connection status."""
        return self._connected and self._state.connected

    def add_callback(self, callback: Callable[[FireplaceState], None]) -> None:
        """Add a callback for state updates."""
        self._callbacks.append(callback)

    def remove_callback(self, callback: Callable[[FireplaceState], None]) -> None:
        """Remove a callback."""
        if callback in self._callbacks:
            self._callbacks.remove(callback)

    def _notify_callbacks(self) -> None:
        """Notify all callbacks of state change."""
        for callback in self._callbacks:
            try:
                callback(self._state)
            except Exception as e:
                _LOGGER.error("Callback error: %s", e)

    async def connect(self) -> bool:
        """Establish WebSocket connection to the dongle."""
        try:
            _LOGGER.info("Connecting to Proflame at %s:%d", self._host, self._port)
            
            self._reader, self._writer = await asyncio.wait_for(
                asyncio.open_connection(self._host, self._port),
                timeout=self._timeout,
            )
            
            # Send WebSocket upgrade request
            ws_key = base64.b64encode(os.urandom(16)).decode()
            upgrade_request = (
                f"GET / HTTP/1.1\r\n"
                f"Host: {self._host}:{self._port}\r\n"
                f"Upgrade: websocket\r\n"
                f"Connection: Upgrade\r\n"
                f"Sec-WebSocket-Key: {ws_key}\r\n"
                f"Sec-WebSocket-Version: 13\r\n"
                f"\r\n"
            )
            
            self._writer.write(upgrade_request.encode())
            await self._writer.drain()
            
            # Read upgrade response
            response = await asyncio.wait_for(
                self._reader.read(4096),
                timeout=self._timeout,
            )
            
            response_str = response.decode('utf-8', errors='replace')
            _LOGGER.debug("WebSocket upgrade response: %s", response_str[:200])
            
            if "101" not in response_str and "Switching Protocols" not in response_str:
                # Some devices might skip the handshake - try anyway
                _LOGGER.warning("Non-standard WebSocket response, continuing anyway")
            
            self._connected = True
            self._state.connected = True

            # Start background tasks
            self._receive_task = asyncio.create_task(self._receive_loop())
            self._ping_task = asyncio.create_task(self._ping_loop())

            # Send connection announcement - device expects this after WebSocket handshake
            # Device will respond with PROFLAMECONNECTIONOPEN and then send full status dump
            await self._send_raw(CONNECTION_ANNOUNCE)
            _LOGGER.debug("Sent %s", CONNECTION_ANNOUNCE)

            _LOGGER.info("Connected to Proflame WiFi at %s:%d", self._host, self._port)
            return True
            
        except asyncio.TimeoutError:
            _LOGGER.error("Connection timeout to %s:%d", self._host, self._port)
            self._state.connected = False
            raise ProflameConnectionError(f"Connection timeout to {self._host}:{self._port}")
        except OSError as err:
            _LOGGER.error("Connection failed to %s:%d: %s", self._host, self._port, err)
            self._state.connected = False
            raise ProflameConnectionError(f"Connection failed: {err}")

    async def disconnect(self) -> None:
        """Close the connection."""
        self._connected = False
        self._state.connected = False
        
        if self._ping_task:
            self._ping_task.cancel()
            try:
                await self._ping_task
            except asyncio.CancelledError:
                pass
            self._ping_task = None
        
        if self._receive_task:
            self._receive_task.cancel()
            try:
                await self._receive_task
            except asyncio.CancelledError:
                pass
            self._receive_task = None
        
        if self._writer:
            self._writer.close()
            try:
                await self._writer.wait_closed()
            except Exception:
                pass
        
        self._reader = None
        self._writer = None
        _LOGGER.info("Disconnected from Proflame WiFi")

    async def _receive_loop(self) -> None:
        """Background loop to receive messages."""
        while self._connected and self._reader:
            try:
                data = await asyncio.wait_for(
                    self._reader.read(4096),
                    timeout=60.0,
                )
                
                if not data:
                    _LOGGER.warning("Connection closed by server")
                    self._connected = False
                    self._state.connected = False
                    break
                
                self._buffer.extend(data)
                
                # Process complete frames
                while True:
                    payload, consumed = WebSocketFrame.decode(bytes(self._buffer))
                    if payload is None or consumed == 0:
                        break
                    
                    self._buffer = self._buffer[consumed:]
                    await self._handle_message(payload)
                    
            except asyncio.TimeoutError:
                # No data received, but connection might still be alive
                continue
            except asyncio.CancelledError:
                break
            except Exception as e:
                _LOGGER.error("Receive error: %s", e)
                self._connected = False
                self._state.connected = False
                break

    async def _ping_loop(self) -> None:
        """Background loop to send ping messages."""
        while self._connected:
            try:
                await asyncio.sleep(PING_INTERVAL)
                if self._connected:
                    await self._send_raw(PING_MESSAGE)
            except asyncio.CancelledError:
                break
            except Exception as e:
                _LOGGER.error("Ping error: %s", e)

    async def _handle_message(self, payload: str | bytes) -> None:
        """Handle an incoming message."""
        if isinstance(payload, bytes):
            payload = payload.decode('utf-8', errors='replace')
        
        _LOGGER.debug("Received: %s", payload)
        
        if payload == PONG_MESSAGE:
            _LOGGER.debug("Received PONG")
            return

        if payload == CONNECTION_OPEN:
            _LOGGER.info("Received connection confirmation from device")
            return

        try:
            data = json.loads(payload)
            self._update_state_from_message(data)
            self._notify_callbacks()
        except json.JSONDecodeError:
            _LOGGER.warning("Non-JSON message: %s", payload)

    def _update_state_from_message(self, data: dict[str, Any]) -> None:
        """Update state from a status message.

        The device sends two formats:
        1. Indexed format: {"status0":"param","value0":"val","status1":"param2","value1":"val2",...}
        2. Direct format: {"temperature_read":"700","timer_read":"3600000","rssi":"45",...}
        """
        # Handle indexed status fields (status0, status1, etc.)
        i = 0
        while True:
            status_key = f"status{i}"
            value_key = f"value{i}"

            if status_key not in data:
                break

            status_type = data[status_key]
            value = data.get(value_key, "")

            self._process_status(status_type, value)
            i += 1

        # Handle direct key-value format (e.g., temperature_read, timer_read, rssi)
        # These are aliases used in the direct format
        direct_mappings = {
            "temperature_read": "room_temperature",
            "timer_read": "timer_count",
            "rssi": "wifi_signal_str",
            "fw_revision": "fw_revision",
            "dongle_name": "dongle_name",
        }

        for direct_key, mapped_key in direct_mappings.items():
            if direct_key in data:
                self._process_status(mapped_key, str(data[direct_key]))

        # Also handle direct keys that match status names
        direct_status_keys = [
            "main_mode", "flame_control", "fan_control", "lamp_control",
            "pilot_control", "aux_control", "split_control", "thermo_control",
            "temperature_set", "timer_set", "timer_status", "timer_count",
            "room_temperature", "wifi_signal_str", "burner_status",
        ]
        for key in direct_status_keys:
            if key in data:
                self._process_status(key, str(data[key]))

    def _process_status(self, status_type: str, value: str) -> None:
        """Process a single status update.

        Temperature values from the device are encoded as Fahrenheit x 10.
        Timer values are in milliseconds.
        """
        try:
            if status_type == "fan_control":
                self._state.fan_level = int(value)
            elif status_type == "lamp_control":
                self._state.light_level = int(value)
            elif status_type == "burner_status":
                self._state.raw_burner_status = value
                status_code = int(value)
                self._state.burner_status = status_code
                # Decode burner status - this is a bit field
                # Based on the Proflame 2 RF protocol, the status encodes:
                # power, flame level, aux, etc.
                self._decode_burner_status(status_code)
            elif status_type == "main_mode":
                # main_mode: 0=off, 1=standby, 5=manual, 6=smart, 7=eco
                mode_val = int(value)
                self._state.main_mode = mode_val
                # Power is on only for heating modes (5=Manual, 6=Smart, 7=Eco)
                self._state.power = mode_val not in (0, 1)
            elif status_type == "flame_control":
                self._state.flame_level = int(value)
            elif status_type == "aux_control":
                self._state.aux = value == "1"
            elif status_type == "pilot_control":
                self._state.pilot = value == "1"
            elif status_type == "split_control" or status_type == "front_control":
                self._state.front_flame = value == "1"
            elif status_type == "timer_status":
                self._state.timer_status = int(value)
            elif status_type == "timer_set":
                # Timer values are in milliseconds
                self._state.timer_set = int(value)
            elif status_type == "timer_count":
                # Timer countdown in milliseconds
                self._state.timer_count = int(value)
            elif status_type == "thermo_control":
                self._state.thermostat_enabled = value == "1"
            elif status_type == "thermo_set":
                # thermo_set might be raw value
                self._state.thermostat_setpoint = float(value)
            elif status_type == "temperature_set":
                # temperature_set is Fahrenheit x 10 (e.g., 700 = 70.0°F)
                self._state.thermostat_setpoint = float(value) / 10.0
            elif status_type == "room_temperature":
                # room_temperature is Fahrenheit x 10 (e.g., 700 = 70.0°F)
                self._state.room_temperature = float(value) / 10.0
            elif status_type == "temperature":
                # Legacy handling - might be raw Fahrenheit
                self._state.room_temperature = float(value)
            elif status_type == "wifi_signal_str":
                # WiFi signal is positive value, actual RSSI is negative
                self._state.wifi_signal = int(value)
            elif status_type == "fw_revision":
                self._state.firmware_version = value
            elif status_type == "dongle_name":
                # Could store this if we had a field for it
                _LOGGER.debug("Device name: %s", value)
            else:
                _LOGGER.debug("Unknown status type: %s = %s", status_type, value)
        except (ValueError, TypeError) as e:
            _LOGGER.warning("Error parsing %s=%s: %s", status_type, value, e)

    def _decode_burner_status(self, status_code: int) -> None:
        """Decode the burner status bit field."""
        # burner_status provides flame level info but NOT power state
        # main_mode is the authoritative source for power state
        
        # Values seen in captures:
        # 32706, 32757, 32723, 32678 when on
        # -4370 when off
        
        # Don't update power state here - main_mode is authoritative
        # Just extract what we can about flame level
        if status_code > 0:
            # Lower bits might encode flame level
            lower = status_code & 0xFF
            flame = lower & 0x07
            if flame <= 6 and self._state.power:
                # Only update flame level if we think we're on
                self._state.flame_level = flame

    async def _send_raw(self, message: str) -> None:
        """Send a raw WebSocket text message."""
        if not self._writer:
            raise ProflameConnectionError("Not connected")
        
        frame = WebSocketFrame.encode(message, masked=True)
        self._writer.write(frame)
        await self._writer.drain()
        _LOGGER.debug("Sent: %s", message)

    async def _send_command(self, control_type: str, value: str) -> None:
        """Send a control command."""
        # CRITICAL: Use compact JSON with no spaces - device is strict about format
        command = json.dumps({
            "control0": control_type,
            "value0": value
        }, separators=(',', ':'))
        await self._send_raw(command)

    async def get_status(self) -> FireplaceState:
        """Get current status. Returns cached state since server pushes updates."""
        if not self._connected:
            await self.connect()
        
        # Send a ping to verify connection
        try:
            await self._send_raw(PING_MESSAGE)
        except Exception as e:
            self._state.connected = False
            raise ProflameConnectionError(f"Connection lost: {e}")
        
        return self._state

    async def set_power(self, on: bool) -> bool:
        """Turn fireplace on or off."""
        async with self._lock:
            if on:
                # When turning on, use the last known mode or default to Manual (5)
                # Don't change mode if already on
                if self._state.main_mode in (5, 6, 7):
                    # Already in a heating mode, just ensure it stays on
                    mode = self._state.main_mode
                else:
                    # Was off, default to Manual mode
                    mode = 5
                await self._send_command("main_mode", str(mode))
            else:
                await self._send_command("main_mode", "0")
            self._state.power = on
            return True

    async def set_mode(self, mode: int) -> bool:
        """Set operating mode.
        
        Modes:
            0 = Off
            1 = Standby/Pilot
            5 = Manual/Set (fixed flame)
            6 = Smart (auto temperature)
            7 = Eco (energy saving)
        """
        async with self._lock:
            await self._send_command("main_mode", str(mode))
            self._state.main_mode = mode
            self._state.power = mode not in (0, 1)
            return True

    async def set_flame_level(self, level: int) -> bool:
        """Set flame level (0-6)."""
        level = max(0, min(6, level))
        async with self._lock:
            await self._send_command("flame_control", str(level))
            self._state.flame_level = level
            return True

    async def set_fan_level(self, level: int) -> bool:
        """Set fan/blower level (0-6)."""
        level = max(0, min(6, level))
        async with self._lock:
            await self._send_command("fan_control", str(level))
            self._state.fan_level = level
            return True

    async def set_light_level(self, level: int) -> bool:
        """Set light level (0-6)."""
        level = max(0, min(6, level))
        async with self._lock:
            await self._send_command("lamp_control", str(level))
            self._state.light_level = level
            return True

    async def set_pilot(self, on: bool) -> bool:
        """Set pilot mode (CPI on/off)."""
        async with self._lock:
            await self._send_command("pilot_control", "1" if on else "0")
            self._state.pilot = on
            return True

    async def set_aux(self, on: bool) -> bool:
        """Set auxiliary output on/off."""
        async with self._lock:
            await self._send_command("aux_control", "1" if on else "0")
            self._state.aux = on
            return True

    async def set_thermostat(self, enabled: bool, setpoint: float | None = None) -> bool:
        """Enable/disable thermostat and set temperature."""
        async with self._lock:
            await self._send_command("thermo_control", "1" if enabled else "0")
            self._state.thermostat_enabled = enabled
            
            if setpoint is not None:
                # Temperature is sent as value * 10 (e.g., 80°F = 800)
                await self._send_command("temperature_set", str(int(setpoint * 10)))
                self._state.thermostat_setpoint = setpoint
            
            return True

    async def set_front_flame(self, on: bool) -> bool:
        """Set front flame / split flow on/off."""
        async with self._lock:
            await self._send_command("split_control", "1" if on else "0")
            self._state.front_flame = on
            return True

    async def set_timer(self, minutes: int) -> bool:
        """Set auto-off timer in minutes.

        Timer operation sequence (per Proflame protocol spec):
        - To start: Send timer_set with ms value, wait 200ms, send timer_status=1
        - To stop: Send timer_status=0

        Timer values are in MILLISECONDS:
        - 1 minute = 60,000 ms
        - 60 minutes = 3,600,000 ms
        - 360 minutes (6 hours max) = 21,600,000 ms
        """
        async with self._lock:
            if minutes <= 0:
                # Stop the timer
                await self._send_command("timer_status", "0")
                self._state.timer_status = 0
            else:
                # Timer is in milliseconds
                ms = minutes * 60 * 1000
                # Step 1: Set the timer value
                await self._send_command("timer_set", str(ms))
                self._state.timer_set = ms
                self._state.timer_count = ms
                # Step 2: Wait for device to process
                await asyncio.sleep(0.2)
                # Step 3: Start the timer
                await self._send_command("timer_status", "1")
                self._state.timer_status = 1
            return True

    async def set_led(
        self,
        brightness: int | None = None,
        color: tuple[int, int, int] | None = None,
    ) -> bool:
        """Set LED strip brightness and color.
        
        Note: The actual command names for LED control may vary.
        This is a placeholder implementation.
        """
        async with self._lock:
            if brightness is not None:
                # LED brightness might be controlled via lamp_control or a separate command
                await self._send_command("led_brightness", str(brightness))
                self._state.led_brightness = brightness
            
            if color is not None:
                # RGB color might need to be sent as separate commands or combined
                r, g, b = color
                await self._send_command("led_color", f"{r},{g},{b}")
                self._state.led_color = color
            
            return True
