"""Optional overflow float on the reservoir lid (design.md §4.9).

A styrofoam block hangs just above the normal water level on a square stem. The
stem runs in a guide in the lid and carries a magnet in its head, under a cap. A
Hall switch outside the cap sees the magnet while the float hangs. High water
lifts the float, the magnet leaves the switch, and the output opens. A cut wire,
a lost magnet or a missing supply reads the same as high water.

  overflow_blank : cover plate, for the lid without the float
  overflow_guide : flange + spigot with the square hole
  overflow_cap   : splash cap with the pocket for the Hall switch (+x side)
  overflow_stem  : stem + magnet head, one piece
  overflow_clip  : 2x, slide into the stem's notches above and below the foam

Built by reservoir.py. Coordinates: reservoir frame, float at rest.
"""
import math

from cadlib import V, box, cyl, cyl_dir, rounded_box, check_no_overlap, screw
import params as P

CX, CY = P.OVF_XY
Z_LID0 = P.RES_H                                   # lid underside
Z_PAD0 = P.RES_H + P.RES_LID_T                     # lid top
Z_PAD = Z_PAD0 + P.OVF_PAD[2]                      # pad top
Z_REST = Z_PAD + P.OVF_FLANGE_T                    # guide top: the stem's head rests here
Z_GUIDE0 = Z_LID0 + 0.3                            # guide bottom, just inside the lid

Z_FOAM0 = P.RES_FLOOR + P.OVF_FOAM_Z
Z_FOAM1 = Z_FOAM0 + P.OVF_FOAM[2] - P.OVF_FOAM_SQUEEZE
Z_CLIP_TOP = Z_FOAM1 + P.OVF_CLIP_T
STROKE = Z_LID0 - Z_CLIP_TOP                       # rise until the upper clip meets the lid

HEAD_X = (-P.OVF_STEM / 2, 3.8)                    # flush with the stem's back: prints lying on it
HEAD_Y = 4.0
HEAD_H = 7.0
Z_MAGNET = Z_REST + HEAD_H / 2
Z_HALL = Z_MAGNET - P.OVF_REST_UP                  # the Hall element
CAP_X = (-3.2, 4.8)                                # cap cavity
CAP_Y = 5.0
CAP_T = 1.6
HALL_WALL = 1.2                                    # plastic between cavity and switch
Z_CAP_IN = Z_REST + HEAD_H + STROKE + 0.4
HALL_X = CAP_X[1] + HALL_WALL                      # the switch's face
HALL_DEPTH = 0.5                                   # element behind the face (TO-92 flat)
HALL_SIZE = (1.5, 4.1, 3.0)                        # x, y, z
HALL_TOP = 1.25                                    # element below the package top

FITTED = ("overflow_guide", "overflow_cap", "overflow_stem", "overflow_clips",
          "ref_overflow_foam", "ref_overflow_magnet", "ref_overflow_hall", "ref_overflow_screws")
_BLUE = (0.35, 0.55, 0.85)
COLOUR = {n: _BLUE for n in FITTED}
COLOUR.update({"ref_overflow_foam": (0.93, 0.93, 0.93), "ref_overflow_magnet": (0.8, 0.8, 0.82),
               "ref_overflow_hall": (0.1, 0.1, 0.1), "ref_overflow_screws": (0.7, 0.7, 0.72),
               "overflow_stem": (0.95, 0.6, 0.2), "overflow_clips": (0.95, 0.6, 0.2)})


def _at(s):
    s = s.copy()
    s.translate(V(CX, CY, 0))
    return s


def _plate(z0, z1):
    hx, hy = P.OVF_PAD[0] / 2, P.OVF_PAD[1] / 2
    return rounded_box(-hx, hx, -hy, hy, z0, z1, 3.0)


def screw_xy():
    return [(CX, CY - P.OVF_SCREW_Y), (CX, CY + P.OVF_SCREW_Y)]


def _screw_holes(s, z0, z1):
    for sy in (-1, 1):
        s = s.cut(cyl(P.HOLE_M3 / 2, z0 - 1, z1 + 1, 0, sy * P.OVF_SCREW_Y))
    return s


def add_lid_pad(lid):
    """Raised pad with 2 blind M3 insert holes and the hole for the guide's spigot."""
    s = lid.fuse(_at(_plate(Z_PAD0 - 0.01, Z_PAD)))
    s = s.cut(cyl(P.OVF_HOLE_D / 2, Z_LID0 - 1, Z_PAD + 1, CX, CY))
    for x, y in screw_xy():
        s = s.cut(cyl(P.INSERT_M3_D / 2, Z_PAD - P.INSERT_M3_L - 0.5, Z_PAD + 1, x, y))
    return s


def make_blank():
    return _screw_holes(_plate(Z_PAD, Z_REST), Z_PAD, Z_REST)


def make_guide():
    s = _plate(Z_PAD, Z_REST).fuse(cyl(P.OVF_HOLE_D / 2 - 0.2, Z_GUIDE0, Z_PAD + 0.01))
    h = P.OVF_STEM_HOLE / 2
    s = s.cut(box(-h, h, -h, h, Z_GUIDE0 - 1, Z_REST + 1))
    return _screw_holes(s, Z_PAD, Z_REST).removeSplitter()


def make_cap():
    z1 = Z_REST + P.OVF_FLANGE_T
    top = Z_CAP_IN + CAP_T
    s = _plate(Z_REST, z1)
    s = s.fuse(box(CAP_X[0] - CAP_T, HALL_X, -CAP_Y - CAP_T, CAP_Y + CAP_T, Z_REST, top))
    w = HALL_SIZE[1] / 2 + 0.1                     # pocket half-width
    s = s.fuse(box(HALL_X - 0.01, HALL_X + 1.7, -w - 1.6, w + 1.6, Z_REST, top))
    s = s.cut(box(CAP_X[0], CAP_X[1], -CAP_Y, CAP_Y, Z_REST - 1, Z_CAP_IN))
    # pocket open to the outside and down to the guide's flange: the leads leave there
    s = s.cut(box(HALL_X, HALL_X + 10, -w, w, Z_REST - 1, Z_HALL + HALL_TOP + 0.1))
    return _screw_holes(s, Z_REST, z1).removeSplitter()


def make_stem():
    h = P.OVF_STEM / 2
    z0 = Z_FOAM0 - P.OVF_CLIP_T - 1.5
    s = box(-h, h, -h, h, z0, Z_REST + 1)
    s = s.fuse(box(HEAD_X[0], HEAD_X[1], -HEAD_Y, HEAD_Y, Z_REST, Z_REST + HEAD_H))
    s = s.cut(cyl_dir(P.OVF_MAGNET_D / 2 + 0.05, 10, (HEAD_X[1] - P.OVF_MAGNET_T - 0.2, 0, Z_MAGNET), (1, 0, 0)))
    n = P.OVF_NECK / 2
    for z in (Z_FOAM0 - P.OVF_CLIP_T, Z_FOAM1):    # clip notches, 0.2 mm loose
        for sy in (-1, 1):
            ys = sorted((sy * n, sy * (h + 1)))
            s = s.cut(box(-h - 1, h + 1, ys[0], ys[1], z - 0.1, z + P.OVF_CLIP_T + 0.1))
    return s.removeSplitter()


def make_clip(z):
    n = P.OVF_NECK / 2 + 0.05
    return cyl(P.OVF_CLIP_D / 2, z, z + P.OVF_CLIP_T).cut(
        box(-P.OVF_STEM / 2 - 0.1, P.OVF_CLIP_D, -n, n, z - 1, z + P.OVF_CLIP_T + 1))


def make_parts():
    fx, fy, _ = P.OVF_FOAM
    h = P.OVF_STEM / 2
    clip_lo = make_clip(Z_FOAM0 - P.OVF_CLIP_T)
    zt = Z_HALL + HALL_TOP
    parts = {
        "overflow_blank": make_blank(), "overflow_guide": make_guide(), "overflow_cap": make_cap(),
        "overflow_stem": make_stem(), "overflow_clip": clip_lo,
        "overflow_clips": clip_lo.fuse(make_clip(Z_FOAM1)),
        "ref_overflow_foam": box(-fx / 2, fx / 2, -fy / 2, fy / 2, Z_FOAM0, Z_FOAM1).cut(
            box(-h, h, -h, h, Z_FOAM0 - 1, Z_FOAM1 + 1)),
        "ref_overflow_magnet": cyl_dir(P.OVF_MAGNET_D / 2, P.OVF_MAGNET_T,
                                       (HEAD_X[1] - P.OVF_MAGNET_T - 0.2, 0, Z_MAGNET), (1, 0, 0)),
        "ref_overflow_hall": box(HALL_X, HALL_X + HALL_SIZE[0], -HALL_SIZE[1] / 2, HALL_SIZE[1] / 2,
                                 zt - HALL_SIZE[2], zt),
        "ref_overflow_screws": screw((0, -P.OVF_SCREW_Y, Z_REST + P.OVF_FLANGE_T), (0, 0, -1), 3, 10).fuse(
            screw((0, P.OVF_SCREW_Y, Z_REST + P.OVF_FLANGE_T), (0, 0, -1), 3, 10)),
    }
    return {n: _at(s) for n, s in parts.items()}


def print_pose(name, s):
    """STL/STEP orientation: every part lies as it prints, no supports."""
    s = s.copy()
    if name in ("overflow_guide", "overflow_cap"):
        s.rotate(V(0, 0, 0), V(1, 0, 0), 180)      # flange / roof on the bed
    elif name == "overflow_stem":
        s.rotate(V(0, 0, 0), V(0, 1, 0), -90)      # on its flat back, magnet pocket up
    b = s.BoundBox
    s.translate(V(-b.Center.x, -b.Center.y, -b.ZMin))
    return s


# --------------------------------------------------------------------------
def weight_g(parts):
    petg = sum(parts[n].Volume for n in ("overflow_stem", "overflow_clips")) / 1000 * 1.27
    return (petg + parts["ref_overflow_magnet"].Volume / 1000 * 7.5
            + parts["ref_overflow_foam"].Volume / 1000 * P.OVF_FOAM_RHO)


def draft_mm(parts):
    """Water above the foam's bottom that makes it float (the clip's own lift ignored)."""
    f = parts["ref_overflow_foam"]
    return weight_g(parts) * 1000 / (f.Volume / f.BoundBox.ZLength)


def field_mt(up, play=0.0):
    """Magnet field at the Hall element along x, dipole model; up = magnet above element."""
    m = P.OVF_MAGNET_BR * math.pi / 4 * (P.OVF_MAGNET_D ** 2) * P.OVF_MAGNET_T * 1e-9 / (4e-7 * math.pi)
    dx = (HALL_X + HALL_DEPTH) - (HEAD_X[1] - 0.2 - P.OVF_MAGNET_T / 2) + play
    r2 = dx * dx + up * up
    return 1e-7 * m * (3 * dx * dx / r2 - 1) / (math.sqrt(r2) * 1e-3) ** 3 * 1e3


def rise_at(mt, play=0.0):
    up = P.OVF_REST_UP
    while field_mt(up, play) > mt:
        up += 0.01
    return up - P.OVF_REST_UP


def _play():
    return (P.OVF_STEM_HOLE - P.OVF_STEM) / 2


def rise_range():
    return rise_at(P.OVF_HALL_RELEASE_MT[0], _play()), rise_at(P.OVF_HALL_RELEASE_MT[1], -_play())


def checks(parts, body, lid, others):
    ok = True
    moving = parts["overflow_stem"].fuse(parts["overflow_clips"]).fuse(parts["ref_overflow_foam"])
    # room the foam sweeps: turned and pushed over by the play in the guide
    r = math.hypot(P.OVF_FOAM[0], P.OVF_FOAM[1]) / 2 + 1.0
    sweep = cyl(r, Z_FOAM0 - 3, Z_FOAM1 + STROKE, CX, CY)
    ok &= check_no_overlap("overflow foam sweep (any angle) vs body", sweep, body)
    for n, s in others:
        ok &= check_no_overlap(f"overflow foam sweep vs {n}", sweep, s)
    inlet = cyl(P.AC_INLET_D / 2, 0, 60, *P.AC_INLET_XY)
    ok &= check_no_overlap("overflow foam sweep vs the AC inlet's drip", sweep, inlet)
    for n in ("overflow_guide", "overflow_cap", "overflow_blank", "ref_overflow_screws"):
        ok &= check_no_overlap(f"{n} vs lid", parts[n], lid)
    ok &= check_no_overlap("overflow cap vs guide", parts["overflow_cap"], parts["overflow_guide"])
    ok &= check_no_overlap("overflow Hall switch vs cap", parts["ref_overflow_hall"], parts["overflow_cap"])
    ok &= check_no_overlap("overflow clips vs stem", parts["overflow_clips"], parts["overflow_stem"])
    for up in (0.0, STROKE / 2, STROKE):
        m = moving.copy()
        m.translate(V(0, 0, up))
        for n, s in (("guide", parts["overflow_guide"]), ("cap", parts["overflow_cap"]), ("lid", lid)):
            ok &= check_no_overlap(f"overflow float raised {up:.1f} vs {n}", m, s)
    rest = field_mt(P.OVF_REST_UP, _play())
    lo, hi = rise_range()
    good = rest > 1.2 * P.OVF_HALL_OPERATE_MT and hi < STROKE - 0.5 and lo > 0.5
    print(f"  [{'OK ' if good else 'FAIL'}] overflow magnet: {rest:.0f} mT at rest (needs {P.OVF_HALL_OPERATE_MT:.0f}), "
          f"releases after {lo:.1f}..{hi:.1f} mm of rise, stroke {STROKE:.1f} mm")
    ok &= good
    lift = P.OVF_FOAM[2] / draft_mm(parts)
    print(f"  [{'OK ' if lift > 1.8 else 'FAIL'}] overflow float: {weight_g(parts):.1f} g, floats at "
          f"{draft_mm(parts):.1f} mm draft, lift reserve x{lift:.1f}")
    return ok and lift > 1.8


def report_levels(parts, z_h, volume_above):
    z0 = Z_FOAM0 + draft_mm(parts)
    lo, hi = rise_range()
    print(f"  overflow float: lifts at H {z0 - z_h:+.1f} mm, trips at H {z0 + lo - z_h:+.1f}..{z0 + hi - z_h:+.1f} mm")
    for z in (z0 + lo, z0 + hi):
        v = volume_above(z)
        print(f"    trip at z {z:.1f}: {v:.0f} mL left to the lid = {v / 1500 * 60:.1f} min at 1.5 L/h")
