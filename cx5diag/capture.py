# SPDX-License-Identifier: Apache-2.0
"""Record bus traffic to a candump log and summarize it per CAN ID."""

import os
import socket
import struct
import time

CAN_FRAME = struct.Struct("=IB3x8s")
CAN_EFF_FLAG = 0x80000000
CAN_RTR_FLAG = 0x40000000


def capture(interface: str, seconds: float, ids: list[int] | None = None,
            path: str | None = None, top: int = 60) -> dict:
    frames = []
    with socket.socket(socket.AF_CAN, socket.SOCK_RAW, socket.CAN_RAW) as s:
        if ids:
            s.setsockopt(socket.SOL_CAN_RAW, socket.CAN_RAW_FILTER, b"".join(
                struct.pack("=II", i | CAN_EFF_FLAG, 0x1FFFFFFF | CAN_EFF_FLAG) if i > 0x7FF
                else struct.pack("=II", i, 0x7FF | CAN_EFF_FLAG) for i in ids))
        s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 * 1024 * 1024)
        s.bind((interface,))
        end = time.monotonic() + seconds
        while (left := end - time.monotonic()) > 0:
            s.settimeout(left)
            try:
                raw = s.recv(CAN_FRAME.size)
            except TimeoutError:
                break
            can_id, dlc, data = CAN_FRAME.unpack(raw)
            frames.append((time.time(), can_id, data[:dlc]))

    if path:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            for ts, can_id, data in frames:
                if can_id & CAN_EFF_FLAG:
                    ident = f"{can_id & 0x1FFFFFFF:08X}"
                else:
                    ident = f"{can_id & 0x7FF:03X}"
                body = "R" if can_id & CAN_RTR_FLAG else data.hex().upper()
                f.write(f"({ts:.6f}) {interface} {ident}#{body}\n")

    per_id: dict[int, dict] = {}
    for _ts, can_id, data in frames:
        e = per_id.setdefault(can_id, {"count": 0, "first": data, "changed": 0, "last": data,
                                       "dlc": len(data)})
        e["count"] += 1
        for i, (a, b) in enumerate(zip(e["last"], data)):
            if a != b:
                e["changed"] |= 1 << i
        e["last"] = data
    ids_sorted = sorted(per_id.items(), key=lambda kv: -kv[1]["count"])
    return {
        "seconds": seconds, "frames": len(frames), "ids": len(per_id),
        "file": path,
        "by_id": [{
            "id": f"{k & 0x1FFFFFFF:X}" + ("x" if k & CAN_EFF_FLAG else ""),
            "count": v["count"], "rate_hz": round(v["count"] / seconds, 1), "dlc": v["dlc"],
            "last": v["last"].hex(" ").upper(),
            "changing_bytes": [i for i in range(8) if v["changed"] & (1 << i)],
        } for k, v in ids_sorted[:top]],
    }
