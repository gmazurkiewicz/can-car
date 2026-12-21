# SPDX-License-Identifier: Apache-2.0
"""A simulated car for testing cx5diag without one: python3 -m cx5diag.sim [-i can0]

Answers OBD-II and UDS requests through kernel ISO-TP sockets. Everything
here is invented test data (VIN, codes, addresses of the UDS-only modules)
and says nothing about a real CX-5.
"""

import argparse
import math
import signal
import struct
import threading
import time

from .isotp import IsoTp

VIN = b"SIMULATEDVIN00001"


def _nrc(sid: int, code: int) -> bytes:
    return bytes([0x7F, sid, code])


def _bitmap(base: int, items) -> bytes | None:
    """Support bitmap for PIDs/MIDs base+1..base+0x20, None if the range is unsupported."""
    bits = 0
    for p in list(items) + [q for q in range(0x20, 0x100, 0x20) if any(x > q for x in items)]:
        if base < p <= base + 0x20:
            bits |= 1 << (31 - (p - base - 1))
    if bits == 0 and base != 0:
        return None
    return bits.to_bytes(4, "big")


class SimEcu:
    def __init__(self, name: str, request_id: int, obd: bool):
        self.name = name
        self.request_id = request_id
        self.response_id = request_id + 8
        self.answers_obd = obd
        self.session = 0x01
        self.lock = threading.Lock()

    # ---- OBD-II ----------------------------------------------------------------
    def pids(self) -> dict[int, bytes]:
        return {}

    def obd_dtcs(self, mode: int) -> list[tuple[int, int]]:
        return []

    def freeze_frame(self) -> dict[int, bytes]:
        return {}

    def monitor_tests(self) -> dict[int, list[tuple]]:
        return {}

    def obd(self, req: bytes) -> bytes | None:
        mode = req[0]
        if mode == 0x01 and len(req) >= 2:
            pids = self.pids()
            if req[1] % 0x20 == 0:
                bits = _bitmap(req[1], pids)
                return None if bits is None else bytes([0x41, req[1]]) + bits
            # Up to six PIDs per request; unsupported ones are left out
            out = b"".join(bytes([p]) + pids[p] for p in req[1:7] if p in pids)
            return bytes([0x41]) + out if out else None
        if mode == 0x02 and len(req) >= 3:
            frozen = self.freeze_frame()
            pid = req[1]
            if pid % 0x20 == 0:
                bits = _bitmap(pid, frozen)
                return None if bits is None else bytes([0x42, pid, 0x00]) + bits
            return bytes([0x42, pid, 0x00]) + frozen[pid] if pid in frozen else None
        if mode == 0x06 and len(req) >= 2:
            tests = self.monitor_tests()
            mid = req[1]
            if mid % 0x20 == 0:
                bits = _bitmap(mid, tests)
                return None if bits is None else bytes([0x46, mid]) + bits
            if mid not in tests:
                return None
            return bytes([0x46]) + b"".join(
                struct.pack(">BBBHHH", mid, *t) for t in tests[mid])
        if mode in (0x03, 0x07, 0x0A):
            codes = self.obd_dtcs(mode)
            return bytes([mode + 0x40, len(codes)]) + b"".join(bytes(c) for c in codes)
        if mode == 0x04:
            self.clear()
            return bytes([0x44])
        if mode == 0x09 and len(req) >= 2:
            return self.mode09(req[1])
        return None

    def mode09(self, pid: int) -> bytes | None:
        return None

    def clear(self):
        pass

    # ---- UDS ---------------------------------------------------------------------
    def dids(self) -> dict[int, bytes]:
        return {}

    def uds_dtcs(self) -> list[tuple[int, int, int, int]]:
        return []

    def uds(self, req: bytes) -> bytes | list[bytes]:
        sid = req[0]
        if sid == 0x10 and len(req) >= 2:
            if req[1] not in (0x01, 0x03):
                return _nrc(sid, 0x12)
            self.session = req[1]
            return bytes([0x50, req[1], 0x00, 0x32, 0x01, 0xF4])
        if sid == 0x3E:
            return bytes([0x7E, 0x00])
        if sid == 0x22 and len(req) >= 3:
            did = req[1] << 8 | req[2]
            data = self.dids().get(did)
            return req[:3].replace(b"\x22", b"\x62", 1) + data if data else _nrc(sid, 0x31)
        if sid == 0x19 and len(req) >= 3 and req[1] == 0x02:
            mask = req[2]
            recs = [r for r in self.uds_dtcs() if r[3] & mask]
            return bytes([0x59, 0x02, 0xFF]) + b"".join(bytes(r) for r in recs)
        if sid == 0x14:
            self.clear()
            return bytes([0x54])
        return _nrc(sid, 0x11)

    def handle(self, req: bytes) -> bytes | list[bytes] | None:
        with self.lock:
            if not req:
                return None
            if req[0] <= 0x0A:
                return self.obd(req) if self.answers_obd else None
            return self.uds(req)


class SimPcm(SimEcu):
    def __init__(self):
        super().__init__("sim-pcm", 0x7E0, obd=True)
        self.stored = [(0x03, 0x01), (0x04, 0x20)]  # P0301, P0420
        self.pending = [(0x01, 0x71)]               # P0171
        self.t0 = time.monotonic()

    def pids(self):
        t = time.monotonic() - self.t0
        rpm = int((800 + 50 * (int(t) % 4)) * 4)
        # Rear switching sensor: slow swing around 0.45 V; front wide-band near lambda 1
        rear_v = 0.45 + 0.3 * math.sin(2 * math.pi * 0.5 * t)
        front_l = 1.0 + 0.02 * math.sin(2 * math.pi * 2 * t)
        return {
            0x01: bytes([0x80 | len(self.stored), 0x07, 0x65, 0x04]),
            0x03: bytes([0x02, 0x00]),  # closed loop
            0x04: bytes([0x40]), 0x05: bytes([90 + 40]), 0x06: bytes([130]), 0x07: bytes([138]),
            0x0B: bytes([35]), 0x0C: struct.pack(">H", rpm), 0x0D: bytes([0]),
            0x0F: bytes([25 + 40]), 0x10: struct.pack(">H", 310), 0x11: bytes([0x26]),
            0x13: bytes([0x03]), 0x15: bytes([int(rear_v * 200), 0xFF]),
            0x1F: struct.pack(">H", int(t)), 0x2F: bytes([0x80]), 0x33: bytes([101]),
            0x34: struct.pack(">HH", int(front_l * 32768), int((128 + 0.05) * 256)),
            0x3C: struct.pack(">H", (650 + 40) * 10),
            0x42: struct.pack(">H", 14100), 0x44: struct.pack(">H", 32768),
            0x46: bytes([18 + 40]),
        }

    def freeze_frame(self):
        if not self.stored:
            return {}
        return {0x02: bytes([0x04, 0x20]), 0x03: bytes([0x02, 0x00]), 0x04: bytes([0x80]),
                0x05: bytes([88 + 40]), 0x06: bytes([120]), 0x07: bytes([140]),
                0x0B: bytes([60]), 0x0C: struct.pack(">H", 2400 * 4), 0x0D: bytes([72])}

    def monitor_tests(self):
        # (TID, UASID, value, min, max); the catalyst test fails, matching P0420
        return {
            0x01: [(0x81, 0x0B, 450, 300, 600)],
            0x02: [(0x07, 0x0B, 80, 0, 400), (0x08, 0x0B, 820, 600, 0xFFFF)],
            0x21: [(0x85, 0x24, 80, 0, 64)],
            0x42: [(0x81, 0x14, 9, 2, 30)],
        }

    def obd_dtcs(self, mode):
        return {0x03: self.stored, 0x07: self.pending, 0x0A: []}[mode]

    def mode09(self, pid):
        if pid == 0x02:
            return bytes([0x49, 0x02, 0x01]) + VIN
        if pid == 0x04:
            return bytes([0x49, 0x04, 0x01]) + b"SIMCAL-PCM-0001\x00"
        return None

    def dids(self):
        return {0xF190: VIN, 0xF187: b"SIMPART-PCM", 0xF195: b"SIM 1.0"}

    def uds_dtcs(self):
        return [(c[0], c[1], 0x00, 0x2F) for c in self.stored] + \
               [(c[0], c[1], 0x00, 0x04) for c in self.pending]

    def clear(self):
        self.stored, self.pending = [], []


class SimTcm(SimEcu):
    def __init__(self):
        super().__init__("sim-tcm", 0x7E1, obd=True)

    def pids(self):
        return {0x05: bytes([85 + 40])}

    def dids(self):
        return {0xF187: b"SIMPART-TCM"}


class SimAbs(SimEcu):
    """UDS only; announces 'response pending' before its DTC list."""

    def __init__(self):
        super().__init__("sim-abs", 0x760, obd=False)
        self.dtcs = [(0x40, 0x35, 0x00, 0x09)]  # C0035-00

    def uds_dtcs(self):
        return self.dtcs

    def uds(self, req):
        resp = super().uds(req)
        if req[0] == 0x19:
            return [_nrc(0x19, 0x78), resp]
        return resp

    def clear(self):
        self.dtcs = []


class SimBody(SimEcu):
    """UDS only; reports DTCs only in the extended session."""

    def __init__(self):
        super().__init__("sim-body", 0x726, obd=False)
        self.dtcs = [(0x90, 0x01, 0x13, 0x08)]  # B1001-13
        self.reject_in_extended = False  # tests: NRC 0x22 to 19 02 in the extended session

    def uds_dtcs(self):
        return self.dtcs

    def uds(self, req):
        if req[0] == 0x19 and self.session != 0x03:
            return _nrc(0x19, 0x7F)
        if req[0] == 0x19 and self.reject_in_extended:
            return _nrc(0x19, 0x22)
        return super().uds(req)

    def dids(self):
        return {0xF187: b"SIMPART-BODY", 0xF18C: b"SN000123"}

    def clear(self):
        self.dtcs = []


def _serve(ch: IsoTp, ecu: SimEcu, stop: threading.Event):
    while not stop.is_set():
        try:
            req = ch.recv(0.3)
        except OSError:
            continue
        if not req:
            continue
        resp = ecu.handle(req)
        for r in (resp if isinstance(resp, list) else [resp]):
            if r is not None:
                ch.send_unchecked(r)
                if isinstance(resp, list):
                    time.sleep(0.3)


def run(interface: str, stop: threading.Event) -> dict[str, SimEcu]:
    ecus = [SimPcm(), SimTcm(), SimAbs(), SimBody()]
    for ecu in ecus:
        channels = [IsoTp(interface, ecu.response_id, ecu.request_id)]
        if ecu.answers_obd:
            channels.append(IsoTp(interface, ecu.response_id, 0x7DF))
        for ch in channels:
            t = threading.Thread(target=_serve, args=(ch, ecu, stop), daemon=True)
            t.start()
    return {ecu.name: ecu for ecu in ecus}


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("-i", "--interface", default="can0")
    a = p.parse_args()
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    run(a.interface, stop)
    print(f"simulated ECUs on {a.interface}: sim-pcm 0x7E0, sim-tcm 0x7E1, sim-abs 0x760, "
          f"sim-body 0x726", flush=True)
    try:
        stop.wait()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
