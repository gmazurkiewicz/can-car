# Enclosure

3D-printable two-part enclosure for the NUCLEO-F303RE main board (ST-LINK snapped off), the
SN65HVD230 module (HS-CAN), the MCP2515/TJA1050 module (MS-CAN) and a 0.96" SSD1306 OLED, wired
with DuPont leads. Parametric OpenSCAD model: `can-car-enclosure.scad`. Outside about
140 × 68 × 51 mm.

- **Base:** a low tray (12 mm band plus an 8 mm lip) that holds the boards and the cables.
- **Lid:** a cap with full walls that covers everything and snaps onto the lip of the base. The
  OLED sits in the lid, above the CAN modules.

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
| OLED module           | **typical values, check them**: PCB 27.3 × 27.8 mm, active area 21.74 × 10.86 mm, 4 × Ø2 mm holes (`oled_*`) |

## Board mounting

All boards snap in; no screws.

- **Clips:** tapered (1.8 mm at the root, 1.1 mm under the hook), with a gusset behind the root
  and a small fillet in front of it. The hooks overlap the PCB by 0.8 mm (NUCLEO) and 0.6 mm
  (modules). Press a board straight down until the clips click; to remove it, push the clips
  outwards.
- **NUCLEO:** three 10 mm posts whose 2.7 mm pins go through its holes, and four clips (two on
  the left edge, two on the right; not on the rough snapped-off edge).
- **MCP2515:** 9 mm posts with 2.5 mm pins in its four holes; two clips on each long side, near
  the ends, clear of the goldpin header in the middle (`mcp_clip_x`).
- **SN65HVD230:** a 1 mm ledge along its edges (the jumper and solder joints underneath stay free)
  in a frame closed on all sides; one clip on each long side.
- **OLED:** in the lid, glass against the ceiling behind a window with chamfered edges. Four posts
  with pins go through its holes; melt the pin tips with a soldering iron (heat staking) or put
  a drop of glue on them.

Inner corners where surfaces meet (posts, frames, clips, floor and ceiling edges, the light-pipe
tube) have small fillets so that no sharp notch starts a crack.

## Print and assembly

- PETG or ASA (a car interior gets hot in summer; PLA softens). 0.2 mm layers, 4 perimeters
  (the walls are 4 × 0.45 mm = 1.8 mm; change `line_w` for another extrusion width).
- Base: open side up. Lid: top plate down (it is exported already flipped). No supports needed.
- Lid: snap fit. The lip of the base is one continuous wall (no cut tongues); its ridges click
  into windows in the lid walls. To open, lever the lid up with a flat screwdriver in the notch at
  the bottom of a short lid wall. Too loose or too tight: change `snap_d` (ridge height) or
  `lid_fit`.
- Cables: USB and OBD2 leave through the back wall, in the corner next to the SN65HVD230 module.
  Strain relief: a cable tie through the tunnel in the floor bridge in front of each hole. The
  bridges are as wide as the cables and sit at different distances from the wall (USB 13 mm,
  OBD2 5.5 mm), so each tie has room on both sides (`bridge_side`, `*_bridge_y`).
- Texts: "CAN you fix my Mazda?" on the lid top and "Yes, I CAN" under the base, engraved
  0.6 mm. Both faces lie on the print bed, so engraved text keeps them flat. For raised text set
  `text_style = "raised"`; the part then needs supports or another orientation.
- Light pipe: a short piece of 3 mm clear rod or transparent filament in the lid tube above LD2.
- Before closing: termination removed on both modules (see [../docs/wiring.md](../docs/wiring.md)).
