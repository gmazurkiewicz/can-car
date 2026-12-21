#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""canlinkd: bridges the canlink firmware on the UNO Q's STM32U585 to SocketCAN.

Frames received by the MCU are written into a vcan interface (can0); frames
that applications send on can0 are transmitted by the MCU. Bit rate, mode,
filters and bus status go through a control socket (see the canlink CLI).

Standard library only, so it runs on the stock Debian image. The vcan
interface must exist (created by can-car-vcan.service, which needs root);
the daemon itself only needs read/write access to the serial device.

The controller stays listen-only unless a client holds the transmit lease
(tx_acquire on the control socket). The lease is exclusive, ends when the
client's connection closes (also when the client is killed) or times out,
and is granted only on a healthy bus: error-active, frames received in the
last seconds, no recent bus errors. Frames from can0 pass txgate.FrameGate.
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
    PROTO_VERSION, STATES, STATUS, STATUS_FIELDS, STATUS_HOST_LOST, STATUS_STARTED,
    STATUS_TX_GUARD, TX_DONE, TX_RESULTS, decode_packet, encode_packet)
from txgate import FrameGate

log = logging.getLogger("canlinkd")

CAN_FRAME = struct.Struct("=IB3x8s")
HEARTBEAT_S = 0.5
COMMAND_TIMEOUT_S = 1.0

# Transmit lease
LEASE_MAX_S = 600.0
WAIT_MAX_S = 120.0
STATUS_MAX_AGE_S = 3.0  # the MCU sends STATUS at least every second
TRAFFIC_WINDOW_S = 3.0  # frames must have been received this recently
QUIET_ERRORS_S = 5.0    # and no bus errors for this long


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
        self.stats["tx_blocked"] = 0
        self.started_at = time.monotonic()

        self.gate = FrameGate()
        self.lease: dict | None = None
        self.lease_lock = asyncio.Lock()
        self.revoked: dict[object, str] = {}  # connection -> why its lease ended
        self.status_time = 0.0
        self.last_rx_change = float("-inf")
        self.last_bus_error_change = float("-inf")
        self.last_block_log = 0.0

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
        now = time.monotonic()
        self.status_time = now
        if old is not None:
            if st["rx_frames"] != old["rx_frames"]:
                self.last_rx_change = now
            if st["bus_errors"] != old["bus_errors"]:
                self.last_bus_error_change = now
        if st["flags"] & STATUS_TX_GUARD and self.desired["mode"] == "normal":
            log.error("bus left error-active while transmitting (TEC %d REC %d): MCU dropped "
                      "to listen-only", st["tec"], st["rec"])
            self.end_lease("bus errors while transmitting", revoked=True, force_listen=True)
        if old is None or (old["state"], old["flags"], old["mode"]) != (st["state"], st["flags"],
                                                                         st["mode"]):
            log.info("bus %s, %s, %s%s%s, TEC %d REC %d", STATES[st["state"]],
                     MODE_NAMES.get(st["mode"], st["mode"]),
                     "started" if st["flags"] & STATUS_STARTED else "stopped",
                     ", host watchdog expired" if st["flags"] & STATUS_HOST_LOST else "",
                     ", TX guard tripped" if st["flags"] & STATUS_TX_GUARD else "",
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
            if self.args.tx_policy == "diag":
                allow_clear = self.lease is not None and self.lease["allow_clear"]
                reason = self.gate.check(can_id, data[:length], allow_clear)
                if reason is not None:
                    self.stats["tx_blocked"] += 1
                    now = time.monotonic()
                    if now - self.last_block_log > 1.0:
                        self.last_block_log = now
                        log.warning("blocked frame %X#%s: %s", can_id & 0x1FFFFFFF,
                                    data[:length].hex().upper(), reason)
                    continue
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

    # ---- transmit lease ------------------------------------------------------------

    def bus_not_ready(self) -> str | None:
        """Why switching to normal mode would be unsafe now, or None."""
        st, now = self.status, time.monotonic()
        if st is None or now - self.status_time > STATUS_MAX_AGE_S:
            return "no current status from the MCU"
        if not st["flags"] & STATUS_STARTED:
            return "the controller is stopped"
        if st["state"] != 0:
            return (f"the bus is {STATES[st['state']]} (TEC {st['tec']}, REC {st['rec']}), "
                    f"not error-active: wrong bit rate or wiring?")
        if st["bitrate"] != self.desired["bitrate"]:
            return "the controller's bit rate differs from the configuration"
        if now - self.last_rx_change > TRAFFIC_WINDOW_S:
            return (f"no frames received in the last {TRAFFIC_WINDOW_S:.0f} s: bus not "
                    f"connected, car asleep (ignition on?) or wrong bit rate")
        if now - self.last_bus_error_change < QUIET_ERRORS_S:
            return f"bus errors in the last {QUIET_ERRORS_S:.0f} s: wrong bit rate or wiring?"
        return None

    def end_lease(self, reason: str, revoked: bool, force_listen: bool = False):
        lease, self.lease = self.lease, None
        if lease is not None:
            if revoked:
                self.revoked[lease["conn"]] = reason
            log.log(logging.WARNING if revoked else logging.INFO,
                    "transmit lease of pid %s ended: %s", lease["pid"], reason)
        if (force_listen or (lease is not None and lease["switched"])) \
                and self.desired["mode"] == "normal":
            self.desired["mode"] = "listen"
            self.schedule_reconfigure()

    async def tx_acquire(self, req: dict, conn) -> dict:
        timeout = min(float(req.get("timeout", 60)), LEASE_MAX_S)
        if self.lease is not None and self.lease["conn"] is conn:  # renewal by the holder
            self.lease["expires"] = time.monotonic() + timeout
            return {"ok": True, "mode": self.desired["mode"], "renewed": True}
        deadline = time.monotonic() + min(float(req.get("wait", 0)), WAIT_MAX_S)
        busy = ValueError("busy: another client is acquiring the transmit lease")
        remaining = deadline - time.monotonic()
        if remaining <= 0:  # wait_for() with timeout 0 always times out
            if self.lease_lock.locked():
                raise busy
            await self.lease_lock.acquire()
        else:
            try:
                await asyncio.wait_for(self.lease_lock.acquire(), remaining)
            except asyncio.TimeoutError:
                raise busy from None
        try:
            while self.lease is not None:
                if time.monotonic() >= deadline:  # also with wait 0
                    raise ValueError(f"busy: pid {self.lease['pid']} is transmitting")
                await asyncio.sleep(0.05)
            return await self._grant(req, conn, timeout)
        finally:
            self.lease_lock.release()

    async def _grant(self, req: dict, conn, timeout: float) -> dict:
        self.revoked.pop(conn, None)
        if self.reconfigure_task is not None and not self.reconfigure_task.done():
            await self.reconfigure_task
        switched = False
        if self.desired["mode"] == "listen":
            reason = self.bus_not_ready()
            if reason is not None:
                raise ValueError(f"not transmitting: {reason}")
            self.desired["mode"] = "normal"
            switched = True
            try:
                await self.push_config()
            except CommandError:
                self.desired["mode"] = "listen"
                self.schedule_reconfigure()
                raise
        self.lease = {"conn": conn, "pid": _peer_pid(conn), "switched": switched,
                      "allow_clear": bool(req.get("allow_clear", False)),
                      "expires": time.monotonic() + timeout}
        log.info("transmit lease to pid %s for up to %.0f s (%s%s)", self.lease["pid"], timeout,
                 self.desired["mode"], ", clearing DTCs allowed" if self.lease["allow_clear"]
                 else "")
        return {"ok": True, "mode": self.desired["mode"]}

    async def tx_release(self, conn) -> dict:
        if self.lease is not None and self.lease["conn"] is conn:
            self.end_lease("released", revoked=False)
            if self.reconfigure_task is not None and not self.reconfigure_task.done():
                await self.reconfigure_task
            return {"ok": True, "revoked": None}
        return {"ok": True, "revoked": self.revoked.pop(conn, "no lease")}

    async def supervise(self):
        """Lease timeouts; the bus leaving error-active ends the lease even before the MCU's
        own guard reports."""
        while True:
            await asyncio.sleep(0.1)
            lease, st = self.lease, self.status
            if lease is None:
                continue
            if time.monotonic() > lease["expires"]:
                self.end_lease("lease timed out", revoked=True)
            elif st is not None and st["mode"] == MODES["normal"] and st["state"] != 0:
                self.end_lease(f"bus {STATES[st['state']]} while transmitting", revoked=True,
                               force_listen=True)

    # ---- control socket ----------------------------------------------------------

    async def handle_control(self, reader, writer):
        try:
            while line := await reader.readline():
                try:
                    reply = await self.control(json.loads(line), writer)
                except (CommandError, ValueError, KeyError, TypeError) as e:
                    reply = {"ok": False, "error": str(e)}
                writer.write((json.dumps(reply) + "\n").encode())
                await writer.drain()
        except ConnectionError:
            pass
        finally:
            if self.lease is not None and self.lease["conn"] is writer:
                self.end_lease("client disconnected", revoked=False)
            self.revoked.pop(writer, None)
            writer.close()

    async def control(self, req: dict, conn=None) -> dict:
        cmd = req["cmd"]
        d = self.desired
        if cmd == "tx_acquire":
            return await self.tx_acquire(req, conn)
        if cmd == "tx_release":
            return await self.tx_release(conn)
        if cmd == "status":
            status = None
            if self.status is not None:
                status = dict(self.status)
                status["state"] = STATES[status["state"]]
                status["mode"] = MODE_NAMES.get(status["mode"], status["mode"])
                flags = status.pop("flags")
                status["started"] = bool(flags & STATUS_STARTED)
                status["host_lost"] = bool(flags & STATUS_HOST_LOST)
                status["tx_guard"] = bool(flags & STATUS_TX_GUARD)
            lease = None
            if self.lease is not None:
                lease = {"pid": self.lease["pid"], "allow_clear": self.lease["allow_clear"],
                         "expires_in_s": round(self.lease["expires"] - time.monotonic(), 1)}
            return {"ok": True, "interface": self.args.interface, "hello": self.hello,
                    "mcu": status, "desired": d, "daemon": self.stats,
                    "tx": {"policy": self.args.tx_policy, "lease": lease,
                           "bus_not_ready": self.bus_not_ready()},
                    "link": {"device": self.args.device, "baud": self.args.baud,
                             "flow_control": self.args.flow_control},
                    "uptime_s": round(time.monotonic() - self.started_at, 1)}
        if cmd == "config":
            if "mode" in req and req["mode"] not in MODES:
                raise ValueError(f"mode must be one of {', '.join(MODES)}")
            if req.get("mode") == "normal" and d["mode"] != "normal":
                if self.args.tx_policy == "diag":
                    raise ValueError("normal mode is granted per operation (tx_acquire); start "
                                     "canlinkd with --tx-policy open to set it by hand")
                reason = self.bus_not_ready()
                if reason is not None:
                    raise ValueError(f"not transmitting: {reason}")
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
        if self.lease is not None and cmd in ("config", "stop"):
            self.end_lease(f"{cmd} by hand", revoked=True)
        if self.reconfigure_task is not None and not self.reconfigure_task.done():
            await self.reconfigure_task
        await self.push_config()
        return {"ok": True, "desired": d}


def _peer_pid(writer) -> int | None:
    sock = writer.get_extra_info("socket")
    try:
        pid, _uid, _gid = struct.unpack("3i", sock.getsockopt(
            socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i")))
        return pid
    except (OSError, AttributeError):
        return None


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
    parser.add_argument("--tx-policy", choices=["diag", "open"], default="diag",
                        help="diag: only diagnostic frames the allow-list accepts, normal mode "
                             "only under a lease (default); open: no frame filter, normal mode "
                             "also by hand (bench only)")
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
    asyncio.create_task(daemon.supervise())
    await daemon.wait_for_mcu()
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
