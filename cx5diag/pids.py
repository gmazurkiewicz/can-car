# SPDX-License-Identifier: Apache-2.0
"""OBD-II mode 01/02 PID definitions and decoding (SAE J1979 / ISO 15031-5).

A PID can carry several values (an oxygen sensor: voltage and fuel trim);
each value is named "<pid name>" or "<pid name>.<field>".
Oxygen sensor locations assume the two-bank layout of PID 0x13 (bank 1 =
sensors 1-4, bank 2 = sensors 5-8); the 2.0 SkyActiv-G is an inline four,
so only bank 1 exists: sensor 1 before the catalyst (wide-band A/F sensor,
PID 0x24 or 0x34), sensor 2 after it (switching O2 sensor, PID 0x15).
"""

from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class Field:
    suffix: str  # "" for a single-value PID
    unit: str
    fn: Callable[[bytes], object]


@dataclass(frozen=True)
class Pid:
    pid: int
    name: str
    size: int
    fields: tuple[Field, ...]

    def key(self, f: Field) -> str:
        return f"{self.name}.{f.suffix}" if f.suffix else self.name

    def decode(self, data: bytes) -> dict:
        return {self.key(f): f.fn(data) for f in self.fields}

    def units(self) -> dict:
        return {self.key(f): f.unit for f in self.fields}


def _u16(d: bytes) -> int:
    return (d[0] << 8) | d[1]


def _pct(d: bytes) -> float:
    return round(d[0] * 100 / 255, 1)


def _trim(b: int) -> float:
    return round((b - 128) * 100 / 128, 1)


def _temp(d: bytes) -> int:
    return d[0] - 40


_FUEL_SYSTEM = {0: "not present", 1: "open loop: not warm yet", 2: "closed loop",
                4: "open loop: load or deceleration", 8: "open loop: system fault",
                16: "closed loop: feedback fault"}


def _fuel_system(d: bytes) -> str:
    return _FUEL_SYSTEM.get(d[0], f"0x{d[0]:02X}")


def _o2_present(d: bytes) -> list[str]:
    return [f"b{i // 4 + 1}s{i % 4 + 1}" for i in range(8) if d[0] & (1 << i)]


def _one(pid, name, unit, size, fn):
    return Pid(pid, name, size, (Field("", unit, fn),))


def _bank_sensor(i: int) -> str:
    return f"b{i // 4 + 1}s{i % 4 + 1}"


_LIST = [
    _one(0x03, "fuel_system", "", 2, _fuel_system),
    _one(0x04, "engine_load", "%", 1, _pct),
    _one(0x05, "coolant_temp", "°C", 1, _temp),
    _one(0x06, "short_fuel_trim_b1", "%", 1, lambda d: _trim(d[0])),
    _one(0x07, "long_fuel_trim_b1", "%", 1, lambda d: _trim(d[0])),
    _one(0x08, "short_fuel_trim_b2", "%", 1, lambda d: _trim(d[0])),
    _one(0x09, "long_fuel_trim_b2", "%", 1, lambda d: _trim(d[0])),
    _one(0x0A, "fuel_pressure", "kPa", 1, lambda d: 3 * d[0]),
    _one(0x0B, "intake_pressure", "kPa", 1, lambda d: d[0]),
    _one(0x0C, "rpm", "rpm", 2, lambda d: _u16(d) / 4),
    _one(0x0D, "speed", "km/h", 1, lambda d: d[0]),
    _one(0x0E, "timing_advance", "°", 1, lambda d: d[0] / 2 - 64),
    _one(0x0F, "intake_temp", "°C", 1, _temp),
    _one(0x10, "maf", "g/s", 2, lambda d: _u16(d) / 100),
    _one(0x11, "throttle", "%", 1, _pct),
    _one(0x13, "o2_sensors_present", "", 1, _o2_present),
    _one(0x1F, "run_time", "s", 2, _u16),
    _one(0x21, "distance_with_mil", "km", 2, _u16),
    _one(0x23, "fuel_rail_pressure", "kPa", 2, lambda d: _u16(d) * 10),
    _one(0x2C, "commanded_egr", "%", 1, _pct),
    _one(0x2D, "egr_error", "%", 1, lambda d: _trim(d[0])),
    _one(0x2E, "commanded_evap_purge", "%", 1, _pct),
    _one(0x2F, "fuel_level", "%", 1, _pct),
    _one(0x30, "warmups_since_clear", "", 1, lambda d: d[0]),
    _one(0x31, "distance_since_clear", "km", 2, _u16),
    _one(0x33, "baro_pressure", "kPa", 1, lambda d: d[0]),
    _one(0x42, "module_voltage", "V", 2, lambda d: _u16(d) / 1000),
    _one(0x43, "absolute_load", "%", 2, lambda d: round(_u16(d) * 100 / 255, 1)),
    _one(0x44, "commanded_lambda", "λ", 2, lambda d: round(_u16(d) * 2 / 65536, 4)),
    _one(0x45, "relative_throttle", "%", 1, _pct),
    _one(0x46, "ambient_temp", "°C", 1, _temp),
    _one(0x49, "accelerator_pedal", "%", 1, _pct),
    _one(0x4C, "commanded_throttle", "%", 1, _pct),
    _one(0x4D, "time_with_mil", "min", 2, _u16),
    _one(0x4E, "time_since_clear", "min", 2, _u16),
    _one(0x5C, "oil_temp", "°C", 1, _temp),
    _one(0x5E, "fuel_rate", "L/h", 2, lambda d: _u16(d) / 20),
]
# Switching (narrow-band) oxygen sensors: voltage, and the fuel trim they drive
# (byte B 0xFF: the sensor is not used for trim)
for _i in range(8):
    _LIST.append(Pid(0x14 + _i, f"o2_{_bank_sensor(_i)}", 2, (
        Field("voltage", "V", lambda d: d[0] / 200),
        Field("trim", "%", lambda d: None if d[1] == 0xFF else _trim(d[1])))))
# Wide-band sensors: equivalence ratio with voltage (0x24-0x2B) or current (0x34-0x3B)
for _i in range(8):
    _LIST.append(Pid(0x24 + _i, f"lambda_{_bank_sensor(_i)}_v", 4, (
        Field("lambda", "λ", lambda d: round(_u16(d) * 2 / 65536, 4)),
        Field("voltage", "V", lambda d: round(_u16(d[2:]) * 8 / 65536, 3)))))
    _LIST.append(Pid(0x34 + _i, f"lambda_{_bank_sensor(_i)}", 4, (
        Field("lambda", "λ", lambda d: round(_u16(d) * 2 / 65536, 4)),
        Field("current", "mA", lambda d: round(_u16(d[2:]) / 256 - 128, 3)))))
for _pid, _name in ((0x3C, "cat_temp_b1s1"), (0x3D, "cat_temp_b2s1"), (0x3E, "cat_temp_b1s2"),
                    (0x3F, "cat_temp_b2s2")):
    _LIST.append(_one(_pid, _name, "°C", 2, lambda d: round(_u16(d) / 10 - 40, 1)))

PIDS: dict[int, Pid] = {p.pid: p for p in _LIST}
PID_BY_NAME: dict[str, Pid] = {p.name: p for p in _LIST}

_O2_PIDS = [*range(0x14, 0x1C), *range(0x24, 0x2C), *range(0x34, 0x3C)]
# Groups for live data and logging; members the ECU does not support are left out
GROUPS: dict[str, list[int]] = {
    "basic": [0x0C, 0x0D, 0x04, 0x05, 0x0F, 0x11, 0x42],
    "fuel": [0x03, 0x06, 0x07, 0x08, 0x09, 0x44, 0x10, 0x0B, 0x04, 0x0C, 0x05,
             0x24, 0x34, 0x28, 0x38],
    "o2": [0x03, 0x44, *_O2_PIDS, 0x06, 0x07, 0x08, 0x09, 0x3C, 0x3E, 0x0C, 0x04, 0x0D],
    "catalyst": [0x3C, 0x3D, 0x3E, 0x3F, 0x44, *_O2_PIDS, 0x0C, 0x04, 0x0D],
    "air": [0x10, 0x0B, 0x0F, 0x11, 0x45, 0x49, 0x4C, 0x33, 0x0C, 0x04],
}


class PidError(Exception):
    pass


def resolve(name_or_pid: str | int) -> Pid:
    """'rpm', '0C', 0x0C -> Pid."""
    if isinstance(name_or_pid, int):
        pid = name_or_pid
    elif name_or_pid in PID_BY_NAME:
        return PID_BY_NAME[name_or_pid]
    else:
        try:
            pid = int(name_or_pid, 16)
        except ValueError:
            raise PidError(f"unknown PID {name_or_pid!r} (names: {', '.join(PID_BY_NAME)}; "
                           f"groups: {', '.join('@' + g for g in GROUPS)})") from None
    if pid not in PIDS:
        raise PidError(f"PID 0x{pid:02X} has no decoder")
    return PIDS[pid]


def expand(items: list[str], supported: list[int]) -> list[Pid]:
    """PID names, hex numbers and @groups -> decodable PIDs, without duplicates.

    Groups keep only PIDs the ECU supports; named PIDs are kept as asked.
    """
    out: dict[int, Pid] = {}
    for item in items:
        if isinstance(item, str) and item.startswith("@"):
            group = GROUPS.get(item[1:])
            if group is None:
                raise PidError(f"unknown group {item} (groups: "
                               f"{', '.join('@' + g for g in GROUPS)})")
            for pid in group:
                if pid in supported and pid in PIDS:
                    out.setdefault(pid, PIDS[pid])
        else:
            p = resolve(item)
            out.setdefault(p.pid, p)
    return list(out.values())
