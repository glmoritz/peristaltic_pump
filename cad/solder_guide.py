#!/usr/bin/env python3
"""The soldering guide: one page per step, made from the layout in cad/stripboard.py.

Every step page shows the component side (what to put in) and the copper side (which
pads to solder), only this step's items in colour, each pad with its hole name, and a
checklist with the wire length and a meter test per item. The tests are worked out
from the connectivity at that point of the build, not written by hand.

Output: docs/electronics/soldering_guide.pdf, docs/electronics/soldering/page_NN.png,
docs/electronics/board_components.png, board_copper.png, and the tables in
docs/electronics.md.  Run through:  python3 cad/stripboard.py
"""
import glob
import multiprocessing
import os
import subprocess
import textwrap

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Circle, FancyBboxPatch, Rectangle  # noqa: E402

import stripboard as S  # noqa: E402
from stripboard import BOARD_H, BOARD_W, COLS, LINKS, PARTS, PITCH, ROWS, STEPS, H, X, col_name, name, u_of, v_of  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
DOC = os.path.join(os.path.dirname(HERE), "docs")
OUT = os.path.join(DOC, "electronics")
A4 = (210.0, 297.0)
MM = 1 / 25.4

NET_COL = {"GND": "#111111", "VM": "#d01818", "J1+": "#d01818", "VPROT": "#d01818", "+5V": "#e87800",
           "5V_ESP": "#e87800", "3V3": "#c8a800"}
WIRE = {"GND": "black", "VM": "red", "J1+": "red", "VPROT": "red", "+5V": "orange", "3V3": "yellow"}
SIG = "#1565d8"
NET_TXT = {"VM": "19 V", "J1+": "19 V in", "VPROT": "19 V fused", "GND": "GND", "+5V": "5 V", "3V3": "3V3"}
PART_COL = {"module": "#50505a", "term": "#3a8a3a", "res": "#d9b877", "cap": "#e0a030", "ecap": "#30509a",
            "diode": "#444444", "ptc": "#c8963c", "hdr": "#222222", "pads": "#999999"}


def net_col(net):
    return NET_COL.get(net, SIG)


OWNER = {m: net for net, ms in S.NETS.items() for m in ms}
FULL = S.Joined(LINKS)
NET_AT = {FULL.find(S.pid(h)): OWNER[n] for n, h in S.pin_holes().items() if n in OWNER}
USED = {h: n.split(".")[0] for n, h in S.pin_holes().items()}
USED.update({H(e): w for w, l in LINKS.items() for e in l[:2]})


def net_of(h):
    return NET_AT.get(FULL.find(S.pid(h)))


def holes_of(item):
    if item in LINKS:
        return [H(LINKS[item][0]), H(LINKS[item][1])]
    return list(PARTS[item]["pins"].values())


# --------------------------------------------------------------------------
# meter tests
# --------------------------------------------------------------------------
def probe(h, avoid=()):
    """A free hole on the same copper as h, far from h: the meter goes there, so the
    test includes the joint."""
    c, r = h
    if c in S.BUS:
        return (c, 1 if r > ROWS / 2 else ROWS)
    free = [q for q in S.piece(h) if q not in USED and q not in avoid]
    return max(free, key=lambda q: abs(q[0] - c)) if free else h


def test_for(item, done):
    links_now = [i for i in done if i in LINKS]
    if item in LINKS:
        a, b = (probe(h) for h in holes_of(item))
        now = S.Joined(links_now + [item])
        assert now.beep(a, b) and not S.Joined([w for w in links_now if w != item]).beep(a, b), item
        return f"beep {name(a)} – {name(b)}"
    d = PARTS[item]
    if d["kind"] in ("res", "diode"):
        p1, p2 = (probe(h) for h in d["pins"].values())
        if d["kind"] == "res":
            val = {"R1": "1 k", "RBL": "20 k", "RBH": "20 k"}.get(item, "10 k")
            return f"{val} between {name(p1)} – {name(p2)}"
        v = "0.2–0.3" if item == "D1" else "0.5–0.7"
        return f"diode mode, red {name(p1)}, black {name(p2)}: {v} V"
    if d["kind"] in ("cap", "ecap"):
        p1, p2 = (probe(h) for h in d["pins"].values())
        return f"no steady beep {name(p1)} – {name(p2)}"
    return ""


# --------------------------------------------------------------------------
# board drawing, in board mm. mirror = copper side, turned over left to right
# --------------------------------------------------------------------------
TAG_AT = {"W1": (2.9, -0.4), "W4": (0, 1.95), "W5": (0, 1.95), "W6": (0, -1.95), "W10": (0, -1.95), "W13": (0, 1.95)}


class View:
    def __init__(self, ax, mirror, fs=1.0, half=None):
        """half: None = whole board, "L" / "R" = only that half (as named on the component side)."""
        self.ax, self.m, self.fs = ax, mirror, fs
        mid = u_of((X("N") + X("O")) / 2)
        self.lim = {None: (0, BOARD_W), "L": (0, mid), "R": (mid, BOARD_W)}[half]
        if mirror:
            self.lim = (BOARD_W - self.lim[1], BOARD_W - self.lim[0])
        # outer edge: room for the row numbers; inner edge: they stand in the bare middle gap
        at = [self.lim[0] - 1.8, self.lim[1] + 1.8]
        lo, hi = self.lim[0] - 3.6, self.lim[1] + 3.6
        if half:
            if (half == "L") != mirror:
                at[1], hi = self.lim[1], self.lim[1] + 1.6
            else:
                at[0], lo = self.lim[0], self.lim[0] - 1.6
        else:
            lo, hi = lo - 1.9, hi + 1.9
        self.num_at = at
        ax.set_xlim(lo, hi)
        ax.set_ylim(-5.2, BOARD_H + 5.2)
        ax.set_aspect("equal")
        ax.axis("off")

    def xy(self, x, r):
        u = u_of(x)
        return (BOARD_W - u if self.m else u), v_of(r)

    def h(self, h):
        return self.xy(X(h[0]), h[1])

    def rect(self, b, **k):
        (u0, v0), (u1, v1) = self.xy(b[0], b[1]), self.xy(b[2], b[3])
        self.ax.add_patch(Rectangle((min(u0, u1), v0), abs(u1 - u0), v1 - v0, **k))

    def base(self, nets=False, lit=()):
        """The bare board. lit: copper pieces to tint; nets: tint everything by net."""
        ax, m = self.ax, self.m
        ax.add_patch(FancyBboxPatch((0, 0), BOARD_W, BOARD_H, boxstyle="round,pad=0,rounding_size=0.6",
                                    fc="#f3ead2" if not m else "#ecd9c0", ec="#8a7a4a", lw=1.2, zorder=0))
        cu, half = ("#e6d6ae" if not m else "#dba877"), 0.98
        for c in range(COLS):
            if c in S.BUS:
                net = net_of((c, 1))
                on = net
                u, _ = self.h((c, 1))
                ax.add_patch(Rectangle((u - half, v_of(1) - half), 2 * half, v_of(ROWS) - v_of(1) + 2 * half,
                                       fc=net_col(net) if on else cu, alpha=0.22 if on else 1, ec="none", zorder=1))
                if on:
                    side = -1 if (c in (S.COL["F"], S.COL["V"])) != m else 1      # keep a pair's labels apart
                    side = 0 if c == S.COL["M"] else side
                    for v in (-3.6, BOARD_H + 3.6):
                        ax.text(u + side * 0.75, v, NET_TXT[net], ha="center", va="center", fontsize=5.2 * self.fs,
                                weight="bold", color=net_col(net))
        for g in S.STRIP_GROUPS:
            for r in range(1, ROWS + 1):
                b = (X(g[0]) - half / PITCH, r - half / PITCH, X(g[1]) + half / PITCH, r + half / PITCH)
                net = net_of((g[0], r))
                tint = net and (nets or S.pid((g[0], r)) in lit)
                self.rect(b, fc=net_col(net) if tint else cu, alpha=0.3 if tint else 1, ec="none", zorder=1)
        for c in range(COLS):
            for r in range(1, ROWS + 1):
                ax.add_patch(Circle(self.h((c, r)), 0.36, fc="#8d7a4c", ec="none", zorder=2))
            u, _ = self.h((c, 1))
            for v in (-1.5, BOARD_H + 1.5):
                ax.text(u, v, col_name(c), ha="center", va="center", fontsize=6 * self.fs, color="#333")
        for r in range(1, ROWS + 1):
            for u in self.num_at:
                ax.text(u, v_of(r), str(r), ha="center", va="center", fontsize=6 * self.fs, color="#333")
        for u, v in S.MOUNT_HOLES:
            ax.add_patch(Circle((BOARD_W - u if m else u, v), 1.0, fc="white", ec="#555", lw=0.8, zorder=2))

    def pad(self, h, col, label=True, text=None):
        u, v = self.h(h)
        self.ax.add_patch(Circle((u, v), 1.16, fc="white", ec=col, lw=1.5 * self.fs, zorder=20))
        if label or text:
            s = text or name(h)
            self.ax.text(u, v, s, ha="center", va="center", zorder=21, color="black", weight="bold",
                         fontsize={1: 4.6, 2: 4.6, 3: 4.6 if not text else 3.9}.get(len(s), 3.5) * self.fs)

    def old_joint(self, h):
        self.ax.add_patch(Circle(self.h(h), 0.7, fc="#b9b9b9", ec="#888", lw=0.4, zorder=4))

    def tag(self, xy, s, col, dy=0.0):
        self.ax.text(xy[0], xy[1] + dy, s, ha="center", va="center", fontsize=5.6 * self.fs, weight="bold", zorder=30,
                     color="white", bbox=dict(boxstyle="round,pad=0.18", fc=col, ec="white", lw=0.5))

    def link(self, w, on=True, tag=True, pads=True):
        a, b = holes_of(w)
        (ua, va), (ub, vb) = self.h(a), self.h(b)
        col = net_col(LINKS[w][2]) if on else "#c4c4c4"
        self.ax.plot([ua, ub], [va, vb], color=col, lw=(3.4 if on else 1.6) * self.fs, solid_capstyle="round",
                     zorder=12 if on else 5)
        if on and pads:
            self.pad(a, col)
            self.pad(b, col)
        if on and tag:
            if w in TAG_AT:                      # no room between the pads
                dx, dy = TAG_AT[w]
                self.tag(((ua + ub) / 2 + (-dx if self.m else dx), (va + vb) / 2), w, col, dy=dy)
            else:
                self.tag(((ua + ub) / 2, (va + vb) / 2), w, col)

    def part(self, p, on=True, pads=True, ghost=False):
        d = PARTS[p]
        if d["kind"] == "pads":
            return
        x0, y0, x1, y1 = d["body"]
        fc = PART_COL[d["kind"]] if on else "#d5d5d5"
        z = 10 if on else 4
        mid = self.xy((x0 + x1) / 2, (y0 + y1) / 2)
        hs = list(d["pins"].values())
        al = (0.92 if on else 0.55)
        if d.get("socket"):
            self.rect(d["body"], fc="none", ec=fc if on else "#bbb", lw=1.0, ls="--", zorder=z)
            for s in S.sockets(p):
                self.rect(s, fc=fc, alpha=0.9 if on else 0.5, ec="none", zorder=z)
        elif d["kind"] == "ecap" or d.get("stand"):
            if d.get("stand"):
                (ua, va), (ub, vb) = self.h(hs[0]), self.h(hs[1])
                self.ax.plot([ua, ub], [va, vb], color="#666" if on else "#bbb", lw=2 * self.fs, zorder=z)
            self.ax.add_patch(Circle(mid, (x1 - x0) / 2 * PITCH, fc=fc, alpha=al, ec="k" if on else "#aaa", lw=0.6,
                                     zorder=z))
        elif d["kind"] == "res":                 # tilted body along its leads
            (ua, va), (ub, vb) = self.h(hs[0]), self.h(hs[1])
            n = ((ub - ua) ** 2 + (vb - va) ** 2) ** 0.5
            eu, ev = (ub - ua) / n, (vb - va) / n
            self.ax.plot([ua, ub], [va, vb], color="#777" if on else "#c4c4c4", lw=1.3 * self.fs, zorder=z)
            from matplotlib.patches import Polygon
            k, q = S.R_LEN / 2, S.R_DIA / 2
            self.ax.add_patch(Polygon([(mid[0] + s * k * eu + t * q * -ev, mid[1] + s * k * ev + t * q * eu)
                                       for s, t in ((-1, -1), (1, -1), (1, 1), (-1, 1))], closed=True, fc=fc, alpha=al,
                                      ec="k" if on else "#aaa", lw=0.6, zorder=z))
        else:
            self.rect(d["body"], fc=fc, alpha=0.5 if on and d["kind"] in ("term", "module", "hdr") else al,
                      ec="k" if on else "#aaa", lw=0.6, zorder=z)
        if on and d["kind"] == "diode":          # the band, on the lead that goes to K
            k = self.h(d["pins"]["K"])
            a = self.h(d["pins"]["A"])
            q = ((k[0] - a[0]) * 0.62 + a[0], (k[1] - a[1]) * 0.62 + a[1])
            dx, dy = (1.7, 1.2) if p == "D2" else (-1.9, 0.6)
            self.ax.text(q[0] + (-dx if self.m else dx), q[1] + dy, "K", fontsize=6.5 * self.fs, weight="bold", color="#d01818", zorder=31,
                         ha="center", va="center")
        if on and pads:
            for n, h in d["pins"].items():
                self.pad(h, net_col(net_of(h)) if net_of(h) else "#888")
        if on:
            big = d["kind"] in ("module", "term", "ecap")
            at = mid
            if d["kind"] == "ecap":
                at = (mid[0] - 4.0 * (-1 if self.m else 1), mid[1])
            elif not big:
                off = {"D1": (0, -2.4), "D2": (0, -2.6), "F1": (0, 0), "JP1": (-2.6, 0), "J2": (-2.6, 0),
                       "RBH": (0, 2.0), "CL": (0, 2.0), "CH": (0, 2.0)}.get(p, (0, 0))
                at = (mid[0] + off[0], mid[1] + off[1])
            elif p in ("J1", "J3"):
                at = (mid[0] + (-2.4 if p == "J1" else 2.4), mid[1])
            self.tag(at, p, "#333" if not d.get("socket") else "#50505a")

    def pin_names(self, p):
        """Pin names beside a module's or connector's pads (component side)."""
        d = PARTS[p]
        cx = (d["body"][0] + d["body"][2]) / 2
        for n, h in d["pins"].items():
            if d["kind"] == "module":
                s = 1 if X(h[0]) < cx else -1
            else:
                s = 1 if d.get("face") == "left" else -1
            u, v = self.h(h)
            self.ax.text(u + s * 1.5, v, {"GND2": "GND"}.get(n, n), fontsize=5 * self.fs, zorder=22, va="center",
                         ha="left" if s > 0 else "right", color="#111",
                         bbox=dict(fc="white", ec="none", alpha=0.75, pad=0.2))


# --------------------------------------------------------------------------
# pages
# --------------------------------------------------------------------------
class Book:
    """One page: page() makes it, done() writes its PNG and a one-page PDF."""

    def __init__(self, n):
        self.n = n
        self.dir = os.path.join(OUT, "soldering")

    def page(self, title, sub=""):
        fig = plt.figure(figsize=(A4[0] * MM, A4[1] * MM))
        T(fig, 12, 285, title, fontsize=15, weight="bold")
        if sub:
            T(fig, 12, 278, sub, fontsize=8.6, color="#333")
        T(fig, 198, 285, str(self.n), fontsize=11, ha="right", color="#777")
        return fig

    def done(self, fig):
        fig.savefig(os.path.join(self.dir, f"page_{self.n:02d}.pdf"), metadata={"CreationDate": None})
        fig.savefig(os.path.join(self.dir, f"page_{self.n:02d}.png"), dpi=125)
        plt.close(fig)


def T(fig, x, y, s, **k):
    k.setdefault("va", "top")
    k.setdefault("fontsize", 8.5)
    return fig.text(x / A4[0], y / A4[1], s, **k)


def axes(fig, x, y, w, h):
    return fig.add_axes((x / A4[0], y / A4[1], w / A4[0], h / A4[1]))


def para(fig, x, y, items, width=108, fs=8.6, gap=1.6, lead=3.95):
    """Numbered / bulleted paragraphs; returns the y below."""
    for s in items:
        bold = s.startswith("#")
        lines = textwrap.wrap(s.lstrip("# "), width, subsequent_indent="    " if s[:2] in ("☐ ", "• ") else "")
        for ln in lines:
            T(fig, x, y, ln, fontsize=fs + (1 if bold else 0), weight="bold" if bold else "normal")
            y -= lead * fs / 8.6
        y -= gap
    return y


def table(fig, x, y, widths, head, rows, fs=7.4, rh=5.0, bold_col=1):
    ax = axes(fig, 0, 0, *A4)
    ax.set_xlim(0, A4[0])
    ax.set_ylim(0, A4[1])
    ax.axis("off")
    W = sum(widths)
    ax.add_patch(Rectangle((x, y - rh), W, rh, fc="#33373f", ec="none"))
    for k, row in enumerate([head] + rows):
        yy = y - rh * k
        if k and k % 2 == 0:
            ax.add_patch(Rectangle((x, yy - rh), W, rh, fc="#f1f3f6", ec="none"))
        xx = x
        for j, (w, s) in enumerate(zip(widths, row)):
            col = "white" if k == 0 else "black"
            if isinstance(s, tuple):
                s, col = s
            if s == "☐":
                ax.add_patch(Rectangle((xx + 1.2, yy - rh / 2 - 1.4), 2.8, 2.8, fc="white", ec="black", lw=0.8))
            else:
                ax.text(xx + 1.2, yy - rh / 2, s, fontsize=fs, va="center", color=col,
                        weight="bold" if k == 0 or j == bold_col else "normal")
            xx += w
    ax.plot([x, x + W], [y - rh * (len(rows) + 1)] * 2, color="#999", lw=0.6)
    return y - rh * (len(rows) + 1)


def cut_len(w):
    """Whole wire: the span plus 6 mm at each end to bend, pass the board and solder."""
    return round(S.link_mm(w) + 12)


STEP_TXT = {
    1: "All of these end up under a module or beside it, so they go first. Lay each wire flat and straight.",
    2: "Same method. W12 passes over hole A10: that hole stays empty.",
    3: "Insulated wire, pulled straight and flat. They all run left-right and none cross. W15 and W16 slope down one "
       "row to the right: this is right.",
    4: "Bend the leads so the body lies on the board. Check each value with the meter BEFORE it goes in.",
    5: "Plug the modules into the sockets while soldering, so the sockets stay straight; solder one pin at each end, "
       "look, then do the rest. Unplug the modules afterwards.",
    6: "RBH stands on end: body over E11, the other lead bent over the top and down into F11. Bend the capacitor leads "
       "to 2.54 mm. JP1: short pins into the board.",
    7: "Mind the direction: D1 and D2 stand on the end WITHOUT the band; the band end goes over the top to hole K. "
       "C1: the long lead (+) goes in AB10.",
    8: "Wire entries of J1 and J3 face the board edge. J2 is a 4-pin male header, long pins up, for the motor "
       "cable's plug.",
    9: "Solder 4 single header pins into the module, then the module into the board: IN on the right, + at the bottom. "
       "W6 and W7 must already be under it.",
}
STEP_HALF = {1: "R", 2: "L", 3: None, 4: "L", 5: None, 6: "L", 7: "R", 8: None, 9: "R"}
WHAT = {"U1": "2 × 8-pin female header (ESP32)", "U3": "2 × 8-pin female header (TMC2209)",
        "J1": "2-pole screw terminal (PSU)", "J2": "4-pin male header (motor)", "J3": "4-pole screw terminal (sensors)",
        "U2": "buck module on 4 header pins", "JP1": "2-pin male header + cap", "C1": "100 µF 35 V",
        "F1": "PTC MF-R110", "D1": "1N5819", "D2": "P6KE24A", "CL": "100 nF (104)", "CH": "100 nF (104)",
        "R1": "1 k  (brown black red)", "R2": "10 k  (brown black orange)", "RSL": "10 k  (brown black orange)",
        "RSH": "10 k  (brown black orange)", "RBL": "20 k (red black orange) or 22 k",
        "RBH": "20 k (red black orange) or 22 k, standing"}


def part_holes(p):
    pins = PARTS[p]["pins"]
    if p in ("U1", "U3"):
        cs = sorted({h[0] for h in pins.values()})
        rs = sorted({h[1] for h in pins.values()})
        return "   ".join(f"{col_name(c)}{rs[0]}…{col_name(c)}{rs[-1]}" for c in cs)
    if PARTS[p]["kind"] in ("res", "cap", "ptc"):
        return "   ".join(name(h) for h in pins.values())
    return "   ".join(f"{ {'ESP': '5V pin'}.get(n, n)}: {name(h)}" for n, h in pins.items())


def step_page(book, k):
    title, items = STEPS[k - 1]
    done = [i for _, its in STEPS[:k - 1] for i in its]
    fig = book.page(f"Step {k} of {len(STEPS)}: {title}")
    y = 278.5
    for ln in textwrap.wrap(STEP_TXT[k], 112):
        T(fig, 12, y, ln, fontsize=8.8)
        y -= 4.3
    half = STEP_HALF[k]
    if half:                                     # both sides next to each other, one half of the board
        vw, y0 = 92.0, 262.0
        w_mm = BOARD_W / 2 + 5.2
        vh = vw * (BOARD_H + 10.4) / w_mm
        places = [(12, y0 - vh), (106, y0 - vh)]
        fs = 1.4
    else:                                        # whole board, one above the other
        vw, y0 = 146.0, 264.0
        vh = vw * (BOARD_H + 10.4) / (BOARD_W + 11)
        places = [(32, y0 - vh), (32, y0 - 2 * vh - 5)]
        fs = 1.06
    for m, (xx, yy) in zip((False, True), places):
        v = View(axes(fig, xx, yy, vw, vh), m, fs=fs, half=half)
        v.base(lit={S.pid(h) for i in items for h in holes_of(i)})
        T(fig, xx, yy + vh + 4.2, "PUT IN: component side" if not m else
          "SOLDER: copper side, turned over" + ("" if half else " left to right (A is now on the right)"),
          fontsize=9.5, weight="bold", color="#1b4f9c" if not m else "#a0490a")
        if not m:
            for i in done:
                v.link(i, on=False) if i in LINKS else v.part(i, on=False)
            for i in items:
                if i in LINKS:
                    v.link(i)
                else:
                    v.part(i)
                    if PARTS[i]["kind"] in ("module", "term", "hdr"):
                        v.pin_names(i)
        else:
            for i in done:
                for h in holes_of(i):
                    v.old_joint(h)
            for i in items:
                for h in holes_of(i):
                    c = net_of(h)
                    v.pad(h, net_col(c) if c else "#888")
        for t in v.ax.texts:
            t.set_clip_on(True)
    y0 = places[-1][1] - 3.0
    tested = []
    if items[0] in LINKS:
        rows = []
        for i in items:
            a, b, net, why = LINKS[i]
            rows.append(["☐", (i, net_col(net)), a, b, f"{cut_len(i)} mm", WIRE.get(net, "blue"), why,
                         test_for(i, done + tested)])
            tested.append(i)
        table(fig, 12, y0, [6, 10, 13, 13, 16, 15, 65, 48],
              ["", "", "from", "to", "cut to", "colour", "what it is", "meter, on the copper side"], rows, rh=5.6 if half else 4.6, fs=7.2)
    else:
        rows = [["☐", i, WHAT[i], part_holes(i), test_for(i, done)] for i in items]
        table(fig, 12, y0, [6, 11, 52, 52, 65], ["", "", "part", "holes", "meter, on the copper side"], rows,
              rh=5.6 if half else 4.9, fs=6.9)
        if any(PARTS[i]["kind"] == "diode" for i in items):
            T(fig, 12, y0 - 5.6 * (len(rows) + 1) - 3, "Diodes: swap the probes and the meter must show OL (open). "
              "F1: about 0 ohm, it beeps.", fontsize=8)
    book.done(fig)


def cover(book):
    fig = book.page("Pump controller board: soldering guide",
                    "Made from cad/stripboard.py. One page per step; tick the boxes as you go.")
    v = View(axes(fig, 14, 148, 182, 182 * (BOARD_H + 10.4) / (BOARD_W + 11)), False, fs=1.3)
    v.base(nets=True)
    for w in LINKS:
        v.link(w, pads=False, tag=False)
    for p in PARTS:
        v.part(p, pads=False)
    y = para(fig, 12, 143, [
        "# How this board is built",
        "• Nothing is wired on the copper side. You only solder joints there. Every connection is the board's own copper "
        "or a straight jumper on the component side.",
        "• One lead per hole. No two jumpers cross. No copper has to be cut or bridged.",
        "• Power flows one way: 19 V stays on the right half, the buck in the middle makes 5 V, and the 5 V rail (M) feeds "
        "the ESP32 and the sensors on the left.",
        "# How to read the step pages",
        "• Holes are named column + row: AB10 = column AB, row 10. Rows count from the bottom, USB side down.",
        "• Top picture: component side, what to put in. Bottom picture: copper side, the pads to solder NOW, with the same "
        "names. It is turned over left to right, exactly as the board in your hand.",
        "• White circles with a name = this step. Grey = already soldered.",
        "• Colours: red 19 V, orange 5 V, yellow 3V3, black GND, blue signals. The tinted strips are the ones this step uses.",
        "# Work rhythm for each step",
        "• Put the leads in, turn the board over, find the named pads, solder, clip the leads, do the meter test, tick the box.",
        "• One rule works everywhere on this board: two neighbouring strips must never beep. If they do, there is a solder "
        "blob between them.",
    ])
    assert y > 8, y
    book.done(fig)


def prepare(book):
    fig = book.page("Prepare: cut the board, cut the wires", "Do this once, before step 1.")
    ax = axes(fig, 12, 168, 86, 102)
    ax.set_xlim(-6, 106)
    ax.set_ylim(-14, 112)
    ax.set_aspect("equal")
    ax.axis("off")
    rows0 = 35
    x_left = 50 - (u_of(X("N")) + S.MID_GAP / 2)            # board's left cut on the uncut board
    y0 = 5.5
    ax.add_patch(Rectangle((0, 0), 100, 100, fc="#e9c9a8", ec="#8a5a2a"))
    for r in range(rows0):
        for g in S.STRIP_GROUPS:
            ax.plot([x_left + u_of(X(g[0])), x_left + u_of(X(g[1]))], [y0 + r * PITCH] * 2, color="#b87333", lw=2.1)
    xs = [x_left + u_of(X(c)) for c in S.BUS] + [x_left - PITCH * k for k in (1, 2)] + \
        [x_left + BOARD_W + PITCH * k for k in (1, 2)]
    for x in xs:
        ax.plot([x, x], [y0, y0 + (rows0 - 1) * PITCH], color="#b87333", lw=2.1)
    yb = y0 - PITCH / 2
    for x in (x_left, x_left + BOARD_W):
        ax.plot([x, x], [-4, 104], color="#d01818", lw=1.4, ls="--")
    yt = yb + BOARD_H
    for yy in (yb, yt):
        ax.plot([-4, 104], [yy, yy], color="#d01818", lw=1.4, ls="--")
    ax.add_patch(Rectangle((x_left, yb), BOARD_W, BOARD_H, fc="#1b4f9c", alpha=0.13, ec="none"))
    ax.text(50, yb + BOARD_H / 2, f"KEEP\n{BOARD_W:.1f} × {BOARD_H:.1f} mm\n22 rows", ha="center", va="center", fontsize=10,
            weight="bold", color="#1b4f9c", bbox=dict(fc="white", ec="none", alpha=0.8))
    ax.text(50, -9, "red = cut lines (rows drawn roughly)", ha="center", fontsize=7, color="#d01818")
    para(fig, 103, 270, [
        "# The board",
        "☐ Left and right: cut in the middle of the empty gap between the outer rail pair and the first strips. Both outer "
        "pairs go.",
        "☐ Top and bottom: keep 22 rows. Cut halfway between two rows.",
        "☐ Already cut to 82.8 × 55.9 mm for the old layout? It is the same board: carry on.",
        "☐ Drill 4 × Ø2 mm, measured from the edges, component side up, row 1 at the bottom. From the left edge: 2.5 mm "
        "(bottom), 73.5 mm (bottom), 2.5 mm (top), 80.3 mm (top). All 2.5 mm from the bottom or top edge.",
        "☐ Put a marker dot at A1 on BOTH sides: bottom left on the component side, bottom right on the copper side.",
        "☐ Print the next page at 100 % and glue or tape the component picture on the component side.",
        "☐ Meter: F must not beep against G, nor V against W, nor M against N. They are separate rails.",
    ], width=60, fs=8.0, gap=1.3)
    T(fig, 12, 163, "The 21 jumpers: cut them all now, sort by step", fontsize=11, weight="bold")
    T(fig, 12, 157.5, "Solid insulated wire, about 0.6 mm (AWG 22–24). Strip 5 mm at each end; the lengths include the ends. "
      "Any colour works.", fontsize=8)
    rows = []
    for w, (a, b, net, why) in LINKS.items():
        rows.append(["☐", (w, net_col(net)), str(S.step_of(w) + 1), f"{a} → {b}", f"{S.link_mm(w):.0f} mm",
                     f"{cut_len(w)} mm", WIRE.get(net, "blue"), why])
    y = table(fig, 12, 152, [6, 11, 11, 26, 20, 17, 17, 78], ["", "", "step", "holes", "hole to hole", "cut to", "colour",
                                                              "what it is"], rows, rh=4.7, fs=7.4)
    total = sum(cut_len(w) for w in LINKS) / 10
    T(fig, 12, y - 2.5, f"Total: about {total:.0f} cm. W4, W5, W6, W10 and W13 (2.5 mm) can be resistor-lead offcuts, "
      "bent like staples.", fontsize=8)
    para(fig, 12, y - 9, [
        "# Parts to have on the bench",
        "• U1 ESP32-C3 SuperMini, U3 TMC2209 + heatsink, U2 buck module   • 4 × 8-pin female header   • male header pins: 4 "
        "(J2), 2 (JP1), 4 single (buck), 1 jumper cap   • J1 2-pole and J3 4-pole (or 2 × 2-pole) screw terminal, 5.08 mm",
        "• R 1 k × 1, 10 k × 3, 20 k or 22 k × 2   • 100 nF × 2   • 100 µF 35 V Ø6.3   • D1 1N5819   • D2 P6KE24A   • F1 PTC "
        "MF-R110",
    ], width=125, fs=8)
    book.done(fig)


def template(book):
    fig = book.page("Paper template, real size: print at 100 %",
                    "No \"fit to page\". Check the ruler, cut the pictures out, and lay them on the board.")
    for m, yy in ((False, 178), (True, 95)):
        w, h = BOARD_W + 11, BOARD_H + 10.4
        v = View(axes(fig, (210 - w) / 2, yy, w, h), m, fs=0.8)
        ax = v.ax
        T(fig, 105, yy + h + 4, "COMPONENT SIDE: tape this on the board and push the leads through it" if not m else
          "COPPER SIDE: keep this one beside you", ha="center", fontsize=9, weight="bold")
        ax.add_patch(Rectangle((0, 0), BOARD_W, BOARD_H, fc="white", ec="black", lw=0.8))
        for c in range(COLS):
            u, _ = v.h((c, 1))
            for q in (-1.5, BOARD_H + 1.5):
                ax.text(u, q, col_name(c), ha="center", va="center", fontsize=4.6)
            for r in range(1, ROWS + 1):
                if (c, r) not in USED:
                    ax.add_patch(Circle(v.h((c, r)), 0.25, fc="#999", ec="none"))
        for r in range(1, ROWS + 1):
            for u in (-1.8, BOARD_W + 1.8):
                ax.text(u, v_of(r), str(r), ha="center", va="center", fontsize=4.6)
        for u, q in S.MOUNT_HOLES:
            ax.add_patch(Circle((BOARD_W - u if m else u, q), 1.0, fc="none", ec="black", lw=0.7))
        if not m:
            for p, d in PARTS.items():
                if d["h"] > 0:
                    v.rect(d["body"], fc="none", ec="#555", lw=0.45, ls="--" if d.get("under") else "-", zorder=3)
            for w_ in LINKS:
                a, b = holes_of(w_)
                (ua, va), (ub, vb) = v.h(a), v.h(b)
                ax.plot([ua, ub], [va, vb], color=net_col(LINKS[w_][2]), lw=1.1, zorder=4)
        for h, who in USED.items():
            c = net_of(h)
            ax.add_patch(Circle(v.h(h), 0.92, fc="white", ec=net_col(c) if c else "#888", lw=0.7, zorder=5))
            pin = next((n.split(".")[1] for n, q in S.pin_holes().items() if q == h), "")
            s = who if who in LINKS or PARTS[who]["kind"] not in ("module", "term") else pin
            ax.text(*v.h(h), s, ha="center", va="center", fontsize=2.5, zorder=6)
    ax = axes(fig, 55, 70, 100, 12)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 12)
    ax.axis("off")
    ax.plot([0, 100], [6, 6], color="k", lw=0.8)
    for k in range(0, 101, 10):
        ax.plot([k, k], [6, 9], color="k", lw=0.8, clip_on=False)
        ax.text(k, 3.4, str(k), ha="center", fontsize=6)
    T(fig, 105, 70, "This ruler must measure 100 mm. If not, print again without scaling.", ha="center", fontsize=8.5)
    para(fig, 20, 60, [
        "• Each used hole says what goes in it: a jumper (W…), a part, or a module / terminal pin name.",
        "• Hold the taped board against a lamp and check a few corner holes: A1, AB1, A22, AB22. The 6.6 mm gap in the "
        "middle was measured on your board.",
        "• The paper stays under the parts. That is fine: it is only an extra insulator.",
    ], width=105)
    book.done(fig)


def checks(book):
    fig = book.page("Before power: the no-beep check",
                    "All soldered, modules NOT plugged in, JP1 cap off, nothing connected to J1, J2, J3.")
    nets = ["GND", "VM", "J1+", "VPROT", "+5V", "5V_ESP", "3V3"]
    pt = {}
    for net in nets:
        m = S.NETS[net][0]
        rail = next((COL for COL, n in S.RAILS.items() if n == net), None)
        if rail:
            pt[net] = f"{rail}22" if H(f"{rail}22") not in USED else f"{rail}1"
        else:
            pt[net] = name(probe(S.pin_holes()[m]))
    y = para(fig, 12, 268, [
        "# 1. Between the supplies (short beeps while C1 charges are fine, a steady beep is not)"], fs=9)
    rows = []
    label = {"VM": "19 V (after D1)", "J1+": "PSU + (before the fuse)", "VPROT": "between F1 and D1", "+5V": "5 V rail",
             "5V_ESP": "ESP32 5V pin", "3V3": "3V3 rail"}
    for a, b in [("GND", n) for n in nets[1:]] + [("+5V", "VM"), ("+5V", "3V3"), ("+5V", "5V_ESP"), ("3V3", "VM")]:
        assert not FULL.beep(H(pt[a]), H(pt[b]))
        rows.append(["☐", f"{pt[a]} – {pt[b]}", f"{'GND' if a == 'GND' else label[a]}  against  {label[b]}", "must NOT beep"])
    y = table(fig, 12, y, [6, 28, 92, 40], ["", "probes", "what", ""], rows, rh=5.4, fs=8)
    y = para(fig, 12, y - 5, ["# 2. The parts that must be joined"], fs=9)
    pins = S.pin_holes()
    pairs = [("J1.-", "U3.GND2", "PSU − to the TMC2209"), ("J1.-", "U1.GND", "PSU − to the ESP32"),
             ("J1.-", "J3.GND", "PSU − to the sensors"), ("U1.3V3", "U3.VDD", "ESP32 3V3 to TMC VDD"),
             ("U1.IO7", "U3.STEP", "STEP"), ("U1.IO10", "U3.PDN", "PDN_UART"), ("U1.IO21", "U3.EN", "EN"),
             ("U2.OUT+", "J3.5V", "buck 5 V to the sensors"), ("U2.IN+", "U3.VM", "19 V to buck and TMC"),
             ("J2.1B", "U3.1B", "motor 1B"), ("J2.1A", "U3.1A", "motor 1A"), ("J2.2A", "U3.2A", "motor 2A"),
             ("J2.2B", "U3.2B", "motor 2B")]
    rows = []
    for a, b, why in pairs:
        assert FULL.beep(pins[a], pins[b])
        rows.append(["☐", f"{name(pins[a])} – {name(pins[b])}", why, "must beep"])
    y = table(fig, 12, y, [6, 28, 92, 40], ["", "probes", "what", ""], rows, rh=5.4, fs=8)
    para(fig, 12, y - 5, [
        "# 3. Neighbours",
        "☐ Slide the two probes down each block of strips, always on two neighbouring rows: columns A–E, H–L, Q–U, X–AB. "
        "Nothing may beep. (A slow blip through C1, or a resistance reading, is not a beep.)",
        "☐ Look along every row with a lamp: no solder between two strips, no whisker between a strip and a rail, "
        "anywhere: this board has no solder bridges at all.",
    ], width=112)
    book.done(fig)


def power_up(book):
    fig = book.page("Power up, one thing at a time",
                    "Do not skip the order: the buck can arrive set to a voltage that kills the ESP32.")
    para(fig, 12, 268, [
        "# A. 19 V only. No modules, no motor, no sensors, JP1 cap OFF",
        "☐ PSU wires into J1: + in the lower pole (AB17), − in the upper pole (AB19). Switch on.",
        "☐ Black probe on the J1 − screw for every reading below. Red on D1's bent-over lead (the band end): about 18.7 V. "
        "Zero? The PSU wires are swapped, or D1 is.",
        "☐ Red on JP1's lower pin (C2): turn the buck's small screw until it reads 5.0 V.",
        "☐ Red on JP1's upper pin (C3): 0 V. Put the cap on: 5.0 V. Switch off.",
        "# B. ESP32",
        "☐ Plug in U1, USB-C towards the bottom edge. JP1 cap on. Switch on: its LED lights, and rail hole G22 "
        "(copper side) reads 3.3 V.",
        "☐ To use USB while the 19 V is on: pull the JP1 cap FIRST. It sits right beside the USB port. Never leave the cap off "
        "with USB unplugged while the 19 V is on.",
        "# C. TMC2209, motor still unplugged",
        "☐ Switch off. Plug in U3, EN and VM at the top. Switch on.",
        "☐ Set the current: measure between the small screw on the module and GND, turn to 1.13 V (0.8 A).",
        "☐ JP1 cap off, USB in, then run: python3 firmware/scripts/board_check.py /dev/ttyACM0",
        "# D. Motor",
        "☐ Find the two coils with the meter: about 2.5 ohm within a coil, open between coils.",
        "☐ Switch OFF. Plug the motor on J2. From the bottom: 1B, 1A, 2A, 2B. One coil on the lower two pins, the other coil on "
        "the upper two. If the plug has another order, move its crimped wires.",
        "☐ Turns the wrong way? Switch off and swap the two wires of ONE coil.",
        "☐ Never plug or unplug the motor while the 19 V is on: it kills the driver.",
        "# E. Sensors",
        "☐ J3 from the bottom: L signal, H signal, GND, 5 V. Both sensors share GND and 5 V.",
        "☐ Red on the lower lead of RSL (C10, sensor L), then of RSH (D11, sensor H): about 3.3 V dry, about 0 V wet.",
    ], width=112, fs=9, gap=2.0)
    book.done(fig)


def net_map(book):
    fig = book.page("Finding a fault: the finished board, by net",
                    "Same colours as in the steps. Every hole on a tinted strip or rail is the same point electrically.")
    vw = 172.0
    vh = vw * (BOARD_H + 10.4) / (BOARD_W + 11)
    for m, yy in ((False, 270 - vh), (True, 262 - 2 * vh)):
        v = View(axes(fig, 19, yy, vw, vh), m, fs=1.2)
        finished(v, m)
    book.done(fig)


def finished(v, m):
    v.base(nets=True)
    if not m:
        for w in LINKS:
            v.link(w)
        for p in PARTS:
            v.part(p, pads=False)
            named = PARTS[p]["kind"] in ("module", "term", "hdr") and p != "JP1"      # pin name inside the pad
            for n, h in PARTS[p]["pins"].items():
                v.pad(h, net_col(net_of(h)) if net_of(h) else "#888", label=False,
                      text={"GND2": "GND"}.get(n, n) if named else None)
    else:
        for h, who in USED.items():
            v.pad(h, net_col(net_of(h)) if net_of(h) else "#888")


# --------------------------------------------------------------------------
# electronics.md
# --------------------------------------------------------------------------
def components_table():
    out = ["| Ref | Value | Type | Fitting | Holes | What it does |", "|---|---|---|---|---|---|"]
    for p, (val, typ, fit, role) in S.COMPONENTS.items():
        out.append(f"| {p} | {val} | {typ} | {fit} | {part_holes(p).replace('   ', ', ')} | {role} |")
    return "\n".join(out)


def jumper_table():
    out = ["| | From → to | Net | Hole to hole | What it does |", "|---|---|---|---|---|"]
    for w, (a, b, net, why) in LINKS.items():
        out.append(f"| {w} | {a} → {b} | {net} | {S.link_mm(w):.1f} mm | {why} |")
    return "\n".join(out)


def update_doc():
    path = os.path.join(DOC, "electronics.md")
    s = open(path).read()
    for key, fn in (("components", components_table), ("jumpers", jumper_table)):
        a, b = f"<!-- {key}:begin (generated by cad/stripboard.py) -->", f"<!-- {key}:end -->"
        if a not in s:
            print(f"  WARNING: no {key} markers in docs/electronics.md")
            continue
        i, j = s.index(a) + len(a), s.index(b)
        s = s[:i] + "\n" + fn() + "\n" + s[j:]
    if s != open(path).read():
        open(path, "w").write(s)
        print("  tables -> docs/electronics.md")


def big_picture(m):
    fig = plt.figure(figsize=(14, 14 * (BOARD_H + 10.4) / (BOARD_W + 11)))
    finished(View(fig.add_axes((0, 0, 1, 1)), m, fs=2.4), m)
    fig.savefig(os.path.join(OUT, "board_copper.png" if m else "board_components.png"), dpi=110)
    plt.close(fig)


def job(j):
    fn, arg = j
    if fn == "picture":
        return big_picture(arg)
    if fn == "step":
        return step_page(Book(arg + 3), arg)
    globals()[fn](Book(arg))


def main():
    d = os.path.join(OUT, "soldering")
    os.makedirs(d, exist_ok=True)
    for f in glob.glob(os.path.join(d, "page_*.p[nd][gf]")):
        os.remove(f)
    n = len(STEPS)
    jobs = [("cover", 1), ("prepare", 2), ("template", 3)] + [("step", k) for k in range(1, n + 1)] + \
        [("checks", n + 4), ("power_up", n + 5), ("net_map", n + 6), ("picture", False), ("picture", True)]
    with multiprocessing.Pool(min(6, max(1, (os.cpu_count() or 2) // 2))) as pool:     # half the cores at most
        pool.map(job, jobs, chunksize=1)
    pdfs = [os.path.join(d, f"page_{k:02d}.pdf") for k in range(1, n + 7)]
    subprocess.run(["pdfunite", *pdfs, os.path.join(OUT, "soldering_guide.pdf")], check=True)
    for f in pdfs:
        os.remove(f)
    print(f"  soldering guide, {len(pdfs)} pages -> docs/electronics/soldering_guide.pdf")
    update_doc()


if __name__ == "__main__":
    main()
