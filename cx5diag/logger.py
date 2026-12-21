# SPDX-License-Identifier: Apache-2.0
"""Record OBD-II PIDs to a CSV file, in the background during a drive.

    python3 -m cx5diag.logger --pids @o2 rpm --rate 5 --seconds 1200

Normally started through cx5diag.api.record_start(). The process holds
canlinkd's transmit lease for the whole recording and renews it every 20 s,
so a hung logger loses it within a minute and a killed one at once.
State goes to data/logs/current.json; analysis in cx5diag.logs.
"""

import argparse
import csv
import json
import os
import signal
import sys
import time

from . import bus, pids
from .obd2 import Obd, ObdError
from .profile import data_dir

LEASE_S = 60.0
RENEW_S = 20.0


def logs_dir() -> str:
    return os.path.join(data_dir(), "logs")


def state_path() -> str:
    return os.path.join(logs_dir(), "current.json")


def write_state(state: dict) -> None:
    tmp = state_path() + ".tmp"
    with open(tmp, "w") as f:
        json.dump(state, f, ensure_ascii=False)
    os.replace(tmp, state_path())


def _stop(*_):
    raise SystemExit(0)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--pids", nargs="+", required=True, help="names, hex PIDs or @groups")
    p.add_argument("--rate", type=float, default=5.0, help="samples per second")
    p.add_argument("--seconds", type=float, default=600.0)
    p.add_argument("--ecu", type=lambda x: int(x, 16), default=0x7E8)
    p.add_argument("--note", default="")
    a = p.parse_args(argv)

    signal.signal(signal.SIGTERM, _stop)
    os.makedirs(logs_dir(), exist_ok=True)
    name = time.strftime("drive-%Y%m%d-%H%M%S.csv")
    state = {"pid": os.getpid(), "file": name, "state": "starting", "started": time.time(),
             "seconds": a.seconds, "rate": a.rate, "note": a.note, "requested": a.pids}
    write_state(state)
    rows = 0
    try:
        with bus.transmitting(seconds=LEASE_S) as lease, Obd(bus.interface(), a.ecu) as obd:
            supported = obd.supported_pids()
            chosen = pids.expand(a.pids, supported)
            if not chosen:
                raise ObdError("none of the requested PIDs is supported by the ECU")
            units: dict = {}
            for c in chosen:
                units.update(c.units())
            state.update(state="recording", columns=list(units), units=units,
                         unsupported=[c.name for c in chosen if c.pid not in supported])
            write_state(state)
            period = 1.0 / max(0.1, min(a.rate, 50.0))
            t0 = next_renew = time.monotonic()
            next_renew += RENEW_S
            with open(os.path.join(logs_dir(), name), "w", newline="") as f:
                w = csv.writer(f)
                w.writerow(["t", *units])
                while (now := time.monotonic()) - t0 < a.seconds:
                    values, _errors = obd.read_pids(chosen)
                    w.writerow([f"{now - t0:.2f}", *(_cell(values.get(k)) for k in units)])
                    rows += 1
                    if rows % 10 == 0:
                        f.flush()
                    if lease is not None and now >= next_renew:
                        lease.renew(LEASE_S)
                        next_renew = now + RENEW_S
                    time.sleep(max(0.0, period - (time.monotonic() - now)))
        state.update(state="finished", rows=rows, ended=time.time())
    except SystemExit:
        state.update(state="stopped", rows=rows, ended=time.time())
    except Exception as e:  # noqa: BLE001 - reported through the state file
        state.update(state="failed", error=f"{type(e).__name__}: {e}", rows=rows,
                     ended=time.time())
    write_state(state)
    return 0 if state["state"] in ("finished", "stopped") else 1


def _cell(v):
    if v is None:
        return ""
    if isinstance(v, list):
        return " ".join(map(str, v))
    return v


if __name__ == "__main__":
    sys.exit(main())
