#!/usr/bin/env python3
"""Board layout of the pump electronics: data, design-rule check, drawings.

Board: a 10 x 10 cm breadboard-style prototype board, cut down to 90 x 52 mm
(32 columns x 18 rows of holes). Each row across the board is

    ||  =====  ||  =====  ||||  =====  ||  =====  ||
    0 1 2...6  7 8 9..13 14..17 18..22 23 24 25..29 30 31

where "||" is a pair of bus lines (each line one long vertical strip, running
the full height) and "=====" is a 5-hole horizontal strip, one per row. The
middle has two pairs. As installed the bus lines are vertical, so a module
whose pin rows are vertical (ESP32 USB-C down, TMC2209) puts every pin on a
strip of its own, as on a solderless breadboard.

Hole (c, r): column c = 0..31 from the left, row r = 0..17 from the bottom
edge, seen from the COMPONENT side as installed.

The layout is plain data (PARTS, CUTS, BRIDGES, LINKS). check() rebuilds the
connectivity and compares it with NETS: every net must be one piece, no two
nets may touch, every unused module pin must sit on a strip of its own, no
hole may hold two leads, and the two lines of a bus pair never carry two
different nets (so the layout is right whether or not a pair is joined).
Run it after any change:  python3 cad/stripboard.py
"""
import os
import sys

COLS, ROWS = 32, 18
PITCH = 2.54
BOARD_W, BOARD_H = 90.0, 52.0
OFF_U = (BOARD_W - (COLS - 1) * PITCH) / 2
OFF_V = (BOARD_H - (ROWS - 1) * PITCH) / 2

BUS_PAIRS = [(0, 1), (7, 8), (14, 15), (16, 17), (23, 24), (30, 31)]
BUS = {c for p in BUS_PAIRS for c in p}
STRIP_GROUPS = [(2, 6), (9, 13), (18, 22), (25, 29)]


def strip_of(c):
    for g in STRIP_GROUPS:
        if g[0] <= c <= g[1]:
            return g
    return None


# --------------------------------------------------------------------------
# Parts. pins: {name: (c, r)}. body: (c0, r0, c1, r1) footprint in hole units
# (may be fractional), h: height above the board in mm. "socket": a module on
# female headers; low parts (h <= LOW_MAX) may sit under it. "stand": a part
# standing on end (drawn as a circle).
# --------------------------------------------------------------------------
LOW_MAX = 3.0

ESP_L = ["5V", "GND", "3V3", "IO4", "IO3", "IO2", "IO1", "IO0"]        # left column, bottom -> top
ESP_R = ["IO5", "IO6", "IO7", "IO8", "IO9", "IO10", "IO20", "IO21"]    # right column (USB-C down)
TMC_LOG = ["DIR", "STEP", "CLK", "UART", "PDN", "MS2", "MS1", "EN"]    # left column, bottom -> top
TMC_PWR = ["GND", "VDD", "1B", "1A", "2A", "2B", "GND2", "VM"]         # right column, bottom -> top


def column(c, r0, names):
    return {n: (c, r0 + k) for k, n in enumerate(names)}


def two(c0, r0, c1, r1, a="1", b="2"):
    return {a: (c0, r0), b: (c1, r1)}


PARTS = {
    # modules ---------------------------------------------------------------
    "U1": dict(desc="ESP32-C3 SuperMini, USB-C down, chip side up", kind="module", socket=True,
               pins={**column(5, 0, ESP_L), **column(11, 0, ESP_R)},
               body=(4.45, -1.2, 11.55, 7.75), h=12.0),
    "U3": dict(desc="TMC2209 StepStick, EN/VM at the top", kind="module", socket=True,
               pins={**column(20, 1, TMC_LOG), **column(25, 1, TMC_PWR)},
               body=(19.5, 0.5, 25.5, 8.5), h=20.0),
    "U2": dict(desc="Buck module turned 90 deg: + pins left, IN on top", kind="module", socket=False,
               pins={"OUT+": (9, 9), "OUT-": (15, 9), "IN+": (9, 16), "IN-": (15, 16)},
               body=(8.5, 8.5, 15.5, 16.5), h=6.0),
    # screw terminals, 5.08 mm, wires enter from the board edge --------------
    "J1": dict(desc="PSU 19 V in, 2-pole 5.08 mm", kind="term", face="right",
               pins={"-": (29, 13), "+": (29, 15)}, body=(27.5, 12.0, 30.5, 16.0), h=10.0),
    "J2": dict(desc="Motor, 4-pole 5.08 mm", kind="term", face="right",
               pins={"2A": (29, 0), "1B": (29, 2), "1A": (29, 4), "2B": (29, 6)},
               body=(27.5, -1.0, 30.5, 7.0), h=10.0),
    "J3": dict(desc="Level sensors, 4-pole 5.08 mm", kind="term", face="left",
               pins={"L": (2, 10), "H": (2, 12), "GND": (2, 14), "5V": (2, 16)},
               body=(0.5, 9.0, 3.5, 17.0), h=10.0),
    # power path ------------------------------------------------------------
    "F1": dict(desc="PTC 1.1 A hold, radial 5.08", kind="ptc", pins=two(26, 15, 26, 17),
               body=(25.4, 14.6, 26.6, 17.4), h=12.0),
    "D1": dict(desc="1N5819 J1 -> VM, band (K) on the VM line", kind="diode",
               pins=two(27, 17, 30, 17, "A", "K"), body=(27.7, 16.6, 29.3, 17.4), h=3.0),
    "D2": dict(desc="P6KE24A TVS, standing, body on the GND line, band (K) to VPROT", kind="diode",
               stand=True, pins=two(24, 17, 25, 17, "A", "K"), body=(23.3, 16.3, 24.7, 17.7), h=9.0),
    "C1": dict(desc="100 uF 35 V low-ESR, 6.3 mm, 2.5 mm pitch, + on the VM line", kind="ecap",
               pins=two(30, 10, 29, 10, "+", "-"), body=(28.26, 8.76, 30.74, 11.24), h=12.0),
    # TMC interface (under the ESP32) ---------------------------------------
    "R1": dict(desc="1k, UART TX -> PDN_UART (under U1)", kind="res", pins=two(10, 0, 10, 5),
               body=(9.6, 1.5, 10.4, 3.5), h=2.5),
    "R2": dict(desc="10k, EN pull-up to 3V3, diagonal (under U1)", kind="res", pins=two(6, 2, 9, 7),
               body=(6.8, 3.4, 8.2, 5.6), h=2.5),
    # level sensors: RP only for NPN sensors --------------------------------
    "RSL": dict(desc="10k, sensor L series", kind="res", pins=two(4, 10, 4, 7),
                body=(3.6, 7.3, 4.4, 9.7), h=2.5),
    "RSH": dict(desc="10k, sensor H series, standing", kind="res", stand=True, pins=two(5, 12, 5, 11),
                body=(4.6, 10.6, 5.4, 11.4), h=9.0),
    "RBL": dict(desc="20k, sensor L to GND, standing", kind="res", stand=True, pins=two(2, 7, 1, 7),
                body=(1.6, 6.6, 2.4, 7.4), h=9.0),
    "RBH": dict(desc="20k, sensor H to GND, standing", kind="res", stand=True, pins=two(2, 6, 1, 6),
                body=(1.6, 5.6, 2.4, 6.4), h=9.0),
    "CL": dict(desc="100 nF, sensor L filter to GND", kind="cap", pins=two(5, 10, 5, 8),
               body=(4.55, 8.2, 5.45, 9.8), h=5.0),
    "CH": dict(desc="100 nF, sensor H filter to GND", kind="cap", pins=two(4, 12, 4, 14),
               body=(3.55, 12.2, 4.45, 13.8), h=5.0),
    "RPL": dict(desc="2.2k, sensor L pull-up to 5 V (NPN only), standing", kind="res", stand=True,
                pins=two(6, 10, 7, 10), body=(5.6, 9.6, 6.4, 10.4), h=9.0),
    "RPH": dict(desc="2.2k, sensor H pull-up to 5 V (NPN only), standing", kind="res", stand=True,
                pins=two(6, 12, 7, 12), body=(5.6, 11.6, 6.4, 12.4), h=9.0),
    # optional panel push button on flying leads (mute alarm / hold 5 s: Wi-Fi portal)
    "SW1": dict(desc="optional push button, 2 wires (IO4 / GND)", kind="pads", pins=two(4, 3, 4, 1),
                body=(3.7, 0.7, 4.3, 3.3), h=0.0),
}

# Holes drilled out (the copper ring removed), as (c, r).
CUTS = [
    (28, 2),        # TMC VDD strip | J2 1B pole
]

# Solder bridges on the copper side: (a, b, why). a and b are in one row or one
# column; every hole from a to b is joined (a lead offcut soldered across the
# pads). Bridges hold no hole: a lead may sit in a bridged hole.
BRIDGES = [
    ((6, 0), (7, 0), "ESP 5V -> +5V line"),
    ((7, 3), (8, 3), "+5V line 7 <-> 8"),
    ((8, 9), (9, 9), "buck OUT+ -> +5V line"),
    ((2, 1), (1, 1), "ESP GND -> GND line"),
    ((2, 8), (1, 8), "GND strip for CL"),
    ((2, 14), (1, 14), "J3 GND"),
    ((6, 16), (7, 16), "J3 5V"),
    ((15, 1), (18, 1), "GND across the middle + TMC DIR"),
    ((22, 1), (23, 1), "TMC DIR -> GND line"),
    ((23, 4), (24, 4), "GND line 23 <-> 24"),
    ((24, 1), (25, 1), "TMC GND"),
    ((24, 7), (25, 7), "TMC GND2"),
    ((29, 8), (30, 8), "TMC VM -> VM line"),
    ((29, 3), (29, 2), "motor 1B -> J2"),
    ((24, 10), (25, 10), "C1 - strip -> GND"),
    ((24, 13), (25, 13), "J1 - -> GND"),
]

# Wire links: (from, to, side, why). side "top" = insulated wire on the
# component side, "back" = insulated wire on the copper side.
LINKS = [
    ((13, 2), (18, 2), "top", "STEP: IO7 -> TMC STEP"),
    ((13, 5), (18, 5), "top", "PDN_UART: IO10 -> TMC PDN"),
    ((13, 7), (18, 8), "top", "EN: IO21 -> TMC EN"),
    ((26, 5), (26, 0), "top", "motor 2A -> J2"),
    ((3, 2), (27, 2), "back", "3V3: ESP -> TMC VDD"),
    ((6, 8), (15, 8), "back", "GND: sensor side -> middle"),
    ((13, 16), (30, 16), "back", "VM -> buck IN+"),
    ((3, 6), (6, 11), "back", "IO1 -> sensor H network"),
]

NETS = {
    "GND":    ["U1.GND", "U3.DIR", "U3.GND", "U3.GND2", "U2.OUT-", "U2.IN-", "J1.-", "J3.GND",
               "D2.A", "C1.-", "RBL.2", "RBH.2", "CL.2", "CH.2", "SW1.2"],
    "VM":     ["D1.K", "U3.VM", "C1.+", "U2.IN+"],
    "J1+":    ["J1.+", "F1.1"],
    "VPROT":  ["F1.2", "D1.A", "D2.K"],
    "+5V":    ["U2.OUT+", "U1.5V", "J3.5V", "RPL.2", "RPH.2"],
    "3V3":    ["U1.3V3", "U3.VDD", "R2.1"],
    "STEP":   ["U1.IO7", "U3.STEP"],
    "EN":     ["U1.IO21", "U3.EN", "R2.2"],
    "TX":     ["U1.IO5", "R1.1"],
    "PDN":    ["U1.IO10", "U3.PDN", "R1.2"],
    "M1A":    ["U3.1A", "J2.1A"],
    "M1B":    ["U3.1B", "J2.1B"],
    "M2A":    ["U3.2A", "J2.2A"],
    "M2B":    ["U3.2B", "J2.2B"],
    "OUT_L":  ["J3.L", "RSL.1", "CL.1", "RPL.1"],
    "OUT_H":  ["J3.H", "RSH.1", "CH.1", "RPH.1"],
    "LVL_L":  ["U1.IO0", "RSL.2", "RBL.1"],
    "LVL_H":  ["U1.IO1", "RSH.2", "RBH.1"],
    "BTN":    ["U1.IO4", "SW1.1"],
}
# Pins tied together inside a module (the checker joins them).
INTERNAL = [("U3.GND", "U3.GND2"), ("U2.OUT-", "U2.IN-")]
# Module pins that must stay unconnected (each on a strip of its own).
NC = ["U1.IO2", "U1.IO3", "U1.IO6", "U1.IO8", "U1.IO9", "U1.IO20",
      "U3.CLK", "U3.UART", "U3.MS1", "U3.MS2"]


# --------------------------------------------------------------------------
def pin_holes():
    out = {}
    for p, d in PARTS.items():
        for n, h in d["pins"].items():
            out[f"{p}.{n}"] = h
    return out


def run(a, b):
    """Holes from a to b inclusive (same row or same column)."""
    (c0, r0), (c1, r1) = a, b
    if r0 == r1:
        return [(c, r0) for c in range(min(c0, c1), max(c0, c1) + 1)]
    if c0 == c1:
        return [(c0, r) for r in range(min(r0, r1), max(r0, r1) + 1)]
    return None


def check(verbose=True):
    errs = []
    pins = pin_holes()
    cuts = set(CUTS)
    used = {}

    def on_board(h):
        return 0 <= h[0] < COLS and 0 <= h[1] < ROWS

    def occupy(h, who):
        if not on_board(h):
            errs.append(f"{who}: hole {h} is off the board")
        if h in cuts:
            errs.append(f"{who}: hole {h} is drilled out (cut)")
        if h in used:
            errs.append(f"hole {h} holds both {used[h]} and {who}")
        used[h] = who

    for n, h in pins.items():
        occupy(h, n)
    for a, b, side, why in LINKS:
        occupy(a, f"link '{why}'")
        occupy(b, f"link '{why}'")

    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        parent[find(a)] = find(b)

    # copper: 5-hole strips along the rows, bus lines along the columns
    for r in range(ROWS):
        for g0, g1 in STRIP_GROUPS:
            for c in range(g0, g1):
                if (c, r) not in cuts and (c + 1, r) not in cuts:
                    union((c, r), (c + 1, r))
    for c in BUS:
        for r in range(ROWS - 1):
            if (c, r) not in cuts and (c, r + 1) not in cuts:
                union((c, r), (c, r + 1))
    for a, b, why in BRIDGES:
        hs = run(a, b)
        if hs is None:
            errs.append(f"bridge '{why}' is not straight")
            continue
        for h in hs:
            if not on_board(h) or h in cuts:
                errs.append(f"bridge '{why}': hole {h} is off the board or cut")
        for h in hs[1:]:
            union(hs[0], h)
    for a, b, _, _ in LINKS:
        union(a, b)
    for a, b in INTERNAL:
        union(pins[a], pins[b])

    group_net = {}
    for net, members in NETS.items():
        roots = set()
        for m in members:
            if m not in pins:
                errs.append(f"net {net}: unknown pin {m}")
                continue
            roots.add(find(pins[m]))
        if len(roots) > 1:
            parts = {}
            for m in members:
                parts.setdefault(find(pins[m]), []).append(m)
            errs.append(f"net {net} is split: " + " | ".join(", ".join(v) for v in parts.values()))
        for rt in roots:
            if rt in group_net and group_net[rt] != net:
                errs.append(f"nets {group_net[rt]} and {net} are shorted")
            group_net[rt] = net
    for m in NC:
        rt = find(pins[m])
        if rt in group_net:
            errs.append(f"{m} must be unconnected but touches net {group_net[rt]}")
        group_net[rt] = m
    listed = {m for v in NETS.values() for m in v} | set(NC)
    for n in pins:
        if n not in listed:
            errs.append(f"pin {n} is in no net and not marked NC")
    owner = {}
    for net, members in NETS.items():
        for m in members:
            owner[m] = net
    for m in NC:
        owner[m] = m
    for n, h in pins.items():
        g = group_net.get(find(h))
        if g is not None and owner.get(n) != g:
            errs.append(f"pin {n} sits on net {g}")
    # a bus pair never carries two nets: the layout stays right if the pair is joined
    for a, b in BUS_PAIRS:
        na, nb = group_net.get(find((a, 0))), group_net.get(find((b, 0)))
        if na and nb and na != nb:
            errs.append(f"bus pair {a}/{b} carries two nets: {na} and {nb}")
    # bodies: no overlap except low parts under socketed modules
    names = list(PARTS)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            A, B = PARTS[a], PARTS[b]
            ax0, ay0, ax1, ay1 = A["body"]
            bx0, by0, bx1, by1 = B["body"]
            if ax0 < bx1 and bx0 < ax1 and ay0 < by1 and by0 < ay1:
                under = (A.get("socket") and B["h"] <= LOW_MAX) or (B.get("socket") and A["h"] <= LOW_MAX)
                if not under:
                    errs.append(f"bodies of {a} and {b} overlap")

    def inside(p, h):
        x0, y0, x1, y1 = PARTS[p]["body"]
        return x0 < h[0] < x1 and y0 < h[1] < y1

    solid = [p for p, d in PARTS.items() if not d.get("socket")]
    for n, h in pins.items():
        for p in solid:
            if not n.startswith(p + ".") and inside(p, h):
                errs.append(f"{n} at {h} is under the body of {p}")
    for a, b, side, why in LINKS:
        if side != "top":
            continue
        steps = max(abs(b[0] - a[0]), abs(b[1] - a[1])) * 4
        pts = [(a[0] + (b[0] - a[0]) * k / steps, a[1] + (b[1] - a[1]) * k / steps) for k in range(steps + 1)]
        for p in PARTS:
            if any(inside(p, q) for q in pts):
                errs.append(f"top link '{why}' runs under {p}")
    if verbose:
        n_top = sum(1 for l in LINKS if l[2] == "top")
        n_back = len(LINKS) - n_top
        print(f"  board: {len(PARTS)} parts, {len(CUTS)} cut, {len(BRIDGES)} solder bridges, "
              f"{n_top} top links + {n_back} copper-side wires")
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
        out[p] = (OFF_U + x0 * PITCH, OFF_V + y0 * PITCH, (x1 - x0) * PITCH, (y1 - y0) * PITCH,
                  d["h"], d["desc"])
    return out


def terminal_centre(p):
    """(u, v) of a terminal's pole row centre, board mm."""
    hs = list(PARTS[p]["pins"].values())
    us = [OFF_U + c * PITCH for c, _ in hs]
    vs = [OFF_V + r * PITCH for _, r in hs]
    return sum(us) / len(us), (min(vs) + max(vs)) / 2


# --------------------------------------------------------------------------
# Drawings and build tables
# --------------------------------------------------------------------------
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), "docs", "electronics")


def col_name(c):
    """Spreadsheet-style column letters: A..Z, then AA..AF."""
    return chr(ord("A") + c) if c < 26 else "A" + chr(ord("A") + c - 26)


def name(h):
    """Builder's hole name: column A..AF from the left (component side), row 1..18 from the bottom."""
    return f"{col_name(h[0])}{h[1] + 1}"


def uv(c, r, mirror=False):
    u = OFF_U + c * PITCH
    return (BOARD_W - u if mirror else u), OFF_V + r * PITCH


STYLE = {"module": "#2b2b30", "term": "#3a8a3a", "res": "#d9c28f", "cap": "#e0a030", "ecap": "#203a80",
         "diode": "#333333", "ptc": "#b8862b", "pads": "#ffffff"}
BUS_NET = {1: "GND", 7: "+5V", 8: "+5V", 15: "GND", 16: "GND", 17: "GND", 23: "GND", 24: "GND", 30: "VM"}
NET_COLOURS = {"GND": "#3060c0", "+5V": "#d02020", "VM": "#a000a0"}


def draw(mirror):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle, Circle, FancyBboxPatch

    fig, ax = plt.subplots(figsize=(16, 10.5), dpi=130)
    ax.add_patch(FancyBboxPatch((0, 0), BOARD_W, BOARD_H, boxstyle="round,pad=0,rounding_size=1",
                                fc="#e9d9a6" if not mirror else "#d8c48a", ec="#8a7a4a", lw=2))
    cuts = set(CUTS)
    pins = pin_holes()
    cu = "#c87533" if mirror else "#e2cf98"
    # copper: strips and bus lines
    for r in range(ROWS):
        for g0, g1 in STRIP_GROUPS:
            (ua, v), (ub, _) = uv(g0, r, mirror), uv(g1, r, mirror)
            u0 = min(ua, ub)
            ax.add_patch(Rectangle((u0 - 1.0, v - 0.95), abs(ub - ua) + 2.0, 1.9, fc=cu, ec="none"))
    _, v0 = uv(0, 0)
    _, v1 = uv(0, ROWS - 1)
    for c in sorted(BUS):
        u, _ = uv(c, 0, mirror)
        ax.add_patch(Rectangle((u - 0.95, v0 - 1.0), 1.9, v1 - v0 + 2.0, fc=cu, ec="none"))
        net = BUS_NET.get(c)
        if net:
            for vv in (v0 - 2.6, v1 + 2.6) if mirror else ():
                pass
            ax.text(u, -3.4 if not mirror else BOARD_H + 2.9, net, ha="center", va="center", fontsize=6.5,
                    color=NET_COLOURS[net], weight="bold", rotation=90)
    for c in range(COLS):
        for r in range(ROWS):
            u, v = uv(c, r, mirror)
            if (c, r) in cuts:
                if mirror:
                    ax.add_patch(Circle((u, v), 1.05, fc="#e9d9a6", ec="#c00000", lw=1.8, zorder=4))
                    ax.plot([u - 0.8, u + 0.8], [v - 0.8, v + 0.8], color="#c00000", lw=2, zorder=5)
                    ax.plot([u - 0.8, u + 0.8], [v + 0.8, v - 0.8], color="#c00000", lw=2, zorder=5)
                else:
                    ax.add_patch(Circle((u, v), 0.45, fc="white", ec="#c00000", lw=0.8, zorder=2))
            else:
                ax.add_patch(Circle((u, v), 0.38, fc="#7a5a20" if mirror else "#a08a50", ec="none", zorder=2))
    # coordinates
    for c in range(COLS):
        u, _ = uv(c, 0, mirror)
        ax.text(u, BOARD_H + 1.0 if not mirror else -1.2, col_name(c), ha="center", va="center",
                fontsize=6.5, color="#444")
    for r in range(ROWS):
        _, v = uv(0, r)
        ax.text(-1.6, v, str(r + 1), ha="center", va="center", fontsize=7.5, color="#444")
        ax.text(BOARD_W + 1.6, v, str(r + 1), ha="center", va="center", fontsize=7.5, color="#444")
    for x, y in ((2.5, 2.5), (BOARD_W - 2.5, 2.5), (2.5, BOARD_H - 2.5), (BOARD_W - 2.5, BOARD_H - 2.5)):
        ax.add_patch(Circle((x, y), 1.0, fc="white", ec="#555", lw=1.2, zorder=3))

    if not mirror:
        for p, d in PARTS.items():
            x0, y0, x1, y1 = d["body"]
            (u0, v0_), (u1, v1_) = uv(x0, y0), uv(x1, y1)
            k = d["kind"]
            fc = STYLE[k]
            hs = list(d["pins"].values())
            if d.get("socket"):
                ax.add_patch(Rectangle((u0, v0_), u1 - u0, v1_ - v0_, fc=fc, ec="k", lw=1, alpha=0.22, zorder=3))
                ax.add_patch(Rectangle((u0, v0_), u1 - u0, v1_ - v0_, fc="none", ec=fc, lw=1.5, ls="--", zorder=3))
            elif k == "ecap":
                ax.add_patch(Circle(((u0 + u1) / 2, (v0_ + v1_) / 2), (u1 - u0) / 2, fc=fc, ec="k", alpha=0.85,
                                    zorder=6))
            elif d.get("stand"):
                (ua, va), (ub, vb) = uv(*hs[0]), uv(*hs[1])
                ax.plot([ua, ub], [va, vb], color="#777", lw=1.4, zorder=5)
                ax.add_patch(Circle(((u0 + u1) / 2, (v0_ + v1_) / 2), (u1 - u0) / 2 + 0.1, fc=fc, ec="k",
                                    lw=0.8, zorder=6))
            else:
                ax.add_patch(Rectangle((u0, v0_), u1 - u0, v1_ - v0_, fc=fc, ec="k", lw=0.8,
                                       alpha=0.35 if k in ("term",) or p == "U2" else 0.95, zorder=6))
            if k in ("res", "cap", "diode", "ptc", "ecap") and not d.get("stand"):
                (ua, va), (ub, vb) = uv(*hs[0]), uv(*hs[1])
                ax.plot([ua, ub], [va, vb], color="#777", lw=1.4, zorder=5)
            if k == "diode" and not d.get("stand"):   # band on the cathode end
                ku, kv = uv(*d["pins"]["K"])
                ax.add_patch(Rectangle((u1 - 0.7 if ku > (u0 + u1) / 2 else u0 + 0.1, v0_), 0.6, v1_ - v0_,
                                       fc="#dddddd", ec="none", zorder=7))
            lab_u, lab_v = (u0 + u1) / 2, (v0_ + v1_) / 2
            if k in ("res", "cap", "diode", "ptc", "pads"):
                ax.text(lab_u + 1.1, lab_v + (0.9 if d.get("stand") else 0), p, fontsize=6.3, va="center",
                        ha="left", zorder=9, weight="bold", bbox=dict(fc="white", ec="none", alpha=0.75, pad=0.3))
            elif k == "ecap":
                ax.text(lab_u, lab_v, "C1\n100µ", fontsize=6, ha="center", va="center", color="white", zorder=9)
            else:
                ax.text(lab_u, lab_v, p, fontsize=11, ha="center", va="center", weight="bold",
                        color="#222", zorder=9, alpha=0.8)
        # pin labels
        for n, h in pins.items():
            part, pn = n.split(".")
            d = PARTS[part]
            u, v = uv(*h)
            ax.add_patch(Circle((u, v), 0.55, fc="#d4af37", ec="k", lw=0.5, zorder=8))
            if d["kind"] in ("module", "term"):
                inner = {"U1": 5, "U3": 20, "U2": 9}
                if part in inner:
                    dx = 0.8 if h[0] == inner[part] else -0.8
                    if part == "U1" or part == "U3":
                        dx = -dx
                else:
                    dx = 0.8 if d.get("face") == "left" else -0.8
                ax.text(u + dx, v, pn, fontsize=5.3, ha="left" if dx > 0 else "right", va="center",
                        zorder=9, color="#111", bbox=dict(fc="white", ec="none", alpha=0.7, pad=0.15))
            elif d["kind"] in ("diode", "ecap") and pn in ("K", "+"):
                ax.text(u + 0.7, v - 0.9, pn, fontsize=5.5, color="#a00", zorder=9, weight="bold")
    else:
        for n, h in pins.items():
            u, v = uv(*h, mirror=True)
            ax.add_patch(Circle((u, v), 0.75, fc="#c0c0c0", ec="#555", lw=0.6, zorder=6))
        for a, b, why in BRIDGES:
            (ua, va), (ub, vb) = uv(*a, True), uv(*b, True)
            ax.plot([ua, ub], [va, vb], color="#e8e8e8", lw=5.5, solid_capstyle="round", zorder=7)
            ax.plot([ua, ub], [va, vb], color="#707070", lw=1.2, zorder=8)
    # links
    for a, b, side, why in LINKS:
        if (side == "back") == mirror:
            (ua, va), (ub, vb) = uv(*a, mirror), uv(*b, mirror)
            col = "#1060d0" if side == "top" else "#10a050"
            ax.plot([ua, ub], [va, vb], color=col, lw=3.0, solid_capstyle="round", zorder=10, alpha=0.9)
            for (x, y) in ((ua, va), (ub, vb)):
                ax.add_patch(Circle((x, y), 0.7, fc=col, ec="k", lw=0.6, zorder=11))
            ax.text((ua + ub) / 2, (va + vb) / 2 + 0.9, why, fontsize=6, color=col, zorder=12, ha="center",
                    weight="bold", bbox=dict(fc="white", ec="none", alpha=0.8, pad=0.2))
        elif not mirror:   # copper-side wires seen through the board
            (ua, va), (ub, vb) = uv(*a), uv(*b)
            ax.plot([ua, ub], [va, vb], color="#10a050", lw=1.2, ls=":", zorder=10)
    if not mirror:
        ax.annotate("USB-C ↓ bottom opening", xy=uv(8, -1.6), xytext=(30, -8.5), fontsize=10,
                    arrowprops=dict(arrowstyle="->"), ha="center")
        ax.text(-9, uv(0, 13)[1], "sensor\ncable →", fontsize=10, ha="center", va="center")
        ax.text(BOARD_W + 9, uv(0, 14)[1], "← PSU", fontsize=10, ha="center", va="center")
        ax.text(BOARD_W + 9, uv(0, 3)[1], "← motor", fontsize=10, ha="center", va="center")
        title = ("COMPONENT SIDE (as installed). Blue = insulated wire links on this side, dotted green = wires on "
                 "the copper side.\nGreyed modules sit on female headers; the low parts drawn under them are "
                 "soldered first. Circles = parts standing on end.")
    else:
        title = ("COPPER SIDE (board flipped left-right: column A is now on the RIGHT). Silver = solder bridges "
                 "(lead offcut across the pads).\nRed X = drill the copper out at that hole. Green = insulated "
                 "wires on the copper side. Grey dots = solder joints.")
    ax.text(BOARD_W / 2, BOARD_H + 5.5, title, ha="center", va="bottom", fontsize=10.5)
    ax.set_xlim(-14, BOARD_W + 14)
    ax.set_ylim(-12, BOARD_H + 10)
    ax.set_aspect("equal")
    ax.axis("off")
    fig.tight_layout()
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, "stripboard_copper.png" if mirror else "stripboard_components.png")
    fig.savefig(path)
    plt.close(fig)
    print(f"  drawing -> {os.path.relpath(path, os.path.dirname(HERE))}")


def tables():
    """Markdown tables for electronics.md: cuts, bridges, links, parts with hole names."""
    pins = pin_holes()
    at = {h: n for n, h in pins.items()}
    out = ["| # | Drill out the copper at | Separates |", "|---|---|---|"]
    for k, h in enumerate(sorted(CUTS, key=lambda h: (h[1], h[0])), 1):
        c, r = h
        g0, g1 = strip_of(c)
        left = next((at[(cc, r)] for cc in range(c - 1, g0 - 1, -1) if (cc, r) in at), "—")
        right = next((at[(cc, r)] for cc in range(c + 1, g1 + 1) if (cc, r) in at), "—")
        out.append(f"| {k} | {name(h)} | {left} ↔ {right} |")
    out += ["", "| # | Solder bridge (copper side) | Holes | Joins |", "|---|---|---|---|"]
    for k, (a, b, why) in enumerate(BRIDGES, 1):
        out.append(f"| {k} | {name(a)}–{name(b)} | {len(run(a, b))} | {why} |")
    out += ["", "| # | Wire | Side | From → to |", "|---|---|---|---|"]
    for k, (a, b, side, why) in enumerate(LINKS, 1):
        out.append(f"| {k} | {why} | {'component' if side == 'top' else 'copper'} | "
                   f"{name(a)} → {name(b)} |")
    out += ["", "| Part | Holes | What |", "|---|---|---|"]
    for p, d in PARTS.items():
        hs = ", ".join(f"{n} {name(h)}" for n, h in d["pins"].items())
        out.append(f"| {p} | {hs} | {d['desc']} |")
    return "\n".join(out)


if __name__ == "__main__":
    ok = check()
    if ok and "--no-draw" not in sys.argv:
        draw(False)
        draw(True)
        with open(os.path.join(OUT, "stripboard_tables.md"), "w") as f:
            f.write("<!-- generated by cad/stripboard.py, do not edit -->\n" + tables() + "\n")
    sys.exit(0 if ok else 1)
