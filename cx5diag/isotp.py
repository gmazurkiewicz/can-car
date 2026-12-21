# SPDX-License-Identifier: Apache-2.0
"""ISO 15765-2 (ISO-TP) channels through the kernel's can-isotp module."""

import socket
import struct

from . import safety

SOL_CAN_ISOTP = socket.SOL_CAN_BASE + socket.CAN_ISOTP
CAN_ISOTP_OPTS = 1
CAN_ISOTP_TX_PADDING = 0x004
CAN_EFF_FLAG = 0x80000000


class IsoTpError(Exception):
    pass


class IsoTp:
    """One request/response channel: transmit on txid, receive on rxid.

    The kernel handles segmentation and flow control (it sends our flow
    control frames to txid). Frames are padded to 8 bytes, as OBD2 requires.
    """

    def __init__(self, interface: str, txid: int, rxid: int, padding: int = 0x00,
                 extended: bool = False):
        self.txid, self.rxid = txid, rxid
        self.sock = socket.socket(socket.AF_CAN, socket.SOCK_DGRAM, socket.CAN_ISOTP)
        opts = struct.pack("=IIBBBB", CAN_ISOTP_TX_PADDING, 0, 0, padding, 0, 0)
        self.sock.setsockopt(SOL_CAN_ISOTP, CAN_ISOTP_OPTS, opts)
        flag = CAN_EFF_FLAG if extended else 0
        try:
            self.sock.bind((interface, rxid | flag, txid | flag))
        except OSError as e:
            self.sock.close()
            raise IsoTpError(f"cannot open ISO-TP on {interface}: {e}") from e

    def send(self, data: bytes, confirmed: bool = False) -> None:
        safety.check(data, confirmed)
        self.send_unchecked(data)

    def send_unchecked(self, data: bytes) -> None:
        """For the ECU simulator only: responses are not requests."""
        try:
            self.sock.send(data)
        except OSError as e:
            raise IsoTpError(f"send to 0x{self.txid:X} failed: {e}") from e

    def recv(self, timeout: float) -> bytes | None:
        """One complete message, or None on timeout (timeout 0: only if one is waiting)."""
        self.sock.settimeout(max(timeout, 0.0))
        try:
            return self.sock.recv(4096)
        except (TimeoutError, BlockingIOError):
            return None
        except OSError as e:
            raise IsoTpError(f"receive from 0x{self.rxid:X} failed: {e}") from e

    def close(self) -> None:
        self.sock.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
