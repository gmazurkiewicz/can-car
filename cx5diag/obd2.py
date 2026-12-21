# SPDX-License-Identifier: Apache-2.0
"""OBD-II (SAE J1979 / ISO 15765-4) requests and decoding on 11-bit CAN."""

import time

from . import dtc, mode06
from .isotp import IsoTp
from .pids import PIDS, Pid

FUNCTIONAL_ID = 0x7DF
ECU_REQUEST_IDS = range(0x7E0, 0x7E8)  # physical request = response - 8
P2_TIMEOUT = 0.1                         # ISO 15765-4: ECUs answer within 50 ms


# Readiness monitors in PID 0x01, byte B (common) and bytes C/D (spark ignition)
_COMMON_MONITORS = ("misfire", "fuel_system", "components")
_SPARK_MONITORS = ("catalyst", "heated_catalyst", "evap_system", "secondary_air",
                   "ac_refrigerant", "oxygen_sensor", "oxygen_sensor_heater", "egr_system")
_DIESEL_MONITORS = ("nmhc_catalyst", "nox_aftertreatment", None, "boost_pressure", None,
                    "exhaust_gas_sensor", "pm_filter", "egr_vvt_system")
MAX_PIDS_PER_REQUEST = 6  # ISO 15765-4


class ObdError(Exception):
    pass


def _bitmap(base: int, data: bytes) -> list[int]:
    bits = int.from_bytes(data[:4], "big")
    return [base + i + 1 for i in range(32) if bits & (1 << (31 - i))]


def decode_monitor_status(d: bytes) -> dict:
    """PID 0x01: MIL, number of confirmed DTCs, readiness monitors."""
    a, b, c, e = d[0], d[1], d[2], d[3]
    diesel = bool(b & 0x08)
    monitors = {}
    for bit, name in enumerate(_COMMON_MONITORS):
        if b & (1 << bit):
            monitors[name] = "incomplete" if b & (1 << (bit + 4)) else "complete"
    for bit, name in enumerate(_DIESEL_MONITORS if diesel else _SPARK_MONITORS):
        if name and c & (1 << bit):
            monitors[name] = "incomplete" if e & (1 << bit) else "complete"
    return {"mil_on": bool(a & 0x80), "dtc_count": a & 0x7F,
            "ignition": "compression" if diesel else "spark", "monitors": monitors}


class Obd:
    """OBD-II requests to the ECU that answers on response ID rxid (default: PCM 0x7E8)."""

    def __init__(self, interface: str, rxid: int = 0x7E8, timeout: float = 1.0):
        self.interface = interface
        self.rxid = rxid
        self.timeout = timeout
        self.multi = True  # cleared when the ECU rejects multi-PID requests
        self.ch: IsoTp | None = None

    def open(self):
        """Keep one ISO-TP channel open across requests (live data, logging)."""
        if self.ch is None:
            self.ch = IsoTp(self.interface, self.rxid - 8, self.rxid)
        return self

    def close(self):
        if self.ch is not None:
            self.ch.close()
            self.ch = None

    def __enter__(self):
        return self.open()

    def __exit__(self, *exc):
        self.close()

    def request(self, data: bytes, confirmed: bool = False) -> bytes:
        if self.ch is not None:
            return self._request(self.ch, data, confirmed)
        with IsoTp(self.interface, self.rxid - 8, self.rxid) as ch:
            return self._request(ch, data, confirmed)

    def _request(self, ch: IsoTp, data: bytes, confirmed: bool) -> bytes:
        ch.send(data, confirmed)
        deadline = time.monotonic() + self.timeout
        while (left := deadline - time.monotonic()) > 0:
            resp = ch.recv(left)
            if resp is None:
                break
            if resp[0] == data[0] + 0x40:
                return resp
            if resp[0] == 0x7F and len(resp) >= 3 and resp[1] == data[0]:
                if resp[2] == 0x78:  # response pending
                    deadline = time.monotonic() + 5.0
                    continue
                raise ObdError(f"ECU 0x{self.rxid:X} rejected mode 0x{data[0]:02X}: "
                               f"NRC 0x{resp[2]:02X}")
        raise ObdError(f"no answer from ECU 0x{self.rxid:X} to mode 0x{data[0]:02X}")

    def supported_pids(self, mode: int = 0x01) -> list[int]:
        """PIDs supported in mode 01 (current data) or 02 (freeze frame 0)."""
        supported: list[int] = []
        base = 0x00
        while base <= 0xE0:
            req = bytes([mode, base]) + (b"\x00" if mode == 0x02 else b"")
            try:
                resp = self.request(req)
            except ObdError:
                if base == 0:
                    raise
                break
            supported += _bitmap(base, resp[len(req):])
            if base + 0x20 not in supported:
                break  # the next range is not supported
            base += 0x20
        return [p for p in supported if p % 0x20 != 0]

    def read_pid(self, pid: Pid) -> dict:
        resp = self.request(bytes([0x01, pid.pid]))
        if len(resp) < 2 + pid.size or resp[1] != pid.pid:
            raise ObdError(f"short or mismatched answer for PID 0x{pid.pid:02X}")
        return pid.decode(resp[2:2 + pid.size])

    def read_pids(self, pids: list[Pid]) -> tuple[dict, list[str]]:
        """Current values of several PIDs, up to six per request where the ECU allows it.

        Returns (values, errors); a PID that fails has its values set to None.
        """
        values: dict = {}
        errors: list[str] = []
        todo = list(pids)
        while todo:
            batch = todo[:MAX_PIDS_PER_REQUEST if self.multi else 1]
            todo = todo[len(batch):]
            if len(batch) > 1:
                try:
                    got, missing = self._read_batch(batch)
                except ObdError:
                    self.multi = False  # some ECUs answer one PID per request only
                else:
                    values.update(got)
                    for p in missing:  # ECUs leave unsupported PIDs out of the answer
                        values.update(dict.fromkeys(p.units(), None))
                        errors.append(f"PID 0x{p.pid:02X} ({p.name}) not supported")
                    continue
            for p in batch:
                try:
                    values.update(self.read_pid(p))
                except ObdError as e:
                    values.update(dict.fromkeys(p.units(), None))
                    errors.append(str(e))
        return values, errors

    def _read_batch(self, batch: list[Pid]) -> tuple[dict, list[Pid]]:
        resp = self.request(bytes([0x01] + [p.pid for p in batch]))
        values, i, want = {}, 1, {p.pid for p in batch}
        while i < len(resp):
            p = PIDS.get(resp[i])
            if p is None or p.pid not in want or i + 1 + p.size > len(resp):
                raise ObdError("cannot parse a multi-PID answer")
            values.update(p.decode(resp[i + 1:i + 1 + p.size]))
            want.discard(p.pid)
            i += 1 + p.size
        if len(want) == len(batch):
            raise ObdError("multi-PID answer without any of the PIDs")
        return values, [p for p in batch if p.pid in want]

    def freeze_frame(self) -> dict:
        """Mode 02, frame 0: the DTC that stored it and the values at that moment."""
        resp = self.request(bytes([0x02, 0x02, 0x00]))
        code = resp[3:5]
        if len(code) < 2 or code == b"\x00\x00":
            return {"dtc": None, "values": {}, "units": {}}
        out = {"dtc": dtc.format_code(code[0], code[1]), "values": {}, "units": {},
               "not_decoded": []}
        for pid in self.supported_pids(0x02):
            p = PIDS.get(pid)
            if pid == 0x02:
                continue
            try:
                r = self.request(bytes([0x02, pid, 0x00]))
            except ObdError:
                continue
            if p is None or len(r) < 3 + p.size:
                out["not_decoded"].append({"pid": f"{pid:02X}", "hex": r[3:].hex(" ").upper()})
                continue
            out["values"].update(p.decode(r[3:3 + p.size]))
            out["units"].update(p.units())
        return out

    def monitor_tests(self) -> list[dict]:
        """Mode 06: on-board monitoring test results with their limits."""
        mids = []
        base = 0x00
        while base <= 0xE0:
            resp = self.request(bytes([0x06, base]))
            mids += _bitmap(base, resp[2:6])
            if base + 0x20 not in mids:
                break
            base += 0x20
        results = []
        for mid in (m for m in mids if m % 0x20 != 0):
            try:
                resp = self.request(bytes([0x06, mid]))
            except ObdError:
                continue
            results += mode06.parse(resp[1:])
        return results

    def monitor_status(self) -> dict:
        resp = self.request(bytes([0x01, 0x01]))
        return decode_monitor_status(resp[2:6])

    def dtcs(self, mode: int) -> list[dict]:
        """mode 0x03 stored, 0x07 pending, 0x0A permanent."""
        return dtc.obd_dtcs(self.request(bytes([mode]))[1:])

    def vin(self) -> str:
        resp = self.request(bytes([0x09, 0x02]))
        return resp[3:].decode("ascii", "replace").strip("\x00 ")

    def calibration_ids(self) -> list[str]:
        resp = self.request(bytes([0x09, 0x04]))
        data = resp[3:]
        return [data[i:i + 16].decode("ascii", "replace").strip("\x00 ")
                for i in range(0, len(data), 16) if data[i:i + 16].strip(b"\x00")]

    def clear_dtcs(self, confirmed: bool) -> None:
        self.request(bytes([0x04]), confirmed=confirmed)


def find_ecus(interface: str, timeout: float = 0.3) -> list[int]:
    """Response IDs of the ECUs that answer a functional 'mode 01 PID 00' request."""
    listeners = [IsoTp(interface, rx - 8, rx) for rx in range(0x7E8, 0x7F0)]
    try:
        with IsoTp(interface, FUNCTIONAL_ID, 0x7E8) as sender:
            sender.send(bytes([0x01, 0x00]))
            found = []
            deadline = time.monotonic() + timeout
            for ch in listeners:
                resp = ch.recv(max(0.0, deadline - time.monotonic()))
                if resp and resp[0] == 0x41:
                    found.append(ch.rxid)
            return found
    finally:
        for ch in listeners:
            ch.close()
