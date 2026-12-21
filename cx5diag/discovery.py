# SPDX-License-Identifier: Apache-2.0
"""Find diagnostic modules: probe each 11-bit request ID and watch for answers.

Each request ID gets a single-frame TesterPresent (3E 00); a module answers
with a positive (7E) or negative (7F 3E) response, usually on request ID + 8.
"""

import socket
import struct
import time

from . import safety

CAN_FRAME = struct.Struct("=IB3x8s")
PROBES = {
    "tester_present": bytes([0x3E, 0x00]),
    "default_session": bytes([0x10, 0x01]),
}


def _is_answer(data: bytes, sid: int) -> bool:
    pci = data[0]
    if pci >> 4 != 0 or not 2 <= (pci & 0x0F) <= 7:
        return False  # not a single frame
    return data[1] == sid + 0x40 or (data[1] == 0x7F and data[2] == sid)


def scan(interface: str, start: int = 0x700, end: int = 0x7F7, probe: str = "tester_present",
         wait: float = 0.05, padding: int = 0x00) -> list[dict]:
    request = PROBES[probe]
    safety.check(request)
    payload = bytes([len(request)]) + request
    payload += bytes([padding]) * (8 - len(payload))

    found = {}
    with socket.socket(socket.AF_CAN, socket.SOCK_RAW, socket.CAN_RAW) as s:
        # Only 11-bit IDs 0x700-0x7FF
        s.setsockopt(socket.SOL_CAN_RAW, socket.CAN_RAW_FILTER,
                     struct.pack("=II", 0x700, 0x700 | 0x80000000 | 0x40000000))
        s.bind((interface,))
        for req in range(start, end + 1):
            if req == 0x7DF or req in {m["response_id"] for m in found.values()}:
                continue  # functional address, or an ID already known as a response
            s.send(CAN_FRAME.pack(req, 8, payload))
            deadline = time.monotonic() + wait
            while (left := deadline - time.monotonic()) > 0:
                s.settimeout(left)
                try:
                    can_id, dlc, data = CAN_FRAME.unpack(s.recv(CAN_FRAME.size))
                except TimeoutError:
                    break
                if can_id == req or dlc < 3 or not _is_answer(data, request[0]):
                    continue
                if can_id in found:
                    continue
                found[can_id] = {
                    "request_id": req, "response_id": can_id,
                    "answer": "positive" if data[1] != 0x7F else f"negative 0x{data[3]:02X}",
                    "offset": can_id - req,
                }
            time.sleep(0.005)
    return sorted(found.values(), key=lambda m: m["request_id"])
