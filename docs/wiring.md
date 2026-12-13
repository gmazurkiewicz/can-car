# Wiring (NUCLEO-F303RE)

Check the morpho pin numbers against the board silkscreen or UM1724 ("Extension connectors").

## Channel 0: HS-CAN (bxCAN + VP230 / SN65HVD230 module)

| VP230 module | NUCLEO-F303RE           |
|--------------|-------------------------|
| 3V3          | 3V3                     |
| GND          | GND                     |
| CTX (TX)     | PB9 (Arduino D14)       |
| CRX (RX)     | PB8 (Arduino D15)       |
| CANH         | OBD2 pin 6              |
| CANL         | OBD2 pin 14             |

## Channel 1: MS-CAN (MCP2515 + TJA1050 module, SPI2)

| MCP2515 module | NUCLEO-F303RE              |
|----------------|----------------------------|
| VCC            | 5V (see note below)        |
| GND            | GND                        |
| SCK            | PB13 (CN10-30)             |
| SO (MISO)      | PB14 (CN10-28)             |
| SI (MOSI)      | PB15 (CN10-26)             |
| CS             | PB12 (CN10-16)             |
| INT            | PA8 (Arduino D7)           |
| CANH           | OBD2 pin 3                 |
| CANL           | OBD2 pin 11                |

**MCP2515 supply:** the TJA1050 needs 5 V. With the MCP2515 also at 5 V, its SPI inputs formally
need ~3.5 V high level, while the STM32 drives 3.3 V. It usually works, but it is out of spec.
In-spec variant: cut the VCC trace between the two chips on the module, power the MCP2515 from 3V3
and the TJA1050 from 5V. PB12–PB15 and PA8 are 5 V tolerant, so 5 V on MISO/INT is safe either way.

**Crystal:** read the marking on the module's crystal (8.000 or 16.000). The default is 8 MHz; for
16 MHz change `osc-freq` in `boards/nucleo_f303re.overlay` and rebuild.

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

- **Remove the 120 Ω termination** on both modules (usually R2 on the VP230 module, jumper J1 on
  the MCP2515 module). The car's bus is already terminated.
- With the ignition off, measure with a multimeter: about 60 Ω between pins 6–14 and 3–11.
- Do the first tests in listen-only mode (`scripts/can-up.sh` without `--tx`), with the car parked.
