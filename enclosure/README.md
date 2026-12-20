# Enclosure

3D-printable two-part enclosure (base + lid) for the NUCLEO-F303RE main board (ST-LINK snapped
off), the SN65HVD230 module (HS-CAN) and the MCP2515/TJA1050 module (MS-CAN), wired with DuPont
leads. Parametric OpenSCAD model: `can-car-enclosure.scad`.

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
| SN65HVD230 module     | measured 27 × 10 mm, no holes, goldpins 7 mm out of the left edge    |
| MCP2515 module        | measured 45 × 33 mm, holes 39 × 26.5 mm apart (assumed centred)      |
| Cable diameters       | **estimate** USB 4.5 mm, OBD2 6.5 mm (`usb_cable_d`, `obd_cable_d`) |
| Room above the boards | 24 mm for headers + DuPont housings + bent wires (`top_clearance`)  |

Both modules sit 5 mm above the floor in locating frames and are held by two snap clips each.
The MCP2515 module rests on four posts whose 2.5 mm pins go through its holes. The SN65HVD230
module rests on a 1 mm ledge along its edges (the jumper and solder joints underneath stay
free); its frame is open on the left, where the goldpins and DuPont housings
point towards the NUCLEO, and its screw terminal faces the OBD2 cable.

## Print and assembly

- PETG or ASA (a car interior gets hot in summer; PLA softens). 0.2 mm layers, 3 perimeters.
- Base: open side up. Lid: flat side down (it is exported already flipped). No supports needed.
- NUCLEO: no screws. It sits on three 10 mm posts whose 2.7 mm pins go through its holes, and
  four snap clips (two on the left edge, two on the right) hold it down. Press it straight down
  until the clips click; to remove it, push the clips outwards.
- Lid: snap fit, no screws. The lid skirt has two flexible tongues on each long side; their ridges
  click into grooves in the base walls. Open it with a fingernail or a flat screwdriver in the
  notch in a short wall. Too loose or too tight: change `lid_fit` (skirt gap) or `snap_d` (ridge).
- Strain relief: a cable tie through the tunnel in the floor bridge next to each cable hole.
- Light pipe: a short piece of 3 mm clear rod or transparent filament in the lid tube above LD2.
- Before closing: termination removed on both modules (see [../docs/wiring.md](../docs/wiring.md)).
