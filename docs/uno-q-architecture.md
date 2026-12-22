# can-car on Arduino UNO Q: architecture and assumptions

Status: design draft, nothing implemented yet. Hardware facts come from the official UNO Q documents,
summarized with sources in [reference/uno-q/README.md](reference/uno-q/README.md). Items marked
**(verify)** have not been confirmed on a real board or car yet.

## 1. Goal

A self-contained diagnostic module for a **Mazda CX-5 KF (2017)**:

- An Arduino UNO Q with a CAN transceiver plugs into the OBD2 port.
- It connects to the internet over Wi-Fi, and an AI agent running on it diagnoses the car.
- It can also capture all of the traffic on the bus (full sniffer), not only diagnostic requests and
  responses.
- Scripts see the same SocketCAN interfaces (`can0` = HS-CAN, `can1` = MS-CAN) as with the
  NUCLEO-F303RE gs_usb adapter, so the diagnostic code runs unchanged on a laptop with the NUCLEO
  or on the UNO Q.

Development happens over **SSH into the UNO Q**. The Linux side flashes, debugs and reads logs from
the STM32 through its own SWD lines. No separate debug probe is needed, and Claude Code (or a
developer) has full control of both processors from one SSH session.

## 2. CAN buses on the CX-5 KF and channel count

| Bus    | Bit rate   | OBD2 pins  | Needed for                                                         |
|--------|------------|------------|--------------------------------------------------------------------|
| HS-CAN | 500 kbit/s | 6 / 14     | All legislated OBD2 services; PCM, TCM, ABS/DSC, SRS and other powertrain/chassis modules |
| MS-CAN | 125 kbit/s | 3 / 11 **(verify)** | Body and comfort modules (instrument cluster, rear body control module, climate, audio) |

- **OBD2 alone needs only HS-CAN.**
- A full Mazda module scan (as IDS/MDARS or FORScan do) also needs MS-CAN, because there is no gateway that
  exposes the MS-CAN modules on HS-CAN.
- Verify the MS-CAN pins on the car before connecting anything: with the ignition on, pins 3 and 11
  should idle near 2.5 V. With the ignition off and the battery disconnected, they should read about
  60 Ω between them.

Diagnostics are sequential, so the two buses do not have to be read at the same time. The
STM32U585 has a **single FDCAN controller**. Assumptions:

1. **Phase 1: one channel (HS-CAN only).**
2. **MS-CAN:** the same FDCAN and transceiver, with a DPDT signal relay that moves CANH/CANL
   between pins 6/14 and 3/11. The bit rate changes with the relay. Only one bus is active at a time.
3. **Option for simultaneous capture of both buses:** an MCP2515 on the MCU's SPI2 (JSPI header),
   the way the NUCLEO does it today.

The protocol and the Linux side carry a channel number in every frame from the start, so options
2 and 3 need no protocol change.

## 3. Overview

```
 ┌─────────────────────────── QRB2210, Debian Linux ───────────────────────────┐
 │                                                                             │
 │  agent (LLM + tool use, Wi-Fi) ──► cx5diag tools (MCP server / Python API)  │
 │                                       │  safety gate, decoded JSON results  │
 │  sniffer / logger / web UI            │                                     │
 │        │                    cx5diag library: udsoncan, ISO-TP, OBD2 PIDs,   │
 │        │                    DTC decoding, cantools + DBC                    │
 │        ▼                              ▼                                     │
 │     ─────────────── SocketCAN: can0 (HS), can1 (MS) ───────────────         │
 │                                ▲                                            │
 │                     canlinkd (user-space daemon)                            │
 │                     owns the MCU link, bridges frames <-> vcan,             │
 │                     control socket for bit rate / mode / bus status         │
 │                                │  /dev/ttyHSx, 2-4 Mbaud, RTS/CTS           │
 │  openocd (SWD) ── flash / debug / RTT logs ──┐                              │
 └────────────────────────────────┼─────────────┼──────────────────────────────┘
                     LPUART1      │             │ SWDIO/SWCLK/NRST/BOOT0
 ┌────────────────────────────────┼─────────────┼──────────────────────────────┐
 │  STM32U585, Zephyr firmware ("canlink")                                     │
 │  UART link (DMA, COBS frames) ◄─► ring buffers ◄─► FDCAN1 ── transceiver ── OBD2
 │  timestamps, HW filters, TX queue with confirmation, bus state, watchdog    │
 └─────────────────────────────────────────────────────────────────────────────┘
```

Split of responsibilities:

| STM32U585 (real time)                                    | Linux (everything else)                       |
|----------------------------------------------------------|-----------------------------------------------|
| FDCAN1 bit timing, modes (listen-only, normal, loopback) | SocketCAN interfaces for all tools            |
| Hardware RX timestamps (1 µs)                            | ISO-TP (kernel `can-isotp`, or the Python can-isotp library) |
| Hardware acceptance filters                              | UDS / OBD2 logic, decoding, databases         |
| TX queue, TX confirmation (echo after the frame is on the bus) | Agent, UI, logging, network                   |
| Bus state: error-active/passive, bus-off, TEC/REC, overruns | Flashing and debugging the MCU (OpenOCD)      |
| Bus-select relay (phase 2)                               |                                               |
| Host watchdog: stop transmitting if Linux goes silent    |                                               |

The MCU firmware knows nothing about UDS or OBD2. It is a reliable frame pipe with honest error
reporting: the same role CANnectivity plays on the NUCLEO.

## 4. Hardware

| Part               | Choice                                                                  |
|--------------------|-------------------------------------------------------------------------|
| CAN controller     | STM32U585 FDCAN1: TX = PA12 (D4), RX = PA11 (D5), 3.3 V                  |
| Transceiver        | 3.3 V type, e.g. the SN65HVD230 module already used on the NUCLEO. **Remove its 120 Ω termination** |
| MS-CAN switching   | Phase 2: DPDT signal relay driven from an MCU GPIO through a transistor  |
| Power              | **USB-C power bank** (5 V; the board asks for 5 V / 3 A over USB PD). Not powered from OBD2 pin 16 |
| Ground             | Transceiver GND to OBD2 pin 5 (signal ground), also pin 4 (chassis ground) |
| MCU link           | Internal: LPUART1 with RTS/CTS (phase 1), SPI3 (option)                  |

Power notes:

- A power bank keeps the module independent of the car: cranking dips, load dumps and
  battery drain with the ignition off do not apply, and the module runs on the bench the same
  way as in the car.
- The ground connection to the OBD2 port is still required. Without it the transceiver has no
  common reference with the car's CAN bus, and the battery-powered board floats.
- Use a power bank that can deliver 3 A at 5 V. A weaker one may let the board brown out during
  Wi-Fi bursts (the datasheet warns that brief dips can cause resets). Some power banks switch off
  at low load; the UNO Q draws enough in normal use, but check this if the module will idle.
- Powering from the car (VIN accepts 7–24 V, on-board buck) remains possible later. It would need
  a fuse, reverse-polarity protection, a TVS diode for load dump, and power management when
  parked.

## 4a. The board as found (phase 0, 2026-12-20/21)

Read over SSH from a stock UNO Q (4 GB variant, host `unoq`, user `arduino`), then again after the
user updated the system packages (kernel 7.0.0 → 7.2.11).

| Item            | Finding                                                                      |
|-----------------|------------------------------------------------------------------------------|
| OS / kernel     | Debian 13 (trixie), kernel **`7.2.11-arduino1+`** (Arduino build, metapackage `linux-image-arduino`; was `7.0.0-g122c2c22d838`), Python 3.13 |
| Storage         | root and `/home` on one 9.8 GB partition, **full after the update (~70 MB free)**. Largest items: App Lab Docker images (2.3 GB, 1.6 GB unused), three installed kernels with modules (~260 MB), apt cache (94 MB) |
| Privileges      | `arduino` is in `sudo` (with a password), `dialout` and `gpiod`; no passwordless sudo, so system changes are done by the user |
| MCU UART        | **`/dev/ttyHS1`** (`qcom,geni-uart` at `4a88000`), `root:dialout 0660`. Held by `arduino-router` at 115200 baud |
| MCU SPI         | **`/dev/spidev0.0`** (GENI SPI at `4a94000`, devicetree compatible `arduino,unoq-mcu`), `root:root 0600` |
| Router services | `arduino-router.service` (owns `/dev/ttyHS1`), `arduino-router-serial.service` (requires it), `arduino-app-cli.service` (wants it) |
| MCU control GPIOs | gpiochip1: line 25 SWDIO, line 26 SWCLK, line 38 NRST, active low (from the OpenOCD config); **line 37 BOOT0** (confirmed: with it high the MCU runs the ST ROM bootloader at 0x0BF9xxxx); line 70 is driven high once the router is ready |
| OpenOCD         | `/opt/openocd/bin/openocd` 0.12.0+dev, `linuxgpiod` bit-banged SWD, config `/opt/openocd/openocd_gpiod.cfg` (sources `stm32u5x.cfg`); `arduino-debug` = that config + `reset_config srst_only srst_push_pull; init` |
| Arduino flash layout | Zephyr loader at 0x08000000, sketch at 0x08100000 (`flash_sketch.cfg` in the Arduino zephyr core 1.1.0) |
| Kernel CAN      | `CONFIG_CAN`, `CAN_RAW`, `CAN_BCM`, `CAN_GW`, `CAN_DEV` as modules; 7.2.11 adds `CAN_SLCAN` and `CAN_GS_USB`. **Not built: `CAN_VCAN`, `CAN_VXCAN`, `CAN_ISOTP`, `CAN_J1939`**. Module signing is not enabled |
| Kernel headers  | `linux-headers-<version>` per kernel from Arduino's apt repository; there is no headers metapackage following `linux-image-arduino` |
| Installed by the user | `can-utils`, `dkms`, `build-essential`, `linux-headers-7.2.11-arduino1+`; arduino-router disabled and masked |
| Phase 0 results | Zephyr blinky built on the PC, flashed and verified with `scripts/unoq-flash.sh` in ~5 s; GDB over an SSH tunnel (breakpoint on `main`, stepping); RTT console read with `scripts/unoq-rtt.sh`; `vcan` and `can-isotp` installed with DKMS, `ip link add ... type vcan` and ISO-TP sockets work; `unoq-mcu-boot.service` enabled |
| Disk after cleanup | 1.9 GB free (80 % used) |

Consequences for the design:

- The `vcan` + `canlinkd` plan (section 6.1) needs **out-of-tree modules**. `vcan.c` and `can-isotp`
  are taken from the v7.0 kernel sources, built against the matching headers and packaged with
  DKMS so they are rebuilt on kernel updates (section 6.2).
- The arduino user can flash and debug the MCU without sudo (`gpiod` group) and can open
  `/dev/ttyHS1` (`dialout`). Only disabling the router, installing packages and loading modules
  need sudo.
- Disk space is tight: free space first (unused Docker images, old kernels, apt cache), keep
  captures and build trees small, or move them to an external drive.
- With the router disabled, nothing drives BOOT0 low at boot, so after a power cycle the MCU
  would start the ROM bootloader. `unoq/systemd/unoq-mcu-boot.service` drives BOOT0 low and pulses
  NRST at boot; the flash script does the same before flashing.

## 5. MCU ↔ Linux link

### 5.1 Why not Arduino Bridge

Bridge (arduino-router, MessagePack-RPC) suits occasional function calls. It is a poor fit for a
frame stream:

- per-call overhead,
- no flow control semantics,
- tied to the Arduino core, while this firmware is plain Zephyr,
- the router service owns the UART.

can-car replaces the Arduino sketch loader on the MCU, so arduino-router has nothing to talk to
and is disabled. The loader can be restored on the board with
`arduino-cli burn-bootloader -b arduino:zephyr:unoq -P jlink`.

Taking over the UART (once, by the user):

```bash
sudo systemctl disable --now arduino-router.service arduino-router-serial.service arduino-router-serial.path
sudo systemctl mask arduino-router.service
```

`arduino-app-cli` (App Lab) keeps running but cannot reach the MCU. `canlinkd` then owns
`/dev/ttyHS1`, and at start it drives gpiochip1 line 37 low (boot from flash) the way the router
unit does.

### 5.2 Bandwidth

- Worst case on HS-CAN: 100 % load with 8-byte frames and 11-bit IDs, about 4,000–4,500 frames/s.
- Each frame takes about 20 bytes on the link (section 5.3), so about 90 KB/s, or about 0.9 Mbaud with
  10 bits per byte.
- An active MS-CAN at the same time adds about 25 %.
- Real load in the car is usually 30–60 %.

115200 baud (the Arduino default) would not cover this.

**Measured in phase 1 (2026-12-21), with the MCU's test generator and 8-byte frames:**

| Link baud rate | Maximum without loss | Margin over worst-case HS-CAN |
|----------------|----------------------|-------------------------------|
| 2 Mbaud        | ~9,200 frames/s      | ~2×                           |
| 3 Mbaud        | ~13,400 frames/s     | ~3×                           |
| **4 Mbaud** (default) | **~18,400 frames/s** | **~4×**                |

- RTS/CTS works on both sides: the Linux devicetree muxes four pins (TX, RX, CTS, RTS) to the
  GENI UART.
- No packet has failed its CRC in any test.
- A 60 s run at 5,000 frames/s (300,000 frames) lost nothing.
- Above the limit, losses show up where they should: in the MCU ring counter.

How it is built:

- **MCU:** interrupt-driven UART with the LPUART FIFO, no DMA. TX goes through a 32 KB ring.
- **MCU RX ring:** 4,096 frames (~80 KB). Frames are sent in batches of up to ~26, flushed every 1 ms or
  when a batch fills.
- **Drop counters** at every stage (MCU ring, link CRC, vcan write) are reported to Linux, so an
  incomplete capture is always visible.

### 5.3 Protocol ("canlink")

Each packet is COBS-encoded and ends with a 0x00 delimiter:

```
packet  = type:u8  payload  crc16:u16        (CRC-16/CCITT-FALSE over type+payload)
integers little-endian; channel = 0 (HS) / 1 (MS)
```

MCU → host:

| Type        | Payload                                                                        |
|-------------|--------------------------------------------------------------------------------|
| `HELLO`     | protocol version, firmware version, channel count, capabilities               |
| `RX_BATCH`  | n × { ts_us:u32, id:u32 (bit 31 extended, bit 30 RTR), ch:u8, flags:u8, len:u8, data[len] } |
| `TX_DONE`   | seq:u16, ts_us:u32, result:u8 (ok / aborted / bus-off / timeout)               |
| `STATUS`    | ch, state (active / warning / passive / bus-off / stopped), tec, rec, flags (started, host lost), mode, bit rate, counters (RX, TX, controller overrun, ring drops, TX errors, bus errors, test frames, bad host packets, host overflow), uptime; sent on every change and once per second |
| `ACK`/`NAK` | seq of the command, error code                                                 |

Host → MCU:

| Type        | Payload                                                                       |
|-------------|-------------------------------------------------------------------------------|
| `TX`        | ch, id, flags, len, data                                                       |
| `CONFIG`    | ch, bit rate, sample point, mode (listen-only / normal / loopback)             |
| `FILTERS`   | ch, list of id/mask pairs (empty = accept all)                                 |
| `START`/`STOP` | ch                                                                         |
| `BUS_SELECT`| hs / ms (phase 2: relay and bit rate)                                          |
| `HEARTBEAT` | sent every 500 ms                                                              |
| `HELLO`     | asks the MCU for its `HELLO`                                                   |
| `TEST_GEN`  | rate, count, length: the MCU generates numbered frames (ID 0x5A5) into its RX ring, for link tests without a bus |
| `RESET_STATS` | clears the counters                                                         |

Every host command starts with a 16-bit sequence number. The MCU answers with `ACK`/`NAK`, `TX`
with `TX_DONE`, and `HEARTBEAT` is not answered. The exact layouts are in
[`unoq/firmware/src/proto.h`](../unoq/firmware/src/proto.h) and
[`unoq/canlinkd/canlink_proto.py`](../unoq/canlinkd/canlink_proto.py).

Rules:

- **The MCU starts in listen-only mode, stopped.** It never acknowledges or transmits on the car's
  bus until the host explicitly asks for normal mode. `canlinkd` starts it in listen-only mode by
  default too.
- **Loopback mode** is the controller's internal loopback (`CAN_MODE_LOOPBACK | CAN_MODE_LISTENONLY`): the
  TX pin stays recessive, so it is safe while connected to the car.
- **Host watchdog:** after 2 s without `HEARTBEAT`, the MCU aborts pending TX and returns to
  listen-only mode. A crashed canlinkd cannot leave the bus in a strange state.
- **TX guard** (firmware 0.2.0): in normal mode, as soon as the bus is not error-active (error
  warning, error passive or bus-off, whether it got there while transmitting or already was), the
  MCU aborts pending TX, returns to listen-only and sets `STATUS_TX_GUARD` until the next `CONFIG`.
  Wrong bit rate or wiring therefore cannot keep producing error frames on the car's bus.
- **Timestamps:** a 32-bit µs counter (TIM2 at 1 MHz) wraps every 71 minutes. `canlinkd` does not use it
  yet: frames written into `vcan` get the kernel's arrival time, a few ms after reception because of
  batching. A capture mode that keeps the MCU timestamps is an open item (section 11).
- **CAN FD:** the KF uses classic CAN; the `flags` byte reserves FDF/BRS/ESI bits for later.

### 5.4 SPI option

If the UART turns out to be too slow or unreliable on the SoC side, the same packets go over
**SPI3**, with Linux as the master (`/dev/spidev0.0`, already bound to the MCU node; needs a udev rule
for non-root access) and the MCU as a DMA slave. A GPIO "data ready" line is
needed; per the datasheet, a JMISC 1.8 V MPU GPIO or a JCTL pin with level-compatible wiring. Only
the transport changes; `canlinkd`'s upper layers and everything above them stay the same. This is
not planned unless phase 1 measurements require it.

## 6. SocketCAN on Linux

### 6.1 How `can0` is created

**Phase 1 (implemented): `vcan` + `canlinkd` (user space).**

- **Interface:** `can-car-vcan.service` (system unit, root) creates `can0` (HS). `can1` (MS) follows
  in phase 2.
- **Daemon:** [`canlinkd`](../unoq/canlinkd/canlinkd.py) is Python with the standard library only, so
  nothing needs to be installed. It runs as a systemd **user** service of `arduino`, so
  `scripts/unoq-deploy.sh` can update and restart it over SSH without sudo.
- **RX:** received frames are written into `can0`.
- **TX:** frames that applications send on `can0` are read by `canlinkd` through a raw socket and
  sent as `TX` commands. Its own writes are not echoed back to it, so there is no loop. Other
  applications see a sent frame when it is sent; `TX_DONE` results are counted in the statistics.
- **Status and control:** a JSON-lines control socket (`$XDG_RUNTIME_DIR/canlinkd.sock`, i.e.
  `/run/user/1000/canlinkd.sock`) and the CLI [`canlink`](../unoq/canlinkd/canlink):
  - `canlink status`: bus state, TEC/REC, counters and losses at every stage
  - `canlink mode normal|listen|loopback`, `canlink bitrate 500000 [sample point]`
  - `canlink start|stop`, `canlink filters ID/MASK ...`, `canlink testgen RATE [COUNT]`,
    `canlink reset-stats`, and `--json` for scripts

  Real CAN state does not pass through `vcan`, because `ip -details link` always reports the same
  state there.
- **Configuration is held by the daemon.** It is pushed to the MCU after every `HELLO`, which also
  covers an MCU reset. When a `STATUS` differs from it (for example after the host watchdog forced
  listen-only mode), it is pushed again.
- **MTU:** on kernel 7.2 a new `vcan` interface defaults to the CAN XL MTU (2060). The vcan unit sets
  `mtu 16` (classic CAN), so applications cannot send CAN FD/XL frames the hardware path does not carry.
- **CPU:** at 5,000 frames/s the daemon uses about half of one Cortex-A53 core. That is fine for
  phase 1 (the board has four cores); a C rewrite of the frame path is an option if it matters.
- **One controller, two buses (phase 2):** the interface of the bus that is not selected is set
  administratively down. Sending on it fails with `ENETDOWN` instead of going silently to the wrong
  bus.

Why not SLCAN?

- `slcand` would give a real CAN netdev with no Linux code, and slcan reports bus state from kernel
  6.1 on.
- But the protocol is ASCII (about twice the bytes), and it cannot carry the batching, drop
  counters, watchdog or bus select.
- Kernel 7.2.11 builds `slcan`, so it could serve as a quick first test, but `vcan` is still needed
  for the chosen design.

**Later option: a kernel driver.** A small serdev-based CAN netdev driver for the same protocol would
make `ip link set can0 type can bitrate …` and the kernel's CAN error states work natively. Out-of-tree
modules are needed anyway, which makes this cheaper than it first looked, but `vcan` (unmodified
mainline code) plus a user-space daemon is still less kernel code to maintain. Revisit if `vcan`
proves limiting.

### 6.2 Kernel modules

Present in the stock kernel: `can`, `can-raw`, `can-bcm`, `can-gw`, `can-dev`.

Missing and built out of tree: **`vcan`** (required) and **`can-isotp`** (preferred).

- Sources: `drivers/net/can/vcan.c` and `net/can/isotp.c`, unchanged, from the stable tag v7.2.11.
- DKMS package in [`unoq/dkms/`](../unoq/dkms/README.md), so a kernel update rebuilds them (once the
  new kernel's headers are installed). Alternatively, hold the kernel package with `apt-mark hold`.
- Test-built on the board against `linux-headers-7.2.11-arduino1+`.
- No module signing is enforced, so `modprobe` works once the modules are installed.

Packages the user installs on the board:

```bash
sudo apt install can-utils dkms build-essential linux-headers-$(uname -r)
```

Without `can-isotp`, the pure-Python `can-isotp` library over a raw socket does the same job.
ISO-TP timing is not critical for a tester: the ECU waits up to about 1 s for flow control. Python
3.13 on the board already has the `socket.CAN_ISOTP` constants; only the kernel module is missing.

If Arduino later ships a kernel with these options enabled, the DKMS package is dropped.

### 6.3 Remote access from a PC

- `socketcand` on the UNO Q exposes `can0` over the network to SavvyCAN or to python-can's
  `socketcand` interface.
- Wireshark (with its ISO-TP/UDS dissectors) captures through SSH:
  `ssh unoq "tcpdump -U -i can0 -w -" | wireshark -k -i -`

## 7. MCU firmware ("canlink", Zephyr)

- Board `arduino_uno_q`, already in the Zephyr tree pinned by `west.yml`, so the existing manifest
  is reused.
Implemented in [`unoq/firmware/`](../unoq/firmware/) (version 0.1.0):

- Board `arduino_uno_q`, already in the Zephyr tree pinned by `west.yml`, so the existing manifest
  is reused.
- Devicetree overlay ([`boards/arduino_uno_q.overlay`](../unoq/firmware/boards/arduino_uno_q.overlay)):
  - `fdcan1` on PA12/PA11, kernel clock PLL1_Q = 160 MHz,
  - LPUART1 with its FIFO enabled,
  - TIM2 as a 1 MHz free-running counter for RX timestamps.
- Kconfig:
  - `CONFIG_CANLINK_UART_BAUD` (default 4,000,000),
  - `CONFIG_CANLINK_UART_FLOW_CONTROL` (default y),
  - `CONFIG_CANLINK_HOST_TIMEOUT_MS` (default 2000).

  The UART is configured at run time.
- Zephyr CAN API:
  - `can_add_rx_filter` (accept all: one standard and one extended filter),
  - `can_add_state_change_callback`,
  - `can_get_state` for TEC/REC,
  - `can_set_mode`,
  - `CONFIG_CAN_STATS` for overruns and bus errors.
- **One thread does all the work.** Interrupt handlers (CAN RX, TX completion, UART, test generator)
  only fill rings and wake it.
- Build variants:
  - release: `west build -b arduino_uno_q can-car/unoq/firmware`
  - debug, with logs over **SEGGER RTT**: add `-- -DEXTRA_CONF_FILE=debug.conf`. No extra wiring is
    needed, because Linux owns SWD (section 8).
- **LEDs:**
  - green blinks while started and is steady while stopped,
  - red lights for bus-off, error-passive or host lost.
- **Not done yet:** bus select (`BUS_SELECT` answers "not supported"); CAN FD.

## 8. Development workflow over SSH

The developer, or Claude Code, works on the PC and controls the board over SSH (host alias
`unoq`, key authentication only).

| Task              | How                                                                     |
|-------------------|-------------------------------------------------------------------------|
| Build firmware    | On the PC: `west build -b arduino_uno_q can-car/unoq/firmware`          |
| Flash             | `scp build/zephyr/zephyr.elf unoq:/tmp/` and OpenOCD on the board (command below), wrapped in `scripts/unoq-flash.sh`. No sudo needed (`gpiod` group) |
| Debug             | `ssh -L 13333:localhost:3333 unoq arduino-debug` (GDB server on the board), then on the PC `arm-zephyr-eabi-gdb build/zephyr/zephyr.elf -ex "target extended-remote :13333"`. `west debug -r openocd` would start a local OpenOCD, so it is not used. Stop the board's OpenOCD afterwards (Ctrl+C on the ssh session), because it holds the SWD GPIO lines |
| MCU logs          | [`scripts/unoq-rtt.sh`](../scripts/unoq-rtt.sh): OpenOCD RTT server on the board, read with `nc` in the same SSH session; Ctrl+C stops both (the counterpart of `rtt.sh`). Firmware needs `CONFIG_USE_SEGGER_RTT=y` with the RTT console or the RTT log backend |
| Deploy           | [`scripts/unoq-deploy.sh`](../scripts/unoq-deploy.sh): rsync `canlinkd`, `cx5diag`, `bin/` and the Claude Code files to `~/can-car`, install and restart the canlinkd user unit, show `canlink status`. Step-by-step setup from scratch: README, *Arduino UNO Q version* |
| Test without root | [`unoq/canlinkd/devtest.sh`](../unoq/canlinkd/devtest.sh) on the board: runs canlinkd and a command in a private network namespace with its own vcan `can0` (`unshare -rn`), e.g. `./devtest.sh -- './linktest.py --rate 8000'`. Stop the canlinkd service first, because both open `/dev/ttyHS1` |
| Link test         | `linktest.py`: test generator → link → canlinkd → `can0`, counts gaps and attributes losses to their stage |
| Linux logs        | `ssh unoq journalctl --user -fu canlinkd`                                |
| CAN tools         | `ssh unoq candump -ta can0`, `canlink status`, `cansniffer can0`          |
| Python code       | rsync to the board, run in a venv there; the same code runs on the PC against the NUCLEO |

[`scripts/unoq-flash.sh`](../scripts/unoq-flash.sh) copies the ELF to the board, drives BOOT0 low and
runs OpenOCD there, based on Arduino's `flash_bootloader.cfg` (it overwrites the Arduino loader at
0x08000000):

```bash
/opt/openocd/bin/openocd -s /opt/openocd -f openocd_gpiod.cfg \
  -c "reset_config srst_only srst_nogate srst_push_pull connect_assert_srst" \
  -c "init; reset halt; flash write_image erase /tmp/zephyr.elf; verify_image /tmp/zephyr.elf; reset run; shutdown"
```

SWD is bit-banged through GPIOs; flashing and verifying the 20 KB blinky took about 5 s.

Board discovery was done on 2026-12-20/21; the results are in section 4a.

The link test results are in section 5.2.

## 9. Higher-level software

### 9.1 Ready-made building blocks

| Need                          | Tool                                                                 |
|-------------------------------|----------------------------------------------------------------------|
| Frame access                  | **python-can** (`interface="socketcan"`), can-utils                  |
| ISO-TP                        | kernel `can-isotp` through the **can-isotp** package (`isotp.socket`), or its pure-Python stack |
| UDS (ISO 14229)               | **udsoncan**: services 0x10, 0x19, 0x14, 0x22, 0x3E and more        |
| ECU discovery                 | **caringcaribou** (`uds discovery`), **Scapy** automotive layer (`isotp_scan`, `UDS_Scanner`, `OBD_Scanner`) |
| OBD2 PID decoding             | python-OBD's decoder tables can be reused; its transport is ELM327-only, so it cannot talk to SocketCAN directly |
| Broadcast signal decoding     | **cantools** with a DBC; comma.ai **opendbc** has a Mazda 2017+ DBC (`mazda_2017.dbc`); check its signals against your own captures |
| Generic DTC text              | SAE J2012 code tables (P0xxx, U0xxx etc.). Mazda-specific codes are not publicly documented |
| Analysis and capture          | Wireshark, SavvyCAN (through socketcand)                              |

Nothing open-source does Mazda dealer-level diagnostics over SocketCAN. FORScan supports Mazda
well, but it is a closed Windows/Android tool for ELM327/J2534 adapters and cannot be used here. Mazda
module addresses for the KF are **not taken from guesswork**: the discovery scan finds the request and
response ID pairs on both buses, and the result is stored as a vehicle profile (`data/profiles/cx5-kf-2017.json`).

### 9.2 Examples of what the scripts look like

OBD2 engine speed (mode 01, PID 0x0C) over kernel ISO-TP:

```python
import isotp

s = isotp.socket(timeout=1)
s.set_opts(txpad=0x00)
s.bind("can0", isotp.Address(txid=0x7DF, rxid=0x7E8))  # functional request, PCM response
s.send(bytes([0x01, 0x0C]))
r = s.recv()                                            # 41 0C A B
print("rpm", ((r[2] << 8) | r[3]) / 4)
```

Reading DTCs from one module with udsoncan:

```python
import isotp
from udsoncan.client import Client
from udsoncan.connections import IsoTPSocketConnection

conn = IsoTPSocketConnection("can0", isotp.Address(txid=0x7E0, rxid=0x7E8))
with Client(conn, request_timeout=2) as client:
    client.change_session(3)                                   # extended session, if required
    resp = client.get_dtc_by_status_mask(0xFF)
    for dtc in resp.service_data.dtcs:
        print(f"{dtc.id_iso} status=0x{dtc.status.get_byte_as_int():02X}")
```

Finding diagnostic IDs on a bus:

```bash
caringcaribou -i can0 uds discovery -min 0x700 -max 0x7FF
```

Sniffing with decoded signals:

```python
import can, cantools

db = cantools.database.load_file("dbc/mazda_2017.dbc")
with can.Bus(interface="socketcan", channel="can0") as bus:
    for msg in bus:
        try:
            print(f"{msg.timestamp:.6f}", db.decode_message(msg.arbitration_id, msg.data))
        except KeyError:
            pass                                               # ID not in the DBC
```

All of these run unchanged against the NUCLEO adapter on a laptop. They are not installed on the
UNO Q (the image has no pip); `cx5diag` below needs none of them.

### 9.3 cx5diag: the project's own layer (implemented)

A Python package in `cx5diag/` that uses the **standard library only**: kernel ISO-TP through
`socket.CAN_ISOTP`, raw CAN through `socket.CAN_RAW`. It runs on the stock UNO Q image and on a PC
with the NUCLEO adapter (`CX5DIAG_INTERFACE=can0`, from the repository root).

| Module          | Content                                                                          |
|-----------------|----------------------------------------------------------------------------------|
| `isotp.py`      | ISO-TP channel (8-byte padding); every `send()` passes `safety.check()`          |
| `safety.py`     | service allow-list (section 10)                                                  |
| `obd2.py`       | modes 01/02/03/06/07/09/0A: up to six PIDs per request (falls back to one), freeze frame, monitor tests, readiness, VIN, calibration IDs, functional ECU discovery |
| `pids.py`       | PID table (~65 PIDs) incl. O2 sensors (0x13-0x1B), wide-band lambda (0x24-0x2B, 0x34-0x3B), commanded lambda, fuel system status, catalyst temperatures; groups `@basic @fuel @o2 @catalyst @air` |
| `mode06.py`     | mode 06 records: monitor and test names, unit scaling (UASID), pass/fail and margin from the raw values |
| `logger.py`, `logs.py` | background drive recording to `data/logs/*.csv` (renews the lease every 20 s), status, stop, analysis: statistics overall and in closed loop, O2 switching (0.45 V crossings, % rich), downsampled series |
| `uds.py`        | small UDS client: sessions, 0x22, 0x19 02, 0x14; NRC 0x78 (pending) and 0x21 (busy) |
| `dtc.py`        | J2012 code format, ISO 14229 status bits; no description tables yet              |
| `discovery.py`  | TesterPresent probe over 0x700–0x7F7 on a raw socket, answers on any ID          |
| `capture.py`    | candump-format log plus a per-ID summary (rate, last data, changing bytes)       |
| `bus.py`        | bus health from canlinkd or `ip -details link`; `transmitting()` (below)          |
| `profile.py`    | vehicle profile in `$CX5DIAG_DATA/profiles/` (default `data/`)                   |
| `api.py`        | the operations, returning JSON-ready dicts; the only thing the CLI and MCP call  |
| `__main__.py`   | CLI: `python3 -m cx5diag <command>`; commands health, info, status, dtc, pids, live, freeze, tests, record, record-status, record-stop, logs, analyze, scan, modules, name, mdtc, ident, did, capture, clear |
| `mcp_server.py` | MCP server (stdio), section 10                                                   |
| `sim.py`        | simulated car: OBD PCM (O2 sensors, freeze frame, mode 06 with a failing catalyst test, multi-PID answers) and TCM, UDS-only modules with NRC 0x78 and extended-session behaviour |

**Listen-only by default.** On the UNO Q canlinkd keeps the controller listen-only, so the adapter
never acknowledges or sends on the car's bus while it only sniffs. Every operation that sends runs
inside `bus.transmitting()`, which holds canlinkd's transmit lease (section 10.1). If a diagnostic
session was raised to extended, it is set back to default in a `finally`, also after an error. With
other adapters `transmitting()` is an exclusive `flock` between cx5diag processes.

**Data.** The vehicle profile (modules found, their names and notes) is versioned in
`data/profiles/`; captures (`data/captures/`) and drive logs (`data/logs/`) stay out of git. On the board the data lives in
`~/can-car/data`, which deployments never touch; `scripts/unoq-pull.sh` brings it into the repository.

**Tests.** `cx5diag/tests/run.sh`: decoding and safety tests anywhere; the simulator tests need
`vcan` and `can-isotp` and run in a private network namespace (`unshare -rn`) with their own `can0`,
so they touch neither the real interface nor canlinkd. All 33 pass on the UNO Q; the frame gate has
its own tests (`unoq/canlinkd/test_txgate.py`).

## 10. AI agent

The agent never sees raw frames. It calls the operations in `cx5diag.api` as MCP tools, and those
return decoded JSON:

| Tool                     | Purpose                                                         |
|--------------------------|-----------------------------------------------------------------|
| `bus_health`             | bus state, error counters, frame counts, losses                 |
| `vehicle_info`           | VIN, calibration IDs, ECUs answering OBD                        |
| `obd_status`             | MIL, DTC count, readiness monitors                              |
| `obd_dtcs`               | stored, pending and permanent DTCs of every OBD ECU             |
| `supported_pids`, `live_data` | supported PIDs and groups; sampled PIDs or groups with units |
| `freeze_frame`           | DTC that stored the freeze frame, conditions at that moment     |
| `monitor_tests`          | mode 06 results with limits and margins (O2, heaters, catalyst, misfire, EVAP) |
| `record_start`, `record_status`, `record_stop` | background drive recording           |
| `list_logs`, `analyze_log` | recorded drives; statistics and O2 switching analysis       |
| `scan_modules`           | discovery; updates the vehicle profile                          |
| `modules`, `name_module` | the profile; name a module once identified                      |
| `module_dtcs`            | UDS DTCs with status bits (falls back to the extended session)  |
| `module_identification`, `read_did` | identification DIDs F187–F195; any DID (0x22 only reads) |
| `capture`                | record traffic, return a per-ID summary                         |

The service allow-list (`cx5diag/safety.py`):

- Allowed: OBD-II modes 01, 02, 03, 05, 06, 07, 09, 0A; UDS 0x10 (default and extended session only),
  0x19, 0x22, 0x3E.
- Clearing DTCs (OBD mode 04, UDS 0x14): only from the CLI, `cx5diag clear <obd|module> --yes`.
  The MCP server has **no** clearing tool, so clearing always takes a person running the command;
  a `confirm` flag the agent could set itself would not be consent.
- Everything else is refused, in particular 0x11 (reset), 0x27 (security access),
  0x28 (communication control), 0x2E (write), 0x2F (I/O control), 0x31 (routines),
  0x34–0x37 (download/upload), 0x3D, 0x85 and the programming session.

### 10.0 Where the rules are enforced

| Layer | What it enforces | What it covers |
|-------|------------------|----------------|
| `cx5diag` (`IsoTp.send()`, discovery) | allow-list, early and with a clear error | cx5diag only |
| canlinkd frame gate (`txgate.py`, `--tx-policy diag`) | every frame written to `can0`, by any process (cansend, raw sockets): 11-bit IDs 0x700–0x7FF only; ISO-TP single and first frames must pass the same allow-list; consecutive frames only after an accepted first frame; clearing only under a lease taken with `allow_clear` (the CLI's `clear`) | everything on the board |
| canlinkd transmit lease | normal mode exists only while one client holds the lease: exclusive (others wait or get "busy"), ends when the client's connection closes (also on `kill -9`) or on its timeout, granted only on a healthy bus: error-active, frames received in the last 3 s, no bus errors in the last 5 s, current MCU status. `canlink mode normal` is refused | mode changes |
| firmware TX guard | normal mode only while the bus is error-active | bit rate or wiring mistakes, a stuck Linux side |
| firmware host watchdog | listen-only 2 s after canlinkd goes silent | canlinkd crash |

`canlinkd --tx-policy open` turns off the frame gate and allows `canlink mode normal` (bus checks
still apply), for bench experiments only.

What this does not cover: whoever has a shell on the board can stop canlinkd, start it with
`--tx-policy open` or reflash the MCU. In development, Claude Code on the PC has such a shell
through SSH; there the safeguard against deliberate misuse is Claude Code's own permission prompts
for shell commands, and the layers above protect against mistakes. The standalone agent of phase 3
gets the `api` functions only, no shell.

### 10.0a Engine data for fault finding (2.0 SkyActiv-G)

Inline four, bank 1 only: sensor 1 is the wide-band A/F sensor before the catalyst
(`lambda_b1s1`, PID 0x34 or 0x24), sensor 2 the switching O2 sensor after it (`o2_b1s2`, PID 0x15).
For a "sensor 2" fault the sequence is: DTCs, `freeze_frame`, `monitor_tests` (sensor response,
heater, catalyst efficiency, with margins), `live_data @o2` warm at idle and about 2500 rpm, then a
recorded drive analyzed for switching activity and fuel trims in closed loop.

Not available, by design: calibration maps (fuel and ignition tables) need memory reads (0x23) and
security access (0x27), both refused; diagnosis needs what the ECU commands and corrects (commanded
lambda, fuel trims), not its tables. Mazda-specific values such as injector pulse width are UDS
DIDs of the PCM; a read-only DID scan to find and identify them is an open item (section 11).

### 10.1 Development: Claude Code on the PC

The repository on the PC is the source of truth; the UNO Q only receives deployments. There is no
checkout on the board. The MCP server runs on the board and Claude Code on the PC reaches it over SSH:

```bash
scripts/unoq-deploy.sh      # canlinkd, cx5diag, bin/ wrappers, Claude Code files for the board
```

The repository's `.mcp.json` registers the server for Claude Code opened in the repository
(`ssh -o BatchMode=yes unoq can-car/bin/cx5diag-mcp`). After a deploy the running server keeps the
old code until it is reconnected (`/mcp`). Setup and the fix loop: README, *7a. Agent on the PC*.

The server is written against the MCP stdio transport with the standard library (no pip on the
board). Claude Code then has the diagnostic tools next to its usual SSH access for flashing, logs and
fixes. A missing capability is added to `cx5diag`, tested against the simulator, deployed, then used:
diagnostics are not written ad hoc in the car.

In the car the laptop and the UNO Q share a network (phone hotspot or the laptop's Wi-Fi).

### 10.1a Claude Code on the board

`scripts/unoq-deploy.sh` also installs, from `unoq/claude/`:

- `~/can-car/CLAUDE.md`: the car, the tools, the rules (no clearing, no raw frames, no touching
  canlinkd or the MCU, no edits of deployed code) and a diagnosis approach. It also states that
  the Arduino App Lab guide does not apply: that guide suggests starting apps or uploading
  sketches, which would overwrite the canlink firmware.
- `~/can-car/.mcp.json`: the cx5diag MCP server, started locally (no SSH).
- `~/can-car/.claude/settings.json`: allows the cx5diag CLI and MCP tools, `canlink status`,
  `candump` and the canlinkd journal without asking; denies `cx5diag clear`, can-utils senders,
  `canlink mode/bitrate/stop/filters`, stopping or restarting user services, `kill`, `sudo`,
  `gpioset`, OpenOCD, `arduino-debug`, `arduino-app-cli`, and edits of the deployed files.
  `.claude/settings.local.json` stays the user's own.

The Arduino image links its agent guide (`/etc/arduino-app-cli/AGENTS.md`) as the global
`~/.claude/CLAUDE.md`, so it would load in every session. On this board (one-time, by hand) the
link was moved to `~/ArduinoApps/CLAUDE.md`, where it still applies to App Lab work and follows
package updates, and `~/.claude/CLAUDE.md` is now a short regular file pointing to both. It has to
stay a regular file: the package's postinst recreates the link on upgrade only when nothing exists
at that path.

First run: `cd ~/can-car && ~/.local/bin/claude`, accept the folder trust dialog (until then the
allow rules are ignored) and approve the `cx5diag` MCP server. Both are the user's decisions; the
project cannot approve itself. Prefix rules guard against mistakes, not against deliberate
workarounds; the frame gate and transmit lease in canlinkd are what holds regardless.

### 10.2 Later: standalone (phase 3)

An agent loop on the board (Anthropic API, tool use, the same `api` functions, no shell access) with
a small web UI served to a phone on the hotspot: start a scan, read the report, confirm clearing DTCs.
Scans and captures work offline; the agent only adds interpretation when online. Every session
(requests, responses, conclusions) is logged.

## 11. Open items

- **PCM DID scan:** read-only sweep of UDS 0x22 DIDs on the PCM to find Mazda-specific values
  (injector pulse width, VVT angles, knock), identified by correlating them with known PIDs.
- **First test on a real bus:** transceiver on D4/D5, listen-only on the car's HS-CAN, then
  normal mode with an OBD2 request.
- **Capture with MCU timestamps:** `vcan` frames carry the kernel's arrival time. Options: a
  `canlink capture` command writing candump logs with MCU time, or the later kernel driver.
- **canlinkd CPU use** (~50 % of one core at 5,000 frames/s): fine for now; rewrite the frame
  path in C if the agent needs the headroom.
- What gpiochip1 line 70 signals to the MCU (driven high by the router once ready; probably unused by can-car).
- MS-CAN pins and bit rate on this car (measure).
- Power bank runtime with Wi-Fi active, and clean shutdown when the battery runs low.
- Relay type for phase 2, and whether to use two transceivers with standby pins instead.

## 12. Phases

| Phase | Content                                                                              | Done when |
|-------|--------------------------------------------------------------------------------------|-----------|
| 0     | **Done** 2026-12-21: board discovery, flash, GDB and RTT from the PC over SSH, `vcan`/`can-isotp` via DKMS | flash, GDB and RTT work from scripts; `modprobe vcan` works |
| 1     | `canlink` firmware (HS-CAN), `canlinkd` + `vcan`, link throughput test. **Bench part done** 2026-12-21: 0 drops up to ~18,400 frames/s at 4 Mbaud, TX in loopback, host watchdog; deployed as services (`can-car-vcan`, user `canlinkd`), recovers from an MCU reset; transmit lease, frame gate and TX guard (firmware 0.2.0); the TX guard itself is untested until a real bus | `candump can0` in the car |
| 2     | `cx5diag`: OBD2, discovery scan, DTC reading, MCP server; MS-CAN relay. **Software done** 2026-12-21: tested against the simulator on the UNO Q, MCP over SSH works | vehicle profile for the KF with modules on both buses |
| 3     | Standalone agent loop on the board, web UI for a phone                                | agent produces a diagnosis report from a real scan |
| 4     | Options: SPI transport, kernel driver, MCP2515 for simultaneous capture, power from the car | as needed |

## 13. Repository layout

```
unoq/firmware/      Zephyr application "canlink" (board arduino_uno_q)
unoq/canlinkd/      Linux daemon, canlink CLI, linktest.py, devtest.sh
unoq/systemd/       unoq-mcu-boot, can-car-vcan (system), canlinkd (user)
unoq/dkms/          out-of-tree vcan + can-isotp (DKMS)
unoq/bin/           cx5diag and cx5diag-mcp wrappers (deployed to ~/can-car/bin)
unoq/claude/        CLAUDE.md, .mcp.json and permissions for Claude Code on the board
cx5diag/            diagnostics package, CLI, MCP server, simulator, tests
data/profiles/      vehicle profiles (versioned); data/captures/ is gitignored
scripts/unoq-*.sh   flash, RTT, deploy, pull data over SSH
```
