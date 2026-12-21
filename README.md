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

## License

Apache-2.0, same as CANnectivity and Zephyr.
