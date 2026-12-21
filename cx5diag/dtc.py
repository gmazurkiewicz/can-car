# SPDX-License-Identifier: Apache-2.0
"""DTC formatting and status decoding (SAE J2012 code format, ISO 14229 status)."""

_LETTERS = "PCBU"
_SYSTEMS = {"P": "powertrain", "C": "chassis", "B": "body", "U": "network"}

# ISO 14229-1 DTC status bits
STATUS_BITS = (
    "test_failed",
    "test_failed_this_cycle",
    "pending",
    "confirmed",
    "test_not_completed_since_clear",
    "test_failed_since_clear",
    "test_not_completed_this_cycle",
    "warning_indicator",
)


def format_code(b1: int, b2: int) -> str:
    """Two DTC bytes -> 'P0123'."""
    return f"{_LETTERS[b1 >> 6]}{(b1 >> 4) & 3}{b1 & 0xF:X}{b2:02X}"


def describe_code(code: str) -> dict:
    """Structural information that follows from the code itself (no description table)."""
    letter, digit = code[0], code[1]
    if letter == "P":
        scope = {"0": "generic (SAE)", "1": "manufacturer", "2": "generic (SAE)",
                 "3": "manufacturer / generic"}[digit]
    else:
        scope = {"0": "generic (SAE)", "1": "manufacturer", "2": "manufacturer",
                 "3": "generic (SAE)"}[digit]
    return {"system": _SYSTEMS[letter], "scope": scope}


def decode_status(status: int) -> list[str]:
    return [name for bit, name in enumerate(STATUS_BITS) if status & (1 << bit)]


def uds_dtc(b1: int, b2: int, b3: int, status: int | None = None) -> dict:
    """A 3-byte UDS DTC (J2012 code + failure type byte) with its status byte."""
    code = format_code(b1, b2)
    out = {"code": f"{code}-{b3:02X}", "base_code": code, "failure_type": f"{b3:02X}",
           **describe_code(code)}
    if status is not None:
        out["status"] = f"{status:02X}"
        out["status_bits"] = decode_status(status)
    return out


def obd_dtcs(payload: bytes) -> list[dict]:
    """DTC list from an OBD mode 03/07/0A response payload (after the 0x43/0x47/0x4A byte).

    On CAN the payload starts with the number of DTCs (ISO 15765-4); 0x0000 pairs are padding.
    """
    if len(payload) % 2 == 1:
        payload = payload[1:]
    codes = []
    for i in range(0, len(payload) - 1, 2):
        b1, b2 = payload[i], payload[i + 1]
        if b1 == 0 and b2 == 0:
            continue
        code = format_code(b1, b2)
        codes.append({"code": code, **describe_code(code)})
    return codes
