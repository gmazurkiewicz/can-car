# Enclosure

3D-printable two-part enclosure for the NUCLEO-F303RE main board (ST-LINK snapped
off), the SN65HVD230 module (HS-CAN) and the MCP2515/TJA1050 module (MS-CAN), wired with DuPont
leads. Parametric OpenSCAD model: `can-car-enclosure.scad`. Outside about 153 × 72 × 52 mm.

- **Base:** a low tray (12 mm walls plus an 8 mm lip) that holds the boards and the cables.
- **Lid:** a cap with full walls that covers everything and snaps onto the lip of the base.

![preview](preview.png)

## Build the STL files

```bash
sudo apt install openscad
openscad -D 'part="base"' -o base.stl can-car-enclosure.scad
openscad -D 'part="lid"'  -o lid.stl  can-car-enclosure.scad
```

Open `can-car-enclosure.scad` in the OpenSCAD GUI with `part = "assembly"` to check the fit: the
boards are drawn as transparent ghosts.

## Where the dimensions come from

| Item                  | Source                                                              |
|-----------------------|---------------------------------------------------------------------|
| NUCLEO board, holes   | ST's MB1136 rev C PCB (`MB1136.PcbDoc`): 70 × 57 mm after the snap slot, 3 × Ø3.2 mm holes |
| LD2 (status LED)      | same PCB file; the lid has a light-pipe tube above it               |
| SN65HVD230 module     | measured 27 × 10 mm, no holes, goldpins pointing up                  |
| MCP2515 module        | measured 45 × 33 mm, holes 39 × 26.5 mm apart (assumed centred)      |
| Cable diameters       | USB 4.5 mm, OBD2 6.5 mm (`usb_cable_d`, `obd_cable_d`)              |
| NUCLEO morpho pins    | measured 8 mm under the board; the board sits on 10 mm posts        |
| Inside height         | 45 mm from the bottom ends of the morpho pins to the ceiling (`height_above_pins`) |

Both modules sit 5 mm above the floor in locating frames and are held by two snap clips each.
The MCP2515 module rests on four posts whose 2.5 mm pins go through its holes. The SN65HVD230
module rests on a 1 mm ledge along its edges (the jumper and solder joints underneath stay
free) in a frame closed on all sides; its goldpins point up and its screw terminal faces the
OBD2 cable.

## Print and assembly

- PETG or ASA (a car interior gets hot in summer; PLA softens). 0.2 mm layers, 3 perimeters.
- Base: open side up. Lid: top plate down (it is exported already flipped). No supports needed.
- NUCLEO: no screws. It sits on three 10 mm posts whose 2.7 mm pins go through its holes, and
  four snap clips (two on the left edge, two on the right) hold it down. Press it straight down
  until the clips click; to remove it, push the clips outwards.
- Lid: snap fit, no screws. The lip on top of the base walls has two flexible tongues on each
  long side; their ridges click into windows in the lid walls. To open, press the ridges in
  through the windows, or lever the lid up with a flat screwdriver in the notch at the bottom of
  a short lid wall. Too loose or too tight: change `snap_d` (ridge height) or `lid_fit`.
- Texts: "CAN you fix my Mazda?" on the lid top and "Yes, I CAN" under the base, engraved
  0.6 mm. Both faces lie on the print bed, so engraved text keeps them flat. For raised text set
  `text_style = "raised"`; the part then needs supports or another orientation.
- Strain relief: a cable tie through the tunnel in the floor bridge next to each cable hole.
- Light pipe: a short piece of 3 mm clear rod or transparent filament in the lid tube above LD2.
- Before closing: termination removed on both modules (see [../docs/wiring.md](../docs/wiring.md)).
