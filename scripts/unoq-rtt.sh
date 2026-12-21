#!/usr/bin/env bash
# Show firmware logs over SEGGER RTT on the Arduino UNO Q, read through the
# board's own OpenOCD (SWD over GPIO) over SSH. The counterpart of rtt.sh.
# Does not halt or reset the target. Ctrl+C to stop.
#
# Usage: scripts/unoq-rtt.sh [zephyr.elf]    (host: $UNOQ_HOST, default unoq)
#
# With the ELF, the RTT control block is looked up at its exact address
# (_SEGGER_RTT). Without it, RAM is searched, which can find a stale control
# block left by a previously flashed firmware (RAM survives a reset).
set -euo pipefail

host=${UNOQ_HOST:-unoq}
port=${RTT_PORT:-19021}

rtt_area="0x20000000 0x10000"
if [[ $# -ge 1 ]]; then
	nm=$(command -v arm-zephyr-eabi-nm || ls ~/zephyr-sdk-*/gnu/arm-zephyr-eabi/bin/arm-zephyr-eabi-nm 2>/dev/null | head -1)
	addr=$("$nm" "$1" | awk '$3 == "_SEGGER_RTT" { print $1 }')
	[[ -n $addr ]] || { echo "no _SEGGER_RTT in $1 (not a debug build?)" >&2; exit 1; }
	rtt_area="0x$addr 0x100"
fi

# -tt so that Ctrl+C reaches the remote shell and its trap stops OpenOCD,
# which would otherwise keep holding the SWD GPIO lines.
exec ssh -tt "$host" "
log=/tmp/can-car-openocd.log
# A previous session that lost its connection may still hold the SWD lines
pkill -f '^/opt/openocd/bin/openocd .*rtt server' && sleep 0.5
/opt/openocd/bin/openocd -s /opt/openocd -f openocd_gpiod.cfg \
	-c 'reset_config srst_only srst_nogate srst_push_pull' \
	-c 'init' \
	-c 'rtt setup $rtt_area \"SEGGER RTT\"' \
	-c 'rtt start' \
	-c 'rtt server start $port 0' >\$log 2>&1 &
ocd=\$!
trap 'kill \$ocd \$nc 2>/dev/null' EXIT INT TERM HUP
sleep 2
kill -0 \$ocd 2>/dev/null || { cat \$log >&2; exit 1; }
# In the background with wait, so that the trap runs as soon as a signal arrives
nc localhost $port &
nc=\$!
wait \$nc
"
