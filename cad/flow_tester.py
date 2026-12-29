"""Flow tester: makes the test inflows of docs/test_procedure.md (tests 6 to 8).

Run headless:  cad/build.sh flow_tester
Outputs:       cad/out/flow_*.stl / .step, flow_tester_assembly.FCStd, previews

A bucket feeds the bar through the 4x7 hose. Each open jet gives a fixed flow
that depends only on its hole and on the height of the water in the bucket.

  flow_bar    : hose barb, channel, one tapered socket per jet
  flow_jet    : push-in plug with a 1 mm face, drilled by hand (print spares)
  flow_cap    : TPU, closes a drilled jet
  flow_nozzle : same plug, takes a brass M6 printer nozzle instead of a drilled hole.
                Undrilled flow_jets close the other sockets
  flow_funnel : holds the bar, stands in the reservoir lid's AC inlet

Frame: funnel axis = z, z = 0 on top of the lid's inlet collar.
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import FreeCAD as App  # noqa: E402
import Part  # noqa: E402

import params as P  # noqa: E402
import reservoir as R  # noqa: E402
from cadlib import (V, OUT_DIR, box, cyl, cyl_dir, fuse_all, export_part, save_doc,  # noqa: E402
                    report, check_no_overlap, render, hexagon_prism)

BX, BY, BZ = P.FT_BAR
Z_CONE = P.FT_FUNNEL_CONE_H
Z_RIM = Z_CONE + P.FT_FUNNEL_RIM_H
Z_BAR0 = Z_RIM - P.FT_SEAT_DEPTH                   # the bar's lower face
Z_BAR = Z_BAR0 + BZ / 2
Z_CH = Z_BAR + P.FT_CHANNEL_Z
FLANGE_T = 2.0
CONE_T = (P.FT_FLANGE_D - P.FT_NOSE_D) / 2         # 45 degrees, prints nose down
Z_NOSE = Z_BAR0 - FLANGE_T - CONE_T
Z_TIP = Z_NOSE - P.FT_NOSE_L
BARB_L = 14.0
SPOUT_L = P.AC_INLET_COLLAR_H + P.RES_LID_T + 1.0  # ends 1 mm under the lid


def jet_x():
    n = len(P.FT_JETS)
    return [(i - (n - 1) / 2) * P.FT_PITCH for i in range(n)]


def stadium(s, r, z):
    """Wire: two half circles of radius r, centres at x = +-s."""
    arc1 = Part.Arc(V(s, -r, z), V(s + r, 0, z), V(s, r, z)).toShape()
    l1 = Part.makeLine(V(s, r, z), V(-s, r, z))
    arc2 = Part.Arc(V(-s, r, z), V(-s - r, 0, z), V(-s, -r, z)).toShape()
    l2 = Part.makeLine(V(-s, -r, z), V(s, -r, z))
    return Part.Wire([arc1, l1, arc2, l2])


def loft(a, b):
    return Part.makeLoft([a, b], True, True)


def cone(r0, r1, z0, z1, x=0.0):
    return Part.makeCone(r0, r1, z1 - z0, V(x, 0, z0), V(0, 0, 1))


def make_bar():
    s = box(-BX / 2, BX / 2, -BY / 2, BY / 2, Z_BAR0, Z_BAR0 + BZ)
    # barb: core and three ridges, each with its slope towards the hose
    x0 = BX / 2
    core, ridge = P.FT_BARB_D[0] / 2, P.FT_BARB_D[1] / 2
    s = s.fuse(cyl_dir(core, BARB_L + 0.5, (x0 - 0.5, 0, Z_CH), (1, 0, 0)))
    for k in range(3):
        s = s.fuse(Part.makeCone(ridge, core - 0.2, 3.0, V(x0 + 4 + 3.5 * k, 0, Z_CH), V(1, 0, 0)))
    s = s.cut(bar_water())
    # 1..n dots on top: which jet is which
    for i, x in enumerate(jet_x()):
        for k in range(i + 1):
            s = s.cut(cyl(0.8, Z_BAR0 + BZ - 0.6, Z_BAR0 + BZ + 1, x + (k - i / 2) * 2.4, 0))
    return s.removeSplitter()


def bar_water():
    """Channel, barb bore and sockets: the space cut out of the bar."""
    x0 = BX / 2
    w = cyl_dir(P.FT_CHANNEL_D / 2, jet_x()[-1] - jet_x()[0] + 12, (jet_x()[0] - 6, 0, Z_CH), (1, 0, 0))
    w = w.fuse(cyl_dir(1.3, x0 + BARB_L + 1, (0, 0, Z_CH), (1, 0, 0)))
    r0, r1 = P.FT_PLUG_D[0] / 2, P.FT_PLUG_D[1] / 2
    k = (r1 - r0) / P.FT_PLUG_L                    # same taper, 1 mm deeper than the plug
    for x in jet_x():
        w = w.fuse(cone(r0 - k, r1 + k, Z_BAR0 - 1, Z_BAR0 + P.FT_PLUG_L + 1, x))
    return w


def make_jet(x=0.0, drill=None):
    s = cyl(P.FT_NOSE_D / 2, Z_TIP, Z_NOSE + 0.01, x)
    s = s.fuse(cone(P.FT_NOSE_D / 2, P.FT_FLANGE_D / 2, Z_NOSE, Z_NOSE + CONE_T, x))
    s = s.fuse(cyl(P.FT_FLANGE_D / 2, Z_BAR0 - FLANGE_T, Z_BAR0, x))
    s = s.fuse(cone(P.FT_PLUG_D[0] / 2, P.FT_PLUG_D[1] / 2, Z_BAR0 - 0.01, Z_BAR0 + P.FT_PLUG_L, x))
    s = s.cut(cyl(1.7, Z_TIP + P.FT_FACE_T, Z_BAR0 + 20, x))
    if drill:
        s = s.cut(cyl(drill / 2, Z_TIP - 1, Z_BAR0, x))
    else:                                          # centre mark for the drill
        s = s.cut(cone(0.6, 0.0, Z_TIP - 0.01, Z_TIP + 0.4, x))
    return s.removeSplitter()


def make_nozzle_adapter(x=0.0):
    """The thread sits below the bar, so screwing the nozzle in cannot swell the taper."""
    z0 = Z_BAR0 - P.FT_NOZZLE_HOLE_L
    r = P.FT_NOZZLE_HOLE_D / 2
    s = cyl(P.FT_FLANGE_D / 2, z0, Z_BAR0, x)
    s = s.fuse(cone(P.FT_PLUG_D[0] / 2, P.FT_PLUG_D[1] / 2, Z_BAR0 - 0.01, Z_BAR0 + P.FT_PLUG_L, x))
    s = s.cut(cyl(r, z0 - 1, Z_BAR0, x)).cut(cyl(1.7, z0, Z_BAR0 + 20, x))
    return s.cut(cone(r + 0.6, r, z0 - 0.01, z0 + 0.6, x)).removeSplitter()    # lead-in


def make_nozzle_ref(x=0.0):
    """The part of the nozzle below the adapter."""
    af, h, c = P.FT_NOZZLE_BODY
    z0 = Z_BAR0 - P.FT_NOZZLE_HOLE_L
    return hexagon_prism(af, z0 - h, z0, x, 0).fuse(cone(0.5, af / 2 - 0.5, z0 - h - c, z0 - h + 0.01, x))


def make_cap(x=0.0):
    depth = P.FT_NOSE_L - 1.0
    s = cyl(P.FT_NOSE_D / 2 + 2.0, Z_TIP - 1.6, Z_TIP + depth, x)
    return s.cut(cyl((P.FT_NOSE_D - P.FT_CAP_SQUEEZE) / 2, Z_TIP, Z_TIP + depth + 1, x))


def make_funnel():
    r, s_ = P.FT_FUNNEL_R, P.FT_FUNNEL_S
    w = P.FT_WALL
    r_sp = (P.AC_INLET_D - P.FT_SPOUT_CLR) / 2
    r_in = r_sp - 1.7
    r_sh = P.AC_INLET_D / 2 + 2.5                  # shoulder on the collar
    out = loft(stadium(0.25, r_sh, 0), stadium(s_, r + w, Z_CONE))
    out = out.fuse(Part.Face(stadium(s_, r + w, Z_CONE)).extrude(V(0, 0, P.FT_FUNNEL_RIM_H)))
    out = out.fuse(cyl(r_sp, -SPOUT_L, 1))
    inn = loft(stadium(0.25, r_in - 0.25, 0), stadium(s_, r, Z_CONE))
    inn = inn.fuse(Part.Face(stadium(s_, r, Z_CONE)).extrude(V(0, 0, P.FT_FUNNEL_RIM_H + 1)))
    inn = inn.fuse(cyl(r_in, -SPOUT_L - 1, 0.5))
    s = out.cut(inn)
    # Notches for the bar in both ends. The bar rests on two narrow ledges; the 45-degree V
    # between them lets the curved end wall print rim down without a bridge.
    h = BY / 2 + 0.3
    v = h - P.FT_LEDGE
    pts = [V(-100, y, z) for y, z in ((-h, Z_RIM + 1), (-h, Z_BAR0), (-v, Z_BAR0), (0, Z_BAR0 - v),
                                      (v, Z_BAR0), (h, Z_BAR0), (h, Z_RIM + 1), (-h, Z_RIM + 1))]
    return s.cut(Part.Face(Part.makePolygon(pts)).extrude(V(200, 0, 0))).removeSplitter()


def print_pose(name, s):
    s = s.copy()
    if name == "flow_bar":
        s.rotate(V(0, 0, 0), V(0, 1, 0), -90)      # standing, barb up
    elif name == "flow_funnel":
        s.rotate(V(0, 0, 0), V(1, 0, 0), 180)      # rim on the bed
    b = s.BoundBox
    s.translate(V(-b.Center.x, -b.Center.y, -b.ZMin))
    return s


def flow_lh(d, cd=P.FT_CD):
    """Free jet: Cd * area * sqrt(2 g h), in L/h."""
    return cd * math.pi / 4 * d * d * math.sqrt(2 * 9810 * P.FT_HEAD) * 3600 / 1e6


def main():
    print("== Flow tester ==")
    bar, funnel = make_bar(), make_funnel()
    jet, cap, adapter = make_jet(), make_cap(), make_nozzle_adapter()
    jets = [make_jet(x, d) for x, d in zip(jet_x(), P.FT_JETS)]
    ok = True
    for n, s in (("flow_bar", bar), ("flow_jet", jet), ("flow_cap", cap), ("flow_funnel", funnel),
                 ("flow_nozzle", adapter)):
        report(n, s)
        export_part(n, print_pose(n, s))
        ok &= s.isValid() and len(s.Solids) == 1

    print("== Checks ==")
    caps = [make_cap(x) for x in jet_x()]
    ok &= check_no_overlap("bar vs funnel", bar, funnel)
    for i, j in enumerate(jets):
        ok &= check_no_overlap(f"jet {i + 1} vs bar (same taper: touches)", j, bar, 0.05)
        ok &= check_no_overlap(f"cap {i + 1} vs funnel", caps[i], funnel)
    for a, b in zip(caps, caps[1:]):
        ok &= check_no_overlap("cap vs next cap", a, b)
    adapters = [make_nozzle_adapter(x) for x in jet_x()]
    nozzles = [make_nozzle_ref(x) for x in jet_x()]
    for i, (a, n_) in enumerate(zip(adapters, nozzles)):
        ok &= check_no_overlap(f"nozzle adapter {i + 1} vs bar (same taper: touches)", a, bar, 0.05)
        ok &= check_no_overlap(f"nozzle + adapter {i + 1} vs funnel", a.fuse(n_), funnel)
        if i:
            ok &= check_no_overlap("nozzle adapter vs next one", a.fuse(n_), adapters[i - 1].fuse(nozzles[i - 1]))
    # one connected water path, from the barb to every hole
    water = bar_water().cut(fuse_all(jets))
    for x, d in zip(jet_x(), P.FT_JETS):
        water = water.fuse(cyl(1.7, Z_TIP + P.FT_FACE_T, Z_BAR0 + P.FT_PLUG_L + 0.5, x))
        water = water.fuse(cyl(d / 2, Z_TIP, Z_BAR0, x))
    n = len(water.Solids)
    print(f"  [{'OK ' if n == 1 else 'FAIL'}] water path from the hose to every jet: {n} piece(s)")
    ok &= n == 1
    # on the real lid, long side along x or y, next to the hose and the float's cap
    ax, ay = P.AC_INLET_XY
    others = [("lid", R.make_lid()), ("pickup hose", R.make_hose())]
    ovf = R.O.make_parts()
    others += [(k, ovf[k]) for k in ("overflow_cap", "overflow_blank")]
    unit = funnel.fuse(bar)
    for ang in (0, 90, 180):
        u = unit.copy()
        u.rotate(V(0, 0, 0), V(0, 0, 1), ang)
        u.translate(V(ax, ay, R.TOP + P.AC_INLET_COLLAR_H))
        for k, s in others:
            ok &= check_no_overlap(f"on the lid, turned {ang}, vs {k}", u, s)
    print(f"  ALL CHECKS {'PASSED' if ok else 'FAILED'}")

    print(f"== Flows, water {P.FT_HEAD:.0f} mm above the jets, Cd {P.FT_CD} (estimate: weigh them) ==")
    for i, d in enumerate(P.FT_JETS):
        print(f"  jet {i + 1}: {d:.1f} mm  {flow_lh(d):4.2f} L/h  {flow_lh(d) * 1000 / 60:3.0f} mL/min")
    for d in P.FT_NOZZLES:
        print(f"  nozzle {d:.1f} mm  {flow_lh(d, P.FT_NOZZLE_CD):4.2f} L/h  "
              f"{flow_lh(d, P.FT_NOZZLE_CD) * 1000 / 60:3.0f} mL/min  (Cd {P.FT_NOZZLE_CD})")
    print(f"  jets' tips {R.TOP + P.AC_INLET_COLLAR_H + Z_TIP:.0f} mm above the reservoir's bottom")

    doc = App.newDocument("flow_tester_assembly")
    for k, s in [("flow_bar", bar), ("flow_funnel", funnel), ("flow_cap", caps[0])] + \
            [(f"flow_jet_{i + 1}", j) for i, j in enumerate(jets)]:
        doc.addObject("Part::Feature", k).Shape = s
    save_doc(doc, "flow_tester_assembly")
    blue, grey, orange, dark = (0.35, 0.55, 0.85), (0.6, 0.62, 0.65), (0.95, 0.6, 0.2), (0.25, 0.25, 0.28)
    items = [(bar, blue, 1.0), (caps[0], dark, 1.0), (caps[2], dark, 1.0)] + [(j, orange, 1.0) for j in jets]
    render(os.path.join(OUT_DIR, "flow_tester.png"), items + [(funnel, grey, 0.3)], elev=22, azim=-60,
           title="Flow tester (funnel translucent, jets 1 and 3 capped)")
    keep = box(-100, 100, 0, 60, -40, 100)
    brass = (0.85, 0.7, 0.25)
    blanks = [make_jet(x) for x in jet_x()[2:]]
    render(os.path.join(OUT_DIR, "flow_tester_nozzles.png"),
           [(s.common(keep), c, 1.0) for s, c in [(bar, blue), (funnel, grey)] + [(a, orange) for a in adapters[:2]]
            + [(n_, brass) for n_ in nozzles[:2]] + [(b, dark) for b in blanks]], elev=4, azim=-90,
           title="Section: 2 nozzles in adapters, 3 undrilled jets as plugs")
    render(os.path.join(OUT_DIR, "flow_tester_section.png"),
           [(s.common(keep), c, 1.0) for s, c, _ in items + [(funnel, grey, 1.0)]], elev=4, azim=-90,
           title="Section through the jets")
    return ok
