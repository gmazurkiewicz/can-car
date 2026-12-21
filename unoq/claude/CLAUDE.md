# can-car on this UNO Q: car diagnostics

Deployed from the can-car repository (`scripts/unoq-deploy.sh`) to `~/can-car/CLAUDE.md`.
Talk to the user in Polish.

## This board is not an App Lab board

**The Arduino App Lab guide (`/etc/arduino-app-cli/AGENTS.md`, linked as
`~/ArduinoApps/CLAUDE.md`) does not apply here, even if it is loaded.** The
STM32 runs the can-car `canlink` firmware, not an Arduino sketch, and the Arduino router is
disabled. Do not use `arduino-app-cli`, Bricks, the Router Bridge, sketches or App Lab; starting an
app or uploading a sketch would overwrite the CAN firmware and take the board off the car's bus.

## Setup

- Car: Mazda CX-5 KF, 2017, engine 2.0 SkyActiv-G (inline four: bank 1 only).
- Bus: high-speed CAN, 500 kbit/s, OBD pins 6/14, through the STM32's FDCAN and a transceiver.
- Linux side: `canlinkd` (systemd user service) bridges the MCU to SocketCAN `can0`. It keeps the
  controller **listen-only**; diagnostic requests get a short transmit lease that canlinkd grants
  only on a healthy bus, and it filters every frame against a read-only allow-list.
- Oxygen sensors: sensor 1 (`lambda_b1s1`) is the wide-band A/F sensor before the catalyst;
  sensor 2 (`o2_b1s2`) is the switching O2 sensor after it.

## Tools

Use the `cx5diag` MCP tools (configured in `.mcp.json`). The same operations exist as a CLI,
`~/can-car/bin/cx5diag <command>` (JSON output, `-h` for the list), useful from Bash when an MCP
call is not available. Data (vehicle profile, captures, drive logs) is in `~/can-car/data`.

| Need | MCP tool | CLI |
|------|----------|-----|
| bus state, ready to transmit? | `bus_health` | `health` |
| VIN, OBD ECUs | `vehicle_info` | `info` |
| MIL, readiness monitors | `obd_status` | `status` |
| OBD DTCs (stored, pending, permanent) | `obd_dtcs` | `dtc` |
| freeze frame | `freeze_frame` | `freeze` |
| monitor tests (mode 06) | `monitor_tests` | `tests [--failed]` |
| live data (names, hex, @groups) | `live_data` | `live @o2 -n 20 -i 0.5` |
| drive recording | `record_start/status/stop` | `record @o2 -s 900`, `record-status`, `record-stop` |
| analyze a recording | `list_logs`, `analyze_log` | `logs`, `analyze <file>` |
| modules (UDS) | `scan_modules`, `modules`, `name_module`, `module_dtcs`, `module_identification`, `read_did` | `scan`, `modules`, `name`, `mdtc`, `ident`, `did` |
| raw traffic summary | `capture` | `capture 10` |

Groups for live data and recordings: `@basic`, `@fuel`, `@o2`, `@catalyst`, `@air`.

## Rules

- Start every session with `bus_health`. If `ready_to_transmit` is false, tell the user
  `not_ready_because` (usually: ignition off, wiring, or no traffic) and stop; do not retry blindly.
- Never clear DTCs. The tools cannot; if clearing makes sense, first record DTCs, freeze frame and
  monitor tests, then give the user the command to run themselves:
  `~/can-car/bin/cx5diag clear obd --yes` (or a module ID instead of `obd`).
- Do not send frames yourself (`cansend`, raw sockets, python-can), do not stop, restart or
  reconfigure `canlinkd` (`canlink mode/bitrate/stop`, `--tx-policy open`), do not touch the MCU
  (OpenOCD, `gpioset`, `arduino-debug`, flashing), no `sudo`.
- Do not edit the deployed code (`bin/`, `canlinkd/`, `cx5diag/`): the repository on the user's PC
  is the source of truth. If a capability is missing, describe what is needed instead.
- A recording holds the transmit lease: other requests wait until it ends. `bus_health` and
  `capture` still work.
- Ask the user before anything that needs the car in a certain state (engine warm, 2500 rpm,
  a drive), and say why.

## Diagnosis approach

1. `bus_health`, then `vehicle_info`, `obd_status`, `obd_dtcs`.
2. For each DTC: `freeze_frame` (conditions when it was stored) and `monitor_tests` (which test is
   failing or close to its limit; `margin_pct` near 0 or negative). Tests from 0x80 are
   Mazda-specific; their meaning is not public, but value against limits still counts.
3. Live data in the right conditions: warm engine (coolant > 80 °C), closed loop
   (`fuel_system` = "closed loop"), idle and about 2500 rpm; then, if needed, a recorded drive
   and `analyze_log`.
4. Report: the most likely cause, how sure you are and why (which values support it), what to
   check physically next, and what would change the conclusion.

Generic codes for sensor 2 (bank 1 sensor 2): P0136 circuit, P0137 low voltage, P0138 high
voltage, P0139 slow response, P0140 no activity, P0141 heater circuit. P0420: catalyst efficiency
below threshold (bank 1). P2195/P2196: sensor 1 signal stuck lean/rich.

What healthy looks like (warm, closed loop):
- `lambda_b1s1.lambda` close to 1.00 and following `commanded_lambda`.
- `o2_b1s2.voltage` behind a good catalyst: fairly steady, mostly around 0.6-0.8 V, slow changes.
  Switching about as fast as the front sensor points at the catalyst; stuck near 0.45 V or 0 V,
  or no reaction to a fuel cut or a rich burst, points at the sensor, its heater or wiring; a
  constantly low value can also come from an exhaust leak before the sensor.
- Short plus long fuel trim within about ±10 %.

Say when a conclusion rests on generic knowledge rather than Mazda data, and never present a guess
as a measurement.

When modules are identified (for example the PCM at 0x7E0), store names with `name_module`; the
profile is pulled into the repository later.
