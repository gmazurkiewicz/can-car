# SPDX-License-Identifier: Apache-2.0
"""Tests that need no CAN interface."""

import unittest

import os
import tempfile

from cx5diag import dtc, logs, mode06, obd2, pids, safety


class TestDtc(unittest.TestCase):
    def test_format(self):
        self.assertEqual(dtc.format_code(0x03, 0x01), "P0301")
        self.assertEqual(dtc.format_code(0x40, 0x35), "C0035")
        self.assertEqual(dtc.format_code(0x90, 0x01), "B1001")
        self.assertEqual(dtc.format_code(0xC1, 0x23), "U0123")

    def test_obd_list(self):
        codes = dtc.obd_dtcs(bytes([2, 0x03, 0x01, 0x04, 0x20, 0, 0]))
        self.assertEqual([c["code"] for c in codes], ["P0301", "P0420"])

    def test_uds(self):
        d = dtc.uds_dtc(0x90, 0x01, 0x13, 0x08)
        self.assertEqual(d["code"], "B1001-13")
        self.assertEqual(d["status_bits"], ["confirmed"])


class TestSafety(unittest.TestCase):
    def test_allowed(self):
        for req in ([0x01, 0x0C], [0x03], [0x09, 0x02], [0x22, 0xF1, 0x90], [0x19, 0x02, 0xFF],
                    [0x3E, 0x00], [0x10, 0x01], [0x10, 0x03], [0x10, 0x83]):
            safety.check(bytes(req))

    def test_refused(self):
        for req in ([0x10, 0x02], [0x11, 0x01], [0x27, 0x01], [0x2E, 0xF1, 0x90, 0],
                    [0x31, 0x01, 0, 0], [0x34], [0x3D], [0x28, 0x03], [0x85, 0x02], [0x08],
                    [0x2F, 0, 0, 0], []):
            with self.assertRaises(safety.SafetyError, msg=bytes(req).hex()):
                safety.check(bytes(req))

    def test_confirm(self):
        for req in ([0x04], [0x14, 0xFF, 0xFF, 0xFF]):
            with self.assertRaises(safety.SafetyError):
                safety.check(bytes(req))
            safety.check(bytes(req), confirmed=True)


class TestObdDecode(unittest.TestCase):
    def test_pids(self):
        self.assertEqual(pids.resolve("rpm").decode(bytes([0x0C, 0x80])), {"rpm": 800})
        self.assertEqual(pids.resolve("05").decode(bytes([130])), {"coolant_temp": 90})
        self.assertEqual(pids.resolve(0x42).decode(bytes([0x37, 0x14])), {"module_voltage": 14.1})
        with self.assertRaises(pids.PidError):
            pids.resolve("FF")
        with self.assertRaises(pids.PidError):
            pids.expand(["@nope"], [])

    def test_oxygen_sensors(self):
        self.assertEqual(pids.resolve("o2_b1s2").decode(bytes([0x8C, 0xFF])),
                         {"o2_b1s2.voltage": 0.7, "o2_b1s2.trim": None})
        self.assertEqual(pids.resolve(0x34).decode(bytes([0x80, 0x00, 0x7F, 0x00])),
                         {"lambda_b1s1.lambda": 1.0, "lambda_b1s1.current": -1.0})
        self.assertEqual(pids.resolve(0x24).decode(bytes([0x83, 0x12, 0x40, 0x00])),
                         {"lambda_b1s1_v.lambda": 1.024, "lambda_b1s1_v.voltage": 2.0})
        self.assertEqual(pids.resolve(0x03).decode(bytes([0x02, 0x00])),
                         {"fuel_system": "closed loop"})

    def test_groups(self):
        chosen = pids.expand(["@o2", "rpm", "0C"], [0x03, 0x15, 0x34, 0x44, 0x0C, 0x0D])
        names = [p.name for p in chosen]
        self.assertEqual(names, ["fuel_system", "commanded_lambda", "o2_b1s2", "lambda_b1s1",
                                 "rpm", "speed"])

    def test_monitors(self):
        s = obd2.decode_monitor_status(bytes([0x82, 0x07, 0x65, 0x04]))
        self.assertTrue(s["mil_on"])
        self.assertEqual(s["dtc_count"], 2)
        self.assertEqual(s["ignition"], "spark")
        self.assertEqual(s["monitors"]["misfire"], "complete")
        self.assertEqual(s["monitors"]["evap_system"], "incomplete")
        self.assertEqual(s["monitors"]["catalyst"], "complete")


class TestMode06(unittest.TestCase):
    def test_parse(self):
        recs = bytes([0x02, 0x05, 0x10, 0x00, 0x60, 0x00, 0x00, 0x00, 0x96,
                      0x21, 0x85, 0x24, 0x00, 0x50, 0x00, 0x00, 0x00, 0x40,
                      0x01, 0x90, 0x8B, 0xFF, 0x38, 0xFE, 0x0C, 0x00, 0x00])
        a, b, c = mode06.parse(recs)
        self.assertEqual((a["monitor"], a["test"], a["passed"]),
                         ("O2 sensor bank 1 sensor 2", "rich to lean switch time", True))
        self.assertEqual((a["value"], a["unit"], a["margin_pct"]), (96, "ms", 36.0))
        self.assertFalse(b["passed"])
        self.assertEqual(b["margin_pct"], -25.0)
        self.assertEqual(c["raw"], {"value": -200, "min": -500, "max": 0})  # signed UASID
        self.assertEqual(c["value"], -0.2)
        self.assertTrue(c["passed"])


class TestLogAnalysis(unittest.TestCase):
    def test_switching(self):
        with tempfile.TemporaryDirectory() as d:
            os.environ["CX5DIAG_DATA"] = d
            os.makedirs(os.path.join(d, "logs"))
            with open(os.path.join(d, "logs", "x.csv"), "w") as f:
                f.write("t,fuel_system,o2_b1s2.voltage,short_fuel_trim_b1\n")
                for i in range(100):
                    loop = "closed loop" if i >= 20 else "open loop: not warm yet"
                    v = 0.7 if (i // 10) % 2 else 0.2
                    f.write(f"{i * 0.1:.1f},{loop},{v},{i % 5}\n")
            r = logs.analyze("x.csv", points=10)
            del os.environ["CX5DIAG_DATA"]
        self.assertEqual(r["closed_loop_pct"], 80.0)
        sw = r["columns"]["o2_b1s2.voltage"]["switching"]
        self.assertEqual((sw["samples"], sw["crossings"], sw["rich_pct"]), (80, 7, 50.0))
        self.assertEqual(r["columns"]["fuel_system"]["values"]["closed loop"], 80)
        self.assertEqual(r["columns"]["short_fuel_trim_b1"]["all"]["max"], 4.0)
        self.assertEqual(len(r["series"]["t"]), 10)


if __name__ == "__main__":
    unittest.main()
