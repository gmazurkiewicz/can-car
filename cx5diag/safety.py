# SPDX-License-Identifier: Apache-2.0
"""The allow-list every diagnostic request must pass (enforced in cx5diag.isotp).

The rules are code, not prompt: an agent calling cx5diag cannot write to an
ECU, reset it, unlock it or run routines, whatever it is told.
"""


class SafetyError(Exception):
    pass


# OBD-II modes (SAE J1979)
_OBD_ALLOWED = {0x01, 0x02, 0x03, 0x05, 0x06, 0x07, 0x09, 0x0A}
_OBD_CONFIRM = {0x04}  # clear DTCs and freeze frames

# UDS services (ISO 14229-1)
_UDS_SESSIONS = {0x01, 0x03}  # default, extended diagnostic (not programming 0x02)
_UDS_ALLOWED = {
    0x19,  # ReadDTCInformation (all subfunctions only read)
    0x22,  # ReadDataByIdentifier
    0x3E,  # TesterPresent
}
_UDS_CONFIRM = {0x14}  # ClearDiagnosticInformation

_NAMES = {
    0x04: "OBD clear DTCs", 0x08: "OBD control of on-board systems",
    0x11: "ECUReset", 0x14: "ClearDiagnosticInformation", 0x23: "ReadMemoryByAddress",
    0x27: "SecurityAccess", 0x28: "CommunicationControl", 0x29: "Authentication",
    0x2A: "ReadDataByPeriodicIdentifier", 0x2C: "DynamicallyDefineDataIdentifier",
    0x2E: "WriteDataByIdentifier", 0x2F: "InputOutputControlByIdentifier",
    0x31: "RoutineControl", 0x34: "RequestDownload", 0x35: "RequestUpload",
    0x36: "TransferData", 0x37: "RequestTransferExit", 0x3D: "WriteMemoryByAddress",
    0x85: "ControlDTCSetting", 0x87: "LinkControl",
}


def service_name(sid: int) -> str:
    return _NAMES.get(sid, f"service 0x{sid:02X}")


def check(request: bytes, confirmed: bool = False) -> None:
    """Raise SafetyError unless the request is allowed."""
    if not request:
        raise SafetyError("empty request")
    sid = request[0]
    if sid in _OBD_ALLOWED or sid in _UDS_ALLOWED:
        return
    if sid == 0x10:
        if len(request) >= 2 and (request[1] & 0x7F) in _UDS_SESSIONS:
            return
        raise SafetyError("only the default and extended diagnostic sessions are allowed")
    if sid in _OBD_CONFIRM or sid in _UDS_CONFIRM:
        if confirmed:
            return
        raise SafetyError(f"{service_name(sid)} needs an explicit confirmation")
    raise SafetyError(f"{service_name(sid)} is not allowed by cx5diag")
