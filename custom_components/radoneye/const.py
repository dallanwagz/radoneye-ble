"""Constants for the RadonEye BLE integration."""

from __future__ import annotations

DOMAIN = "radoneye"

# How often to connect+poll the device (seconds). RadonEye updates its computed
# value roughly every 10 minutes; polling more often than this wastes the single
# BLE slot without new data.
DEFAULT_SCAN_INTERVAL = 600

# Seconds without a successful frame before the coordinator reports unavailable.
STALE_AFTER = 1800
