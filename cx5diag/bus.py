# SPDX-License-Identifier: Apache-2.0
"""The SocketCAN interface and, on the UNO Q, canlinkd's controller mode.

On the UNO Q, canlinkd keeps the controller in listen-only mode: it never
acknowledges or transmits on the car's bus. Diagnostic requests run inside
transmitting(), which holds canlinkd's transmit lease for the duration.
"""

import contextlib
import fcntl
import glob
import json
import os
import socket
import subprocess
import time


def interface() -> str:
    return os.environ.get("CX5DIAG_INTERFACE", "can0")


def canlinkd_socket() -> str | None:
    path = os.environ.get("CANLINK_SOCKET")
    if path is None:
        found = sorted(glob.glob("/run/user/*/canlinkd.sock"))
        path = found[0] if found else None
    return path if path and os.path.exists(path) else None


def canlinkd(req: dict, path: str | None = None) -> dict:
    path = path or canlinkd_socket()
    if path is None:
        raise RuntimeError("canlinkd is not running")
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
        s.settimeout(5)
        s.connect(path)
        s.sendall((json.dumps(req) + "\n").encode())
        buf = b""
        while not buf.endswith(b"\n"):
            chunk = s.recv(65536)
            if not chunk:
                break
            buf += chunk
    reply = json.loads(buf)
    if not reply.get("ok"):
        raise RuntimeError(f"canlinkd: {reply.get('error')}")
    return reply


class _Lease:
    """A transmit lease from canlinkd, held on its own control connection.

    canlinkd ends the lease when this connection closes, so a killed process
    cannot leave the controller in normal mode.
    """

    def __init__(self, path: str, seconds: float, allow_clear: bool, wait: float):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(wait + 10)
        self.sock.connect(path)
        self.file = self.sock.makefile("rwb")
        reply = self._call({"cmd": "tx_acquire", "timeout": seconds, "wait": wait,
                            "allow_clear": allow_clear})
        if not reply.get("ok"):
            self.close()
            raise BusNotReady(f"canlinkd: {reply.get('error')}")

    def _call(self, req: dict) -> dict:
        self.file.write((json.dumps(req) + "\n").encode())
        self.file.flush()
        line = self.file.readline()
        if not line:
            raise RuntimeError("canlinkd closed the connection")
        return json.loads(line)

    def renew(self, seconds: float) -> None:
        reply = self._call({"cmd": "tx_acquire", "timeout": seconds})
        if not reply.get("ok"):
            raise BusNotReady(f"canlinkd: {reply.get('error')}")

    def release(self) -> str | None:
        """Why canlinkd ended the lease early (bus errors, timeout), or None."""
        try:
            reply = self._call({"cmd": "tx_release"})
            return reply.get("revoked")
        finally:
            self.close()

    def close(self):
        self.file.close()
        self.sock.close()


class BusNotReady(RuntimeError):
    pass


@contextlib.contextmanager
def transmitting(seconds: float = 60.0, allow_clear: bool = False, wait: float = 30.0):
    """Allow transmitting diagnostic requests for the duration of the block.

    UNO Q: a lease from canlinkd, which switches to normal mode only on a
    healthy bus and filters every frame; waits up to `wait` seconds for another
    process's lease. Other adapters: an exclusive lock between cx5diag processes.
    Yields the lease (None without canlinkd); long operations renew() it.
    """
    path = canlinkd_socket()
    if path is None:
        lockdir = os.environ.get("XDG_RUNTIME_DIR", "/tmp")
        with open(os.path.join(lockdir, f"cx5diag-{interface()}.lock"), "w") as f:
            deadline = time.monotonic() + wait
            while True:
                try:
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        raise BusNotReady("busy: another cx5diag process is transmitting") \
                            from None
                    time.sleep(0.05)
            yield None
        return
    lease = _Lease(path, seconds, allow_clear, wait)
    try:
        yield lease
    except BaseException:
        lease.close()
        raise
    revoked = lease.release()
    if revoked:
        raise RuntimeError(f"canlinkd stopped transmitting during the operation: {revoked}")


def health() -> dict:
    """Bus state and error counters."""
    path = canlinkd_socket()
    if path is not None:
        r = canlinkd({"cmd": "status"}, path)
        mcu = r["mcu"] or {}
        return {"interface": r["interface"], "adapter": "UNO Q canlink",
                "firmware": (r.get("hello") or {}).get("firmware"),
                "state": mcu.get("state"), "mode": mcu.get("mode"),
                "started": mcu.get("started"), "bitrate": mcu.get("bitrate"),
                "tec": mcu.get("tec"), "rec": mcu.get("rec"),
                "bus_errors": mcu.get("bus_errors"), "rx_frames": mcu.get("rx_frames"),
                "tx_frames": mcu.get("tx_frames"),
                "losses": {"controller_overrun": mcu.get("rx_overrun"),
                           "mcu_ring": mcu.get("rx_dropped"),
                           "link_bad_packets": r["daemon"]["link_rx_bad"],
                           "vcan_drops": r["daemon"]["vcan_drops"]},
                "host_watchdog_expired": mcu.get("host_lost"),
                "tx_guard_tripped": mcu.get("tx_guard"),
                "frames_blocked": r["daemon"].get("tx_blocked"),
                "ready_to_transmit": (r.get("tx") or {}).get("bus_not_ready") is None,
                "not_ready_because": (r.get("tx") or {}).get("bus_not_ready")}
    # A native SocketCAN adapter (e.g. the NUCLEO gs_usb): ask the kernel
    out = subprocess.run(["ip", "-details", "-statistics", "-json", "link", "show", "dev",
                          interface()], capture_output=True, text=True, check=True)
    link = json.loads(out.stdout)[0]
    info = link.get("linkinfo", {}).get("info_data", {})
    return {"interface": interface(), "adapter": link.get("linkinfo", {}).get("info_kind"),
            "operstate": link.get("operstate"), "state": info.get("state"),
            "bitrate": info.get("bittiming", {}).get("bitrate"),
            "berr_counter": info.get("berr_counter"),
            "rx_frames": link.get("stats64", {}).get("rx", {}).get("packets"),
            "tx_frames": link.get("stats64", {}).get("tx", {}).get("packets")}
