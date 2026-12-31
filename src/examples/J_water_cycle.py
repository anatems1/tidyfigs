"""A landscape instead of boxes: the water cycle, for a classroom wall or a textbook page.

Shows native free-form shapes with gradients (hills, sea, ground water), pictograms, curved arrows, numbered labels.
Every hill and cloud is one draw.io shape: click it and change its colour.

    python J_water_cycle.py [--out water_cycle.drawio]
"""
import argparse, math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
from drawio_kit import Diagram, Theme
from figlib import *
ap = argparse.ArgumentParser(); ap.add_argument("--out", default="water_cycle.drawio"); A = ap.parse_args()
LAND = dict(sky="#dcebfb", haze="#fbf6ea", sea="#4b8fe0", deep="#1d4f9e", leaf="#5fb296", meadow="#8ccab3", fir="#1e6d58", sand="#d9c3a0", soil="#b89c74",
            rock="#a9b7cc", mist="#c9d3e2", rain="#c3cedd", edge="#9db0c9")                 # the colours of this picture, as roles
d = Diagram(780, 440, theme=Theme.load(os.path.join(HERE, "..", "assets", "themes", "tidytools.yaml"), overrides=dict(colors=LAND, sizes=dict(tiny=11))))

d.rect(0, 0, 780, 440, fill="sky", gradient="haze", stroke="none", id="sky")
d.circle(96, 74, 30, fill="amber", stroke="none", id="sun")
for i in range(12):
    a = math.pi * i / 6
    d.line([(96 + 38 * math.cos(a), 74 + 38 * math.sin(a)), (96 + 50 * math.cos(a), 74 + 50 * math.sin(a))], color="amber", sw="heavy")

# ---- land, from far to near
d.freeform([(330, 330), (430, 200), (478, 240), (556, 112), (640, 226), (694, 190), (780, 262), (780, 330)], fill="rock", gradient="mist", id="mountains")
d.freeform([(531, 152), (556, 112), (588, 155), (574, 150), (561, 163), (546, 148)], fill="background", id="snow")
curve = lambda *q: [(x0 + (x1 - x0) * t / 6, y0 + (y1 - y0) * (1 - math.cos(math.pi * t / 6)) / 2) for (x0, y0), (x1, y1) in zip(q, q[1:]) for t in range(7)]  # noqa: E731
d.freeform([(300, 360), *curve((300, 324), (480, 262), (620, 246), (780, 206)), (780, 360)], fill="leaf", gradient="meadow", id="hills")
d.freeform([(270, 440), *curve((270, 344), (480, 336), (780, 312)), (780, 440)], fill="sand", gradient="soil", id="soil")
d.freeform([*curve((270, 414), (520, 384), (780, 362)), *curve((780, 398), (520, 418), (270, 436))], fill="sea", fill_opacity=70, id="ground water")
river = [(566, 250), (540, 264), (556, 276), (500, 290), (512, 303), (440, 315), (310, 330), (310, 342), (452, 326), (534, 310), (522, 294), (580, 280), (560, 266), (582, 249)]
d.freeform(river, smooth=True, fill="sea", id="river")
d.freeform([(0, 440), *[(x, 324 + 3 * math.sin(x / 13)) for x in range(0, 311, 10)], *curve((316, 330), (304, 380), (290, 440))], fill="sea", gradient="deep", id="sea")
for x, y, s in ((66, 352, 1), (150, 374, 1.3), (232, 350, 1), (96, 408, 1.2), (212, 414, 1.1)):
    d.freeform([(x + dx * s, y + 4 * s * math.sin(dx / 5)) for dx in range(0, 41, 4)], smooth=True, closed=False, stroke="background", stroke_opacity=60, id="wave")
d.pictogram("ship", 176, 306, 38, color="primary", fill="background")
for x, y, s in ((632, 230, 30), (662, 220, 38), (696, 214, 32), (730, 200, 42), (424, 266, 26)): d.pictogram("trees", x, y, s, color="fir", fill="meadow")
d.pictogram("house", 384, 294, 26, color="primary", fill="background")


def cloud(x, y, s, hue="background"):
    """The outline around four circles that stand on one line."""
    C = [(-34, 16), (-10, 27), (18, 21), (38, 13)]
    top = lambda u: max((math.sqrt(max(0, r * r - (u - c) ** 2)) for c, r in C if abs(u - c) <= r), default=0)  # noqa: E731
    d.freeform([(x - 50 * s, y + 14 * s), *[(x + u * s, y + (14 - top(u)) * s) for u in range(-49, 51, 3)], (x + 51 * s, y + 14 * s)], fill=hue, stroke="edge", id="cloud")


cloud(262, 92, 1.0); cloud(330, 76, 1.35); cloud(628, 78, 1.7, "rain"); cloud(712, 64, 1.25, "mist")
for i in range(11): d.line([(576 + 13 * i, 108 + 6 * (i % 2)), (569 + 13 * i, 130 + 6 * (i % 2))], color="sea", sw="thick")

# ---- the way of the water
for i, x in enumerate((60, 100, 140)):
    d.freeform([(x + 6 * math.sin(t / 2), 296 - 12 * t) for t in range(0, 11)], smooth=True, closed=False, stroke="clips", sw="thick", id="vapour")
    d.freeform([(x - 7, 180), (x - 1, 166), (x + 7, 178)], fill="clips", id="vapour tip")
d.edge([(170, 150), (206, 112), (230, 96)], color="clips", sw="heavy", route="curved")
d.edge([(410, 58), (470, 42), (532, 56)], color="primary", sw="heavy", route="curved")
d.edge([(566, 334), (574, 350), (568, 384)], color="background", sw="heavy", route="curved")
d.edge([(520, 402), (440, 410), (346, 418)], color="background", sw="heavy", route="curved")
for n, name, sub, x, y in ((1, "Evaporation", "the sun lifts water", 158, 218), (2, "Condensation", "vapour turns into clouds", 250, 138), (3, "Precipitation", "rain and snow", 612, 164),
                           (4, "Run-off", "rivers carry it back", 380, 222), (5, "Infiltration", "the rest sinks in", 590, 344)):
    w = 152 if n != 2 else 172
    d.rect(x, y - 19, w, 38, fill="background", fill_opacity=88, stroke="none", rounded=19)
    badge(d, x + 19, y, n, r=13)
    d.text(f"**{name}**", x + 38, y - 7, anchor="w", size="small"); d.text(sub, x + 38, y + 8, anchor="w", size="tiny", color="neutral")
d.save(A.out)
