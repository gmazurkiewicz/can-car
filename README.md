# can-car

Dual-channel USB-to-CAN adapter for OBD2 diagnostics (Mazda CX-5: HS-CAN and MS-CAN at the same
time), built from a NUCLEO-F303RE, an SN65HVD230 (VP230) transceiver module and an
MCP2515/TJA1050 module.

The firmware is [CANnectivity](https://github.com/CANnectivity/cannectivity) (Zephyr RTOS). It
speaks the **gs_usb** protocol, which Linux supports natively (`gs_usb` kernel module). The two
channels show up in SocketCAN as `can0` (HS) and `can1` (MS): no drivers to install and no `slcand`.

This repository is a **west manifest**: it holds the board configuration, a thin application,
scripts and docs. Zephyr and CANnectivity are fetched from upstream, pinned to exact commits in
`west.yml`. The application in `app/` builds CANnectivity's sources with its own `main()`:

- A channel whose controller fails to initialize (MCP2515 missing, miswired, no pull-ups) is left
  out; the other channel and USB still work. With only HS-CAN working, it is still `can0`.
- A boot report on the log (debug build) and fault codes on the status LED.

## Layout

```
west.yml                     manifest: dependencies pinned to commits
app/                         firmware application (CANnectivity sources + own main, status LED)
boards/nucleo_f303re.overlay pins and channels (devicetree)
boards/nucleo_f303re.conf    Kconfig options
boards/clock-*.overlay       clock variants (hsi, xtal; mco = board default)
boards/mscan-3v3.overlay     MCP2515 module with the split-supply mod (push-pull SPI)
boards/debug-rtt.conf        debug variant: logs over SEGGER RTT
scripts/build.sh             build the firmware
scripts/flash.sh             flash via the ST-LINK mass-storage drive, else openocd
scripts/rtt.sh               read firmware logs (debug build) through the ST-LINK
scripts/can-up.sh            configure can0/can1 on Linux
scripts/can-status.sh        live bus state and error counters
scripts/unoq-flash.sh        UNO Q: flash a Zephyr ELF over SSH with the board's own OpenOCD
scripts/unoq-rtt.sh          UNO Q: read firmware logs over RTT through the board's OpenOCD
scripts/unoq-deploy.sh       UNO Q: deploy canlinkd, cx5diag and Claude Code project files, restart canlinkd
scripts/unoq-pull.sh         UNO Q: bring the vehicle profile and captures into data/
docs/wiring.md               wiring
docs/uno-q-architecture.md   design draft: Arduino UNO Q version (STM32 + Linux + AI agent)
docs/reference/uno-q/        UNO Q reference notes (fetch.sh downloads the official PDFs)
enclosure/                   3D-printable enclosure (OpenSCAD source, STL files)
enclosure/unoq/              enclosure variant for the UNO Q + SN65HVD230
unoq/firmware/               UNO Q: canlink firmware (Zephyr, STM32U585: FDCAN <-> UART to Linux)
unoq/canlinkd/               UNO Q: canlinkd daemon (UART <-> SocketCAN can0) and canlink CLI
unoq/dkms/ unoq/systemd/     UNO Q: vcan + can-isotp modules, systemd units
unoq/bin/ unoq/claude/       UNO Q: cx5diag wrappers, Claude Code project files (CLAUDE.md, MCP, permissions)
cx5diag/                     Diagnostics (OBD-II, UDS, scan, capture), CLI and MCP server; stdlib only
```

## Prerequisites

Debian/Ubuntu packages (the build itself only needs `cmake`, `ninja` and `gcc`; the rest is for
flashing, debugging and using the adapter):

```bash
sudo apt install cmake ninja-build gcc device-tree-compiler gperf \
	can-utils openocd stlink-tools dfu-util netcat-openbsd
```

Python tooling is installed with [uv](https://docs.astral.sh/uv/) (or `python3-venv` + `pip`).

## Workspace setup

```bash
mkdir can-car-ws && cd can-car-ws
uv venv --python 3.12 .venv && source .venv/bin/activate
uv pip install west
west init -m https://github.com/gmazurkiewicz/can-car --mr main .
west update -o=--depth=1 -n
uv pip install -r zephyr/scripts/requirements-base.txt -r zephyr/scripts/requirements-build-test.txt
west sdk install -t arm-zephyr-eabi
```

Directory layout after `west update`:

```
can-car-ws/
├── can-car/        this repository
├── cannectivity/
├── zephyr/
├── modules/        (cmsis_6, hal_stm32, segger)
└── build/
```

## Build and flash

```bash
can-car/scripts/build.sh                    # default: --clock hsi, release
can-car/scripts/build.sh --clock xtal       # 8 MHz crystal fitted on X3
can-car/scripts/build.sh --mscan 3v3        # MCP2515 module with the split-supply mod
can-car/scripts/build.sh --debug            # logs over SEGGER RTT
can-car/scripts/flash.sh                    # flashes the last build (build/latest)
```

Clock variants, the MCP2515 split-supply mod (`--mscan 3v3`) and the SWD wiring for a snapped-off ST-LINK are in [docs/wiring.md](docs/wiring.md).

## Firmware logs

The release build has no logging. For troubleshooting (USB enumeration, MCP2515 init, CAN
errors), build with `--debug` and read the logs over SWD with the ST-LINK; no UART is needed:

```bash
can-car/scripts/build.sh --debug && can-car/scripts/flash.sh
can-car/scripts/rtt.sh
```

When nothing reads RTT, the firmware drops log messages instead of blocking, so a debug build also
runs without the ST-LINK attached. Messages are written immediately (not by a log thread), so the
log shows how far the firmware got even if it stops early. Boot messages written before `rtt.sh`
connects may be lost; reset the board with `rtt.sh` running to see them.

A boot with the MCP2515 missing looks like this:

```
<err> spi_stm32: Timeout waiting for transfer complete
<err> can_mcp2515: Soft-reset failed
<inf> can_car: can-car firmware 1.6.0-can-car (CANnectivity app), variant hsi-debug, core clock 72000000 Hz
<inf> can_car: ch0 (channel0, can@40006400): OK, gs_usb channel 0
<err> can_car: ch1 (channel1, can@0): controller FAILED to initialize, channel disabled (see the driver error above)
<inf> can_car: USB started with 1 of 2 CAN channel(s); waiting for the host
```

## Status LED

LD2 (green, PA5) shows the firmware state in both the release and the debug build:

| LED                                   | Meaning                                                  |
|---------------------------------------|----------------------------------------------------------|
| short flash every 2 s                 | running, no fault                                        |
| extra short flashes                   | CAN frames received or sent                              |
| 1 blink, pause                        | HS-CAN controller (bxCAN) failed to initialize           |
| 2 blinks, pause                       | MS-CAN controller (MCP2515 / SPI) failed to initialize   |
| 3 blinks, pause                       | USB / gs_usb failed to start                             |
| 4 blinks, pause                       | a started channel is error-passive or bus-off            |
| off                                   | no power, firmware not running, or hung before `main()`  |

With several faults, the lowest code is shown. Codes 1–3 last until reset; code 4 clears when the
bus recovers or the interface is brought down. The cause is in the debug build's log.

## Usage on Linux

```bash
sudo can-car/scripts/can-up.sh          # listen-only: safe sniffing
candump -ta any                         # from can-utils
sudo can-car/scripts/can-up.sh --tx     # normal mode, e.g. OBD2/UDS requests
```

Example OBD2 request (engine RPM, PID 0x0C) using the kernel's ISO-TP stack:

```bash
isotprecv -s 7E0 -d 7E8 can0 &
echo "01 0C" | isotpsend -s 7E0 -d 7E8 can0
```

For your own processing: `python-can`, `can-isotp`, `udsoncan`, `cantools`.

## Bus monitoring

Bus state and error counters reach Linux through gs_usb; no debugger is needed:

```bash
can-car/scripts/can-status.sh                 # live: state, TEC/REC, error and drop counters
candump -e any,0~0,#FFFFFFFF                  # error frames (state changes) as they happen
canbusload can0@500000 can1@125000 -r -t -b   # bus load per interface
cansniffer -c can0                            # changing IDs at a glance
```

## Safety

- Remove the 120 Ω termination resistors from both modules (see [docs/wiring.md](docs/wiring.md)).
- Test transmitting (`--tx`) with the car parked. A wrong bitrate floods the bus with error frames.

## Arduino UNO Q version

A second hardware variant: the UNO Q's STM32U585 runs the `canlink` firmware (FDCAN, one channel,
HS-CAN) and talks to the board's Linux over UART; Linux runs `canlinkd` (SocketCAN `can0`) and the
diagnostics (`cx5diag`, CLI and MCP server for an AI agent). Design and rationale:
[docs/uno-q-architecture.md](docs/uno-q-architecture.md).

Everything is done **from the PC**: the scripts reach the board over SSH (host alias `unoq` in
`~/.ssh/config`, key login as `arduino`). The repository on the PC is the source of truth; the
board only receives deployments, there is no checkout on it.

### 1. Once on the PC

The same west workspace as for the NUCLEO (see *Workspace setup*): one Zephyr for both firmwares.

### 2. Once on the board (needs sudo, so you run these)

```bash
# From the PC: copy what the board needs for the setup
rsync -a --delete can-car/unoq/dkms/can-car-modules/ unoq:/tmp/can-car-modules/
scp can-car/unoq/systemd/unoq-mcu-boot.service can-car/unoq/systemd/can-car-vcan.service unoq:/tmp/
```

Then on the board (`ssh unoq`):

```bash
sudo apt install can-utils dkms build-essential linux-headers-$(uname -r)
# vcan and can-isotp, which the board's kernel lacks (unoq/dkms/README.md)
sudo cp -r /tmp/can-car-modules /usr/src/can-car-modules-7.2.11
sudo dkms install can-car-modules/7.2.11
# hand the MCU's UART over from Arduino's router to canlinkd
sudo systemctl disable --now arduino-router.service arduino-router-serial.service arduino-router-serial.path
sudo systemctl mask arduino-router.service
# boot the MCU from flash, and create can0
sudo cp /tmp/unoq-mcu-boot.service /tmp/can-car-vcan.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now unoq-mcu-boot.service can-car-vcan.service
# let the canlinkd user service run without a login
sudo loginctl enable-linger arduino
```

After a kernel update, install the new `linux-headers-$(uname -r)`; DKMS rebuilds the modules.

### 3. Firmware: build on the PC, flash from the PC

Run from the workspace directory (`can-car-ws/`). The release build is the one to use; the debug
build only adds logs over RTT.

```bash
west build -p always -b arduino_uno_q -d build/unoq-canlink can-car/unoq/firmware
can-car/scripts/unoq-flash.sh build/unoq-canlink/zephyr/zephyr.elf
```

`unoq-flash.sh` copies the ELF to the board and runs the board's own OpenOCD there (SWD through
the board's GPIOs, no probe and no sudo needed); it ends with "flashed and verified". Nothing has
to be done on the board by hand.

For logs instead:

```bash
west build -p always -b arduino_uno_q -d build/unoq-canlink-debug can-car/unoq/firmware -- -DEXTRA_CONF_FILE=debug.conf
can-car/scripts/unoq-flash.sh build/unoq-canlink-debug/zephyr/zephyr.elf
can-car/scripts/unoq-rtt.sh build/unoq-canlink-debug/zephyr/zephyr.elf    # Ctrl+C to stop
```

### 4. Linux software: deploy from the PC

```bash
can-car/scripts/unoq-deploy.sh
```

Copies `canlinkd`, `cx5diag`, the `bin/` wrappers and the Claude Code project files into
`~/can-car` on the board, installs and restarts the `canlinkd` user service and prints
`canlink status`. Expected on the bench: `firmware 0.2.0`, `bus error-active, listen, started`, and
"bus not ready: no frames received" (there is no car). `~/can-car/data` (vehicle profile, drive
logs) is never overwritten; `can-car/scripts/unoq-pull.sh` brings it back into the repository.

### 5. Check on the bench

```bash
ssh unoq '~/can-car/cx5diag/tests/run.sh'                                # 33 tests, simulated car
ssh unoq '~/can-car/canlinkd/linktest.py --rate 5000 --seconds 5'        # MCU -> Linux link
```

Both leave the real bus alone: the tests run against a simulated car in a private network
namespace, and the link test uses the firmware's test generator.

### 6. In the car: wiring

Transceiver on D4 (TX) and D5 (RX), 3.3 V, ground to OBD pin 5, 120 Ω terminator removed; HS-CAN
on OBD pins 6/14; ignition on. The agent can then work in one of two places.

### 7a. Agent on the PC (recommended while the software is new)

Claude Code runs on the laptop, in this repository, and reaches the board two ways:

- **MCP over SSH.** [`.mcp.json`](.mcp.json) at the repository root starts
  `ssh unoq can-car/bin/cx5diag-mcp`, so the diagnostic tools (`bus_health`, `obd_dtcs`,
  `live_data`, `freeze_frame`, `monitor_tests`, recording, module scan...) run on the board while the
  agent runs on the PC.
- **Plain SSH.** The same agent edits the code here and runs the scripts: deploy, flash, logs,
  tests. A bug found in the car is fixed, tested and deployed in the same session.

Setup:

1. The laptop and the board on one network. In the car that is a phone hotspot or the laptop's own
   hotspot; the board must know that Wi-Fi once (on the board:
   `sudo nmcli device wifi connect <SSID> password <password>`). Check with `ssh unoq true`.
2. Open Claude Code with this repository (`can-car/`) as its folder: the desktop app's Code tab, or
   `claude` in a terminal. The first time, approve the `cx5diag` server from `.mcp.json`; `/mcp`
   shows it connected. The SSH key must load without a passphrase prompt (`BatchMode=yes`), e.g.
   from `ssh-agent`.
3. Ask, for example: "Read `unoq/claude/CLAUDE.md` (car, rules, codes), then check `bus_health` and
   read the DTCs." That file holds the car's context, which the board's agent loads automatically
   and the PC's agent does not.

The fix loop:

```bash
# 1. edit cx5diag/ or unoq/canlinkd/ on the PC
# 2. deploy and run the tests on the board
can-car/scripts/unoq-deploy.sh && ssh unoq '~/can-car/cx5diag/tests/run.sh'
# 3. reconnect the MCP server: /mcp -> cx5diag -> Reconnect
```

Step 3 matters: the MCP server is a process started when the session connected, and it keeps
running the old code until it is restarted. CLI commands over SSH
(`ssh unoq '~/can-car/bin/cx5diag dtc'`) always run the deployed code.

Useful while debugging:

| What | Command |
|------|---------|
| Adapter and bus state | `ssh unoq '~/can-car/canlinkd/canlink status'` |
| canlinkd log | `ssh unoq 'journalctl --user -u canlinkd -n 100'` |
| Raw traffic | `ssh unoq 'timeout 5 candump -ta can0'` |
| Firmware log | debug build, then `can-car/scripts/unoq-rtt.sh` (step 3) |
| Drive logs and profile to the PC | `can-car/scripts/unoq-pull.sh` |

Firmware changes go through step 3 as usual; flashing restarts the MCU, which canlinkd recovers from
by itself.

Safety is the same as on the board: the transmit lease, the frame gate and the TX guard are enforced
by canlinkd and the firmware on the board, not by the agent, and clearing DTCs is not an MCP tool.
Run the agent on the PC or on the board at a time, not both: only one can hold the transmit lease;
the other gets "busy".

### 7b. Agent on the board

Once the tools are stable, the laptop is not needed. On the board (keyboard and screen, or one
SSH login):

```bash
cd ~/can-car && ~/.local/bin/claude
```

The first time, accept the folder trust dialog and approve the `cx5diag` MCP server; the rules and
the car's context are in `~/can-car/CLAUDE.md`, and the permissions in `~/can-car/.claude/` keep it
to diagnostics (it cannot edit the deployed code, transmit raw frames or clear DTCs). Without Claude,
the same operations are `~/can-car/bin/cx5diag <command>` (`-h` for the list).

### What to repeat after a change

| Changed | Run |
|---------|-----|
| `unoq/firmware/` | step 3 (build, flash) |
| `cx5diag/`, `unoq/canlinkd/`, `unoq/bin/`, `unoq/claude/` | step 4 (deploy) |
| `unoq/systemd/*` system units, `unoq/dkms/` | the matching part of step 2 |
| kernel on the board | `sudo apt install linux-headers-$(uname -r)` |

## License

Apache-2.0, same as CANnectivity and Zephyr.
