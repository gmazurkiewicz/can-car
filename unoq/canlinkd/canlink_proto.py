# SPDX-License-Identifier: Apache-2.0
"""canlink protocol between canlinkd and the STM32U585 firmware.

Keep in sync with unoq/firmware/src/proto.h. Packets are COBS-encoded and
terminated by 0x00; decoded: type:u8 payload crc16:u16 (CRC-16/CCITT-FALSE
over type + payload, little-endian).
"""

import binascii
import struct

PROTO_VERSION = 1
MAX_PACKET = 512

# MCU -> host
MSG_HELLO = 0x01
MSG_RX_BATCH = 0x02
MSG_TX_DONE = 0x03
MSG_STATUS = 0x04
MSG_ACK = 0x05
MSG_NAK = 0x06

# host -> MCU (all start with seq:u16)
CMD_HELLO = 0x80
CMD_TX = 0x81
CMD_CONFIG = 0x82
CMD_FILTERS = 0x83
CMD_START = 0x84
CMD_STOP = 0x85
CMD_BUS_SELECT = 0x86
CMD_HEARTBEAT = 0x87
CMD_TEST_GEN = 0x88
CMD_RESET_STATS = 0x89

ID_EFF = 0x80000000
ID_RTR = 0x40000000
ID_MASK = 0x1FFFFFFF
FRAME_HDR = struct.Struct("<IIBBB")  # ts_us id ch flags len

MODES = {"normal": 0, "listen": 1, "loopback": 2}
MODE_NAMES = {v: k for k, v in MODES.items()}
STATES = ["error-active", "error-warning", "error-passive", "bus-off", "stopped"]
STATUS_STARTED = 0x01
STATUS_HOST_LOST = 0x02
STATUS_TX_GUARD = 0x04  # bus errors in normal mode forced listen-only

TX_RESULTS = ["ok", "error", "queue-full", "not-started", "bus-off", "aborted", "bad-frame"]
NAK_ERRORS = {1: "unknown command", 2: "bad length", 3: "bad channel", 4: "bad value",
              5: "not supported", 6: "driver error"}

HELLO = struct.Struct("<BBBBBBI")
STATUS = struct.Struct("<BBBBBB11I")
STATUS_FIELDS = ("ch", "state", "tec", "rec", "flags", "mode", "bitrate", "rx_frames",
                 "tx_frames", "rx_overrun", "rx_dropped", "tx_errors", "bus_errors",
                 "gen_frames", "link_rx_bad", "link_rx_overflow", "uptime_ms")
TX_DONE = struct.Struct("<HIB")


def crc16(data: bytes) -> int:
    return binascii.crc_hqx(data, 0xFFFF)


def cobs_encode(data: bytes) -> bytes:
    out = bytearray()
    for block in _blocks(data):
        out.append(len(block) + 1)
        out += block
    return bytes(out)


def _blocks(data: bytes):
    """Split into COBS blocks: runs of up to 254 non-zero bytes."""
    start = 0
    n = len(data)
    while True:
        zero = data.find(b"\x00", start, start + 254)
        if zero >= 0:
            yield data[start:zero]
            start = zero + 1
            continue
        end = min(start + 254, n)
        yield data[start:end]
        if end == n:
            return
        start = end


def cobs_decode(data: bytes) -> bytes | None:
    out = bytearray()
    i = 0
    n = len(data)
    while i < n:
        code = data[i]
        if code == 0 or i + code > n:
            return None
        out += data[i + 1:i + code]
        i += code
        if code != 0xFF and i < n:
            out.append(0)
    return bytes(out)


def encode_packet(ptype: int, payload: bytes) -> bytes:
    raw = bytes([ptype]) + payload
    raw += struct.pack("<H", crc16(raw))
    return cobs_encode(raw) + b"\x00"


def decode_packet(frame: bytes) -> tuple[int, bytes] | None:
    raw = cobs_decode(frame)
    if raw is None or len(raw) < 3:
        return None
    if struct.unpack_from("<H", raw, len(raw) - 2)[0] != crc16(raw[:-2]):
        return None
    return raw[0], raw[1:-2]
