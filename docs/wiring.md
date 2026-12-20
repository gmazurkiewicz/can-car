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
- Splitting the module supply (MCP2515 at 3.3 V, TJA1050 at 5 V) does not work on its own: the
  TJA1050 RXD output swings to 5 V, above the MCP2515 absolute maximum of VDD + 1 V. It works with
  a divider on RXD, see "Option: split supply" below.

SPI runs at 1 MHz because of the RC rise time of the pull-ups. That is ample for a 125 kbit/s bus.

### Option: split supply (MCP2515 at 3.3 V, TJA1050 at 5 V)

A board modification that puts the MCP2515 on 3.3 V, so SPI connects directly to the STM32 with
no pull-ups. Only the TJA1050 stays on 5 V. It needs no trace cuts: two TJA1050 pins are lifted
off their pads instead.

TJA1050 pinout (SO-8): 1 TXD, 2 GND, 3 VCC, 4 RXD, 5 Vref, 6 CANL, 7 CANH, 8 S.

1. **Pin 3 (VCC):** lift it off its pad and wire it to **+5V (CN7-18)**. The pad stays on the
   module's VCC rail, which now carries 3.3 V, and is left unused.
2. Solder **100 nF** between the lifted pin 3 and pin 2 (GND). The module's own decoupling
   capacitor now sits on the 3.3 V rail, not on the TJA1050.
3. **Pin 4 (RXD):** lift it and solder **1.8 kΩ** between the lifted pin and its pad. The pad still
   reaches MCP2515 RXCAN through the existing trace.
4. Solder **3.3 kΩ** from the pin 4 pad to GND (pin 2 is two pins away). The divider brings the
   5 V RXD level down to about 3.2 V. Keep the values in the low kΩ range: with 10k/20k the pin
   capacitance slows the edges.
5. Connect **J1 VCC to 3V3** instead of 5V. GND stays common through J1.

Pins 3 and 4 are adjacent: check that they are not bridged. Through-hole 1/8 W resistors are easier
to attach to a lifted pin than SMD parts.

Why the other lines need nothing:

- MCP2515 TXCAN (3.3 V) → TJA1050 TXD: TXD is TTL-compatible (VIH min 2.0 V). Its internal pull-up
  to 5 V only sources a negligible current into the MCP2515 output.
- SCK, SI, CS, SO and INT are all 3.3 V on both sides.

Check before use, with the module powered and the bus idle (recessive): 5 V on TJA1050 pin 3,
3.3 V on J1 VCC, about 3.2 V on MCP2515 pin 2 (RXCAN).

**The firmware must match.** Build with `scripts/build.sh --mscan 3v3`. It adds
`boards/mscan-3v3.overlay`, which makes SCK, SI and CS push-pull and runs SPI at 8 MHz
(the MCP2515 allows up to 10 MHz). Leave out the three 1 kΩ pull-ups to 5V.

Do not mix the two: an unmodified 5 V module with the `--mscan 3v3` firmware gets 3.3 V on
SCK/SI/CS, below its 3.5 V VIH, and fails to initialize. The boot log of a debug build names the
variant (for example `hsi-mscan3v3-debug`).

### Termination

R5 (marked "121" = 120 Ω) is the bus terminator, switched by the jumper next to it. **Remove the
jumper** before connecting to the car. Check with a multimeter between the CAN H and L terminals
of the unpowered module: with the jumper off it should read open (kΩ range or more), not 120 Ω.
If it still reads 120 Ω, desolder R5.

## USB and power (native USB, one cable to the laptop)

This setup assumes the ST-LINK part of the NUCLEO is snapped off. The native USB cable both powers
the board and carries the gs_usb traffic.

| Cut USB cable  | NUCLEO-F303RE                          |
|----------------|----------------------------------------|
| VBUS (red)     | E5V (CN7-6)                            |
| GND (black)    | GND (CN7-8, -19, -20)                  |
| D− (white)     | PA11 (CN10-14)                         |
| D+ (green)     | PA12 (CN10-12)                         |

- Add a **1.5 kΩ resistor between PA12 (D+) and 3V3**: the STM32F303 has no internal D+ pull-up.
- Put **JP5 on E5V (pins 2–3)** permanently. U5V came from the ST-LINK USB, which is gone.
- The MCP2515 module takes 5 V from **+5V (CN7-18)**, which is an output when the board runs from
  E5V. Total draw is roughly 150 mA; the firmware reports 250 mA to the host.

## Clock

The board's 8 MHz HSE normally comes from the ST-LINK MCO, which is lost when the ST-LINK part is
snapped off. Pick the firmware variant to match the hardware (`scripts/build.sh --clock ...`):

| `--clock` | Hardware                                                     | USB clock accuracy     |
|-----------|--------------------------------------------------------------|------------------------|
| `hsi`     | nothing (internal RC oscillator), default                    | ±1 %, out of spec      |
| `xtal`    | 8 MHz crystal on X3, C33/C34 = 20 pF, R35/R37 = 0 Ω, SB16/SB50/SB54/SB55 open | in spec |
| `mco`     | ST-LINK attached, or its MCO wired to CN7-29 (SB55 closed)   | in spec                |

With `hsi`, USB usually enumerates, but full-speed USB requires ±0.25 %, so expect occasional
enumeration or transfer problems. Fit the crystal for permanent use.

This board is **MB1136 C-02** (sticker on the bottom), configured for the ST-LINK MCO: SB16, SB50
and SB54 closed, SB55 open, R35/R37 not fitted. For `hsi` nothing has to change: PF0 is unused and
the cut MCO trace on it does no harm. For `xtal`, open SB16, SB50 and SB54 (UM1724, "OSC clock
supply"). For `mco` over a wire, close SB55 so that CN7-29 reaches PF0.

## Programming and logs (snapped-off ST-LINK over wires)

Remove **both CN2 jumpers** on the ST-LINK part, then wire its SWD header CN4 to the target:

| ST-LINK CN4      | NUCLEO-F303RE CN7                 |
|------------------|-----------------------------------|
| 1 VDD_TARGET     | 16 (+3V3), voltage sense only     |
| 2 SWCLK          | 15 (PA14)                         |
| 3 GND            | 19 or 20 (GND)                    |
| 4 SWDIO          | 13 (PA13)                         |
| 5 NRST           | 14 (RESET)                        |
| 6 SWO            | not connected (PB3 is SPI SCK)    |

The ST-LINK is powered from its own USB cable; the target from the native USB cable. The ST-LINK
is only needed for flashing (`scripts/flash.sh`) and for logs of a debug build (`scripts/rtt.sh`).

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
