# can-car

Dual-channel USB-to-CAN adapter for OBD2 diagnostics (Mazda CX-5: HS-CAN and MS-CAN at the same
time), built from a NUCLEO-F303RE, an SN65HVD230 (VP230) transceiver module and an
MCP2515/TJA1050 module.

The firmware is [CANnectivity](https://github.com/CANnectivity/cannectivity) (Zephyr RTOS). It
speaks the **gs_usb** protocol, which Linux supports natively (`gs_usb` kernel module). The two
channels show up in SocketCAN as `can0` (HS) and `can1` (MS): no drivers to install and no `slcand`.

This repository is a **west manifest**: it only holds the board configuration, scripts and docs.
Zephyr and CANnectivity are fetched from upstream, pinned to exact commits in `west.yml`.

## Layout

```
west.yml                     manifest: dependencies pinned to commits
boards/nucleo_f303re.overlay pins and channels (devicetree)
boards/nucleo_f303re.conf    Kconfig options
scripts/build.sh             build the firmware
scripts/flash.sh             flash via the ST-LINK mass-storage drive
scripts/can-up.sh            configure can0/can1 on Linux
docs/wiring.md               wiring
```

## Prerequisites

Debian/Ubuntu packages (the build itself only needs `cmake`, `ninja` and `gcc`; the rest is for
flashing, debugging and using the adapter):

```bash
sudo apt install cmake ninja-build gcc device-tree-compiler gperf \
	can-utils openocd stlink-tools dfu-util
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
├── modules/hal/... (cmsis_6, stm32)
└── build/
```

## Build and flash

```bash
can-car/scripts/build.sh
can-car/scripts/flash.sh
```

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

## Safety

- Remove the 120 Ω termination resistors from both modules (see [docs/wiring.md](docs/wiring.md)).
- Test transmitting (`--tx`) with the car parked. A wrong bitrate floods the bus with error frames.

## License

Apache-2.0, same as CANnectivity and Zephyr.
