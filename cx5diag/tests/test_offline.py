# SPDX-License-Identifier: Apache-2.0
"""Tests that need no CAN interface."""

import unittest

from cx5diag import dtc, obd2, safety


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
        self.assertEqual(obd2.resolve_pid("rpm").decode(bytes([0x0C, 0x80])), 800)
        self.assertEqual(obd2.resolve_pid("05").decode(bytes([130])), 90)
        self.assertEqual(obd2.resolve_pid(0x42).decode(bytes([0x37, 0x14])), 14.1)
        with self.assertRaises(obd2.ObdError):
            obd2.resolve_pid("FF")

    def test_monitors(self):
        s = obd2.decode_monitor_status(bytes([0x82, 0x07, 0x65, 0x04]))
        self.assertTrue(s["mil_on"])
        self.assertEqual(s["dtc_count"], 2)
        self.assertEqual(s["ignition"], "spark")
        self.assertEqual(s["monitors"]["misfire"], "complete")
        self.assertEqual(s["monitors"]["evap_system"], "incomplete")
        self.assertEqual(s["monitors"]["catalyst"], "complete")


if __name__ == "__main__":
    unittest.main()
