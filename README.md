# RadonEye BLE for Home Assistant

Local (no-cloud, no-app) Home Assistant integration for the **Ecosense / FTLab RadonEye RD200**
radon detector, talking to it directly over Bluetooth LE. Built with the
[`untether`](https://github.com/dallanwagz/untether) method.

> **Status: graded, not yet hardware-verified.** The protocol was reverse-engineered from the
> RadonEye v2 Android app and cross-checked against two independently-merged community decoders
> (`jdeath/rd200v2`, `EtoTen/radonreader`) — every byte offset agrees. It has **not** yet been run
> against a physical RD200 in this build. See [`DEVICE_PROFILE.md`](DEVICE_PROFILE.md) → *Phase-4
> work queue* before relying on it for actual radon safety decisions.

## What you get

A device with these sensors, refreshed every 10 minutes over a single BLE poll:

- **Radon** (current), **Radon 1-day average**, **Radon 1-month average**
- **Radon peak** (new-generation devices)
- **Measurement uptime** (disabled by default)

Radon is reported in the device's native **Bq/m³** with HA's `radon` device class, so Home
Assistant converts to **pCi/L** automatically for users who prefer it — no hard-coded unit, no
`/37` fudge factor.

Works with both RD200 generations (legacy `FR:R2*` float-pCi devices and the 2020+ uint16-Bq
devices) — the generation is auto-detected from the BLE advertisement.

## Requirements

- Home Assistant 2024.12+ with a working **Bluetooth** setup: a local adapter, or (recommended near
  the device) an **ESPHome/Shelly Bluetooth proxy**. The RD200 accepts **one** connection at a time
  — keep the official RadonEye app disconnected while HA polls.

## Install (HACS)

1. HACS → ⋮ → **Custom repositories** → add `https://github.com/dallanwagz/untether`, category
   *Integration*.
2. Install **RadonEye**, restart HA.
3. The RD200 should be **auto-discovered** (Settings → Devices & Services). If not, *Add Integration
   → RadonEye* and pick it from the list.

## How it works

- [`custom_components/radoneye/protocol.py`](custom_components/radoneye/protocol.py) — **pure**,
  HA-independent frame builder/parser. Unit-tested in
  [`tests/test_protocol.py`](tests/test_protocol.py) against golden frames.
- `coordinator.py` — a `DataUpdateCoordinator` that connects via `bleak-retry-connector`, writes
  `0x50`/`0x51`/`0x40`, reads the notify frames, and pushes a decoded reading.
- `config_flow.py` — Bluetooth auto-discovery + manual pick; unique-id = BLE MAC.

Full protocol spec, command catalog, and status byte maps: [`DEVICE_PROFILE.md`](DEVICE_PROFILE.md).

## Removal

Settings → Devices & Services → RadonEye → ⋮ → **Delete**.

## Path to Home Assistant Core

This is built to Core standard. The HACS → Core delta is mechanical:

- delete `hacs.json` and the `"version"` field from `manifest.json`;
- move `custom_components/radoneye/` → `homeassistant/components/radoneye/`,
  `tests/` → `tests/components/radoneye/` (switch the protocol test import to
  `from homeassistant.components.radoneye import protocol`);
- confirm `codeowners`, `quality_scale` (≥ Bronze, see `quality_scale.yaml`), and config-flow tests;
- open the companion **docs** (`home-assistant.io`) and **brands** (`home-assistant/brands`) PRs.

## Credits

Protocol graded against [`jdeath/rd200v2`](https://github.com/jdeath/rd200v2) and
[`EtoTen/radonreader`](https://github.com/EtoTen/radonreader). Not affiliated with Ecosense/FTLab.
