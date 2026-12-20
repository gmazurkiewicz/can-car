// can-car enclosure: NUCLEO-F303RE (ST-LINK snapped off) + SN65HVD230 module + MCP2515/TJA1050 module.
//
// Parametric OpenSCAD model. Render one part at a time:
//   openscad -D 'part="base"' -o base.stl can-car-enclosure.scad
//   openscad -D 'part="lid"'  -o lid.stl  can-car-enclosure.scad
// part = "assembly" (default) shows both parts plus ghost boards for checking the fit.
//
// Units: mm. Interior coordinates: origin at the inner bottom-left corner of the base,
// z = 0 on top of the floor. X runs along the long side (USB cable left, OBD2 cable right).
//
// NUCLEO data comes from ST's MB1136 rev C PCB (MB1136.PcbDoc); module and cable sizes were
// measured.
//
// The base is a low tray that holds the boards and the cables; the lid is a cap with full
// walls that covers everything and snaps onto a lip on top of the base walls.

part = "assembly"; // [assembly, base, lid]

/* [Print] */
wall      = 2.4;   // side walls
floor_t   = 2.4;   // base floor
lid_t     = 2.4;   // lid plate
clr       = 0.4;   // general fit clearance
$fn       = 48;

/* [NUCLEO-F303RE main board (ST-LINK part snapped off)] */
// From MB1136.PcbDoc: board 70 x 83 mm, snap slot at 57.0..58.0 mm from the bottom edge.
nucleo_size  = [70, 57.0];
nucleo_pcb_t = 1.6;
// Mounting holes, dia 3.2 (M3), relative to the bottom-left corner of the board
// (bottom = edge opposite the ST-LINK, Arduino D0-D15 headers on the right).
nucleo_holes = [[10.87, 54.57], [59.13, 53.30], [43.89, 2.50]];
// LD2 user LED (green, PA5): the status LED of the firmware.
nucleo_ld2   = [22.74, 38.06];
// B2 reset button
nucleo_reset = [43.25, 53.30];
// Morpho pins stick out under the board; the standoffs must clear them.
nucleo_standoff_h = 10;   // posts under the board, 2 mm more than the pins
nucleo_pin_below  = 8;    // morpho pins measured 8 mm under the board
// Inside height from the bottom ends of the morpho pins to the ceiling (the lid plate).
height_above_pins = 45;

/* [SN65HVD230 "VP230" module (HS-CAN)] */
// Measured 27 x 10 mm, no holes. Goldpins point up at the left end, screw terminal at the
// right end (OBD2 side). Closed frame like the MCP2515 module.
vp_size     = [27, 10];
vp_pcb_t    = 1.6;
vp_holes    = [];
vp_ledge    = 1;        // support ledge under the PCB edge (the jumper and solder joints in the middle stay free)

/* [MCP2515 + TJA1050 CEPARK module (MS-CAN)] */
// Measured 45 x 33 mm; holes 39 mm apart along the long side, 26.5 mm along the short side
// (assumed centred on the board). The holes sit on posts with locating pins.
mcp_size   = [45, 33];
mcp_pcb_t  = 1.6;
mcp_holes  = [for (x = [(45 - 39)/2, 45 - (45 - 39)/2]) for (y = [(33 - 26.5)/2, 33 - (33 - 26.5)/2]) [x, y]];
mcp_pin_d  = 2.5;       // locating pin; fits holes of 2.7 mm and up

/* [Module mounting] */
module_raise  = 5;    // solder joints under the modules (also the clip spring length)
frame_t       = 1.6;  // locating frame around each module
frame_h       = 2.0;  // frame height above the module PCB top
clip_w        = 6;
clip_t        = 1.0;  // snap clip thickness (flex)
clip_hook     = 0.9;  // hook depth from the frame inner face (overlap = clip_hook - clr)

/* [Cables] */
usb_cable_d  = 4.5;   // cut USB cable
obd_cable_d  = 6.5;   // OBD2 cable
tie_w        = 4.0;   // cable tie width (strain relief)
tie_t        = 1.6;   // cable tie thickness

/* [Layout] */
gap_left   = 9;    // between left wall and NUCLEO (USB cable)
gap_mid    = 6;    // between NUCLEO and modules
gap_right  = 14;   // between modules and right wall (OBD2 cable and its cable tie)
gap_y      = 5;    // above/below the boards
module_gap = 6;    // between the two modules

/* [Base/lid split, snap fit] */
base_wall_h   = 12;    // base wall height above the floor (covers the cable holes)
lip_h         = 8;     // lip on top of the base walls, inside the lid walls
lip_t         = 1.2;   // lip thickness (inner part of the wall; the lid wall covers the rest)
lid_fit       = 0.2;   // gap between lip and lid wall
snap_w        = 16;    // width of each snap tongue (cut out of the lip)
snap_n        = 2;     // tongues per long side
snap_d        = 0.8;   // ridge height on the tongue; it clicks into a window in the lid wall
snap_slot     = 1.0;   // slots that free the tongue so it can flex
pry_notch_w   = 12;    // notch at the bottom edge of the lid's short walls, to open it

/* [Options] */
nucleo_pin_d    = 2.7;   // locating pins in the 3.2 mm NUCLEO holes
// NUCLEO snap clips on the left and right edges (along the morpho headers), y from the
// bottom edge of the board. Not on the top edge: that is the rough snapped-off edge.
nucleo_clip_y   = [12, 32];
nucleo_clip_w   = 8;
nucleo_clip_t   = 1.2;
nucleo_clip_hook = 1.0;  // overlap with the PCB = hook - clr
light_pipe    = true;  // tube from the lid down to LD2 (put a 3 mm clear rod / filament in it)
light_pipe_d  = 3.2;
reset_hole    = false; // paper-clip hole above the reset button

/* [Texts] */
top_text      = "CAN you fix my Mazda?";   // on the lid top
bottom_text   = "Yes, I CAN";              // under the base
// "engraved" (default): cut into the surface. Both faces lie on the print bed, so they stay
// flat and need no supports. "raised": stands out of the surface, but then the part no longer
// lies flat on the bed (print it with supports, or change the orientation).
text_style    = "engraved"; // [engraved, raised]
text_depth    = 0.6;
text_font     = "Liberation Sans:style=Bold";
top_text_w    = 100;   // text width on the lid (leaves room for the USB / OBD2 marks)
bottom_text_w = 110;

// ---------------------------------------------------------------- derived layout
mod_frame = function(s) [s.x + 2*clr + 2*frame_t, s.y + 2*clr + 2*frame_t];
mcp_f = mod_frame(mcp_size);
vp_f  = mod_frame(vp_size);
mods_w = max(mcp_f.x, vp_f.x);
mods_d = mcp_f.y + module_gap + vp_f.y;

in_x = gap_left + nucleo_size.x + gap_mid + mods_w + gap_right;
in_y = max(nucleo_size.y, mods_d) + 2*gap_y;
in_z = nucleo_standoff_h - nucleo_pin_below + height_above_pins;   // floor to ceiling

nucleo_pos = [gap_left, (in_y - nucleo_size.y)/2];
mods_x     = gap_left + nucleo_size.x + gap_mid;
mcp_pos    = [mods_x, (in_y - mods_d)/2];                       // frame corner
vp_pos     = [mods_x, mcp_pos.y + mcp_f.y + module_gap];

out_x = in_x + 2*wall;
out_y = in_y + 2*wall;

// snap tongues on the long (y) sides of the lip: x centres, ridge z centre
snap_x = [for (i = [1 : snap_n]) in_x * i / (snap_n + 1)];
snap_z = base_wall_h + lip_h - 2.5;

// cable entries: [y, diameter, wall side (-1 left, +1 right)]
tie_bridge_h = 3;
usb_y = nucleo_pos.y + nucleo_size.y * 0.75;   // near E5V / PA11 / PA12 side
obd_y = in_y / 2;
cable_z = function(d) tie_bridge_h + d/2;

echo(str("Interior ", in_x, " x ", in_y, " x ", in_z, " mm; outside ",
         out_x, " x ", out_y, " x ", in_z + floor_t + lid_t, " mm; base ",
         base_wall_h + lip_h + floor_t, " mm tall, lid ", in_z - base_wall_h + lid_t, " mm tall"));

// ---------------------------------------------------------------- helpers
module rrect(s, r, h) {
    linear_extrude(h) offset(r) offset(-r) square(s);
}

// Ring between the interior outline grown by a and by b (a < b), height h.
module ring(a, b, h) {
    linear_extrude(h) difference() {
        offset(b) interior_2d();
        offset(a) interior_2d();
    }
}

// Interior outline: in_x x in_y with 1 mm corner radius (same as the interior cut).
module interior_2d() {
    offset(1) offset(-1) square([in_x, in_y]);
}

// Post with a locating pin (chamfered tip) that goes through a PCB hole.
module pin_post(h, od, pin_d, pcb_t) {
    cylinder(h = h, d = od);
    cylinder(h = h + pcb_t + 0.8, d = pin_d);
    translate([0, 0, h + pcb_t + 0.8]) cylinder(h = 0.6, d1 = pin_d, d2 = pin_d - 0.8);
}

// Cantilever snap clip standing on the floor. Local frame: body in y = [-t, 0], the hook
// sticks out towards +y above z = top (the PCB top surface), with a lead-in ramp.
module snap_clip(top, w, t, hook) {
    translate([-w/2, -t, 0]) cube([w, t, top + 0.3]);
    translate([-w/2, -t, top + 0.3])
        hull() {
            cube([w, t + hook, 0.5]);
            translate([0, 0, 2.3]) cube([w, t, 0.01]);
        }
}

// Locating frame with two snap clips on the long sides. With holes: posts with locating pins
// instead of the support rails. open_left: no frame wall on the left side (pins sticking out).
// ledge > 0: a ledge of that width under the PCB edge, all round (not on an open side),
// instead of rails; the underside of the PCB stays free apart from that strip.
module module_holder(s, pcb_t, holes = [], open_left = false, ledge = 0) {
    f = mod_frame(s);
    top = module_raise + pcb_t;
    if (ledge > 0)
        difference() {
            translate([frame_t - 0.01, frame_t - 0.01, 0]) cube([f.x - 2*frame_t + 0.02, f.y - 2*frame_t + 0.02, module_raise]);
            translate([frame_t + clr + ledge, frame_t + clr + ledge, -1])
                cube([s.x - 2*ledge, s.y - 2*ledge, module_raise + 2]);
            if (open_left) translate([-1, frame_t + clr + ledge, -1]) cube([frame_t + clr + ledge + 1.01, s.y - 2*ledge, module_raise + 2]);
            // leave the clip cut-outs free so the clips can still flex
            for (y = [-1, f.y - frame_t - clr - ledge - 0.01])
                translate([f.x/2 - clip_w/2 - 1, y, -1]) cube([clip_w + 2, frame_t + clr + ledge + 1.01, module_raise + 2]);
        }
    // support rails along the short edges
    else if (len(holes) == 0)
        for (x = [frame_t + clr, f.x - frame_t - clr - 3])
            translate([x, frame_t, 0]) cube([3, f.y - 2*frame_t, module_raise]);
    // frame
    difference() {
        cube([f.x, f.y, top + frame_h]);
        translate([frame_t, frame_t, -1]) cube([f.x - 2*frame_t, f.y - 2*frame_t, 50]);
        // cut-outs in the frame for the clips and for wires leaving the module
        for (y = [-1, f.y - frame_t - 1])
            translate([f.x/2 - clip_w/2 - 1, y, -1]) cube([clip_w + 2, frame_t + 2, 50]);
        if (open_left)
            translate([-1, frame_t, module_raise - 0.5]) cube([frame_t + 2, f.y - 2*frame_t, 50]);
    }
    // snap clips: thin cantilevers with a hook above the PCB
    for (side = [0, 1]) {
        y0 = side == 0 ? frame_t - clip_t : f.y - frame_t;
        translate([f.x/2 - clip_w/2, y0, 0]) {
            cube([clip_w, clip_t, top + 0.3]);
            // hook overlaps the clip so the two form one solid; ramp on top as lead-in
            translate([0, 0, top + 0.3])
                hull() {
                    translate([0, side == 0 ? 0 : -clip_hook, 0]) cube([clip_w, clip_t + clip_hook, 0.5]);
                    translate([0, 0, 2.3]) cube([clip_w, clip_t, 0.01]);
                }
        }
    }
    // posts with locating pins under the holes
    for (h = holes)
        translate([frame_t + clr + h.x, frame_t + clr + h.y, 0]) {
            cylinder(h = module_raise, d = 5.5);
            cylinder(h = top + 0.8, d = mcp_pin_d);
            translate([0, 0, top + 0.8]) cylinder(h = 0.6, d1 = mcp_pin_d, d2 = mcp_pin_d - 0.8);
        }
}

// Triangular ridge along X, pointing towards -y (apex depth d, base height 2*d+1).
// The ridge sticks out of a face at y = 0 towards -y.
module ridge(len, d) {
    rotate([90, 0, 90]) linear_extrude(len, center = true)
        polygon([[0, -d - 0.5], [-d, 0], [0, d + 0.5]]);
}

// Bridge on the floor with a tunnel for a cable tie, under the cable.
module tie_bridge(len = 10) {
    difference() {
        translate([-len/2, -5, 0]) cube([len, 10, tie_bridge_h]);
        translate([-tie_w/2 - 0.3, -6, -0.01]) cube([tie_w + 0.6, 12, tie_t + 0.4]);
    }
}

// Text of a given width on a face: engraved into it or raised from it. Local frame: the face
// is z = 0, the outside is +z.
module face_text(t, w, size = 10, raised = false) {
    translate([0, 0, raised ? -0.01 : -text_depth])
        linear_extrude(text_depth + 0.01 + (raised ? 0 : 1))
            resize([w, 0], auto = true)
                text(t, size = size, font = text_font, halign = "center", valign = "center");
}

// ---------------------------------------------------------------- base
module base() {
    raised = text_style == "raised";
    // bottom text, read from below (mirrored in X)
    if (raised)
        translate([in_x/2, in_y/2, -floor_t]) mirror([1, 0, 0]) mirror([0, 0, 1])
            face_text(bottom_text, bottom_text_w, raised = true);
    difference() {
        union() {
            translate([-wall, -wall, -floor_t]) rrect([out_x, out_y], 3, floor_t + base_wall_h);
            // lip on the inner part of the wall, with snap tongues on the long sides
            translate([0, 0, base_wall_h - 0.01]) ring(0, lip_t, lip_h + 0.01);
            for (x = snap_x) {
                translate([x, -lip_t, snap_z]) ridge(snap_w, snap_d);
                translate([x, in_y + lip_t, snap_z]) mirror([0, 1, 0]) ridge(snap_w, snap_d);
            }
        }
        // interior
        translate([0, 0, 0]) rrect([in_x, in_y], 1, in_z + 1);
        if (!raised)
            translate([in_x/2, in_y/2, -floor_t]) mirror([1, 0, 0]) mirror([0, 0, 1])
                face_text(bottom_text, bottom_text_w);
        // slots on both sides of each tongue
        for (x = snap_x, sx = [-1, 1], y = [-lip_t - 1, in_y - 1])
            translate([x + sx * (snap_w/2 + snap_slot/2) - snap_slot/2, y, base_wall_h])
                cube([snap_slot, lip_t + 2, lip_h + 1]);
        // cable holes
        translate([-wall - 1, usb_y, cable_z(usb_cable_d)]) rotate([0, 90, 0])
            cylinder(h = wall + 2, d = usb_cable_d + 2*clr);
        translate([in_x - 1, obd_y, cable_z(obd_cable_d)]) rotate([0, 90, 0])
            cylinder(h = wall + 2, d = obd_cable_d + 2*clr);
    }
    // NUCLEO: posts with locating pins + snap clips on the left and right edges
    for (h = nucleo_holes)
        translate([nucleo_pos.x + h.x, nucleo_pos.y + h.y, 0])
            pin_post(nucleo_standoff_h, 6.5, nucleo_pin_d, nucleo_pcb_t);
    for (y = nucleo_clip_y) {
        translate([nucleo_pos.x - clr, nucleo_pos.y + y, 0]) rotate([0, 0, -90])
            snap_clip(nucleo_standoff_h + nucleo_pcb_t, nucleo_clip_w, nucleo_clip_t, nucleo_clip_hook);
        translate([nucleo_pos.x + nucleo_size.x + clr, nucleo_pos.y + y, 0]) rotate([0, 0, 90])
            snap_clip(nucleo_standoff_h + nucleo_pcb_t, nucleo_clip_w, nucleo_clip_t, nucleo_clip_hook);
    }
    // module holders
    translate(mcp_pos) module_holder(mcp_size, mcp_pcb_t, mcp_holes);
    translate(vp_pos)  module_holder(vp_size, vp_pcb_t, vp_holes, ledge = vp_ledge);
    // cable-tie bridges for strain relief (the USB one stays clear of the morpho pins)
    translate([5, usb_y, 0]) tie_bridge(8);
    translate([in_x - 7, obd_y, 0]) tie_bridge();
}

// ---------------------------------------------------------------- lid
// A cap: plate + full walls down to the top of the base walls. Its walls are thinner at the
// bottom (lip_h) where they go over the base lip, and have windows for the snap ridges.
// Modelled in place; "lid" part flips it for printing (plate on the bed).
module lid() {
    led_top = nucleo_standoff_h + nucleo_pcb_t + 0.8;
    win_h = 2 * (snap_d + 0.5) + 0.6;
    difference() {
        union() {
            translate([-wall, -wall, base_wall_h]) rrect([out_x, out_y], 3, in_z - base_wall_h + lid_t);
            if (light_pipe)
                translate([nucleo_pos.x + nucleo_ld2.x, nucleo_pos.y + nucleo_ld2.y, led_top + 1.5])
                    cylinder(h = in_z - led_top - 1.5, d = light_pipe_d + 2.4);
        }
        // interior, and the wider bottom part that goes over the base lip
        translate([0, 0, base_wall_h - 1]) rrect([in_x, in_y], 1, in_z - base_wall_h + 1);
        translate([0, 0, base_wall_h - 1]) ring(-0.01, lip_t + lid_fit, lip_h + lid_fit + 1);
        // windows for the snap ridges
        for (x = snap_x, y = [-wall - 1, in_y - 1])
            translate([x - (snap_w + 1)/2, y, snap_z - win_h/2]) cube([snap_w + 1, wall + 2, win_h]);
        // pry notches at the bottom edge of the short walls
        for (x = [-wall - 1, in_x - 1])
            translate([x, in_y/2 - pry_notch_w/2, base_wall_h - 1]) cube([wall + 2, pry_notch_w, 2.5]);
        if (light_pipe)
            translate([nucleo_pos.x + nucleo_ld2.x, nucleo_pos.y + nucleo_ld2.y, 0])
                cylinder(h = 100, d = light_pipe_d);
        if (reset_hole)
            translate([nucleo_pos.x + nucleo_reset.x, nucleo_pos.y + nucleo_reset.y, in_z - 1])
                cylinder(h = lid_t + 2, d = 2);
        // top text and engraved cable marks
        if (text_style != "raised")
            translate([in_x / 2, in_y / 2, in_z + lid_t]) face_text(top_text, top_text_w);
        translate([in_x - 4, obd_y, in_z + lid_t - 0.6])
            linear_extrude(1) text("OBD2", size = 4, halign = "right", valign = "center");
        translate([4, usb_y, in_z + lid_t - 0.6])
            linear_extrude(1) text("USB", size = 4, halign = "left", valign = "center");
    }
}

// raised top text goes on top of the lid, outside the difference above
module lid_raised_text() {
    if (text_style == "raised")
        translate([in_x / 2, in_y / 2, in_z + lid_t]) face_text(top_text, top_text_w, raised = true);
}

// ---------------------------------------------------------------- ghosts for checking
module ghosts() {
    color("royalblue", 0.6) {
        translate([nucleo_pos.x, nucleo_pos.y, nucleo_standoff_h]) {
            cube([nucleo_size.x, nucleo_size.y, nucleo_pcb_t]);
            // morpho headers + DuPont housings (rough), and the pins under the board
            for (x = [3.25 - 1.27, 64.21 - 1.27]) {
                translate([x, 5.04 - 1.27, nucleo_pcb_t]) cube([5.08, 46, 2.5 + 14]);
                translate([x + 1, 5.04 - 1.27, -nucleo_pin_below]) cube([3, 46, nucleo_pin_below]);
            }
            translate([nucleo_ld2.x - 0.8, nucleo_ld2.y - 0.4, nucleo_pcb_t]) color("lime") cube([1.6, 0.8, 0.8]);
        }
    }
    color("seagreen", 0.6) {
        translate([mcp_pos.x + frame_t + clr, mcp_pos.y + frame_t + clr, module_raise]) cube([mcp_size.x, mcp_size.y, mcp_pcb_t]);
        translate([vp_pos.x + frame_t + clr, vp_pos.y + frame_t + clr, module_raise]) {
            cube([vp_size.x, vp_size.y, vp_pcb_t]);
            color("black", 0.5) translate([1, vp_size.y/2 - 5.2, vp_pcb_t]) cube([2.6, 10.4, 2.5 + 14]);
        }
    }
}

if (part == "base") base();
else if (part == "lid") translate([0, 0, in_z + lid_t]) rotate([180, 0, 0]) { lid(); lid_raised_text(); }
else {
    color("gainsboro") base();
    ghosts();
    color("dimgray", 0.35) translate([0, 0, 30]) { lid(); lid_raised_text(); }
}
