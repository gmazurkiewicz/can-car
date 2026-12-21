# SPDX-License-Identifier: Apache-2.0
"""Tests against the simulated car (cx5diag.sim) on a virtual CAN interface.

Needs vcan and can-isotp. Run through cx5diag/tests/run.sh, which creates a
private network namespace with its own can0 (no root needed).
"""

import os
import tempfile
import threading
import unittest

from cx5diag import api, safety, sim, uds
from cx5diag.isotp import IsoTp

IFACE = os.environ.setdefault("CX5DIAG_INTERFACE", "can0")


def setUpModule():
    global _stop, _tmp, _ecus
    os.environ["CANLINK_SOCKET"] = ""  # never touch a real canlinkd
    _tmp = tempfile.TemporaryDirectory()
    os.environ["CX5DIAG_DATA"] = _tmp.name
    _stop = threading.Event()
    _ecus = sim.run(IFACE, _stop)


def tearDownModule():
    _stop.set()
    _tmp.cleanup()


class TestObd(unittest.TestCase):
    def test_info(self):
        info = api.vehicle_info()
        self.assertEqual(info["obd_ecus"], ["0x7E8", "0x7E9"])
        self.assertEqual(info["vin"], sim.VIN.decode())
        self.assertEqual(info["calibration_ids"]["0x7E8"], ["SIMCAL-PCM-0001"])

    def test_status(self):
        s = api.obd_status()
        self.assertTrue(s["mil_on"])
        self.assertEqual(s["dtc_count"], 2)

    def test_pids(self):
        r = api.supported_pids()
        self.assertIn("0C", r["supported"])
        self.assertIn("rpm", r["decodable"])

    def test_live(self):
        r = api.live_data(["rpm", "coolant_temp", "module_voltage"], samples=2, interval=0.1)
        self.assertEqual(len(r["samples"]), 2)
        self.assertEqual(r["samples"][0]["coolant_temp"], 90)
        self.assertEqual(r["samples"][0]["module_voltage"], 14.1)
        self.assertGreaterEqual(r["samples"][0]["rpm"], 800)

    def test_dtcs(self):
        r = api.obd_dtcs()["ecus"]["0x7E8"]
        self.assertEqual([d["code"] for d in r["stored"]], ["P0301", "P0420"])
        self.assertEqual([d["code"] for d in r["pending"]], ["P0171"])
        self.assertEqual(r["permanent"], [])


class TestUds(unittest.TestCase):
    def test_scan_and_profile(self):
        r = api.scan_modules(0x720, 0x7EF)  # the full default range takes ~14 s
        found = {m["request_id"]: m for m in r["found"]}
        self.assertEqual(sorted(found), ["0x726", "0x760", "0x7E0", "0x7E1"])
        self.assertTrue(found["0x7E0"]["obd"])
        self.assertFalse(found["0x760"]["obd"])
        api.name_module("0x760", "ABS", "simulated")
        self.assertEqual(api.modules()["modules"]["hs"]["0x760"]["name"], "ABS")
        self.assertEqual(api.module_dtcs("abs")["dtcs"][0]["code"], "C0035-00")

    def test_response_pending(self):
        r = api.module_dtcs("0x760")
        self.assertEqual(r["dtcs"][0]["status_bits"], ["test_failed", "confirmed"])

    def test_extended_session_fallback(self):
        r = api.module_dtcs("0x726")
        self.assertEqual(r["dtcs"][0]["code"], "B1001-13")

    def test_identification(self):
        r = api.module_identification("0x726")["identification"]
        self.assertEqual(r["spare_part_number"]["text"], "SIMPART-BODY")
        self.assertEqual(api.read_did("0x7E0", 0xF190)["text"], sim.VIN.decode())

    def test_nrc(self):
        with self.assertRaises(uds.UdsError) as e:
            api.read_did("0x7E0", 0x1234)
        self.assertEqual(e.exception.nrc, 0x31)

    def test_safety_in_transport(self):
        with IsoTp(IFACE, 0x7E0, 0x7E8) as ch:
            with self.assertRaises(safety.SafetyError):
                ch.send(bytes([0x2E, 0xF1, 0x90, 0x00]))
            with self.assertRaises(safety.SafetyError):
                ch.send(bytes([0x11, 0x01]))

    def test_mcp_has_no_clear(self):
        from cx5diag import mcp_server
        self.assertNotIn("clear_dtcs", [t["name"] for t in mcp_server._tool_list()])

    def test_session_restored_after_failure(self):
        body = _ecus["sim-body"]
        body.reject_in_extended = True
        try:
            with self.assertRaises(uds.UdsError) as e:
                api.module_dtcs("0x726")
            self.assertEqual(e.exception.nrc, 0x22)
        finally:
            body.reject_in_extended = False
        self.assertEqual(body.session, 0x01)

    def test_clear_needs_confirm(self):
        with self.assertRaises(api.ApiError):
            api.clear_dtcs("0x726")
        body = _ecus["sim-body"]
        saved = list(body.dtcs)
        try:
            api.clear_dtcs("0x726", confirm=True)
            self.assertEqual(api.module_dtcs("0x726")["dtcs"], [])
        finally:
            body.dtcs = saved


class TestCapture(unittest.TestCase):
    def test_capture(self):
        t = threading.Thread(target=lambda: [api.obd_status() for _ in range(3)])
        t.start()
        r = api.capture(1.0)
        t.join()
        ids = {e["id"] for e in r["by_id"]}
        self.assertTrue({"7DF", "7E8"} & ids or {"7E0", "7E8"} <= ids, ids)
        self.assertTrue(os.path.exists(r["file"]))


if __name__ == "__main__":
    unittest.main()
