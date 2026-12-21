# SPDX-License-Identifier: Apache-2.0
"""High-level diagnostic operations returning JSON-ready dicts.

The single implementation behind both the cx5diag CLI and the MCP server
(agent/mcp_server.py): what an agent can do is exactly what is here.
"""

import os
import time

from . import bus, capture as cap, discovery, obd2, profile, uds
from .obd2 import Obd

PCM = 0x7E8

# Identification DIDs from ISO 14229-1 (0xF180-0xF19F); support varies per module
IDENTIFICATION_DIDS = {
    0xF187: "spare_part_number", 0xF188: "ecu_software_number", 0xF18A: "supplier_id",
    0xF18C: "serial_number", 0xF190: "vin", 0xF191: "ecu_hardware_number",
    0xF194: "supplier_software_number", 0xF195: "supplier_software_version",
}


class ApiError(Exception):
    pass


def _hex_or_text(data: bytes) -> dict:
    out = {"hex": data.hex(" ").upper()}
    text = data.rstrip(b"\x00 ").decode("ascii", "replace")
    if data and all(32 <= b < 127 for b in data.rstrip(b"\x00 ")):
        out["text"] = text
    return out


def bus_health() -> dict:
    return bus.health()


def vehicle_info() -> dict:
    iface = bus.interface()
    with bus.transmitting():
        ecus = obd2.find_ecus(iface)
        if not ecus:
            raise ApiError("no ECU answers OBD requests (ignition on? bus connected?)")
        info = {"obd_ecus": [f"0x{e:03X}" for e in ecus]}
        main = PCM if PCM in ecus else ecus[0]
        try:
            info["vin"] = Obd(iface, main).vin()
        except obd2.ObdError as e:
            info["vin_error"] = str(e)
        info["calibration_ids"] = {}
        for ecu in ecus:
            try:
                info["calibration_ids"][f"0x{ecu:03X}"] = Obd(iface, ecu).calibration_ids()
            except obd2.ObdError:
                pass
    return info


def obd_status(ecu: int = PCM) -> dict:
    with bus.transmitting():
        return Obd(bus.interface(), ecu).monitor_status()


def obd_dtcs() -> dict:
    iface = bus.interface()
    out = {}
    with bus.transmitting():
        for ecu in obd2.find_ecus(iface):
            o = Obd(iface, ecu)
            entry = {}
            for name, mode in (("stored", 0x03), ("pending", 0x07), ("permanent", 0x0A)):
                try:
                    entry[name] = o.dtcs(mode)
                except obd2.ObdError as e:
                    entry[name] = {"error": str(e)}
            out[f"0x{ecu:03X}"] = entry
    if not out:
        raise ApiError("no ECU answers OBD requests (ignition on? bus connected?)")
    return {"ecus": out}


def supported_pids(ecu: int = PCM) -> dict:
    with bus.transmitting():
        pids = Obd(bus.interface(), ecu).supported_pids()
    return {"ecu": f"0x{ecu:03X}", "supported": [f"{p:02X}" for p in pids],
            "decodable": [obd2.PIDS[p].name for p in pids if p in obd2.PIDS]}


def live_data(pids: list[str], samples: int = 1, interval: float = 0.5,
              ecu: int = PCM) -> dict:
    resolved = [obd2.resolve_pid(p) for p in pids]
    samples = max(1, min(samples, 120))
    o = Obd(bus.interface(), ecu)
    rows = []
    with bus.transmitting(seconds=samples * (interval + len(resolved)) + 30):
        for i in range(samples):
            t0 = time.monotonic()
            row = {"t": round(i * interval, 2)}
            for p in resolved:
                try:
                    r = o.read_pid(p)
                    row[p.name] = r["value"]
                except obd2.ObdError as e:
                    row[p.name] = None
                    row.setdefault("errors", []).append(str(e))
            rows.append(row)
            if i + 1 < samples:
                time.sleep(max(0.0, interval - (time.monotonic() - t0)))
    return {"ecu": f"0x{ecu:03X}", "units": {p.name: p.unit for p in resolved},
            "samples": rows}


def scan_modules(start: int = 0x700, end: int = 0x7F7, probe: str = "tester_present") -> dict:
    iface = bus.interface()
    with bus.transmitting(seconds=(end - start + 1) * 0.1 + 30):
        found = discovery.scan(iface, start, end, probe)
        obd = obd2.find_ecus(iface)
    prof = profile.load()
    profile.merge_scan(prof, "hs", found, obd)
    saved = profile.save(prof)
    return {"found": [{**m, "request_id": f"0x{m['request_id']:03X}",
                       "response_id": f"0x{m['response_id']:03X}",
                       "obd": m["response_id"] in obd} for m in found],
            "profile": saved}


def modules() -> dict:
    prof = profile.load()
    return {"profile": profile.path(), "vehicle": prof["vehicle"],
            "modules": {b: v.get("modules", {}) for b, v in prof["buses"].items()}}


def name_module(module: str, name: str, notes: str | None = None) -> dict:
    prof = profile.load()
    req, rsp, _ = profile.find_module(prof, module)
    mods = prof["buses"].setdefault("hs", {"modules": {}})["modules"]
    entry = mods.setdefault(f"0x{req:03X}", {"request_id": f"0x{req:03X}",
                                             "response_id": f"0x{rsp:03X}"})
    entry["name"] = name
    if notes is not None:
        entry["notes"] = notes
    profile.save(prof)
    return {"module": entry}


def _uds(module: str) -> tuple[uds.UdsClient, str]:
    req, rsp, name = profile.find_module(profile.load(), module)
    return uds.UdsClient(bus.interface(), req, rsp), name or f"0x{req:03X}"


def module_dtcs(module: str, status_mask: int = 0xFF) -> dict:
    with bus.transmitting():
        client, label = _uds(module)
        with client:
            try:
                result = client.read_dtcs(status_mask)
            except uds.UdsError as e:
                if e.nrc not in (0x11, 0x22, 0x7F):
                    raise
                client.session(0x03)  # some modules answer 0x19 only in the extended session
                try:
                    result = client.read_dtcs(status_mask)
                finally:
                    try:
                        client.session(0x01)  # do not leave the module waiting for S3
                    except uds.UdsError:
                        pass
    return {"module": label, **result}


def read_did(module: str, did: int) -> dict:
    with bus.transmitting():
        client, label = _uds(module)
        with client:
            data = client.read_did(did)
    return {"module": label, "did": f"{did:04X}", **_hex_or_text(data)}


def module_identification(module: str) -> dict:
    out = {}
    with bus.transmitting():
        client, label = _uds(module)
        with client:
            for did, name in IDENTIFICATION_DIDS.items():
                try:
                    out[name] = _hex_or_text(client.read_did(did))
                except uds.UdsError:
                    pass
    return {"module": label, "identification": out}


def capture(seconds: float = 5.0, ids: list[str] | None = None) -> dict:
    seconds = max(0.5, min(seconds, 300.0))
    path = os.path.join(profile.data_dir(), "captures",
                        time.strftime("capture-%Y%m%d-%H%M%S.log"))
    return cap.capture(bus.interface(), seconds, [int(i, 16) for i in ids] if ids else None,
                       path)


def clear_dtcs(target: str, confirm: bool = False) -> dict:
    """target 'obd' (OBD mode 04 to every OBD ECU) or a module (UDS 0x14 FFFFFF).

    Only the CLI calls this (cx5diag clear ... --yes): the MCP server has no
    such tool, so clearing always takes a person running the command.
    """
    if not confirm:
        raise ApiError("clearing DTCs needs confirmation (--yes)")
    with bus.transmitting(allow_clear=True):
        if target == "obd":
            iface = bus.interface()
            ecus = obd2.find_ecus(iface)
            for ecu in ecus:
                Obd(iface, ecu).clear_dtcs(confirmed=True)
            return {"cleared": [f"0x{e:03X}" for e in ecus]}
        client, label = _uds(target)
        with client:
            client.clear_dtcs(confirmed=True)
        return {"cleared": [label]}
