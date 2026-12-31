"""How attention works, on one sentence: arcs, a heat map and an annotated equation from the same numbers.

The vectors are small and made up (they are printed in the figure's script, not hidden); every weight is computed from them
with softmax(Q K^T / sqrt(d)), and arcs, cells and the bold number all read that result.

    python K_attention.py [--out attention.drawio]
"""
import argparse, math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
from drawio_kit import Diagram, Theme
from figlib import *
ap = argparse.ArgumentParser(); ap.add_argument("--out", default="attention.drawio"); A = ap.parse_args()

WORDS = "The cat sat down because it was tired".split()
#        a thing, an animal, an action, a state           what the word offers (key) and what it looks for (query)
K = [(0, 0, 0, .2), (2, 3, 0, 0), (0, 0, 3, 0), (0, 0, 1, .4), (0, 0, .4, .4), (1, .6, 0, 0), (0, 0, .8, .6), (0, .8, 0, 3)]
Q = [(2, 1, 0, 0), (0, 1, 2, 1), (1, 2, .5, 0), (0, 0, 3, 0), (0, 0, 2, 2), (2, 2, 0, .4), (.6, .6, 0, 2), (1, 2, 0, .6)]
D = 4
def softmax(v):
    e = [math.exp(x) for x in v]; return [x / sum(e) for x in e]
W = [softmax([sum(a * b for a, b in zip(q, k)) / math.sqrt(D) for k in K]) for q in Q]
IT = WORDS.index("it"); best = max(range(len(WORDS)), key=W[IT].__getitem__)

d = Diagram(780, 486, theme=Theme.load(os.path.join(HERE, "..", "assets", "themes", "tidytools.yaml"), overrides=dict(sizes=dict(rule=27))))
d.rect(0, 0, 780, 196, fill="paper", stroke="none")
d.text("**What does “it” mean here?**", 24, 26, anchor="w", size="heading")
# ---- the sentence, and arcs as thick as their weight
w0 = [max(46, 11 * len(w) + 22) for w in WORDS]; gap = 14; x = (780 - sum(w0) - gap * (len(w0) - 1)) / 2; X = []
for w in w0: X.append(x + w / 2); x += w + gap
for j in sorted(range(len(WORDS)), key=lambda j: W[IT][j]):
    if j == IT: continue
    h = 22 + .22 * abs(X[IT] - X[j]); hot = j == best
    d.freeform([(X[IT] + (X[j] - X[IT]) * t / 16, 148 - h * math.sin(math.pi * t / 16) ** .8) for t in range(17)], smooth=True, closed=False,
               stroke="clips" if hot else "neutral", sw=1 + 11 * W[IT][j], stroke_opacity=None if hot else 45, id="arc")
for j, (w, word) in enumerate(zip(w0, WORDS)):
    hue = "figs" if j == IT else "clips" if j == best else None
    d.rect(X[j] - w / 2, 148, w, 36, f"**{word}**" if hue else word, fill=hue or "background", color="background" if hue else "text", stroke=hue or "neutral", rounded=18, size="body")
d.text(f"**{W[IT][best]:.0%}** of its attention\ngoes to “{WORDS[best]}”", 756, 40, anchor="e", size="body", color="clips")

# ---- the same numbers for every word
c, gx, gy = 24, 104, 232
d.text("every row: where one word looks", gx - 80, gy - 16, anchor="w", size="small", color="neutral")
for i, a in enumerate(WORDS):
    d.text(f"**{a}**" if i == IT else a, gx - 8, gy + c * (i + .5), anchor="e", size="small", color="figs" if i == IT else "text")
    for j in range(len(WORDS)):
        d.rect(gx + c * j, gy + c * i, c - 2, c - 2, fill="figs", fill_opacity=round(4 + 96 * W[i][j]), stroke="none", rounded=3, id=f"w{i}{j}")
for j, a in enumerate(WORDS):                                             # upright words under the columns
    n = 8 * len(a) + 6
    d.text(f"**{a}**" if j == best else a, gx + c * j + 11, gy + 8 * c + 4 + n / 2, w=n, h=16, align="right", size="small", color="clips" if j == best else "text", rotation=-90)
d.rect(gx - 3, gy + c * IT - 3, 8 * c + 4, c + 4, fill="none", stroke="clips", sw="thick", rounded=5, id="row")

# ---- the rule
d.equation(r"\mathrm{softmax}\!\left(\frac{Q\,K^{\top}}{\sqrt{d}}\right) V", 556, 268, w=290, h=84, size="rule")
for x, name, sub, hue, ic in ((392, "Query", "what am I\nlooking for?", "figs", "search"), (556, "Key", "what do I\noffer?", "clips", "key"), (720, "Value", "what do I\npass on?", "algos", "gift")):
    d.circle(x, 356, 24, fill=hue, stroke="none"); d.pictogram(ic, x, 356, 27, color="background")
    d.text(f"**{name}**", x, 394, size="body", color=hue); d.text(sub, x, 422, size="small", color="neutral")
d.save(A.out)
