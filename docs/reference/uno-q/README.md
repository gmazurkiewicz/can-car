# Arduino UNO Q reference

Official documents (not committed; run `./fetch.sh` to download them here):

| File                               | Source                                                                   |
|------------------------------------|--------------------------------------------------------------------------|
| `ABX00162-ABX00173-datasheet.pdf`  | https://docs.arduino.cc/resources/datasheets/ABX00162-ABX00173-datasheet.pdf |
| `ABX00162-schematics.pdf`          | https://docs.arduino.cc/resources/schematics/ABX00162-schematics.pdf     |
| `ABX00162-full-pinout.pdf`         | https://docs.arduino.cc/resources/pinouts/ABX00162-full-pinout.pdf       |

Other sources:

- Zephyr board port: `zephyr/boards/arduino/uno_q/` in this workspace
  (https://docs.zephyrproject.org/latest/boards/arduino/uno_q/doc/index.html)
- remoteocd, the OpenOCD wrapper Arduino uses to flash the MCU: https://github.com/arduino/remoteocd
- arduino-router, the Bridge (MessagePack-RPC) service on Linux: https://github.com/arduino/arduino-router

## Facts used by the can-car design

Checked against the documents above (datasheet revision dated 19/12/2026, schematics, Zephyr
devicetree).

**MPU–MCU links** (schematic nets `MCU_SOC_LPUART1_*`, `MCU_SPI3_*`, `MCU_JTAG_*`):

| Link            | STM32U585 pins                                  | Notes                                       |
|-----------------|-------------------------------------------------|---------------------------------------------|
| LPUART1         | PG7 TX, PG8 RX, PG6 RTS, PG5 CTS                | hardware flow control; level-shifted to the 1.8 V SoC; used by Arduino Bridge in the stock setup |
| SPI3            | PG9 SCK, PG10 MISO, PB5 MOSI, PG12 NSS          | level-shifted (`MCU_SPI3_MOSI_1P8V/3P3V`)   |
| SWD + reset     | SWDIO, SWCLK, NRST, BOOT0                       | driven by the QRB2210 through level shifters (`*_1P8V` nets): Linux is the debug probe |

USART1 (PB6/PB7) goes to header pins D1/D0, not to the MPU. Zephyr uses it as the console.

**CAN:** one FDCAN controller (FDCAN1) on the STM32U585. On the JDIGITAL header it is
FDCAN1_TX = PA12 (D4) and FDCAN1_RX = PA11 (D5), at 3.3 V. Zephyr: `fdcan1` node,
`st,stm32-fdcan`, not enabled in the board devicetree (the application overlay enables it).

**Flashing and debugging:** the Linux side runs OpenOCD and drives SWD itself. Zephyr's
documentation starts the debug server with `arduino-debug` on the board (GDB on port 3333). The
documentation does not say which OpenOCD binary and config files that uses (found on the board, see
below).

**Power:** USB-C 5 V / 3 A, **VIN 7–24 V** (on-board buck, on JANALOG and JMEDIA), or 5 V on the 5V_SYS
pin. Brief dips below the minimum can cause resets.

**Not covered by the documents:** device nodes, services, OpenOCD setup and kernel CAN support.
These were read from the board and are in section 4a of
[../../uno-q-architecture.md](../../uno-q-architecture.md).
