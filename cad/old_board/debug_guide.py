#!/usr/bin/env python3
"""Debug guide for the OLD board (layout.py): every drawing carries the net names.

The maps, the beep tests, the short-circuit tests and the "leads of this net" lists
are worked out from the layout data; the texts name pins ({D1.K}) and are filled in
from it too, so a hole cannot be mistyped.

Run:  python3 cad/old_board/debug_guide.py   (about 15 s)
Output: docs/electronics/old_board/debug_guide.pdf, debug/page_NN.png,
        stripboard_components.png, stripboard_copper.png
"""
import glob
import multiprocessing
import os
import re
import subprocess
import textwrap

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Circle, FancyBboxPatch, Rectangle  # noqa: E402

import layout as L  # noqa: E402
import schematic  # noqa: E402
from names import COL, NET, hole  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(os.path.dirname(HERE)), "docs", "electronics", "old_board")
PAGE = (297.0, 210.0)
P = L.PITCH
PINS = L.pin_holes()
OWNER = {m: n for n, ms in L.NETS.items() for m in ms}

NCCOL = "#8c8c8c"


# --------------------------------------------------------------------------
# connectivity, with single joints left out on request
# --------------------------------------------------------------------------
JOINTS = [("bridge", a, b, why) for a, b, why in L.BRIDGES] + \
         [("top wire" if s == "top" else "back wire", a, b, why) for a, b, s, why in L.LINKS]


class Copper:
    """What beeps with the modules out, wires unplugged and the JP1 cap off."""

    def __init__(self, skip=None, joints=True):
        self.p = {(c, r): (c, r) for c in range(L.COLS) for r in range(L.ROWS)}
        cut = set(L.CUTS)
        for r in range(L.ROWS):
            for g0, g1 in L.STRIP_GROUPS:
                for c in range(g0, g1):
                    if not {(c, r), (c + 1, r)} & cut:
                        self.join((c, r), (c + 1, r))
        for c in L.BUS:
            for r in range(L.ROWS - 1):
                self.join((c, r), (c, r + 1))
        if joints:
            for k, (kind, a, b, _) in enumerate(JOINTS):
                if k != skip:
                    hs = L.run(a, b) if kind == "bridge" else [a, b]
                    for h in hs[1:]:
                        self.join(hs[0], h)

    def find(self, h):
        while self.p[h] != h:
            h = self.p[h]
        return h

    def join(self, a, b):
        self.p[self.find(a)] = self.find(b)

    def beep(self, a, b):
        return self.find(a) == self.find(b)


FULL = Copper()
BARE = Copper(joints=False)
NET_AT = {FULL.find(PINS[m]): n for m, n in OWNER.items()}
NC_AT = {FULL.find(PINS[m]): m for m in L.NC}
AT = {h: m for m, h in PINS.items()}                      # hole -> part.pin
WIRE_END = {h for _, a, b, _ in [j for j in JOINTS if j[0] != "bridge"] for h in (a, b)}
CUT = set(L.CUTS)


def net_of(h):
    return None if h in CUT else NET_AT.get(FULL.find(h))


def pieces():
    """Bare copper pieces: [holes], strips split by the cut, and rails."""
    d = {}
    for c in range(L.COLS):
        for r in range(L.ROWS):
            if (c, r) not in CUT:
                d.setdefault(BARE.find((c, r)), []).append((c, r))
    return [sorted(v) for v in d.values()]


# every lead of a net really is on that net, and each joint matters
for n, ms in L.NETS.items():
    assert len({FULL.find(PINS[m]) for m in ms}) == 1, n


def fill(s):
    """{D1.K} -> its hole; [VM] stays readable as the net name."""
    return re.sub(r"\{([^}]+)\}", lambda m: hole(PINS[m[1]]), s)


# --------------------------------------------------------------------------
# board drawing, in board mm
# --------------------------------------------------------------------------
class Board:
    def __init__(self, ax, mirror, fs=1.0, focus=None):
        """mirror: copper side, turned over left to right. focus: only these nets in colour."""
        self.ax, self.m, self.fs, self.focus = ax, mirror, fs, focus
        ax.set_xlim(-6.0, L.BOARD_W + 6.0)
        ax.set_ylim(-2.6, L.BOARD_H + 2.6)
        ax.set_aspect("equal")
        ax.axis("off")
        self.draw()

    def on(self, net):
        return net is not None and (self.focus is None or net in self.focus)

    def xy(self, x, r):
        u = L.OFF_U + x * P
        return (L.BOARD_W - u if self.m else u), L.OFF_V + r * P

    def h(self, h):
        return self.xy(L.X(h[0]), h[1])

    def rect(self, b, **k):
        (u0, v0), (u1, v1) = self.xy(b[0], b[1]), self.xy(b[2], b[3])
        self.ax.add_patch(Rectangle((min(u0, u1), v0), abs(u1 - u0), v1 - v0, **k))

    def tag(self, xy, s, col, size=5.6, z=40, rot=0):
        self.ax.text(xy[0], xy[1], s, ha="center", va="center", fontsize=size * self.fs, weight="bold", color="white",
                     rotation=rot, zorder=z, bbox=dict(boxstyle="round,pad=0.16", fc=col, ec="white", lw=0.4))

    def draw(self):
        ax, m, fs = self.ax, self.m, self.fs
        ax.add_patch(FancyBboxPatch((0, 0), L.BOARD_W, L.BOARD_H, boxstyle="round,pad=0,rounding_size=0.6",
                                    fc="#f6efdd" if not m else "#f0e0cb", ec="#8a7a4a", lw=1.1, zorder=0))
        cu = "#e9dcbb" if not m else "#dfb88f"
        k = 0.98 / P
        for piece in pieces():
            (c0, r0), (c1, r1) = piece[0], piece[-1]
            net = net_of(piece[0])
            on = self.on(net)
            self.rect((L.X(c0) - k, r0 - k, L.X(c1) + k, r1 + k), fc=COL[net] if on else cu,
                      alpha=0.33 if on else 1, ec="none", zorder=1)
        for c in range(L.COLS):
            for r in range(L.ROWS):
                ax.add_patch(Circle(self.h((c, r)), 0.32, fc="#8d7a4c", ec="none", zorder=2))
            u, _ = self.h((c, 0))
            for v in (-1.4, L.BOARD_H + 1.4):
                ax.text(u, v, L.col_name(c), ha="center", va="center", fontsize=6.2 * fs, color="#333")
        for r in range(L.ROWS):
            for u in (-2.7, L.BOARD_W + 2.7):
                ax.text(u, L.OFF_V + r * P, str(r + 1), ha="center", va="center", fontsize=6.2 * fs, color="#333")
        for u, v in L.MOUNT_HOLES:
            ax.add_patch(Circle((L.BOARD_W - u if m else u, v), 1.0, fc="white", ec="#777", lw=0.7, zorder=2))
        for c, r in CUT:
            u, v = self.h((c, r))
            if self.focus is None or {"3V3", "M1B"} & set(self.focus):
                ax.add_patch(Circle((u, v), 0.95, fc="white", ec="#d00000", lw=1.0 * fs, zorder=22))
                ax.text(u, v, "CUT", ha="center", va="center", fontsize=3.9 * fs, color="#d00000", weight="bold", zorder=23)
        if not m:
            for p in L.PARTS:
                self.body(p)
        for j in JOINTS:
            self.joint(*j)
        for name, h in PINS.items():
            self.pad(h, name)
        for h in WIRE_END:
            self.pad(h, "wire")
        self.net_tags()

    def body(self, p):
        d = L.PARTS[p]
        if d["kind"] == "pads":
            return
        x0, y0, x1, y1 = d["body"]
        on = any(self.on(OWNER.get(f"{p}.{n}")) for n in d["pins"])
        fc = {"module": "#50505a", "term": "#3a8a3a", "hdr": "#222"}.get(d["kind"], "#b08a50")
        kw = dict(fc=fc if on else "#cccccc", alpha=0.16 if d["kind"] in ("module", "term") else 0.45, ec="none", zorder=3)
        if d.get("stand") or d["kind"] == "ecap":
            self.ax.add_patch(Circle(self.xy((x0 + x1) / 2, (y0 + y1) / 2), (x1 - x0) / 2 * P, **kw))
        else:
            self.rect(d["body"], **kw)
        self.rect(d["body"], fc="none", ec=fc if on else "#bbb", lw=0.7, ls="--" if d.get("socket") else "-", zorder=4) \
            if d["kind"] in ("module", "term") else None
        hs = list(d["pins"].values())
        if len(hs) == 2 and d["kind"] not in ("term", "hdr"):
            (ua, va), (ub, vb) = self.h(hs[0]), self.h(hs[1])
            self.ax.plot([ua, ub], [va, vb], color="#777" if on else "#ccc", lw=1.4 * self.fs, zorder=4)
        if d["kind"] == "module":
            label = {"U1": "U1  ESP32-C3\nUSB-C this end ↓", "U2": "U2  buck\n19 V → 5 V", "U3": "U3  TMC2209"}[p]
            u, v = self.xy((x0 + x1) / 2, {"U1": 3.0, "U2": 12.5, "U3": 5.0}[p])
            if p == "U3":
                u, v = self.xy(L.X(19), 0)
            if p == "U1":
                u, v = self.xy(L.X(5) + 0.5, -0.75)
                label = "U1 ESP32-C3, USB-C this end ↓"
            self.ax.text(u, v, label, ha="center", va="center", fontsize=6.4 * self.fs, color="#444" if on else "#aaa",
                         weight="bold", zorder=5)
        if d["kind"] == "term":
            u, _ = self.xy((x0 + x1) / 2, 0)
            s = 1 if u > L.BOARD_W / 2 else -1
            self.ax.text(L.BOARD_W * (s > 0) + s * 4.8, self.xy(0, (y0 + y1) / 2)[1],
                         {"J1": "J1  PSU 19 V", "J2": "J2  motor", "J3": "J3  level sensors"}[p], rotation=-90 * s,
                         ha="center", va="center", fontsize=6.6 * self.fs, weight="bold", color="#2b6b2b" if on else "#aaa")

    def joint(self, kind, a, b, why):
        net = net_of(a)
        on = self.on(net)
        if not on and self.focus is not None:
            return
        (ua, va), (ub, vb) = self.h(a), self.h(b)
        here = (kind == "top wire") != self.m               # on the side being drawn
        col = COL[net]
        if kind == "bridge":
            if here:
                self.ax.plot([ua, ub], [va, vb], color="white", lw=6.4 * self.fs, solid_capstyle="round", zorder=11)
                self.ax.plot([ua, ub], [va, vb], color=col, lw=4.8 * self.fs, solid_capstyle="round", zorder=12)
            else:
                self.ax.plot([ua, ub], [va, vb], color=col, lw=1.6 * self.fs, ls=(0, (1, 1)), zorder=12)
            return
        if here:
            self.ax.plot([ua, ub], [va, vb], color="white", lw=3.4 * self.fs, zorder=13)
            self.ax.plot([ua, ub], [va, vb], color=col, lw=2.2 * self.fs, zorder=14)
        else:
            self.ax.plot([ua, ub], [va, vb], color=col, lw=1.0 * self.fs, ls=(0, (4, 2)), zorder=9, alpha=0.8)

    def pad(self, h, name):
        net = net_of(h)
        on = self.on(net)
        if not on and self.focus is not None:
            self.ax.add_patch(Circle(self.h(h), 0.6, fc="#c9c9c9", ec="none", zorder=6))
            return
        col = COL[net] if net else NCCOL
        u, v = self.h(h)
        self.ax.add_patch(Circle((u, v), 1.14, fc="white", ec=col, lw=1.3 * self.fs, zorder=20))
        if self.focus is not None:                          # net pages: the hole name
            s = hole(h)
            self.ax.text(u, v, s, ha="center", va="center", fontsize=(4.5 if len(s) < 4 else 3.7) * self.fs, weight="bold", zorder=21)
            return
        a, _, b = name.partition(".")
        if b:
            self.ax.text(u, v + 0.42, a, ha="center", va="center", fontsize=4.0 * self.fs, color="#444", zorder=21)
            self.ax.text(u, v - 0.36, {"GND2": "GND"}.get(b, b), ha="center", va="center", weight="bold", zorder=21,
                         fontsize=(4.7 if len(b) < 4 else 4.0) * self.fs)
        else:
            self.ax.text(u, v, "wire", ha="center", va="center", fontsize=4.2 * self.fs, zorder=21)

    def net_tags(self):
        busy = set(PINS.values()) | WIRE_END | CUT
        for piece in pieces():
            net = net_of(piece[0])
            nc = NC_AT.get(FULL.find(piece[0]))
            if not self.on(net) and not (self.focus is None and nc):
                continue
            text, col = (NET[net], COL[net]) if net else ("n.c.", NCCOL)
            c0 = piece[0][0]
            if c0 in L.BUS:
                for r in self.rail_rows(c0):
                    self.tag(self.h((c0, r)), text, col, size=5.2, rot=90)
                u, _ = self.h((c0, 0))
                continue
            free = [h for h in piece if h not in busy]
            runs, cur = [], []
            for h in piece + [None]:
                if h in free:
                    cur.append(h)
                elif cur:
                    runs.append(cur)
                    cur = []
            if not runs:
                continue                                     # M1B's single pad AB-3: named on its row 4 strip
            best = max(runs, key=len)
            (ua, v), (ub, _) = self.h(best[0]), self.h(best[-1])
            room = len(best) * P + (0.2 if best[0] != piece[0] and best[-1] != piece[-1] else 1.0)
            wide = lambda s: s * (0.122 * len(text) + 0.075)  # noqa: E731   board mm at size s
            size = max(4.0, min(5.6, room / wide(1)))
            u = (ua + ub) / 2
            over = (wide(size) - room) / 2 + (0.4 if room % P > 0.5 else 0)
            if over > 0:                                    # an end cell: let it stick out, away from the pads
                out = -1 if best[0] == piece[0] else 1 if best[-1] == piece[-1] else 0
                u += (-out if self.m else out) * over
            self.tag((u, v), text, col, size=size)

    def rail_rows(self, c):
        """Rows where a rail's name fits, away from its pads, bridges and crossing wires."""
        want = (0.2, 7.5, 14.0) if c in (12, 13, 14, 15) else (0.0, 6.2, 12.0, 15.6)
        if c == 5:
            want = (5.5, 10.4, 12.6, 16.6)
        if c == 6:
            want = (2.6, 9.0, 13.0)
        if c in (21, 22):
            want = (2.6, 6.0, 14.5) if c == 22 else (2.6, 10.5, 14.5)
        return want


# --------------------------------------------------------------------------
# page helpers
# --------------------------------------------------------------------------
class Page:
    def __init__(self, n, title, sub=""):
        self.n = n
        self.fig = plt.figure(figsize=(PAGE[0] / 25.4, PAGE[1] / 25.4))
        self.t(10, 203, title, fontsize=15, weight="bold")
        if sub:
            self.t(10, 195.4, sub, fontsize=8.6, color="#333")
        self.t(287, 203, f"old board · {n}", fontsize=9, ha="right", color="#777")

    def t(self, x, y, s, **k):
        k.setdefault("va", "top")
        k.setdefault("fontsize", 8.4)
        return self.fig.text(x / PAGE[0], y / PAGE[1], s, **k)

    def axes(self, x, y, w, h):
        return self.fig.add_axes((x / PAGE[0], y / PAGE[1], w / PAGE[0], h / PAGE[1]))

    def para(self, x, y, items, width, fs=8.4):
        for s in items:
            head = s.startswith("#")
            for ln in textwrap.wrap(fill(s.lstrip("# ")), width - (10 if head and width < 70 else 0), subsequent_indent="   " if s[:1] in "•☐" else ""):
                self.t(x, y, ln, fontsize=fs + (1 if head else 0), weight="bold" if head else "normal")
                y -= fs * 0.46
            y -= 0.6 if head else 1.3
        return y

    def table(self, x, y, widths, head, rows, fs=7.2, rh=4.6, netcols=(), bold=()):
        """rows: tuples of strings; a row that is a plain string is a section heading. Returns y below."""
        ax = self.axes(0, 0, *PAGE)
        ax.set_xlim(0, PAGE[0])
        ax.set_ylim(0, PAGE[1])
        ax.axis("off")
        total, back = sum(widths), {v: k for k, v in NET.items()}
        for k, row in enumerate([head] + rows):
            if isinstance(row, str):
                ax.add_patch(Rectangle((x, y - rh), total, rh, fc="#dfe3ea", ec="none"))
                ax.text(x + 1.2, y - rh / 2, fill(row), fontsize=fs + 0.3, weight="bold", va="center")
                y -= rh
                continue
            cells = [fill(str(c)).split("\n") for c in row]
            hgt = rh + (max(len(c) for c in cells) - 1) * fs * 0.43
            ax.add_patch(Rectangle((x, y - hgt), total, hgt, fc="#33373f" if k == 0 else ("#f6f7f9" if k % 2 else "white"), ec="none"))
            cx = x
            for j, (w, c) in enumerate(zip(widths, cells)):
                s = "\n".join(c)
                if k and j in netcols and s in back:
                    ax.text(cx + 1.2, y - hgt / 2, s, fontsize=fs - 0.3, weight="bold", color="white", va="center",
                            bbox=dict(boxstyle="round,pad=0.15", fc=COL[back[s]], ec="none"))
                else:
                    ax.text(cx + 1.2, y - hgt / 2, s, fontsize=fs, va="center", linespacing=1.15,
                            color="white" if k == 0 else "#111", weight="bold" if k == 0 or j in bold else "normal")
                cx += w
            ax.plot([x, x + total], [y - hgt] * 2, color="#c8ccd2", lw=0.4)
            y -= hgt
        assert y > 5, f"page {self.n}: table runs off the page ({y:.0f} mm)"
        return y

    def done(self):
        d = os.path.join(OUT, "debug")
        self.fig.savefig(os.path.join(d, f"page_{self.n:02d}.pdf"), metadata={"CreationDate": None})
        self.fig.savefig(os.path.join(d, f"page_{self.n:02d}.png"), dpi=150)
        plt.close(self.fig)


# --------------------------------------------------------------------------
# worked-out tests
# --------------------------------------------------------------------------
def rank(h):
    """Best places to probe first: screw terminals, JP1, soldered parts, sockets, bare copper, wire ends."""
    p = AT.get(h, "").split(".")[0]
    return 0 if p in ("J1", "J2", "J3", "JP1") else 1 if p and p not in ("U1", "U3") else 2 if p else 4 if h in WIRE_END else 3


def lead(h):
    if h in AT:
        return f"{hole(h)}  ({AT[h].replace('.', ' ').replace('GND2', 'GND')})"
    return f"{hole(h)}  ({'wire end' if h in WIRE_END else 'bare rail' if h[0] in L.BUS else 'bare strip'})"


def joint_tests():
    """For each bridge and wire: a probe point on the copper piece at each end, so that this
    joint alone lies between the probes."""
    rows = []
    bridged = {h for k, a, b, _ in JOINTS if k == "bridge" for h in L.run(a, b)}
    for k, (kind, a, b, why) in enumerate(JOINTS):
        only = Copper(joints=False)
        for h in L.run(a, b) if kind == "bridge" else [b]:
            only.join(a, h)
        ends = []
        for e in (a, b):
            cand = [h for piece in pieces() if e in piece for h in piece if h not in (a, b)] or [e]
            ends.append(min(cand, key=lambda q: (rank(q), q in bridged, abs(q[0] - e[0]) + abs(q[1] - e[1]) < 3,
                                                 abs(q[0] - e[0]) + abs(q[1] - e[1]))))
        pa, pb = ends
        assert only.beep(pa, pb) and not Copper(skip=k).beep(pa, pb) and not BARE.beep(pa, pb), why
        rows.append((kind, a, b, NET[net_of(a)], pa, pb))
    return rows


def short_tests():
    """Pairs of different nets on neighbouring copper: {(net, net): [where]}."""
    ps = pieces()
    who = {h: k for k, piece in enumerate(ps) for h in piece}
    name = lambda h: net_of(h) or (NC_AT.get(FULL.find(h)) and "nc:" + NC_AT[FULL.find(h)])  # noqa: E731
    out = {}
    for (c, r), k in who.items():
        for q in ((c, r + 1), (c + 1, r)):
            if q not in who or who[q] == k or L.X(q[0]) - L.X(c) > 1.01:
                continue
            a, b = name((c, r)), name(q)
            if a and b and a != b and not (a.startswith("nc:") and b.startswith("nc:")):
                out.setdefault(tuple(sorted((a, b))), []).append(((c, r), q))
    return out


def crossings():
    """Pads of another net that each copper-side wire passes over, if it runs straight."""
    out = []
    for kind, a, b, why in JOINTS:
        if kind != "back wire":
            continue
        (x0, y0), (x1, y1) = (L.X(a[0]), a[1]), (L.X(b[0]), b[1])
        n2 = (x1 - x0) ** 2 + (y1 - y0) ** 2
        hit = []
        for h in list(PINS.values()) + sorted(WIRE_END):
            if h in (a, b) or net_of(h) == net_of(a):
                continue
            x, y = L.X(h[0]), h[1]
            t = max(0, min(1, ((x - x0) * (x1 - x0) + (y - y0) * (y1 - y0)) / n2))
            if ((x - x0 - t * (x1 - x0)) ** 2 + (y - y0 - t * (y1 - y0)) ** 2) ** 0.5 < 0.6:
                hit.append(h)
        out.append((a, b, NET[net_of(a)], sorted(hit)))
    return out


# --------------------------------------------------------------------------
# pages
# --------------------------------------------------------------------------
VOLTS = {   # net -> (what it is, expected voltage against GND)
    "GND": ("0 V, the reference for every measurement", "0 V"),
    "J1+": ("PSU +, before the fuse F1", "19 V"),
    "VPROT": ("after the fuse F1, before the diode D1", "19 V"),
    "VM": ("motor supply and buck input, after D1", "18.6–18.9 V"),
    "+5V": ("buck output, sensor supply", "4.9–5.1 V"),
    "5V_ESP": ("after JP1, the ESP32's 5V pin", "5 V, cap on; 0 V, cap off"),
    "3V3": ("made by the ESP32, feeds the TMC logic", "3.2–3.4 V, ESP32 running"),
    "STEP": ("ESP32 IO7 → TMC STEP", "0 V stopped, pulses running"),
    "EN": ("ESP32 IO21 → TMC EN, pulled up by R2", "3.3 V stopped, 0 V running"),
    "TX": ("ESP32 IO5 → R1", "≈ 3.3 V idle"),
    "PDN": ("R1 → TMC PDN, and back to ESP32 IO10", "≈ 3.3 V idle"),
    "M1A": ("motor coil A", "up to VM; use the meter only for shorts"),
    "M1B": ("motor coil A", "as M1A"),
    "M2A": ("motor coil B", "as M1A"),
    "M2B": ("motor coil B", "as M1A"),
    "OUT_L": ("low sensor's output wire", "≈ 5 V dry, ≈ 0 V wet"),
    "OUT_H": ("high sensor's output wire", "≈ 5 V dry, ≈ 0 V wet"),
    "LVL_L": ("low sensor, divided, at ESP32 IO0", "≈ 3.3 V dry, ≈ 0 V wet"),
    "LVL_H": ("high sensor, divided, at ESP32 IO1", "≈ 3.3 V dry, ≈ 0 V wet"),
    "BTN": ("optional button at ESP32 IO4", "≈ 3.3 V, 0 V pressed"),
}


def p_start(n):
    pg = Page(n, "Debugging the old board", "For the board soldered to the layout from before 2026-12-28 (buck IN+ in hole "
              + hole(PINS["U2.IN+"]) + "). Do not use the new soldering guide with it: its holes have other numbers.")
    y = pg.para(10, 186, [
        "# How to read this",
        "• Holes have a dash: D-1 is a hole. Parts do not: D1 is the diode. (This board has both.)",
        "• A net is everything that must be connected together. Its name is printed on every strip and rail that "
        "belongs to it, in the same colour on every page and on the schematic (page 15).",
        "• Row 1 is at the bottom, by the USB-C. The copper side is drawn as you see it after turning the board over "
        "left to right, so column A is on the right there.",
        "# Work in this order",
        "☐ 1. Look (page 4): wrong hole, missing joint, solder between strips, damaged insulation.",
        "☐ 2. Power off: every joint beeps (page 4).",
        "☐ 3. Power off: nothing beeps that should not (page 5).",
        "☐ 4. Power off: part values and directions (page 6).",
        "☐ 5. Power on in stages, one module at a time (page 7).",
        "☐ 6. Let the firmware test the board (page 8).",
        "Something fails? Go to that net's page (9–14): only that net is drawn. Or start from the symptom (page 8).",
        "# Rules",
        "• Unplug the 19 V before touching solder, a module or the motor. A motor plugged or unplugged live kills the TMC2209.",
        "• USB plugged in: JP1 cap off. Running from the PSU alone: JP1 cap on.",
        "• The buck must read 5 V before the ESP32 goes into its socket.",
        "• Stop at the first wrong reading. Fix it before the next stage.",
    ], 82)
    pg.t(150, 186, "The 20 nets", fontsize=9.4, weight="bold")
    pg.table(150, 181, (21, 63, 53), ("Net", "What it is", "Voltage against GND"),
             [(NET[k], a, b) for k, (a, b) in VOLTS.items()], netcols=(0,), fs=7.0, rh=6.3)
    pg.t(150, 45, "To measure a voltage: black probe on GND (screw J1 −), red probe on the net.", fontsize=7.6, color="#333")
    pg.done()


def legend(pg, x, y, mirror):
    pg.t(x, y, "Nets", fontsize=9, weight="bold")
    y -= 7
    for k in L.NETS:
        pg.t(x + 1, y, NET[k], fontsize=6.6, weight="bold", color="white",
             bbox=dict(boxstyle="round,pad=0.2", fc=COL[k], ec="none"))
        y -= 5.4
    pg.t(x + 1, y, "n.c.", fontsize=6.6, weight="bold", color="white", bbox=dict(boxstyle="round,pad=0.2", fc=NCCOL, ec="none"))
    pg.t(x + 11, y, "pin left open", fontsize=6.6)
    y -= 8
    lines = ["Thick bar = solder bridge", "Solid line = wire on this side", "Dashed = wire on the other side"] if mirror else \
        ["Solid line = wire on this side", "Dashed = wire on the copper side", "Dotted = solder bridge below"]
    for s in lines + ["Circle = solder joint:", "part above, pin below", "Plain tan strip = unused"]:
        pg.t(x, y, s, fontsize=6.9, color="#333")
        y -= 4.2


def p_map(n, mirror):
    pg = Page(n, "Copper side, by net" if mirror else "Component side, by net",
              "Turned over left to right: column A is on the right. This is the side to probe with the power off."
              if mirror else "As installed. Every hole on a coloured strip or rail is the same point electrically.")
    Board(pg.axes(2, 6, 246, 184), mirror, fs=1.28)
    legend(pg, 251, 187, mirror)
    out = os.path.join(OUT, "stripboard_copper.png" if mirror else "stripboard_components.png")
    pg.fig.savefig(out, dpi=200)
    pg.done()


def p_joints(n):
    pg = Page(n, "Look, then beep every joint", "Power off. Modules out of the sockets, JP1 cap off, nothing in J1, J2, J3. "
              "Touch the tip of the lead, not the copper, so the solder joint is tested too. “Bare”: touch the copper.")
    pg.t(10, 188, "Each row must BEEP. Silent = this joint is open.", fontsize=9, weight="bold")
    rows, last = [], None
    head = {"bridge": "Solder bridges, copper side", "top wire": "Wires on the component side", "back wire": "Wires on the copper side"}
    for kind, a, b, net, pa, pb in joint_tests():
        if kind != last:
            rows.append(head[kind])
            last = kind
        rows.append(("☐", f"{hole(a)} to {hole(b)}", net, lead(pa), lead(pb)))
    pg.table(10, 183, (6, 26, 23, 42, 42), ("", "Joint tested", "Net", "Probe 1", "Probe 2"), rows, netcols=(2,), bold=(1,),
             fs=7.0, rh=5.9)
    y = pg.para(156, 188, ["# Look first, copper side up",
                           "☐ Each solder bridge covers both pads. The long one, M-2 to Q-2, is soldered at both ends and crosses "
                           "the middle gap.",
                           "☐ The copper ring at AA-3 is gone.",
                           "☐ No solder or whisker between neighbouring strips, or between a strip's end and the rail beside it.",
                           "☐ Rails F and G run side by side with GND and +5V: nothing between them.",
                           "☐ No dull, cracked or ball-shaped joints. Reheat them with a little fresh solder.",
                           "# Copper-side wires",
                           "If they run straight, they pass over these joints of other nets. The insulation must be whole there:"], 82)
    pg.table(156, y - 1, (25, 21, 85), ("Wire", "Net", "Passes over"),
             [(f"{hole(a)} to {hole(b)}", net, "\n".join(textwrap.wrap(", ".join(hole(h) for h in hs) or "none", 56)))
              for a, b, net, hs in crossings()], netcols=(1,), bold=(0,), fs=7.0, rh=5.6)
    pg.done()


def p_shorts(n):
    pg = Page(n, "Nothing else may beep", "Same state as page 4: power off, modules out, JP1 cap off, terminals empty. These are all the pairs "
              "of nets whose copper lies side by side, so a solder whisker can join them.")
    danger = {"J1+", "VPROT", "VM", "+5V", "5V_ESP", "3V3"}
    items = []
    for (a, b), where in short_tests().items():
        if {a, b} == {"J1+", "VPROT"}:
            continue
        real = [x for x in (a, b) if not x.startswith("nc:")]
        bad = len(real) == 2 and bool(danger & set(real))
        strips = []
        for p, q in where:
            if p[0] == q[0]:
                s = f"rows {p[1] + 1}/{q[1] + 1}, {'left' if p[0] < 5 else 'mid-left' if p[0] < 12 else 'mid-right' if p[0] < 21 else 'right'} strips"
            else:
                s = f"{hole(p)} / {hole(q)}"
            if s not in strips:
                strips.append(s)
        s = ", ".join(strips[:2]) + (f" +{len(strips) - 2}" if len(strips) > 2 else "")

        if {a, b} == {"3V3", "M1B"}:
            s = "the drilled hole AA-3; " + s

        def probe(x, side):
            if x.startswith("nc:"):
                return hole(PINS[x[3:]])
            hs = [PINS[m] for m in L.NETS[x]]
            near = [w[side] if (net_of(w[side]) == x) else w[1 - side] for w in where]
            return hole(min(hs, key=lambda h: min(abs(h[0] - w[0]) + abs(h[1] - w[1]) for w in near)))
        # sort key: supplies first
        items.append((0 if bad else 1 if len(real) == 2 else 2, a, b, probe(a, 0), probe(b, 1), s))
    items.sort(key=lambda i: (i[0], i[1], i[2]))
    nm = lambda x: NET.get(x, x[3:].replace(".", " "))  # noqa: E731
    rows = [("☐", nm(a), nm(b), f"{pa} – {pb}", s, k) for k, a, b, pa, pb, s in items]
    heads = {0: "Supplies: a short here does damage", 1: "Signals", 2: "Open pins (n.c.): a short here upsets the ESP32 or the TMC2209"}
    flat, last = [], None
    for r in rows:
        if r[5] != last:
            flat.append(heads[r[5]])
            last = r[5]
        flat.append(r[:5])
    half = (len(flat) + 1) // 2
    w, hd = (5, 21, 21, 25, 64), ("", "Net", "Net", "Probe", "If it beeps, look between")
    y1 = pg.table(9, 187, w, hd, flat[:half], netcols=(1, 2), fs=6.5, rh=5.2)
    y2 = pg.table(151, 187, w, hd, flat[half:], netcols=(1, 2), fs=6.5, rh=5.2)
    pg.para(10, min(y1, y2) - 3, [
        "A short beep that stops is a capacitor charging: hold the probes until it settles. " + "19V_IN and 19V_FUSE do beep "
        "together, through the fuse F1; that is right. Also check the three supplies far apart: VM ({D1.K}) – GND ({J1.-}), "
        "+5V ({JP1.+5V}) – GND ({J1.-}), VM ({D1.K}) – +5V ({JP1.+5V}): no steady beep.",
    ], 190, fs=7.8)
    pg.done()


def p_values(n):
    pg = Page(n, "Part values and directions", "Power off, modules out, JP1 cap off, terminals empty. Probe the leads named here. "
              "Wrong reading: lift one lead and measure the part alone.")
    def row(ref, value, a, b, want, bad):
        na, nb = OWNER[f"{ref}.{a}"], OWNER[f"{ref}.{b}"]
        return ("☐", ref, value, NET[na], f"{{{ref}.{a}}}", NET[nb], f"{{{ref}.{b}}}", want, bad)
    rows = [
        "Resistance (Ω)",
        row("R1", "1 k", "1", "2", "0.95–1.05 k", "under U1; wrong value or open: no UART"),
        row("R2", "10 k", "1", "2", "9.5–10.5 k", "under U1; open: motor may start while the ESP32 boots"),
        row("RSL", "10 k", "1", "2", "9.5–10.5 k", "0 Ω would put 5 V on ESP32 IO0"),
        row("RSH", "10 k", "1", "2", "9.5–10.5 k", "0 Ω would put 5 V on ESP32 IO1"),
        row("RBL", "20 k or 22 k", "1", "2", "19–23 k", "open: IO0 sees 5 V when dry"),
        row("RBH", "20 k or 22 k", "1", "2", "19–23 k", "open: IO1 sees 5 V when dry"),
        row("F1", "PTC 1.1 A", "1", "2", "below 1 Ω", "high: tripped (let it cool) or a bad joint"),
        "Diode mode: red probe on the first hole, black on the second. Then swap them.",
        row("D1", "1N5819", "A", "K", "0.15–0.35 V; swapped: rises, or OL", "reads the other way round: D1 is reversed, no VM"),
        row("D2", "P6KE24A", "A", "K", "0.5–0.8 V; swapped: rises, or OL", "reads the other way round: D2 is reversed, shorts the 19 V"),
        "Capacitors: no steady beep in continuity mode",
        row("C1", "100 µF", "+", "-", "climbs, never settles near 0 Ω", "check the stripe (−) is at {C1.-}"),
        row("CL", "100 nF", "1", "2", "≈ 30 k in ohms (RSL + RBL)", "0 Ω: sensor L always reads wet"),
        row("CH", "100 nF", "1", "2", "≈ 30 k in ohms (RSH + RBH)", "0 Ω: sensor H always reads wet"),
    ]
    y = pg.table(10, 187, (6, 13, 24, 22, 16, 22, 16, 58, 97),
                 ("", "Part", "Value", "Net", "Hole", "Net", "Hole", "Good", "If not"), rows, netcols=(3, 5), bold=(1, 4, 6), fs=7.4, rh=6.3)
    pg.para(10, y - 6, ["# Module direction, before plugging anything in",
                        "☐ ESP32 (U1): USB-C towards row 1, chip side up. Its 5V pin goes into {U1.5V}, 3V3 into {U1.3V3}, IO21 into {U1.IO21}.",
                        "☐ TMC2209 (U3): EN and VM at the top. EN goes into {U3.EN}, VM into {U3.VM}, DIR into {U3.DIR}. "
                        "Turned around, it gets 19 V on a logic pin and dies.",
                        "☐ Buck (U2): IN+ in {U2.IN+}, IN− in {U2.IN-}, OUT+ in {U2.OUT+}, OUT− in {U2.OUT-}.",
                        "☐ Motor on J2, from the bottom: 2A ({J2.2A}), 1B ({J2.1B}), 1A ({J2.1A}), 2B ({J2.2B}). "
                        "Coil A (black + green) on the middle two, coil B (red + blue) on the outer two; about 2.5 Ω inside each coil."], 165)
    pg.done()


def p_power(n):
    pg = Page(n, "Power on in stages", "Black probe on GND (screw J1 −) all the time. Switch the 19 V off between stages. "
              "Smoke, heat or a wrong reading: 19 V off, go to that net's page.")
    rows = [
        "A   Modules out, JP1 cap off, motor and sensors not connected. 19 V on.",
        ("☐", "19V_IN", "screw J1 +  ({J1.+})", "19 V", "PSU, its plug, or + and − swapped (reads negative)"),
        ("☐", "19V_FUSE", "D1, lead without band  ({D1.A})", "same as 19V_IN", "F1 tripped or open; near 0 V and F1 hot: D2 reversed, or 19 V – GND short"),
        ("☐", "VM", "D1, band side  ({D1.K})", "0.1–0.4 V less", "D1 reversed or open"),
        ("☐", "VM", "U3 socket, VM  ({U3.VM})", "same as D1 band side", "joint at the socket"),
        ("☐", "VM", "buck IN+  ({U2.IN+})", "same as D1 band side", "back wire L-10 to Y-9"),
        ("☐", "+5V", "JP1, left pin  ({JP1.+5V})", "4.9–5.1 V", "turn the buck's trimpot; stuck at 0 V: buck or bridge G-17 to H-17"),
        ("☐", "+5V", "screw J3 5V  ({J3.5V})", "same as JP1", "top wire E-17 to G-17"),
        ("☐", "5V_ESP", "U1 socket, 5V  ({U1.5V})", "0 V", "JP1 pins shorted, or solder between rows 17 and 18"),
        "B   19 V off, JP1 cap on, 19 V on.",
        ("☐", "5V_ESP", "U1 socket, 5V  ({U1.5V})", "4.9–5.1 V", "JP1 cap, or back wire I-18 to E-1"),
        ("☐", "3V3", "U1 socket, 3V3  ({U1.3V3})", "0 V", "short from another supply: do not fit the ESP32"),
        ("☐", "—", "all other U1 and U3 socket holes, except VM", "0 V", "short to a supply: do not fit the module"),
        "C   19 V off, ESP32 into its socket, 19 V on. TMC2209 still out.",
        ("☐", "3V3", "U3 socket, VDD  ({U3.VDD})", "3.2–3.4 V", "right at {U1.3V3} but not here: back wire B-3 to Z-3"),
        ("☐", "5V_ESP", "JP1, right pin  ({JP1.ESP})", "stays 4.9–5.1 V", "drops: short on 3V3, or a weak buck"),
        ("☐", "PDN_UART", "U3 socket, PDN  ({U3.PDN})", "≈ 3.3 V", "R1, or top wire L-6 to Q-6"),
        ("☐", "LVL_L, LVL_H", "{RBL.1} and {RBH.1}", "≈ 0 V (no sensor)", "short to 3V3 or +5V"),
        "D   19 V off, sensors on J3, 19 V on.",
        ("☐", "SENS_L, SENS_H", "screws J3 L and H  ({J3.L}, {J3.H})", "≈ 5 V dry, ≈ 0 V wet", "sensor wires, or +5V missing at J3"),
        ("☐", "LVL_L, LVL_H", "{RBL.1} and {RBH.1}", "3.2–3.5 V dry, ≈ 0 V wet", "near 5 V: RBL or RBH open, unplug the sensor at once"),
        "E   19 V off, TMC2209 in, motor NOT connected, 19 V on.",
        ("☐", "VM", "D1, band side  ({D1.K})", "as in stage A", "drops: TMC2209 reversed or dead, 19 V off"),
        ("☐", "—", "TMC2209 trimpot wiper", "VREF 1.13 V (0.8 A)", "turn it slowly; never above 1.41 V"),
    ]
    pg.table(10, 187, (6, 32, 73, 48, 117), ("", "Net", "Red probe on", "Expect", "If not, suspect"), rows, netcols=(1,), bold=(3,), fs=7.2, rh=5.9)
    pg.t(10, 9.5, "With no sensors the firmware reads “wet” and runs the pump, so EN ≈ 0 V and pulses on STEP are normal in stages C and E. "
         "To stop it: cmnd Manual 0 100 in the USB shell (JP1 cap off first).", fontsize=7.6, color="#333")
    pg.done()


def p_symptoms(n):
    pg = Page(n, "Firmware test, and what a symptom means", "The test needs: motor NOT connected, both modules in, JP1 cap off, USB plugged in, 19 V on. "
              "Then:  python3 firmware/scripts/board_check.py /dev/ttyACM0   (45 s)")
    y = pg.table(10, 187, (70, 207), ("board_check.py says FAIL", "Nets and joints to check"), [
        ("ESP32 runs the pump firmware", "not a board fault first: firmware, USB cable, port name"),
        ("UART echo (IO5, R1, IO10)", "UART_TX and PDN_UART: R1 ({R1.1}, {R1.2}), socket joints {U1.IO5} and {U1.IO10}; PDN_UART shorted to GND"),
        ("TMC2209 answers", "VM at {U3.VM}, 3V3 at {U3.VDD}, top wire L-6 to Q-6, socket joint {U3.PDN}. Then the driver itself"),
        ("UART is reliable", "a weak joint on PDN_UART, or GND at {U3.GND} and {U3.GND2}"),
        ("EN high when stopped", "EN: R2 ({R2.1}, {R2.2}), top wire L-8 to Q-9, short from EN to GND"),
        ("EN low when running", "EN: top wire L-8 to Q-9, socket joint {U1.IO21}"),
        ("DIR strapped low", "GND at {U3.DIR}: bridge M-2 to Q-2 and bridge U-2 to V-2"),
        ("MS1, MS2 low", "{U3.MS1} or {U3.MS2} touching a neighbour: they must stay open"),
        ("no short on the motor outputs", "M1A, M1B, M2A, M2B: the hole AA-3, bridge AB-4 to AB-3, solder between rows 3 to 7 on the right"),
        ("charge pump and driver error flags", "VM at {U3.VM}, GND at {U3.GND} and {U3.GND2}; then the driver itself"),
        ("STEP pulses all counted", "STEP: top wire L-3 to Q-3, socket joints {U1.IO7} and {U3.STEP}"),
    ], bold=(0,), fs=7.4, rh=5.7)
    pg.table(10, y - 5, (70, 207), ("Symptom", "Most likely, in this order"), [
        ("Nothing works, F1 gets hot", "PSU + and − swapped; D2 reversed; VM or 19V_FUSE shorted to GND; TMC2209 plugged in reversed"),
        ("Nothing works, F1 stays cold", "no 19 V at J1; D1 reversed or open"),
        ("VM is right, +5V is 0 V", "back wire L-10 to Y-9; buck GND ({U2.IN-}); buck trimpot; +5V shorted to GND (rails F and G)"),
        ("+5V is right, ESP32 is dead", "JP1 cap off; back wire I-18 to E-1; GND at {U1.GND}: bridge E-2 to F-2"),
        ("Works from USB, not from 19 V", "JP1 cap off; 5V_ESP (net page 11)"),
        ("ESP32 resets when the motor starts", "C1 missing or reversed; weak GND joints: F-5 to N-5, M-2 to Q-2, V-5 to W-5; PSU too weak"),
        ("Motor silent and loose", "EN stuck at 3.3 V; no VM at {U3.VM}; no 3V3 at {U3.VDD}; VREF at 0"),
        ("Motor holds but does not turn", "STEP; motor coils mixed: measure ≈ 2.5 Ω between 1A–1B and between 2A–2B"),
        ("Motor shakes or hums in place", "one coil open: motor plug, bridge AB-4 to AB-3 (M1B), top wire Y-6 to Y-1 (M2A)"),
        ("Motor turns the wrong way", "not a fault: swap 1A and 1B on J2, power off"),
        ("A sensor always reads wet", "no +5V at J3 ({J3.5V}); RSL / RSH open; back wire C-7 to E-12 (sensor H); CL / CH shorted"),
        ("A sensor always reads dry", "LVL shorted to 3V3; sensor output stuck high"),
    ], bold=(0,), fs=7.4, rh=5.7)
    pg.done()


NETPAGES = [
    ("GND", ["GND"], [
        "GND is one net made of 7 rails and many strips. One open bridge cuts off a whole region.",
        "• Left rail F reaches the middle only through the back wire F-5 to N-5.",
        "• The middle reaches the right half only through the long bridge M-2 to Q-2, then U-2 to V-2.",
        "• The TMC2209's DIR pin is on GND on purpose.",
        "• Most likely short: rail F against rail G (+5V), side by side over the whole height."]),
    ("The 19 V side: 19V_IN, 19V_FUSE, VM", ["J1+", "VPROT", "VM"], [
        "Current path: J1 + → F1 → D1 → VM → TMC2209, C1 and the buck.",
        "• 19V_IN and 19V_FUSE beep together through F1. 19V_FUSE and VM do not: D1 is between them.",
        "• The wire L-10 to Y-9 crosses the whole board on the copper side. If VM is right at {D1.K} but missing at "
        "{U2.IN+}, it is this wire.",
        "• D1's band and D2's band: {D1.K} and {D2.K}.",
        "• VM's strip (row 9) lies beside GND (rows 8 and 10): check for whiskers at X to AB."]),
    ("The low supplies: +5V, 5V_ESP, 3V3", ["+5V", "5V_ESP", "3V3"], [
        "Path: buck OUT+ → rail G → JP1 → back wire → ESP32 5V pin. The ESP32 makes 3V3 itself.",
        "• With the JP1 cap off, +5V and 5V_ESP must not beep. They meet only at JP1.",
        "• 3V3 reaches the TMC2209 through the long back wire B-3 to Z-3.",
        "• The hole AA-3 separates 3V3 from M1B. If {U3.VDD} beeps to {J2.1B}, the copper ring is still there: "
        "the motor output would hit the ESP32's 3.3 V.",
        "• 3V3 also feeds R2, the pull-up of EN."]),
    ("Driver signals: STEP, EN, UART_TX, PDN_UART", ["STEP", "EN", "TX", "PDN"], [
        "Three top wires cross the middle: rows 3 (STEP), 6 (PDN_UART) and 8 to 9 (EN).",
        "• EN's wire changes row: L-8 on the left, Q-9 on the right. An end in Q-8 would drive MS1 instead.",
        "• UART_TX and PDN_UART read 1 k between them (R1), never a beep.",
        "• EN reads 10 k to 3V3 (R2).",
        "• R1 and R2 sit under the ESP32: pull it out to probe them."]),
    ("Motor: M1A, M1B, M2A, M2B", ["M1A", "M1B", "M2A", "M2B"], [
        "Order on J2 from the bottom: 2A, 1B, 1A, 2B. It is not the order on the TMC2209.",
        "• 1A and 2B go straight across their strip. 1B needs the bridge AB-4 to AB-3. 2A needs the top wire Y-6 to Y-1.",
        "• No two motor nets may beep with the motor unplugged. With it plugged in: ≈ 2.5 Ω for 1A–1B and for 2A–2B, open between coils.",
        "• M1B is separated from 3V3 only by the hole AA-3.",
        "• Power off before plugging or unplugging the motor."]),
    ("Sensors and button: SENS_L, SENS_H, LVL_L, LVL_H, BTN", ["OUT_L", "OUT_H", "LVL_L", "LVL_H", "BTN"], [
        "SENS is the sensor's own output (5 V). LVL is the same signal divided to 3.3 V for the ESP32.",
        "• SENS to LVL: 10 k. LVL to GND: 20 k. Never a beep.",
        "• LVL_H has two halves: row 7 (ESP32, RBH) and row 12 (RSH), joined by the back wire C-7 to E-12.",
        "• Dry = high, wet = low. A dead or unplugged sensor therefore reads wet.",
        "• BTN is only the two pads {SW1.1} and {SW1.2} (GND) for an optional button."]),
]


def p_net(n, k):
    title, nets, hints = NETPAGES[k]
    pg = Page(n, title, "Only these nets are drawn, with hole names. Large: copper side, turned over. Small: component side.")
    Board(pg.axes(112, 66, 183, 126), True, fs=0.98, focus=nets)
    Board(pg.axes(4, 119, 106, 73), False, fs=0.58, focus=nets)
    pg.para(8, 116, ["# " + hints[0]] + hints[1:], 66, fs=7.5)
    rows = []
    for net in nets:
        leads = sorted((PINS[m] for m in L.NETS[net]), key=lambda h: (rank(h), h))
        js = [f"{j[0]} {hole(j[1])} to {hole(j[2])}" for j in JOINTS if net_of(j[1]) == net]
        s = ", ".join(lead(h).replace("  ", "\u00a0").replace(" ", "\u00a0") for h in leads[1:])
        rows.append((NET[net], lead(leads[0]).replace("  ", " "), "\n".join(textwrap.wrap(s, 96)),
                     "\n".join(textwrap.wrap(", ".join(js), 62)) or "the strip itself"))
    pg.table(10, 62 if len(nets) < 5 else 60, (21, 30, 137, 89),
             ("Net", "Probe 1 here", "Probe 2 on each of these: all must beep (modules out)", "Joined by"),
             rows, netcols=(0,), fs=7.0, rh=5.4)
    pg.done()


def write_tables():
    out = ["<!-- generated by cad/old_board/debug_guide.py, do not edit -->", "# Old board: every joint and every lead, by net", "",
           "Holes have a dash (D-1); parts do not (D1). The drawings are in the [debug guide](debug_guide.pdf).", "",
           "**Drilled out:** " + ", ".join(hole(h) for h in L.CUTS) + ", between 3V3 and M1B.", "",
           "## Bridges and wires", "", "| Kind | From → to | Net |", "|---|---|---|"]
    kinds = {"bridge": "solder bridge, copper side", "top wire": "wire, component side", "back wire": "wire, copper side"}
    out += [f"| {kinds[k]} | {hole(a)} → {hole(b)} | {NET[net_of(a)]} |" for k, a, b, _ in JOINTS]
    out += ["", "## Nets", "", "| Net | What it is | Voltage | Leads |", "|---|---|---|---|"]
    for net, (what, volt) in VOLTS.items():
        leads = ", ".join(f"{m.replace('.', ' ')} {hole(PINS[m])}" for m in L.NETS[net])
        out.append(f"| **{NET[net]}** | {what} | {volt} | {leads} |")
    out += ["", "## Parts", "", "| Part | Value | Lead: hole, net |", "|---|---|---|"]
    for p, d in L.PARTS.items():
        pins = "; ".join(f"{k}: {hole(h)}, {NET.get(OWNER.get(f'{p}.{k}'), 'open')}" for k, h in d["pins"].items())
        out.append(f"| {p} | {L.COMPONENTS[p][0]} | {pins} |")
    open(os.path.join(OUT, "stripboard_tables.md"), "w").write("\n".join(out) + "\n")


PAGES = [(p_start, ()), (p_map, (False,)), (p_map, (True,)), (p_joints, ()), (p_shorts, ()), (p_values, ()), (p_power, ()),
         (p_symptoms, ())] + [(p_net, (k,)) for k in range(len(NETPAGES))]


def check_texts():
    """Every hole written by hand as part of a wire or bridge must be a real joint."""
    src = open(os.path.abspath(__file__)).read()
    real = {frozenset((hole(a), hole(b))) for _, a, b, _ in JOINTS}
    for a, b in re.findall(r"\b([A-Z]{1,2}-\d+) to ([A-Z]{1,2}-\d+)\b", src):
        assert frozenset((a, b)) in real, f"no joint {a} to {b}"


def one(k):
    fn, args = PAGES[k]
    fn(k + 1, *args)


def main():
    assert L.check(verbose=False)
    check_texts()
    d = os.path.join(OUT, "debug")
    os.makedirs(d, exist_ok=True)
    with multiprocessing.Pool(min(6, (os.cpu_count() or 2) // 2 or 1)) as pool:
        pool.map(one, range(len(PAGES)), chunksize=1)
    write_tables()
    schematic.build()
    assert schematic.check()
    schematic.draw()
    pdfs = sorted(glob.glob(os.path.join(d, "page_*.pdf")))
    subprocess.run(["pdfunite", *pdfs, os.path.join(OUT, "schematic.pdf"), os.path.join(OUT, "debug_guide.pdf")], check=True)
    for p in pdfs:
        os.remove(p)
    print(f"  debug guide: {len(pdfs) + 1} pages -> docs/electronics/old_board/debug_guide.pdf")


if __name__ == "__main__":
    main()
