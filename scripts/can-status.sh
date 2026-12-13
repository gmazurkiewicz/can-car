#!/usr/bin/env bash
# Live view of bus state and error counters for both channels.
#   state      ERROR-ACTIVE / ERROR-WARNING / ERROR-PASSIVE / BUS-OFF
#   berr-counter tx/rx: transmit/receive error counters (TEC/REC) from the controller
#   RX/TX errors, dropped, overrun: from the Linux driver statistics
# Usage: scripts/can-status.sh [interfaces...]   (default: can0 can1)
set -euo pipefail

IFACES=("${@:-can0 can1}")
# shellcheck disable=SC2068
exec watch -n 1 "for i in ${IFACES[*]}; do ip -details -statistics link show \$i; echo; done"
