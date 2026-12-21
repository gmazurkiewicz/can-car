# SPDX-License-Identifier: Apache-2.0
"""MCP server exposing cx5diag as tools: python3 -m cx5diag.mcp_server

Speaks the MCP stdio transport (newline-delimited JSON-RPC 2.0) with the
standard library only, because the UNO Q image has no pip. Register it in
Claude Code on the PC with:

    claude mcp add cx5diag -- ssh unoq can-car/bin/cx5diag-mcp

Tools are exactly cx5diag.api; the allow-list in cx5diag.safety applies to
every request, so the agent cannot write, reset, unlock or flash an ECU.
"""

import json
import sys
import traceback

from . import __version__, api, obd2, safety, uds
from .isotp import IsoTpError

PROTOCOL_VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")

INSTRUCTIONS = """\
Diagnostics for a Mazda CX-5 KF (2017) on the high-speed CAN bus (500 kbit/s, OBD pins 6/14).
Start with bus_health: state should be error-active and the bus must carry frames before
anything else makes sense. vehicle_info and obd_dtcs need the ignition on.
Modules are addressed by request ID ('0x7E0') or by a name stored with name_module.
The profile keeps what was learned about the car between sessions: after scan_modules,
identify modules (module_identification, read_did) and name them.
Only reading is possible. clear_dtcs erases fault memory and freeze frames: call it with
confirm=true only after the user explicitly agreed, and record the DTCs first."""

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
    ("live_data", "Sample OBD-II PIDs. Names: " + ", ".join(obd2.PID_BY_NAME) +
     "; or hex PID numbers.",
     {"pids": {**_STR_LIST, "description": "PID names or hex numbers"},
      "samples": {"type": "integer", "minimum": 1, "maximum": 120, "default": 1},
      "interval": {"type": "number", "minimum": 0.1, "default": 0.5,
                   "description": "seconds between samples"}},
     ["pids"], lambda a: api.live_data(a["pids"], a.get("samples", 1), a.get("interval", 0.5)),
     _RO),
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
    ("clear_dtcs", "Erase DTCs and freeze frames: target 'obd' (all OBD ECUs) or one module. "
     "Irreversible. Only with confirm=true after the user explicitly agreed.",
     {"target": {"type": "string"}, "confirm": {"type": "boolean", "default": False}},
     ["target"], lambda a: api.clear_dtcs(a["target"], a.get("confirm", False)),
     {"readOnlyHint": False, "destructiveHint": True, "idempotentHint": True}),
]
_BY_NAME = {t[0]: t for t in TOOLS}
_EXPECTED = (api.ApiError, obd2.ObdError, uds.UdsError, safety.SafetyError, IsoTpError,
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
