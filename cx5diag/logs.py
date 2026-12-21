# SPDX-License-Identifier: Apache-2.0
"""Start, watch and analyze drive recordings (cx5diag.logger)."""

import csv
import json
import math
import os
import signal
import subprocess
import sys
import time

from .logger import logs_dir, state_path

NARROWBAND_SWITCH_V = 0.45  # switching O2 sensor: rich above, lean below


class LogError(Exception):
    pass


def _state() -> dict | None:
    try:
        with open(state_path()) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def status() -> dict:
    st = _state()
    if st is None:
        return {"state": "none"}
    if st["state"] in ("starting", "recording") and not _alive(st["pid"]):
        st["state"] = "died"
    path = os.path.join(logs_dir(), st["file"])
    if os.path.exists(path):
        with open(path) as f:
            lines = f.readlines()
        st["rows"] = max(0, len(lines) - 1)
        if len(lines) > 1:
            head = next(csv.reader([lines[0]]))
            last = next(csv.reader([lines[-1]]))
            st["last"] = dict(zip(head, last))
    st["elapsed_s"] = round((st.get("ended") or time.time()) - st["started"], 1)
    return st


def start(items: list[str], seconds: float, rate: float, note: str = "") -> dict:
    st = status()
    if st["state"] in ("starting", "recording"):
        raise LogError(f"already recording {st['file']} (pid {st['pid']})")
    seconds = max(5.0, min(seconds, 7200.0))
    os.makedirs(logs_dir(), exist_ok=True)
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    proc = subprocess.Popen(
        [sys.executable, "-m", "cx5diag.logger", "--pids", *items, "--rate", str(rate),
         "--seconds", str(seconds), "--note", note],
        cwd=root, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
        stderr=open(os.path.join(logs_dir(), "logger.err"), "w"), start_new_session=True)
    deadline = time.monotonic() + 45  # the lease may wait for another operation
    while time.monotonic() < deadline:
        time.sleep(0.2)
        st = _state()
        if st and st.get("pid") == proc.pid and st["state"] != "starting":
            if st["state"] == "failed":
                raise LogError(st.get("error", "logger failed"))
            return status()
        if proc.poll() is not None:
            st = _state() or {}
            raise LogError(st.get("error") or f"logger exited with {proc.returncode}")
    return status()


def stop() -> dict:
    st = _state()
    if st is None or st["state"] not in ("starting", "recording") or not _alive(st["pid"]):
        raise LogError("no recording is running")
    os.kill(st["pid"], signal.SIGTERM)
    for _ in range(50):
        time.sleep(0.1)
        if not _alive(st["pid"]):
            break
    return status()


def list_logs() -> dict:
    d = logs_dir()
    files = sorted(f for f in os.listdir(d) if f.endswith(".csv")) if os.path.isdir(d) else []
    out = []
    for f in files:
        with open(os.path.join(d, f)) as fh:
            head = fh.readline().strip().split(",")
            rows = sum(1 for _ in fh)
        out.append({"file": f, "rows": rows, "columns": head[1:]})
    return {"dir": d, "logs": out}


def _num(s: str):
    try:
        return float(s)
    except ValueError:
        return None


def _pctl(sorted_vals: list[float], q: float) -> float:
    i = (len(sorted_vals) - 1) * q
    lo, hi = math.floor(i), math.ceil(i)
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (i - lo)


def analyze(name: str, columns: list[str] | None = None, points: int = 0) -> dict:
    """Statistics per column; switching-sensor activity; optional downsampled series.

    Columns are also summarized over closed-loop rows only when fuel_system was
    recorded, because open loop (cold start, full load, fuel cut) is expected
    to look different.
    """
    path = os.path.join(logs_dir(), os.path.basename(name))
    if not os.path.exists(path):
        raise LogError(f"no log {name} in {logs_dir()}")
    with open(path) as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise LogError(f"{name} has no rows")
    cols = [c for c in rows[0] if c != "t"]
    if columns:
        missing = [c for c in columns if c not in cols]
        if missing:
            raise LogError(f"no column(s) {', '.join(missing)}; columns: {', '.join(cols)}")
        cols = columns
    t = [float(r["t"]) for r in rows]
    duration = t[-1] - t[0] if len(t) > 1 else 0.0
    closed = None
    if "fuel_system" in rows[0]:
        closed = [r["fuel_system"] == "closed loop" for r in rows]

    def stats(vals: list[float]) -> dict:
        v = sorted(vals)
        return {"n": len(v), "min": v[0], "p5": round(_pctl(v, 0.05), 4),
                "median": round(_pctl(v, 0.5), 4), "p95": round(_pctl(v, 0.95), 4),
                "max": v[-1], "mean": round(sum(v) / len(v), 4)}

    out = {"file": name, "rows": len(rows), "duration_s": round(duration, 1),
           "sample_rate_hz": round((len(rows) - 1) / duration, 2) if duration else None,
           "columns": {}}
    if closed is not None:
        out["closed_loop_pct"] = round(100 * sum(closed) / len(closed), 1)
    for c in cols:
        nums = [_num(r[c]) for r in rows]
        vals = [v for v in nums if v is not None]
        if not vals:
            texts = {}
            for r in rows:
                texts[r[c]] = texts.get(r[c], 0) + 1
            out["columns"][c] = {"values": {k or "(none)": n for k, n in texts.items()}}
            continue
        entry = {"all": stats(vals)}
        if closed is not None:
            cl = [v for v, ok in zip(nums, closed) if ok and v is not None]
            if cl:
                entry["closed_loop"] = stats(cl)
        if c.startswith("o2_") and c.endswith(".voltage"):
            entry["switching"] = _switching(t, nums, closed)
        out["columns"][c] = entry
    if points > 0:
        step = max(1, len(rows) // points)
        out["series"] = {"t": t[::step], **{c: [_num(r[c]) for r in rows[::step]] for c in cols}}
    return out


def _switching(t: list[float], volts: list, closed: list | None) -> dict:
    """Crossings of 0.45 V by a switching sensor (in closed loop if known).

    Behind the catalyst a healthy sensor switches slowly and stays mostly rich
    (around 0.6-0.8 V); switching as fast as the front sensor suggests a worn
    catalyst; stuck high, low or flat suggests a sensor, heater or wiring fault.
    """
    side, crossings, rich, n, span = None, 0, 0, 0, 0.0
    prev_t = None
    for i, v in enumerate(volts):
        if v is None or (closed is not None and not closed[i]):
            prev_t = None
            continue
        if prev_t is not None:
            span += t[i] - prev_t
        prev_t = t[i]
        n += 1
        s = v > NARROWBAND_SWITCH_V
        rich += s
        if side is not None and s != side:
            crossings += 1
        side = s
    if n == 0:
        return {"samples": 0}
    return {"samples": n, "crossings": crossings,
            "crossings_per_min": round(crossings * 60 / span, 1) if span else None,
            "rich_pct": round(100 * rich / n, 1),
            "basis": "closed loop" if closed is not None else "all rows"}
