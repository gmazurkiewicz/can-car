# SPDX-License-Identifier: Apache-2.0
"""The vehicle profile: what discovery and diagnostic sessions learned about the car.

Stored as JSON in $CX5DIAG_DATA/profiles/ (default: data/ next to this package).
On the UNO Q that is ~/can-car/data, which deployments never overwrite; pull it
back into the repository with scripts/unoq-pull.sh.
"""

import json
import os
import time

DEFAULT_NAME = "cx5-kf-2017"


def data_dir() -> str:
    default = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
    return os.environ.get("CX5DIAG_DATA", default)


def path(name: str = DEFAULT_NAME) -> str:
    return os.path.join(data_dir(), "profiles", f"{name}.json")


def load(name: str = DEFAULT_NAME) -> dict:
    try:
        with open(path(name)) as f:
            return json.load(f)
    except FileNotFoundError:
        return {"vehicle": {"make": "Mazda", "model": "CX-5", "generation": "KF", "year": 2017},
                "buses": {"hs": {"bitrate": 500000, "modules": {}}}}


def save(profile: dict, name: str = DEFAULT_NAME) -> str:
    p = path(name)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w") as f:
        json.dump(profile, f, indent=2, ensure_ascii=False, sort_keys=True)
        f.write("\n")
    os.replace(tmp, p)
    return p


def _today() -> str:
    return time.strftime("%Y-%m-%d")


def merge_scan(profile: dict, bus: str, found: list[dict], obd_responses: list[int]) -> None:
    modules = profile["buses"].setdefault(bus, {"modules": {}})["modules"]
    for m in found:
        key = f"0x{m['request_id']:03X}"
        entry = modules.setdefault(key, {"first_seen": _today()})
        entry.update(request_id=key, response_id=f"0x{m['response_id']:03X}",
                     last_seen=_today())
        entry["obd"] = m["response_id"] in obd_responses
        entry.setdefault("name", None)


def find_module(profile: dict, module: str) -> tuple[int, int, str | None]:
    """A module by name or request ID ('0x7E0', '7E0') -> (request id, response id, name)."""
    for bus in profile["buses"].values():
        for key, m in bus.get("modules", {}).items():
            if m.get("name") and m["name"].lower() == module.lower():
                return int(key, 16), int(m["response_id"], 16), m["name"]
    req = int(module, 16)
    for bus in profile["buses"].values():
        m = bus.get("modules", {}).get(f"0x{req:03X}")
        if m:
            return req, int(m["response_id"], 16), m.get("name")
    return req, req + 8, None
