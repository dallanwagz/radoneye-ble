"""DataUpdateCoordinator for RadonEye BLE — owns the connection + poll."""

from __future__ import annotations

import asyncio
import logging
from datetime import timedelta

from bleak import BleakClient
from bleak.backends.device import BLEDevice
from bleak_retry_connector import (
    BleakClientWithServiceCache,
    close_stale_connections_by_address,
    establish_connection,
)

from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from . import protocol as proto
from .const import DEFAULT_SCAN_INTERVAL, DOMAIN

_LOGGER = logging.getLogger(__name__)

# Wait this long for each notification frame after writing its command.
_FRAME_TIMEOUT = 10.0

type RadonEyeConfigEntry = ConfigEntry["RadonEyeCoordinator"]


class RadonEyeCoordinator(DataUpdateCoordinator[proto.RadonReading]):
    """Connect to a RadonEye over BLE, poll a reading, push it to entities."""

    def __init__(
        self, hass: HomeAssistant, entry: RadonEyeConfigEntry, address: str, name: str
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN} {address}",
            update_interval=timedelta(seconds=DEFAULT_SCAN_INTERVAL),
            config_entry=entry,
        )
        self.address = address
        self.device_name = name
        # Initial guess from the advertised name; re-resolved from the GATT table
        # after connecting (the name can be stripped by some Bluetooth proxies).
        self._legacy = proto.is_legacy(name)
        self._apply_generation(self._legacy)

    def _apply_generation(self, legacy: bool) -> None:
        self._legacy = legacy
        self._notify_uuid = proto.UUID_NOTIFY_OLD if legacy else proto.UUID_NOTIFY_NEW
        self._write_uuid = proto.UUID_WRITE_OLD if legacy else proto.UUID_WRITE_NEW

    def _resolve_generation(self, client: BleakClient) -> None:
        """Authoritatively pick the generation from the connected GATT table.

        Robust against proxies that drop the advertised name: the device's own
        service UUIDs cannot be stripped. Falls back to the name-based guess if
        neither known service is present (shouldn't happen on a real RD200).
        """
        services = client.services
        if services.get_service(proto.UUID_SERVICE_NEW) is not None:
            self._apply_generation(False)
        elif services.get_service(proto.UUID_SERVICE_OLD) is not None:
            self._apply_generation(True)
        else:
            _LOGGER.debug(
                "%s: neither RadonEye service found; keeping name-based guess "
                "(legacy=%s)",
                self.address,
                self._legacy,
            )

    def _ble_device(self) -> BLEDevice:
        device = bluetooth.async_ble_device_from_address(
            self.hass, self.address, connectable=True
        )
        if device is None:
            raise UpdateFailed(f"RadonEye {self.address} not currently in range")
        return device

    async def _async_update_data(self) -> proto.RadonReading:
        device = self._ble_device()
        # Free any wedged connection slot left by a prior poll / the vendor app
        # before we try to grab the device's single central slot.
        await close_stale_connections_by_address(self.address)
        client = await establish_connection(
            BleakClientWithServiceCache, device, self.address
        )
        try:
            self._resolve_generation(client)
            return await self._poll(client)
        finally:
            await client.disconnect()

    async def _poll(self, client: BleakClient) -> proto.RadonReading:
        reading = proto.RadonReading()

        # 0x50 — current / day / month radon (the core values, both generations).
        # legacy=None lets the parser self-correct by frame length (12 bytes ⇒
        # new uint16, longer ⇒ legacy float) regardless of how we picked UUIDs.
        meas = await self._exchange(client, proto.CMD_MEAS_QUERY)
        reading = reading.merge(proto.parse_meas(meas, legacy=None))

        # 0x51 — uptime + device/vib status.
        try:
            status = await self._exchange(client, proto.CMD_STATUS_QUERY)
            reading = reading.merge(proto.parse_status(status, legacy=self._legacy))
        except (TimeoutError, proto.RadonEyeError) as err:
            _LOGGER.debug("%s: 0x51 status unavailable: %s", self.address, err)

        # 0x40 — new-generation rich frame (peak + firmware versions).
        if not self._legacy:
            try:
                rich = await self._exchange(client, proto.CMD_QUERY_ALL)
                reading = reading.merge(proto.parse_query_all(rich))
            except (TimeoutError, proto.RadonEyeError) as err:
                _LOGGER.debug("%s: 0x40 query-all unavailable: %s", self.address, err)

        if reading.radon_bq is None:
            raise UpdateFailed("no radon value in device response")
        return reading

    async def _exchange(self, client: BleakClient, cmd: int) -> bytes:
        """Subscribe, write a command, return the first notification frame."""
        future: asyncio.Future[bytes] = self.hass.loop.create_future()

        def _on_notify(_char, data: bytearray) -> None:
            if not future.done():
                future.set_result(bytes(data))

        await client.start_notify(self._notify_uuid, _on_notify)
        try:
            await client.write_gatt_char(
                self._write_uuid,
                proto.build_command(cmd),
                response=self._legacy,
            )
            async with asyncio.timeout(_FRAME_TIMEOUT):
                return await future
        finally:
            await client.stop_notify(self._notify_uuid)
