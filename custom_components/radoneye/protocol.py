"""Pure protocol logic for Ecosense / FTLab RadonEye RD200 BLE radon detectors.

This module has **no Home Assistant and no Bluetooth dependencies** — it is the
durable, unit-testable artifact. It turns RadonEye GATT notification frames into a
normalised :class:`RadonReading`, and builds the (trivial) command frames.

Reverse-engineered from the RadonEye v2 Android app ``kr.ftlab.radon_eye_v2``
(base APK v1.6.1, versionCode 16) and graded against two independently-merged,
field-proven decoders: ``jdeath/rd200v2`` (the popular HA custom integration) and
``EtoTen/radonreader``. Every fixed byte offset below is agreed on by all three
sources.

Wire format
-----------
Both the command we write and the notification we receive use::

    [cmd, len, *payload]          # len = number of payload bytes; NO checksum

There are two hardware generations, distinguished at scan time:

* **legacy**  — advertises BLE name ``FR:R2*`` and GATT service
  ``00001523-1212-efde-1523-785feabcd123``. ``0x50`` returns radon as
  little-endian IEEE-754 *floats in pCi/L*.
* **new** (2020+) — every other ``FR:*`` name, GATT service
  ``00001523-0000-1000-8000-00805f9b34fb`` (also advertises ``0000abf0``).
  ``0x50`` returns radon as little-endian *uint16 in Bq/m³*; ``0x40`` returns a
  68-byte "query-all" frame with peak + firmware strings.

The app drives the new generation via ``0x40`` (rich frame); the field-proven
libraries drive it via ``0x50`` (compact frame). Both are correct on the same
firmware — this module supports both.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass

# --- GATT (new / 2020+ generation) ------------------------------------------
UUID_SERVICE_NEW = "00001523-0000-1000-8000-00805f9b34fb"
UUID_WRITE_NEW = "00001524-0000-1000-8000-00805f9b34fb"  # write-no-response
UUID_NOTIFY_NEW = "00001525-0000-1000-8000-00805f9b34fb"
UUID_ADVERT_FILTER = "0000abf0-0000-1000-8000-00805f9b34fb"  # advertised by new gen

# --- GATT (legacy / pre-2020 generation) ------------------------------------
UUID_SERVICE_OLD = "00001523-1212-efde-1523-785feabcd123"
UUID_WRITE_OLD = "00001524-1212-efde-1523-785feabcd123"  # write-with-response
UUID_NOTIFY_OLD = "00001525-1212-efde-1523-785feabcd123"

# --- Commands (single byte; payload commands are [cmd, len, *payload]) -------
CMD_MEAS_QUERY = 0x50  # current + day + month radon (both generations)
CMD_STATUS_QUERY = 0x51  # uptime / device + vib status (both generations)
CMD_QUERY_ALL = 0x40  # new generation: 68-byte rich frame (peak, fw strings, …)

# 1 pCi/L == 37 Bq/m³  ->  Bq * 0.027 ≈ pCi  (the constant used by the field libs)
BQ_TO_PCI = 0.027

# BLE local-name prefixes the vendor app / shipped integrations match on.
LOCAL_NAME_PREFIXES = (
    "FR:RU",
    "FR:RE",
    "FR:GI",
    "FR:H",
    "FR:R2",
    "FR:RD",
    "FR:GL",
    "FR:GJ",
    "FR:I",
    "FR:J",
    "FR:KA",
)


class RadonEyeError(ValueError):
    """Raised when a frame does not match the expected layout."""


def is_legacy(name: str | None) -> bool:
    """Return True for the pre-2020 float-pCi generation (BLE name ``FR:R2*``)."""
    return bool(name) and name.startswith("FR:R2")


def is_radoneye_name(name: str | None) -> bool:
    """Return True if a BLE local name looks like a RadonEye device."""
    return bool(name) and name.startswith(LOCAL_NAME_PREFIXES)


@dataclass
class RadonReading:
    """A normalised reading. Radon is stored canonically in Bq/m³."""

    radon_bq: float | None = None
    radon_day_bq: float | None = None
    radon_month_bq: float | None = None
    radon_peak_bq: float | None = None
    counts_current: int | None = None
    counts_previous: int | None = None
    uptime_minutes: int | None = None
    device_status: int | None = None
    vib_status: int | None = None
    hw_version: str | None = None
    sw_version: str | None = None

    @staticmethod
    def _pci(bq: float | None) -> float | None:
        return None if bq is None else round(bq * BQ_TO_PCI, 2)

    @property
    def radon_pci(self) -> float | None:
        return self._pci(self.radon_bq)

    @property
    def radon_day_pci(self) -> float | None:
        return self._pci(self.radon_day_bq)

    @property
    def radon_month_pci(self) -> float | None:
        return self._pci(self.radon_month_bq)

    @property
    def radon_peak_pci(self) -> float | None:
        return self._pci(self.radon_peak_bq)

    def merge(self, other: "RadonReading") -> "RadonReading":
        """Overlay non-None fields of *other* onto a copy of self."""
        out = RadonReading(**vars(self))
        for k, v in vars(other).items():
            if v is not None:
                setattr(out, k, v)
        return out


def build_command(cmd: int, payload: bytes = b"") -> bytes:
    """Build a wire frame. No payload -> single byte; else ``[cmd, len, *payload]``."""
    if not payload:
        return bytes([cmd & 0xFF])
    return bytes([cmd & 0xFF, len(payload) & 0xFF]) + payload


def _u16(frame: bytes, off: int) -> int:
    return struct.unpack_from("<H", frame, off)[0]


def _u32(frame: bytes, off: int) -> int:
    return struct.unpack_from("<I", frame, off)[0]


def _f32(frame: bytes, off: int) -> float:
    return struct.unpack_from("<f", frame, off)[0]


def parse_meas(frame: bytes, *, legacy: bool | None = None) -> RadonReading:
    """Parse a ``0x50`` MEAS_QUERY notification.

    Generation is auto-detected from length when *legacy* is None: the new
    generation emits exactly 12 bytes (uint16 Bq), the legacy generation emits a
    longer float-pCi frame.
    """
    if legacy is None:
        legacy = len(frame) != 12
    if legacy:
        if len(frame) < 14:
            raise RadonEyeError(f"legacy 0x50 frame too short: {len(frame)}")
        now = _f32(frame, 2) / BQ_TO_PCI
        day = _f32(frame, 6) / BQ_TO_PCI
        month = _f32(frame, 10) / BQ_TO_PCI
        return RadonReading(radon_bq=now, radon_day_bq=day, radon_month_bq=month)
    if len(frame) != 12:
        raise RadonEyeError(f"new 0x50 frame must be 12 bytes, got {len(frame)}")
    return RadonReading(
        radon_bq=float(_u16(frame, 2)),
        radon_day_bq=float(_u16(frame, 4)),
        radon_month_bq=float(_u16(frame, 6)),
        counts_current=_u16(frame, 8),
        counts_previous=_u16(frame, 10),
    )


def parse_status(frame: bytes, *, legacy: bool | None = None) -> RadonReading:
    """Parse a ``0x51`` STATUS_QUERY notification (uptime, device/vib status)."""
    if legacy is None:
        legacy = len(frame) != 16
    if len(frame) < 8:
        raise RadonEyeError(f"0x51 frame too short: {len(frame)}")
    out = RadonReading(
        device_status=frame[2],
        vib_status=frame[3],
        uptime_minutes=_u32(frame, 4),
    )
    # Legacy firmware additionally carries the peak as a float at [12:16].
    if legacy and len(frame) >= 16:
        out.radon_peak_bq = _f32(frame, 12) / BQ_TO_PCI
    return out


def parse_query_all(frame: bytes) -> RadonReading:
    """Parse the new-generation ``0x40`` 68-byte query-all frame.

    Only the fixed offsets confirmed by the field-proven decoders are read here
    (peak + firmware strings). The frame additionally carries day/hour/pulse
    fields at *variable* offsets (SN/model/fw strings are length-prefixed); those
    are documented in DEVICE_PROFILE.md and left for on-hardware Phase-4 work.
    """
    if len(frame) != 68:
        raise RadonEyeError(f"0x40 frame must be 68 bytes, got {len(frame)}")
    out = RadonReading(radon_peak_bq=float(_u16(frame, 51)))
    out.hw_version = frame[16:21].decode("ascii", "replace").strip("\x00 ")
    out.sw_version = frame[22:30].decode("ascii", "replace").strip("\x00 ")
    return out
