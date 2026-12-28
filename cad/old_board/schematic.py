#!/usr/bin/env python3
"""Schematic of the OLD board (layout.py), every wire with its net name and every pin
with its hole. check() proves that it matches the old layout's netlist.

Run:  python3 cad/old_board/schematic.py  ->  docs/electronics/old_board/schematic.png + .pdf
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import layout as SB  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(os.path.dirname(HERE)), "docs", "electronics", "old_board")
EPS = 1e-6

PINS = {}        # "U1.IO0" -> ((x, y), net)
LABELS = []      # ((x, y), net)
WIRES = []       # ((x0, y0), (x1, y1), net)
DRAW = []        # deferred drawing calls: (fn, args)
from names import COL, NET, hole  # noqa: E402

DISPLAY = NET
HOLES = {n: hole(h) for n, h in SB.pin_holes().items()}


def later(fn):
    def wrap(*a, **k):
        DRAW.append((fn, a, k))
    return wrap


# --------------------------------------------------------------------------
# primitives that also record connectivity
# --------------------------------------------------------------------------
def pin(name, xy, net):
    assert name not in PINS, name
    PINS[name] = (xy, net)


def wire(net, *pts):
    for a, b in zip(pts, pts[1:]):
        assert a[0] == b[0] or a[1] == b[1], ("wire not orthogonal", a, b)
        WIRES.append((a, b, net))


def label(net, xy, side="right"):
    LABELS.append((xy, net))
    _label(net, xy, side)


def power(net, xy):
    LABELS.append((xy, net))
    _power(net, xy)


def gnd(xy):
    LABELS.append((xy, "GND"))
    _gnd(xy)


# --------------------------------------------------------------------------
# symbols (drawn later, once the axes exist)
# --------------------------------------------------------------------------
AX = None
LW = 1.1
FS = 7.5


def line(pts, lw=LW, **k):
    xs, ys = zip(*pts)
    AX.plot(xs, ys, color=k.pop("color", "k"), lw=lw, solid_capstyle="round", **k)


def text(x, y, s, **k):
    k.setdefault("fontsize", FS)
    k.setdefault("ha", "center")
    k.setdefault("va", "center")
    AX.text(x, y, s, **k)


def holetext(x, y, s, **k):
    text(x, y, s, fontsize=5.6, color="#8a4a00", weight="bold", zorder=6, **k)


NAMED = []


def name_net(net, x, y, **k):
    """The net's name written on a wire that has no label or power symbol."""
    assert any(n == net and on_seg((x, y), a, b) for a, b, n in WIRES), (net, x, y)
    NAMED.append(net)
    _name_net(net, x, y, **k)


@later
def _name_net(net, x, y, dy=1.9, **k):
    text(x, y + dy, DISPLAY[net], fontsize=6.6, color=COL[net], weight="bold", zorder=4, **k)


@later
def _label(net, xy, side):
    from matplotlib.patches import Polygon
    x, y = xy
    s = DISPLAY.get(net, net)
    w = 2.2 + 1.6 * len(s)
    d = 1 if side == "right" else -1
    pts = [(x, y), (x + d * 2, y + 2), (x + d * (w + 2), y + 2), (x + d * (w + 2), y - 2), (x + d * 2, y - 2)]
    AX.add_patch(Polygon(pts, closed=True, fc="white", ec=COL[net], lw=0.9, zorder=3))
    text(x + d * (2 + w / 2 + 0.3), y, s, fontsize=6.8, color=COL[net], weight="bold", zorder=4)


@later
def _power(net, xy):
    x, y = xy
    line([(x, y), (x, y + 4)])
    line([(x - 3, y + 4), (x + 3, y + 4)], lw=1.6)
    text(x, y + 6.6, DISPLAY[net], fontsize=7.2, weight="bold", color=COL[net])


@later
def _gnd(xy):
    x, y = xy
    line([(x, y), (x, y - 2.5)])
    for k, w in enumerate((3.2, 2.1, 1.0)):
        line([(x - w, y - 2.5 - k * 1.1), (x + w, y - 2.5 - k * 1.1)], lw=1.2)


@later
def _wire(a, b):
    line([a, b], lw=0.95, color="#1a1a1a")


@later
def _dot(xy):
    from matplotlib.patches import Circle
    AX.add_patch(Circle(xy, 0.75, fc="k", ec="k", zorder=5))


@later
def _nc(xy):
    x, y = xy
    line([(x - 1.3, y - 1.3), (x + 1.3, y + 1.3)], color="#b00000", lw=1.2)
    line([(x - 1.3, y + 1.3), (x + 1.3, y - 1.3)], color="#b00000", lw=1.2)


def two(ref, kind, p1, p2, value="", note="", tside=1):
    """Two-terminal part from pin p1 to pin p2: (pin name, (x, y), net) each.
    Diodes point from p1 (anode) to p2 (cathode); ecap + is p1."""
    pin(f"{ref}.{p1[0]}", p1[1], p1[2])
    pin(f"{ref}.{p2[0]}", p2[1], p2[2])
    _two(ref, kind, p1[1], p2[1], value, note, tside, p1[0], p2[0])


@later
def _two(ref, kind, a, b, value, note, tside, pa, pb):
    from matplotlib.patches import Rectangle, Circle, Polygon, Arc
    (x0, y0), (x1, y1) = a, b
    horiz = y0 == y1
    L = abs(x1 - x0) if horiz else abs(y1 - y0)
    d = 1 if (x1 > x0 if horiz else y1 > y0) else -1
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    bl = {"res": 9, "ptc": 9, "cap": 2.0, "ecap": 2.0, "diode": 4.5, "tvs": 4.5, "sw": 8, "jmp": 8}[kind]

    def P(u, v):           # u along the part (from a to b), v across, centred
        return (cx + d * u, cy + v) if horiz else (cx + v, cy + d * u)

    line([a, P(-bl / 2, 0)])
    line([P(bl / 2, 0), b])
    if kind in ("res", "ptc"):
        w, h = (bl, 3.4)
        if horiz:
            AX.add_patch(Rectangle((cx - w / 2, cy - h / 2), w, h, fc="white", ec="k", lw=LW, zorder=2))
        else:
            AX.add_patch(Rectangle((cx - h / 2, cy - w / 2), h, w, fc="white", ec="k", lw=LW, zorder=2))
        if kind == "ptc":
            line([P(-5.5, -3.2), P(3.5, 3.2), P(5.5, 3.2)], lw=0.9)
    elif kind in ("cap", "ecap"):
        line([P(-1, -3.2), P(-1, 3.2)], lw=1.8)
        if kind == "cap":
            line([P(1, -3.2), P(1, 3.2)], lw=1.8)
        else:
            AX.add_patch(Polygon([P(1, -3.2), P(1, 3.2), P(1.9, 3.2), P(1.9, -3.2)], closed=True, fc="k", ec="k"))
            text(*P(-2.6, 2.8), "+", fontsize=8, weight="bold")
    elif kind in ("diode", "tvs"):
        AX.add_patch(Polygon([P(-2.25, -2.6), P(-2.25, 2.6), P(2.25, 0)], closed=True, fc="white", ec="k",
                             lw=LW, zorder=2))
        line([P(2.25, -2.6), P(2.25, 2.6)], lw=1.4)
        if kind == "tvs":
            line([P(2.25, 2.6), P(1.3, 3.3)], lw=1.2)
            line([P(2.25, -2.6), P(3.2, -3.3)], lw=1.2)
    elif kind == "sw":
        AX.add_patch(Circle(P(-4, 0), 0.7, fc="white", ec="k", lw=LW, zorder=3))
        AX.add_patch(Circle(P(4, 0), 0.7, fc="white", ec="k", lw=LW, zorder=3))
        line([P(-4, 1.2), P(4, 1.2)], lw=1.3)
        line([P(0, 1.2), P(0, 3.2)], lw=1.3)
        line([P(-1.2, 3.2), P(1.2, 3.2)], lw=1.3)
    elif kind == "jmp":
        AX.add_patch(Circle(P(-2.5, 0), 0.8, fc="white", ec="k", lw=LW, zorder=3))
        AX.add_patch(Circle(P(2.5, 0), 0.8, fc="white", ec="k", lw=LW, zorder=3))
        AX.add_patch(Rectangle((cx - 4.2, cy + 1.3), 8.4, 1.6, fc="#333", ec="k", zorder=3) if horiz else
                     Rectangle((cx + 1.3, cy - 4.2), 1.6, 8.4, fc="#333", ec="k", zorder=3))
    for n, (x, y) in ((pa, a), (pb, b)):
        h = HOLES[f"{ref}.{n}"]
        if horiz:
            holetext(x + (1 if x < cx else -1) * 2.6, y + (1.9 if kind == "sw" else -2.2), h)
        else:
            holetext(x + (1 if tside < 0 else -1) * 3.9, y + (1 if y < cy else -1) * 1.6, h)
    # texts
    if horiz:
        text(cx, cy + tside * 5.2, ref, weight="bold")
        if value:
            text(cx, cy + tside * 8.6, value, fontsize=6.6)
        if note:
            text(cx, cy + tside * 11.6, note, fontsize=6.0, color="#555", style="italic")
    else:
        ha = "left" if tside > 0 else "right"
        tx = cx + tside * 4.2
        text(tx, cy + 1.8, ref, weight="bold", ha=ha)
        if value:
            text(tx, cy - 1.6, value, fontsize=6.6, ha=ha)
        if note:
            text(tx, cy - 4.6, note, fontsize=6.0, ha=ha, color="#555", style="italic")


def module(ref, title, x0, y0, x1, y1, left=(), right=(), stub=8, sub=""):
    """Box with pins: left/right = [(pin name, y, net or None for NC)]."""
    for side, pins_ in (("L", left), ("R", right)):
        for name, y, net in pins_:
            x = x0 - stub if side == "L" else x1 + stub
            pin(f"{ref}.{name}", (x, y), net or "NC")
    _module(ref, title, x0, y0, x1, y1, left, right, stub, sub)


@later
def _module(ref, title, x0, y0, x1, y1, left, right, stub, sub):
    from matplotlib.patches import Rectangle
    AX.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fc="#fbf7e6", ec="k", lw=1.4, zorder=1))
    text((x0 + x1) / 2, y1 + 4.0, ref, fontsize=9, weight="bold")
    text((x0 + x1) / 2, (y0 + y1) / 2, title, fontsize=7.2, color="#555", rotation=90)
    if sub:
        text((x0 + x1) / 2, y0 - 4, sub, fontsize=6.2, color="#555", style="italic")
    for side, pins_ in (("L", left), ("R", right)):
        for name, y, net in pins_:
            xa = x0 - stub if side == "L" else x1
            line([(xa, y), (xa + stub, y)])
            text(x0 + 1.4 if side == "L" else x1 - 1.4, y, name, fontsize=6.6,
                 ha="left" if side == "L" else "right")
            holetext(xa + stub / 2, y + 1.7, HOLES[f"{ref}.{name}"])
            if net is None:
                _nc((x0 - stub, y) if side == "L" else (x1 + stub, y))


def terminal(ref, title, x0, y0, x1, y1, pins_, side="R", poles=None):
    """Screw terminal: pins_ = [(pin name, y, net)], on the right (R) or left (L) edge."""
    for name, y, net in pins_:
        pin(f"{ref}.{name}", (x1 if side == "R" else x0, y), net)
    _terminal(ref, title, x0, y0, x1, y1, pins_, side, poles or {})


@later
def _terminal(ref, title, x0, y0, x1, y1, pins_, side, poles):
    from matplotlib.patches import Rectangle, Circle
    AX.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fc="#e4f1e0", ec="k", lw=1.3, zorder=1))
    text((x0 + x1) / 2, y1 + 4.0, ref, fontsize=9, weight="bold")
    text((x0 + x1) / 2, y0 - 4.0, title, fontsize=6.6, color="#555")
    for name, y, net in pins_:
        xe = x1 if side == "R" else x0
        xc = xe - 3.2 if side == "R" else xe + 3.2
        AX.add_patch(Circle((xc, y), 1.6, fc="white", ec="k", lw=1.0, zorder=2))
        line([(xc - 1.1, y - 1.1), (xc + 1.1, y + 1.1)], lw=0.8)
        holetext(xc + (-3.0 if side == "R" else 3.0), y - 3.0, HOLES[f"{ref}.{name}"],
                 ha="right" if side == "R" else "left")
        s = name + (f"  ({poles[name]})" if name in poles else "")
        text(xc - 2.6 if side == "R" else xc + 2.6, y, s, fontsize=6.4,
             ha="right" if side == "R" else "left")


@later
def _text(x, y, s, **k):
    text(x, y, s, **k)


def note(x, y, s, **k):
    _text(x, y, s, **k)


# --------------------------------------------------------------------------
# the circuit
# --------------------------------------------------------------------------
def build():
    # ---- power input ------------------------------------------------------
    note(80, 252, "POWER INPUT AND PROTECTION", fontsize=8.5, weight="bold", color="#444")
    terminal("J1", "PSU 19 V", 6, 198, 22, 242, [("+", 235, "J1+"), ("-", 205, "GND")], poles={"+": 1, "-": 2})
    wire("J1+", (22, 235), (32, 235))
    two("F1", "ptc", ("1", (32, 235), "J1+"), ("2", (52, 235), "VPROT"), "PTC 1.1 A", "MF-R110")
    wire("VPROT", (52, 235), (75, 235))
    wire("VPROT", (65, 235), (65, 228))
    two("D2", "tvs", ("A", (65, 212), "GND"), ("K", (65, 228), "VPROT"), "P6KE24A", "TVS", tside=-1)
    wire("GND", (65, 212), (65, 208))
    gnd((65, 208))
    two("D1", "diode", ("A", (75, 235), "VPROT"), ("K", (95, 235), "VM"), "1N5819", "reverse polarity")
    wire("VM", (95, 235), (150, 235))
    wire("VM", (125, 235), (125, 228))
    two("C1", "ecap", ("+", (125, 228), "VM"), ("-", (125, 212), "GND"), "100 µF 35 V", "low ESR")
    wire("GND", (125, 212), (125, 208))
    gnd((125, 208))
    power("VM", (150, 235))
    note(150, 228, "≈ 18.7 V", fontsize=6.6, color="#a01010")
    wire("GND", (22, 205), (35, 205))
    gnd((35, 205))

    # ---- 5 V ---------------------------------------------------------------
    note(250, 252, "5 V SUPPLY", fontsize=8.5, weight="bold", color="#444")
    power("VM", (180, 235))
    wire("VM", (180, 235), (194, 235))
    module("U2", "buck", 202, 204, 238, 242,
           left=[("IN+", 235, "VM"), ("IN-", 212, "GND")],
           right=[("OUT+", 235, "+5V"), ("OUT-", 212, "GND")], sub="set to 5.0 V before fitting U1")
    wire("GND", (194, 212), (188, 212))
    gnd((188, 212))
    wire("GND", (246, 212), (252, 212))
    gnd((252, 212))
    wire("+5V", (246, 235), (280, 235))
    power("+5V", (262, 235))
    two("JP1", "jmp", ("+5V", (280, 235), "+5V"), ("ESP", (300, 235), "5V_ESP"), "jumper",
        "pull it when USB is plugged in", tside=-1)
    wire("5V_ESP", (300, 235), (310, 235))
    label("5V_ESP", (310, 235))

    # ---- ESP32-C3 ------------------------------------------------------------
    note(175, 186, "CONTROLLER", fontsize=8.5, weight="bold", color="#444")
    module("U1", "ESP32-C3 SuperMini", 150, 73, 200, 157,
           left=[("IO0", 150, "LVL_L"), ("IO1", 140, "LVL_H"), ("IO2", 130, None), ("IO3", 120, None),
                 ("IO4", 110, "BTN"), ("3V3", 100, "3V3"), ("GND", 90, "GND"), ("5V", 80, "5V_ESP")],
           right=[("IO21", 150, "EN"), ("IO20", 140, None), ("IO10", 130, "PDN"), ("IO9", 120, None),
                  ("IO8", 110, None), ("IO7", 100, "STEP"), ("IO6", 90, None), ("IO5", 80, "TX")],
           sub="pins in board order, USB-C at the bottom")
    wire("LVL_L", (142, 150), (130, 150))
    label("LVL_L", (130, 150), "left")
    wire("LVL_H", (142, 140), (130, 140))
    label("LVL_H", (130, 140), "left")
    wire("BTN", (142, 110), (134, 110))
    two("SW1", "sw", ("1", (134, 110), "BTN"), ("2", (114, 110), "GND"), "optional", "panel button on 2 wires")
    wire("GND", (114, 110), (108, 110))
    gnd((108, 110))
    wire("3V3", (142, 100), (130, 100))
    power("3V3", (130, 100))
    wire("GND", (142, 90), (133, 90))
    gnd((133, 90))
    wire("5V_ESP", (142, 80), (130, 80))
    label("5V_ESP", (130, 80), "left")

    # ---- ESP32 <-> TMC2209 ---------------------------------------------------
    wire("EN", (208, 150), (282, 150))
    wire("EN", (235, 150), (235, 154))
    two("R2", "res", ("2", (235, 154), "EN"), ("1", (235, 172), "3V3"), "10 k", "EN pull-up", tside=1)
    power("3V3", (235, 172))
    wire("PDN", (208, 130), (255, 130), (255, 120), (282, 120))
    label("PDN", (262, 120))
    wire("STEP", (208, 100), (245, 100), (245, 90), (282, 90))
    wire("TX", (208, 80), (214, 80))
    two("R1", "res", ("1", (214, 80), "TX"), ("2", (234, 80), "PDN"), "1 k", tside=-1)
    wire("PDN", (234, 80), (240, 80))
    label("PDN", (240, 80))

    # ---- TMC2209 + motor -------------------------------------------------------
    note(330, 186, "MOTOR DRIVER", fontsize=8.5, weight="bold", color="#444")
    module("U3", "TMC2209 StepStick", 290, 73, 340, 157,
           left=[("EN", 150, "EN"), ("MS1", 140, None), ("MS2", 130, None), ("PDN", 120, "PDN"),
                 ("UART", 110, None), ("CLK", 100, None), ("STEP", 90, "STEP"), ("DIR", 80, "GND")],
           right=[("VM", 150, "VM"), ("GND2", 140, "GND"), ("2B", 130, "M2B"), ("2A", 120, "M2A"),
                  ("1A", 110, "M1A"), ("1B", 100, "M1B"), ("VDD", 90, "3V3"), ("GND", 80, "GND")],
           sub="pins in board order, EN/VM at the top")
    wire("GND", (282, 80), (272, 80))
    gnd((272, 80))
    wire("VM", (348, 150), (358, 150))
    power("VM", (358, 150))
    wire("GND", (348, 140), (355, 140))
    label("GND", (355, 140))
    for net, y in (("M2B", 130), ("M2A", 120), ("M1A", 110), ("M1B", 100)):
        wire(net, (348, y), (378, y))
    wire("3V3", (348, 90), (355, 90))
    label("3V3", (355, 90))
    wire("GND", (348, 80), (358, 80))
    gnd((358, 80))
    terminal("J2", "motor", 378, 94, 398, 136,
             [("2B", 130, "M2B"), ("2A", 120, "M2A"), ("1A", 110, "M1A"), ("1B", 100, "M1B")],
             side="L", poles={"2A": 1, "1B": 2, "1A": 3, "2B": 4})
    note(388, 84, "(n) = pole from the bottom", fontsize=6.0, color="#555")
    note(388, 80, "coil A: 1A–1B, coil B: 2A–2B", fontsize=6.0, color="#555")

    # ---- level sensors -------------------------------------------------------
    note(55, 88, "LEVEL SENSORS", fontsize=8.5, weight="bold", color="#444")
    terminal("J3", "sensors", 6, 6, 22, 77,
             [("H", 70, "OUT_H"), ("L", 45, "OUT_L"), ("GND", 25, "GND"), ("5V", 12, "+5V")],
             poles={"L": 1, "H": 2, "GND": 3, "5V": 4})
    for ch, y in (("H", 70), ("L", 45)):
        out, lvl = f"OUT_{ch}", f"LVL_{ch}"
        wire(out, (22, y), (48, y))
        wire(out, (38, y), (38, y - 4))
        two(f"C{ch}", "cap", ("1", (38, y - 4), out), ("2", (38, y - 16), "GND"), "100 nF", tside=-1)
        wire("GND", (38, y - 16), (38, y - 18))
        gnd((38, y - 18))
        two(f"RS{ch}", "res", ("1", (48, y), out), ("2", (68, y), lvl), "10 k")
        wire(lvl, (68, y), (92, y))
        wire(lvl, (78, y), (78, y - 4))
        two(f"RB{ch}", "res", ("1", (78, y - 4), lvl), ("2", (78, y - 16), "GND"), "20 k", tside=1)
        wire("GND", (78, y - 16), (78, y - 18))
        gnd((78, y - 18))
        label(lvl, (92, y))
    wire("GND", (22, 25), (30, 25))
    gnd((30, 25))
    wire("+5V", (22, 12), (32, 12))
    label("+5V", (32, 12))
    note(60, 2.5, "sensor output: high = dry, low = wet (no pull-up)", fontsize=6.4, color="#555",
         style="italic")

    # ---- names of the wires that have no label --------------------------------
    for net, x, y in (("J1+", 27, 235), ("VPROT", 65, 235), ("EN", 260, 150), ("STEP", 262, 90),
                      ("BTN", 139, 110), ("M2B", 363, 130), ("M2A", 363, 120), ("M1A", 363, 110), ("M1B", 363, 100),
                      ("OUT_H", 31, 70), ("OUT_L", 31, 45), ("TX", 211, 80)):
        name_net(net, x, y, **({"dy": 4.2} if net == "TX" else {}))
    assert {n for _, n in LABELS} | set(NAMED) == set(SB.NETS)

    # ---- notes ---------------------------------------------------------------
    notes = [
        "NOTES",
        "• Net names and colours are the same as on the board drawings. Brown = hole. Red X = not connected.",
        "• MS1, MS2 open: 8 microsteps (256 interpolated). CLK and UART pins open.",
        "• DIR tied to GND: one rotation direction (swap one coil's wires to reverse).",
        "• R1 + IO10: one-wire UART to the TMC2209 (firmware phase 2).",
        "• GND2 is joined to GND inside the TMC2209 module; IN− and OUT− inside the buck.",
        "• JP1 on: the buck powers the ESP32. JP1 off: the ESP32 runs from USB only",
        "   (never run with JP1 off and USB unplugged: the TMC's 3V3 logic would be off).",
        "• Unused GPIOs: 2, 8, 9 are strapping pins (8 = on-board LED); 3, 6, 20 are spare.",
        "• Holes have a dash (D-1), parts do not (D1). Same-name labels are connected.",
    ]
    for k, s in enumerate(notes):
        note(212, 56 - k * 5.4, s, ha="left", fontsize=7.6 if k == 0 else 6.9,
             weight="bold" if k == 0 else "normal")


# --------------------------------------------------------------------------
# check against the board
# --------------------------------------------------------------------------
def on_seg(p, a, b):
    (x, y), (x0, y0), (x1, y1) = p, a, b
    if abs(x0 - x1) < EPS:
        return abs(x - x0) < EPS and min(y0, y1) - EPS <= y <= max(y0, y1) + EPS
    return abs(y - y0) < EPS and min(x0, x1) - EPS <= x <= max(x0, x1) + EPS


def check(verbose=True):
    errs = []
    elems = [("pin", n, xy, net) for n, (xy, net) in PINS.items()]
    elems += [("label", f"label{k}", xy, net) for k, (xy, net) in enumerate(LABELS)]
    segs = [("wire", f"wire{k}", (a, b), net) for k, (a, b, net) in enumerate(WIRES)]
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        parent[find(a)] = find(b)

    pts = [(e[1], e[2], e[3]) for e in elems]
    # wire ends and pins/labels
    for _, sid, (a, b), net in segs:
        find(sid)
        for p in (a, b):
            touched = False
            for eid, xy, enet in pts:
                if abs(xy[0] - p[0]) < EPS and abs(xy[1] - p[1]) < EPS:
                    if enet != net:
                        errs.append(f"wire of {net} ends on {eid} ({enet})")
                    else:
                        union(sid, eid)
                        touched = True
            for _, sid2, (a2, b2), net2 in segs:
                if sid2 != sid and on_seg(p, a2, b2):
                    if net2 != net:
                        errs.append(f"wire of {net} ends on a wire of {net2} at {p}")
                    else:
                        union(sid, sid2)
                        touched = True
            if not touched:
                errs.append(f"wire of {net} has a loose end at {p}")
    # pins and labels sitting on wires of another net, or on each other
    for eid, xy, enet in pts:
        find(eid)
        for _, sid, (a, b), net in segs:
            if on_seg(xy, a, b):
                if net != enet:
                    errs.append(f"{eid} ({enet}) touches a wire of {net}")
                else:
                    union(eid, sid)
    for i, (e1, p1, n1) in enumerate(pts):
        for e2, p2, n2 in pts[i + 1:]:
            if abs(p1[0] - p2[0]) < EPS and abs(p1[1] - p2[1]) < EPS:
                if n1 != n2:
                    errs.append(f"{e1} ({n1}) and {e2} ({n2}) overlap")
                else:
                    union(e1, e2)
    # labels/power symbols of one name are one net
    first = {}
    for k, (xy, net) in enumerate(LABELS):
        if net in first:
            union(f"label{k}", first[net])
        first.setdefault(net, f"label{k}")
    # each net drawn as one piece, NC pins touch nothing
    for n, (xy, net) in PINS.items():
        if net == "NC":
            if any(on_seg(xy, a, b) for a, b, _ in WIRES):
                errs.append(f"NC pin {n} is wired")
    groups = {}
    for n, (xy, net) in PINS.items():
        if net != "NC":
            groups.setdefault(net, set()).add(find(n))
    for net, roots in groups.items():
        if len(roots) > 1:
            errs.append(f"net {net} is drawn in {len(roots)} separate pieces")
    for n, (xy, net) in PINS.items():
        if net != "NC" and len([1 for m, (_, nn) in PINS.items() if nn == net]) < 2 \
                and not any(nn == net for _, nn in LABELS):
            errs.append(f"pin {n} is alone on net {net}")
    # same netlist as the board
    drawn = {}
    for n, (xy, net) in PINS.items():
        drawn.setdefault(net, set()).add(n)
    board = {net: set(m) for net, m in SB.NETS.items()}
    board["NC"] = set(SB.NC)
    for net in sorted(set(drawn) | set(board)):
        d, b = drawn.get(net, set()), board.get(net, set())
        if d != b:
            errs.append(f"net {net}: only on the schematic {sorted(d - b)}, only on the board {sorted(b - d)}")
    board_pins = set(SB.pin_holes())
    if set(PINS) != board_pins:
        errs.append(f"parts differ: schematic only {sorted(set(PINS) - board_pins)}, "
                    f"board only {sorted(board_pins - set(PINS))}")
    if verbose:
        for e in errs:
            print("  ERROR:", e)
        print(f"  schematic: {len(PINS)} pins, {len(WIRES)} wire segments;",
              "matches the board netlist" if not errs else f"check FAILED ({len(errs)})")
    return not errs


def junctions():
    """Dots where a wire end meets the middle of another wire, or 3+ wire ends meet."""
    out = []
    ends = {}
    for a, b, net in WIRES:
        for p in (a, b):
            ends[p] = ends.get(p, 0) + 1
    for p, n in ends.items():
        mid = any(on_seg(p, a, b) and p != a and p != b for a, b, _ in WIRES)
        on_pin = any(xy == p for xy, _ in PINS.values())
        if mid or (n >= 3 and not on_pin):
            out.append(p)
    return out


def draw():
    global AX
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, AX = plt.subplots(figsize=(16.54, 11.69), dpi=150)
    for a, b, _ in WIRES:
        _wire(a, b)
    for p in junctions():
        _dot(p)
    for fn, a, k in DRAW:
        fn(*a, **k)
    AX.set_xlim(-2, 408)
    AX.set_ylim(-4, 266)
    AX.set_aspect("equal")
    AX.axis("off")
    AX.text(204, 263, "Peristaltic condensate pump — OLD board schematic", ha="center", va="center",
            fontsize=13, weight="bold")
    AX.text(204, 257.5, "For the board soldered to the layout before 2026-12-28. "
            "Checked against its netlist: same parts, same nets, same holes", ha="center", va="center", fontsize=7.5, color="#555")
    fig.tight_layout()
    os.makedirs(OUT, exist_ok=True)
    for ext in ("png", "pdf"):
        p = os.path.join(OUT, f"schematic.{ext}")
        fig.savefig(p)
        print(f"  schematic -> {os.path.relpath(p, os.path.dirname(os.path.dirname(HERE)))}")
    plt.close(fig)


if __name__ == "__main__":
    build()
    ok = check()
    if ok and "--no-draw" not in sys.argv:
        draw()
    sys.exit(0 if ok else 1)
