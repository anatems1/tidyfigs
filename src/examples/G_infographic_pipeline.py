"""Infographic redesign of a text-card pipeline figure (mode C, "redesign" fidelity).

Before: 5 boxes of bullet text (parser names, file names, code names). After: illustrated source
tiles -> six icon circles on a track -> database. One word per step, numbers only where they carry
the method (< 3 sentences, cos >= 0.55, < 64 tokens). Every icon is drawn from primitives, so the
previewer and draw.io match. Built on the print_780 theme (780 px wide -> 9.6 pt labels at 6.5 in).

    python G_infographic_pipeline.py [--out pipeline.drawio]
"""
import argparse, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
from drawio_kit import Diagram
from figlib import *
THEME = os.path.join(HERE, "..", "assets", "themes", "print_780.yaml")
ap = argparse.ArgumentParser(); ap.add_argument("--out", default="pipeline_infographic.drawio"); A = ap.parse_args()
d = Diagram(780, 452, theme=THEME, math=True)
BG = "background"
def page(cx, cy, col, fill="background", w=34, h=44, lines=3, lc=None):
    d.rect(cx - w / 2, cy - h / 2, w, h, fill=fill, stroke=col, sw="normal", rounded=3)
    for i in range(lines):
        y = cy - h / 2 + 12 + i * 9
        d.line([(cx - w / 2 + 7, y), (cx + w / 2 - 7, y)], color=lc or col, sw="normal")
def xmark(cx, cy, r, col):
    d.line([(cx - r, cy - r), (cx + r, cy + r)], color=col, sw="thick")
    d.line([(cx - r, cy + r), (cx + r, cy - r)], color=col, sw="thick")
# ---------- row 1: sources and parsing
def tile(x, hue, cap):
    d.rect(x, 20, 104, 112, fill=hue, fill_opacity="wash", stroke="none", rounded=8)
    d.text(cap, x + 52, 116, size="label")
    return x + 52, 64
# academic papers: stacked pages
cx, cy = tile(12, "primary", "papers")
for k in (2, 1, 0):
    page(cx - 6 + k * 6, cy - 6 + k * 6, "primary")
d.edge([(122, 76), (138, 76)], color="primary", sw="thick")
# layout-aware: page with blocks
cx, cy = tile(142, "primary", "layout blocks")
d.rect(cx - 20, cy - 26, 40, 52, fill=BG, stroke="primary", sw="normal", rounded=3)
d.rect(cx - 14, cy - 20, 28, 12, fill="primary", fill_opacity="soft", stroke="none")
d.rect(cx - 14, cy - 4, 12, 22, fill="secondary", fill_opacity="soft", stroke="none")
d.rect(cx + 2, cy - 4, 12, 22, fill="green", fill_opacity="soft", stroke="none")
d.edge([(252, 76), (268, 76)], color="primary", sw="thick")
# OCR fallback: magnifier on page
cx, cy = tile(272, "primary", "OCR fallback")
page(cx - 8, cy, "primary")
d.rect(cx - 2, cy - 14, 26, 26, shape="ellipse", fill=BG, stroke="primary", sw="thick")
d.line([(cx + 20, cy + 10), (cx + 30, cy + 22)], color="primary", sw="heavy")
# industry manuals: single report
cx, cy = tile(426, "secondary", "manuals")
page(cx, cy, "secondary", w=40, h=52, lines=4)
d.edge([(536, 76), (552, 76)], color="secondary", sw="thick")
# tables out
cx, cy = tile(556, "secondary", "tables out")
for r in range(3):
    for c in range(3):
        d.rect(cx - 21 + c * 14, cy - 18 + r * 12, 14, 12, fill=BG, stroke="secondary", sw="thin")
xmark(cx, cy - 2, 16, "purple")
# images out
cx, cy = tile(664, "secondary", "images out")
d.rect(cx - 22, cy - 18, 44, 34, fill=BG, stroke="secondary", sw="normal", rounded=3)
d.line([(cx - 18, cy + 12), (cx - 4, cy - 4), (cx + 6, cy + 6), (cx + 12, cy), (cx + 18, cy + 12)], color="secondary", sw="normal")
d.dot(cx + 10, cy - 10, r=3, fill="secondary")
xmark(cx, cy - 1, 16, "purple")
# converge into track
d.line([(194, 140), (194, 160)], color="primary", sw="thick")
d.line([(608, 140), (608, 160), (56, 160)], color="secondary", sw="thick")
d.line([(194, 160), (56, 160)], color="primary", sw="thick")
d.edge([(56, 160), (56, 184)], color="primary", sw="thick")
# ---------- row 2: six transforms on a track
TY = 228; R = 40
xs = [16 + R + i * ((748 - 2 * R) / 5) for i in range(6)]
d.line([(xs[0], TY), (xs[-1], TY)], color="primary", sw="heavy")
names = ["normalize", "heal", "filter", "dedupe", "merge", "threshold"]
tags = ["", "", "< 3 sentences", "", "\\(\\cos\\geq 0.55\\)", "< 64 tokens"]
for i, (cx, nm, tg) in enumerate(zip(xs, names, tags)):
    d.rect(cx - R, TY - R, 2 * R, 2 * R, shape="ellipse", fill="primary", stroke=BG, sw="heavy")
    d.text(f"**{nm}**", cx, TY + R + 16, size="label")
    if tg:
        d.text(tg, cx, TY + R + 38, size="label", color="secondary")
    c, y = cx, TY
    if i == 0:      # page with header/footer stripped
        d.rect(c - 14, y - 20, 28, 40, fill="none", stroke=BG, sw="normal", rounded=2)
        d.line([(c - 8, y - 4), (c + 8, y - 4)], color=BG, sw="normal"); d.line([(c - 8, y + 4), (c + 8, y + 4)], color=BG, sw="normal")
        d.line([(c - 10, y - 13), (c + 10, y - 13)], color=BG, sw="normal", dashed=True)
        d.line([(c - 10, y + 13), (c + 10, y + 13)], color=BG, sw="normal", dashed=True)
    elif i == 1:    # broken line rejoined
        d.line([(c - 24, y), (c - 7, y)], color=BG, sw="heavy"); d.line([(c + 7, y), (c + 24, y)], color=BG, sw="heavy")
        d.rect(c - 8, y - 8, 16, 16, shape="ellipse", fill="none", stroke=BG, sw="thick")
    elif i == 2:    # funnel
        d.line([(c - 22, y - 16), (c + 22, y - 16)], color=BG, sw="thick")
        d.line([(c - 22, y - 16), (c - 4, y + 4), (c - 4, y + 18)], color=BG, sw="thick")
        d.line([(c + 22, y - 16), (c + 4, y + 4), (c + 4, y + 18)], color=BG, sw="thick")
        for dx in (-12, 0, 12):
            d.dot(c + dx, y - 24, r=2.5, fill=BG)
    elif i == 3:    # duplicate page crossed out
        d.rect(c - 4, y - 20, 22, 30, fill="none", stroke=BG, sw="normal", rounded=2)
        d.rect(c - 18, y - 10, 22, 30, fill="primary", stroke=BG, sw="normal", rounded=2)
        d.line([(c, y - 16), (c + 22, y + 14)], color=BG, sw="thick") if False else None
        xmark(c + 7, y - 5, 8, BG)
    elif i == 4:    # two blocks merge into one
        d.rect(c - 26, y - 16, 14, 12, fill=BG, stroke="none"); d.rect(c - 26, y + 4, 14, 12, fill=BG, stroke="none")
        d.line([(c - 10, y - 10), (c - 2, y)], color=BG, sw="normal"); d.line([(c - 10, y + 10), (c - 2, y)], color=BG, sw="normal")
        d.rect(c + 2, y - 14, 24, 28, fill=BG, stroke="none")
    else:           # short chunks cut off
        for k, h in enumerate([10, 26, 18, 30]):
            d.rect(c - 22 + k * 12, y + 16 - h, 9, h, fill=BG, stroke="none", opacity=45 if h < 15 else None)
        d.line([(c - 26, y + 3), (c + 26, y + 3)], color=BG, sw="normal", dashed=True)
# ---------- row 3: clean corpus (after the last step)
OY = 352; cx = xs[-1]
d.edge([(cx, TY + R + 52), (cx, OY - 4)], color="primary", sw="thick")
d.rect(cx - 30, OY + 8, 60, 52, fill="primary", stroke="none")
for yy in (OY + 8, OY + 26, OY + 44):
    d.rect(cx - 30, yy - 8, 60, 16, shape="ellipse", fill="primary", stroke=BG, sw="normal")
d.rect(cx - 30, OY + 52, 60, 16, shape="ellipse", fill="primary", stroke="primary", sw="normal")
d.text("**clean corpus**", cx - 44, OY + 26, anchor="e", size="label")
d.text("for topic modeling & probes", cx - 44, OY + 48, anchor="e", size="label", color="text")
d.save(A.out)
