#!/usr/bin/env python3
"""FROZEN: the board layout before the 2026-12-28 re-route (cad/stripboard.py at
commit 307416a), kept because a board was soldered to it. Data and checker only.
Do not edit: it describes a real board. debug_guide.py and schematic.py draw it.
"""
import os
import sys

PITCH = 2.54
MID_GAP = 6.6                   # measured, hole to hole between the two halves
STRIP_GROUPS = [(0, 4), (7, 11), (16, 20), (23, 27)]
BUS_PAIRS = [(5, 6), (12, 13), (14, 15), (21, 22)]
BUS = {c for p in BUS_PAIRS for c in p}
COLS, ROWS = 28, 18


def X(c):
    """Column position in 2.54 mm units, index 0 at 0 (gaps included)."""
    if c <= 4:
        return c
    if c <= 11:
        return c                                   # no gap between strip, centre pair, strip
    if c <= 13:
        return c + 1                               # skipped hole before the inner pair
    return 13 + 1 + MID_GAP / PITCH + (c - 13 - 1) + (1 if c >= 16 else 0)


MARGIN_X = 1.0                  # cut through the middle of each outer gap: 2.54 mm to the holes
MARGIN_Y = 2.5 * PITCH          # mm, below row 0 / above row 17: the cut runs between two rows of
                                # holes, and the mounting holes sit on the unused strips there
BOARD_W = round((X(COLS - 1) + 2 * MARGIN_X) * PITCH, 2)
BOARD_H = round((ROWS - 1) * PITCH + 2 * MARGIN_Y, 2)
OFF_U = MARGIN_X * PITCH
OFF_V = MARGIN_Y
# M2 mounting holes, drilled after cutting, (u, v) in board mm. Below row 0 / above
# row 17, on spare strip rows that carry no net; the bottom-right one sits left of J2.
MOUNT_HOLES = [(2.5, 2.5), (73.5, 2.5), (2.5, BOARD_H - 2.5), (BOARD_W - 2.5, BOARD_H - 2.5)]


def strip_of(c):
    for g in STRIP_GROUPS:
        if g[0] <= c <= g[1]:
            return g
    return None


# --------------------------------------------------------------------------
# Parts. pins: {name: (c, r)}. body: (x0, r0, x1, r1) footprint in X units and
# rows (may be fractional), h: height above the board in mm. "socket": a module
# on female headers; low parts (h <= LOW_MAX) may sit under it. "stand": a part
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


def around(c, r, d=0.4):
    """Body of a part standing on end over hole (c, r)."""
    return (X(c) - d, r - d, X(c) + d, r + d)


PARTS = {
    # modules ---------------------------------------------------------------
    "U1": dict(desc="ESP32-C3 SuperMini, USB-C down, chip side up", kind="module", socket=True,
               pins={**column(3, 0, ESP_L), **column(9, 0, ESP_R)},
               body=(X(3) - 0.55, -1.2, X(9) + 0.55, 7.75), h=12.0),
    "U3": dict(desc="TMC2209 StepStick, EN/VM at the top", kind="module", socket=True,
               pins={**column(18, 1, TMC_LOG), **column(23, 1, TMC_PWR)},
               body=(X(18) - 0.5, 0.5, X(23) + 0.5, 8.5), h=20.0),
    # 21 x 16.7 mm. Top view: IN on the left, OUT on the right, + on top, IN+ level with OUT+.
    # IN+ to OUT+ 7 steps, IN+ to IN- 5 steps, OUT+ to OUT- 6 steps (2.54 mm each).
    # Turned 90 deg anticlockwise: + pins on column I, IN- on line M, OUT- on line N.
    "U2": dict(desc="Buck module turned 90 deg: + pins left, IN at the bottom, OUT on top", kind="module",
               socket=False, pins={"IN+": (8, 9), "IN-": (12, 9), "OUT+": (8, 16), "OUT-": (13, 16)},
               body=(X(8) - 0.29, 8.36, X(13) + 0.29, 16.64), h=6.0),
    # screw terminals, 5.08 mm, wires enter from the board edge --------------
    "J1": dict(desc="PSU 19 V in, 2-pole 5.08 mm", kind="term", face="right",
               pins={"+": (27, 14), "-": (27, 16)}, body=(X(27) - 1.5, 13.0, X(27) + 1.5, 17.0), h=10.0),
    "J2": dict(desc="Motor, 4-pole 5.08 mm", kind="term", face="right",
               pins={"2A": (27, 0), "1B": (27, 2), "1A": (27, 4), "2B": (27, 6)},
               body=(X(27) - 1.5, -1.0, X(27) + 1.5, 7.0), h=10.0),
    "J3": dict(desc="Level sensors, 4-pole 5.08 mm", kind="term", face="left",
               pins={"L": (0, 10), "H": (0, 12), "GND": (0, 14), "5V": (0, 16)},
               body=(X(0) - 1.5, 9.0, X(0) + 1.5, 17.0), h=10.0),
    # power path ------------------------------------------------------------
    "F1": dict(desc="PTC 1.1 A hold, radial 5.08", kind="ptc", pins=two(24, 14, 24, 12),
               body=(X(24) - 0.6, 11.6, X(24) + 0.6, 14.4), h=12.0),
    "D1": dict(desc="1N5819 J1 -> VM, lying along column Z, band (K) down on the VM row", kind="diode",
               pins=two(25, 12, 25, 8, "A", "K"), body=(X(25) - 0.4, 9.0, X(25) + 0.4, 11.0), h=3.0),
    "D2": dict(desc="P6KE24A TVS, standing, body on the GND line, band (K) to VPROT", kind="diode",
               stand=True, pins=two(22, 12, 23, 12, "A", "K"), body=around(22, 12, 0.7), h=9.0),
    "C1": dict(desc="100 uF 35 V low-ESR, 6.3 mm, 2.5 mm pitch, + on the VM row", kind="ecap",
               pins=two(27, 8, 27, 9, "+", "-"), body=(X(27) - 1.24, 7.26, X(27) + 1.24, 9.74), h=12.0),
    # TMC interface (under the ESP32) ---------------------------------------
    "R1": dict(desc="1k, UART TX -> PDN_UART (under U1)", kind="res", pins=two(8, 0, 8, 5),
               body=(X(8) - 0.4, 1.5, X(8) + 0.4, 3.5), h=2.5),
    "R2": dict(desc="10k, EN pull-up to 3V3, diagonal (under U1)", kind="res", pins=two(4, 2, 7, 7),
               body=(4.8, 3.4, 6.2, 5.6), h=2.5),
    # level sensors (output high = dry, low = wet, measured 2026-12-18: no pull-up) --
    "RSL": dict(desc="10k, sensor L series", kind="res", pins=two(2, 10, 2, 7),
                body=(X(2) - 0.4, 7.3, X(2) + 0.4, 9.7), h=2.5),
    "RSH": dict(desc="10k, sensor H series, standing", kind="res", stand=True, pins=two(3, 12, 3, 11),
                body=around(3, 11), h=9.0),
    "RBL": dict(desc="20k, sensor L to GND, standing", kind="res", stand=True, pins=two(1, 7, 1, 8),
                body=around(1, 7), h=9.0),
    "RBH": dict(desc="20k, sensor H to GND, standing", kind="res", stand=True, pins=two(0, 6, 0, 8),
                body=around(0, 6), h=9.0),
    "CL": dict(desc="100 nF, sensor L filter to GND", kind="cap", pins=two(3, 10, 3, 8),
               body=(X(3) - 0.45, 8.2, X(3) + 0.45, 9.8), h=5.0),
    "CH": dict(desc="100 nF, sensor H filter to GND", kind="cap", pins=two(2, 12, 2, 14),
               body=(X(2) - 0.45, 12.2, X(2) + 0.45, 13.8), h=5.0),
    # 5 V jumper: pull the cap to run the ESP32 from USB alone (debugging with the motor live)
    "JP1": dict(desc="2-pin header + jumper cap: +5V -> ESP 5V pin. Remove when USB is plugged in",
                kind="hdr", pins=two(6, 17, 7, 17, "+5V", "ESP"),
                body=(X(6) - 0.5, 16.5, X(7) + 0.5, 17.5), h=8.5),
    # optional panel push button on flying leads (mute alarm / hold 5 s: Wi-Fi portal)
    "SW1": dict(desc="optional push button, 2 wires (IO4 / GND)", kind="pads", pins=two(2, 3, 2, 1),
                body=(X(2) - 0.3, 0.7, X(2) + 0.3, 3.3), h=0.0),
}

# Builder's component table: ref -> (value, type, how it is fitted, what it does).
COMPONENTS = {
    "U1": ("ESP32-C3 SuperMini", "module", "2 × 8-pin female headers, USB-C down", "controller"),
    "U2": ("buck module, set to 5.0 V", "module, 21 × 16.7 mm", "4 male header pins, turned 90°", "19 V → 5 V"),
    "U3": ("TMC2209 StepStick + heatsink", "module", "2 × 8-pin female headers, EN/VM at the top",
           "stepper motor driver"),
    "J1": ("2-pole", "screw terminal 5.08 mm (KF301)", "wire entry to the right edge", "PSU 19 V in"),
    "J2": ("4-pole (or 2 × 2-pole)", "screw terminal 5.08 mm (KF301)", "wire entry to the right edge", "motor"),
    "J3": ("4-pole (or 2 × 2-pole)", "screw terminal 5.08 mm (KF301)", "wire entry to the left edge",
           "level sensors"),
    "F1": ("MF-R110 (1.1 A hold, ≥ 30 V)", "PTC resettable fuse, radial, 5.08 mm", "upright",
           "overcurrent fuse"),
    "D1": ("1N5819", "Schottky diode 1 A 40 V, axial", "flat along column Z, band (K) on Z9",
           "reverse-polarity protection"),
    "D2": ("P6KE24A", "TVS diode, axial", "standing, body on W13, band (K) on X13",
           "surge clamp; trips F1 if the PSU is reversed"),
    "C1": ("100 µF 35 V", "electrolytic, low-ESR, Ø6.3 mm, 2.5 mm pitch", "upright, + (long lead) on AB9",
           "motor supply buffer at the TMC2209"),
    "R1": ("1 kΩ", "¼ W resistor", "flat, under the ESP32", "ESP32 TX → TMC PDN_UART"),
    "R2": ("10 kΩ", "¼ W resistor", "flat on a diagonal, under the ESP32",
           "holds TMC EN high (motor off) while the ESP32 boots"),
    "RSL": ("10 kΩ", "¼ W resistor", "flat", "sensor L series resistor (protects IO0)"),
    "RSH": ("10 kΩ", "¼ W resistor", "standing", "sensor H series resistor (protects IO1)"),
    "RBL": ("20 kΩ (22 kΩ is fine)", "¼ W resistor", "standing", "sensor L to GND: divider, IO0 ≤ 3.3 V"),
    "RBH": ("20 kΩ (22 kΩ is fine)", "¼ W resistor", "standing", "sensor H to GND: divider, IO1 ≤ 3.3 V"),
    "CL": ("100 nF (code 104)", "ceramic capacitor, 5.08 mm, ≥ 16 V", "upright", "sensor L noise filter"),
    "CH": ("100 nF (code 104)", "ceramic capacitor, 5.08 mm, ≥ 16 V", "upright", "sensor H noise filter"),
    "JP1": ("—", "2-pin male header 2.54 mm + jumper cap", "upright",
            "ESP32 5 V jumper: pull it when USB is plugged in"),
    "SW1": ("optional", "panel push button (normally open) on 2 wires", "wires soldered into the pads",
            "short press: silence the alarm; hold 5 s: Wi-Fi setup portal"),
}

# Holes drilled out (the copper ring removed), as (c, r).
CUTS = [
    (26, 2),        # TMC VDD strip | J2 1B pole
]

# Solder bridges on the copper side: (a, b, why). a and b are in one row or one
# column; every hole from a to b is joined (a lead offcut or tinned wire soldered
# across the pads). Bridges hold no hole: a lead may sit in a bridged hole.
BRIDGES = [
    ((4, 1), (5, 1), "ESP GND -> GND line"),
    ((4, 8), (5, 8), "GND row for RBL, RBH, CL"),
    ((4, 14), (5, 14), "J3 GND -> GND line"),
    ((6, 16), (7, 16), "buck OUT+ -> +5V line"),
    ((12, 1), (16, 1), "GND across the middle + TMC DIR (tinned wire)"),
    ((20, 1), (21, 1), "TMC DIR row -> GND line"),
    ((21, 4), (22, 4), "GND lines V <-> W"),
    ((22, 1), (23, 1), "TMC GND"),
    ((22, 7), (23, 7), "TMC GND2"),
    ((22, 9), (23, 9), "C1 - row -> GND"),
    ((22, 16), (23, 16), "J1 - -> GND"),
    ((27, 3), (27, 2), "motor 1B -> J2"),
]

# Wire links: (from, to, side, why). side "top" = insulated wire on the
# component side, "back" = insulated wire on the copper side.
LINKS = [
    ((11, 2), (16, 2), "top", "STEP: IO7 -> TMC STEP"),
    ((11, 5), (16, 5), "top", "PDN_UART: IO10 -> TMC PDN"),
    ((11, 7), (16, 8), "top", "EN: IO21 -> TMC EN"),
    ((24, 5), (24, 0), "top", "motor 2A -> J2"),
    ((4, 16), (6, 16), "top", "J3 5V -> +5V line"),
    ((8, 17), (4, 0), "back", "JP1 -> ESP 5V pin"),
    ((5, 4), (13, 4), "back", "GND: left line -> middle"),
    ((1, 2), (25, 2), "back", "3V3: ESP -> TMC VDD"),
    ((11, 9), (24, 8), "back", "VM -> buck IN+"),
    ((2, 6), (4, 11), "back", "IO1 -> sensor H network"),
]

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
# Pins tied together inside a module (the checker joins them).
INTERNAL = [("U3.GND", "U3.GND2"), ("U2.OUT-", "U2.IN-")]
# Module pins that must stay unconnected (each on a strip of its own).
NC = ["U1.IO2", "U1.IO3", "U1.IO6", "U1.IO8", "U1.IO9", "U1.IO20",
      "U3.CLK", "U3.UART", "U3.MS1", "U3.MS2"]


# --------------------------------------------------------------------------
def col_name(c):
    return chr(65 + c) if c < 26 else "A" + chr(65 + c - 26)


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
    # bus pairs whose two lines carry different nets: the lines must be separate
    split_pairs = []
    for a, b in BUS_PAIRS:
        na, nb = group_net.get(find((a, 0))), group_net.get(find((b, 0)))
        if na and nb and na != nb:
            split_pairs.append(f"{col_name(a)} ({na}) / {col_name(b)} ({nb})")
    for p in set(PARTS) ^ set(COMPONENTS):
        errs.append(f"{p} is in only one of PARTS / COMPONENTS")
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

    def inside(p, q):
        x0, y0, x1, y1 = PARTS[p]["body"]
        return x0 < q[0] < x1 and y0 < q[1] < y1

    solid = [p for p, d in PARTS.items() if not d.get("socket")]
    for n, h in pins.items():
        for p in solid:
            if not n.startswith(p + ".") and inside(p, (X(h[0]), h[1])):
                errs.append(f"{n} at {h} is under the body of {p}")
    for a, b, side, why in LINKS:
        if side != "top":
            continue
        (ax_, ay), (bx_, by) = (X(a[0]), a[1]), (X(b[0]), b[1])
        steps = int(max(abs(bx_ - ax_), abs(by - ay)) * 4) + 1
        pts = [(ax_ + (bx_ - ax_) * k / steps, ay + (by - ay) * k / steps) for k in range(steps + 1)]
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
        for sp in split_pairs:
            print("  note: bus pair", sp, "- its two lines must NOT beep together")
        print("  board check", "PASSED" if not errs else f"FAILED ({len(errs)})")
    return not errs


# --------------------------------------------------------------------------
# Housing interface
# --------------------------------------------------------------------------


if __name__ == "__main__":
    sys.exit(0 if check() else 1)
