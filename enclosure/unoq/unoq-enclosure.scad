// can-car enclosure, UNO Q variant: Arduino UNO Q + SN65HVD230 "VP230" transceiver module.
//
// Parametric OpenSCAD model. Render one part at a time:
//   openscad -D 'part="base"' -o base.stl unoq-enclosure.scad
//   openscad -D 'part="lid"'  -o lid.stl  unoq-enclosure.scad
// part = "assembly" (default) shows both parts plus ghost boards for checking the fit.
//
// Units: mm. Interior coordinates: origin at the inner bottom-left corner of the base,
// z = 0 on top of the floor. The UNO Q lies on the left with its USB-C port facing the left
// wall (opening for the plug); the transceiver module stands along Y on the right, screw
// terminal towards the back wall, where the OBD2 cable comes in.
//
// Same construction as the NUCLEO enclosure (../can-car-enclosure.scad): a low base tray that
// holds the boards, a lid cap with full walls that snaps onto a continuous lip. The USB-C
// opening and the cable hole sit on the base/lid joint and are cut from both parts.
//
// UNO Q data: datasheet ABX00162/ABX00173, section 12 "Mechanical Information" (rev. 19/12/2026).
// Values read off the drawing (not dimensioned there) are marked "drawing": CHECK them.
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

/* [Arduino UNO Q] */
// Board coordinates: origin at the bottom-left corner, USB-C on the left edge, the digital
// header along the top edge, the power/analog header along the bottom edge (UNO layout).
unoq_size    = [68.58, 53.34];
unoq_pcb_t   = 1.0;            // drawing: 1 mm, confirmed by measurement
unoq_chamfer = 3.6;            // 2x 3.6 x 45 deg on the right-hand corners
// Mounting holes, R1.6 (dia 3.2), UNO pattern
unoq_holes   = [[13.97, 2.54], [15.24, 50.80], [66.04, 7.62], [66.04, 35.56]];
unoq_pin_d   = 2.7;            // locating pins in the 3.2 mm holes
// Bottom side: two high-density connectors (JMEDIA, JMISC), 3.01 x 38.5 mm, 5 mm high on the
// drawing (the text says "below 2 mm": the posts follow the drawing to be safe).
unoq_below   = 5;
unoq_standoff_h = 6;           // PCB underside above the floor
unoq_header_h   = 8.5;         // female headers above the PCB top
height_above_headers = 10;     // free space from the header tops to the ceiling (angled
                               // DuPont plugs or short straight ones with soldered wires)
// USB-C receptacle on the left edge (drawing): y 33.5..42.5, top 3 mm above the PCB
usb_c_y      = 38.0;           // centre, from the bottom edge of the board
usb_c_z      = 1.6;            // centre above the PCB top
usb_c_open   = [13, 7.5];      // opening for the plug's overmold (Y x Z); measure your cable
// LED matrix 8 x 13 (drawing): x 31.2..58.2, y 4.4..20.4
unoq_matrix  = [[31.2, 4.4], [58.2, 20.4]];
// Other LEDs (drawing; numbering from the full pinout ABX00162): RGB LED 1..4 in a row at the
// right edge (1, 2: Linux; 3, 4: MCU), green power LED next to the USB-C port
unoq_rgb_leds = [[64.9, 42.2], [64.9, 44.1], [64.9, 46.0], [64.9, 47.9]];
unoq_pwr_led  = [2.2, 31.3];
led_hole_d   = 2.2;            // hole / slot width in the lid, chamfered outwards
// Snap clips on the left and right edges, y from the bottom edge of the board (spots free of
// parts at the edge). The lid also presses the board down with posts at three holes, so the
// clips only hold it while the lid is off: they are short and gentle.
unoq_clip_l_y = 18;
unoq_clip_r_y = 21;
// Lid hold-down posts over these holes (the top-left one is too close to the header)
holddown_holes = [0, 2, 3];

/* [Snap clips] */
clip_w        = 7;     // UNO Q clip width
mclip_w       = 5;     // module clip width
clip_t_root   = 1.5;   // thickness at the root (tapered: stiff root, even bending)
clip_t_tip    = 1.0;   // thickness under the hook
clip_hook     = 1.0;   // hook depth from the clip face (overlap with the PCB = hook - clr)
mclip_hook    = 0.9;
clip_gusset_h = 1.5;   // gusset behind the clip root
clip_gusset_d = 1.2;

/* [SN65HVD230 "VP230" module (HS-CAN)] */
// Measured 27 x 10 mm, no holes. Goldpins point up at one end, screw terminal at the other,
// the termination jumper on top next to the terminal. Rests on a ledge along its edges.
vp_size     = [27, 10];
vp_pcb_t    = 1.6;
vp_raise    = 6;        // PCB underside above the floor: gives the clips their length
vp_ledge    = 1;
vp_clip_x   = [15];     // clip centres along the long sides, from the goldpin end
frame_t     = 1.6;      // locating frame around the module
frame_h     = 1.5;      // frame height above the module PCB top

/* [OBD2 cable: through the back wall, behind the transceiver's screw terminal] */
obd_cable_d  = 6.5;
tie_w        = 4.0;   // cable tie width (strain relief)
tie_t        = 1.6;   // cable tie thickness
obd_bridge_y = 6;     // tie bridge centre, distance from the back wall

/* [Layout] */
gap_left   = 4;    // left wall to the UNO Q (clip)
gap_mid    = 5;    // UNO Q to the module frame (clip)
gap_right  = 2;    // module frame to the right wall
gap_y      = 1;    // UNO Q to the long walls
mod_gap_y  = 2;    // module frame to the front wall

/* [Base/lid joint, snap fit] */
lip_h         = 6;     // lip on top of the base band, inside the lid walls
lid_fit       = 0.2;   // gap between lip and lid wall
snap_n        = 2;     // ridges per long side
snap_len      = 18;    // ridge length
snap_d        = 0.7;   // ridge height; it clicks into a window in the lid wall
pry_notch_w   = 10;    // notches at the bottom edge of the lid's short walls, to open it

/* [Options] */
// Over the LED matrix: "open" cuts a window, "thin" leaves a 2-layer skin in the lid (light
// shows through light-coloured filament), "none" keeps the lid plain.
matrix_window = "open"; // [open, thin, none]
led_holes     = true;   // holes over the RGB and power LEDs
thin_t        = 0.4;
vents         = true;   // slots in the front and back lid walls (the UNO Q runs warm)
vent_len      = 12;
vent_h        = 1.6;

/* [Texts] */
top_lines     = ["CAN you fix", "my Mazda?"];   // on the lid, above the UNO Q
top_size      = 6;
bottom_text   = "Yes, I CAN";                   // under the base
bottom_text_w = 75;
// "engraved" (default): cut into the surface; "raised": stands out (the part needs supports).
text_style    = "engraved"; // [engraved, raised]
text_depth    = 0.6;
text_font     = "Liberation Sans:style=Bold";

// ---------------------------------------------------------------- derived layout
vp_f = [vp_size.x + 2*clr + 2*frame_t, vp_size.y + 2*clr + 2*frame_t];   // frame, module along X

in_x = gap_left + unoq_size.x + gap_mid + vp_f.y + gap_right;
in_y = unoq_size.y + 2*gap_y;
pcb_top = unoq_standoff_h + unoq_pcb_t;
in_z = pcb_top + unoq_header_h + height_above_headers;   // floor to ceiling

unoq_pos = [gap_left, gap_y];
vp_pos   = [gap_left + unoq_size.x + gap_mid, mod_gap_y];   // frame corner (module along Y)
vp_cx    = vp_pos.x + vp_f.y / 2;

band_t = wall + lid_fit + wall;   // base band: lip + gap + lid wall, so the outside is flush
out_x  = in_x + 2*band_t;
out_y  = in_y + 2*band_t;

// openings on the joint
usb_zc = pcb_top + usb_c_z;
usb_yc = unoq_pos.y + usb_c_y;
base_wall_h = usb_zc - usb_c_open.y / 2;        // the band ends at the bottom of the USB-C opening
tie_bridge_h = tie_t + 0.4 + 1.2;
obd_zc = tie_bridge_h + obd_cable_d / 2;
obd_x  = vp_cx;

snap_x = [for (i = [1 : snap_n]) in_x * i / (snap_n + 1)];
snap_z = base_wall_h + lip_h - 3;
pry_y  = [(unoq_pos.y + usb_c_y - usb_c_open.x/2) / 2, in_y / 2];   // left wall, right wall

echo(str("Interior ", in_x, " x ", in_y, " x ", in_z, " mm; outside ",
         out_x, " x ", out_y, " x ", in_z + floor_t + lid_t, " mm"));
assert(vp_pos.y + vp_f.x < in_y - obd_bridge_y - (tie_w + 3)/2 - 3, "no room for the OBD2 cable");

// ---------------------------------------------------------------- helpers
module interior_2d() { offset(1) offset(-1) square([in_x, in_y]); }

module unoq_outline() {
    c = unoq_chamfer;
    polygon([[0, 0], [unoq_size.x - c, 0], [unoq_size.x, c], [unoq_size.x, unoq_size.y - c],
             [unoq_size.x - c, unoq_size.y], [0, unoq_size.y]]);
}

// Stepped fillet at the foot of a 2D shape standing on z = 0.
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
    translate([0, 0, h]) cylinder(h = 0.4, d1 = pin_d + 0.4, d2 = pin_d);
}

// Tapered cantilever snap clip standing on the floor. Local frame: the face towards the PCB is
// y = 0 (PCB on +y), the hook sticks out towards +y above z = top (PCB top surface).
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

// Transceiver holder in its local frame (module along X, goldpins at x = 0): locating frame
// with a filleted foot, an edge ledge, clips on both long sides.
module vp_holder() {
    s = vp_size;
    f = vp_f;
    top = vp_raise + vp_pcb_t;
    pcb0 = [frame_t + clr, frame_t + clr];
    gap = mclip_w + 3;
    module frame_2d() {
        difference() {
            square(f);
            translate([frame_t, frame_t]) square(f - [2*frame_t, 2*frame_t]);
            for (x = vp_clip_x, y = [-1, f.y - frame_t - 1])
                translate([pcb0.x + x - gap/2, y]) square([gap, frame_t + 2]);
        }
    }
    linear_extrude(top + frame_h) frame_2d();
    foot_fillet(0.8) frame_2d();
    difference() {
        translate([frame_t - 0.01, frame_t - 0.01, 0]) cube([f.x - 2*frame_t + 0.02, f.y - 2*frame_t + 0.02, vp_raise]);
        translate([pcb0.x + vp_ledge, pcb0.y + vp_ledge, -1]) cube([s.x - 2*vp_ledge, s.y - 2*vp_ledge, vp_raise + 2]);
        for (x = vp_clip_x, y = [-1, f.y - frame_t - clr - vp_ledge - 0.01])
            translate([pcb0.x + x - gap/2, y, -1]) cube([gap, frame_t + clr + vp_ledge + 1.01, vp_raise + 2]);
    }
    for (x = vp_clip_x) {
        translate([pcb0.x + x, pcb0.y - clr, 0]) snap_clip(top, mclip_w, mclip_hook);
        translate([pcb0.x + x, pcb0.y + s.y + clr, 0]) mirror([0, 1, 0]) snap_clip(top, mclip_w, mclip_hook);
    }
}

// Triangular ridge along X sticking out of a face at y = 0 towards -y.
module ridge(len, d) {
    rotate([90, 0, 90]) linear_extrude(len, center = true)
        polygon([[0, -d - 0.6], [-d, 0], [0, d + 0.6]]);
}

// Floor bridge with a tunnel for a cable tie, under a cable running along Y.
module tie_bridge(cable_d) {
    w = cable_d;
    l = tie_w + 3;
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

// Openings on the base/lid joint, cut from both parts.
module joint_cuts() {
    // USB-C plug (overmold), left wall
    translate([-band_t - 1, usb_yc, usb_zc]) rotate([0, 90, 0])
        linear_extrude(band_t + 1 + gap_left - 0.5)
            offset(r = 1.5) offset(delta = -1.5) square([usb_c_open.y, usb_c_open.x], center = true);
    // OBD2 cable, back wall
    translate([obd_x, in_y - 1, obd_zc]) rotate([-90, 0, 0]) cylinder(h = band_t + 2, d = obd_cable_d + 2*clr);
}

// ---------------------------------------------------------------- base
module base() {
    raised = text_style == "raised";
    difference() {
        union() {
            translate([0, 0, -floor_t]) linear_extrude(floor_t + base_wall_h) offset(r = band_t) interior_2d();
            translate([0, 0, base_wall_h - 0.01]) linear_extrude(lip_h + 0.01)
                difference() { offset(r = wall) interior_2d(); interior_2d(); }
            translate([0, 0, base_wall_h]) foot_fillet(0.6)
                difference() { offset(r = wall) interior_2d(); interior_2d(); }
            for (x = snap_x) {
                translate([x, -wall, snap_z]) ridge(snap_len, snap_d);
                translate([x, in_y + wall, snap_z]) mirror([0, 1, 0]) ridge(snap_len, snap_d);
            }
            if (raised)
                translate([in_x/2, in_y/2, -floor_t]) mirror([1, 0, 0]) mirror([0, 0, 1])
                    face_text([bottom_text], 10, true, bottom_text_w);
        }
        linear_extrude(in_z) interior_2d();
        joint_cuts();
        if (!raised)
            translate([in_x/2, in_y/2, -floor_t]) mirror([1, 0, 0]) mirror([0, 0, 1])
                face_text([bottom_text], 10, false, bottom_text_w);
    }
    // fillet along the floor/wall corner inside
    difference() {
        intersection() {
            foot_fillet(1.2) difference() { offset(r = band_t) interior_2d(); interior_2d(); }
            linear_extrude(2) interior_2d();
        }
        joint_cuts();
    }
    // UNO Q: posts with locating pins + snap clips on the left and right edges
    for (h = unoq_holes)
        translate([unoq_pos.x + h.x, unoq_pos.y + h.y, 0])
            pin_post(unoq_standoff_h, 5.5, unoq_pin_d, unoq_pcb_t);
    translate([unoq_pos.x - clr, unoq_pos.y + unoq_clip_l_y, 0]) rotate([0, 0, -90])
        snap_clip(pcb_top, clip_w, clip_hook);
    translate([unoq_pos.x + unoq_size.x + clr, unoq_pos.y + unoq_clip_r_y, 0]) rotate([0, 0, 90])
        snap_clip(pcb_top, clip_w, clip_hook);
    // transceiver holder, along Y, goldpins at the front
    translate([vp_pos.x + vp_f.y, vp_pos.y, 0]) rotate([0, 0, 90]) vp_holder();
    // cable-tie bridge
    translate([obd_x, in_y - obd_bridge_y, 0]) tie_bridge(obd_cable_d);
}

// ---------------------------------------------------------------- lid
// A cap: plate + walls down to the top of the base band, over the base lip, with windows for
// its ridges. Modelled in place; the "lid" part flips it.
module lid() {
    raised = text_style == "raised";
    win_h = 2 * (snap_d + 0.6) + 0.6;
    inner = wall + lid_fit;
    m0 = unoq_pos + unoq_matrix[0] - [1, 1];
    m1 = unoq_pos + unoq_matrix[1] + [1, 1];
    text_c = [unoq_pos.x + unoq_size.x/2, unoq_pos.y + 37];
    difference() {
        union() {
            translate([0, 0, base_wall_h]) linear_extrude(in_z - base_wall_h + lid_t)
                offset(r = band_t) interior_2d();
            if (raised)
                translate([text_c.x, text_c.y, in_z + lid_t]) face_text(top_lines, top_size, true);
        }
        translate([0, 0, base_wall_h - 1]) linear_extrude(in_z - base_wall_h + 1) offset(r = inner) interior_2d();
        for (i = [0 : 3])
            translate([0, 0, base_wall_h - 0.01 + i * 0.2]) linear_extrude(0.21)
                offset(r = inner + 0.8 - i * 0.2) interior_2d();
        for (x = snap_x, y = [-band_t - 1, in_y - 1])
            translate([x - (snap_len + 1)/2, y, snap_z - win_h/2]) cube([snap_len + 1, band_t + 2, win_h]);
        for (i = [0 : 1])
            translate([i == 0 ? -band_t - 1 : in_x - 1, pry_y[i] - pry_notch_w/2, base_wall_h - 1])
                cube([band_t + 2, pry_notch_w, 2.5]);
        joint_cuts();
        // LED matrix: thin skin (pocket from the inside) or an open window, chamfered outwards
        if (matrix_window == "thin")
            translate([m0.x, m0.y, in_z - 0.01]) cube([m1.x - m0.x, m1.y - m0.y, lid_t - thin_t + 0.01]);
        else if (matrix_window == "open")
            translate([(m0.x + m1.x)/2, (m0.y + m1.y)/2, in_z - 0.01])
                linear_extrude(lid_t + 0.02, scale = [(m1.x - m0.x + 2*lid_t) / (m1.x - m0.x), (m1.y - m0.y + 2*lid_t) / (m1.y - m0.y)])
                    square(m1 - m0, center = true);
        // vents in the front and back walls, above the lip, over the UNO Q
        if (led_holes)
            for (g = [unoq_rgb_leds, [unoq_pwr_led]])      // one slot over the RGB row
                hull() for (l = g)
                    translate([unoq_pos.x + l.x, unoq_pos.y + l.y, in_z - 0.01])
                        cylinder(h = lid_t + 0.02, d1 = led_hole_d, d2 = led_hole_d + 1.2);
        if (vents)
            for (i = [0 : 3], y = [-band_t - 1, in_y - 1])
                translate([unoq_pos.x + 6 + i * (unoq_size.x - 12 - vent_len) / 3, y, in_z - 3 - vent_h])
                    cube([vent_len, band_t + 2, vent_h]);
        if (!raised)
            translate([text_c.x, text_c.y, in_z + lid_t]) face_text(top_lines, top_size, false);
        translate([obd_x, in_y - 3, in_z + lid_t]) face_text(["OBD2"], 2.5, false);
        translate([2.5, usb_yc, in_z + lid_t]) rotate([0, 0, 90]) face_text(["USB-C"], 2.5, false);
    }
    // fillet along the ceiling/wall corner inside
    intersection() {
        translate([0, 0, in_z]) head_fillet(1.0) difference() { offset(r = band_t) interior_2d(); offset(r = inner) interior_2d(); }
        difference() {
            translate([0, 0, in_z - 2]) linear_extrude(2.01) offset(r = inner) interior_2d();
            joint_cuts();
        }
    }
    // hold-down posts: press the UNO Q onto its posts around the locating pins
    for (i = holddown_holes)
        translate([unoq_pos.x + unoq_holes[i].x, unoq_pos.y + unoq_holes[i].y, 0])
            difference() {
                union() {
                    translate([0, 0, pcb_top + 0.2]) cylinder(h = in_z - pcb_top - 0.2, d = 5);
                    translate([0, 0, in_z]) head_fillet(1.2) circle(d = 5);
                }
                translate([0, 0, -1]) cylinder(h = pcb_top + 1 + 2.5, d = unoq_pin_d + 1);
            }
}

// ---------------------------------------------------------------- ghosts for checking
module ghosts() {
    color("teal", 0.6) translate([unoq_pos.x, unoq_pos.y, unoq_standoff_h]) {
        linear_extrude(unoq_pcb_t) unoq_outline();
        // headers along the top and bottom edges
        translate([17.2, 49.6, unoq_pcb_t]) cube([46.8, 2.54, unoq_header_h]);
        translate([26.4, 0.6, unoq_pcb_t]) cube([38.4, 2.54, unoq_header_h]);
        // USB-C
        translate([-0.5, usb_c_y - 4.5, unoq_pcb_t]) cube([7.5, 9, 3.2]);
        // bottom connectors
        for (x = [10.18, unoq_size.x - 8.53 - 3.01])
            translate([x, 7.43, -unoq_below]) cube([3.01, 38.5, unoq_below]);
    }
    color("seagreen", 0.6)
        translate([vp_pos.x + vp_f.y, vp_pos.y, 0]) rotate([0, 0, 90])
            translate([frame_t + clr, frame_t + clr, vp_raise]) {
                cube([vp_size.x, vp_size.y, vp_pcb_t]);
                color("black", 0.5) translate([1, vp_size.y/2 - 5.2, vp_pcb_t]) cube([2.6, 10.4, 2.5 + 7]);
                color("darkgreen", 0.6) translate([vp_size.x - 7.5, 0.5, vp_pcb_t]) cube([7.5, 9, 9]);
            }
    color("black", 0.6)
        translate([obd_x, in_y - 12, obd_zc]) rotate([-90, 0, 0]) cylinder(h = 20, d = obd_cable_d);
}

if (part == "base") base();
else if (part == "lid") translate([0, 0, in_z + lid_t]) rotate([180, 0, 0]) lid();
else if (part == "none") ;
else {
    color("gainsboro") base();
    ghosts();
    color("dimgray", 0.35) translate([0, 0, 15]) lid();
}
