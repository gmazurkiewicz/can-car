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
// NUCLEO data comes from ST's MB1136 rev C PCB (MB1136.PcbDoc). Module sizes are ESTIMATES:
// measure your modules and fix the *_size, *_holes and *_height values below.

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
nucleo_standoff_h = 10;   // morpho pins measured 8 mm under the board, 2 mm to spare
// Room above the PCB for headers + DuPont housings + bent wires.
top_clearance = 24;

/* [SN65HVD230 "VP230" module (HS-CAN)] */
// Measured 27 x 10 mm, no holes. Screw terminal on the right (OBD2 side); the goldpins stick
// out 7 mm from the left edge, towards the NUCLEO, so the frame is open on that side.
vp_size     = [27, 10];
vp_pcb_t    = 1.6;
vp_holes    = [];
vp_pin_out  = 7;        // goldpin length beyond the PCB edge
vp_pin_room = 7 + 15;   // free space left of the module for the pins + DuPont housings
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
gap_left   = 9;    // between left wall and NUCLEO (USB cable, left morpho wires)
gap_mid    = 16;   // between NUCLEO and modules (wires from the right headers)
gap_right  = 15;   // between modules and right wall (CAN terminals, OBD2 cable)
gap_y      = 5;    // above/below the boards
module_gap = 6;    // between the two modules

/* [Lid: snap fit, no screws] */
lid_lip_h     = 8;     // skirt under the lid that goes into the base
lid_lip_t     = 1.2;   // skirt thickness (thin enough for the tongues to flex)
lid_fit       = 0.2;   // gap between skirt and base wall (smaller = tighter press fit)
snap_w        = 16;    // width of each snap tongue
snap_n        = 2;     // tongues per long side
snap_d        = 0.6;   // ridge height on the tongue (overlap with the wall = snap_d - lid_fit)
snap_slot     = 1.0;   // slots that free the tongue so it can flex
pry_notch_w   = 12;    // finger/screwdriver notch in the short walls to open the lid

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
label         = "can-car";

// ---------------------------------------------------------------- derived layout
mod_frame = function(s) [s.x + 2*clr + 2*frame_t, s.y + 2*clr + 2*frame_t];
mcp_f = mod_frame(mcp_size);
vp_f  = mod_frame(vp_size);
mods_w = max(mcp_f.x, vp_f.x + vp_pin_room);
mods_d = mcp_f.y + module_gap + vp_f.y;

in_x = gap_left + nucleo_size.x + gap_mid + mods_w + gap_right;
in_y = max(nucleo_size.y, mods_d) + 2*gap_y;
in_z = nucleo_standoff_h + nucleo_pcb_t + top_clearance;

nucleo_pos = [gap_left, (in_y - nucleo_size.y)/2];
mods_x     = gap_left + nucleo_size.x + gap_mid;
mcp_pos    = [mods_x, (in_y - mods_d)/2];                       // frame corner
vp_pos     = [mods_x + mods_w - vp_f.x, mcp_pos.y + mcp_f.y + module_gap];   // right-aligned

out_x = in_x + 2*wall;
out_y = in_y + 2*wall;

// snap tongues on the long (y) walls: x centres, ridge z centre
snap_x = [for (i = [1 : snap_n]) in_x * i / (snap_n + 1)];
snap_z = in_z - lid_lip_h + 2;

// cable entries: [y, diameter, wall side (-1 left, +1 right)]
tie_bridge_h = 3;
usb_y = nucleo_pos.y + nucleo_size.y * 0.75;   // near E5V / PA11 / PA12 side
obd_y = in_y / 2;
cable_z = function(d) tie_bridge_h + d/2;

echo(str("Interior ", in_x, " x ", in_y, " x ", in_z, " mm; outside ",
         out_x, " x ", out_y, " x ", in_z + floor_t + lid_t, " mm"));

// ---------------------------------------------------------------- helpers
module rrect(s, r, h) {
    linear_extrude(h) offset(r) offset(-r) square(s);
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

// ---------------------------------------------------------------- base
module base() {
    difference() {
        translate([-wall, -wall, -floor_t]) rrect([out_x, out_y], 3, floor_t + in_z);
        // interior
        translate([0, 0, 0]) rrect([in_x, in_y], 1, in_z + 1);
        // cable holes
        translate([-wall - 1, usb_y, cable_z(usb_cable_d)]) rotate([0, 90, 0])
            cylinder(h = wall + 2, d = usb_cable_d + 2*clr);
        translate([in_x - 1, obd_y, cable_z(obd_cable_d)]) rotate([0, 90, 0])
            cylinder(h = wall + 2, d = obd_cable_d + 2*clr);
        // grooves for the lid snap ridges (slightly larger than the ridges)
        for (x = snap_x) {
            translate([x, 0.01, snap_z]) ridge(snap_w + 1, snap_d + lid_fit);
            translate([x, in_y - 0.01, snap_z]) mirror([0, 1, 0]) ridge(snap_w + 1, snap_d + lid_fit);
        }
        // pry notches in the top of the short walls
        for (x = [-wall - 1, in_x - 1])
            translate([x, in_y/2 - pry_notch_w/2, in_z - 1.5]) cube([wall + 2, pry_notch_w, 2]);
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
    translate(vp_pos)  module_holder(vp_size, vp_pcb_t, vp_holes, open_left = true, ledge = vp_ledge);
    // cable-tie bridges for strain relief
    translate([6, usb_y, 0]) tie_bridge();
    translate([in_x - 7.5, obd_y, 0]) tie_bridge();
}

// ---------------------------------------------------------------- lid
// Modelled in place (z = in_z is the lid underside); "lid" part flips it for printing.
module lid() {
    led_top = nucleo_standoff_h + nucleo_pcb_t + 0.8;
    difference() {
        union() {
            translate([-wall, -wall, in_z]) rrect([out_x, out_y], 3, lid_t);
            // skirt that goes into the base, with snap tongues on the long sides
            difference() {
                translate([lid_fit, lid_fit, in_z - lid_lip_h])
                    rrect([in_x - 2*lid_fit, in_y - 2*lid_fit], 1, lid_lip_h + 0.01);
                translate([lid_fit + lid_lip_t, lid_fit + lid_lip_t, in_z - lid_lip_h - 1])
                    rrect([in_x - 2*(lid_fit + lid_lip_t), in_y - 2*(lid_fit + lid_lip_t)], 1, lid_lip_h + 1);
                // slots on both sides of each tongue
                for (x = snap_x, sx = [-1, 1], y = [-1, in_y - 3])
                    translate([x + sx * (snap_w/2 + snap_slot/2) - snap_slot/2, y, in_z - lid_lip_h - 1])
                        cube([snap_slot, 4, lid_lip_h + 1 - 1.5]);
            }
            for (x = snap_x) {
                translate([x, lid_fit, snap_z]) ridge(snap_w, snap_d);
                translate([x, in_y - lid_fit, snap_z]) mirror([0, 1, 0]) ridge(snap_w, snap_d);
            }
            if (light_pipe)
                translate([nucleo_pos.x + nucleo_ld2.x, nucleo_pos.y + nucleo_ld2.y, led_top + 1.5])
                    cylinder(h = in_z - led_top - 1.5, d = light_pipe_d + 2.4);
        }
        if (light_pipe)
            translate([nucleo_pos.x + nucleo_ld2.x, nucleo_pos.y + nucleo_ld2.y, 0])
                cylinder(h = 100, d = light_pipe_d);
        if (reset_hole)
            translate([nucleo_pos.x + nucleo_reset.x, nucleo_pos.y + nucleo_reset.y, in_z - 1])
                cylinder(h = lid_t + 2, d = 2);
        // engraved label and channel marks
        translate([in_x / 2, in_y / 2, in_z + lid_t - 0.6])
            linear_extrude(1) text(label, size = 8, halign = "center", valign = "center");
        translate([in_x - 4, obd_y, in_z + lid_t - 0.6])
            linear_extrude(1) text("OBD2", size = 4, halign = "right", valign = "center");
        translate([4, usb_y, in_z + lid_t - 0.6])
            linear_extrude(1) text("USB", size = 4, halign = "left", valign = "center");
    }
}

// ---------------------------------------------------------------- ghosts for checking
module ghosts() {
    color("royalblue", 0.6) {
        translate([nucleo_pos.x, nucleo_pos.y, nucleo_standoff_h]) {
            cube([nucleo_size.x, nucleo_size.y, nucleo_pcb_t]);
            // morpho headers + DuPont housings (rough)
            for (x = [3.25 - 1.27, 64.21 - 1.27])
                translate([x, 5.04 - 1.27, nucleo_pcb_t]) cube([5.08, 46, 2.5 + 14]);
            translate([nucleo_ld2.x - 0.8, nucleo_ld2.y - 0.4, nucleo_pcb_t]) color("lime") cube([1.6, 0.8, 0.8]);
        }
    }
    color("seagreen", 0.6) {
        translate([mcp_pos.x + frame_t + clr, mcp_pos.y + frame_t + clr, module_raise]) cube([mcp_size.x, mcp_size.y, mcp_pcb_t]);
        translate([vp_pos.x + frame_t + clr, vp_pos.y + frame_t + clr, module_raise]) {
            cube([vp_size.x, vp_size.y, vp_pcb_t]);
            color("gold") translate([-vp_pin_out, vp_size.y/2 - 5, vp_pcb_t/2]) cube([vp_pin_out, 10, 0.64]);
            color("black", 0.5) translate([-vp_pin_out - 14, vp_size.y/2 - 5.2, -1]) cube([14, 10.4, 2.6]);
        }
    }
}

if (part == "base") base();
else if (part == "lid") translate([0, 0, in_z + lid_t]) rotate([180, 0, 0]) lid();
else {
    color("gainsboro") base();
    ghosts();
    color("dimgray", 0.35) translate([0, 0, 25]) lid();
}
