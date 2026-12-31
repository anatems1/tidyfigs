"""Prototypes for passage L (study selection, as in every systematic review). Run: python ../../scripts/prototype.py .

All sizes and remainders are computed from the numbers of the passage, so a wrong subtraction would show up as an assertion.
"""
import math
from figlib import *

FOUND, DUP, SCREENED, OUT1, READ, OUT2, KEPT = 1284, 312, 972, 821, 151, 109, 42
WHY = [("wrong people", 48), ("no control group", 37), ("no sleep data", 24)]
assert FOUND - DUP == SCREENED and SCREENED - OUT1 == READ and READ - OUT2 == KEPT == READ - sum(n for _, n in WHY)
STAGES = [("database", "Records found", FOUND), ("filter", "Titles and abstracts", SCREENED), ("book-open", "Read in full", READ), ("circle-check", "Trials included", KEPT)]


def v1(d):
    """The classic flow: stages down the left, what is left out on the right."""
    outs = [("duplicates", DUP, None), ("not relevant", OUT1, None), ("excluded", OUT2, WHY)]
    for i, (ic, t, n) in enumerate(STAGES):
        y = 24 + i * 104; last = i == 3
        d.rect(24, y, 330, 68, fill="algos" if last else "background", stroke="algos" if last else "primary", rounded=True, id=f"s{i}")
        c = "background" if last else "primary"
        d.pictogram(ic, 62, y + 34, 34, color=c)
        d.text(t, 94, y + 34, anchor="w", size="body", color=c); d.text(f"**{n:,}**", 338, y + 34, anchor="e", size="title", color=c)
        if i: d.edge([], src=f"s{i - 1}", tgt=f"s{i}", exit=(.5, 1), entry=(.5, 0), color="primary", sw="thick")
    for i, (t, n, why) in enumerate(outs):
        y = 24 + i * 104 + 86
        d.dot(189, y, 4, fill="clips"); d.edge([(189, y), (430, y)], color="clips", sw="normal")
        d.text(f"**{n}** {t}", 440, y, anchor="w", size="body", color="clips")
        for k, (r, m) in enumerate(why or []): d.text(f"{m}  {r}", 440, y + 22 + 18 * k, anchor="w", size="small", color="neutral")


def v2(d):
    """A funnel whose width is the number of records: the eye sees where most are lost."""
    x0, x1, mid, full = 96, 684, 172, 230
    X = [x0 + (x1 - x0) * i / 3 for i in range(4)]
    h = [full * n / FOUND for *_, n in STAGES]
    for i in range(3):
        a, b, m = X[i], X[i + 1], (X[i] + X[i + 1]) / 2
        top = [(a, mid - h[i] / 2)] + [(a + (b - a) * t / 10, mid - (h[i] + (h[i + 1] - h[i]) * (1 - math.cos(math.pi * t / 10)) / 2) / 2) for t in range(1, 11)]
        d.freeform(top + [(x, 2 * mid - y) for x, y in reversed(top)], fill="figs" if i < 2 else "algos", fill_opacity=[22, 38, 60][i], id="flow")
        lost = [DUP, OUT1, OUT2][i]
        y = mid - (0 if i < 2 else 70)
        d.text(f"**−{lost}**", m - (16 if i == 1 else 0), y - 9, size="heading", color="clips")
        d.text(["duplicates", "not relevant", "excluded"][i], m - (16 if i == 1 else 0), y + 11, size="small", color="text")
    for i, (ic, t, n) in enumerate(STAGES):
        d.line([(X[i], mid - h[i] / 2), (X[i], mid + h[i] / 2)], color="primary", sw="heavy")
        up = mid - h[i] / 2
        d.text(f"**{n:,}**", X[i], up - 18, size="kpi" if i in (0, 3) else "title", color="algos" if i == 3 else "primary")
        d.text(t, X[i], 316, size="body"); d.pictogram(ic, X[i], 350, 30, color="algos" if i == 3 else "primary")


def v3(d):
    """One dot per record: nothing is a bar, everybody counts."""
    kinds = [(KEPT, "algos", "included"), (OUT2, "clips", "read, then excluded"), (OUT1, "figs", "excluded by title or abstract"), (DUP, "neutral", "duplicates")]
    cols, step = 72, 10.2; n = 0
    for k, hue, _ in kinds:
        for _ in range(k):
            d.dot(28 + (n // 18) * step, 32 + (n % 18) * step, 3.9, fill=hue, opacity=None if hue in ("algos", "clips") else 45); n += 1
    assert n == FOUND
    y = 246
    for (k, hue, t), x in zip(kinds, (24, 209, 394, 579)):
        d.dot(x + 8, y, 7, fill=hue); d.text(f"**{k}**", x + 22, y, anchor="w", size="heading", color=hue if hue != "neutral" else "text"); d.text(t, x, y + 24, anchor="w", size="small")
    d.text(f"**{FOUND:,} records, one dot each.** Only 1 in {round(FOUND / KEPT)} made it into the review.", 24, 306, anchor="w", size="body")


INFERRED = ["v2: the width of the band is proportional to the number of records", f"v3: 'only 1 in {round(FOUND / KEPT)}' = 1,284 / 42, rounded"]
ALLOWED_TERMS = ["dot", "each", "found", "relevant", "made", "only", "into", "title", "abstract", "one"]

VARIANTS = [
    dict(key="v1", name="flow", size=(660, 420), build=v1, about="Stages and exclusions, the layout that review guidelines ask for.",
         caption="Selection of studies: 42 of 1,284 records were included."),
    dict(key="v2", name="funnel", size=(780, 380), build=v2, about="A band as wide as the number of records left.",
         caption="Most records were excluded by title and abstract."),
    dict(key="v3", name="dots", size=(780, 330), build=v3, about="Every record is a dot, coloured by its fate.",
         caption="Each dot is one of the 1,284 records found."),
]
