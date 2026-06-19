# Hardware validation runbook (for the coworker's agent)

**You have a physical Ecosense RadonEye RD200. This integration's protocol was reverse-engineered
and graded against the vendor app + two shipped community decoders, and the *legacy* path is already
confirmed against real captured frames — but it should be re-verified on YOUR unit.** Your job: run
the checks below and report results. You do **not** need to write protocol code — just capture,
compare, and report.

## What's already known

- Transport: **BLE GATT**. Framing `[cmd, len, payload]`, no checksum. Full spec in
  [`DEVICE_PROFILE.md`](DEVICE_PROFILE.md).
- The reference unit (`FR:R20:SN2578`, MAC `C6:71:85:F1:BA:3C`) is the **legacy generation**
  (name `FR:R2*`, service `…1523-1212-efde`, radon = LE float in pCi/L). Its real `0x50`/`0x51`
  frames already pass in [`tests/test_protocol.py`](tests/test_protocol.py)
  (`test_real_legacy_*`).
- The **new generation** (2020+, name not `FR:R2*`, advertises `0000abf0`, radon = uint16 Bq) is
  graded but **not** hardware-confirmed. If you have a new-gen unit, prioritise it.

## ⚠ Unit-conversion gotcha to settle on hardware

The ESPHome config in use applies `filters: lambda return x / 37`. But the **legacy `0x50` float is
already pCi/L** (the reference unit reads 3.56 pCi natively). Applying `/37` to an already-pCi value
would be wrong; it's only correct if the upstream component emitted Bq/m³. **Read the device OLED and
confirm which value is right.** This integration outputs pCi/L natively with no `/37` — your capture
should match the OLED directly.

## Path A — protocol capture (do this first; decisive, low-friction)

This validates the byte maps directly, without standing up Home Assistant.

1. On a **Linux** BLE host in range (a Pi or laptop — *not* macOS; it can't enable notify reliably).
   Disconnect the vendor app and the ESP32 reader first (RD200 = single connection).
2. ```bash
   pip install bleak
   python3 tools/validate_hardware.py --name FR:R20:SN2578     # or --address <MAC>
   ```
3. The script connects, writes `0x50`/`0x51` (and `0x40` on new-gen), prints each raw frame + the
   decoded values, and saves `tools/captures.json`.
4. **Operator step:** read the device OLED and confirm the printed `radon … pCi/L` matches.
5. **Report back:** paste the console output + `captures.json`. Flag any mismatch between the
   decoded value and the OLED — that's a real finding, not noise.

Expected (legacy unit, values will differ by your actual radon level):
```
0x50_meas    radon_pci ≈ your current OLED reading (pCi/L)
0x51_status  uptime_minutes ≈ device runtime;  radon_peak_pci ≈ OLED peak
```

If you have a **new-generation** unit: the script auto-detects it (12-byte `0x50`, 68-byte `0x40`),
and `0x40` should yield `hw_version`/`sw_version` strings + a peak. Confirm those look sane.

## Path B — full Home Assistant integration (end-to-end)

Validates the actual shipped integration through HA's Bluetooth stack.

1. Flash the ESP32 as a generic **ESPHome Bluetooth proxy** (`bluetooth_proxy:` +
   `esp32_ble_tracker:`), *not* the custom `radon_eye_rd200` component — so HA can make active
   connections through it. (Keep a copy of the current radon config; you're temporarily repurposing
   the ESP32 as a proxy.)
2. Install this integration in HA via HACS (custom repo) — or drop `custom_components/radoneye/`
   into `config/custom_components/` — and restart.
3. HA should **auto-discover** the RD200 (it matches `FR:*` local names). Add it.
4. Confirm the **Radon / Radon 1-day / Radon 1-month** (and **peak** on new-gen) sensors populate
   and match the OLED. Check the **diagnostics** download (`legacy_generation`, raw `reading`).
5. **Report back:** sensor values vs OLED, the diagnostics JSON, and any connection-stability notes
   (does it reconnect cleanly each 10-min poll? any slot contention with other BLE?).

## What to report

- Console output of Path A + `captures.json` (the raw frames are the gold).
- OLED readings at capture time (current radon, peak, runtime) for cross-check.
- The `/37` resolution: is the native pCi value correct, or does anything output Bq?
- Generation of each unit tested (legacy vs new) and whether `0x40` works on new-gen.
- Any frame whose decode disagrees with the OLED — with the raw hex.

We'll fold confirmed frames into the golden tests and flip the integration's status from *graded* to
*hardware-verified*.
