#!/usr/bin/env python3
"""
make_docs_images.py: every picture of the README, built from src/ as it is now.

    python tools/make_docs_images.py            # all (about a minute; needs the draw.io app for exact pictures, else the built-in renderer)
    python tools/make_docs_images.py hero enhance

Nothing is drawn by hand here: each picture is an example from src/examples, exported and framed.
"""
import importlib.util
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

from PIL import Image, ImageChops, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC, OUT = os.path.join(ROOT, "src"), os.path.join(ROOT, "docs", "images")
EX, SCRIPTS = os.path.join(SRC, "examples"), os.path.join(SRC, "scripts")
sys.path[:0] = [EX, SCRIPTS]
INK, GREY, PAPER, BLUE = "#16263f", "#6b7788", "#f7f5f0", "#2f6fd0"
TMP = tempfile.mkdtemp(prefix="tidyfigs_docs_")
T = lambda *p: os.path.join(TMP, *p)  # noqa: E731


def run(*a):
    r = subprocess.run([sys.executable, *map(str, a)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        sys.exit(f"{a}\n{r.stdout}{r.stderr}")
    return r.stdout


def example(name, *args):
    out = T(name + ".drawio")
    run(os.path.join(EX, name + ".py"), "--out", out, *args)
    return out


def png(drawio, dpi=200, trim=True):
    """The exported figure without its empty margin."""
    out = drawio[:-7] + ".png"
    try:
        run(os.path.join(SCRIPTS, "render_preview.py"), drawio, "-o", out, "--dpi", dpi, "--engine", "drawio")
    except SystemExit:
        run(os.path.join(SCRIPTS, "render_preview.py"), drawio, "-o", out, "--dpi", dpi)
    im = Image.open(out).convert("RGBA")
    bg = Image.new("RGBA", im.size, "white"); bg.alpha_composite(im); im = bg.convert("RGB")
    box = ImageChops.difference(im, Image.new("RGB", im.size, "white")).getbbox()
    return im.crop(box) if trim and box else im


def font(size, weight="Medium"):
    return ImageFont.truetype(os.path.join(ROOT, "tools", "fonts", f"Figtree-{weight}.ttf"), size)


def fit(im, w=None, h=None):
    k = min((w or 1e9) / im.width, (h or 1e9) / im.height)
    return im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)


def sheet(w, h, cards, name):
    """cards: [(x, y, w, h, heading, picture)] on paper, each picture centred in a white card."""
    k = 2
    S = Image.new("RGB", (w * k, h * k), PAPER); q = ImageDraw.Draw(S)
    for x, y, cw, ch, head, im in cards:
        q.rounded_rectangle([x * k, y * k, (x + cw) * k, (y + ch) * k], 12 * k, "white", "#dfe3e8", k)
        top = 0
        if head:
            q.text(((x + 18) * k, (y + 24) * k), head, INK, font(16 * k, "Bold"), anchor="lm"); top = 34
        im = fit(im, (cw - 36) * k, (ch - 30 - top) * k)
        S.paste(im, (int((x + cw / 2) * k - im.width / 2), int((y + top + (ch - top) / 2) * k - im.height / 2)))
    return S, q, k, name


def arrow(q, k, x0, y, x1):
    q.line([x0 * k, y * k, (x1 - 8) * k, y * k], BLUE, 5 * k); q.polygon([x1 * k, y * k, (x1 - 15) * k, (y - 10) * k, (x1 - 15) * k, (y + 10) * k], BLUE)


def save(S, name, width=None):
    if width: S = fit(S, width)
    p = os.path.join(OUT, name + ".png"); S.save(p, optimize=True); print("wrote", os.path.relpath(p, ROOT), S.size)


def framed(im, name, pad=60, width=1600):
    S = Image.new("RGB", (im.width + 2 * pad, im.height + 2 * pad), "white"); S.paste(im, (pad, pad)); save(S, name, width)


# ---- the pictures
def hero(): framed(png(example("I_flatten_the_curve"), 220), "hero")
def landscape(): save(png(example("J_water_cycle"), 220), "water-cycle", 1600)
def attention(): framed(png(example("K_attention"), 220), "attention")


def image():
    j = T("coffee.jpg"); run(os.path.join(EX, "05_blurry_jpeg.py"), "--make-source", j)
    a = Image.open(j).convert("RGB"); a = a.resize((a.width * 3, a.height * 3), Image.BICUBIC)
    b = png(example("05_blurry_jpeg"), 200, trim=False); pad = Image.new("RGB", (round(b.width * 1.09), round(b.width * 1.09 * 380 / 800)), "#fffaf3")
    pad.paste(b, ((pad.width - b.width) // 2, (pad.height - b.height) // 2))
    S, q, k, n = sheet(1000, 300, [(14, 14, 462, 272, "Before: a blurry JPEG", a), (524, 14, 462, 272, "After: 11 shapes and 7 attached arrows", pad)], "mode-image")
    arrow(q, k, 482, 160, 518); save(S, n)


def text():
    d = T("L"); os.makedirs(d)
    for f in ("build.py", "passage.md", "theme.yaml"):
        with open(os.path.join(EX, "L_screening", f), encoding="utf-8") as i, open(os.path.join(d, f), "w", encoding="utf-8") as o: o.write(i.read())
    run(os.path.join(SCRIPTS, "prototype.py"), d)
    a, b, c = (png(os.path.join(d, v + ".drawio"), 170) for v in ("v1_flow", "v2_funnel", "v3_dots"))
    words = open(os.path.join(d, "passage.md"), encoding="utf-8").read().split("\n", 2)[2].replace("\n", " ").strip()
    S, q, k, n = sheet(1000, 850, [(14, 160, 474, 326, "1  Flow", a), (512, 160, 474, 326, "2  Funnel", b), (14, 500, 972, 336, "3  Dots", c)], "mode-text")
    q.text((32 * k, 28 * k), "One paragraph …", INK, font(16 * k, "Bold"), anchor="lm")
    line, y = "", 52
    for w in words.split() + [None]:
        if w is None or q.textlength(line + " " + w, font(15 * k)) > 936 * k:
            q.text((32 * k, y * k), line.strip(), GREY, font(15 * k), anchor="lm"); y += 22; line = ""
        line += " " + (w or "")
    q.text((32 * k, 142 * k), "… three figures to choose from", INK, font(16 * k, "Bold"), anchor="lm")
    save(S, n)


def enhance():
    import M_messy_flowchart as m
    a = example("M_messy_flowchart"); b = T("clean.drawio")
    run(os.path.join(SCRIPTS, "enhance.py"), a, "-o", b, "--theme", os.path.join(SRC, "assets", "themes", "tidytools.yaml"), "--all", "--to-theme", "--flowchart",
        *(x for p in m.MAP for x in ("--map", p)))
    S, q, k, n = sheet(1000, 640, [(14, 14, 972, 300, "Before", png(a)), (14, 326, 972, 300, "After one command", png(b))], "mode-enhance")
    save(S, n)


def themes():
    from drawio_kit import Diagram, Theme
    spec = importlib.util.spec_from_file_location("coffee", os.path.join(EX, "05_blurry_jpeg.py")); ex = importlib.util.module_from_spec(spec); spec.loader.exec_module(ex); ex.SOFT = 25
    cards = []
    for i, (f, t) in enumerate((("tidytools", "tidytools"), ("navy_default", "navy"), ("okabe_ito", "Okabe-Ito, safe for color-blind readers"), ("grayscale", "grayscale, for print"))):
        th = Theme.load(os.path.join(SRC, "assets", "themes", f + ".yaml"), overrides={k: v for k, v in ex.THEME.items() if k != "colors"})
        d = Diagram(ex.W, ex.H, theme=th); ex.layout(d); p = T(f + ".drawio"); d.save(p, quiet=True)
        cards.append((14 + 493 * (i % 2), 14 + 293 * (i // 2), 479, 279, t, png(p, 150)))
    S, q, k, n = sheet(1000, 600, cards, "themes"); save(S, n)


def pictograms():
    from drawio_kit import Diagram
    names = ("heart stethoscope pill syringe dna brain microscope flask-conical atom leaf trees fish bird cat "
             "sun cloud-rain snowflake waves mountain globe map-pin plane ship train-front car bike house building-2 "
             "book-open graduation-cap pencil calculator chart-column chart-line database laptop cpu neural-net bot code search lightbulb "
             "users messages-square handshake trophy music palette camera utensils coffee gift scale rocket hammer bridge").split()
    d = Diagram(980, 300, theme=os.path.join(SRC, "assets", "themes", "tidytools.yaml"))
    for i, n in enumerate(names):
        d.pictogram(n, 35 + 70 * (i % 14), 30 + 72 * (i // 14), 36, color=("primary", "figs", "algos", "clips")[i // 14]); d.text(n, 35 + 70 * (i % 14), 60 + 72 * (i // 14), size=9.5, color="neutral")
    p = T("pictograms.drawio"); d.save(p, quiet=True); framed(png(p, 200), "pictograms", 30)


JOBS = dict(hero=hero, landscape=landscape, attention=attention, image=image, text=text, enhance=enhance, themes=themes, pictograms=pictograms)

if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    todo = sys.argv[1:] or list(JOBS)
    with ThreadPoolExecutor(4) as pool:
        for f in [pool.submit(JOBS[n]) for n in todo]: f.result()
