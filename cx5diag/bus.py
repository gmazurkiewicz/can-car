# SPDX-License-Identifier: Apache-2.0
"""The SocketCAN interface and, on the UNO Q, canlinkd's controller mode.

On the UNO Q, canlinkd keeps the controller in listen-only mode: it never
acknowledges or transmits on the car's bus. Diagnostic requests run inside
transmitting(), which switches to normal mode for the duration and back.
With any other adapter (no canlinkd socket) transmitting() changes nothing.
"""

import contextlib
import glob
import json
import os
import socket
import subprocess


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


@contextlib.contextmanager
def transmitting():
    """Allow transmitting for the duration of the block (UNO Q: normal mode)."""
    path = canlinkd_socket()
    if path is None:
        yield
        return
    mode = canlinkd({"cmd": "status"}, path)["desired"]["mode"]
    if mode != "listen":
        yield  # already normal, or loopback for tests
        return
    canlinkd({"cmd": "config", "mode": "normal"}, path)
    try:
        yield
    finally:
        canlinkd({"cmd": "config", "mode": "listen"}, path)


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
                "host_watchdog_expired": mcu.get("host_lost")}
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
