#!/usr/bin/env bash
# Show firmware logs (debug build: scripts/build.sh --debug) over SEGGER RTT via the ST-LINK.
# Needs openocd and nc. Does not halt or reset the target. Ctrl+C to stop.
set -euo pipefail

PORT="${RTT_PORT:-19021}"

openocd -f interface/stlink.cfg -f target/stm32f3x.cfg \
	-c "init" \
	-c "rtt setup 0x20000000 0x10000 \"SEGGER RTT\"" \
	-c "rtt start" \
	-c "rtt server start $PORT 0" >/tmp/can-car-openocd.log 2>&1 &
OCD=$!
trap 'kill $OCD 2>/dev/null' EXIT

sleep 1
kill -0 $OCD 2>/dev/null || { cat /tmp/can-car-openocd.log >&2; exit 1; }
nc localhost "$PORT"
