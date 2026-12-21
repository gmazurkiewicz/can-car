#!/bin/sh
# Run the cx5diag tests. The simulator tests need vcan and can-isotp; they run
# in a private network namespace with its own can0, so no root is needed and
# no real interface is touched.
set -e
cd "$(dirname "$0")/../.."
python3 -m unittest cx5diag.tests.test_offline "$@"
# Opening an ISO-TP socket autoloads can-isotp
if [ -e /sys/module/vcan ] && python3 -c 'import socket
socket.socket(socket.AF_CAN, socket.SOCK_DGRAM, socket.CAN_ISOTP).close()' 2>/dev/null; then
    unshare -rn sh -ec 'ip link add can0 type vcan; ip link set can0 up
        CX5DIAG_INTERFACE=can0 python3 -m unittest cx5diag.tests.test_sim "$@"' sh "$@"
else
    echo "skipping simulator tests: vcan or can-isotp is missing" >&2
fi
