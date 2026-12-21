# SPDX-License-Identifier: Apache-2.0
"""OBD-II mode 06 (on-board monitoring test results) on CAN, SAE J1979 / ISO 15031-5.

A response is 0x46 followed by 9-byte records: OBDMID (the monitor), TID
(the test), UASID (unit and scaling), test value, minimum and maximum limit.
Pass/fail is decided on the raw values, so it holds even where the scaling
table below does not know a UASID. TIDs from 0x80 are manufacturer-defined:
their meaning is not public, but value and limits still tell how close a
test is to failing.
"""

import struct

MIDS = {
    0x01: "O2 sensor bank 1 sensor 1", 0x02: "O2 sensor bank 1 sensor 2",
    0x03: "O2 sensor bank 1 sensor 3", 0x04: "O2 sensor bank 1 sensor 4",
    0x05: "O2 sensor bank 2 sensor 1", 0x06: "O2 sensor bank 2 sensor 2",
    0x07: "O2 sensor bank 2 sensor 3", 0x08: "O2 sensor bank 2 sensor 4",
    0x21: "catalyst bank 1", 0x22: "catalyst bank 2",
    0x31: "EGR monitor bank 1", 0x32: "EGR monitor bank 2",
    0x35: "VVT monitor bank 1", 0x36: "VVT monitor bank 2",
    0x39: "EVAP 0.150 inch leak", 0x3A: "EVAP 0.090 inch leak", 0x3B: "EVAP 0.040 inch leak",
    0x3C: "EVAP 0.020 inch leak", 0x3D: "purge flow",
    0x41: "O2 sensor heater bank 1 sensor 1", 0x42: "O2 sensor heater bank 1 sensor 2",
    0x43: "O2 sensor heater bank 1 sensor 3", 0x44: "O2 sensor heater bank 1 sensor 4",
    0x45: "O2 sensor heater bank 2 sensor 1", 0x46: "O2 sensor heater bank 2 sensor 2",
    0x61: "heated catalyst bank 1", 0x62: "heated catalyst bank 2",
    0x71: "secondary air 1", 0x72: "secondary air 2",
    0x81: "fuel system bank 1", 0x82: "fuel system bank 2",
    0x85: "boost pressure control bank 1", 0x86: "boost pressure control bank 2",
    0x90: "NOx adsorber bank 1", 0x91: "NOx adsorber bank 2",
    0x98: "NOx catalyst bank 1", 0x99: "NOx catalyst bank 2",
    0xA1: "misfire general", **{0xA1 + n: f"misfire cylinder {n}" for n in range(1, 13)},
    0xB0: "PM filter bank 1", 0xB1: "PM filter bank 2",
}

# Standard test IDs of the oxygen sensor monitors (OBDMID 0x01-0x10)
O2_TIDS = {
    0x01: "rich to lean threshold voltage", 0x02: "lean to rich threshold voltage",
    0x03: "low voltage for switch time", 0x04: "high voltage for switch time",
    0x05: "rich to lean switch time", 0x06: "lean to rich switch time",
    0x07: "minimum voltage in test cycle", 0x08: "maximum voltage in test cycle",
    0x09: "time between transitions", 0x0A: "sensor period",
}

# UASID -> (unit, scale, offset); IDs from 0x80 are the signed variants
UASIDS = {
    0x01: ("", 1), 0x02: ("", 0.1), 0x03: ("", 0.01), 0x04: ("", 0.001),
    0x05: ("", 0.0000305), 0x06: ("", 0.000305), 0x07: ("rpm", 0.25), 0x08: ("km/h", 0.01),
    0x09: ("km/h", 1), 0x0A: ("mV", 0.122), 0x0B: ("V", 0.001), 0x0C: ("V", 0.01),
    0x0D: ("mA", 0.00390625), 0x0E: ("A", 0.001), 0x0F: ("A", 0.01), 0x10: ("ms", 1),
    0x11: ("ms", 100), 0x12: ("s", 1), 0x13: ("mΩ", 1), 0x14: ("Ω", 1), 0x15: ("kΩ", 1),
    0x16: ("°C", 0.1, -40), 0x17: ("kPa", 0.01), 0x18: ("kPa", 0.0117), 0x19: ("kPa", 0.079),
    0x1A: ("kPa", 1), 0x1B: ("kPa", 10), 0x1C: ("°", 0.01), 0x1D: ("°", 0.5),
    0x1E: ("λ", 0.0000305), 0x1F: ("A/F", 0.05), 0x20: ("ratio", 0.0039062),
    0x21: ("mHz", 1), 0x22: ("Hz", 1), 0x23: ("kHz", 1), 0x24: ("counts", 1), 0x25: ("km", 1),
    0x26: ("mV/ms", 0.1), 0x27: ("g/s", 0.01), 0x28: ("g/s", 1), 0x29: ("Pa/s", 0.25),
    0x2A: ("kg/h", 0.001), 0x2B: ("switches", 1), 0x2C: ("g/cyl", 0.01),
    0x2D: ("mg/stroke", 0.01), 0x2E: ("bool", 1), 0x2F: ("%", 0.01), 0x30: ("%", 0.001526),
    0x31: ("L", 0.001), 0x32: ("inch", 0.0000305), 0x33: ("ratio", 0.00024414),
    0x34: ("min", 1), 0x35: ("ms", 10), 0x36: ("g", 0.01), 0x37: ("g", 0.1), 0x38: ("g", 1),
    0x39: ("%", 0.01, -327.68), 0x3A: ("g", 0.001), 0x3B: ("g", 0.0001), 0x3C: ("µs", 0.1),
    0x3D: ("mA", 0.01), 0x3E: ("mm²", 0.00006103516), 0x3F: ("L", 0.01), 0x40: ("ppm", 1),
    0x41: ("µA", 0.01),
    0x81: ("", 1), 0x82: ("", 0.1), 0x83: ("", 0.01), 0x84: ("", 0.001),
    0x85: ("", 0.0000305), 0x86: ("", 0.000305), 0x8A: ("mV", 0.122), 0x8B: ("V", 0.001),
    0x8C: ("V", 0.01), 0x8D: ("mA", 0.00390625), 0x8E: ("A", 0.001), 0x90: ("ms", 1),
    0x96: ("°C", 0.1), 0x99: ("kPa", 0.1), 0x9C: ("°", 0.01), 0x9D: ("°", 0.5),
    0xAF: ("%", 0.01), 0xFC: ("kPa", 0.01), 0xFD: ("kPa", 0.001), 0xFE: ("Pa", 0.25),
}

RECORD = struct.Struct(">BBBHHH")


def test_name(mid: int, tid: int) -> str:
    if tid >= 0x80:
        return f"manufacturer test 0x{tid:02X}"
    if 0x01 <= mid <= 0x10 and tid in O2_TIDS:
        return O2_TIDS[tid]
    return f"test 0x{tid:02X}"


def parse(records: bytes) -> list[dict]:
    """The bytes after 0x46 -> one dict per test."""
    out = []
    for off in range(0, len(records) - RECORD.size + 1, RECORD.size):
        mid, tid, uasid, value, low, high = RECORD.unpack_from(records, off)
        if uasid >= 0x80:  # signed values
            value, low, high = (v - 0x10000 if v & 0x8000 else v for v in (value, low, high))
        scale = UASIDS.get(uasid)
        entry = {
            "monitor": MIDS.get(mid, f"monitor 0x{mid:02X}"), "mid": f"{mid:02X}",
            "test": test_name(mid, tid), "tid": f"{tid:02X}", "uasid": f"{uasid:02X}",
            "passed": low <= value <= high,
            "raw": {"value": value, "min": low, "max": high},
        }
        if scale is not None:
            unit, factor = scale[0], scale[1]
            offset = scale[2] if len(scale) > 2 else 0
            conv = (lambda v: round(v * factor + offset, 6))
            entry.update(unit=unit, value=conv(value), min=conv(low), max=conv(high))
        # How much of the allowed range is left (0 = at a limit, negative = outside)
        span = high - low
        if span > 0:
            entry["margin_pct"] = round(min(value - low, high - value) * 100 / span, 1)
        out.append(entry)
    return out
