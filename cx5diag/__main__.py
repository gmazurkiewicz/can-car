# SPDX-License-Identifier: Apache-2.0
"""cx5diag command line: python3 -m cx5diag <command> (JSON output)."""

import argparse
import json
import sys

from . import api, obd2, safety, uds
from .isotp import IsoTpError


def main(argv=None):
    p = argparse.ArgumentParser(prog="cx5diag", description="Mazda CX-5 KF diagnostics")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("health", help="bus state and error counters")
    sub.add_parser("info", help="VIN, calibration IDs, OBD ECUs")
    sub.add_parser("status", help="MIL, DTC count, readiness monitors")
    sub.add_parser("dtc", help="OBD DTCs (stored, pending, permanent) of all OBD ECUs")
    sub.add_parser("pids", help="PIDs supported by the PCM")
    lv = sub.add_parser("live", help="live data, e.g. live rpm speed coolant_temp")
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
            RuntimeError, ValueError, OSError) as e:
        print(json.dumps({"error": str(e)}), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
