#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Link throughput test: the MCU's test generator sends numbered frames (ID 0x5A5)
through the UART link and canlinkd into can0; this counts them and finds gaps.

Needs no CAN bus. Losses are attributed to their stage: the MCU ring (link too
slow), the link (bad packets), canlinkd's write to vcan, or this receiving socket.
"""

import argparse
import importlib.machinery
import importlib.util
import os
import socket
import struct
import sys
import time

# The canlink CLI is a script without .py: load it as a module for request()
_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "canlink")
_loader = importlib.machinery.SourceFileLoader("canlink_cli", _path)
_spec = importlib.util.spec_from_loader("canlink_cli", _loader)
canlink = importlib.util.module_from_spec(_spec)
_loader.exec_module(canlink)

CAN_FRAME = struct.Struct("=IB3x8s")
SO_RXQ_OVFL = getattr(socket, "SO_RXQ_OVFL", 40)
TEST_ID = 0x5A5


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--rate", type=int, default=5000, help="frames per second")
    p.add_argument("--seconds", type=float, default=10)
    p.add_argument("--len", type=int, default=8, help="data bytes per frame (4-8)")
    p.add_argument("--interface", default="can0")
    p.add_argument("--socket", default=canlink.SOCKET)
    a = p.parse_args()
    count = int(a.rate * a.seconds)

    s = socket.socket(socket.AF_CAN, socket.SOCK_RAW, socket.CAN_RAW)
    s.setsockopt(socket.SOL_CAN_RAW, socket.CAN_RAW_FILTER, struct.pack("=II", TEST_ID, 0x7FF))
    s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 8 * 1024 * 1024)
    s.setsockopt(socket.SOL_SOCKET, SO_RXQ_OVFL, 1)
    s.bind((a.interface,))
    s.settimeout(1.0)

    def ctl(req):
        r = canlink.request(a.socket, req)
        if not r.get("ok"):
            sys.exit(f"linktest: {r.get('error')}")
        return r

    ctl({"cmd": "testgen", "rate": 0})
    ctl({"cmd": "reset_stats"})
    time.sleep(0.2)
    print(f"generating {count} frames at {a.rate}/s ({a.len} data bytes) ...")
    ctl({"cmd": "testgen", "rate": a.rate, "count": count, "len": a.len})

    received = 0
    expected = 0
    missing = 0
    reordered = 0
    socket_drops = 0
    first = last = None
    deadline = time.monotonic() + a.seconds + 3
    while received + missing < count and time.monotonic() < deadline:
        try:
            raw, anc, _flags, _addr = s.recvmsg(CAN_FRAME.size, socket.CMSG_SPACE(4))
        except TimeoutError:
            continue
        for level, ctype, cdata in anc:
            if level == socket.SOL_SOCKET and ctype == SO_RXQ_OVFL:
                socket_drops = struct.unpack("=I", cdata[:4])[0]
        now = time.monotonic()
        first = first or now
        last = now
        _id, _dlc, data = CAN_FRAME.unpack(raw)
        seq = struct.unpack_from("<I", data)[0]
        received += 1
        if seq > expected:
            missing += seq - expected
        elif seq < expected:
            reordered += 1
            continue
        expected = seq + 1
    missing += max(0, count - expected) if received else count
    ctl({"cmd": "testgen", "rate": 0})
    time.sleep(1.2)  # let the next periodic STATUS arrive
    st = ctl({"cmd": "status"})
    mcu, dm = st["mcu"], st["daemon"]

    secs = (last - first) if received > 1 else 0
    print(f"received    {received} of {count}"
          + (f" in {secs:.2f} s ({received / secs:.0f} frames/s)" if secs else ""))
    print(f"missing     {missing}   out of order {reordered}")
    print("losses by stage:")
    print(f"  MCU ring (link too slow)   {mcu['rx_dropped']}")
    print(f"  link, bad packets          {dm['link_rx_bad']}")
    print(f"  canlinkd write to vcan     {dm['vcan_drops']}")
    print(f"  this socket (SO_RXQ_OVFL)  {socket_drops}")
    print(f"generator made {mcu['gen_frames']}, link received {dm['link_rx_bytes']} bytes")
    sys.exit(0 if missing == 0 and reordered == 0 else 1)


if __name__ == "__main__":
    main()
