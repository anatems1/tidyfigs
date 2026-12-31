#!/usr/bin/env python3
"""
From a blurry JPEG to an editable figure: a small flow chart about brewing coffee.

make_source() draws the picture with Pillow only (nothing of this toolkit), shrinks it and saves it as a poor JPEG, like a screenshot from an
old slide. layout() is the rebuild as native shapes with attached arrows. Both use the same positions, so this shows what image mode delivers and
how compare.py scores it (0.98 here); it is not a test of how well an agent reads a picture.

    python 05_blurry_jpeg.py --make-source coffee.jpg
    python 05_blurry_jpeg.py --out coffee.drawio
"""
import sys
from _common import run

W, H = 800, 380
INK, CREAM, BROWN, SAND, GREEN = "#3b2a20", "#fffaf3", "#8a5a36", "#f1dfc8", "#3f7d5a"


def make_source(path):
    from PIL import Image, ImageDraw, ImageFont
    k = 3
    im = Image.new("RGB", (W * k, H * k), CREAM); q = ImageDraw.Draw(im)
    def font(size, bold=False):
        for f in (("arialbd.ttf", "LiberationSans-Bold.ttf", "DejaVuSans-Bold.ttf") if bold else ("arial.ttf", "LiberationSans-Regular.ttf", "DejaVuSans.ttf")):
            try: return ImageFont.truetype(f, size * k)
            except OSError: pass
        return ImageFont.load_default()
    s = lambda *v: [a * k for a in v]
    def words(x, y, t, size=17, bold=False, fill=INK): q.multiline_text(s(x, y), t, fill, font(size, bold), anchor="mm", align="center", spacing=4 * k)
    def box(x, y, w, h, t, fill, color): q.rounded_rectangle(s(x, y, x + w, y + h), 12 * k, fill, BROWN, 2 * k); words(x + w / 2, y + h / 2, t, 18, True, color)
    def arrow(*p):
        q.line([a * k for xy in p for a in xy], INK, 3 * k, joint="curve"); (x0, y0), (x, y) = p[-2:]
        dx, dy = (x > x0) - (x < x0), (y > y0) - (y < y0)
        q.polygon(s(x, y, x - 11 * dx + 6 * dy, y - 11 * dy + 6 * dx, x - 11 * dx - 6 * dy, y - 11 * dy - 6 * dx), INK)
    words(W / 2, 30, "How to find your perfect cup", 24, True)
    box(40, 160, 130, 60, "Grind", BROWN, CREAM); box(230, 160, 130, 60, "Brew", BROWN, CREAM); box(630, 160, 130, 60, "Enjoy!", GREEN, CREAM)
    box(415, 64, 140, 50, "Grind coarser", SAND, INK); box(415, 266, 140, 50, "Grind finer", SAND, INK)
    q.polygon(s(485, 134, 560, 190, 485, 246, 410, 190), SAND, BROWN); q.line(s(485, 134, 560, 190, 485, 246, 410, 190, 485, 134), BROWN, 2 * k); words(485, 190, "Taste", 18, True)
    arrow((170, 190), (228, 190)); arrow((360, 190), (408, 190)); arrow((560, 190), (628, 190)); arrow((485, 134), (485, 116)); arrow((485, 246), (485, 264))
    arrow((415, 89), (105, 89), (105, 158)); arrow((415, 291), (105, 291), (105, 222))
    words(594, 174, "good", 15); words(512, 124, "bitter", 15); words(509, 256, "sour", 15)
    words(W / 2, 352, "Change one thing at a time: only the grind.", 16)
    im.resize((W // 2, H // 2), Image.BILINEAR).save(path, quality=16)


THEME = {"colors": {"primary": BROWN, "secondary": GREEN, "neutral": SAND, "text": INK, "background": CREAM},
         "sizes": {"title": 24, "body": 18, "label": 16, "caption": 15}, "strokes": {"normal": 2, "thick": 3}, "shape": {"corner_radius": 12, "shadow": False}}

SOFT = None       # opacity of the pale fill; other themes have a darker neutral (tools/make_docs_images.py)


def layout(d):
    d.background = "background"
    d.text("**How to find your perfect cup**", 400, 30, size="title")
    strong = dict(fill="primary", stroke="primary", color="background", rounded=True)
    soft = dict(fill="neutral", fill_opacity=SOFT, stroke="primary", rounded=True)
    d.rect(40, 160, 130, 60, "**Grind**", id="grind", **strong)
    d.rect(230, 160, 130, 60, "**Brew**", id="brew", **strong)
    d.shape("rhombus", 410, 134, 150, 112, "**Taste**", fill="neutral", fill_opacity=SOFT, stroke="primary", id="taste")
    d.rect(630, 160, 130, 60, "**Enjoy!**", id="enjoy", **{**strong, "fill": "secondary"})
    d.rect(415, 64, 140, 50, "**Grind coarser**", id="coarser", **soft)
    d.rect(415, 266, 140, 50, "**Grind finer**", id="finer", **soft)
    right, left, top, foot = (1, .5), (0, .5), (.5, 0), (.5, 1)
    for a, b, out, into in (("grind", "brew", right, left), ("brew", "taste", right, left), ("taste", "enjoy", right, left), ("taste", "coarser", top, foot),
                            ("taste", "finer", foot, top), ("coarser", "grind", left, top), ("finer", "grind", left, foot)):
        d.edge([], src=a, tgt=b, exit=out, entry=into, sw="thick", route="orthogonal")
    for t, x, y in (("good", 594, 174), ("bitter", 512, 124), ("sour", 509, 256)): d.text(t, x, y, size="caption")
    d.text("Change one thing at a time: only the grind.", 400, 352, size="label")


if __name__ == "__main__":
    if "--make-source" in sys.argv:
        make_source(sys.argv[sys.argv.index("--make-source") + 1])
    else:
        run(layout, (W, H), THEME, "05_blurry_jpeg")
