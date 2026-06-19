"""Golden-frame tests for the RadonEye protocol module.

Frames are constructed from the validated layout (app static decode +
jdeath/rd200v2 + EtoTen/radonreader). They are *synthetic* goldens: every byte
offset is exercised, but the literal frames have not yet been captured off
physical hardware (Phase-4 work queue, see DEVICE_PROFILE.md). When a real
capture lands, drop it in verbatim and the asserts should still hold.
"""

import importlib.util
import pathlib
import struct
import sys

import pytest

# Load the pure protocol module directly by path so this test runs standalone,
# without importing the package __init__ (which pulls in Home Assistant). In the
# Core test suite this becomes `from homeassistant.components.radoneye import
# protocol as p`.
_SPEC = importlib.util.spec_from_file_location(
    "radoneye_protocol",
    pathlib.Path(__file__).resolve().parent.parent
    / "custom_components"
    / "radoneye"
    / "protocol.py",
)
p = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = p  # dataclasses needs the module registered
_SPEC.loader.exec_module(p)


# --- framing ----------------------------------------------------------------
def test_build_command_single_byte():
    assert p.build_command(0x50) == b"\x50"


def test_build_command_with_payload():
    assert p.build_command(0xA2, b"\x01") == b"\xa2\x01\x01"


def test_generation_detection():
    assert p.is_legacy("FR:R20000000000")
    assert not p.is_legacy("FR:RU22101030159")
    assert p.is_radoneye_name("FR:RU22101030159")
    assert not p.is_radoneye_name("Some Other Device")


# --- new generation: 0x50 (12-byte uint16 Bq) -------------------------------
def _new_meas(now, day, month, c_now, c_prev) -> bytes:
    return bytes([0x50, 0x0A]) + struct.pack("<HHHHH", now, day, month, c_now, c_prev)


def test_parse_meas_new():
    frame = _new_meas(148, 120, 95, 5, 4)  # 148 Bq/m³ now
    r = p.parse_meas(frame)
    assert r.radon_bq == 148.0
    assert r.radon_day_bq == 120.0
    assert r.radon_month_bq == 95.0
    assert r.counts_current == 5
    assert r.counts_previous == 4
    # 148 * 0.027 == 3.996 -> 4.0 pCi/L
    assert r.radon_pci == 4.0


def test_parse_meas_new_wrong_length_raises():
    with pytest.raises(p.RadonEyeError):
        p.parse_meas(bytes([0x50, 0x04, 0, 0, 0, 0]), legacy=False)


# --- legacy generation: 0x50 (float pCi) ------------------------------------
def _old_meas(now_pci, day_pci, month_pci) -> bytes:
    return bytes([0x50, 0x0C]) + struct.pack("<fff", now_pci, day_pci, month_pci)


def test_parse_meas_legacy():
    frame = _old_meas(4.0, 3.5, 2.0)
    r = p.parse_meas(frame)  # length 14 -> auto-detected legacy
    assert r.radon_pci == 4.0
    assert r.radon_day_pci == 3.5
    assert r.radon_month_pci == 2.0
    # canonical Bq round-trips
    assert round(r.radon_bq * p.BQ_TO_PCI, 2) == 4.0


# --- REAL hardware captures (legacy unit FR:R20:SN2578) ---------------------
# Captured off a physical RD200 (legacy gen). These are not synthetic.
REAL_LEGACY_0X50 = bytes.fromhex("50100ad763406666464000000000010015000000")
REAL_LEGACY_0X51 = bytes.fromhex("510e02001d4000000c4a08007159534115000000")


def test_real_legacy_meas_capture():
    r = p.parse_meas(REAL_LEGACY_0X50, legacy=True)
    assert r.radon_pci == 3.56  # realistic indoor radon, matches device
    assert r.radon_day_pci == 3.1
    assert r.radon_month_pci == 0.0  # device still warming up


def test_real_legacy_status_capture():
    s = p.parse_status(REAL_LEGACY_0X51, legacy=True)
    assert s.uptime_minutes == 16413  # ~11.4 days, matches operator note
    assert s.radon_peak_pci == 13.21  # 489 Bq, matches device "Peak 488"


# --- 0x51 status ------------------------------------------------------------
def test_parse_status_new():
    frame = bytes([0x51, 0x0E, 0x01, 0x00]) + struct.pack("<I", 1500) + b"\x00" * 8
    assert len(frame) == 16
    r = p.parse_status(frame)
    assert r.uptime_minutes == 1500
    assert r.device_status == 1
    assert r.vib_status == 0


def test_parse_status_legacy_has_peak():
    # legacy 0x51: device, vib, uptime u32 @4, peak float pCi @12
    frame = (
        bytes([0x51, 0x0E, 0x00, 0x00])
        + struct.pack("<I", 720)
        + struct.pack("<I", 0)  # DC value placeholder [8:12]
        + struct.pack("<f", 6.0)  # peak 6.0 pCi @ [12:16]
    )
    assert len(frame) == 16
    r = p.parse_status(frame, legacy=True)
    assert r.uptime_minutes == 720
    assert r.radon_peak_pci == 6.0


# --- 0x40 query-all (new gen, 68 bytes) -------------------------------------
def test_parse_query_all_peak_and_versions():
    frame = bytearray(68)
    frame[0] = 0x40
    frame[1] = 66
    frame[16:21] = b"V2.06"  # hw_version [16:21]
    frame[22:30] = b"V1.6.1\x00\x00"  # sw_version [22:30]
    struct.pack_into("<H", frame, 51, 222)  # peak 222 Bq/m³
    r = p.parse_query_all(bytes(frame))
    assert r.radon_peak_bq == 222.0
    assert r.hw_version == "V2.06"
    assert r.sw_version == "V1.6.1"


def test_parse_query_all_wrong_length_raises():
    with pytest.raises(p.RadonEyeError):
        p.parse_query_all(bytes(40))


def test_reading_merge():
    a = p.RadonReading(radon_bq=148.0)
    b = p.RadonReading(radon_peak_bq=222.0, uptime_minutes=1500)
    m = a.merge(b)
    assert m.radon_bq == 148.0
    assert m.radon_peak_bq == 222.0
    assert m.uptime_minutes == 1500
