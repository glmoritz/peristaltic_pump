"""Electronics housing for the perfboard — bolts to the pump head's +y (back) wall.

Run headless:  cad/build.sh electronics
Outputs:       cad/out/electronics_*.stl / .step, electronics_assembly.FCStd, preview

Pump coordinates are used throughout. The box's back face touches the pump's
+y outer face (y = HOUSING_HALF) and the skirt's back wall. It reaches down to
the skirt's floor line, so pump + skirt + box make one brick on 4 TPU feet.
The board stands vertically (u along x, v along z) in the upper part, components
facing +y, towards the removable lid. Under the board there is room for the
cables: PSU and sensors come in through the floor (zip-tie anchors), the motor
cable through a slot in the back wall from the skirt, and USB-C opens in the
floor. Nothing opens upwards or sideways, so drips can't get in.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import FreeCAD as App  # noqa: E402

import params as P  # noqa: E402
from cadlib import (V, OUT_DIR, box, cyl, cyl_dir, rounded_box, fuse_all,  # noqa: E402
                    export_part, save_doc, report, check_no_overlap, render)

# --- derived geometry -------------------------------------------------------
Y_BACK = P.HOUSING_HALF                         # box back face = pump back face
Y_IN = Y_BACK + P.BOX_BACK                      # inner face of the back wall
Y_BOARD = Y_IN + P.STUD_H                       # board rear face
Y_BOARD_F = Y_BOARD + P.PERF_T                  # board component face
Y_LID = Y_BOARD_F + P.PERF_COMP_MAX_H + 2.0     # lid inner face
Y_FRONT = Y_LID + P.BOX_LID_T
XO = P.BOX_XO                                   # outer half-width (= skirt)
XI = XO - P.BOX_WALL                            # inner half-width
Z_TOP = P.Z_TOP                                 # flush with the pump lid top
Z_BOT = P.SKIRT_Z_BOT                           # flush with the skirt bottom
ZI0, ZI1 = Z_BOT + P.BOX_FLOOR_T, Z_TOP - P.BOX_WALL
Z_BOARD0 = ZI1 - P.BOX_CLR - P.PERF_H           # board bottom edge (v = 0), board at the top
Y_CABLE = Y_IN + 6.0                            # floor cable holes, from the back wall
PILLAR_X = XI - 3.5                             # lid-screw pillar centre


def uv(u, v):
    """Board (u, v) -> pump (x, z)."""
    return u - P.PERF_W / 2, Z_BOARD0 + v


def board_holes():
    return [uv(u, v) for u, v in P.PERF_HOLES]


def mount_xz():
    """Box -> pump/skirt screws: 2 into the pump's back wall, 2 into the skirt."""
    return [(sx * P.BOX_MOUNT_X, P.BOX_MOUNT_Z) for sx in (-1, 1)] + \
        [(sx * P.BOX_MOUNT_LOW_X, P.BOX_MOUNT_LOW_Z) for sx in (-1, 1)]


def cable_hole_x(side, inset):
    return side * (XI - inset)


def feet_xy():
    i = P.FOOT_INSET
    return [(sx * (XO - i), Y_LID - i) for sx in (-1, 1)]


def part_center_u(name):
    u0, v0, w, h, _, _ = P.PCB_PARTS[name]
    return u0 + w / 2, v0 + h / 2


# --------------------------------------------------------------------------
def make_box():
    s = rounded_box(-XO, XO, Y_BACK, Y_LID, Z_BOT, Z_TOP, 0)      # y-extent box
    s = s.cut(box(-XI, XI, Y_IN, Y_LID + 1, ZI0, ZI1))
    # soften the 4 front-to-back edges
    # lid-screw pillars in the side gaps (clear of the board, which slides in from the front)
    for sx in (-1, 1):
        for z in P.BOX_LID_SCREW_Z[sx]:
            x0, x1 = sorted((sx * (PILLAR_X - 3.5), sx * XI))
            pil = box(x0, x1, Y_IN - 0.01, Y_LID, z - 3.5, z + 3.5)
            pil = pil.fuse(cyl_dir(3.5, Y_LID - Y_IN, (sx * PILLAR_X, Y_IN, z), (0, 1, 0)))
            s = s.fuse(pil)
            s = s.cut(cyl_dir(P.INSERT_M3_D / 2, P.INSERT_M3_L + 0.01,
                              (sx * PILLAR_X, Y_LID + 0.01, z), (0, -1, 0)))
    # board studs
    for x, z in board_holes():
        s = s.fuse(cyl_dir(P.STUD_D / 2, P.STUD_H + 0.01, (x, Y_IN - 0.01, z), (0, 1, 0)))
        s = s.cut(cyl_dir(P.STUD_PILOT / 2, P.STUD_H + 2, (x, Y_BOARD + 0.01, z), (0, -1, 0)))
    # mounting holes: the top pair behind the board, the low pair under it
    for x, z in mount_xz():
        s = s.cut(cyl_dir(P.HOLE_M3 / 2, P.BOX_BACK + 2, (x, Y_BACK - 1, z), (0, 1, 0)))
    # motor cable slot, in line with the skirt's
    mx, mz, mw, mh = P.MOTOR_CABLE_SLOT
    s = s.cut(box(mx - mw / 2, mx + mw / 2, Y_BACK - 1, Y_IN + 1, mz - mh / 2, mz + mh / 2))
    # PSU and sensor cables up through the floor, each with a zip-tie post beside it
    # (the tie goes through the post's tunnel and round the cable)
    for _, side, d, inset in P.BOX_CABLE_HOLES:
        hx = cable_hole_x(side, inset)
        s = s.cut(cyl(d / 2, Z_BOT - 1, ZI0 + 1, hx, Y_CABLE))
        px = hx - side * (d / 2 + 4.0)                  # post on the inner side of the hole
        post = box(px - 2.5, px + 2.5, Y_CABLE - 4, Y_CABLE + 4, ZI0 - 0.01, ZI0 + 8)
        post = post.cut(box(px - 1.0, px + 1.0, Y_CABLE - 5, Y_CABLE + 5, ZI0 + 1.5, ZI0 + 6.0))
        s = s.fuse(post)
    # feet holes in the floor (front corners of the brick, under the lid side)
    for x, y in feet_xy():
        s = s.cut(cyl(P.FOOT_HOLE_D / 2, Z_BOT - 1, Z_BOT + P.FOOT_PEG_L + 0.5, x, y))
    # USB-C opening in the bottom wall, under the ESP32's port (USB-C points down)
    uc, _ = part_center_u("U1")
    xc, _ = uv(uc, 0)
    uw, uy0, uy1 = P.BOX_USB_SLOT
    s = s.cut(box(xc - uw / 2, xc + uw / 2, Y_BOARD_F + uy0, Y_BOARD_F + uy1, Z_BOT - 1, ZI0 + 1))
    return s.removeSplitter()


def make_lid():
    s = box(-XO, XO, Y_LID, Y_FRONT, Z_BOT, Z_TOP)
    for sx in (-1, 1):
        for z in P.BOX_LID_SCREW_Z[sx]:
            s = s.cut(cyl_dir(P.HOLE_M3 / 2, 10, (sx * PILLAR_X, Y_LID - 1, z), (0, 1, 0)))
    # vent slots in front of the TMC2209 (front face: drips run past, not in)
    u, v = part_center_u("U3")
    x, z = uv(u, v)
    for k in range(-3, 4):
        s = s.cut(box(x - 8, x + 8, Y_LID - 1, Y_FRONT + 1, z + k * 3.5 - 0.9, z + k * 3.5 + 0.9))
    return s.removeSplitter()


def make_board_dummy():
    """Perfboard with block stand-ins for the components (reference only)."""
    x0, z0 = uv(0, 0)
    pb = box(x0, x0 + P.PERF_W, Y_BOARD, Y_BOARD_F, z0, z0 + P.PERF_H)
    for x, z in board_holes():
        pb = pb.cut(cyl_dir(P.PERF_HOLE_D / 2, 5, (x, Y_BOARD - 1, z), (0, 1, 0)))
    comps = {}
    for name, (u0, v0, w, h, ht, _) in P.PCB_PARTS.items():
        bx, bz = uv(u0, v0)
        if name in ("C1", "BZ1"):
            r = min(w, h) / 2
            c = cyl_dir(r, ht, (bx + w / 2, Y_BOARD_F, bz + h / 2), (0, 1, 0))
        else:
            c = box(bx, bx + w, Y_BOARD_F, Y_BOARD_F + ht, bz, bz + h)
        comps[name] = c
    return pb, comps


def make_mount_screws():
    """M3 x 8 screws from inside the box into the pump's and the skirt's inserts (reference)."""
    out = []
    for x, z in mount_xz():
        sh = cyl_dir(1.5, 8, (x, Y_IN, z), (0, -1, 0))
        hd = cyl_dir(2.75, 3, (x, Y_IN, z), (0, 1, 0))
        out.append(sh.fuse(hd))
    return out


def make_feet():
    import pump
    out = []
    for x, y in feet_xy():
        f = pump.make_foot()
        f.translate(V(x, y, Z_BOT))
        out.append(f)
    return out


# --------------------------------------------------------------------------
def main():
    import pump
    print("== Electronics housing ==")
    print(f"  box outer {2 * XO:.1f} (x) x {Y_FRONT - Y_BACK:.1f} (y, depth) x {Z_TOP - Z_BOT:.1f} (z) mm;"
          f" z {Z_BOT:.1f}..{Z_TOP:.1f} (pump top {P.Z_TOP:.1f}, motor bottom {-P.MOTOR_LEN:.1f})")
    doc = App.newDocument("electronics_assembly")
    bx = make_box()
    lid = make_lid()
    board, comps = make_board_dummy()
    screws = make_mount_screws()
    for name, s in [("electronics_box", bx), ("electronics_lid", lid)]:
        report(name, s)
        export_part(name, s, doc)
    pbase = pump.make_base()
    plid = pump.make_lid()
    motor = pump.make_motor_dummy()
    skirt = pump.make_skirt()
    feet = make_feet()
    for n, s in [("ref_pump_base", pbase), ("ref_pump_lid", plid), ("ref_motor", motor),
                 ("ref_pump_skirt", skirt)] + [(f"ref_foot_{i}", f) for i, f in enumerate(feet)] + [
                 ("ref_perfboard", board)] + [(f"ref_comp_{k}", c) for k, c in comps.items()] \
            + [(f"ref_screw_{i}", s) for i, s in enumerate(screws)]:
        doc.addObject("Part::Feature", n).Shape = s
    save_doc(doc, "electronics_assembly")

    print("== Checks ==")
    ok = True
    allc = fuse_all(list(comps.values()))
    ok &= check_no_overlap("box vs pump base", bx, pbase)
    ok &= check_no_overlap("box vs pump lid", bx, plid)
    ok &= check_no_overlap("box vs motor", bx, motor)
    ok &= check_no_overlap("box vs skirt", bx, skirt)
    ok &= check_no_overlap("lid vs skirt", lid, skirt)
    ok &= pump.check_feet(feet, bx, "box")
    ok &= check_no_overlap("mount screws vs skirt (they sit in the insert holes)", fuse_all(screws), skirt)
    # the motor cable slots of box and skirt must line up: a straight bar passes both
    mx, mz, mw, mh = P.MOTOR_CABLE_SLOT
    bar = box(mx - mw / 2 + 0.5, mx + mw / 2 - 0.5, P.HOUSING_HALF - 8, Y_IN + 2, mz - mh / 2 + 0.5,
              mz + mh / 2 - 0.5)
    ok &= check_no_overlap("motor cable path vs box", bar, bx)
    ok &= check_no_overlap("motor cable path vs skirt", bar, skirt)
    print(f"  space under the board: {Z_BOARD0 - ZI0:.1f} mm (floor top {ZI0:.1f}, board bottom {Z_BOARD0:.1f})")
    ok &= check_no_overlap("lid vs pump lid", lid, plid)
    ok &= check_no_overlap("box vs perfboard", bx, board)
    ok &= check_no_overlap("box vs components", bx, allc)
    ok &= check_no_overlap("lid vs components", lid, allc)
    ok &= check_no_overlap("lid vs box", lid, bx)
    ok &= check_no_overlap("mount screws vs perfboard", fuse_all(screws), board)
    # the board must slide in from the front past the lid-screw pillars
    sweep = box(-P.PERF_W / 2, P.PERF_W / 2, Y_BOARD, Y_LID + 5, Z_BOARD0, Z_BOARD0 + P.PERF_H)
    ok &= check_no_overlap("board insertion path vs box", sweep, bx)
    print(f"  ALL CHECKS {'PASSED' if ok else 'FAILED'}")

    grey, blue, green, dark = (0.75, 0.77, 0.8), (0.35, 0.55, 0.85), (0.25, 0.6, 0.35), (0.2, 0.2, 0.22)
    items = [(pbase, grey, 1.0), (plid, grey, 1.0), (motor, dark, 1.0), (skirt, grey, 1.0), (bx, blue, 1.0),
             (board, green, 1.0)] + [(c, (0.15, 0.15, 0.18), 1.0) for c in comps.values()] + \
        [(f, dark, 1.0) for f in feet]
    render(os.path.join(OUT_DIR, "electronics_assembly.png"), items, elev=22, azim=60,
           title="The brick: pump, skirt and electronics box (lid off)")
    return ok
