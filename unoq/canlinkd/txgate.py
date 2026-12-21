# SPDX-License-Identifier: Apache-2.0
"""What canlinkd lets onto the car's bus (--tx-policy diag, the default).

Every frame written to can0 by any process passes through here before the
MCU transmits it, so cansend or a raw socket cannot get around the rules:

- 11-bit IDs 0x700-0x7FF only (diagnostic requests and flow control);
- ISO-TP single and first frames must carry a request that cx5diag's service
  allow-list accepts (one source of truth: cx5diag/safety.py); clearing DTCs
  only under a lease taken with allow_clear;
- consecutive frames only right after an accepted first frame on that ID;
- flow control frames pass (the kernel's ISO-TP sends them for responses).
"""

import os
import sys
import time

_here = os.path.dirname(os.path.abspath(__file__))
# ~/can-car/{canlinkd,cx5diag} on the board, unoq/canlinkd and cx5diag/ in the repository
for _root in (os.path.dirname(_here), os.path.dirname(os.path.dirname(_here))):
    if os.path.isfile(os.path.join(_root, "cx5diag", "safety.py")):
        sys.path.insert(0, _root)
        break
from cx5diag import safety  # noqa: E402

ID_EFF = 0x80000000
ID_RTR = 0x40000000
CF_WINDOW_S = 1.0  # consecutive frames allowed this long after the previous one


class FrameGate:
    def __init__(self):
        self.cf_until: dict[int, float] = {}

    def check(self, can_id: int, data: bytes, allow_clear: bool) -> str | None:
        """None if the frame may be sent, otherwise why not."""
        if can_id & (ID_EFF | ID_RTR):
            return "extended or remote frame"
        ident = can_id & 0x7FF
        if ident < 0x700:
            return f"ID 0x{ident:03X} is outside the diagnostic range 0x700-0x7FF"
        if not data:
            return "empty frame"
        kind, low = data[0] >> 4, data[0] & 0x0F
        now = time.monotonic()
        if kind == 0:
            if low == 0 or low > len(data) - 1:
                return "malformed ISO-TP single frame"
            request = data[1:1 + low]
        elif kind == 1:
            if len(data) < 3:
                return "malformed ISO-TP first frame"
            request = data[2:]
        elif kind == 2:
            if self.cf_until.get(ident, 0.0) < now:
                return "consecutive frame without an accepted first frame"
            self.cf_until[ident] = now + CF_WINDOW_S
            return None
        elif kind == 3:
            return None
        else:
            return "not an ISO-TP frame"
        try:
            safety.check(bytes(request), confirmed=allow_clear)
        except safety.SafetyError as e:
            return str(e)
        if kind == 1:
            self.cf_until[ident] = now + CF_WINDOW_S
        return None
