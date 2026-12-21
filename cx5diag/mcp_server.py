# SPDX-License-Identifier: Apache-2.0
"""MCP server exposing cx5diag as tools: python3 -m cx5diag.mcp_server

Speaks the MCP stdio transport (newline-delimited JSON-RPC 2.0) with the
standard library only, because the UNO Q image has no pip. Register it in
Claude Code on the PC with:

    claude mcp add cx5diag -- ssh unoq can-car/bin/cx5diag-mcp

Tools are cx5diag.api without clear_dtcs: erasing fault memory takes a
person running the CLI. The allow-list in cx5diag.safety applies to every
request, and canlinkd applies it again to every frame on the bus.
"""

import json
import sys
import traceback

from . import __version__, api, logs, obd2, pids, safety, uds
from .isotp import IsoTpError

PROTOCOL_VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")

INSTRUCTIONS = """\
Diagnostics for a Mazda CX-5 KF (2017) on the high-speed CAN bus (500 kbit/s, OBD pins 6/14).
Start with bus_health: state should be error-active and the bus must carry frames before
anything else makes sense. vehicle_info and obd_dtcs need the ignition on.
Modules are addressed by request ID ('0x7E0') or by a name stored with name_module.
The profile keeps what was learned about the car between sessions: after scan_modules,
identify modules (module_identification, read_did) and name them.
Engine: 2.0 SkyActiv-G, inline four, so bank 1 only: sensor 1 is the wide-band A/F sensor before
the catalyst (lambda_b1s1), sensor 2 the switching O2 sensor after it (o2_b1s2). For a sensor or
catalyst fault: obd_dtcs, freeze_frame, monitor_tests, then live_data @o2 warm at idle and
2500 rpm, then a recording (record_start @o2) of a drive, analyze_log.
Before the first request, bus_health must report ready_to_transmit; otherwise say why
(not_ready_because) and do not retry blindly. Only reading is possible. These tools cannot
clear DTCs: if clearing makes sense, record the DTCs and freeze frames first, then give the user
the command to run themselves: ssh unoq can-car/bin/cx5diag clear obd --yes (or a module ID
instead of obd)."""

_STR_LIST = {"type": "array", "items": {"type": "string"}}
_MODULE = {"type": "string", "description": "request ID such as '0x7E0', or a module name"}
_RO = {"readOnlyHint": True, "openWorldHint": True}

TOOLS = [
    ("bus_health", "Bus state, error counters, frame counts and losses of the CAN adapter.",
     {}, [], lambda a: api.bus_health(), _RO),
    ("vehicle_info", "VIN, calibration IDs and the ECUs that answer OBD-II requests.",
     {}, [], lambda a: api.vehicle_info(), _RO),
    ("obd_status", "MIL (check engine light), number of confirmed DTCs and readiness monitors.",
     {}, [], lambda a: api.obd_status(), _RO),
    ("obd_dtcs", "OBD-II DTCs (stored, pending, permanent) of every OBD ECU.",
     {}, [], lambda a: api.obd_dtcs(), _RO),
    ("supported_pids", "OBD-II mode 01 PIDs the engine ECU supports, and which have decoders.",
     {}, [], lambda a: api.supported_pids(), _RO),
    ("live_data", "Sample OBD-II PIDs from the engine ECU, several per request. Items: PID "
     "names (" + ", ".join(pids.PID_BY_NAME) + "), hex PID numbers, or groups " +
     ", ".join("@" + g for g in pids.GROUPS) + " (only PIDs the ECU supports). Multi-value "
     "PIDs give name.field, e.g. o2_b1s2.voltage. For more than a minute use record_start.",
     {"pids": {**_STR_LIST, "description": "names, hex numbers or @groups"},
      "samples": {"type": "integer", "minimum": 1, "maximum": 600, "default": 1},
      "interval": {"type": "number", "minimum": 0.05, "default": 0.5,
                   "description": "seconds between samples"}},
     ["pids"], lambda a: api.live_data(a["pids"], a.get("samples", 1), a.get("interval", 0.5)),
     _RO),
    ("freeze_frame", "OBD mode 02: the DTC that stored the freeze frame and the engine "
     "conditions at that moment (load, rpm, temperatures, fuel trims, loop status).",
     {}, [], lambda a: api.freeze_frame(), _RO),
    ("monitor_tests", "OBD mode 06: on-board monitor test results with limits: O2 sensor "
     "response and voltages, O2 heaters, catalyst efficiency, misfire, EVAP. passed and "
     "margin_pct show how close each test is to its limit. Tests from 0x80 are Mazda-specific.",
     {"only_failed": {"type": "boolean", "default": False}},
     [], lambda a: api.monitor_tests(only_failed=a.get("only_failed", False)), _RO),
    ("record_start", "Start recording PIDs to a CSV file in the background (e.g. during a "
     "test drive). Holds the transmit lease: other tools that send requests wait until it "
     "ends; bus_health and capture still work.",
     {"pids": {**_STR_LIST, "description": "names, hex numbers or @groups, e.g. ['@o2']"},
      "seconds": {"type": "number", "minimum": 5, "maximum": 7200, "default": 600},
      "rate": {"type": "number", "minimum": 0.2, "maximum": 50, "default": 5,
               "description": "samples per second"},
      "note": {"type": "string", "description": "conditions, e.g. 'warm, city driving'"}},
     ["pids"], lambda a: api.record_start(a["pids"], a.get("seconds", 600), a.get("rate", 5),
                                         a.get("note", "")),
     {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": True}),
    ("record_status", "State of the current or last recording, with its latest values.",
     {}, [], lambda a: api.record_status(), {"readOnlyHint": True}),
    ("record_stop", "Stop the running recording.",
     {}, [], lambda a: api.record_stop(), {"readOnlyHint": False, "destructiveHint": False}),
    ("list_logs", "Recorded drive logs.", {}, [], lambda a: api.list_logs(),
     {"readOnlyHint": True}),
    ("analyze_log", "Statistics of a drive log per column (all rows and closed loop only), "
     "switching activity of narrow-band O2 sensors (crossings of 0.45 V, % rich), and "
     "optionally a downsampled series of chosen columns.",
     {"file": {"type": "string"}, "columns": {**_STR_LIST},
      "points": {"type": "integer", "minimum": 0, "maximum": 500, "default": 0,
                 "description": "points of downsampled series to return (0: none)"}},
     ["file"], lambda a: api.analyze_log(a["file"], a.get("columns"), a.get("points", 0)),
     {"readOnlyHint": True}),
    ("scan_modules", "Find diagnostic modules by probing 11-bit request IDs with "
     "TesterPresent; stores them in the vehicle profile. Takes ~15 s for the full range.",
     {"start": {"type": "string", "default": "0x700"}, "end": {"type": "string",
                                                               "default": "0x7F7"}},
     [], lambda a: api.scan_modules(int(a.get("start", "0x700"), 16),
                                    int(a.get("end", "0x7F7"), 16)),
     {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": True}),
    ("modules", "Modules known in the vehicle profile, with names and notes.",
     {}, [], lambda a: api.modules(), {"readOnlyHint": True}),
    ("name_module", "Name a module in the vehicle profile (e.g. 'PCM', 'ABS'), with notes.",
     {"module": _MODULE, "name": {"type": "string"}, "notes": {"type": "string"}},
     ["module", "name"], lambda a: api.name_module(a["module"], a["name"], a.get("notes")),
     {"readOnlyHint": False, "destructiveHint": False}),
    ("module_dtcs", "UDS DTCs of one module with status bits (ReadDTCInformation 19 02).",
     {"module": _MODULE, "status_mask": {"type": "string", "default": "FF"}},
     ["module"], lambda a: api.module_dtcs(a["module"], int(a.get("status_mask", "FF"), 16)),
     _RO),
    ("module_identification", "Standard identification DIDs (F187-F195) of one module.",
     {"module": _MODULE}, ["module"], lambda a: api.module_identification(a["module"]), _RO),
    ("read_did", "Read one UDS data identifier from a module.",
     {"module": _MODULE, "did": {"type": "string", "description": "hex, e.g. 'F190'"}},
     ["module", "did"], lambda a: api.read_did(a["module"], int(a["did"], 16)), _RO),
    ("capture", "Record bus traffic for some seconds (saved as a candump log) and "
     "summarize it per CAN ID: rate, last data, bytes that change.",
     {"seconds": {"type": "number", "minimum": 0.5, "maximum": 300, "default": 5},
      "ids": {**_STR_LIST, "description": "hex CAN IDs to keep (default all)"}},
     [], lambda a: api.capture(a.get("seconds", 5), a.get("ids")), _RO),
]
_BY_NAME = {t[0]: t for t in TOOLS}
_EXPECTED = (api.ApiError, obd2.ObdError, uds.UdsError, safety.SafetyError, IsoTpError,
             pids.PidError, logs.LogError,
             RuntimeError, ValueError, KeyError, OSError)


def _tool_list() -> list[dict]:
    return [{"name": name, "description": desc, "annotations": ann,
             "inputSchema": {"type": "object", "properties": props, "required": req,
                             "additionalProperties": False}}
            for name, desc, props, req, _fn, ann in TOOLS]


def _call(name: str, args: dict) -> dict:
    tool = _BY_NAME.get(name)
    if tool is None:
        raise LookupError(name)
    try:
        result = tool[4](args or {})
        return {"content": [{"type": "text",
                             "text": json.dumps(result, indent=1, ensure_ascii=False)}]}
    except _EXPECTED as e:
        return {"content": [{"type": "text", "text": f"{type(e).__name__}: {e}"}],
                "isError": True}


def handle(msg: dict) -> dict | None:
    method, mid = msg.get("method"), msg.get("id")
    if mid is None:
        return None  # notification (initialized, cancelled, ...)
    try:
        if method == "initialize":
            asked = msg.get("params", {}).get("protocolVersion")
            result = {"protocolVersion": asked if asked in PROTOCOL_VERSIONS
                      else PROTOCOL_VERSIONS[0],
                      "capabilities": {"tools": {}},
                      "serverInfo": {"name": "cx5diag", "version": __version__},
                      "instructions": INSTRUCTIONS}
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": _tool_list()}
        elif method == "tools/call":
            p = msg.get("params", {})
            try:
                result = _call(p.get("name"), p.get("arguments"))
            except LookupError:
                return {"jsonrpc": "2.0", "id": mid,
                        "error": {"code": -32602, "message": f"unknown tool {p.get('name')}"}}
        else:
            return {"jsonrpc": "2.0", "id": mid,
                    "error": {"code": -32601, "message": f"method not found: {method}"}}
    except Exception as e:  # a bug: report it instead of dying
        traceback.print_exc(file=sys.stderr)
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32603, "message": str(e)}}
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def main():
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            reply = {"jsonrpc": "2.0", "id": None,
                     "error": {"code": -32700, "message": "parse error"}}
        else:
            reply = handle(msg)
        if reply is not None:
            sys.stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
