# SPDX-License-Identifier: Apache-2.0
"""A small UDS (ISO 14229) client over kernel ISO-TP: reading services only."""

import time

from . import dtc
from .isotp import IsoTp

NRC_NAMES = {
    0x10: "general reject", 0x11: "service not supported", 0x12: "subfunction not supported",
    0x13: "incorrect message length or format", 0x14: "response too long",
    0x21: "busy, repeat request", 0x22: "conditions not correct",
    0x24: "request sequence error", 0x31: "request out of range",
    0x33: "security access denied", 0x35: "invalid key", 0x72: "general programming failure",
    0x78: "response pending", 0x7E: "subfunction not supported in active session",
    0x7F: "service not supported in active session",
}

P2_TIMEOUT = 1.0       # generous for an unknown ECU; typical P2 is 50 ms
P2_STAR_TIMEOUT = 5.0  # after NRC 0x78


class UdsError(Exception):
    def __init__(self, message: str, nrc: int | None = None):
        super().__init__(message)
        self.nrc = nrc


class UdsClient:
    def __init__(self, interface: str, txid: int, rxid: int, timeout: float = P2_TIMEOUT):
        self.ch = IsoTp(interface, txid, rxid)
        self.timeout = timeout

    def close(self):
        self.ch.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def request(self, data: bytes, confirmed: bool = False) -> bytes:
        """Send a request and return the positive response.

        Waits longer after NRC 0x78 (response pending) and repeats the request
        up to twice after NRC 0x21 (busy, repeat request).
        """
        retries = 0
        self.ch.send(data, confirmed)
        deadline = time.monotonic() + self.timeout
        while True:
            left = deadline - time.monotonic()
            resp = self.ch.recv(left) if left > 0 else None
            if resp is None:
                raise UdsError(f"no answer from 0x{self.ch.rxid:X} to service 0x{data[0]:02X}")
            if resp[0] == data[0] + 0x40:
                return resp
            if resp[0] != 0x7F or len(resp) < 3 or resp[1] != data[0]:
                continue  # not an answer to this request
            nrc = resp[2]
            if nrc == 0x78:
                deadline = time.monotonic() + P2_STAR_TIMEOUT
            elif nrc == 0x21 and retries < 2:
                retries += 1
                time.sleep(0.2)
                self.ch.send(data, confirmed)
                deadline = time.monotonic() + self.timeout
            else:
                raise UdsError(f"0x{self.ch.rxid:X}: {NRC_NAMES.get(nrc, 'negative response')} "
                               f"(NRC 0x{nrc:02X})", nrc)

    def session(self, kind: int = 0x01) -> bytes:
        return self.request(bytes([0x10, kind]))

    def tester_present(self) -> None:
        self.request(bytes([0x3E, 0x00]))

    def read_did(self, did: int) -> bytes:
        resp = self.request(bytes([0x22, did >> 8, did & 0xFF]))
        if len(resp) < 3 or (resp[1] << 8 | resp[2]) != did:
            raise UdsError(f"mismatched answer for DID 0x{did:04X}")
        return resp[3:]

    def read_dtcs(self, status_mask: int = 0xFF) -> dict:
        """ReadDTCInformation, reportDTCByStatusMask (0x19 0x02)."""
        resp = self.request(bytes([0x19, 0x02, status_mask]))
        records = resp[3:]
        return {
            "availability_mask": f"{resp[2]:02X}" if len(resp) > 2 else None,
            "dtcs": [dtc.uds_dtc(*records[i:i + 4]) for i in range(0, len(records) - 3, 4)],
        }

    def clear_dtcs(self, group: int = 0xFFFFFF, confirmed: bool = False) -> None:
        self.request(bytes([0x14, group >> 16, (group >> 8) & 0xFF, group & 0xFF]),
                     confirmed=confirmed)
