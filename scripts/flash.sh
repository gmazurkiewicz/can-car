#!/usr/bin/env bash
# Flash via the NUCLEO's ST-LINK USB mass-storage drive (no extra tools needed).
# Falls back to `west flash` (needs openocd or STM32CubeProgrammer) if the drive is not mounted.
set -euo pipefail

TOP="$(cd "$(dirname "$0")/../.." && pwd)"
BIN="$TOP/build/latest/zephyr/zephyr.bin"
[ -f "$BIN" ] || { echo "No $BIN - run scripts/build.sh first" >&2; exit 1; }

DRIVE="$(ls -d /media/"$USER"/NODE_F303RE /run/media/"$USER"/NODE_F303RE 2>/dev/null | head -1 || true)"
if [ -n "$DRIVE" ]; then
	cp "$BIN" "$DRIVE/" && sync
	echo "Copied to $DRIVE - the ST-LINK LED blinks while programming."
else
	[ -f "$TOP/.venv/bin/activate" ] && source "$TOP/.venv/bin/activate"
	cd "$TOP" && west flash -d build/latest
fi
