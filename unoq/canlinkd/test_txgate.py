#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Tests for the frame gate: python3 test_txgate.py"""

import unittest

from txgate import ID_EFF, ID_RTR, FrameGate


class TestFrameGate(unittest.TestCase):
    def setUp(self):
        self.g = FrameGate()

    def ok(self, can_id, data, allow_clear=False):
        self.assertIsNone(self.g.check(can_id, bytes(data), allow_clear), bytes(data).hex())

    def blocked(self, can_id, data, allow_clear=False):
        self.assertIsNotNone(self.g.check(can_id, bytes(data), allow_clear), bytes(data).hex())

    def test_reads_pass(self):
        self.ok(0x7DF, [0x02, 0x01, 0x0C, 0, 0, 0, 0, 0])
        self.ok(0x7E0, [0x03, 0x22, 0xF1, 0x90, 0, 0, 0, 0])
        self.ok(0x726, [0x03, 0x19, 0x02, 0xFF, 0, 0, 0, 0])
        self.ok(0x700, [0x02, 0x3E, 0x00, 0, 0, 0, 0, 0])
        self.ok(0x7E0, [0x30, 0x00, 0x00, 0, 0, 0, 0, 0])  # flow control

    def test_ids(self):
        self.blocked(0x123, [0x02, 0x01, 0x0C])
        self.blocked(0x6FF, [0x02, 0x01, 0x0C])
        self.blocked(0x7E0 | ID_EFF, [0x02, 0x01, 0x0C])
        self.blocked(0x7E0 | ID_RTR, [])

    def test_refused_services(self):
        for req in ([0x02, 0x11, 0x01], [0x02, 0x27, 0x01], [0x04, 0x2E, 0xF1, 0x90, 0x00],
                    [0x04, 0x31, 0x01, 0xFF, 0x00], [0x02, 0x10, 0x02], [0x02, 0x28, 0x03],
                    [0x02, 0x85, 0x02], [0x01, 0x08]):
            self.blocked(0x7E0, req + [0] * (8 - len(req)))

    def test_clear_needs_lease_flag(self):
        self.blocked(0x7E0, [0x04, 0x14, 0xFF, 0xFF, 0xFF, 0, 0, 0])
        self.blocked(0x7DF, [0x01, 0x04, 0, 0, 0, 0, 0, 0])
        self.ok(0x7E0, [0x04, 0x14, 0xFF, 0xFF, 0xFF, 0, 0, 0], allow_clear=True)

    def test_multi_frame(self):
        self.blocked(0x7E0, [0x21, 1, 2, 3, 4, 5, 6, 7])  # CF without FF
        self.blocked(0x7E0, [0x10, 0x0A, 0x2E, 0xF1, 0x90, 1, 2, 3])  # FF with a write
        self.blocked(0x7E0, [0x21, 4, 5, 6, 7, 0, 0, 0])
        self.ok(0x7E0, [0x10, 0x09, 0x22, 0xF1, 0x90, 0xF1, 0x87, 0xF1])  # FF, 0x22 x3
        self.ok(0x7E0, [0x21, 0x8C, 0xF1, 0x95, 0, 0, 0, 0])
        self.blocked(0x7E1, [0x21, 0, 0, 0, 0, 0, 0, 0])  # other ID

    def test_malformed(self):
        self.blocked(0x7E0, [])
        self.blocked(0x7E0, [0x00, 0x22])
        self.blocked(0x7E0, [0x07, 0x22, 0xF1])
        self.blocked(0x7E0, [0x40, 0, 0])


if __name__ == "__main__":
    unittest.main()
