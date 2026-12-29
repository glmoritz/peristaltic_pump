"""Bucket fitting: the flow tester's supply hose through a hole in the bucket.

Run headless:  cad/build.sh flow_supply
Outputs:       cad/out/supply_*.stl / .step, flow_supply.png

  supply_fitting : flange (inside the bucket), threaded shank, hose barb
  supply_nut     : outside, tightened by hand
  supply_washer  : 2x TPU, one on each side of the bucket's wall

Frame: axis = z, flange face on z = 0, barb up. That is also the print position.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np  # noqa: E402
import Part  # noqa: E402

import params as P  # noqa: E402
from cadlib import V, OUT_DIR, box, cyl, ring, hexagon_prism, export_part, report, render  # noqa: E402

FL_D, FL_T = P.FS_FLANGE
NUT_AF, NUT_H = P.FS_NUT
CORE_R = P.FS_THREAD_D / 2 - P.FS_THREAD_H
Z_END = FL_T + 2 * P.FS_WASHER_T + P.FS_WALL_MAX + NUT_H     # end of the thread
BARB_L = 15.0


def thread(core_r, z0, z1):
    """Core and helical ridge between z0 and z1. The ridge's phase depends only on z."""
    p, h, crest = P.FS_THREAD_P, P.FS_THREAD_H, P.FS_THREAD_CREST
    turns = 9                                                # always the same helix, trimmed below
    helix = Part.Wire(Part.makeHelix(p, turns * p, core_r).Edges)
    e = 0.08                                                 # ridge sunk into the core
    assert crest + 2 * (h + e) < p, "neighbouring turns overlap: CAD cuts then fail silently"
    a, b = crest / 2 + h + e, crest / 2
    prof = Part.makePolygon([V(core_r - e, 0, -a), V(core_r + h, 0, -b), V(core_r + h, 0, b),
                             V(core_r - e, 0, a), V(core_r - e, 0, -a)])
    ridge = helix.makePipeShell([prof], True, True)
    s = cyl(core_r, -5, turns * p + 5).fuse(ridge)
    return s.common(cyl(20, z0, z1))


def make_fitting():
    s = cyl(FL_D / 2, 0, FL_T).fuse(thread(CORE_R, FL_T - 0.5, Z_END))
    core, r = P.FT_BARB_D[0] / 2, P.FT_BARB_D[1] / 2
    s = s.fuse(cyl(core, Z_END - 0.5, Z_END + BARB_L))
    for k in range(3):                                       # each ridge slopes towards the hose
        s = s.fuse(Part.makeCone(r, core - 0.2, 3.0, V(0, 0, Z_END + 4 + 3.5 * k), V(0, 0, 1)))
    return s.cut(cyl(P.FS_BORE_D / 2, -1, FL_T)).cut(cyl(1.3, 0, Z_END + BARB_L + 1)).removeSplitter()


def make_nut(z0):
    r = P.FS_THREAD_D / 2 + P.FS_THREAD_CLR
    s = hexagon_prism(NUT_AF, z0, z0 + NUT_H).cut(thread(CORE_R + P.FS_THREAD_CLR, z0 - 1, z0 + NUT_H + 1))
    for a, b, z in ((r + 0.6, r - 0.9, z0), (r - 0.9, r + 0.6, z0 + NUT_H - 1.5)):   # lead-ins
        s = s.cut(Part.makeCone(a, b, 1.5, V(0, 0, z), V(0, 0, 1)))
    return s.removeSplitter()


def make_washer(z0):
    return ring(FL_D / 2, P.FS_HOLE_D / 2, z0, z0 + P.FS_WASHER_T)


# --------------------------------------------------------------------------
# FreeCAD's booleans fail without an error on the helical solids (an empty result
# looks like "no overlap"), so the checks and the section picture use the meshes.
# --------------------------------------------------------------------------
def triangles(shape, deflection=0.03):
    pts, tris = shape.tessellate(deflection)
    return np.array([[p.x, p.y, p.z] for p in pts])[np.array(tris)]


def inside(tri, pts):
    """Which points are in the solid: count the triangles a slanted ray crosses."""
    d = np.array([0.5773, 0.5771, 0.5777])
    v0, e1, e2 = tri[:, 0], tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
    h = np.cross(d, e2)
    a = (e1 * h).sum(1)
    k = abs(a) > 1e-12
    v0, e1, e2, h, a = v0[k], e1[k], e2[k], h[k], a[k]
    out = np.zeros(len(pts), bool)
    for i in range(0, len(pts), 200):
        s = pts[i:i + 200, None, :] - v0[None]
        u = (s * h).sum(2) / a
        q = np.cross(s, e1)
        w = (q @ d) / a
        t = (q * e2).sum(2) / a
        out[i:i + 200] = ((u >= 0) & (w >= 0) & (u + w <= 1) & (t > 0)).sum(1) % 2 == 1
    return out


def radii(tri, z0, z1):
    v = tri.reshape(-1, 3)
    v = v[(v[:, 2] > z0) & (v[:, 2] < z1)]
    return np.hypot(v[:, 0], v[:, 1])


def common_mm3(a, b, r0, r1, z0, z1, n=6000):
    """Volume inside both solids, sampled in a ring."""
    rng = np.random.default_rng(1)
    r, t = np.sqrt(rng.uniform(r0 * r0, r1 * r1, n)), rng.uniform(0, 2 * np.pi, n)
    p = np.c_[r * np.cos(t), r * np.sin(t), rng.uniform(z0, z1, n)]
    return (inside(a, p) & inside(b, p)).mean() * np.pi * (r1 * r1 - r0 * r0) * (z1 - z0)


class Clipped:
    """The mesh behind the plane y = 0, for cadlib.render()."""

    def __init__(self, shape):
        self.shape = shape

    def tessellate(self, deflection):
        pts, tris = [], []
        for t in triangles(self.shape, deflection):
            poly = []
            for p, q in zip(t, np.roll(t, -1, 0)):
                if p[1] >= 0:
                    poly.append(p)
                if (p[1] >= 0) != (q[1] >= 0):
                    poly.append(p + (q - p) * p[1] / (p[1] - q[1]))
            tris += [(len(pts), len(pts) + i, len(pts) + i + 1) for i in range(1, len(poly) - 1)]
            pts += [V(*p) for p in poly]
        return pts, tris


def main():
    print("== Bucket fitting ==")
    wall = 2.0                                               # as drawn
    z_wall = FL_T + P.FS_WASHER_T
    z_nut = z_wall + wall + P.FS_WASHER_T
    fit, nut = make_fitting(), make_nut(z_nut)
    w1, w2 = make_washer(FL_T), make_washer(z_wall + wall)
    ok = True
    for n, s, z0 in (("supply_fitting", fit, 0), ("supply_nut", nut, z_nut), ("supply_washer", w1, FL_T)):
        report(n, s)
        s = s.copy()
        s.translate(V(0, 0, -z0))
        export_part(n, s)
        ok &= s.isValid() and len(s.Solids) == 1
    print("== Checks ==")
    bucket = box(-25, 25, -25, 25, z_wall, z_wall + wall).cut(cyl(P.FS_HOLE_D / 2, 0, 50))
    f, n = triangles(fit), triangles(nut)

    def check(label, good, value):
        print(f"  [{'OK ' if good else 'FAIL'}] {label}: {value}")
        return good
    shank = radii(f, FL_T + 0.01, 99).max()
    ok &= check("shank passes the bucket hole and the washers", shank < P.FS_HOLE_D / 2 - 0.1,
                f"radius {shank:.2f} in {P.FS_HOLE_D / 2:.2f} mm")
    barb, nut_r = radii(f, Z_END + 0.01, 99).max(), radii(n, 0, 99).min()
    ok &= check("nut passes over the hose barb", barb < nut_r - 0.5, f"radius {barb:.2f} in {nut_r:.2f} mm")
    bore = radii(f, -1, 99).min()
    ok &= check("bore open from end to end", bore > 1.2, f"smallest radius {bore:.2f} mm")
    r0, r1 = CORE_R - 0.2, P.FS_THREAD_D / 2 + 0.5
    v = common_mm3(f, n, r0, r1, z_nut, z_nut + NUT_H)
    ok &= check("nut vs fitting, threads in step: overlap", v < 0.2, f"{v:.1f} mm3")
    dz = P.FS_THREAD_P / 2                                   # the thread must hold the nut
    v = common_mm3(f, n + np.array([0, 0, dz]), r0, r1, z_nut + dz, z_nut + dz + NUT_H)
    ok &= check("nut pulled half a turn without turning hits the thread", v > 20, f"{v:.0f} mm3")
    print(f"  clamps a wall up to {P.FS_WALL_MAX:.0f} mm; stands out "
          f"{Z_END + BARB_L - z_wall - wall:.0f} mm from a {wall:.0f} mm wall")
    parts = [(fit, (0.35, 0.55, 0.85)), (nut, (0.95, 0.6, 0.2)), (w1, (0.25, 0.25, 0.28)),
             (w2, (0.25, 0.25, 0.28)), (bucket, (0.75, 0.77, 0.8))]
    cut = [(Clipped(s), c, 1.0) for s, c in parts]
    render(os.path.join(OUT_DIR, "flow_supply.png"), cut, elev=12, azim=-80, title="Bucket fitting, section (upside down: inside of the bucket below)",
           deflection=0.15)
    print(f"  ALL CHECKS {'PASSED' if ok else 'FAILED'}")
    return ok
