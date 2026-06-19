# Ecosense / FTLab RadonEye RD200 — Device Profile

Reverse-engineered for the [`untether`](https://github.com/dallanwagz/untether) method.

| | |
|---|---|
| **Vendor** | Ecosense (formerly FTLab) |
| **Device** | RadonEye RD200 (family) |
| **App** | `kr.ftlab.radon_eye_v2`, base APK **v1.6.1 / versionCode 16** (APKPure) |
| **Transport** | **BLE GATT** (confirmed statically — Nordic `no.nordicsemi.android.ble` lib, `BluetoothGatt`, `writeCharacteristic`) |
| **Status** | Protocol **graded against two independently-merged decoders**; **NOT yet verified on physical hardware** (no RD200 available). See *Phase-4 work queue*. |

## Transport & generations

Two hardware generations, distinguished **at scan time** by the advertisement:

| Generation | Advert tell | GATT service | Radon encoding | Control write type |
|---|---|---|---|---|
| **legacy** (pre-2020) | BLE name `FR:R2*` | `00001523-1212-efde-1523-785feabcd123` | LE **float**, pCi/L | write-**with**-response |
| **new** (2020+) | name `FR:*` (not `R2`), advertises `0000abf0-…` | `00001523-0000-1000-8000-00805f9b34fb` | LE **uint16**, Bq/m³ | write-**no**-response |

*Static evidence:* `SCAN/DiscoveredBluetoothDevice.java` sets `deviceType=1` when the advertised
service UUIDs contain `0000abf0-…`, else `0`. `BLE/RD200Manager.java` then selects the matching
service/char set and requires WRITE (`& 8`) for legacy vs WRITE_NO_RESPONSE (`& 4`) for new.

### GATT characteristics (per generation)

| Role | legacy UUID | new UUID |
|---|---|---|
| **Control** (write) | `00001524-1212-efde-1523-785feabcd123` | `00001524-0000-1000-8000-00805f9b34fb` |
| **Meas** (notify, status) | `00001525-1212-efde-1523-785feabcd123` | `00001525-0000-1000-8000-00805f9b34fb` |
| **Log** (notify, history) | `00001526-1212-efde-1523-785feabcd123` | `00001526-0000-1000-8000-00805f9b34fb` |

## Wire framing

Both directions: **`[cmd, len, *payload]`**, where `len` = number of payload bytes.
**No checksum, no SOI/EOI.** A bare query is just the single command byte (`len`/payload omitted on
the write). Notifications always carry the `[cmd, len]` header, so payload byte *n* is at frame
offset *n+2*. (`RD200Manager.send()` builds the write; `ActivityDetail.recDataParse()` splits the
header off the notify: `cmd=frame[0]`, `len=frame[1]`, payload=`frame[2:]`.)

`pCi/L = Bq/m³ × 0.027` (1 pCi/L ≡ 37 Bq/m³).

## Command catalog (the family **superset** — from `Command.java`)

> The catalog spans the whole RD200 family. Your model implements a subset. The HA integration uses
> only the read commands below; setters/DFU are listed for completeness and are **not** exercised
> (DFU/factory writes are destructive — never blind-fire).

| Cmd | Hex | Name | Used by HA | Notes |
|---:|---|---|---|---|
| 16 | 0x10 | BASIC_INFO_QUERY | – | |
| **64** | **0x40** | **BLEV2_QUERY_ALL** | ✅ (new) | 68-byte rich frame (peak, fw strings, pulses…) |
| 65 | 0x41 | BLEV2_LOG_SEND | – | history streaming |
| **80** | **0x50** | **MEAS_QUERY** | ✅ | current/day/month radon |
| **81** | **0x51** | **(B)LE_STATUS_QUERY** | ✅ | uptime + device/vib status (+ peak on legacy) |
| 161 | 0xA1 | RD200_Date_Time_Set | – | setter |
| 162 | 0xA2 | RD200_UNIT_Set | – | pCi/Bq display unit |
| 163/164 | 0xA3/0xA4 | SN_Set / SN_QUERY | – | |
| 165/166 | 0xA5/0xA6 | SN_TYPE_SET / SN_TYPE_QUERY (== VIB_LEVEL) | – | opcode reused |
| 167/168 | 0xA7/0xA8 | MODEL_NAME_SET / _RETURN | – | |
| 169 | 0xA9 | BLE_BUZZER_SET | – | setter |
| 170 | 0xAA | BLE_WARNING_SET | – | alarm threshold |
| 172/173/174 | 0xAC/0xAD/0xAE | CONFIG_QUERY / OLED_QUERY / OLED_SET | – | |
| 175 | 0xAF | BLE_VERSION_QUERY | – | |
| 176/177 | 0xB0/0xB1 | MOD_CONFIG_SET / _QUERY | – | |
| 178/179/180 | 0xB2/0xB3/0xB4 | MOD_PROTECTION_RESET/_RETURN/_QUERY | – | |
| 188/189 | 0xBC/0xBD | DISPLAY_CAL_FACTOR_SET / _QUERY | – | |
| 192/193 | 0xC0/0xC1 | PRODUCT_PROCESS_MODE_SET / _QUERY | – | |
| 224 | 0xE0 | EEPROM_LONG_DATA_CLEAR | – | ⚠ clears history |
| 232/233 | 0xE8/0xE9 | EEPROM_LOG_INFO_QUERY / _DATA_SEND | – | history |
| 69–73 | 0x45–0x49 | DFU_* | – | ⚠ firmware update — never test-fire |

## Status byte maps (validated offsets)

Offsets are **absolute frame offsets** (header included). All multi-byte values **little-endian**.

### `0x50` MEAS_QUERY — **new** gen (frame length 12)
| Offset | Type | Field |
|---|---|---|
| `[2:4]` | u16 | radon **now** (Bq/m³) |
| `[4:6]` | u16 | radon **1-day** avg (Bq/m³) |
| `[6:8]` | u16 | radon **1-month** avg (Bq/m³) |
| `[8:10]` | u16 | counts current |
| `[10:12]` | u16 | counts previous |

### `0x50` MEAS_QUERY — **legacy** gen (frame length ≥14)
| Offset | Type | Field |
|---|---|---|
| `[2:6]` | f32 | radon **now** (pCi/L) |
| `[6:10]` | f32 | radon **1-day** avg (pCi/L) |
| `[10:14]` | f32 | radon **1-month** avg (pCi/L) |

### `0x51` STATUS_QUERY (length 16)
| Offset | Type | Field |
|---|---|---|
| `[2]` | u8 | device status |
| `[3]` | u8 | vib status |
| `[4:8]` | u32 | uptime / proc-time (minutes) |
| `[8:12]` | u32 | DC value (raw) |
| `[12:16]` | f32 | peak (pCi/L) — **legacy only**; on new gen use `0x40` |

### `0x40` BLEV2_QUERY_ALL — **new** gen (frame length 68)
| Offset | Type | Field | Confidence |
|---|---|---|---|
| `[16:21]` | ascii | hw version | confirmed (field libs) |
| `[22:30]` | ascii | sw version | confirmed (field libs) |
| `[51:53]` | u16 | peak (Bq/m³) | confirmed (field libs) |
| variable | u16×… | day/hour/month/pulse counts, alarm cfg, factors | **app-derived, offsets variable** — see below |

The app (`ActivityDetail.recDataParse` case 64) parses the `0x40` frame with **variable offsets**:
it first reads length-prefixed SN/model/fw strings, then a run of `u16`s (unit, alarm status/value,
read/day/month values, pulse counts), `u32`s (proc-time, DC), peak `u16`, status bytes, and two
trailing `f32` calibration factors. These extra fields are real but their **exact offsets depend on
the SN/model string lengths** and are not pinned without a hardware capture.

## Golden frames

Synthetic goldens (every offset exercised) live in [`tests/test_protocol.py`]. Examples:

```
new 0x50 :  50 0A  94 00  78 00  5F 00  05 00  04 00     → now=148 Bq (4.0 pCi), day=120, month=95
legacy 0x50: 50 0C  00 00 80 40  00 00 60 40  00 00 00 40 → now=4.0, day=3.5, month=2.0 pCi
new 0x51 :  51 0E  01 00  DC 05 00 00  …                 → uptime=1500 min, status=1
new 0x40 :  …(68B)… hw@[16:21] sw@[22:30] peak_u16@[51:53]
```

> ⚠ **These are constructed, not captured.** Replace with real captures during Phase 4; the asserts
> should continue to hold byte-for-byte if the decode is correct.

## Honest gaps / protocol limits

- **No hardware verification.** Transport (BLE) and every offset above are agreed by the app +
  `jdeath/rd200v2` + `EtoTen/radonreader`, but no frame has been read off a physical RD200 in this
  build. The integration ships functional but **unconfirmed** — run the Phase-4 queue below.
- **`0x40` rich fields beyond peak/versions** have variable offsets; only the 3 fixed fields the
  field libs confirm are decoded. Day/month/pulse on new gen come from `0x50`, which is enough.
- **Setters/alarms/history (`0xAx`–`0xEx`)** are catalogued but unimplemented in HA by choice.
- **Single BLE central:** the RD200 accepts one connection — keep the vendor app disconnected while
  HA polls.

## Phase-4 work queue (run on a physical RD200 to upgrade from *graded* → *verified*)

1. Scan: confirm the BLE local name (`FR:…`) and whether `0000abf0` is advertised → picks generation.
2. Connect via the Pi (BlueZ) or an ESPHome proxy — **not** a Mac adapter (CCCD/notify trap).
3. Enable notify on `…1525`, write `0x50`, capture the raw frame. Confirm length (12 vs ≥14) and
   that `radon_pci` matches the **device's own OLED reading** (operator cross-check).
4. Repeat for `0x51` (uptime vs on-device runtime) and, on new gen, `0x40` (peak + fw strings).
5. Drop the captured frames into `tests/test_protocol.py` verbatim as real goldens.
6. Contribute the verified profile back to `untether` (`examples/devices/ecosense-radoneye-rd200.md`).

## Answer-key sources (graded against)

- `jdeath/rd200v2` — HA custom integration (`rd200_ble/rd200_ble/parser.py`): `0x50` uint16 Bq @
  `[2:4]`, legacy float @ `[2:6]`, `0x40` peak @ `[51:53]`, names `FR:RU*`/`FR:RE*`/…
- `EtoTen/radonreader` — `0x50` → `<H` Bq @ `[2:4]`, `BQ→pCi = /37`; legacy `<f` @ `[2:6]`.
