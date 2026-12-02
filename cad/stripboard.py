#!/usr/bin/env python3
"""Stripboard layout of the pump electronics: data, design-rule check, drawings.

Board: 5 x 7 cm stripboard, 24 x 18 holes, copper strips along the 7 cm side
(horizontal as installed). Hole (c, r): column c = 0..23 from the left, row
r = 0..17 from the bottom edge, seen from the COMPONENT side as installed.

The layout is plain data (PARTS, CUTS, LINKS). check() rebuilds the
connectivity from the strips, the cuts and the links, and compares it with
NETS: every net must be one piece, no two nets may touch, every unused module
pin must sit on a strip segment of its own, and no hole may hold two leads.
Run it after any change:  python3 cad/stripboard.py
"""
import os
import sys

COLS, ROWS = 24, 18
PITCH = 2.54
BOARD_W, BOARD_H = 70.0, 50.0
OFF_U = (BOARD_W - (COLS - 1) * PITCH) / 2
OFF_V = (BOARD_H - (ROWS - 1) * PITCH) / 2

# --------------------------------------------------------------------------
# Parts. pins: {name: (c, r)}. body: (c0, r0, c1, r1) footprint in hole units
# (may be fractional), h: height above the board in mm. "socket": a module on
# female headers; low parts (h <= LOW_MAX) may sit under it.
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
               pins={**column(4, 0, ESP_L), **column(10, 0, ESP_R)},
               body=(3.45, -1.2, 10.55, 7.75), h=12.0),
    "U3": dict(desc="TMC2209 StepStick, EN/VM at the top", kind="module", socket=True,
               pins={**column(12, 1, TMC_LOG), **column(17, 1, TMC_PWR)},
               body=(11.5, 0.5, 17.5, 8.5), h=20.0),
    "U2": dict(desc="Buck module, OUT left / IN right, + on top", kind="module", socket=False,
               pins={"OUT-": (6, 9), "OUT+": (6, 15), "IN-": (13, 9), "IN+": (13, 15)},
               body=(5.5, 8.5, 13.5, 15.5), h=6.0),
    # screw terminals, 5.08 mm, wires enter from the board edge --------------
    "J1": dict(desc="PSU 19 V in, 2-pole 5.08 mm", kind="term", face="right",
               pins={"-": (23, 9), "+": (23, 11)}, body=(21.5, 8.0, 24.5, 12.0), h=10.0),
    "J2": dict(desc="Motor, 4-pole 5.08 mm", kind="term", face="right",
               pins={"2A": (21, 0), "1B": (21, 2), "1A": (21, 4), "2B": (21, 6)},
               body=(19.5, -1.0, 22.5, 7.0), h=10.0),
    "J3": dict(desc="Level sensors, 4-pole 5.08 mm", kind="term", face="left",
               pins={"GND": (0, 9), "L": (0, 11), "H": (0, 13), "5V": (0, 15)},
               body=(-1.5, 8.0, 1.5, 16.0), h=10.0),
    # power path ------------------------------------------------------------
    "F1": dict(desc="PTC 1.1 A hold, radial 5.08", kind="ptc", pins=two(19, 11, 19, 13),
               body=(18.5, 10.6, 19.5, 13.4), h=12.0),
    "D1": dict(desc="1N5819 J1 -> TMC VM, band (K) at V9", kind="diode", pins=two(21, 13, 21, 8, "A", "K"),
               body=(20.6, 9.5, 21.4, 11.5), h=3.0),
    "D4": dict(desc="1N5819 J1 -> buck IN+, standing, band (K) at W16", kind="diode",
               pins=two(22, 13, 22, 15, "A", "K"), body=(21.6, 12.6, 22.4, 15.4), h=8.0),
    "D2": dict(desc="P6KE24A TVS, band (K) at R14", kind="diode", pins=two(17, 9, 17, 13, "A", "K"),
               body=(16.6, 10.0, 17.4, 12.0), h=4.0),
    "C1": dict(desc="100 uF 35 V low-ESR, 6.3 mm, 2.5 mm pitch, + at T9", kind="ecap",
               pins=two(19, 8, 19, 9, "+", "-"), body=(17.8, 7.3, 20.2, 9.7), h=12.0),
    # TMC interface ---------------------------------------------------------
    "R1": dict(desc="1k, UART TX -> PDN_UART (under U1)", kind="res", pins=two(8, 0, 8, 5),
               body=(7.6, 1.5, 8.4, 3.5), h=2.5),
    "R2": dict(desc="10k, EN pull-up (under U1)", kind="res", pins=two(6, 2, 6, 8),
               body=(5.6, 4.0, 6.4, 6.0), h=2.5),
    # level sensors: Rpu only for NPN sensors -------------------------------
    "RSL": dict(desc="10k, sensor L series", kind="res", pins=two(3, 11, 3, 7),
                body=(2.6, 8.0, 3.4, 10.0), h=2.5),
    "RSH": dict(desc="10k, sensor H series", kind="res", pins=two(2, 13, 2, 6),
                body=(1.6, 8.5, 2.4, 10.5), h=2.5),
    "RBL": dict(desc="20k, sensor L to GND", kind="res", pins=two(1, 7, 1, 1),
                body=(0.6, 3.0, 1.4, 5.0), h=2.5),
    "RBH": dict(desc="20k, sensor H to GND", kind="res", pins=two(0, 6, 0, 1),
                body=(-0.4, 2.5, 0.4, 4.5), h=2.5),
    "CL": dict(desc="100 nF, sensor L filter", kind="cap", pins=two(4, 11, 4, 9),
               body=(3.6, 9.5, 4.4, 10.5), h=5.0),
    "CH": dict(desc="100 nF, sensor H filter", kind="cap", pins=two(3, 13, 3, 15),
               body=(2.6, 13.5, 3.4, 14.5), h=5.0),
    "RPL": dict(desc="2.2k, sensor L pull-up to 5 V (NPN sensors only)", kind="res", pins=two(5, 11, 5, 15),
                body=(4.6, 12.0, 5.4, 14.0), h=2.5),
    "RPH": dict(desc="2.2k, sensor H pull-up to 5 V (NPN only), standing", kind="res",
                pins=two(4, 13, 4, 15), body=(3.6, 13.6, 4.4, 15.4), h=8.0),
    # optional panel push button on flying leads (mute alarm / hold 5 s: Wi-Fi portal)
    "SW1": dict(desc="optional push button, 2 wires (IO4 / GND)", kind="pads", pins=two(3, 3, 3, 1),
                body=(2.7, 0.7, 3.3, 3.3), h=0.0),
}

# Drilled-out holes (strip cuts), as (c, r).
CUTS = [
    # under U1: left column / right column apart (r1 stays whole: GND through IO6)
    (6, 0), (9, 2), (7, 3), (7, 4), (5, 5), (8, 6), (7, 7),
    # between U1 and U3
    (11, 0), (11, 3), (11, 4), (11, 6), (11, 7),
    # under U3: logic column / power column apart (r1 stays whole: DIR + GND)
    (14, 2), (14, 3), (14, 4), (14, 5), (14, 6), (14, 7), (13, 8),
    # right side
    (18, 2),
    # top band
    (6, 11), (5, 13), (9, 15), (18, 11), (16, 13),
]

# Wire links: (from, to, side, colour hint). side "top" = component side,
# "back" = insulated wire on the copper side.
LINKS = [
    ((9, 7), (9, 8), "top", "EN: IO21 -> TMC EN"),
    ((19, 3), (19, 2), "top", "motor 1B -> J2"),
    ((18, 5), (18, 0), "top", "motor 2A -> J2"),
    ((7, 2), (15, 2), "back", "3V3 -> TMC VDD"),
    ((5, 0), (7, 15), "back", "+5V buck -> ESP 5V"),
    ((2, 1), (1, 9), "back", "GND bottom <-> top"),
]

NETS = {
    "GND":    ["U1.GND", "U1.IO6", "U3.DIR", "U3.GND", "U3.GND2", "U2.OUT-", "U2.IN-", "J1.-", "J3.GND",
               "D2.A", "C1.-", "RBL.2", "RBH.2", "CL.2", "SW1.2"],
    "VM":     ["D1.K", "U3.VM", "C1.+"],
    "J1+":    ["J1.+", "F1.1"],
    "VPROT":  ["F1.2", "D1.A", "D4.A", "D2.K"],
    "VIN_B":  ["D4.K", "U2.IN+"],
    "+5V":    ["U2.OUT+", "U1.5V", "J3.5V", "CH.2", "RPL.2", "RPH.2"],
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
# Module pins that must stay unconnected (each on a strip segment of its own).
# Pins tied together inside a module (the checker joins them).
INTERNAL = [("U3.GND", "U3.GND2")]
NC = ["U1.IO2", "U1.IO3", "U1.IO8", "U1.IO9", "U1.IO20",
      "U3.CLK", "U3.UART", "U3.MS1", "U3.MS2"]


# --------------------------------------------------------------------------
def pin_holes():
    out = {}
    for p, d in PARTS.items():
        for n, h in d["pins"].items():
            out[f"{p}.{n}"] = h
    return out


def check(verbose=True):
    errs = []
    pins = pin_holes()
    cuts = set(CUTS)
    used = {}

    def occupy(h, who):
        c, r = h
        if not (0 <= c < COLS and 0 <= r < ROWS):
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

    # union-find over holes
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        parent[find(a)] = find(b)

    for r in range(ROWS):
        for c in range(COLS - 1):
            if (c, r) not in cuts and (c + 1, r) not in cuts:
                union((c, r), (c + 1, r))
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
    # every pin's group must belong to exactly its own net (catches stray pins)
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
    # no lead and no top-side link under a body that sits on the board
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
        for p in solid:
            if any(inside(p, q) for q in pts):
                errs.append(f"top link '{why}' runs under {p}")
    if verbose:
        n_top = sum(1 for l in LINKS if l[2] == "top")
        n_back = len(LINKS) - n_top
        print(f"  stripboard: {len(PARTS)} parts, {len(CUTS)} cuts, {n_top} top links + {n_back} back links")
        for e in errs:
            print("  ERROR:", e)
        print("  stripboard check", "PASSED" if not errs else f"FAILED ({len(errs)})")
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


def name(h):
    """Builder's hole name: column letter A..X from the left (component side), row 1..18 from the bottom."""
    return f"{chr(ord('A') + h[0])}{h[1] + 1}"


def uv(c, r, mirror=False):
    u = OFF_U + c * PITCH
    return (BOARD_W - u if mirror else u), OFF_V + r * PITCH


STYLE = {"module": "#2b2b30", "term": "#3a8a3a", "res": "#d9c28f", "cap": "#e0a030", "ecap": "#203a80",
         "diode": "#333333", "ptc": "#b8862b", "pads": "#ffffff"}
NET_COLOURS = {"GND": "#222222", "+5V": "#d02020", "3V3": "#e07000", "VM": "#a000a0", "VPROT": "#a000a0",
               "J1+": "#a000a0", "VIN_B": "#a000a0"}


def draw(mirror):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle, Circle, FancyBboxPatch

    fig, ax = plt.subplots(figsize=(15, 11.5), dpi=130)
    ax.add_patch(FancyBboxPatch((0, 0), BOARD_W, BOARD_H, boxstyle="round,pad=0,rounding_size=1",
                                fc="#e9d9a6" if not mirror else "#d8c48a", ec="#8a7a4a", lw=2))
    cuts = set(CUTS)
    pins = pin_holes()
    pin_at = {h: n for n, h in pins.items()}
    # strips (copper side only shown strongly)
    for r in range(ROWS):
        _, v = uv(0, r)
        ax.add_patch(Rectangle((OFF_U - 1.6, v - 0.95), (COLS - 1) * PITCH + 3.2, 1.9,
                               fc="#c87533" if mirror else "#e2cf98", ec="none", alpha=1 if mirror else 0.9))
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
        ax.text(u, -1.6, chr(ord("A") + c), ha="center", va="center", fontsize=7.5, color="#444")
        ax.text(u, BOARD_H + 1.4, chr(ord("A") + c), ha="center", va="center", fontsize=7.5, color="#444")
    for r in range(ROWS):
        _, v = uv(0, r)
        ax.text(-1.6, v, str(r + 1), ha="center", va="center", fontsize=7.5, color="#444")
        ax.text(BOARD_W + 1.6, v, str(r + 1), ha="center", va="center", fontsize=7.5, color="#444")
    for x, y in ((2.5, 2.5), (BOARD_W - 2.5, 2.5), (2.5, BOARD_H - 2.5), (BOARD_W - 2.5, BOARD_H - 2.5)):
        ax.add_patch(Circle((x, y), 1.0, fc="white", ec="#555", lw=1.2, zorder=3))

    if not mirror:
        for p, d in PARTS.items():
            x0, y0, x1, y1 = d["body"]
            (u0, v0), (u1, v1) = uv(x0, y0), uv(x1, y1)
            k = d["kind"]
            fc = STYLE[k]
            if d.get("socket"):
                ax.add_patch(Rectangle((u0, v0), u1 - u0, v1 - v0, fc=fc, ec="k", lw=1, alpha=0.22, zorder=3))
                ax.add_patch(Rectangle((u0, v0), u1 - u0, v1 - v0, fc="none", ec=fc, lw=1.5, ls="--", zorder=3))
            elif k == "ecap":
                ax.add_patch(Circle(((u0 + u1) / 2, (v0 + v1) / 2), (u1 - u0) / 2, fc=fc, ec="k", alpha=0.85, zorder=6))
            else:
                ax.add_patch(Rectangle((u0, v0), u1 - u0, v1 - v0, fc=fc, ec="k", lw=0.8,
                                       alpha=0.35 if k in ("term",) or p == "U2" else 0.95, zorder=6))
            hs = list(d["pins"].values())
            if k in ("res", "cap", "diode", "ptc", "ecap"):
                (ua, va), (ub, vb) = uv(*hs[0]), uv(*hs[1])
                ax.plot([ua, ub], [va, vb], color="#777", lw=1.4, zorder=5)
                if k == "diode":   # band on the cathode end
                    ku, kv = uv(*d["pins"]["K"])
                    cu, cv = (u0 + u1) / 2, (v0 + v1) / 2
                    bv = v1 - 0.4 if kv > cv else v0 + 0.4
                    ax.add_patch(Rectangle((u0, bv - 0.3), u1 - u0, 0.6, fc="#dddddd", ec="none", zorder=7))
            lab_u, lab_v = (u0 + u1) / 2, (v0 + v1) / 2
            if k in ("res", "cap", "diode", "ptc", "pads"):
                ax.text(lab_u + 1.2, lab_v, p, fontsize=6.5, va="center", ha="left", zorder=9, weight="bold",
                        bbox=dict(fc="white", ec="none", alpha=0.75, pad=0.3))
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
                left = d["kind"] == "term" and d.get("face") == "left"
                dx = {"U1": -0.8 if h[0] == 4 else 0.8, "U3": -0.8 if h[0] == 12 else 0.8}.get(part, 0.8)
                if part == "U2":
                    dx = 0.8 if h[0] == 6 else -0.8
                if left:
                    dx = 0.8
                if d["kind"] == "term" and not left:
                    dx = -0.8
                ax.text(u + dx, v, pn, fontsize=5.5, ha="left" if dx > 0 else "right", va="center",
                        zorder=9, color="#111", bbox=dict(fc="white", ec="none", alpha=0.7, pad=0.15))
            elif d["kind"] in ("diode", "ecap") and pn in ("K", "+"):
                ax.text(u + 0.7, v - 0.7, "K" if pn == "K" else "+", fontsize=5.5, color="#a00", zorder=9)
    else:
        # solder joints
        for n, h in pins.items():
            u, v = uv(*h, mirror=True)
            ax.add_patch(Circle((u, v), 0.75, fc="#c0c0c0", ec="#555", lw=0.6, zorder=6))
    # links
    for a, b, side, why in LINKS:
        if (side == "back") == mirror:
            (ua, va), (ub, vb) = uv(*a, mirror), uv(*b, mirror)
            col = "#1060d0" if side == "top" else "#10a050"
            ax.plot([ua, ub], [va, vb], color=col, lw=3.2, solid_capstyle="round", zorder=10, alpha=0.9)
            for (x, y) in ((ua, va), (ub, vb)):
                ax.add_patch(Circle((x, y), 0.7, fc=col, ec="k", lw=0.6, zorder=11))
            ax.text((ua + ub) / 2 + 0.6, (va + vb) / 2 + 0.6, why, fontsize=6, color=col, zorder=12,
                    weight="bold", bbox=dict(fc="white", ec="none", alpha=0.8, pad=0.2))
        elif not mirror:   # back links seen through the board
            (ua, va), (ub, vb) = uv(*a), uv(*b)
            ax.plot([ua, ub], [va, vb], color="#10a050", lw=1.2, ls=":", zorder=10)
    if not mirror:
        ax.annotate("USB-C ↓ bottom opening", xy=uv(7, -1.5), xytext=(18, -9), fontsize=10,
                    arrowprops=dict(arrowstyle="->"), ha="center")
        ax.text(-9, uv(0, 12)[1], "sensor\ncable →", fontsize=10, ha="center", va="center")
        ax.text(BOARD_W + 9, uv(0, 10)[1], "← PSU", fontsize=10, ha="center", va="center")
        ax.text(BOARD_W + 9, uv(0, 3)[1], "← motor", fontsize=10, ha="center", va="center")
        title = ("COMPONENT SIDE (as installed). Blue = wire links on this side, dotted green = wires on the "
                 "copper side.\nGreyed modules sit on female headers; the low parts drawn under them are "
                 "soldered first.")
    else:
        title = ("COPPER SIDE (board flipped left-right: column A is now on the RIGHT). Red X = drill the "
                 "strip out at that hole.\nGreen = insulated wires on the copper side. Grey dots = solder joints.")
    ax.text(BOARD_W / 2, BOARD_H + 4.5, title, ha="center", va="bottom", fontsize=10.5)
    ax.set_xlim(-14, BOARD_W + 14)
    ax.set_ylim(-12, BOARD_H + 9)
    ax.set_aspect("equal")
    ax.axis("off")
    fig.tight_layout()
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, "stripboard_copper.png" if mirror else "stripboard_components.png")
    fig.savefig(path)
    plt.close(fig)
    print(f"  drawing -> {os.path.relpath(path, os.path.dirname(HERE))}")


def tables():
    """Markdown tables for electronics.md: cuts, links, parts with hole names."""
    out = ["| # | Cut the strip at | Separates |", "|---|---|---|"]
    pins = pin_holes()
    at = {h: n for n, h in pins.items()}
    for k, h in enumerate(sorted(CUTS, key=lambda h: (h[1], h[0])), 1):
        c, r = h
        left = next((at[(cc, r)] for cc in range(c - 1, -1, -1) if (cc, r) in at), "edge")
        right = next((at[(cc, r)] for cc in range(c + 1, COLS) if (cc, r) in at), "edge")
        out.append(f"| {k} | {name(h)} | {left} ↔ {right} |")
    out += ["", "| # | Link | Side | From → to |", "|---|---|---|---|"]
    for k, (a, b, side, why) in enumerate(LINKS, 1):
        out.append(f"| {k} | {why} | {'component' if side == 'top' else 'copper (insulated)'} | "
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
