# SPDX-License-Identifier: Apache-2.0
"""cx5diag: diagnostics for the Mazda CX-5 KF over SocketCAN.

Standard library only (kernel ISO-TP through socket.CAN_ISOTP), so it runs on
the stock UNO Q Debian image and on any Linux PC with a SocketCAN adapter
(the NUCLEO gs_usb adapter included).

Every diagnostic request passes cx5diag.safety.check() in the transport layer:
reading services only; clearing DTCs needs an explicit confirmation; writing,
resets, security access, routines and downloads are refused.
"""

__version__ = "0.1.0"
