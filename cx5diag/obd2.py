# SPDX-License-Identifier: Apache-2.0
"""OBD-II (SAE J1979 / ISO 15765-4) requests and decoding on 11-bit CAN."""

import time
from dataclasses import dataclass
from typing import Callable

from . import dtc
from .isotp import IsoTp

FUNCTIONAL_ID = 0x7DF
ECU_REQUEST_IDS = range(0x7E0, 0x7E8)  # physical request = response - 8
P2_TIMEOUT = 0.1                         # ISO 15765-4: ECUs answer within 50 ms


@dataclass(frozen=True)
class Pid:
    pid: int
    name: str
    unit: str
    size: int
    decode: Callable[[bytes], float | int]


def _u16(d: bytes) -> int:
    return (d[0] << 8) | d[1]


PIDS = {p.pid: p for p in (
    Pid(0x04, "engine_load", "%", 1, lambda d: round(d[0] * 100 / 255, 1)),
    Pid(0x05, "coolant_temp", "°C", 1, lambda d: d[0] - 40),
    Pid(0x06, "short_fuel_trim_b1", "%", 1, lambda d: round((d[0] - 128) * 100 / 128, 1)),
    Pid(0x07, "long_fuel_trim_b1", "%", 1, lambda d: round((d[0] - 128) * 100 / 128, 1)),
    Pid(0x0B, "intake_pressure", "kPa", 1, lambda d: d[0]),
    Pid(0x0C, "rpm", "rpm", 2, lambda d: _u16(d) / 4),
    Pid(0x0D, "speed", "km/h", 1, lambda d: d[0]),
    Pid(0x0E, "timing_advance", "°", 1, lambda d: d[0] / 2 - 64),
    Pid(0x0F, "intake_temp", "°C", 1, lambda d: d[0] - 40),
    Pid(0x10, "maf", "g/s", 2, lambda d: _u16(d) / 100),
    Pid(0x11, "throttle", "%", 1, lambda d: round(d[0] * 100 / 255, 1)),
    Pid(0x1F, "run_time", "s", 2, _u16),
    Pid(0x21, "distance_with_mil", "km", 2, _u16),
    Pid(0x2F, "fuel_level", "%", 1, lambda d: round(d[0] * 100 / 255, 1)),
    Pid(0x31, "distance_since_clear", "km", 2, _u16),
    Pid(0x33, "baro_pressure", "kPa", 1, lambda d: d[0]),
    Pid(0x42, "module_voltage", "V", 2, lambda d: _u16(d) / 1000),
    Pid(0x46, "ambient_temp", "°C", 1, lambda d: d[0] - 40),
    Pid(0x5C, "oil_temp", "°C", 1, lambda d: d[0] - 40),
    Pid(0x5E, "fuel_rate", "L/h", 2, lambda d: _u16(d) / 20),
)}
PID_BY_NAME = {p.name: p for p in PIDS.values()}

# Readiness monitors in PID 0x01, byte B (common) and bytes C/D (spark ignition)
_COMMON_MONITORS = ("misfire", "fuel_system", "components")
_SPARK_MONITORS = ("catalyst", "heated_catalyst", "evap_system", "secondary_air",
                   "ac_refrigerant", "oxygen_sensor", "oxygen_sensor_heater", "egr_system")
_DIESEL_MONITORS = ("nmhc_catalyst", "nox_aftertreatment", None, "boost_pressure", None,
                    "exhaust_gas_sensor", "pm_filter", "egr_vvt_system")


class ObdError(Exception):
    pass


def resolve_pid(name_or_pid: str | int) -> Pid:
    if isinstance(name_or_pid, int):
        pid = name_or_pid
    elif name_or_pid in PID_BY_NAME:
        return PID_BY_NAME[name_or_pid]
    else:
        pid = int(name_or_pid, 16)
    if pid not in PIDS:
        raise ObdError(f"PID 0x{pid:02X} has no decoder (known: {', '.join(PID_BY_NAME)})")
    return PIDS[pid]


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

    def request(self, data: bytes, confirmed: bool = False) -> bytes:
        with IsoTp(self.interface, self.rxid - 8, self.rxid) as ch:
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

    def supported_pids(self) -> list[int]:
        supported = []
        base = 0x00
        while base <= 0xE0:
            resp = self.request(bytes([0x01, base]))
            bits = int.from_bytes(resp[2:6], "big")
            supported += [base + i + 1 for i in range(32) if bits & (1 << (31 - i))]
            if not supported or supported[-1] != base + 0x20:
                break  # the next range is not supported
            base += 0x20
        return [p for p in supported if p % 0x20 != 0]

    def read_pid(self, pid: Pid) -> dict:
        resp = self.request(bytes([0x01, pid.pid]))
        if len(resp) < 2 + pid.size or resp[1] != pid.pid:
            raise ObdError(f"short or mismatched answer for PID 0x{pid.pid:02X}")
        return {"pid": f"{pid.pid:02X}", "name": pid.name,
                "value": pid.decode(resp[2:2 + pid.size]), "unit": pid.unit}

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
