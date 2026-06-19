#!/usr/bin/env python3
"""RadonEye RD200 — on-hardware Phase-4 validation.

Run this from any Linux BLE host (a Pi, or a laptop with a working adapter) that
is in range of the RD200. It connects, drives the real commands, captures the
raw notification frames, decodes them with the SAME ``protocol.py`` the Home
Assistant integration uses, and prints both the bytes and the decode so an
operator can cross-check against the device's OLED.

It writes every captured frame to ``captures.json`` so the goldens can be folded
back into ``tests/test_protocol.py`` verbatim.

Usage:
    pip install bleak
    python3 tools/validate_hardware.py --name FR:R20:SN2578
    python3 tools/validate_hardware.py --address C6:71:85:F1:BA:3C

Notes:
* macOS cannot reliably enable BLE notifications (CCCD/0x2902 quirk) — use Linux
  (BlueZ). If the device uses a rotating random address, prefer ``--name``.
* The RD200 accepts ONE BLE connection — disconnect the vendor app / the ESP32
  reader first, or they fight over the slot.
"""

from __future__ import annotations

import argparse
import asyncio
import importlib.util
import json
import pathlib
import sys

# Load the integration's pure protocol module by path (no HA dependency).
_PROTO_PATH = (
    pathlib.Path(__file__).resolve().parent.parent
    / "custom_components"
    / "radoneye"
    / "protocol.py"
)
_spec = importlib.util.spec_from_file_location("radoneye_protocol", _PROTO_PATH)
proto = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = proto
_spec.loader.exec_module(proto)

try:
    from bleak import BleakClient, BleakScanner
except ImportError:
    sys.exit("Please `pip install bleak` first.")

FRAME_TIMEOUT = 12.0
captures: dict[str, str] = {}


async def find_device(name: str | None, address: str | None):
    print("Scanning for RadonEye (10s)…")
    devices = await BleakScanner.discover(timeout=10.0)
    for d in devices:
        if address and d.address.upper() == address.upper():
            return d
        if name and d.name == name:
            return d
        if not name and not address and proto.is_radoneye_name(d.name):
            print(f"  auto-picked {d.name} [{d.address}]")
            return d
        if d.name and proto.is_radoneye_name(d.name):
            print(f"  (seen RadonEye {d.name} [{d.address}] rssi={d.rssi})")
    return None


async def exchange(
    client: BleakClient, notify_uuid: str, write_uuid: str, cmd: int, legacy: bool
) -> bytes:
    """Subscribe, write a command byte, return the first notification frame."""
    loop = asyncio.get_running_loop()
    fut: asyncio.Future[bytes] = loop.create_future()

    def _cb(_char, data: bytearray) -> None:
        if not fut.done():
            fut.set_result(bytes(data))

    await client.start_notify(notify_uuid, _cb)
    try:
        await client.write_gatt_char(
            write_uuid, proto.build_command(cmd), response=legacy
        )
        async with asyncio.timeout(FRAME_TIMEOUT):
            return await fut
    finally:
        await client.stop_notify(notify_uuid)


def show(label: str, frame: bytes, decoded) -> None:
    captures[label] = frame.hex()
    print(f"\n=== {label} ===")
    print(f"  raw ({len(frame)}B): {frame.hex(' ')}")
    for k, v in vars(decoded).items():
        if v is not None:
            print(f"  {k:16} = {v}")
    for prop in ("radon_pci", "radon_day_pci", "radon_month_pci", "radon_peak_pci"):
        val = getattr(decoded, prop, None)
        if val is not None:
            print(f"  {prop:16} = {val} pCi/L")


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", help="BLE local name, e.g. FR:R20:SN2578")
    ap.add_argument("--address", help="BLE MAC")
    args = ap.parse_args()

    dev = await find_device(args.name, args.address)
    if dev is None:
        sys.exit(
            "RadonEye not found. Is the vendor app / ESP32 still holding the slot?"
        )

    legacy = proto.is_legacy(dev.name)
    gen = "LEGACY (float pCi)" if legacy else "NEW (uint16 Bq)"
    print(f"\nConnecting to {dev.name} [{dev.address}] — generation: {gen}")

    notify = proto.UUID_NOTIFY_OLD if legacy else proto.UUID_NOTIFY_NEW
    write = proto.UUID_WRITE_OLD if legacy else proto.UUID_WRITE_NEW

    async with BleakClient(dev) as client:
        # 0x50 — current/day/month radon
        try:
            f = await exchange(client, notify, write, proto.CMD_MEAS_QUERY, legacy)
            show("0x50_meas", f, proto.parse_meas(f, legacy=legacy))
        except Exception as e:  # noqa: BLE001
            print(f"0x50 failed: {e}")

        # 0x51 — uptime / status (+ peak on legacy)
        try:
            f = await exchange(client, notify, write, proto.CMD_STATUS_QUERY, legacy)
            show("0x51_status", f, proto.parse_status(f, legacy=legacy))
        except Exception as e:  # noqa: BLE001
            print(f"0x51 failed: {e}")

        # 0x40 — new-generation rich frame
        if not legacy:
            try:
                f = await exchange(client, notify, write, proto.CMD_QUERY_ALL, legacy)
                show("0x40_query_all", f, proto.parse_query_all(f))
            except Exception as e:  # noqa: BLE001
                print(f"0x40 failed: {e}")

    out = pathlib.Path(__file__).resolve().parent / "captures.json"
    out.write_text(json.dumps(captures, indent=2))
    print(f"\nSaved raw frames to {out}")
    print("\n>>> OPERATOR: read the device OLED now and confirm the radon value")
    print(">>> printed above matches (in pCi/L). Note any mismatch — that's a finding.")


if __name__ == "__main__":
    asyncio.run(main())
