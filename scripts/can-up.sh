#!/usr/bin/env bash
# Bring up both channels for a Mazda (HS-CAN 500k on can0, MS-CAN 125k on can1).
# Starts in listen-only mode (the adapter never ACKs or transmits) - safe for first tests.
#
# Usage: sudo scripts/can-up.sh [--tx] [hs_if] [ms_if]
#   --tx   normal mode (needed for diagnostic requests / UDS)
set -euo pipefail

LISTEN="listen-only on"
if [ "${1:-}" = "--tx" ]; then LISTEN="listen-only off"; shift; fi

HS="${1:-can0}"
MS="${2:-can1}"
HS_BITRATE="${HS_BITRATE:-500000}"
MS_BITRATE="${MS_BITRATE:-125000}"

up() {
	ip link set "$1" down 2>/dev/null || true
	# shellcheck disable=SC2086
	ip link set "$1" type can bitrate "$2" $LISTEN restart-ms 100
	ip link set "$1" txqueuelen 1000
	ip link set "$1" up
	echo "$1 up @ $2 bit/s ($LISTEN)"
}

up "$HS" "$HS_BITRATE"
up "$MS" "$MS_BITRATE"
