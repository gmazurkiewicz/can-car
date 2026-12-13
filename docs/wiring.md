# Wiring (NUCLEO-F303RE)

Check the morpho pin numbers against the board silkscreen or UM1724 ("Extension connectors").

## Channel 0: HS-CAN (bxCAN + SN65HVD230 "VP230" module)

Blue 4-pin module: header 3.3V / GND / CAN RX / CAN TX, screw terminal CANH / CANL. Everything
runs at 3.3 V, so it connects directly (PB8/PB9 are 5 V tolerant anyway).

| VP230 module | NUCLEO-F303RE           |
|--------------|-------------------------|
| 3.3V         | 3V3                     |
| GND          | GND                     |
| CAN TX       | PB9 (Arduino D14)       |
| CAN RX       | PB8 (Arduino D15)       |
| CANH         | OBD2 pin 6              |
| CANL         | OBD2 pin 14             |

On-board parts next to the chip:

- **"121" = 120 Ω termination, soldered permanently (no jumper).** Desolder it before connecting to
  the car. Afterwards the resistance between CANH and CANL of the unpowered module should read
  open, not 120 Ω.
- "103" = 10 kΩ, on these modules normally from the Rs pin (pin 8) to GND: slope-control mode. Leave it; these modules work
  at 500 kbit/s with it. If you ever see bit errors at 500k, bridging Rs to GND gives high-speed mode.

## Channel 1: MS-CAN (CEPARK MCP2515 + TJA1050 module, SPI1)

The module (silkscreen "MCP2515 CAN总线通信模块", cepark.com, 2013) has one VCC rail for both chips,
an 8.000 MHz crystal, a 7-pin header J1 (VCC GND CS SO SI SCK INT), a 120 Ω termination R5
with a jumper next to it, and an extra VCC/GND/KEY/LED header with a push button and LED.

| MCP2515 module (J1) | NUCLEO-F303RE         | Pull-up          |
|---------------------|-----------------------|------------------|
| VCC                 | 5V                    |                  |
| GND                 | GND                   |                  |
| SCK                 | PB3 (Arduino D3)      | 1 kΩ to 5V       |
| SI (MOSI)           | PB5 (Arduino D4)      | 1 kΩ to 5V       |
| CS                  | PB6 (Arduino D10)     | 1 kΩ to 5V       |
| SO (MISO)           | PB4 (Arduino D5)      | none             |
| INT                 | PA8 (Arduino D7)      | none             |
| CAN H (terminal)    | OBD2 pin 3            |                  |
| CAN L (terminal)    | OBD2 pin 11           |                  |

Leave the VCC/GND/KEY/LED header unconnected: it is a general-purpose button and LED, not needed.

### Why the pull-ups (voltage levels)

From the datasheets:

- TJA1050 needs VCC = 4.75–5.25 V, so the whole module must run from 5 V.
- MCP2515 at VDD = 5 V needs VIH ≥ 0.7 × VDD = **3.5 V** on SCK, SI and CS. A 3.3 V push-pull
  output from the STM32 is below that. The firmware therefore drives SCK, SI and CS as
  **open-drain** outputs, and the external 1 kΩ resistors pull them up to 5 V. This is allowed only
  on 5 V tolerant (FT) pins.
- SO and INT are 5 V push-pull outputs of the MCP2515. PB4 and PA8 are FT, so they can read 5 V
  directly.
- **Do not use PB12–PB15** (the "SPI2" pins on the morpho header): on the F303RE they are TTa,
  3.3 V only, and a 5 V module would damage them.
- Splitting the module supply (MCP2515 at 3.3 V, TJA1050 at 5 V) is not a good fix: the TJA1050
  RXD output swings to 5 V, above the MCP2515 absolute maximum of VDD + 1 V.

SPI runs at 1 MHz because of the RC rise time of the pull-ups. That is ample for a 125 kbit/s bus.

### Termination

R5 (marked "121" = 120 Ω) is the bus terminator, switched by the jumper next to it. **Remove the
jumper** before connecting to the car. Check with a multimeter between the CAN H and L terminals
of the unpowered module: with the jumper off it should read open (kΩ range or more), not 120 Ω.
If it still reads 120 Ω, desolder R5.

## USB (native, to the laptop)

| Cut USB cable  | NUCLEO-F303RE                 |
|----------------|-------------------------------|
| D− (white)     | PA11 (CN10-14)                |
| D+ (green)     | PA12 (CN10-12)                |
| GND (black)    | GND                           |
| VBUS (red)     | not connected                 |

Add a **1.5 kΩ resistor between PA12 (D+) and 3V3**: the STM32F303 has no internal D+ pull-up.

Power and programming go through the ST-LINK connector (a second USB cable to the laptop).

## OBD2

| OBD2 pin | Signal                          |
|----------|---------------------------------|
| 4, 5     | GND: **connect to board GND**   |
| 6 / 14   | HS-CAN H / L (500 kbit/s)       |
| 3 / 11   | MS-CAN H / L (125 kbit/s, Mazda)|
| 16       | +12 V: not used                 |

## Before connecting to the car

- **Remove the 120 Ω termination** on both modules (the "121" resistor on the VP230 module;
  the jumper next to R5 on the MCP2515 module). The car's bus is already terminated.
- With the ignition off, measure with a multimeter: about 60 Ω between pins 6–14 and 3–11.
- Do the first tests in listen-only mode (`scripts/can-up.sh` without `--tx`), with the car parked.
