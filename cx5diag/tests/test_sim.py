# SPDX-License-Identifier: Apache-2.0
"""Tests against the simulated car (cx5diag.sim) on a virtual CAN interface.

Needs vcan and can-isotp. Run through cx5diag/tests/run.sh, which creates a
private network namespace with its own can0 (no root needed).
"""

import os
import tempfile
import threading
import time
import unittest

from cx5diag import api, obd2, pids, safety, sim, uds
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

    def test_live_o2_group(self):
        r = api.live_data(["@o2"], samples=3, interval=0.1)
        row = r["samples"][-1]
        self.assertIn("o2_b1s2.voltage", row)
        self.assertAlmostEqual(row["lambda_b1s1.lambda"], 1.0, delta=0.03)
        self.assertEqual(row["fuel_system"], "closed loop")
        self.assertEqual(r["units"]["o2_b1s2.voltage"], "V")
        self.assertNotIn("errors", row)

    def test_multi_pid_requests(self):
        chosen = [pids.resolve(n) for n in ("rpm", "coolant_temp", "o2_b1s2", "maf",
                                            "lambda_b1s1", "commanded_lambda", "fuel_level",
                                            "oil_temp")]  # oil_temp is not supported
        with obd2.Obd(IFACE) as o:
            values, errors = o.read_pids(chosen)
            self.assertTrue(o.multi)
        self.assertEqual(values["coolant_temp"], 90)
        self.assertEqual(values["commanded_lambda"], 1.0)
        self.assertIsNone(values["oil_temp"])
        self.assertEqual(len(errors), 1)

    def test_freeze_frame(self):
        r = api.freeze_frame()
        self.assertEqual(r["dtc"], "P0420")
        self.assertEqual(r["values"]["coolant_temp"], 88)
        self.assertEqual(r["values"]["rpm"], 2400)
        self.assertEqual(r["values"]["fuel_system"], "closed loop")

    def test_monitor_tests(self):
        r = api.monitor_tests()
        self.assertEqual((r["count"], r["failed"]), (5, 1))
        failed = api.monitor_tests(only_failed=True)["tests"][0]
        self.assertEqual(failed["monitor"], "catalyst bank 1")
        names = {(t["monitor"], t["test"]) for t in r["tests"]}
        self.assertIn(("O2 sensor bank 1 sensor 2", "minimum voltage in test cycle"), names)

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


class TestRecording(unittest.TestCase):
    def test_record_and_analyze(self):
        st = api.record_start(["@o2", "rpm"], seconds=4, rate=10, note="sim")
        self.assertEqual(st["state"], "recording", st)
        with self.assertRaises(Exception):
            api.record_start(["rpm"], seconds=5)  # one recording at a time
        for _ in range(100):
            time.sleep(0.1)
            st = api.record_status()
            if st["state"] != "recording":
                break
        self.assertEqual(st["state"], "finished", st)
        self.assertGreater(st["rows"], 25)
        r = api.analyze_log(st["file"])
        sw = r["columns"]["o2_b1s2.voltage"]["switching"]
        self.assertGreaterEqual(sw["crossings"], 2)  # 0.5 Hz swing over ~4 s
        self.assertEqual(r["closed_loop_pct"], 100.0)
        self.assertIn(st["file"], [x["file"] for x in api.list_logs()["logs"]])

    def test_stop(self):
        api.record_start(["rpm"], seconds=60, rate=5)
        time.sleep(1)
        st = api.record_stop()
        self.assertEqual(st["state"], "stopped")
        self.assertGreater(st["rows"], 2)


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
