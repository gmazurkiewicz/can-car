// can-car enclosure: NUCLEO-F303RE (ST-LINK snapped off) + SN65HVD230 module + MCP2515/TJA1050
// module + 0.96" SSD1306 OLED in the lid.
//
// Parametric OpenSCAD model. Render one part at a time:
//   openscad -D 'part="base"' -o base.stl can-car-enclosure.scad
//   openscad -D 'part="lid"'  -o lid.stl  can-car-enclosure.scad
// part = "assembly" (default) shows both parts plus ghost boards for checking the fit.
//
// Units: mm. Interior coordinates: origin at the inner bottom-left corner of the base,
// z = 0 on top of the floor. X runs along the long side: NUCLEO on the left, CAN modules on the
// right, cables leave through the back wall (+Y) next to the small transceiver module.
//
// The base is a low tray that holds the boards and the cables; the lid is a cap with full walls
// that covers everything and snaps onto a lip on top of the base walls.
//
// NUCLEO data comes from ST's MB1136 rev C PCB (MB1136.PcbDoc); module and cable sizes were
// measured. OLED sizes are typical values of the common 4-pin I2C module: CHECK THEM.
//
// Inner corners where two surfaces meet get small fillets (stepped, printable) against notches.

part = "assembly"; // [assembly, base, lid]

/* [Print] */
line_w    = 0.45;          // extrusion width
wall      = 4 * line_w;    // 4 perimeters: base lip and lid walls
floor_t   = 1.8;           // base floor
lid_t     = 1.8;           // lid plate
clr       = 0.4;           // general fit clearance
fillet    = 1.0;           // default fillet size at inner corners
$fn       = 48;

/* [NUCLEO-F303RE main board (ST-LINK part snapped off)] */
// From MB1136.PcbDoc: board 70 x 83 mm, snap slot at 57.0..58.0 mm from the bottom edge.
nucleo_size  = [70, 57.0];
nucleo_pcb_t = 1.6;
// Mounting holes, dia 3.2, relative to the bottom-left corner of the board
// (bottom = edge opposite the ST-LINK, Arduino D0-D15 headers on the right).
nucleo_holes = [[10.87, 54.57], [59.13, 53.30], [43.89, 2.50]];
nucleo_ld2   = [22.74, 38.06];   // LD2 user LED (green, PA5): the firmware status LED
nucleo_standoff_h = 10;          // posts under the board, 2 mm more than the pins
nucleo_pin_below  = 8;           // morpho pins measured 8 mm under the board
nucleo_pin_d      = 2.7;         // locating pins in the 3.2 mm holes
// Snap clips on the left and right edges (along the morpho headers), y from the bottom edge
// of the board. Not on the top edge: that is the rough snapped-off edge.
nucleo_clip_y     = [10, 42];
// Inside height from the bottom ends of the morpho pins to the ceiling (the lid plate).
height_above_pins = 45;

/* [Snap clips for the boards] */
clip_w        = 8;     // NUCLEO clip width
mclip_w       = 5;     // module clip width
clip_t_root   = 1.8;   // thickness at the root (tapered: stiff root, even bending)
clip_t_tip    = 1.1;   // thickness under the hook
clip_hook     = 1.2;   // hook depth from the clip face (overlap with the PCB = hook - clr)
mclip_hook    = 1.0;
clip_gusset_h = 2.0;   // gusset behind the clip root
clip_gusset_d = 1.5;

/* [SN65HVD230 "VP230" module (HS-CAN)] */
// Measured 27 x 10 mm, no holes. Goldpins point up at the left end, screw terminal at the
// right end. Rests on a ledge along its edges (jumper and solder joints underneath stay free).
vp_size     = [27, 10];
vp_pcb_t    = 1.6;
vp_ledge    = 1;
vp_clip_x   = [15];     // clip centres along the long sides, from the left end of the PCB

/* [MCP2515 + TJA1050 CEPARK module (MS-CAN)] */
// Measured 45 x 33 mm; holes 39 mm apart along the long side, 26.5 mm along the short side
// (assumed centred). Rests on posts with locating pins in the 3 mm holes.
mcp_size    = [45, 33];
mcp_pcb_t   = 1.6;
mcp_holes   = [for (x = [(45 - 39)/2, 45 - (45 - 39)/2]) for (y = [(33 - 26.5)/2, 33 - (33 - 26.5)/2]) [x, y]];
mcp_pin_d   = 2.5;
// Clips near the ends of both long sides, clear of the goldpin header in the middle.
mcp_clip_x  = [9, 36];

/* [Module mounting] */
module_raise  = 9;    // PCB underside above the floor (also gives the clips their length)
frame_t       = 1.6;  // locating frame around each module
frame_h       = 1.5;  // frame height above the module PCB top

/* [Cables: both leave through the back wall, next to the transceiver module] */
usb_cable_d  = 4.5;
obd_cable_d  = 6.5;
tie_w        = 4.0;   // cable tie width (strain relief)
tie_t        = 1.6;   // cable tie thickness
// Floor bridges for the cable ties: as wide as the cable (the tie wraps cable + bridge), spread
// over the corner and staggered, so each tie has room on both sides.
bridge_side  = 3.5;   // free space left of the USB bridge and right of the OBD2 bridge
usb_bridge_y = 13;    // bridge centre, distance from the back wall
obd_bridge_y = 5.5;

/* [Layout] */
gap_left   = 5;    // left wall to NUCLEO (room for the clips)
gap_mid    = 6;    // NUCLEO to modules
gap_right  = 2;    // modules to right wall
gap_y      = 1;    // NUCLEO to the long walls
mod_gap_y  = 2;    // module frames to the long walls (clip gussets)
module_gap = 5;    // between the two module frames

/* [Base/lid joint, snap fit] */
base_wall_h   = 12;    // height of the base band above the floor (covers the cable holes)
lip_h         = 8;     // lip on top of the base band, inside the lid walls
lid_fit       = 0.2;   // gap between lip and lid wall
snap_n        = 2;     // ridges per long side
snap_len      = 20;    // ridge length
snap_d        = 0.7;   // ridge height; it clicks into a window in the lid wall
pry_notch_w   = 12;    // notch at the bottom edge of the lid's short walls, to open it

/* [OLED 0.96" 128x64 SSD1306 I2C module, in the lid above the CAN modules] */
// CHECK with a caliper: these vary between sellers.
oled_pcb      = [27.3, 27.8];   // PCB, header (4 pins) along the top edge
oled_pcb_t    = 1.0;
oled_glass_t  = 1.3;            // glass on the front of the PCB
oled_aa       = [21.74, 10.86]; // active area
oled_aa_pos   = [2.78, 10.6];   // active area bottom-left corner on the PCB
oled_holes    = [[2, 2], [25.3, 2], [2, 25.8], [25.3, 25.8]];
oled_hole_d   = 2.0;
oled_margin   = 1.0;            // window larger than the active area, each side

/* [Options] */
light_pipe    = true;  // tube from the lid down to LD2 (put a 3 mm clear rod / filament in it)
light_pipe_d  = 3.2;

/* [Texts] */
top_lines     = ["CAN you fix", "my Mazda?"];   // on the lid, above the NUCLEO
top_size      = 7;
bottom_text   = "Yes, I CAN";                   // under the base
bottom_text_w = 100;
// "engraved" (default): cut into the surface. Both faces lie on the print bed, so they stay
// flat and need no supports. "raised": stands out, then the part needs supports.
text_style    = "engraved"; // [engraved, raised]
text_depth    = 0.6;
text_font     = "Liberation Sans:style=Bold";

// ---------------------------------------------------------------- derived layout
mod_frame = function(s) [s.x + 2*clr + 2*frame_t, s.y + 2*clr + 2*frame_t];
mcp_f = mod_frame(mcp_size);
vp_f  = mod_frame(vp_size);
mods_w = max(mcp_f.x, vp_f.x);
mods_d = mcp_f.y + module_gap + vp_f.y;

in_x = gap_left + nucleo_size.x + gap_mid + mods_w + gap_right;
in_y = max(nucleo_size.y + 2*gap_y, mods_d + 2*mod_gap_y);
in_z = nucleo_standoff_h - nucleo_pin_below + height_above_pins;   // floor to ceiling

nucleo_pos = [gap_left, gap_y];
mods_x     = gap_left + nucleo_size.x + gap_mid;
mcp_pos    = [mods_x, mod_gap_y];                                 // frame corner
vp_pos     = [mods_x, mcp_pos.y + mcp_f.y + module_gap];

band_t = wall + lid_fit + wall;   // base band: lip + gap + lid wall, so the outside is flush
out_x  = in_x + 2*band_t;
out_y  = in_y + 2*band_t;

snap_x = [for (i = [1 : snap_n]) in_x * i / (snap_n + 1)];
snap_z = base_wall_h + lip_h - 3;

// cables in the corner right of the transceiver module, leaving through the back wall
tie_bridge_h = tie_t + 0.4 + 1.2;
cable_zone_x0 = vp_pos.x + vp_f.x + 1;
usb_x = cable_zone_x0 + bridge_side + usb_cable_d/2;
obd_x = in_x - bridge_side - obd_cable_d/2;
cable_z = function(d) tie_bridge_h + d/2;

oled_c   = [mods_x + mods_w/2, in_y/2];       // OLED PCB centre
oled_pos = oled_c - oled_pcb/2;               // PCB bottom-left corner

echo(str("Interior ", in_x, " x ", in_y, " x ", in_z, " mm; outside ",
         out_x, " x ", out_y, " x ", in_z + floor_t + lid_t, " mm"));
// the bridges sit at different distances from the wall, so they may be close in X
assert(obd_x - obd_cable_d/2 - (usb_x + usb_cable_d/2) >= 0.5, "cable zone too small");
echo(str("Cable bridges: ", obd_x - obd_cable_d/2 - (usb_x + usb_cable_d/2), " mm apart"));

// ---------------------------------------------------------------- helpers
module interior_2d() { offset(1) offset(-1) square([in_x, in_y]); }

// Stepped fillet at the foot of a 2D shape standing on z = 0: the shape grown by up to r at
// the bottom, shrinking to nothing at height r. Grows both ways for a ring.
module foot_fillet(r = fillet, n = 4) {
    for (i = [0 : n - 1])
        translate([0, 0, i * r / n]) linear_extrude(r / n + 0.01)
            offset(delta = r * (1 - (i + 1) / n) + 0.01) children();
}

// Same, hanging from a ceiling at z = 0 downwards.
module head_fillet(r = fillet, n = 4) { mirror([0, 0, 1]) foot_fillet(r, n) children(); }

// Post with a locating pin (chamfered tip) through a PCB hole; filleted foot.
module pin_post(h, od, pin_d, pcb_t) {
    cylinder(h = h, d = od);
    foot_fillet(1.2) circle(d = od);
    cylinder(h = h + pcb_t + 0.8, d = pin_d);
    translate([0, 0, h + pcb_t + 0.8]) cylinder(h = 0.6, d1 = pin_d, d2 = pin_d - 0.8);
    // small fillet at the pin root that still fits in the hole
    translate([0, 0, h]) cylinder(h = 0.4, d1 = pin_d + 0.4, d2 = pin_d);
}

// Tapered cantilever snap clip standing on the floor. Local frame: the face towards the PCB is
// y = 0 (PCB on +y), the hook sticks out towards +y above z = top (PCB top surface), with a
// flat underside and a lead-in ramp. Gusset behind the root, small fillet in front of it.
module snap_clip(top, w, hook) {
    h = top + 0.3;
    t_at = function(z) clip_t_root - (clip_t_root - clip_t_tip) * z / h;
    hull() {
        translate([-w/2, -clip_t_root, 0]) cube([w, clip_t_root, 0.01]);
        translate([-w/2, -clip_t_tip, h - 0.01]) cube([w, clip_t_tip, 0.01]);
    }
    translate([0, 0, h]) hull() {
        translate([-w/2, -clip_t_tip, 0]) cube([w, clip_t_tip + hook, 0.6]);
        translate([-w/2, -clip_t_tip, 0.6 + 1.5 * hook]) cube([w, clip_t_tip, 0.01]);
    }
    hull() {
        translate([-w/2, -clip_t_root - clip_gusset_d, 0]) cube([w, clip_gusset_d + 0.5, 0.01]);
        translate([-w/2, -t_at(clip_gusset_h), clip_gusset_h]) cube([w, 0.5, 0.01]);
    }
    hull() {
        translate([-w/2, -0.5, 0]) cube([w, 0.5 + 0.6, 0.01]);
        translate([-w/2, -0.5, 0.6]) cube([w, 0.5, 0.01]);
    }
}

// Module holder: locating frame (with filleted foot), clips on both long sides at clip_x
// (from the left end of the PCB), and either posts with pins (holes) or an edge ledge.
module module_holder(s, pcb_t, clip_x, holes = [], ledge = 0) {
    f = mod_frame(s);
    top = module_raise + pcb_t;
    pcb0 = [frame_t + clr, frame_t + clr];     // PCB corner in the frame
    gap = mclip_w + 3;                         // frame cut-out around each clip
    module frame_2d() {
        difference() {
            square(f);
            translate([frame_t, frame_t]) square(f - [2*frame_t, 2*frame_t]);
            for (x = clip_x, y = [-1, f.y - frame_t - 1])
                translate([pcb0.x + x - gap/2, y]) square([gap, frame_t + 2]);
        }
    }
    linear_extrude(top + frame_h) frame_2d();
    foot_fillet(0.8) frame_2d();
    if (ledge > 0)
        difference() {
            translate([frame_t - 0.01, frame_t - 0.01, 0]) cube([f.x - 2*frame_t + 0.02, f.y - 2*frame_t + 0.02, module_raise]);
            translate([pcb0.x + ledge, pcb0.y + ledge, -1]) cube([s.x - 2*ledge, s.y - 2*ledge, module_raise + 2]);
            // keep the ledge away from the clips so they can flex
            for (x = clip_x, y = [-1, f.y - frame_t - clr - ledge - 0.01])
                translate([pcb0.x + x - gap/2, y, -1]) cube([gap, frame_t + clr + ledge + 1.01, module_raise + 2]);
        }
    for (x = clip_x) {
        translate([pcb0.x + x, pcb0.y - clr, 0]) snap_clip(top, mclip_w, mclip_hook);
        translate([pcb0.x + x, pcb0.y + s.y + clr, 0]) mirror([0, 1, 0]) snap_clip(top, mclip_w, mclip_hook);
    }
    for (h = holes)
        translate([pcb0.x + h.x, pcb0.y + h.y, 0]) pin_post(module_raise, 5.5, mcp_pin_d, pcb_t);
}

// Triangular ridge along X sticking out of a face at y = 0 towards -y.
module ridge(len, d) {
    rotate([90, 0, 90]) linear_extrude(len, center = true)
        polygon([[0, -d - 0.6], [-d, 0], [0, d + 0.6]]);
}

// Floor bridge with a tunnel for a cable tie, under a cable running along Y.
module tie_bridge(cable_d) {
    w = cable_d;              // across the cable
    l = tie_w + 3;            // along the cable
    difference() {
        union() {
            translate([-w/2, -l/2, 0]) cube([w, l, tie_bridge_h]);
            foot_fillet(0.6) translate([-w/2, -l/2]) square([w, l]);
        }
        translate([-w/2 - 2, -tie_w/2 - 0.3, -0.01]) cube([w + 4, tie_w + 0.6, tie_t + 0.4]);
    }
}

// Text on a face at z = 0 (outside = +z): engraved into it or raised from it.
module face_text(lines, size, raised, width = 0) {
    n = len(lines);
    translate([0, 0, raised ? -0.01 : -text_depth])
        linear_extrude(text_depth + 0.01 + (raised ? 0 : 1))
            for (i = [0 : n - 1])
                translate([0, (n - 1) / 2 * size * 1.5 - i * size * 1.5])
                    if (width > 0)
                        resize([width, 0], auto = true)
                            text(lines[i], size = size, font = text_font, halign = "center", valign = "center");
                    else
                        text(lines[i], size = size, font = text_font, halign = "center", valign = "center");
}

// ---------------------------------------------------------------- base
module base() {
    raised = text_style == "raised";
    difference() {
        union() {
            // floor + band (outside flush with the lid)
            translate([0, 0, -floor_t]) linear_extrude(floor_t + base_wall_h) offset(r = band_t) interior_2d();
            // lip
            translate([0, 0, base_wall_h - 0.01]) linear_extrude(lip_h + 0.01)
                difference() { offset(r = wall) interior_2d(); interior_2d(); }
            // fillet where the lip rises from the band top (outside)
            translate([0, 0, base_wall_h]) foot_fillet(0.6)
                difference() { offset(r = wall) interior_2d(); interior_2d(); }
            // snap ridges, on one continuous lip (no cut tongues)
            for (x = snap_x) {
                translate([x, -wall, snap_z]) ridge(snap_len, snap_d);
                translate([x, in_y + wall, snap_z]) mirror([0, 1, 0]) ridge(snap_len, snap_d);
            }
            if (raised)
                translate([in_x/2, in_y/2, -floor_t]) mirror([1, 0, 0]) mirror([0, 0, 1])
                    face_text([bottom_text], 10, true, bottom_text_w);
        }
        linear_extrude(in_z) interior_2d();
        // cable holes in the back wall
        for (c = [[usb_x, usb_cable_d], [obd_x, obd_cable_d]])
            translate([c[0], in_y - 1, cable_z(c[1])]) rotate([-90, 0, 0])
                cylinder(h = band_t + 2, d = c[1] + 2*clr);
        if (!raised)
            translate([in_x/2, in_y/2, -floor_t]) mirror([1, 0, 0]) mirror([0, 0, 1])
                face_text([bottom_text], 10, false, bottom_text_w);
    }
    // fillet along the floor/wall corner inside (kept inside: nothing grows out of the walls)
    difference() {
        intersection() {
            foot_fillet(1.2) difference() { offset(r = band_t) interior_2d(); interior_2d(); }
            linear_extrude(2) interior_2d();
        }
        for (c = [[usb_x, usb_cable_d], [obd_x, obd_cable_d]])
            translate([c[0], in_y - 1, cable_z(c[1])]) rotate([-90, 0, 0]) cylinder(h = 10, d = c[1] + 2*clr);
    }
    // NUCLEO: posts with locating pins + snap clips on the left and right edges
    for (h = nucleo_holes)
        translate([nucleo_pos.x + h.x, nucleo_pos.y + h.y, 0])
            pin_post(nucleo_standoff_h, 6, nucleo_pin_d, nucleo_pcb_t);
    for (y = nucleo_clip_y) {
        translate([nucleo_pos.x - clr, nucleo_pos.y + y, 0]) rotate([0, 0, -90])
            snap_clip(nucleo_standoff_h + nucleo_pcb_t, clip_w, clip_hook);
        translate([nucleo_pos.x + nucleo_size.x + clr, nucleo_pos.y + y, 0]) rotate([0, 0, 90])
            snap_clip(nucleo_standoff_h + nucleo_pcb_t, clip_w, clip_hook);
    }
    // module holders
    translate(mcp_pos) module_holder(mcp_size, mcp_pcb_t, mcp_clip_x, holes = mcp_holes);
    translate(vp_pos)  module_holder(vp_size, vp_pcb_t, vp_clip_x, ledge = vp_ledge);
    // cable-tie bridges
    translate([usb_x, in_y - usb_bridge_y, 0]) tie_bridge(usb_cable_d);
    translate([obd_x, in_y - obd_bridge_y, 0]) tie_bridge(obd_cable_d);
}

// ---------------------------------------------------------------- lid
// A cap: plate + walls (thickness `wall`) down to the top of the base band. The walls go over
// the base lip and have windows for its ridges. Modelled in place; "lid" part flips it.
module lid() {
    raised = text_style == "raised";
    led_top = nucleo_standoff_h + nucleo_pcb_t + 0.8;
    win_h = 2 * (snap_d + 0.6) + 0.6;
    inner = wall + lid_fit;            // lid wall inner face, as offset from the interior
    oled_win = oled_aa + 2 * [oled_margin, oled_margin];
    oled_win_c = oled_pos + oled_aa_pos + oled_aa / 2;
    difference() {
        union() {
            translate([0, 0, base_wall_h]) linear_extrude(in_z - base_wall_h + lid_t)
                offset(r = band_t) interior_2d();
            if (raised)
                translate([nucleo_pos.x + nucleo_size.x/2, in_y * 0.35, in_z + lid_t])
                    face_text(top_lines, top_size, true);
        }
        // hollow, with a chamfer at the bottom inner edge that clears the lip fillet
        translate([0, 0, base_wall_h - 1]) linear_extrude(in_z - base_wall_h + 1) offset(r = inner) interior_2d();
        for (i = [0 : 3])
            translate([0, 0, base_wall_h - 0.01 + i * 0.2]) linear_extrude(0.21)
                offset(r = inner + 0.8 - i * 0.2) interior_2d();
        // windows for the snap ridges
        for (x = snap_x, y = [-band_t - 1, in_y - 1])
            translate([x - (snap_len + 1)/2, y, snap_z - win_h/2]) cube([snap_len + 1, band_t + 2, win_h]);
        // pry notches at the bottom edge of the short walls
        for (x = [-band_t - 1, in_x - 1])
            translate([x, in_y/2 - pry_notch_w/2, base_wall_h - 1]) cube([band_t + 2, pry_notch_w, 2.5]);
        // light pipe
        if (light_pipe)
            translate([nucleo_pos.x + nucleo_ld2.x, nucleo_pos.y + nucleo_ld2.y, 0])
                cylinder(h = 100, d = light_pipe_d);
        // OLED window, chamfered outwards
        translate([oled_win_c.x, oled_win_c.y, in_z - 0.01])
            linear_extrude(lid_t + 0.02, scale = [(oled_win.x + 2*lid_t) / oled_win.x, (oled_win.y + 2*lid_t) / oled_win.y])
                square(oled_win, center = true);
        // texts and cable marks
        if (!raised)
            translate([nucleo_pos.x + nucleo_size.x/2, in_y * 0.35, in_z + lid_t])
                face_text(top_lines, top_size, false);
        translate([usb_x - 3, in_y - 3, in_z + lid_t]) face_text(["USB"], 2.5, false);
        translate([obd_x + 2, in_y - 3, in_z + lid_t]) face_text(["OBD2"], 2.5, false);
    }
    // fillet along the ceiling/wall corner inside
    intersection() {
        translate([0, 0, in_z]) head_fillet(1.0) difference() { offset(r = band_t) interior_2d(); offset(r = inner) interior_2d(); }
        translate([0, 0, in_z - 2]) linear_extrude(2.01) offset(r = inner) interior_2d();
    }
    // light pipe tube with a filleted root
    if (light_pipe)
        translate([nucleo_pos.x + nucleo_ld2.x, nucleo_pos.y + nucleo_ld2.y, 0])
            difference() {
                union() {
                    translate([0, 0, led_top + 1.5]) cylinder(h = in_z - led_top - 1.5, d = light_pipe_d + 2.4);
                    translate([0, 0, in_z]) head_fillet(1.2) circle(d = light_pipe_d + 2.4);
                }
                translate([0, 0, -1]) cylinder(h = 100, d = light_pipe_d);
            }
    // OLED: posts (glass thickness) with pins through the PCB holes; melt the pin tips with a
    // soldering iron (heat staking) or add a drop of glue to hold it
    for (h = oled_holes)
        translate([oled_pos.x + h.x, oled_pos.y + h.y, in_z]) mirror([0, 0, 1]) {
            cylinder(h = oled_glass_t, d = oled_hole_d + 2);
            foot_fillet(0.8) circle(d = oled_hole_d + 2);
            cylinder(h = oled_glass_t + oled_pcb_t + 1.5, d = oled_hole_d - 0.3);
        }
}

// ---------------------------------------------------------------- ghosts for checking
module ghosts() {
    color("royalblue", 0.6)
        translate([nucleo_pos.x, nucleo_pos.y, nucleo_standoff_h]) {
            cube([nucleo_size.x, nucleo_size.y, nucleo_pcb_t]);
            for (x = [3.25 - 1.27, 64.21 - 1.27]) {
                translate([x, 5.04 - 1.27, nucleo_pcb_t]) cube([5.08, 46, 2.5 + 14]);
                translate([x + 1, 5.04 - 1.27, -nucleo_pin_below]) cube([3, 46, nucleo_pin_below]);
            }
        }
    color("seagreen", 0.6) {
        translate([mcp_pos.x + frame_t + clr, mcp_pos.y + frame_t + clr, module_raise]) cube([mcp_size.x, mcp_size.y, mcp_pcb_t]);
        translate([vp_pos.x + frame_t + clr, vp_pos.y + frame_t + clr, module_raise]) {
            cube([vp_size.x, vp_size.y, vp_pcb_t]);
            color("black", 0.5) translate([1, vp_size.y/2 - 5.2, vp_pcb_t]) cube([2.6, 10.4, 2.5 + 14]);
        }
    }
    color("black", 0.6)
        translate([oled_pos.x, oled_pos.y, in_z - oled_glass_t - oled_pcb_t]) {
            cube([oled_pcb.x, oled_pcb.y, oled_pcb_t]);
            translate([0.3, 4.1, oled_pcb_t]) cube([26.7, 19.26, oled_glass_t]);
            translate([oled_pcb.x/2 - 5.1, oled_pcb.y - 2.5, -2.5 - 14]) cube([10.2, 2.6, 2.5 + 14]);
        }
}

if (part == "base") base();
else if (part == "lid") translate([0, 0, in_z + lid_t]) rotate([180, 0, 0]) lid();
else if (part == "none") ;   // for including this file from another one
else {
    color("gainsboro") base();
    ghosts();
    color("dimgray", 0.35) translate([0, 0, 30]) lid();
}
