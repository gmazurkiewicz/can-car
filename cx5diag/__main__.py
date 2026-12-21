# SPDX-License-Identifier: Apache-2.0
"""cx5diag command line: python3 -m cx5diag <command> (JSON output)."""

import argparse
import json
import sys

from . import api, logs, obd2, pids, safety, uds
from .isotp import IsoTpError


def main(argv=None):
    p = argparse.ArgumentParser(prog="cx5diag", description="Mazda CX-5 KF diagnostics")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("health", help="bus state and error counters")
    sub.add_parser("info", help="VIN, calibration IDs, OBD ECUs")
    sub.add_parser("status", help="MIL, DTC count, readiness monitors")
    sub.add_parser("dtc", help="OBD DTCs (stored, pending, permanent) of all OBD ECUs")
    sub.add_parser("pids", help="PIDs supported by the PCM")
    sub.add_parser("freeze", help="freeze frame (OBD mode 02)")
    mt = sub.add_parser("tests", help="monitor test results (OBD mode 06)")
    mt.add_argument("--failed", action="store_true", help="only failed tests")
    rs = sub.add_parser("record", help="record PIDs in the background, e.g. record @o2 -s 900")
    rs.add_argument("pids", nargs="+")
    rs.add_argument("-s", "--seconds", type=float, default=600)
    rs.add_argument("-r", "--rate", type=float, default=5)
    rs.add_argument("--note", default="")
    sub.add_parser("record-status", help="state of the current recording")
    sub.add_parser("record-stop", help="stop the current recording")
    sub.add_parser("logs", help="list drive logs")
    an = sub.add_parser("analyze", help="analyze a drive log")
    an.add_argument("file")
    an.add_argument("columns", nargs="*")
    an.add_argument("--points", type=int, default=0)
    lv = sub.add_parser("live", help="live data, e.g. live rpm coolant_temp @o2")
    lv.add_argument("pids", nargs="+")
    lv.add_argument("-n", "--samples", type=int, default=1)
    lv.add_argument("-i", "--interval", type=float, default=0.5)
    sc = sub.add_parser("scan", help="find diagnostic modules (writes the profile)")
    sc.add_argument("--start", type=lambda x: int(x, 16), default=0x700)
    sc.add_argument("--end", type=lambda x: int(x, 16), default=0x7F7)
    sc.add_argument("--probe", choices=["tester_present", "default_session"],
                    default="tester_present")
    sub.add_parser("modules", help="modules in the vehicle profile")
    nm = sub.add_parser("name", help="name a module in the profile")
    nm.add_argument("module")
    nm.add_argument("name")
    nm.add_argument("--notes")
    md = sub.add_parser("mdtc", help="UDS DTCs of one module")
    md.add_argument("module")
    md.add_argument("--mask", type=lambda x: int(x, 16), default=0xFF)
    mi = sub.add_parser("ident", help="UDS identification DIDs of one module")
    mi.add_argument("module")
    rd = sub.add_parser("did", help="read one UDS DID")
    rd.add_argument("module")
    rd.add_argument("did", type=lambda x: int(x, 16))
    cp = sub.add_parser("capture", help="record bus traffic")
    cp.add_argument("seconds", type=float)
    cp.add_argument("ids", nargs="*", help="hex CAN IDs to keep (default: all)")
    cl = sub.add_parser("clear", help="clear DTCs: 'obd' or a module")
    cl.add_argument("target")
    cl.add_argument("--yes", action="store_true", help="confirm")
    a = p.parse_args(argv)

    calls = {
        "health": lambda: api.bus_health(),
        "info": lambda: api.vehicle_info(),
        "status": lambda: api.obd_status(),
        "dtc": lambda: api.obd_dtcs(),
        "pids": lambda: api.supported_pids(),
        "live": lambda: api.live_data(a.pids, a.samples, a.interval),
        "freeze": lambda: api.freeze_frame(),
        "tests": lambda: api.monitor_tests(only_failed=a.failed),
        "record": lambda: api.record_start(a.pids, a.seconds, a.rate, a.note),
        "record-status": lambda: api.record_status(),
        "record-stop": lambda: api.record_stop(),
        "logs": lambda: api.list_logs(),
        "analyze": lambda: api.analyze_log(a.file, a.columns or None, a.points),
        "scan": lambda: api.scan_modules(a.start, a.end, a.probe),
        "modules": lambda: api.modules(),
        "name": lambda: api.name_module(a.module, a.name, a.notes),
        "mdtc": lambda: api.module_dtcs(a.module, a.mask),
        "ident": lambda: api.module_identification(a.module),
        "did": lambda: api.read_did(a.module, a.did),
        "capture": lambda: api.capture(a.seconds, a.ids),
        "clear": lambda: api.clear_dtcs(a.target, a.yes),
    }
    try:
        result = calls[a.cmd]()
    except (api.ApiError, obd2.ObdError, uds.UdsError, safety.SafetyError, IsoTpError,
            pids.PidError, logs.LogError,
            RuntimeError, ValueError, OSError) as e:
        print(json.dumps({"error": str(e)}), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
