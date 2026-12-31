#!/usr/bin/env python3
"""Logos and README banners of the tidytools family, one system for all four tools.

    python tools/brand.py OUT_DIR [--tool tidyfigs|tidyclips|tidyalgos|tidydrafts|tidytools] [--png]

The mark: an ink tile with the same tidy 3-row grid in every logo. Each tool arranges the rows into what it makes
(shapes on a grid, a play button, a ranking with its winner, checked lines of text) and colours one part with its accent.
Letters are outlines (Figtree, SIL OFL), so the SVGs look the same everywhere. --png needs playwright.
"""
import argparse, os, sys

INK, PAPER, MIST = "#16263f", "#f7f5f0", "#c9d2de"
ACCENT = dict(tidyfigs="#2f6fd0", tidyclips="#de5b3a", tidyalgos="#12907a", tidydrafts="#7556c9", tidytools="#eda323")
LINE = dict(tidyfigs="Editable, publication-grade figures", tidyclips="Narrated, animated explainers from code",
            tidyalgos="Find the better algorithm by experiment", tidydrafts="Documents where every claim has a source",
            tidytools="Figures, clips, algorithms and drafts you can trace")
LIGHT = dict(tidyfigs="#5b95ee", tidyclips="#f07a58", tidyalgos="#2bb698", tidydrafts="#9a80e8", tidytools="#f3b546")
TOOLS = ["tidyfigs", "tidyclips", "tidyalgos", "tidydrafts"]


def bar(x, y, w, c, h=12, r=None):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{h / 2 if r is None else r}" fill="{c}"/>'


def glyph(tool):
    """Drawn in a 100 x 100 tile; content box 24..76, rows at y = 26, 44, 62."""
    a, w = LIGHT[tool], "#ffffff"
    if tool == "tidyfigs":         # square, circle and triangle on one grid, joined by connectors
        return (f'<path d="M37 37H63V63" fill="none" stroke="{MIST}" stroke-width="4"/>'
                f'<rect x="25" y="25" width="24" height="24" rx="5" fill="{w}"/><circle cx="63" cy="37" r="12.5" fill="{a}"/>'
                f'<rect x="25" y="54" width="24" height="7" rx="3.5" fill="{MIST}"/><rect x="25" y="67" width="16" height="7" rx="3.5" fill="{MIST}"/>'
                f'<path d="M63 52.500L75.500 74H50.500Z" fill="{w}" stroke="{w}" stroke-width="3" stroke-linejoin="round"/>')
    if tool == "tidyclips":        # bars of a timeline that form a play button
        return (bar(30, 24, 14, MIST, 9) + bar(30, 35, 31, w, 9) + bar(30, 46, 46, a, 9) + bar(30, 57, 31, w, 9) + bar(30, 68, 14, MIST, 9))
    if tool == "tidyalgos":        # candidates side by side, the winner in colour
        return (f'<rect x="24" y="54" width="11" height="22" rx="3.5" fill="{MIST}"/><rect x="38" y="44" width="11" height="32" rx="3.5" fill="{w}"/>'
                f'<rect x="52" y="34" width="11" height="42" rx="3.5" fill="{a}"/><rect x="66" y="49" width="11" height="27" rx="3.5" fill="{w}"/>'
                f'<circle cx="57.500" cy="25.500" r="4.500" fill="{a}"/>')
    if tool == "tidydrafts":       # lines of text, one of them checked against its source
        return (bar(25, 27, 50, w, 9) + bar(25, 41, 38, MIST, 9) + bar(25, 55, 24, w, 9) + bar(25, 69, 17, MIST, 9)
                + f'<path d="M53 65.500L61 73.500L76 55.500" fill="none" stroke="{a}" stroke-width="8" stroke-linecap="round" stroke-linejoin="round"/>')
    s = ""                         # the family: four small tiles in the four accents
    for i, t in enumerate(TOOLS):
        x, y = 24 + 28 * (i % 2), 24 + 28 * (i // 2)
        s += f'<rect x="{x}" y="{y}" width="24" height="24" rx="6" fill="{LIGHT[t]}"/>'
    return s


def mark(tool, x=0, y=0, size=100):
    return (f'<g transform="translate({x},{y}) scale({size / 100})"><rect width="100" height="100" rx="23" fill="{INK}"/>{glyph(tool)}</g>')


def outline(text, x, y, size, font, color):
    from matplotlib.textpath import TextPath
    from matplotlib.font_manager import FontProperties
    p = TextPath((0, 0), text, size=size, prop=FontProperties(fname=font))
    d, n = [], {1: ("M", 1), 2: ("L", 1), 3: ("Q", 2), 4: ("C", 3), 79: ("Z", 0)}
    v, c, i = p.vertices, p.codes, 0
    while i < len(c):
        k, m = n[c[i]]
        d.append(k + " ".join(f"{x + v[i + j][0]:.1f} {y - v[i + j][1]:.1f}" for j in range(m))); i += max(1, m)
    return f'<path d="{"".join(d)}" fill="{color}"/>', x + p.get_extents().x1


def fonts():
    """Figtree Bold and Medium as .ttf: $TIDY_FONTS, else tools/fonts."""
    base = os.environ.get("TIDY_FONTS") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")
    f = [os.path.join(base, n) for n in ("Figtree-Bold.ttf", "Figtree-Medium.ttf")]
    if not all(map(os.path.exists, f)):
        sys.exit(f"brand.py needs {', '.join(map(os.path.basename, f))} in {base} (set TIDY_FONTS)")
    return f


def svg(w, h, body):
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">{body}</svg>\n'


def banner(tool):
    bold, med = fonts()
    a = ACCENT[tool]
    s = f'<rect width="1280" height="300" rx="28" fill="{PAPER}"/>' + mark(tool, 72, 70, 160)
    t, x = outline("tidy", 272, 156, 92, bold, INK); s += t
    t, _ = outline(tool[4:], x + 5, 156, 92, bold, a); s += t
    s += outline(LINE[tool], 276, 214, 31, med, "#51607a")[0]
    # the family, small, at the right: the current tool stands out
    if tool != "tidytools":
        for i, o in enumerate(TOOLS):
            s += f'<g opacity="{1 if o == tool else .28}">' + mark(o, 1128 + 44 * (i % 2), 106 + 44 * (i // 2), 38) + "</g>"
    else:
        for i, o in enumerate(TOOLS):
            s += mark(o, 1030 + 96 * (i % 2), 58 + 96 * (i // 2), 84)
    return svg(1280, 300, s)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out"); ap.add_argument("--tool", action="append", choices=TOOLS + ["tidytools"])
    ap.add_argument("--png", action="store_true"); A = ap.parse_args()
    os.makedirs(A.out, exist_ok=True); made = []
    for t in A.tool or TOOLS + ["tidytools"]:
        for name, body, (w, h) in ((f"{t}-logo", svg(100, 100, mark(t)), (100, 100)), (f"{t}-banner", banner(t), (1280, 300))):
            p = os.path.join(A.out, name + ".svg"); made.append((p, w, h))
            with open(p, "w", encoding="utf-8", newline="\n") as f:
                f.write(body)
    if A.png:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            for p, w, h in made:
                k = 5.12 if w == 100 else 2
                g = b.new_page(viewport=dict(width=w, height=h), device_scale_factor=k)
                g.set_content('<body style="margin:0;background:transparent">' + open(p, encoding="utf-8").read().replace("<svg", '<svg style="display:block"', 1) + "</body>")
                g.screenshot(path=p[:-3] + "png", omit_background=True); g.close()
            b.close()
    print(f"wrote {len(made)} logos and banners to {A.out}")


if __name__ == "__main__":
    main()
