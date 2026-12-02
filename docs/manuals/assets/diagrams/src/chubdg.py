"""Shared drawing helpers for the matplotlib diagrams (sequence diagrams, folder trees).
Palette: one accent (teal #0F766E) plus greys, white background, Carlito (same family as the documents)."""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle

TEAL, TEAL_BG, INK, GREY, MID, LIGHT = "#0F766E", "#E6F4F2", "#1F2937", "#6B7280", "#9CA3AF", "#F3F4F6"
plt.rcParams["font.family"] = ["Carlito", "DejaVu Sans"]
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


class Seq:
    """A sequence diagram. Lanes are columns; every call adds one row. Heights are in inches."""

    def __init__(self, name, lanes, width=7.6, fs=9.5, lane_ratio=None):
        self.name, self.fs, self.W = name, fs, width
        self.lanes = [k for k, _ in lanes]
        self.labels = dict(lanes)
        ratio = lane_ratio or [1] * len(lanes)
        tot = sum(ratio)
        edges, acc = [], 0.0
        for r in ratio:
            edges.append((acc + r / 2) / tot * (width - 0.2) + 0.1)
            acc += r
        self.x = dict(zip(self.lanes, edges))
        self.lh = fs * 1.28 / 72          # one text line in inches
        self.head_h = 0.62
        self.y = self.head_h + 0.18
        self.ops, self.n, self.frames, self.warnings = [], 0, [], []

    # ---- rows
    def _h(self, text, extra=0.16):
        return max(0.30, (text.count("\n") + 1) * self.lh + extra)

    def msg(self, a, b, text, kind="call", accent=False, num=True):
        """kind: call (solid arrow), ret (dashed arrow), self (arrow back to the same lane)."""
        if num and kind != "ret":
            self.n += 1
            text = f"{self.n}. {text}"
        h = self._h(text)
        if a == b:
            kind = "self"
            h = max(h, 0.34)
        self.ops.append(("msg", self.y, h, a, b, text, kind, accent))
        self.y += h + 0.05

    def note(self, a, b, text, accent=False):
        h = self._h(text, 0.2)
        self.ops.append(("note", self.y, h, a, b, text, accent))
        self.y += h + 0.1

    def gap(self, h=0.12):
        self.y += h

    def frame_start(self, title):
        self.frames.append([title, self.y])
        self.y += 0.28

    def frame_end(self):
        title, y0 = self.frames.pop()
        self.ops.append(("frame", y0, self.y - y0 + 0.02, title))
        self.y += 0.14

    # ---- drawing
    def render(self):
        H = self.y + 0.1
        fig = plt.figure(figsize=(self.W, H))
        ax = fig.add_axes([0, 0, 1, 1])
        ax.set_xlim(0, self.W)
        ax.set_ylim(H, 0)
        ax.axis("off")
        for k in self.lanes:        # lifelines then headers
            ax.plot([self.x[k]] * 2, [self.head_h, H - 0.05], color=MID, lw=0.8, ls=(0, (4, 3)), zorder=1)
        for k in self.lanes:
            lw = (self.W - 0.2) / len(self.lanes) - 0.14
            ax.add_patch(FancyBboxPatch((self.x[k] - lw / 2, 0.08), lw, self.head_h - 0.14,
                                        boxstyle="round,pad=0.0,rounding_size=0.06", fc=TEAL, ec=TEAL, zorder=3))
            ax.text(self.x[k], 0.08 + (self.head_h - 0.14) / 2, self.labels[k], ha="center", va="center",
                    color="white", fontsize=self.fs, fontweight="bold", zorder=4, linespacing=1.1)
        for op in self.ops:
            if op[0] == "frame":
                _, y0, h, title = op
                ax.add_patch(Rectangle((0.04, y0), self.W - 0.08, h, fc="none", ec=GREY, lw=0.9, zorder=0))
                ax.text(0.1, y0 + 0.05, title, ha="left", va="top", fontsize=self.fs - 0.5, color=GREY,
                        fontstyle="italic", zorder=5)
        for op in self.ops:
            if op[0] == "msg":
                _, y, h, a, b, text, kind, accent = op
                col = TEAL if accent else INK
                xa, xb = self.x[a], self.x[b]
                if kind == "self":
                    ya = y + h - 0.12
                    ax.plot([xa, xa + 0.28, xa + 0.28], [ya - 0.1, ya - 0.1, ya + 0.02], color=col, lw=1.1, zorder=2)
                    ax.annotate("", xy=(xa, ya + 0.02), xytext=(xa + 0.28, ya + 0.02),
                                arrowprops=dict(arrowstyle="-|>", color=col, lw=1.1, mutation_scale=9), zorder=2)
                    t = ax.text(xa + 0.36, y + 0.03, text, ha="left", va="top", fontsize=self.fs, color=col, zorder=5,
                                linespacing=1.18, bbox=dict(fc="white", ec="none", pad=0.6))
                    room = self.W - (xa + 0.36) - 0.05
                else:
                    ya = y + h - 0.06
                    ls = "-" if kind == "call" else (0, (4, 2))
                    ax.annotate("", xy=(xb, ya), xytext=(xa, ya),
                                arrowprops=dict(arrowstyle="-|>", color=col if kind == "call" else GREY, lw=1.15,
                                                ls=ls, mutation_scale=10, shrinkA=0, shrinkB=0), zorder=2)
                    t = ax.text((xa + xb) / 2, y + 0.02, text, ha="center", va="top", fontsize=self.fs,
                                color=col if kind == "call" else GREY, zorder=5, linespacing=1.18,
                                bbox=dict(fc="white", ec="none", pad=0.6))
                    room = abs(xb - xa) + 0.9
                self._check(fig, t, room, text)
            elif op[0] == "note":
                _, y, h, a, b, text, accent = op
                x0, x1 = self.x[a] - 0.5, self.x[b] + 0.5
                x0, x1 = max(0.06, x0), min(self.W - 0.06, x1)
                ax.add_patch(FancyBboxPatch((x0, y), x1 - x0, h, boxstyle="round,pad=0.0,rounding_size=0.05",
                                            fc=TEAL_BG if accent else LIGHT, ec=TEAL if accent else MID, lw=0.9, zorder=3))
                t = ax.text((x0 + x1) / 2, y + h / 2, text, ha="center", va="center", fontsize=self.fs - 0.3,
                            color=INK, zorder=4, linespacing=1.18)
                self._check(fig, t, x1 - x0, text)
        out = os.path.join(OUT, self.name + ".png")
        fig.savefig(out, dpi=200, facecolor="white")
        plt.close(fig)
        for w in self.warnings:
            print("  WARNING wide text:", w)
        print("  wrote", out)

    def _check(self, fig, t, room, text):
        fig.canvas.draw()
        bb = t.get_window_extent(fig.canvas.get_renderer())
        w_in = bb.width / fig.dpi
        if w_in > room + 0.05:
            self.warnings.append(f"{w_in:.2f}in > {room:.2f}in: {text.splitlines()[0][:50]}")
        if bb.x1 / fig.dpi > self.W - 0.02 or bb.x0 < 0:
            self.warnings.append(f"cut off at the edge: {text.splitlines()[0][:50]}")


def tree_figure(name, columns, width=7.8, fs=9.2, row_h=None):
    """Draw folder trees. columns = list of (title, [(depth, label, note, kind)]) ; kind: dir|file|link|accent."""
    rh = row_h or fs * 1.55 / 72
    H = max(len(rows) for _, rows in columns) * rh + 0.9
    fig = plt.figure(figsize=(width, H))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, width)
    ax.set_ylim(H, 0)
    ax.axis("off")
    cw = width / len(columns)
    for ci, (title, rows) in enumerate(columns):
        x0 = ci * cw + 0.08
        ax.add_patch(FancyBboxPatch((x0, 0.08), cw - 0.16, 0.42, boxstyle="round,pad=0,rounding_size=0.06", fc=TEAL, ec=TEAL))
        ax.text(x0 + 0.1, 0.29, title, color="white", fontsize=fs + 0.6, fontweight="bold", va="center")
        for i, (depth, label, note, kind) in enumerate(rows):
            y = 0.7 + i * rh
            x = x0 + 0.12 + depth * 0.2
            colr = TEAL if kind == "accent" else INK
            weight = "bold" if kind in ("dir", "accent") else "normal"
            ax.text(x, y, label, fontsize=fs, color=colr, fontweight=weight, va="center")
            if note:
                ax.text(x0 + (cw - 0.16) * 0.47, y, note, fontsize=fs - 0.9, color=GREY, va="center")
    out = os.path.join(OUT, name + ".png")
    fig.savefig(out, dpi=200, facecolor="white")
    plt.close(fig)
    print("  wrote", out)
