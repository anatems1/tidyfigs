"""Teaching figure from pictograms (tidytools theme): how two sentences become one identical count vector.

Shows picto_flow, token_row, isotype-style reuse of one drawing per idea, and the rule that numbers are computed,
not typed: the counts and the cosine come from the sentences below.

    python H_pictogram_explainer.py [--out bag_of_words.drawio]
"""
import argparse, math, os, sys
from collections import Counter
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
from drawio_kit import Diagram
from figlib import *
THEME = os.path.join(HERE, "..", "assets", "themes", "tidytools.yaml")
ap = argparse.ArgumentParser(); ap.add_argument("--out", default="bag_of_words.drawio"); A = ap.parse_args()

S = ["the beam supports the column", "the column supports the beam"]
vocab = sorted(set(" ".join(S).split()))
V = [[Counter(s.split())[w] for w in vocab] for s in S]
cos = sum(a * b for a, b in zip(*V)) / math.prod(math.sqrt(sum(a * a for a in v)) for v in V)

d = Diagram(780, 470, theme=THEME)
picto_flow(d, 90, 690, 48, [("file-text", "sentence"), ("scissors", "split"), ("list", "vocabulary"),
                            ("calculator", "count"), ("vector", "vector")], r=27, highlight=3)
HUE = {"beam": "figs", "column": "clips"}
for i, (s, v) in enumerate(zip(S, V)):
    y = 150 + i * 118
    d.rect(20, y, 740, 100, fill="paper", stroke="none", rounded=True)
    # the drawing carries the meaning that the counts will lose: what sits on what
    top, low = ("beam", "column") if i == 0 else ("column", "beam")
    d.pictogram(low, 66, y + 31, 38, color=HUE[low]); d.pictogram(top, 66, y + 70, 38, color=HUE[top])
    token_row(d, 116, y + 35, s.split(), marks=HUE)
    d.pictogram("arrow-right", 490, y + 50, 26, color="neutral")
    for j, (w, c) in enumerate(zip(vocab, v)):
        x = 526 + j * 56
        d.rect(x, y + 34, 48, 40, f"**{c}**", fill="background", stroke=HUE.get(w, "neutral"), sw="normal", rounded=6, size="heading")
        d.text(w, x + 24, y + 20, size="small", color=HUE.get(w, "neutral"))
d.rect(20, 392, 740, 60, fill="amber", fill_opacity="tint", stroke="none", rounded=True)
d.pictogram("equal", 56, 422, 30, color="primary")
d.text(f"**Same counts, opposite load path.** Cosine similarity {cos:.2f}: order is lost.", 88, 422, anchor="w", size="body")
d.save(A.out)
