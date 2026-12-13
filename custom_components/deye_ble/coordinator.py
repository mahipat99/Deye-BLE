"""BLE transport and polling coordinator for Deye SUN-6K-G05P1."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
import logging
import time
from typing import Any

from bleak import BleakClient
from bleak.exc import BleakError
from bleak_retry_connector import establish_connection

from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ADDRESS
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.event import async_call_later, async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import (
    BLOCK_BACKOFF_AFTER,
    BLOCK_BACKOFF_BASE,
    BLOCK_BACKOFF_MAX,
    CHANNEL_CANDIDATES,
    CLOUD_BREAK_SECONDS,
    CONF_CLOUD_BREAK,
    CONF_CONNECTION_MODE,
    CONF_DEVICE_NAME,
    CONF_POLL_INTERVAL,
    DEFAULT_CLOUD_BREAK,
    DEFAULT_LOGGER_NAME,
    DEFAULT_POLL_INTERVAL,
    DOMAIN,
    IDLE_POLL_INTERVAL,
    IDLE_STATES,
    MIN_POLL_INTERVAL,
    MODE_ALWAYS_CONNECTED,
    MODE_ON_DEMAND,
    OFFLINE_AFTER_FAILED_CYCLES,
    PERSISTED_KEYS,
    REQUEST_GAP,
    RESPONSE_TIMEOUT,
    SERVICE_CHANNELS,
    SLOW_BLOCK_INTERVAL,
    STALE_REPLY_SETTLE,
    STORAGE_VERSION,
    ZERO_WHEN_OFFLINE,
)
from .models import DEFAULT_MODEL_PROFILE, detect_model
from .protocol import (
    LEGACY_STATE_SLUGS,
    METER_KEYS,
    DeyeProtocolError,
    DeyeRejectedError,
    build_at_command,
    decode_block,
    find_service_channels,
    parse_notification,
    reply_ready,
)
from .util import backoff_delay

_LOGGER = logging.getLogger(__name__)

# Always Connected: how often to check the link, and the longest retry gap.
LINK_WATCHDOG_INTERVAL = 30
LINK_WATCHDOG_MAX_BACKOFF = 600

# Startup: extra polls (seconds apart) if the very first connect fails.
INITIAL_RETRIES = 3
INITIAL_RETRY_DELAY = 10

type DeyeConfigEntry = ConfigEntry[DeyeBleCoordinator]


class DeyeTimeoutError(UpdateFailed):
    """The stick did not answer a request in time (as opposed to rejecting it)."""


class DeyeBleCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Manage a Deye BLE connection and poll its Modbus registers.

    Two user switches control behaviour:

    * BLE Connection (master): OFF disconnects at once, forces Automatic Polling
      OFF and blocks all BLE traffic (including Poll Now). ON only permits BLE;
      it never turns polling back on.
    * Automatic Polling: OFF stops scheduled reads. Poll Now still works while
      BLE Connection is ON. In Always Connected mode the link stays up.

    When the inverter stops answering (asleep at night, out of range) the
    coordinator keeps the last known energy values, reports production as zero,
    marks grid readings unavailable and slows polling down until it returns.
    """

    def __init__(self, hass: HomeAssistant, entry: DeyeConfigEntry) -> None:
        self.entry = entry
        self.model_profile = DEFAULT_MODEL_PROFILE
        self.address: str = entry.data[CONF_ADDRESS]
        self.device_name: str = entry.data.get(CONF_DEVICE_NAME, DEFAULT_LOGGER_NAME)
        self.connection_mode: str = entry.options.get(
            CONF_CONNECTION_MODE, MODE_ON_DEMAND
        )
        self.poll_interval = max(
            MIN_POLL_INTERVAL,
            int(entry.options.get(CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL)),
        )
        self.cloud_break = int(entry.options.get(CONF_CLOUD_BREAK, DEFAULT_CLOUD_BREAK))

        # Last RSSI seen in an advertisement. A connected peripheral stops
        # advertising, so this is kept for always_connected mode.
        self._last_rssi: int | None = None
        self._last_rssi_time: datetime | None = None

        self.client: BleakClient | None = None
        self.write_char: Any | None = None
        self.notify_char: Any | None = None
        # Write-characteristic UUID of the channel in use. It is locked (and
        # saved) once a read succeeds; until then a cycle without any answer
        # switches to the next available channel.
        self._channel_uuid: str | None = None
        self._channel_locked = False
        self._available_channels: list[str] = []
        self._phase_warned = False
        self._block_failures: dict[int, int] = {}
        self._block_retry_at: dict[int, float] = {}
        self._notification_queue: asyncio.Queue[bytes] = asyncio.Queue()
        self._lock = asyncio.Lock()
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}"
        )
        self._persisted: dict[str, Any] = {}
        self._polling_enabled = True
        self._connection_enabled = True
        self._manual_refresh = False
        self._closing = False
        self._connected = False
        self._offline = False
        self._failed_cycles = 0
        self._release_until: float | None = None
        self._cancel_restore: CALLBACK_TYPE | None = None
        self._last_success: datetime | None = None
        self._successful_blocks = 0
        self._block_last_ok: dict[int, float] = {}
        self._failed_blocks: dict[str, str] = {}
        self._last_block_status: dict[str, str] = {}
        self._last_error: str | None = None
        self._connection_attempts = 0
        self._link_failures = 0
        self._link_retry_at = 0.0
        self._registered_serial: str | None = None
        self._registered_model: str | None = None

        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN}_{self.address}",
            update_interval=timedelta(seconds=self.poll_interval),
        )

    @property
    def polling_enabled(self) -> bool:
        """Return whether scheduled polling is enabled."""
        return self._polling_enabled

    @property
    def connection_enabled(self) -> bool:
        """Return whether this integration may use BLE at all."""
        return self._connection_enabled

    @property
    def connected(self) -> bool:
        """Return whether a BLE connection is currently active."""
        return bool(self.client and self.client.is_connected and self._connected)

    @property
    def inverter_online(self) -> bool:
        """Return False once the inverter has stopped answering."""
        return not self._offline

    async def async_load_state(self) -> None:
        """Restore switch states and last known values after a restart."""
        stored = await self._store.async_load() or {}
        self._connection_enabled = bool(stored.get("connection_enabled", True))
        # Polling can never be ON while the master switch is OFF.
        self._polling_enabled = (
            bool(stored.get("polling_enabled", True)) and self._connection_enabled
        )
        saved_channel = stored.get("channel")
        if saved_channel in {write for write, _ in CHANNEL_CANDIDATES}:
            self._channel_uuid = saved_channel
            self._channel_locked = True
        restored = stored.get("data")
        if isinstance(restored, dict):
            self._persisted = {k: v for k, v in restored.items() if k in PERSISTED_KEYS}
            state = self._persisted.get("inverter_state")
            if state in LEGACY_STATE_SLUGS:
                self._persisted["inverter_state"] = LEGACY_STATE_SLUGS[state]
            self.data = dict(self._persisted)

    def _state_to_save(self) -> dict[str, Any]:
        return {
            "connection_enabled": self._connection_enabled,
            "polling_enabled": self._polling_enabled,
            "channel": self._channel_uuid if self._channel_locked else None,
            "data": self._persisted,
        }

    def _save_state(self) -> None:
        self._store.async_delay_save(self._state_to_save, 1.0)

    def _remember(self, data: dict[str, Any]) -> None:
        """Persist the slow-changing values, only when they changed."""
        subset = {key: data[key] for key in PERSISTED_KEYS if key in data}
        if subset != self._persisted:
            self._persisted = subset
            self._store.async_delay_save(self._state_to_save, 30.0)

    async def async_initial_refresh(self) -> None:
        """First poll, run in the background so setup never blocks on BLE."""
        await self.async_refresh()
        # Right after a reload (for example a connection-mode change) the stick
        # may still be releasing the old link, so the first connect can fail.
        # That first failed cycle would mark the inverter offline and slow
        # polling to IDLE_POLL_INTERVAL, so retry a few times before settling.
        for _ in range(INITIAL_RETRIES):
            if (
                self._last_success is not None
                or self._closing
                or not self._connection_enabled
                or not self._polling_enabled
            ):
                break
            await asyncio.sleep(INITIAL_RETRY_DELAY)
            if self._closing:
                return
            await self.async_refresh()
        if self._should_idle_connect():
            await self._async_connect_idle()

    async def async_set_polling_enabled(self, enabled: bool) -> None:
        """Enable or disable scheduled polling; Poll Now keeps working."""
        if enabled and not self._connection_enabled:
            raise ServiceValidationError(
                "Turn BLE Connection on before enabling Automatic Polling"
            )
        self._polling_enabled = enabled
        self._save_state()
        self.async_update_listeners()
        if enabled:
            await self.async_request_refresh()

    async def async_set_connection_enabled(self, enabled: bool) -> None:
        """Master switch. OFF disconnects and also turns polling OFF."""
        self._connection_enabled = enabled
        if not enabled:
            self._polling_enabled = False
        self._save_state()
        self.async_update_listeners()
        if not enabled:
            await self._async_disconnect()
        elif self._should_idle_connect():
            await self._async_connect_idle()

    async def async_poll_now(self) -> None:
        """Run one poll immediately (all blocks), if BLE Connection is ON."""
        if not self._connection_enabled:
            raise ServiceValidationError(
                "BLE Connection is turned off; turn it on to poll"
            )
        remaining = self._release_remaining()
        if remaining > 0:
            raise ServiceValidationError(
                f"Cloud upload break in progress; try again in {remaining:.0f} seconds"
            )
        self._manual_refresh = True
        try:
            # async_refresh bypasses the request debouncer, so the flag is still
            # set while the update runs.
            await self.async_refresh()
        finally:
            self._manual_refresh = False

    def _should_idle_connect(self) -> bool:
        """Always Connected + polling OFF: still hold the link open."""
        return (
            self.connection_mode == MODE_ALWAYS_CONNECTED
            and self._connection_enabled
            and not self._polling_enabled
        )

    async def _async_connect_idle(self) -> None:
        async with self._lock:
            if not self._connection_enabled or self._closing or self.connected:
                return
            try:
                await self._async_connect()
            except (UpdateFailed, HomeAssistantError, BleakError, OSError) as err:
                _LOGGER.warning(
                    "Could not open Deye BLE connection: %s", self._clean(err)
                )

    def async_setup_link_watchdog(self) -> None:
        """Always Connected: reopen the link whenever it is down.

        Without this the link is only opened by a poll, so a failed first
        connect (for example right after switching mode, while the stick is
        still releasing the old link) or a dropped link stays down until the
        next successful poll, a restart or Poll Now.
        """
        if self.connection_mode != MODE_ALWAYS_CONNECTED:
            return
        self.entry.async_on_unload(
            async_track_time_interval(
                self.hass,
                self._async_link_watchdog,
                timedelta(seconds=LINK_WATCHDOG_INTERVAL),
            )
        )

    async def _async_link_watchdog(self, _now: datetime | None = None) -> None:
        if (
            self._closing
            or not self._connection_enabled
            or self.connection_mode != MODE_ALWAYS_CONNECTED
            or self.connected
            or self._lock.locked()  # a poll or connect is already running
            or self._release_remaining() > 0  # cloud upload break
        ):
            return
        now = time.monotonic()
        if now < self._link_retry_at:
            return
        async with self._lock:
            if (
                self._closing
                or not self._connection_enabled
                or self.connected
                or self._release_remaining() > 0
            ):
                return
            try:
                await self._async_connect()
            except (UpdateFailed, HomeAssistantError, BleakError, OSError) as err:
                self._link_failures += 1
                delay = min(
                    LINK_WATCHDOG_INTERVAL * 2**self._link_failures,
                    LINK_WATCHDOG_MAX_BACKOFF,
                )
                self._link_retry_at = time.monotonic() + delay
                _LOGGER.debug(
                    "Deye BLE reconnect failed (%s); retrying in %s s",
                    self._clean(err),
                    delay,
                )
                return
        self._link_failures = 0
        self._link_retry_at = 0.0
        _LOGGER.debug("Deye BLE link restored")
        if self._polling_enabled and (self._offline or self._last_success is None):
            await self.async_request_refresh()

    async def async_shutdown(self) -> None:
        """Stop timers and release the BLE connection when the entry unloads."""
        self._closing = True
        if self._cancel_restore is not None:
            self._cancel_restore()
            self._cancel_restore = None
        await super().async_shutdown()
        await self._async_disconnect()

    def _clean(self, err: object) -> str:
        """Return an error text without the device address (for logs and diagnostics)."""
        text = str(err)
        for form in (
            self.address,
            self.address.lower(),
            self.address.replace(":", "_"),
        ):
            text = text.replace(form, "<address>")
        return text

    def _notification_handler(self, _sender: Any, data: bytearray) -> None:
        """Queue a GATT notification."""
        self._notification_queue.put_nowait(bytes(data))

    def _disconnected_callback(self, _client: BleakClient) -> None:
        """Handle a connection lost outside our control."""
        if self.client is None:
            return  # deliberate disconnect, already handled
        self._connected = False
        self.async_update_listeners()
        _LOGGER.warning("Connection to the Deye logger was lost")

    def _release_remaining(self) -> float:
        """Return the seconds left in a cloud upload break (0 when none)."""
        if self._release_until is None:
            return 0.0
        remaining = self._release_until - time.monotonic()
        if remaining <= 0:
            self._release_until = None
            return 0.0
        return remaining

    def async_setup_cloud_break_timer(self) -> None:
        """Always Connected: periodically free the stick for its cloud upload."""
        if self.connection_mode != MODE_ALWAYS_CONNECTED or self.cloud_break <= 0:
            return
        self.entry.async_on_unload(
            async_track_time_interval(
                self.hass,
                self._async_cloud_break,
                timedelta(minutes=self.cloud_break),
            )
        )

    async def _async_cloud_break(self, _now: datetime | None = None) -> None:
        """Drop the link for CLOUD_BREAK_SECONDS so the stick can upload."""
        if (
            self._closing
            or not self._connection_enabled
            or self.connection_mode != MODE_ALWAYS_CONNECTED
        ):
            return
        async with self._lock:  # never cut a poll in half
            if not self.connected:
                return
            _LOGGER.debug("Releasing BLE for %s s for cloud upload", CLOUD_BREAK_SECONDS)
            self._release_until = time.monotonic() + CLOUD_BREAK_SECONDS
            await self._async_disconnect()
        if self._should_idle_connect():
            # With polling ON the next poll after the break reconnects; with
            # polling OFF nothing would, so restore the link here.
            self._cancel_restore = async_call_later(
                self.hass, CLOUD_BREAK_SECONDS, self._async_restore_link
            )

    async def _async_restore_link(self, _now: datetime) -> None:
        self._cancel_restore = None
        self._release_until = None
        await self._async_connect_idle()

    async def _async_connect(self) -> None:
        """Connect and subscribe to the Deye notification characteristic."""
        if not self._connection_enabled:
            raise UpdateFailed("BLE Connection is disabled")
        if self._release_remaining() > 0:
            raise UpdateFailed("Cloud upload break in progress")
        if self.connected:
            return

        await self._async_disconnect()

        ble_device = bluetooth.async_ble_device_from_address(
            self.hass, self.address, connectable=True
        )
        if ble_device is None:
            raise UpdateFailed("Bluetooth device is not currently reachable")

        # Cache RSSI from the last advertisement before the link goes up.
        self._get_rssi()

        def _latest_device() -> Any:
            # Lets a retry switch to another adapter or Bluetooth proxy that now
            # has the better signal.
            return (
                bluetooth.async_ble_device_from_address(
                    self.hass, self.address, connectable=True
                )
                or ble_device
            )

        try:
            self.client = await establish_connection(
                BleakClient,
                ble_device,
                self.device_name,
                disconnected_callback=self._disconnected_callback,
                max_attempts=3,
                timeout=20,
                ble_device_callback=_latest_device,
            )
            channels = find_service_channels(self.client.services, SERVICE_CHANNELS)
            if not channels:
                raise HomeAssistantError(
                    "No Deye GATT service with a usable write/notify "
                    "characteristic pair was found"
                )
            self._available_channels = [w.uuid.lower() for w, _ in channels]
            # Use the remembered channel if present, else the first (app) one.
            self.write_char, self.notify_char = next(
                (pair for pair in channels if pair[0].uuid.lower() == self._channel_uuid),
                channels[0],
            )
            self._channel_uuid = self.write_char.uuid.lower()

            self._notification_queue = asyncio.Queue()
            await self.client.start_notify(
                self.notify_char, self._notification_handler
            )
            if self._closing:
                raise UpdateFailed("Integration is shutting down")
            self._connected = True
            self.async_update_listeners()
            _LOGGER.debug("Connected to the Deye logger")

        except Exception:
            await self._async_disconnect()
            raise

    async def _async_disconnect(self) -> None:
        """Stop notifications and disconnect safely."""
        client = self.client
        notify_char = self.notify_char
        self.client = None
        self.write_char = None
        self.notify_char = None
        self._connected = False
        self.async_update_listeners()

        if client is None:
            return
        try:
            if client.is_connected:
                try:
                    if notify_char is not None:
                        await client.stop_notify(notify_char)
                except Exception:  # noqa: BLE001
                    _LOGGER.debug("Unable to stop Deye notifications", exc_info=True)
                await client.disconnect()
        except Exception:  # noqa: BLE001
            _LOGGER.debug("Error disconnecting from Deye BLE", exc_info=True)

    def _drain_queue(self) -> None:
        while not self._notification_queue.empty():
            self._notification_queue.get_nowait()

    async def _async_settle(self) -> None:
        """Let a late reply to a timed-out request arrive, then discard it.

        Replies carry no register address and several blocks share a register
        count, so a late reply must never be mistaken for the next answer.
        """
        await asyncio.sleep(STALE_REPLY_SETTLE)
        self._drain_queue()

    async def _async_rotate_channel(self) -> None:
        """Switch to the next channel after a cycle without any answer."""
        if self._channel_locked or len(self._available_channels) < 2:
            return
        channels = self._available_channels
        index = channels.index(self._channel_uuid) if self._channel_uuid in channels else -1
        self._channel_uuid = channels[(index + 1) % len(channels)]
        _LOGGER.debug("No reply on the current channel; trying %s next", self._channel_uuid)
        await self._async_disconnect()  # reconnect so the new channel is used

    async def _async_read_block(
        self, block: int, start: int, count: int
    ) -> tuple[int, ...]:
        """Send one read command and wait for its matching reply."""
        if (
            not self.client
            or not self.client.is_connected
            or self.write_char is None
        ):
            raise UpdateFailed("Deye BLE is not connected")

        # Discard notifications left over from a previous request.
        self._drain_queue()

        command = build_at_command(start, count)
        _LOGGER.debug(
            "Deye BLE TX block=%s command=%s",
            block,
            command.decode("ascii", errors="replace").strip(),
        )
        properties = set(self.write_char.properties)
        # Only use acknowledged writes if the characteristic offers them.
        await self.client.write_gatt_char(
            self.write_char, command, response="write" in properties
        )

        deadline = time.monotonic() + RESPONSE_TIMEOUT
        last_error: Exception | None = None
        buffer = b""
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                await self._async_settle()
                raise DeyeTimeoutError(
                    f"Timed out waiting for Deye response to block {block}"
                ) from last_error
            try:
                payload = await asyncio.wait_for(
                    self._notification_queue.get(), timeout=remaining
                )
            except TimeoutError as err:
                await self._async_settle()
                raise DeyeTimeoutError(
                    f"Timed out waiting for Deye response to block {block}"
                ) from err

            _LOGGER.debug("Deye BLE RX block=%s payload=%s", block, payload.hex(" "))
            # A reply can arrive split over several notifications on a small MTU.
            if payload.startswith((b"+ok=", b"+err")):
                buffer = payload
            else:
                buffer += payload
            if not reply_ready(buffer, count):
                continue
            try:
                return parse_notification(buffer, count)
            except DeyeRejectedError as err:
                raise UpdateFailed(f"Block {block} rejected: {err}") from err
            except DeyeProtocolError as err:
                last_error = err
                buffer = b""
                _LOGGER.debug("Ignoring Deye notification for block %s: %s", block, err)

    def _block_due(self, block: int, now: float, data: dict[str, Any]) -> bool:
        """Decide whether a block is read this cycle.

        Meter blocks are skipped while the meter-detect register reports no
        meter (code 0); if detection has not succeeded yet they are read anyway.
        The temperature block waits for 0x0012 and is skipped unless its low
        byte matches this profile (single phase).
        A block that keeps failing while others succeed is backed off (see
        BLOCK_BACKOFF_*); Poll Now ignores that.
        Slow blocks run on the first poll and then every SLOW_BLOCK_INTERVAL.
        """
        profile = self.model_profile
        if block in profile.meter_blocks and data.get("meter_code") == 0:
            return False
        if block == profile.temperature_block:
            # 0x0012 low byte (read in block 8) selects the temperature register.
            return data.get("phase_code") == profile.temperature_phase_code
        if not self._manual_refresh and now < self._block_retry_at.get(block, 0.0):
            return False  # backing off after repeated failures
        if self._manual_refresh or block not in self.model_profile.slow_blocks:
            return True
        last = self._block_last_ok.get(block)
        return last is None or now - last >= SLOW_BLOCK_INTERVAL

    async def _async_update_data(self) -> dict[str, Any]:
        """Read all supported registers."""
        cached = dict(self.data or {})
        if not self._connection_enabled:
            return cached
        if not self._polling_enabled and not self._manual_refresh:
            return cached
        if self._release_remaining() > 0:
            return cached  # cloud upload break; the next scheduled poll resumes

        async with self._lock:
            if not self._connection_enabled or self._closing:
                return cached
            data = dict(cached)
            success_count = 0
            previously_failed = self._failed_blocks
            self._failed_blocks = {}
            self._last_block_status = {}
            try:
                await self._async_connect()
                self._connection_attempts += 1

                for block, start, count in self.model_profile.read_blocks:
                    if not self._connection_enabled or self._closing:
                        break
                    if not self._block_due(block, time.monotonic(), data):
                        if block in self.model_profile.meter_blocks:
                            status = "skipped (no meter)"
                        elif block == self.model_profile.temperature_block:
                            status = "skipped (phase code)"
                        elif self._block_retry_at.get(block, 0.0) > time.monotonic():
                            status = "backoff"
                        else:
                            status = "cached"
                        self._last_block_status[str(block)] = status
                        continue
                    try:
                        registers = await self._async_read_block(block, start, count)
                    except (UpdateFailed, HomeAssistantError, OSError) as err:
                        self._record_block_failure(block, err, previously_failed)
                        if success_count:
                            self._note_block_failure(block)
                        if success_count == 0:
                            if isinstance(err, DeyeTimeoutError):
                                await self._async_rotate_channel()
                            break  # nothing answers; do not wait for every block
                        await asyncio.sleep(REQUEST_GAP)
                        continue
                    except BleakError as err:
                        # Link dropped mid-cycle: keep what was read, stop here.
                        self._record_block_failure(block, err, previously_failed)
                        break

                    data.update(decode_block(block, registers))
                    if block == 8:
                        profile = self.model_profile
                        # Describes the validated profile, not a register value.
                        data["model_profile"] = (
                            f"{profile.model} "
                            f"({profile.mppt_count} MPPT / {profile.phases} phase)"
                        )
                        if data.get("phase_code") != profile.temperature_phase_code:
                            data.pop("dc_temperature", None)
                            if not self._phase_warned:
                                self._phase_warned = True
                                _LOGGER.warning(
                                    "Register 0x0012 low byte is %s, not %s "
                                    "(single phase); radiator temperature is not "
                                    "read for this profile",
                                    data.get("phase_code"),
                                    profile.temperature_phase_code,
                                )
                    success_count += 1
                    if not self._channel_locked:
                        self._channel_locked = True
                        self._save_state()
                    self._block_last_ok[block] = time.monotonic()
                    self._block_failures.pop(block, None)
                    self._block_retry_at.pop(block, None)
                    self._last_block_status[str(block)] = "success"
                    self._last_success = dt_util.utcnow()
                    data["last_successful_update"] = self._last_success
                    if block == 7:
                        self._sync_device_serial(data.get("serial_number"))
                    elif block == 8:
                        self._sync_device_model(data)
                    elif block == 9 and data.get("meter_code") == 0:
                        # No meter: drop old values instead of showing stale ones.
                        for key in METER_KEYS:
                            data.pop(key, None)
                    await asyncio.sleep(REQUEST_GAP)

            except UpdateFailed as err:
                self._last_error = self._clean(err)
                _LOGGER.debug("Deye poll failed: %s", self._last_error)
            except (HomeAssistantError, BleakError, OSError) as err:
                self._last_error = self._clean(err)
                _LOGGER.debug("Unable to read Deye inverter: %s", self._last_error)
            finally:
                if self.connection_mode != MODE_ALWAYS_CONNECTED:
                    await self._async_disconnect()

            return self._finish_cycle(data, success_count)

    def _finish_cycle(self, data: dict[str, Any], success_count: int) -> dict[str, Any]:
        """Update the online/offline state after a poll cycle and return the data."""
        if not self._connection_enabled or self._closing:
            return dict(self.data or {})

        if success_count:
            self._failed_cycles = 0
            if self._offline:
                self._offline = False
                _LOGGER.info("Deye inverter is responding again")
            if data.get("inverter_state") == "offline":
                data.pop("inverter_state")
            self._successful_blocks = success_count
            if not self._failed_blocks:
                self._last_error = None
            self._remember(data)
        else:
            self._failed_cycles += 1
            self._last_error = self._last_error or "No valid reply from the inverter"
            threshold = 1 if self._last_success is None else OFFLINE_AFTER_FAILED_CYCLES
            if not self._offline and self._failed_cycles >= threshold:
                self._offline = True
                _LOGGER.warning(
                    "Deye inverter is not responding (asleep or out of range); "
                    "last known energy values are kept and polling slows to every "
                    "%s s until it answers again",
                    max(self.poll_interval, IDLE_POLL_INTERVAL),
                )

        if self._offline:
            for key in ZERO_WHEN_OFFLINE:
                data[key] = 0
            data["inverter_state"] = "offline"

        data["rssi"] = self._get_rssi()
        self._update_poll_interval(data)
        return data

    def _update_poll_interval(self, data: dict[str, Any]) -> None:
        """Poll slowly while the inverter is offline, in standby or turned off."""
        idle = self._offline or data.get("inverter_state") in IDLE_STATES
        target = max(self.poll_interval, IDLE_POLL_INTERVAL) if idle else self.poll_interval
        if self.update_interval != timedelta(seconds=target):
            self.update_interval = timedelta(seconds=target)

    def _note_block_failure(self, block: int) -> None:
        """Back off a block that fails although the link works."""
        failures = self._block_failures.get(block, 0) + 1
        self._block_failures[block] = failures
        delay = backoff_delay(
            failures, BLOCK_BACKOFF_AFTER, BLOCK_BACKOFF_BASE, BLOCK_BACKOFF_MAX
        )
        if delay:
            self._block_retry_at[block] = time.monotonic() + delay
            _LOGGER.debug(
                "Deye block %s failed %s times in a row; retrying in %s s",
                block,
                failures,
                int(delay),
            )

    def _record_block_failure(
        self, block: int, err: Exception, previously_failed: dict[str, str]
    ) -> None:
        text = self._clean(err)
        self._failed_blocks[str(block)] = text
        self._last_block_status[str(block)] = "failed"
        self._last_error = text
        # Warn once per block; repeats stay at debug level.
        level = (
            logging.DEBUG
            if str(block) in previously_failed or self._offline
            else logging.WARNING
        )
        _LOGGER.log(level, "Deye block %s read failed: %s", block, text)

    def _get_rssi(self) -> int | None:
        """Return RSSI from the latest advertisement, else the last known value.

        A connected BLE peripheral stops advertising, so Home Assistant has no
        fresh advertisement in always_connected mode; keep the last seen value.
        """
        service_info = bluetooth.async_last_service_info(
            self.hass, self.address, connectable=True
        )
        if service_info is not None and service_info.rssi is not None:
            self._remember_rssi(service_info.rssi)
        return self._last_rssi

    def _remember_rssi(self, rssi: int) -> None:
        self._last_rssi = rssi
        self._last_rssi_time = dt_util.utcnow()

    @callback
    def _async_advertisement_seen(
        self,
        service_info: bluetooth.BluetoothServiceInfoBleak,
        _change: bluetooth.BluetoothChange,
    ) -> None:
        """Keep the newest advertised RSSI so it survives a long connection."""
        if service_info.rssi is not None:
            self._remember_rssi(service_info.rssi)

    @callback
    def async_setup_rssi_tracking(self) -> CALLBACK_TYPE:
        """Track advertisements for this inverter; returns the unsubscribe."""
        return bluetooth.async_register_callback(
            self.hass,
            self._async_advertisement_seen,
            bluetooth.BluetoothCallbackMatcher(
                address=self.address, connectable=True
            ),
            bluetooth.BluetoothScanningMode.ACTIVE,
        )

    def diagnostics_data(self) -> dict[str, Any]:
        """Return connection and polling status for the diagnostics download."""
        return {
            "connected": self.connected,
            "last_rssi_time": (
                self._last_rssi_time.isoformat() if self._last_rssi_time else None
            ),
            "connection_enabled": self._connection_enabled,
            "polling_enabled": self._polling_enabled,
            "inverter_online": self.inverter_online,
            "connection_mode": self.connection_mode,
            "poll_interval_seconds": self.poll_interval,
            "current_interval_seconds": (
                self.update_interval.total_seconds() if self.update_interval else None
            ),
            "cloud_break_minutes": self.cloud_break,
            "channel_write_uuid": self._channel_uuid,
            "channel_locked": self._channel_locked,
            "available_channels": list(self._available_channels),
            "connection_attempts": self._connection_attempts,
            "successful_blocks_last_cycle": self._successful_blocks,
            "failed_cycles_in_a_row": self._failed_cycles,
            "last_successful_update": self._last_success,
            "last_block_status": dict(self._last_block_status),
            "failed_blocks": dict(self._failed_blocks),
            "block_failures": {str(k): v for k, v in self._block_failures.items()},
            "last_error": self._last_error,
        }

    def async_sync_device_info(self) -> None:
        """Put the inverter serial and detected model on the device.

        Both are read after the entities exist, so they cannot be part of the
        static DeviceInfo. Called after each read and once from setup.
        """
        self._sync_device_serial((self.data or {}).get("serial_number"))
        self._sync_device_model(self.data or {})

    def _own_device(self) -> dr.DeviceEntry | None:
        registry = dr.async_get(self.hass)
        # Look only at devices belonging to this config entry: identifiers are
        # no longer unique across entries (async_get_device is deprecated).
        identifier = (DOMAIN, self.address)
        return next(
            (
                dev
                for dev in dr.async_entries_for_config_entry(
                    registry, self.entry.entry_id
                )
                if identifier in dev.identifiers
            ),
            None,
        )

    def _sync_device_serial(self, serial: str | None) -> None:
        if not serial or serial == self._registered_serial:
            return
        device = self._own_device()
        if device is None:
            return
        if device.serial_number != serial:
            dr.async_get(self.hass).async_update_device(device.id, serial_number=serial)
        self._registered_serial = serial

    def _sync_device_model(self, data: dict[str, Any]) -> None:
        """Show 5K/6K on the device once rated power and phase are known."""
        if data.get("rated_power") is None:
            return
        model = detect_model(
            self.model_profile, data.get("rated_power"), data.get("phase_code")
        )
        if model == self._registered_model:
            return
        device = self._own_device()
        if device is None:
            return
        if device.model != model:
            dr.async_get(self.hass).async_update_device(device.id, model=model)
        self._registered_model = model
