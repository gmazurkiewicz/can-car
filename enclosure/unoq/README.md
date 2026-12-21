# Enclosure, UNO Q variant

3D-printable two-part enclosure for the Arduino UNO Q and the SN65HVD230 transceiver module
(HS-CAN). The parametric OpenSCAD model is `unoq-enclosure.scad`. The outside is about
101 × 63 × 29 mm. It has no display.

It is built the same way as the NUCLEO enclosure ([../README.md](../README.md)):

- **Base:** a low tray. It holds the boards and the OBD2 cable.
- **Lid:** a cap with full walls. It snaps onto a continuous lip on top of the base.

![preview](preview.png)

## Build the STL files

```bash
openscad -D 'part="base"' -o base.stl unoq-enclosure.scad
openscad -D 'part="lid"'  -o lid.stl  unoq-enclosure.scad
```

## Where the dimensions come from

| Item               | Source                                                                       |
|--------------------|------------------------------------------------------------------------------|
| UNO Q board, holes | Datasheet ABX00162/ABX00173, section 12: 68.58 × 53.34 mm, UNO hole pattern (4 × Ø3.2 mm), 3.6 mm chamfers on the right-hand corners |
| Headers            | Datasheet: 8.5 mm above the PCB                                              |
| Bottom connectors  | Datasheet drawing: 5 mm under the PCB (the text says "below 2 mm"). The board sits on 6 mm posts (`unoq_standoff_h`) |
| PCB thickness      | 1 mm, from the datasheet drawing and measured (`unoq_pcb_t`)                  |
| USB-C position     | Read off the drawing: centre 38 mm from the bottom edge (`usb_c_y`), checked on the board |
| LED matrix         | Read off the drawing: x 31.2–58.2, y 4.4–20.4 mm (`unoq_matrix`)            |
| RGB and power LEDs | Read off the drawing, numbered from the full pinout (ABX00162). RGB LEDs 1–4 in a row at x 64.9, y 42.2–47.9; power LED at x 2.2, y 31.3 (`unoq_rgb_leds`, `unoq_pwr_led`) |
| SN65HVD230 module  | Measured: 27 × 10 mm, no holes, goldpins pointing up, termination jumper on top next to the screw terminal |
| OBD2 cable         | 6.5 mm                                                                       |
| Inside height      | 10 mm above the header tops (`height_above_headers`)                         |

## Layout and mounting

- **UNO Q:** on the left, with its USB-C port facing the left wall. The opening there is
  13 × 7.5 mm, sized for the plug's overmold (`usb_c_open`). The board sits on four 6 mm posts,
  and their 2.7 mm pins go through its holes.
  - Two short clips, one on the left edge and one on the right, hold the board while the lid is
    off.
  - Three posts in the lid press the board down around the pins. The fourth hole, top left, is
    too close to the header for a post.
- **SN65HVD230:** to the right of the UNO Q, along Y. Its goldpins face the front and its screw
  terminal faces the back.
  - It rests 6 mm above the floor (`vp_raise`), which gives the clips their length.
  - It sits on a 1 mm ledge in a frame closed on all sides, with one clip on each long side.
- **OBD2 cable:** through the back wall, behind the screw terminal. A cable tie around the floor
  bridge gives strain relief.
- The USB-C opening and the cable hole sit on the base/lid joint and are cut from both parts.
  The lid closes over the cable.
- **LEDs:** the lid has openings with chamfered edges above them:
  - a window above the LED matrix,
  - a slot above the four RGB LEDs,
  - a round hole above the power LED.

  Set `matrix_window = "thin"` to keep a 0.4 mm skin over the matrix instead (the light shows
  through light-coloured filament), or `"none"`. Turn off the other openings with
  `led_holes = false`.
- **Vents:** slots in the front and back walls of the lid, because the UNO Q runs warm. Turn them
  off with `vents = false`.

## Wiring height

The ceiling is 18.5 mm above the UNO Q's PCB, which leaves 10 mm above the header tops. That
fits angled DuPont plugs, or short straight plugs with the wires soldered on. Full-length
straight plugs stand about 14 mm above the header and do not fit.

## Print and assembly

As for the NUCLEO enclosure: PETG, 0.2 mm layers, 4 perimeters, no supports. Print the base on
its floor and the lid on its top. Both texts are engraved and face the bed.

1. Press the UNO Q onto the pins until the clips click.
2. Press the transceiver into its frame.
3. Lay the OBD2 cable in the back-wall notch and tie it to the bridge.
4. Snap the lid on.
