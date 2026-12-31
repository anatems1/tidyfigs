"""Graphical abstract for anyone: why slowing an epidemic matters. Everything that looks like data is computed here.

Shows a computed tree of dots, areas and curves as native shapes (d.freeform), an isotype chart, and one takeaway line.
The model is the textbook SIR model with a mean infectious time of 7 days; R0 and the capacity line are assumptions, not data on a real disease.

    python I_flatten_the_curve.py [--out flatten_the_curve.drawio] [--theme FILE]
"""
import argparse, math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
from drawio_kit import Diagram
from figlib import *
ap = argparse.ArgumentParser(); ap.add_argument("--out", default="flatten_the_curve.drawio")
ap.add_argument("--theme", default=os.path.join(HERE, "..", "assets", "themes", "tidytools.yaml")); A = ap.parse_args()

FAST, SLOW, WEEK, CAPACITY = 2.6, 1.5, 7.0, 0.10                       # R0 without and with precautions; days infectious; beds


def sir(r0, days=200, dt=0.1, i0=0.001):
    """Share infected on each day, and the share that ever gets infected."""
    s, i, out = 1 - i0, i0, [i0]
    for n in range(1, int(days / dt) + 1):
        new, rec = r0 / WEEK * s * i * dt, i / WEEK * dt
        s, i = s - new, i + new - rec
        if n % round(1 / dt) == 0: out.append(i)
    return out, 1 - s


(fast, all_fast), (slow, all_slow) = sir(FAST), sir(SLOW)
HOT, COOL = "clips", "figs"
d = Diagram(780, 460, theme=A.theme)

# ---- one case, four rounds later: rings of dots, every dot joined to the one that infected it
def tree(cx, cy, r0, hue, step=23):
    rings = [round(r0 ** k) for k in range(5)]
    parent = [[j * rings[k - 1] // n for j in range(n)] for k, n in enumerate(rings) if k]        # who infected whom
    ang = [[2 * math.pi * (j + .5) / rings[-1] - math.pi / 2 for j in range(rings[-1])]]             # outer ring: evenly around
    for k in range(3, -1, -1):                                                                     # inner rings: amid their children
        kids = [[a for a, p in zip(ang[0], parent[k]) if p == j] for j in range(rings[k])]
        ang.insert(0, [sum(c) / len(c) for c in kids])
    P = [[(cx + step * k * math.cos(a), cy + step * k * math.sin(a)) for a in ring] for k, ring in enumerate(ang)]
    for k in range(1, 5):
        for p, j in zip(P[k], parent[k - 1]): d.line([P[k - 1][j], p], color=hue, sw="thin", opacity="strong")
    for ring in P[1:]:
        for x, y in ring: d.dot(x, y, 4.6, fill=hue)
    d.circle(cx, cy, 9, fill="primary", stroke="none")
    return rings[-1]


for y, r0, hue, name in ((104, FAST, HOT, "no precautions"), (324, SLOW, COOL, "with precautions")):
    n = tree(120, y, r0, hue)
    d.text(f"**{name}**", 226, y - 34, anchor="w", size="label", color=hue)
    d.text(f"{r0} each", 226, y - 12, anchor="w", size="small", color="neutral")
    d.text(f"**{n}**", 226, y + 18, anchor="w", size="kpi", color=hue)
    d.text("new cases in\nthe 4th round", 226, y + 52, anchor="w", size="small", color="neutral")

# ---- the two epidemics
X0, X1, Y0, Y1, TOP = 366, 752, 262, 40, 0.27
X = lambda t: X0 + (X1 - X0) * t / 200
Y = lambda v: Y0 - (Y0 - Y1) * v / TOP
for run, hue in ((fast, HOT), (slow, COOL)):
    pts = [(X(t), Y(run[t])) for t in range(0, 201, 2)]
    d.freeform([(X0, Y0), *pts, (X1, Y0)], fill=hue, fill_opacity="tint", id="area")
    d.freeform(pts, smooth=True, closed=False, stroke=hue, sw="heavy", id="curve")
d.line([(X0, Y(CAPACITY)), (X1, Y(CAPACITY))], color="primary", sw="normal", dashed=True)
d.text("**what clinics can handle**", X1, Y(CAPACITY) - 11, anchor="e", size="small")
d.pictogram("hospital", X1 - 14, Y(CAPACITY) - 38, 28, color="primary")
d.line([(X0, Y0), (X1, Y0)], color="primary")
for t in (0, 50, 100, 150, 200): d.text(str(t), X(t), Y0 + 12, size="small", color="neutral")
d.text("days", X(174), Y0 + 12, size="small", color="neutral")
d.text("infected at the same time", X0, 20, anchor="w", size="small", color="neutral")
for run, hue, dx, dy in ((fast, HOT, 14, 4), (slow, COOL, 30, -16)):
    t = max(range(201), key=run.__getitem__)
    d.dot(X(t), Y(run[t]), 5, fill="background", stroke=hue, sw="thick")
    d.text(f"**{run[t]:.0%}**", X(t) + dx, Y(run[t]) + dy, anchor="w", size="heading", color=hue)

# ---- of 50 people
for x, share, hue in ((366, all_fast, HOT), (576, all_slow, COOL)):
    k = round(50 * share)
    isotype(d, x, 300, "user", k, 50, cols=10, size=14, gap=3.6, on=hue, solid=True)
    d.text(f"**{k} of 50** ever infected", x, 402, anchor="w", size="small", color=hue)

d.text("**Slower is smaller:** the same illness, but the clinics keep up.", 28, 440, anchor="w", size="body")
d.save(A.out)
