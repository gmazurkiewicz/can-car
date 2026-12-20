#!/usr/bin/env bash
# Build the can-car firmware (app/: CANnectivity with can-car's main and status LED) for NUCLEO-F303RE.
#
# Usage: scripts/build.sh [--clock hsi|mco|xtal] [--mscan 5v|3v3] [--debug] [extra west build args]
#   --clock hsi   internal RC oscillator (default; ST-LINK part snapped off, no crystal)
#   --clock mco   8 MHz from the ST-LINK MCO (board default, ST-LINK attached or wired to PF0)
#   --clock xtal  8 MHz crystal fitted on X3
#   --mscan 5v    MCP2515 module unmodified, all on 5 V: open-drain SPI, 1 kOhm pull-ups (default)
#   --mscan 3v3   MCP2515 module with the split-supply mod: push-pull SPI at 8 MHz, no pull-ups
#   --debug       logs over SEGGER RTT (read with scripts/rtt.sh)
#
# The build directory is build/<clock>[-mscan3v3][-debug] in the west workspace.
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
TOP="$(cd "$REPO/.." && pwd)"
BOARD=nucleo_f303re

CLOCK=hsi
MSCAN=5v
DEBUG=0
while [ $# -gt 0 ]; do
	case "$1" in
	--clock) CLOCK="$2"; shift 2 ;;
	--mscan) MSCAN="$2"; shift 2 ;;
	--debug) DEBUG=1; shift ;;
	*) break ;;
	esac
done

OVERLAYS="$REPO/boards/$BOARD.overlay"
CONFS="$REPO/boards/$BOARD.conf"
case "$CLOCK" in
	mco) ;;
	hsi|xtal) OVERLAYS="$OVERLAYS;$REPO/boards/clock-$CLOCK.overlay" ;;
	*) echo "unknown clock: $CLOCK (hsi|mco|xtal)" >&2; exit 1 ;;
esac

BUILD_DIR="build/$CLOCK"
case "$MSCAN" in
	5v) ;;
	3v3)
		OVERLAYS="$OVERLAYS;$REPO/boards/mscan-3v3.overlay"
		BUILD_DIR="$BUILD_DIR-mscan3v3"
		;;
	*) echo "unknown MS-CAN module: $MSCAN (5v|3v3)" >&2; exit 1 ;;
esac
EXTRA_CMAKE=()
if [ "$DEBUG" = 1 ]; then
	BUILD_DIR="$BUILD_DIR-debug"
	CONFS="$CONFS;$REPO/boards/debug-rtt.conf"
	EXTRA_CMAKE+=(-DFILE_SUFFIX=debug)
fi

[ -f "$TOP/.venv/bin/activate" ] && source "$TOP/.venv/bin/activate"
cd "$TOP"

west build -p auto -b "$BOARD" -d "$BUILD_DIR" "$REPO/app" "$@" -- \
	-DCAN_CAR_VARIANT="$(basename "$BUILD_DIR")" \
	-DEXTRA_DTC_OVERLAY_FILE="$OVERLAYS" \
	-DEXTRA_CONF_FILE="$CONFS" \
	"${EXTRA_CMAKE[@]}"

ln -sfn "$(basename "$BUILD_DIR")" build/latest
echo "Firmware: $TOP/$BUILD_DIR/zephyr/zephyr.bin (build/latest points here)"
