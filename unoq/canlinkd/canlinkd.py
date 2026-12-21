#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""canlinkd: bridges the canlink firmware on the UNO Q's STM32U585 to SocketCAN.

Frames received by the MCU are written into a vcan interface (can0); frames
that applications send on can0 are transmitted by the MCU. Bit rate, mode,
filters and bus status go through a control socket (see the canlink CLI).

Standard library only, so it runs on the stock Debian image. The vcan
interface must exist (created by can-car-vcan.service, which needs root);
the daemon itself only needs read/write access to the serial device.
"""

import argparse
import asyncio
import errno
import json
import logging
import os
import socket
import struct
import termios
import time

from canlink_proto import (
    CMD_CONFIG, CMD_FILTERS, CMD_HEARTBEAT, CMD_HELLO, CMD_RESET_STATS, CMD_START,
    CMD_STOP, CMD_TEST_GEN, CMD_TX, FRAME_HDR, HELLO, ID_EFF, ID_RTR, MODE_NAMES, MODES,
    MSG_ACK, MSG_HELLO, MSG_NAK, MSG_RX_BATCH, MSG_STATUS, MSG_TX_DONE, NAK_ERRORS,
    PROTO_VERSION, STATES, STATUS, STATUS_FIELDS, STATUS_HOST_LOST, STATUS_STARTED, TX_DONE,
    TX_RESULTS, decode_packet, encode_packet)

log = logging.getLogger("canlinkd")

CAN_FRAME = struct.Struct("=IB3x8s")
HEARTBEAT_S = 0.5
COMMAND_TIMEOUT_S = 1.0


class CommandError(Exception):
    pass


class Serial:
    """Raw, non-blocking serial port."""

    def __init__(self, device: str, baud: int, flow_control: bool):
        speed = getattr(termios, f"B{baud}", None)
        if speed is None:
            raise ValueError(f"unsupported baud rate {baud}")
        self.fd = os.open(device, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        attrs = termios.tcgetattr(self.fd)
        attrs[0] = 0  # iflag
        attrs[1] = 0  # oflag
        attrs[2] = termios.CS8 | termios.CREAD | termios.CLOCAL
        if flow_control:
            attrs[2] |= termios.CRTSCTS
        attrs[3] = 0  # lflag
        attrs[4] = speed
        attrs[5] = speed
        attrs[6][termios.VMIN] = 0
        attrs[6][termios.VTIME] = 0
        termios.tcsetattr(self.fd, termios.TCSANOW, attrs)
        termios.tcflush(self.fd, termios.TCIOFLUSH)


class Daemon:
    def __init__(self, args):
        self.args = args
        self.loop = asyncio.get_running_loop()
        self.serial = Serial(args.device, args.baud, args.flow_control)
        self.rx_buf = bytearray()
        self.tx_buf = bytearray()
        self.writer_active = False

        self.can = socket.socket(socket.AF_CAN, socket.SOCK_RAW, socket.CAN_RAW)
        self.can.bind((args.interface,))
        self.can.setblocking(False)

        self.seq = 0
        self.pending: dict[int, asyncio.Future] = {}
        self.hello: dict | None = None
        self.status: dict | None = None
        self.desired = {
            "bitrate": args.bitrate,
            "sample_point": args.sample_point,
            "mode": args.mode,
            "started": True,
            "filters": [],
        }
        self.configured = asyncio.Event()
        self.reconfigure_task: asyncio.Task | None = None
        self.last_reconcile = 0.0
        self.stats = dict.fromkeys(
            ("link_rx_bytes", "link_rx_packets", "link_rx_bad", "frames_to_vcan",
             "vcan_drops", "frames_from_vcan", "tx_not_sent", "tx_ok", "tx_failed",
             "mcu_resets"), 0)
        self.started_at = time.monotonic()

    # ---- serial link -------------------------------------------------------

    def start(self):
        self.loop.add_reader(self.serial.fd, self.on_serial_readable)
        self.loop.add_reader(self.can.fileno(), self.on_can_readable)

    def send(self, ptype: int, payload: bytes = b"") -> int:
        self.seq = (self.seq + 1) & 0xFFFF
        self.tx_buf += encode_packet(ptype, struct.pack("<H", self.seq) + payload)
        self.flush_serial()
        return self.seq

    def flush_serial(self):
        while self.tx_buf:
            try:
                n = os.write(self.serial.fd, self.tx_buf)
            except BlockingIOError:
                n = 0
            del self.tx_buf[:n]
            if n == 0:
                break
        if self.tx_buf and not self.writer_active:
            self.loop.add_writer(self.serial.fd, self.flush_serial)
            self.writer_active = True
        elif not self.tx_buf and self.writer_active:
            self.loop.remove_writer(self.serial.fd)
            self.writer_active = False

    async def command(self, ptype: int, payload: bytes = b"") -> None:
        seq = self.send(ptype, payload)
        fut = self.loop.create_future()
        self.pending[seq] = fut
        try:
            await asyncio.wait_for(fut, COMMAND_TIMEOUT_S)
        except asyncio.TimeoutError:
            raise CommandError("no answer from the MCU") from None
        finally:
            self.pending.pop(seq, None)

    def on_serial_readable(self):
        try:
            data = os.read(self.serial.fd, 65536)
        except BlockingIOError:
            return
        self.stats["link_rx_bytes"] += len(data)
        self.rx_buf += data
        while True:
            end = self.rx_buf.find(0)
            if end < 0:
                break
            frame = bytes(self.rx_buf[:end])
            del self.rx_buf[:end + 1]
            if not frame:
                continue
            pkt = decode_packet(frame)
            if pkt is None:
                self.stats["link_rx_bad"] += 1
                continue
            self.stats["link_rx_packets"] += 1
            self.dispatch(*pkt)
        if len(self.rx_buf) > 4096:  # garbage without delimiters
            self.stats["link_rx_bad"] += 1
            self.rx_buf.clear()

    def dispatch(self, ptype: int, payload: bytes):
        if ptype == MSG_RX_BATCH:
            self.on_rx_batch(payload)
        elif ptype == MSG_TX_DONE and len(payload) >= TX_DONE.size:
            _seq, _ts, result = TX_DONE.unpack_from(payload)
            if result == 0:
                self.stats["tx_ok"] += 1
            else:
                self.stats["tx_failed"] += 1
                log.debug("TX failed: %s", TX_RESULTS[result] if result < len(TX_RESULTS)
                          else result)
        elif ptype == MSG_STATUS and len(payload) >= STATUS.size:
            self.on_status(dict(zip(STATUS_FIELDS, STATUS.unpack_from(payload))))
        elif ptype in (MSG_ACK, MSG_NAK) and len(payload) >= 2:
            seq = struct.unpack_from("<H", payload)[0]
            fut = self.pending.get(seq)
            if fut is not None and not fut.done():
                if ptype == MSG_ACK:
                    fut.set_result(None)
                else:
                    err = payload[2] if len(payload) > 2 else 0
                    fut.set_exception(CommandError(NAK_ERRORS.get(err, f"error {err}")))
        elif ptype == MSG_HELLO and len(payload) >= HELLO.size:
            self.on_hello(HELLO.unpack_from(payload))

    def on_hello(self, fields):
        proto, major, minor, patch, channels, caps, ts_hz = fields
        first = self.hello is None
        self.hello = {"protocol": proto, "firmware": f"{major}.{minor}.{patch}",
                      "channels": channels, "caps": caps, "ts_hz": ts_hz}
        if proto != PROTO_VERSION:
            log.error("MCU speaks protocol %d, canlinkd %d", proto, PROTO_VERSION)
            return
        if not first:
            self.stats["mcu_resets"] += 1
        log.info("MCU firmware %s, protocol %d, %d channel(s)", self.hello["firmware"], proto,
                 channels)
        # Also after an MCU reset: it comes up stopped in listen-only mode
        self.schedule_reconfigure()

    def on_status(self, st: dict):
        old = self.status
        self.status = st
        if old is None or (old["state"], old["flags"], old["mode"]) != (st["state"], st["flags"],
                                                                         st["mode"]):
            log.info("bus %s, %s, %s%s, TEC %d REC %d", STATES[st["state"]],
                     MODE_NAMES.get(st["mode"], st["mode"]),
                     "started" if st["flags"] & STATUS_STARTED else "stopped",
                     ", host watchdog expired" if st["flags"] & STATUS_HOST_LOST else "",
                     st["tec"], st["rec"])
        if self.configured.is_set() and self.differs_from_desired(st):
            now = time.monotonic()
            if now - self.last_reconcile > 1.0:
                self.last_reconcile = now
                log.warning("MCU state differs from the configuration, reapplying")
                self.schedule_reconfigure()

    def differs_from_desired(self, st: dict) -> bool:
        d = self.desired
        return (st["mode"] != MODES[d["mode"]] or st["bitrate"] != d["bitrate"]
                or bool(st["flags"] & STATUS_STARTED) != d["started"])

    # ---- frames --------------------------------------------------------------

    def on_rx_batch(self, payload: bytes):
        count = payload[0]
        off = 1
        for _ in range(count):
            _ts, can_id, _ch, _flags, length = FRAME_HDR.unpack_from(payload, off)
            off += FRAME_HDR.size
            data = payload[off:off + length]
            off += length
            try:
                self.can.send(CAN_FRAME.pack(can_id, length, data))
                self.stats["frames_to_vcan"] += 1
            except (BlockingIOError, OSError) as e:
                if isinstance(e, BlockingIOError) or e.errno in (errno.ENOBUFS, errno.EAGAIN):
                    self.stats["vcan_drops"] += 1
                else:
                    raise

    def on_can_readable(self):
        while True:
            try:
                raw = self.can.recv(CAN_FRAME.size)
            except BlockingIOError:
                return
            can_id, length, data = CAN_FRAME.unpack(raw)
            self.stats["frames_from_vcan"] += 1
            if not self.configured.is_set():
                self.stats["tx_not_sent"] += 1
                continue
            length = min(length, 8)
            self.send(CMD_TX, struct.pack("<BIBB", 0, can_id & (ID_EFF | ID_RTR | 0x1FFFFFFF),
                                          0, length) + data[:length])

    # ---- configuration ---------------------------------------------------------

    def schedule_reconfigure(self):
        if self.reconfigure_task is None or self.reconfigure_task.done():
            self.reconfigure_task = asyncio.create_task(self.apply_desired())

    async def push_config(self):
        """Send the desired configuration to the MCU; raises CommandError."""
        d = self.desired
        await self.command(CMD_CONFIG, struct.pack("<BIHB", 0, d["bitrate"], d["sample_point"],
                                                   MODES[d["mode"]]))
        await self.command(CMD_FILTERS, struct.pack("<BB", 0, len(d["filters"])) + b"".join(
            struct.pack("<II", i, m) for i, m in d["filters"]))
        await self.command(CMD_START if d["started"] else CMD_STOP, b"\x00")
        self.configured.set()
        log.info("configured: %d bit/s, %s, %s", d["bitrate"], d["mode"],
                 "started" if d["started"] else "stopped")

    async def apply_desired(self):
        try:
            await self.push_config()
        except CommandError as e:
            log.error("configuring the MCU failed: %s", e)

    async def wait_for_mcu(self):
        while self.hello is None:
            self.send(CMD_HELLO)
            await asyncio.sleep(1.0)

    async def heartbeat(self):
        while True:
            self.send(CMD_HEARTBEAT)
            await asyncio.sleep(HEARTBEAT_S)

    # ---- control socket ----------------------------------------------------------

    async def handle_control(self, reader, writer):
        try:
            while line := await reader.readline():
                try:
                    reply = await self.control(json.loads(line))
                except (CommandError, ValueError, KeyError, TypeError) as e:
                    reply = {"ok": False, "error": str(e)}
                writer.write((json.dumps(reply) + "\n").encode())
                await writer.drain()
        except ConnectionError:
            pass
        finally:
            writer.close()

    async def control(self, req: dict) -> dict:
        cmd = req["cmd"]
        d = self.desired
        if cmd == "status":
            status = None
            if self.status is not None:
                status = dict(self.status)
                status["state"] = STATES[status["state"]]
                status["mode"] = MODE_NAMES.get(status["mode"], status["mode"])
                flags = status.pop("flags")
                status["started"] = bool(flags & STATUS_STARTED)
                status["host_lost"] = bool(flags & STATUS_HOST_LOST)
            return {"ok": True, "interface": self.args.interface, "hello": self.hello,
                    "mcu": status, "desired": d, "daemon": self.stats,
                    "link": {"device": self.args.device, "baud": self.args.baud,
                             "flow_control": self.args.flow_control},
                    "uptime_s": round(time.monotonic() - self.started_at, 1)}
        if cmd == "config":
            if "mode" in req and req["mode"] not in MODES:
                raise ValueError(f"mode must be one of {', '.join(MODES)}")
            for key in ("bitrate", "sample_point", "mode"):
                if key in req:
                    d[key] = req[key]
        elif cmd == "start":
            d["started"] = True
        elif cmd == "stop":
            d["started"] = False
        elif cmd == "filters":
            d["filters"] = [(int(i), int(m)) for i, m in req.get("filters", [])]
        elif cmd == "testgen":
            await self.command(CMD_TEST_GEN, struct.pack("<IIB", int(req.get("rate", 0)),
                                                         int(req.get("count", 0)),
                                                         int(req.get("len", 8))))
            return {"ok": True}
        elif cmd == "reset_stats":
            await self.command(CMD_RESET_STATS)
            for key in self.stats:
                self.stats[key] = 0
            return {"ok": True}
        else:
            raise ValueError(f"unknown command {cmd!r}")
        if self.reconfigure_task is not None and not self.reconfigure_task.done():
            await self.reconfigure_task
        await self.push_config()
        return {"ok": True, "desired": d}


async def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--device", default="/dev/ttyHS1")
    parser.add_argument("--baud", type=int, default=4000000)
    parser.add_argument("--flow-control", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--interface", default="can0")
    parser.add_argument("--bitrate", type=int, default=500000)
    parser.add_argument("--sample-point", type=int, default=0, help="permille, 0 = default")
    parser.add_argument("--mode", choices=list(MODES), default="listen",
                        help="initial mode (default: listen, never transmits)")
    parser.add_argument("--socket", default=os.path.join(
        os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "canlinkd.sock"))
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(levelname)s %(message)s")

    daemon = Daemon(args)
    daemon.start()
    if os.path.exists(args.socket):
        os.unlink(args.socket)
    server = await asyncio.start_unix_server(daemon.handle_control, path=args.socket)
    os.chmod(args.socket, 0o660)
    log.info("link %s at %d baud (flow control %s), interface %s, control %s", args.device,
             args.baud, "on" if args.flow_control else "off", args.interface, args.socket)

    asyncio.create_task(daemon.heartbeat())
    await daemon.wait_for_mcu()
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
