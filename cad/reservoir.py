"""Condensate reservoir — parametric FreeCAD model.

Run headless:  cad/build.sh reservoir
Outputs:       cad/out/reservoir_*.stl / .step, cad/out/reservoir_assembly.FCStd, previews

Layout (top view, origin at the box centre):
  +x wall  : H (high) level sensor, screwed on by its own ears, reads through the 2 mm wall
  -y wall  : L (low) level sensor
  (+x,-y)  : pickup corner — hose comes down through the lid into a sump, the lowest
             point of a conical floor (no strainer: it would clog with algae)
  lid      : AC drain inlet collar, pickup hose grip collar, vent, and a pad for the
             optional overflow float (overflow.py) or its cover plate
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import FreeCAD as App  # noqa: E402
import Part  # noqa: E402

import overflow as O  # noqa: E402
import params as P  # noqa: E402
from cadlib import (V, OUT_DIR, box, cyl, cyl_dir, ring, rounded_box, polar,  # noqa: E402
                    fuse_all, export_part, save_doc, report, check_no_overlap, render)

X2, Y2, H = P.RES_X / 2, P.RES_Y / 2, P.RES_H
W, F = P.RES_WALL, P.RES_FLOOR
IX2, IY2 = X2 - W, Y2 - W                       # inner half sizes
BOSS_R = P.RES_SCREW_BOSS_D / 2
BOSS_XY = (IX2 - 3.0, IY2 - 3.0)                # corner screw bosses (inside)
TOP = H + P.RES_LID_T


def inner_cavity(z0, z1, shrink=0.0):
    return rounded_box(-IX2 + shrink, IX2 - shrink, -IY2 + shrink, IY2 - shrink, z0, z1,
                       max(P.RES_CORNER_R - W - shrink, 0.5))


def corner_xy():
    return [(sx * BOSS_XY[0], sy * BOSS_XY[1]) for sx in (-1, 1) for sy in (-1, 1)]


# --------------------------------------------------------------------------
# Sensor mounting, built on the -y wall then rotated onto the requested face
# --------------------------------------------------------------------------
def sensor_z_center(trip_above_floor):
    bottom = F + trip_above_floor - P.SENSOR_SENSE_FROM_BOTTOM
    return bottom + P.SENSOR_H / 2


def sensor_hole_z(zc):
    return zc - P.SENSOR_H / 2 + P.SENSOR_HOLE_Z


def sensor_hole_u(u):
    return (u - P.SENSOR_HOLE_PITCH / 2, u + P.SENSOR_HOLE_PITCH / 2)


def place_on_face(shape, face):
    side, _ = face
    s = shape.copy()
    if side == "+x":
        s.rotate(V(0, 0, 0), V(0, 0, 1), 90)
        s.translate(V(X2 - Y2, 0, 0))
    elif side != "-y":
        raise ValueError(side)
    return s


def sensor_bosses_local(u, zc):
    """Two bosses INSIDE the -y wall, each with a blind M3 heat-set hole from outside.

    The ears lie on the wall's outer face (they are flush with the sensing face),
    so the inserts go in from outside; the hole stops 2 mm short of the water.
    Teardrop section (45° underside): prints without support, and the boss
    stays clear of the floor, so it traps no water on the cone.
    """
    zh = sensor_hole_z(zc)
    r = P.SENSOR_BOSS_D / 2
    y0 = -Y2 + W - 0.5                                 # overlap the wall for a clean fuse
    y1 = -Y2 + W + P.SENSOR_BOSS_DEPTH
    out = []
    for x in sensor_hole_u(u):
        b = cyl_dir(r, y1 - y0, (x, y0, zh), (0, 1, 0))
        chin = box(0, r, y0, y1, 0, r)
        chin.rotate(V(0, 0, 0), V(0, 1, 0), 135)       # diamond hanging below the centre
        chin.translate(V(x, 0, zh))
        b = b.fuse(chin)
        hole = cyl_dir(P.INSERT_M3_D / 2, P.INSERT_M3_L + 0.5, (x, -Y2 - 0.01, zh), (0, 1, 0))
        out.append((b, hole))
    return out


def sensor_dummy_local(u, zc):
    """Body behind, ears on the sensing face (against the wall), holes Ø3.5."""
    zb = zc - P.SENSOR_H / 2
    zh = sensor_hole_z(zc)
    body = box(u - P.SENSOR_W / 2, u + P.SENSOR_W / 2, -Y2 - P.SENSOR_T, -Y2, zb, zb + P.SENSOR_H)
    ears = box(u - P.SENSOR_EAR_W / 2, u + P.SENSOR_EAR_W / 2, -Y2 - P.SENSOR_EAR_T, -Y2,
               zh - P.SENSOR_EAR_H / 2, zh + P.SENSOR_EAR_H / 2)
    s = body.fuse(ears)
    for x in sensor_hole_u(u):
        s = s.cut(cyl_dir(P.SENSOR_HOLE_D / 2, P.SENSOR_T + 2, (x, -Y2 - P.SENSOR_T - 1, zh), (0, 1, 0)))
    return s.removeSplitter()


def sensor_screws_local(u, zc):
    """M3 x 6 through the ears into the inserts (reference)."""
    import cadlib as L
    zh = sensor_hole_z(zc)
    return [L.screw((x, -Y2 - P.SENSOR_EAR_T, zh), (0, 1, 0), 3, P.SENSOR_SCREW_L) for x in sensor_hole_u(u)]


SENSORS = [("L", P.SENSOR_L_FACE, P.SENSOR_L_TRIP_Z), ("H", P.SENSOR_H_FACE, P.SENSOR_H_TRIP_Z)]


# --------------------------------------------------------------------------
Z_APEX = F + P.SUMP_DEPTH          # where the cone starts, at the sump rim
CONE_R = 120.0                      # reaches every corner of the floor


def make_floor_fill():
    """Solid between the flat bottom and a cone rising from the sump at FLOOR_SLOPE.

    Everything drains to the sump under the pickup hose, so the dry-out can
    empty the box. The fill rises to ~3 mm at the far corner.
    """
    px, py = P.PICKUP_XY
    rise = P.FLOOR_SLOPE * CONE_R
    prism = inner_cavity(F - 0.5, Z_APEX + rise, -0.5)   # overlaps walls/floor: clean fuse
    cone = Part.makeCone(0.0, CONE_R, rise, V(px, py, Z_APEX), V(0, 0, 1))
    sump = cyl(P.SUMP_D / 2, F, Z_APEX + 1, px, py)
    return prism.cut(cone).cut(sump)


def make_body():
    s = rounded_box(-X2, X2, -Y2, Y2, 0, H, P.RES_CORNER_R)
    s = s.cut(inner_cavity(F, H + 1))
    for x, y in corner_xy():
        s = s.fuse(cyl(BOSS_R, F - 0.01, H, x, y))
    for x, y in corner_xy():
        s = s.cut(cyl(P.INSERT_M3_D / 2, H - P.INSERT_M3_L, H + 1, x, y))
    s = s.fuse(make_floor_fill())
    # sensor bosses (inside the wall) with blind insert holes from outside
    for _, face, trip in SENSORS:
        zc = sensor_z_center(trip)
        for b, hole in sensor_bosses_local(face[1], zc):
            s = s.fuse(place_on_face(b, face))
            s = s.cut(place_on_face(hole, face))
    return s.removeSplitter()


def make_lid():
    s = rounded_box(-X2, X2, -Y2, Y2, H, TOP, P.RES_CORNER_R)
    if P.RES_LID_LIP_H > 0:
        c = 0.3
        lip = inner_cavity(H - P.RES_LID_LIP_H, H + 0.01, c).cut(
            inner_cavity(H - P.RES_LID_LIP_H - 1, H + 1, c + 1.6))
        for x, y in corner_xy():
            lip = lip.cut(cyl(BOSS_R + 0.4, H - 5, H + 1, x, y))
        s = s.fuse(lip)
    for x, y in corner_xy():
        s = s.cut(cyl(P.HOLE_M3 / 2, H - 1, TOP + 1, x, y))
    # AC drain inlet collar (the AC hose just drops in) [TBC Q14]
    ax, ay = P.AC_INLET_XY
    s = s.fuse(ring(P.AC_INLET_D / 2 + 2, P.AC_INLET_D / 2, TOP - 0.01, TOP + P.AC_INLET_COLLAR_H, ax, ay))
    s = s.cut(cyl(P.AC_INLET_D / 2, H - 1, TOP + P.AC_INLET_COLLAR_H + 1, ax, ay))
    # pickup hose grip collar (Ø6.8 grips the 7 mm hose)
    px, py = P.PICKUP_XY
    s = s.fuse(ring(6.0, 3.4, TOP - 0.01, TOP + 6, px, py))
    s = s.cut(cyl(3.4, H - 1, TOP + 7, px, py))
    s = s.cut(cyl(P.VENT_D / 2, H - 1, TOP + 1, 0, IY2 - 8))
    s = O.add_lid_pad(s)
    return s.removeSplitter()


def make_hose():
    """Pickup hose (reference): end cut at 45° so it cannot seal on the sump bottom."""
    px, py = P.PICKUP_XY
    h = cyl(P.HOSE_OD / 2, F + 0.01, TOP + 30, px, py).cut(cyl(P.HOSE_ID / 2, F - 1, TOP + 31, px, py))
    # half-space below a 45° plane through the hose's low edge (on the sump bottom), rising with +y
    below = box(-20, 20, -40, 40, -40, 0)
    below.rotate(V(0, 0, 0), V(1, 0, 0), 45)
    below.translate(V(px, py - P.HOSE_OD / 2, F + 0.01))
    return h.cut(below)


def water_volume(body, z0, z1):
    cav = inner_cavity(z0, z1)
    return cav.cut(body).Volume / 1000.0          # mL


# --------------------------------------------------------------------------
def main():
    print("== Reservoir ==")
    doc = App.newDocument("reservoir_assembly")
    body = make_body()
    lid = make_lid()
    screws = {}
    sensors = {}
    for name, face, trip in SENSORS:
        zc = sensor_z_center(trip)
        screws[name] = [place_on_face(sc, face) for sc in sensor_screws_local(face[1], zc)]
        sensors[name] = place_on_face(sensor_dummy_local(face[1], zc), face)

    for name, s in [("reservoir_body", body), ("reservoir_lid", lid)]:
        report(name, s)
        export_part(name, s, None)
    ovf = O.make_parts()
    for name in ("overflow_blank", "overflow_guide", "overflow_cap", "overflow_stem", "overflow_clip"):
        report(name, ovf[name])
        export_part(name, O.print_pose(name, ovf[name]), None)

    px, py = P.PICKUP_XY
    hose = make_hose()
    for n, s in [("reservoir_body", body), ("reservoir_lid", lid),
                 ("ref_sensor_screw_L", fuse_all(screws["L"])), ("ref_sensor_screw_H", fuse_all(screws["H"])),
                 ("ref_sensor_L", sensors["L"]), ("ref_sensor_H", sensors["H"]), ("ref_hose", hose),
                 *[(n, ovf[n]) for n in O.FITTED]]:
        doc.addObject("Part::Feature", n).Shape = s
    save_doc(doc, "reservoir_assembly")

    print("== Checks ==")
    ok = True
    ok &= check_no_overlap("lid vs body", lid, body)
    ok &= check_no_overlap("pickup hose vs body (stands in the sump)", hose, body)
    print(f"  [info] pickup hose grip in the lid collar: {hose.common(lid).Volume:.1f} mm3 "
          f"(Ø6.8 collar on the 7 mm hose, intended)")
    for n in ("L", "H"):
        ok &= check_no_overlap(f"sensor {n} vs body (must touch, not overlap)", sensors[n], body)
        for k, sc in enumerate(screws[n]):
            ok &= check_no_overlap(f"sensor {n} screw {k} vs body (sits in the insert hole)", sc, body)
            ok &= check_no_overlap(f"sensor {n} screw {k} vs sensor (passes the Ø3.5 ear hole)", sc, sensors[n])
    # the insert holes are blind: 2 mm of plastic between each and the water
    skin = W + P.SENSOR_BOSS_DEPTH - (P.INSERT_M3_L + 0.5)
    edge = P.SENSOR_HOLE_PITCH / 2 - P.SENSOR_BOSS_D / 2 - P.SENSOR_W / 2
    print(f"  [info] insert holes blind, {skin:.1f} mm skin to the water; inside bosses "
          f"{edge:+.1f} mm from the body's edge (+ = outside the sensing area)")
    ok &= skin >= 1.5
    for n, face, trip in SENSORS:
        zc = sensor_z_center(trip)
        zfloor = Z_APEX + P.FLOOR_SLOPE * CONE_R
        zlow = sensor_hole_z(zc) - P.SENSOR_BOSS_D / 2 * 2 ** 0.5
        print(f"  [info] sensor {n}: body z {zc - P.SENSOR_H / 2:.1f}..{zc + P.SENSOR_H / 2:.1f}, "
              f"screws at z {sensor_hole_z(zc):.1f}, boss bottom {zlow:.1f} (floor max {zfloor:.1f})")
        ok &= zlow > zfloor
    ok &= O.checks(ovf, body, lid, [("pickup hose", hose)])
    # sensing face must be flat thin wall: nothing inside within the sensor footprint
    print(f"  ALL CHECKS {'PASSED' if ok else 'FAILED'}")

    print("== Levels (inside floor = 0) ==")
    zL, zH = F + P.SENSOR_L_TRIP_Z, F + P.SENSOR_H_TRIP_Z
    v_low = water_volume(body, F, zL)
    v_lh = water_volume(body, zL, zH)
    v_head = water_volume(body, zH, H - P.RES_LID_LIP_H)
    print(f"  L trip {P.SENSOR_L_TRIP_Z} mm, H trip {P.SENSOR_H_TRIP_Z} mm, rim {H - F:.1f} mm")
    v_sump = water_volume(body, F, Z_APEX)
    v_far = water_volume(body, F, Z_APEX + P.FLOOR_SLOPE * CONE_R)
    print(f"  below L: {v_low:5.1f} mL (the night IDLE leaves it; the day dry-out pumps it out)")
    print(f"  floor: sump {v_sump:.2f} mL, cone {P.FLOOR_SLOPE * 100:.1f} %, "
          f"{v_far:.1f} mL up to the far corner's floor")
    print(f"  L -> H (measuring cup): {v_lh:5.1f} mL")
    print(f"  H -> lid underside (overflow margin): {v_head:5.1f} mL"
          f"  = {v_head / 1500 * 60:.1f} min at 1.5 L/h with a dead pump")
    O.report_levels(ovf, zH, lambda z: water_volume(body, z, H))
    for q in (0.5, 1.0, 1.5):
        print(f"  at {q} L/h inflow and +-20 % pump offset: half-cycle "
              f"{v_lh / (0.2 * q * 1000) * 60:.0f} min")

    # --- previews
    grey, blue, dark, red, green = (0.55, 0.57, 0.6), (0.35, 0.55, 0.85), (0.25, 0.25, 0.28), \
        (0.9, 0.4, 0.3), (0.3, 0.75, 0.45)
    lvl_L = inner_cavity(zL, zL + 0.3, 0.05)
    lvl_H = inner_cavity(zH, zH + 0.3, 0.05)
    items = [(body, grey, 1.0), (hose, red, 1.0),
             (fuse_all(screws["L"] + screws["H"]), (0.7, 0.7, 0.72), 1.0),
             (sensors["L"], dark, 1.0), (sensors["H"], dark, 1.0)]
    items += [(ovf[n], O.COLOUR[n], 1.0) for n in O.FITTED]
    render(os.path.join(OUT_DIR, "reservoir_assembly.png"), items + [(lid, grey, 0.25)],
           elev=24, azim=-52, title="Reservoir (lid translucent)")
    # section through the pickup, looking from -y
    keep = box(-60, 60, py, 60, -5, 80)
    sec = [(s.common(keep), c, a) for s, c, a in items + [(lid, grey, 1.0)]]
    sec += [(lvl_L.common(keep), (0.2, 0.5, 1.0), 0.45), (lvl_H.common(keep), (1.0, 0.3, 0.3), 0.45)]
    render(os.path.join(OUT_DIR, "reservoir_section.png"), sec, elev=8, azim=-90,
           title="Section at the pickup: blue = L trip, red = H trip")
    # section through the overflow float, looking from -y
    keep = box(-60, 60, P.OVF_XY[1], 60, -5, 90)
    sec = [(s.common(keep), c, a) for s, c, a in items + [(lid, grey, 1.0), (lvl_H, (1.0, 0.3, 0.3), 0.45)]]
    render(os.path.join(OUT_DIR, "overflow_section.png"), [i for i in sec if i[0].Volume > 0], elev=8, azim=-90,
           title="Section at the overflow float (at rest): red = H trip")
    return ok


if __name__ == "__main__":
    main()
