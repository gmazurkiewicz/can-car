#!/usr/bin/env bash
# Build the CANnectivity firmware for NUCLEO-F303RE with can-car's board overlay.
# Usage: scripts/build.sh [extra west build args]
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
TOP="$(cd "$REPO/.." && pwd)"
BOARD=nucleo_f303re

[ -f "$TOP/.venv/bin/activate" ] && source "$TOP/.venv/bin/activate"
cd "$TOP"

west build -p auto -b "$BOARD" -d build cannectivity/app "$@" -- \
	-DEXTRA_DTC_OVERLAY_FILE="$REPO/boards/$BOARD.overlay" \
	-DEXTRA_CONF_FILE="$REPO/boards/$BOARD.conf"

echo "Firmware: $TOP/build/zephyr/zephyr.bin"
