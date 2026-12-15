#!/usr/bin/env bash
# Flash via the NUCLEO's ST-LINK USB mass-storage drive (no extra tools needed).
# Falls back to `west flash` over SWD with openocd if the drive is not mounted or the copy fails
# (the ST-LINK rejects the write, e.g. "No space left on device", when it cannot reach the target).
set -euo pipefail

TOP="$(cd "$(dirname "$0")/../.." && pwd)"
BIN="$TOP/build/latest/zephyr/zephyr.bin"
[ -f "$BIN" ] || { echo "No $BIN - run scripts/build.sh first" >&2; exit 1; }

DRIVE="$(ls -d /media/"$USER"/NODE_F303RE /run/media/"$USER"/NODE_F303RE 2>/dev/null | head -1 || true)"
if [ -n "$DRIVE" ]; then
	if cp "$BIN" "$DRIVE/" && sync; then
		echo "Copied to $DRIVE - the ST-LINK LED blinks while programming."
		exit 0
	fi
	echo "Copy to $DRIVE failed (check target power and SWD wiring); trying openocd." >&2
fi

[ -f "$TOP/.venv/bin/activate" ] && source "$TOP/.venv/bin/activate"
cd "$TOP" && west flash -d build/latest -r openocd
