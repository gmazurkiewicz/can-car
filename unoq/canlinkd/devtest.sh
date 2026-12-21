#!/usr/bin/env bash
# Run canlinkd and a test command in a private network namespace, without root.
#
# The namespace gets its own vcan can0, so this works before can-car-vcan.service
# is installed and does not disturb a running canlinkd... except that both would
# open /dev/ttyHS1: stop the service first. vcan must be loaded (DKMS package).
#
# Usage (on the board): ./devtest.sh [canlinkd options] -- 'shell commands'
#   e.g. ./devtest.sh -- './linktest.py --rate 8000'
# Inside, $CANLINK_SOCKET is the control socket, $CANLINKD_PID the daemon's PID,
# and `canlink` is on PATH.
set -euo pipefail
cd "$(dirname "$0")"

daemon_args=()
while [[ $# -gt 0 && $1 != -- ]]; do daemon_args+=("$1"); shift; done
[[ ${1:-} == -- ]] && shift
cmd=${1:-./canlink status}

export CANLINK_SOCKET=/tmp/canlinkd-devtest.sock
exec unshare -rn bash -c '
set -e
ip link add dev can0 type vcan
ip link set dev can0 mtu 16
ip link set dev can0 up
./canlinkd.py --socket "$CANLINK_SOCKET" "${@:2}" > /tmp/canlinkd-devtest.log 2>&1 &
daemon=$!
export CANLINKD_PID=$daemon
trap "kill $daemon 2>/dev/null; echo \"--- canlinkd log\"; cat /tmp/canlinkd-devtest.log" EXIT
for _ in $(seq 50); do [[ -S $CANLINK_SOCKET ]] && break; sleep 0.1; done
sleep 1.5
export PATH="$PWD:$PATH"
bash -c "$1"
' devtest "$cmd" "${daemon_args[@]}"
