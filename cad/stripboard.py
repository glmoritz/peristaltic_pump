#!/usr/bin/env python3
"""Board layout of the pump electronics: data and design-rule check.

The drawings and the step-by-step soldering guide are made from this data by
cad/solder_guide.py. After any change run:  python3 cad/stripboard.py

RULES (the user's, 2026-12-28), all enforced by check():
  1. Nothing on the copper side but solder joints: no wires, no bridges, no cuts.
     Every connection is a strip, a rail, or a jumper on the component side.
  2. One lead per hole.
  3. Jumpers are straight, never cross each other, never pass over a used hole.
  4. What ends up under a part is soldered in an earlier step than that part.

Board: a 10 x 10 cm breadboard-style prototype board (docs/electronics/board.jpeg),
cut down to 28 hole columns x 22 rows. Copper, left to right:

    A-E strip | F G rails | H-L strip | gap | M N rails | 6.6 mm | O P rails | gap |
    Q-U strip | V W rails | X-AB strip

A strip joins its 5 holes in one row. A rail joins one column over the full height;
the two rails of a pair are separate. A "gap" is one skipped hole. The two halves are
6.6 mm apart (measured), off the 2.54 mm grid: no part may span them, only wires.

Holes are named as the builder sees them: column A..AB from the left, row 1..22 from
the bottom, seen from the COMPONENT side as installed (USB-C down). X(c) is a column's
position in 2.54 mm units, gaps included. Bodies are (x0, row0, x1, row1) in those units.
"""
import os
import re
import sys

PITCH = 2.54
MID_GAP = 6.6                   # measured, hole to hole between the two halves
STRIP_GROUPS = [(0, 4), (7, 11), (16, 20), (23, 27)]
BUS_PAIRS = [(5, 6), (12, 13), (14, 15), (21, 22)]
BUS = {c for p in BUS_PAIRS for c in p}
COLS, ROWS = 28, 22


def col_name(c):
    return chr(ord("A") + c) if c < 26 else "A" + chr(ord("A") + c - 26)


COL = {col_name(c): c for c in range(COLS)}


def H(s):
    """'AB10' -> (27, 10)."""
    m = re.fullmatch(r"([A-Z]+)(\d+)", s)
    return COL[m[1]], int(m[2])


def name(h):
    return f"{col_name(h[0])}{h[1]}"


def X(c):
    """Column position in 2.54 mm units, column A at 0 (gaps included)."""
    if isinstance(c, str):
        c = COL[c]
    if c <= 11:
        return c
    if c <= 13:
        return c + 1                               # skipped hole before the inner pair
    return 14 + MID_GAP / PITCH + (c - 14) + (1 if c >= 16 else 0)


MARGIN_X = 1.0                  # cut in the middle of each outer gap: 2.54 mm to the holes
MARGIN_Y = PITCH / 2            # cut halfway to the next row
BOARD_W = round((X(COLS - 1) + 2 * MARGIN_X) * PITCH, 2)
BOARD_H = round((ROWS - 1) * PITCH + 2 * MARGIN_Y, 2)
# M2 mounting holes, drilled after cutting, (u, v) in board mm from the bottom left.
# Each sits between two rows; a metal screw may touch both strips there, so at most
# one of them may carry a net (checked).
MOUNT_HOLES = [(2.5, 2.5), (73.5, 2.5), (2.5, BOARD_H - 2.5), (BOARD_W - 2.5, BOARD_H - 2.5)]
SCREW_HEAD_R = 1.9 / PITCH


def u_of(x):
    return (x + MARGIN_X) * PITCH


def v_of(r):
    return (r - 1) * PITCH + MARGIN_Y


# --------------------------------------------------------------------------
# Parts. pins: {name: hole}. h: height above the board in mm.
# "socket": on female headers, `under` mm free below it (8.5 mm socket + 2.5 mm pin
# spacer). "stand": stands on end, the body over the first hole of `stand`.
# --------------------------------------------------------------------------
ESP_L = ["5V", "GND", "3V3", "IO4", "IO3", "IO2", "IO1", "IO0"]        # left column, bottom -> top
ESP_R = ["IO5", "IO6", "IO7", "IO8", "IO9", "IO10", "IO20", "IO21"]    # right column (USB-C down)
TMC_LOG = ["DIR", "STEP", "CLK", "UART", "PDN", "MS2", "MS1", "EN"]    # left column, bottom -> top
TMC_PWR = ["GND", "VDD", "1B", "1A", "2A", "2B", "GND2", "VM"]         # right column, bottom -> top
SOCKET_FREE = 10.0
BUCK_FREE = 2.0                 # under the buck, on the plastic of its pin headers


def column(c, r0, names):
    return {n: (COL[c], r0 + k) for k, n in enumerate(names)}


def two(a, b, na="1", nb="2"):
    return {na: H(a), nb: H(b)}


def around(hole, d_mm):
    c, r = H(hole)
    d = d_mm / 2 / PITCH
    return (X(c) - d, r - d, X(c) + d, r + d)


def lying(a, b, length, dia):
    """Body box of an axial part lying between two holes in (nearly) one column."""
    (c0, r0), (c1, r1) = H(a), H(b)
    x, r = (X(c0) + X(c1)) / 2, (r0 + r1) / 2
    return (x - dia / 2 / PITCH, r - length / 2 / PITCH, x + dia / 2 / PITCH, r + length / 2 / PITCH)


R_LEN, R_DIA = 6.3, 2.3         # 1/4 W resistor body

PARTS = {
    "U1": dict(desc="ESP32-C3 SuperMini, USB-C down, chip side up", kind="module", socket=True, under=SOCKET_FREE,
               pins={**column("D", 3, ESP_L), **column("J", 3, ESP_R)},
               body=(X("D") - 0.54, 1.8, X("J") + 0.54, 10.75), h=16.0),
    "U3": dict(desc="TMC2209 StepStick, EN/VM at the top", kind="module", socket=True, under=SOCKET_FREE,
               pins={**column("T", 3, TMC_LOG), **column("Y", 3, TMC_PWR)},
               body=(X("T") - 0.5, 2.5, X("Y") + 0.5, 10.5), h=20.0),
    # 21 x 16.7 mm. IN+ to OUT+ 7 steps, IN+ to IN- 5, OUT+ to OUT- 6. Turned 180 deg:
    # IN on the right, OUT on the left, + at the bottom.
    "U2": dict(desc="Buck module turned 180 deg: IN right, OUT left, + at the bottom", kind="module",
               under=BUCK_FREE, pins={"IN+": H("Y14"), "IN-": H("Y19"), "OUT+": H("R14"), "OUT-": H("R20")},
               body=(X("R") - 0.63, 13.71, X("Y") + 0.63, 20.29), h=9.0),
    "J1": dict(desc="PSU 19 V in, 2-pole 5.08 mm", kind="term", face="right",
               pins={"+": H("AB17"), "-": H("AB19")}, body=(X("AB") - 1.5, 16.0, X("AB") + 1.5, 20.0), h=10.0),
    "J2": dict(desc="Motor, 4-pin male header 2.54 mm", kind="hdr", face="right",
               pins={"1B": H("AB5"), "1A": H("AB6"), "2A": H("AB7"), "2B": H("AB8")},
               body=(X("AB") - 1.1, 4.05, X("AB") + 1.0, 8.95), h=17.0),        # with a 14 mm plug on
    "J3": dict(desc="Level sensors, 4-pole 5.08 mm", kind="term", face="left",
               pins={"L": H("A13"), "H": H("A15"), "GND": H("A17"), "5V": H("A19")},
               body=(X("A") - 1.5, 12.0, X("A") + 1.5, 20.0), h=10.0),
    "F1": dict(desc="PTC 1.1 A hold, radial 5.08, leaning a little outwards", kind="ptc", pins=two("AB15", "AB13"),
               body=(X("AB") - 0.44, 12.54, X("AB") + 0.74, 15.46), h=17.0),
    "D1": dict(desc="1N5819, standing on AA13, band (K) up and over to AA14", kind="diode", stand="AA13",
               pins=two("AA13", "AA14", "A", "K"), body=around("AA13", 2.7), h=9.0),
    "D2": dict(desc="P6KE24A TVS, standing on W12, band (K) up and over to X13", kind="diode", stand="W12",
               pins=two("W12", "X13", "A", "K"), body=around("W12", 3.6), h=11.0),
    "C1": dict(desc="100 uF 35 V low-ESR, 6.3 mm, 2.5 mm pitch", kind="ecap",
               pins=two("AB10", "AB11", "+", "-"),
               body=(X("AB") - 1.24, 9.26, X("AB") + 1.24, 11.74), h=12.0),
    "R1": dict(desc="1k, UART TX -> PDN_UART (under U1)", kind="res", pins=two("I3", "I8"),
               body=lying("I3", "I8", R_LEN, R_DIA), h=2.5),
    "R2": dict(desc="10k, EN pull-up to 3V3 (under U1)", kind="res", pins=two("G6", "H10"),
               body=lying("G6", "H10", R_LEN, R_DIA), h=2.5),
    "RBL": dict(desc="20k, sensor L to GND (under U1)", kind="res", pins=two("E10", "F6"),
                body=lying("E10", "F6", R_LEN, R_DIA), h=2.5),
    "RSL": dict(desc="10k, sensor L series", kind="res", pins=two("C13", "C10"),
                body=lying("C13", "C10", R_LEN, R_DIA), h=2.5),
    "RSH": dict(desc="10k, sensor H series", kind="res", pins=two("D15", "D11"),
                body=lying("D15", "D11", R_LEN, R_DIA), h=2.5),
    "RBH": dict(desc="20k, sensor H to GND, standing", kind="res", stand="E11", pins=two("E11", "F11"),
                body=around("E11", R_DIA), h=9.0),
    "CL": dict(desc="100 nF, sensor L filter to GND", kind="cap", pins=two("E13", "F13"),
               body=(X("E") - 0.5, 12.55, X("F") + 0.5, 13.45), h=6.0),
    "CH": dict(desc="100 nF, sensor H filter to GND", kind="cap", pins=two("E15", "F15"),
               body=(X("E") - 0.5, 14.55, X("F") + 0.5, 15.45), h=6.0),
    "JP1": dict(desc="2-pin header + jumper cap: +5V -> ESP 5V pin. Remove when USB is plugged in",
                kind="hdr", pins=two("C2", "C3", "+5V", "ESP"),
                body=(X("C") - 0.5, 1.5, X("C") + 0.45, 3.5), h=8.5),
    "SW1": dict(desc="optional push button, 2 wires (IO4 / GND)", kind="pads", pins=two("C6", "C4"),
                body=(X("C") - 0.3, 3.7, X("C") + 0.3, 6.3), h=0.0),
}

# Builder's component table: ref -> (value, type, how it is fitted, what it does).
COMPONENTS = {
    "U1": ("ESP32-C3 SuperMini", "module", "2 × 8-pin female headers, USB-C down", "controller"),
    "U2": ("buck module, set to 5.0 V", "module, 21 × 16.7 mm",
           "4 male header pins, turned 180°: IN on the right, + at the bottom", "19 V → 5 V"),
    "U3": ("TMC2209 StepStick + heatsink", "module", "2 × 8-pin female headers, EN/VM at the top",
           "stepper motor driver"),
    "J1": ("2-pole", "screw terminal 5.08 mm (KF301)", "wire entry to the right edge", "PSU 19 V in"),
    "J2": ("4-pin", "male header 2.54 mm", "upright; the motor cable's plug goes on it", "motor"),
    "J3": ("4-pole (or 2 × 2-pole)", "screw terminal 5.08 mm (KF301)", "wire entry to the left edge",
           "level sensors"),
    "F1": ("MF-R110 (1.1 A hold, ≥ 30 V)", "PTC resettable fuse, radial, 5.08 mm",
           "upright, leaning a little outwards", "overcurrent fuse"),
    "D1": ("1N5819", "Schottky diode 1 A 40 V, axial", "standing on AA13, band end over to AA14",
           "reverse-polarity protection"),
    "D2": ("P6KE24A", "TVS diode, axial", "standing on W12, band end over to X13",
           "surge clamp; trips F1 if the PSU is reversed"),
    "C1": ("100 µF 35 V", "electrolytic, low-ESR, Ø6.3 mm, 2.5 mm pitch", "upright, + (long lead) in AB10",
           "motor supply buffer at the TMC2209"),
    "R1": ("1 kΩ", "¼ W resistor", "flat, under the ESP32", "ESP32 TX → TMC PDN_UART"),
    "R2": ("10 kΩ", "¼ W resistor", "flat, under the ESP32", "holds TMC EN high (motor off) while the ESP32 boots"),
    "RSL": ("10 kΩ", "¼ W resistor", "flat", "sensor L series resistor (protects IO0)"),
    "RSH": ("10 kΩ", "¼ W resistor", "flat", "sensor H series resistor (protects IO1)"),
    "RBL": ("20 kΩ (22 kΩ is fine)", "¼ W resistor", "flat, under the ESP32",
            "sensor L to GND: divider, IO0 ≤ 3.3 V"),
    "RBH": ("20 kΩ (22 kΩ is fine)", "¼ W resistor", "standing on E11, over to F11",
            "sensor H to GND: divider, IO1 ≤ 3.3 V"),
    "CL": ("100 nF (code 104)", "ceramic capacitor, ≥ 16 V", "upright, leads bent to 2.54 mm",
           "sensor L noise filter"),
    "CH": ("100 nF (code 104)", "ceramic capacitor, ≥ 16 V", "upright, leads bent to 2.54 mm",
           "sensor H noise filter"),
    "JP1": ("—", "2-pin male header 2.54 mm + jumper cap", "upright, beside the USB port",
            "ESP32 5 V jumper: pull it when USB is plugged in"),
    "SW1": ("optional", "panel push button (normally open) on 2 wires", "wires soldered into the holes",
            "short press: silence the alarm; hold 5 s: Wi-Fi setup portal"),
}

# Jumpers, all on the component side: id -> (from, to, net, what it does).
LINKS = {
    # right half, short
    "W1": ("X3", "W2", "GND", "TMC GND (lower pin)"),
    "W2": ("U3", "W3", "GND", "TMC DIR to GND: fixed direction"),
    "W3": ("V4", "X4", "3V3", "3V3 rail to TMC VDD"),
    "W4": ("W9", "X9", "GND", "TMC GND (motor return)"),
    "W5": ("W11", "X11", "GND", "GND for C1"),
    "W6": ("W19", "X19", "GND", "PSU − to the GND rail (under the buck)"),
    "W7": ("U20", "W20", "GND", "buck OUT− to the GND rail (under the buck)"),
    "W8": ("Z10", "Z14", "VM", "19 V: diode to TMC VM"),
    "W9": ("Z15", "Z17", "J1+", "PSU + to the fuse"),
    # left half, short
    "W10": ("E4", "F4", "GND", "ESP32 GND"),
    "W11": ("E5", "G5", "3V3", "ESP32 3V3 to the 3V3 rail"),
    "W12": ("A9", "A11", "LVL_H", "sensor H to IO1"),
    "W13": ("E17", "F17", "GND", "sensor GND"),
    # long, across the board
    "W14": ("E2", "M2", "+5V", "5V rail to JP1"),
    "W15": ("L5", "Q4", "STEP", "ESP32 IO7 to TMC STEP"),
    "W16": ("L8", "Q7", "PDN", "ESP32 IO10 to TMC PDN_UART"),
    "W17": ("L10", "Q10", "EN", "ESP32 IO21 to TMC EN"),
    "W18": ("G11", "V11", "3V3", "3V3 rail, left to right"),
    "W19": ("M14", "Q14", "+5V", "buck OUT+ to the 5V rail"),
    "W20": ("E19", "M19", "+5V", "5V rail to the sensors"),
    "W21": ("F20", "Q20", "GND", "GND, right to left"),
}

RAILS = {"F": "GND", "G": "3V3", "M": "+5V", "V": "3V3", "W": "GND"}      # checked against NETS

NETS = {
    "GND":    ["U1.GND", "U3.DIR", "U3.GND", "U3.GND2", "U2.OUT-", "U2.IN-", "J1.-", "J3.GND",
               "D2.A", "C1.-", "RBL.2", "RBH.2", "CL.2", "CH.2", "SW1.2"],
    "VM":     ["D1.K", "U3.VM", "C1.+", "U2.IN+"],
    "J1+":    ["J1.+", "F1.1"],
    "VPROT":  ["F1.2", "D1.A", "D2.K"],
    "+5V":    ["U2.OUT+", "JP1.+5V", "J3.5V"],
    "5V_ESP": ["JP1.ESP", "U1.5V"],
    "3V3":    ["U1.3V3", "U3.VDD", "R2.1"],
    "STEP":   ["U1.IO7", "U3.STEP"],
    "EN":     ["U1.IO21", "U3.EN", "R2.2"],
    "TX":     ["U1.IO5", "R1.1"],
    "PDN":    ["U1.IO10", "U3.PDN", "R1.2"],
    "M1A":    ["U3.1A", "J2.1A"],
    "M1B":    ["U3.1B", "J2.1B"],
    "M2A":    ["U3.2A", "J2.2A"],
    "M2B":    ["U3.2B", "J2.2B"],
    "OUT_L":  ["J3.L", "RSL.1", "CL.1"],
    "OUT_H":  ["J3.H", "RSH.1", "CH.1"],
    "LVL_L":  ["U1.IO0", "RSL.2", "RBL.1"],
    "LVL_H":  ["U1.IO1", "RSH.2", "RBH.1"],
    "BTN":    ["U1.IO4", "SW1.1"],
}
# Module pins that must stay unconnected (each on a strip of its own).
NC = ["U1.IO2", "U1.IO3", "U1.IO6", "U1.IO8", "U1.IO9", "U1.IO20",
      "U3.CLK", "U3.UART", "U3.MS1", "U3.MS2"]

# Soldering order: (title, items). Flat things first, tall things last.
STEPS = [
    ("Short jumpers, right half", ["W1", "W2", "W3", "W4", "W5", "W6", "W7", "W8", "W9"]),
    ("Short jumpers, left half", ["W10", "W11", "W12", "W13"]),
    ("Long jumpers", ["W14", "W15", "W16", "W17", "W18", "W19", "W20", "W21"]),
    ("Flat resistors", ["R1", "R2", "RBL", "RSL", "RSH"]),
    ("Sockets for the two modules", ["U1", "U3"]),
    ("Small upright parts, left half", ["RBH", "CL", "CH", "JP1"]),
    ("Power parts, right half", ["D2", "D1", "C1", "F1"]),
    ("Connectors", ["J2", "J1", "J3"]),
    ("Buck module", ["U2"]),
]


# --------------------------------------------------------------------------
def pin_holes():
    return {f"{p}.{n}": h for p, d in PARTS.items() for n, h in d["pins"].items()}


def strip_of(c):
    return next((g for g in STRIP_GROUPS if g[0] <= c <= g[1]), None)


def piece(h):
    """All holes joined to h by the board's own copper."""
    c, r = h
    if c in BUS:
        return [(c, k) for k in range(1, ROWS + 1)]
    g = strip_of(c)
    return [(k, r) for k in range(g[0], g[1] + 1)]


def pid(h):
    return ("rail", h[0]) if h[0] in BUS else ("strip", strip_of(h[0])[0], h[1])


class Joined:
    """Copper pieces joined by a set of jumpers."""

    def __init__(self, links):
        self.p = {}
        for w in links:
            a, b = LINKS[w][:2]
            self.p[self.find(pid(H(a)))] = self.find(pid(H(b)))

    def find(self, x):
        while self.p.get(x, x) != x:
            x = self.p[x]
        return x

    def beep(self, a, b):
        return self.find(pid(a)) == self.find(pid(b))


def seg_dist(p, a, b):
    (px, py), (ax, ay), (bx, by) = p, a, b
    dx, dy = bx - ax, by - ay
    t = max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return ((px - ax - t * dx) ** 2 + (py - ay - t * dy) ** 2) ** 0.5


def pos(h):
    return X(h[0]), h[1]


def link_mm(w):
    (x0, y0), (x1, y1) = pos(H(LINKS[w][0])), pos(H(LINKS[w][1]))
    return ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5 * PITCH


def seg_cross(a, b, c, d):
    def s(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    if abs(s(a, b, c)) < 1e-9 and abs(s(a, b, d)) < 1e-9:           # in one line: do they overlap?
        k = 0 if abs(a[0] - b[0]) > 1e-9 else 1
        return max(min(a[k], b[k]), min(c[k], d[k])) <= min(max(a[k], b[k]), max(c[k], d[k]))
    return s(a, b, c) * s(a, b, d) <= 0 and s(c, d, a) * s(c, d, b) <= 0


def seg_in_box(a, b, box):
    n = 60
    for k in range(n + 1):
        x, y = a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n
        if box[0] < x < box[2] and box[1] < y < box[3]:
            return True
    return False


def sockets(p):
    """The female headers' plastic: it sits on the board."""
    hs = list(PARTS[p]["pins"].values())
    out = []
    for c in sorted({h[0] for h in hs}):
        rs = [h[1] for h in hs if h[0] == c]
        out.append((X(c) - 0.5, min(rs) - 0.5, X(c) + 0.5, max(rs) + 0.5))
    return out


def overlap(a, b, eps=1e-6):
    return a[0] < b[2] - eps and b[0] < a[2] - eps and a[1] < b[3] - eps and b[1] < a[3] - eps


def step_of(item):
    return next((k for k, (_, items) in enumerate(STEPS) if item in items), None)


def check(verbose=True):
    errs = []
    pins = pin_holes()
    used = {}

    def occupy(h, who):
        if not (0 <= h[0] < COLS and 1 <= h[1] <= ROWS):
            errs.append(f"{who}: hole {h} is off the board")
        if h in used:
            errs.append(f"hole {name(h)} holds both {used[h]} and {who}")
        used[h] = who

    for n, h in pins.items():
        occupy(h, n)
    for w, (a, b, _, _) in LINKS.items():
        occupy(H(a), w)
        occupy(H(b), w)

    # connectivity: strips + rails + jumpers only (nothing inside a module counts)
    j = Joined(LINKS)
    owner = {m: net for net, ms in NETS.items() for m in ms}
    owner.update({m: m for m in NC})
    net_of = {}
    for n, h in pins.items():
        if n not in owner:
            errs.append(f"pin {n} is in no net and not marked NC")
            continue
        rt = j.find(pid(h))
        if net_of.setdefault(rt, owner[n]) != owner[n]:
            errs.append(f"{n} ({owner[n]}) is shorted to {net_of[rt]}")
    for net, ms in NETS.items():
        if len({j.find(pid(pins[m])) for m in ms}) > 1:
            errs.append(f"net {net} is split")
    for w, (a, b, net, _) in LINKS.items():
        if net_of.get(j.find(pid(H(a)))) != net:
            errs.append(f"{w} is labelled {net} but lies on {net_of.get(j.find(pid(H(a))))}")
        if Joined(set(LINKS) - {w}).beep(H(a), H(b)):
            errs.append(f"{w} is redundant")
    for c, net in RAILS.items():
        if net_of.get(j.find(("rail", COL[c]))) != net:
            errs.append(f"rail {c} is not {net}")
    for c in BUS:
        if col_name(c) not in RAILS and j.find(("rail", c)) in net_of:
            errs.append(f"rail {col_name(c)} carries a net but is not in RAILS")
    # neighbouring strips never share a net, so the builder's rule is simple:
    # two neighbouring strips must never beep
    for g in STRIP_GROUPS:
        for r in range(1, ROWS):
            if j.beep((g[0], r), (g[0], r + 1)):
                errs.append(f"strips {name((g[0], r))} and {name((g[0], r + 1))} share a net")
    # a mounting screw may touch the strips on both sides of its hole
    for u, v in MOUNT_HOLES:
        x, r = u / PITCH - MARGIN_X, (v - MARGIN_Y) / PITCH + 1
        near = {j.find(pid((c, k))) for c in range(COLS) for k in (int(r), int(r) + 1)
                if abs(X(c) - x) < 1.2 and 1 <= k <= ROWS}
        if len({net_of[q] for q in near if q in net_of}) > 1:
            errs.append(f"the screw at ({u}, {v}) could short two nets")
        head = (x - SCREW_HEAD_R, r - SCREW_HEAD_R, x + SCREW_HEAD_R, r + SCREW_HEAD_R)
        for p, d in PARTS.items():
            if overlap(head, d["body"]):
                errs.append(f"screw head at ({u}, {v}) hits {p}")
        for h, who in used.items():
            if ((X(h[0]) - x) ** 2 + (h[1] - r) ** 2) ** 0.5 * PITCH < 3.0:
                errs.append(f"joint {name(h)} ({who}) sits on the printed stud at ({u}, {v})")

    # jumpers
    ls = list(LINKS)
    seg = {w: (pos(H(LINKS[w][0])), pos(H(LINKS[w][1]))) for w in ls}
    for i, w in enumerate(ls):
        for v in ls[i + 1:]:
            if seg_cross(*seg[w], *seg[v]):
                errs.append(f"{w} and {v} cross")
        for h, who in used.items():
            if who != w and seg_dist(pos(h), *seg[w]) < 0.35:
                errs.append(f"{w} passes over {name(h)} ({who})")
        for p, d in PARTS.items():
            if d.get("socket"):
                if any(seg_in_box(*seg[w], s) for s in sockets(p)):
                    errs.append(f"{w} runs through the socket of {p}")
            if d["h"] > 0 and seg_in_box(*seg[w], d["body"]):
                if not d.get("under"):
                    errs.append(f"{w} runs under {p}")
                elif step_of(w) >= step_of(p):
                    errs.append(f"{w} is hidden by {p} before it is soldered")
    # bodies
    names = [p for p in PARTS if PARTS[p]["h"] > 0]
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            A, B = PARTS[a], PARTS[b]
            if not overlap(A["body"], B["body"]):
                continue
            top, low = (a, b) if A.get("under", 0) >= B["h"] else (b, a)
            if PARTS[top].get("under", 0) < PARTS[low]["h"]:
                errs.append(f"bodies of {a} and {b} overlap")
            elif step_of(low) >= step_of(top) and any(
                    PARTS[top]["body"][1] < h[1] < PARTS[top]["body"][3] for h in PARTS[low]["pins"].values()):
                errs.append(f"{low} is hidden by {top} before it is soldered")
            elif any(overlap(s, PARTS[low]["body"]) for s in (sockets(top) if PARTS[top].get("socket") else [])):
                errs.append(f"{low} hits the socket of {top}")
    for h, who in used.items():
        for p in names:
            d = PARTS[p]
            if who.split(".")[0] == p or not (d["body"][0] < X(h[0]) < d["body"][2] and
                                             d["body"][1] < h[1] < d["body"][3]):
                continue
            if not d.get("under"):
                errs.append(f"{who} at {name(h)} is under the body of {p}")
    # books
    for p in set(PARTS) ^ set(COMPONENTS):
        errs.append(f"{p} is in only one of PARTS / COMPONENTS")
    todo = [i for _, items in STEPS for i in items]
    for i in (set(PARTS) - {"SW1"} | set(LINKS)) ^ set(todo):
        errs.append(f"{i} is missing from STEPS (or unknown)")
    if len(todo) != len(set(todo)):
        errs.append("an item is in two steps")
    if verbose:
        print(f"  board: {len(PARTS)} parts, {len(LINKS)} jumpers on the component side, "
              f"0 wires / 0 bridges / 0 cuts on the copper side")
        for e in errs:
            print("  ERROR:", e)
        print("  board check", "PASSED" if not errs else f"FAILED ({len(errs)})")
    return not errs


# --------------------------------------------------------------------------
# Housing interface
# --------------------------------------------------------------------------
def housing_parts():
    """Part boxes for cad/electronics.py, in board mm: name -> (u0, v0, w, h, height, label).
    u from the left edge and v from the bottom edge, component side as installed."""
    out = {}
    for p, d in PARTS.items():
        if d["h"] <= 0:          # solder pads only (SW1): nothing to model
            continue
        x0, y0, x1, y1 = d["body"]
        out[p] = (u_of(x0), v_of(y0), (x1 - x0) * PITCH, (y1 - y0) * PITCH, d["h"], d["desc"])
    return out


def terminal_centre(p):
    """(u, v) of a terminal's pole row centre, board mm."""
    hs = list(PARTS[p]["pins"].values())
    vs = [v_of(r) for _, r in hs]
    return sum(u_of(X(c)) for c, _ in hs) / len(hs), (min(vs) + max(vs)) / 2


if __name__ == "__main__":
    ok = check()
    if ok and "--no-draw" not in sys.argv:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import solder_guide
        solder_guide.main()
    sys.exit(0 if ok else 1)
