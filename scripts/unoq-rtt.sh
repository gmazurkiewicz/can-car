#!/usr/bin/env bash
# Show firmware logs over SEGGER RTT on the Arduino UNO Q, read through the
# board's own OpenOCD (SWD over GPIO) over SSH. The counterpart of rtt.sh.
# Does not halt or reset the target. Ctrl+C to stop.
#
# Usage: scripts/unoq-rtt.sh            (host: $UNOQ_HOST, default unoq)
set -euo pipefail

host=${UNOQ_HOST:-unoq}
port=${RTT_PORT:-19021}

# -tt so that Ctrl+C reaches the remote shell and its trap stops OpenOCD,
# which would otherwise keep holding the SWD GPIO lines.
exec ssh -tt "$host" "
log=/tmp/can-car-openocd.log
/opt/openocd/bin/openocd -s /opt/openocd -f openocd_gpiod.cfg \
	-c 'reset_config srst_only srst_nogate srst_push_pull' \
	-c 'init' \
	-c 'rtt setup 0x20000000 0x10000 \"SEGGER RTT\"' \
	-c 'rtt start' \
	-c 'rtt server start $port 0' >\$log 2>&1 &
ocd=\$!
trap 'kill \$ocd 2>/dev/null' EXIT INT TERM HUP
sleep 2
kill -0 \$ocd 2>/dev/null || { cat \$log >&2; exit 1; }
nc localhost $port
"
