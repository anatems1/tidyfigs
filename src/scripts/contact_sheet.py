#!/usr/bin/env python3
"""
contact_sheet.py — one overview PNG for a batch of figures (review many enhancements at once).

    python contact_sheet.py OUT.png a.drawio b#ENHANCED.drawio c.png ... [--cols 2] [--width 780]
    python contact_sheet.py OUT.png --glob "figs/*#ENHANCED.drawio" --cols 3

.drawio inputs are rendered with the built-in previewer; .png inputs are used as they are. Each
cell is labelled with the file stem. View the sheet, then open single previews for detail.
"""
from __future__ import annotations

import argparse
import glob as _glob
import os
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))


def as_png(path, tmp):
    if path.lower().endswith(".png"):
        return path
    out = os.path.join(tmp, os.path.basename(path).replace("#", "_") + ".png")
    subprocess.run([sys.executable, os.path.join(HERE, "render_preview.py"), path, "-o", out],
                   check=True, capture_output=True)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out"); ap.add_argument("files", nargs="*")
    ap.add_argument("--glob"); ap.add_argument("--cols", type=int, default=2)
    ap.add_argument("--width", type=int, default=780, help="cell width in px")
    a = ap.parse_args()
    files = list(a.files) + (sorted(_glob.glob(a.glob)) if a.glob else [])
    if not files:
        sys.exit("no input files")
    with tempfile.TemporaryDirectory() as tmp:
        ims = []
        for f in files:
            im = Image.open(as_png(f, tmp)).convert("RGB"); im.thumbnail((a.width, 4000))
            ims.append((os.path.splitext(os.path.basename(f))[0], im))
    rows = [ims[i:i + a.cols] for i in range(0, len(ims), a.cols)]
    H = sum(max(i.height for _, i in r) + 30 for r in rows) + 10
    sheet = Image.new("RGB", (a.cols * (a.width + 10) + 10, H), "white"); dr = ImageDraw.Draw(sheet); y = 5
    for r in rows:
        for c, (name, im) in enumerate(r):
            x = 10 + c * (a.width + 10); dr.text((x, y), name, fill="black"); sheet.paste(im, (x, y + 16))
        y += max(i.height for _, i in r) + 30
    sheet.save(a.out); print(f"wrote {a.out} ({len(ims)} figures)")


if __name__ == "__main__":
    main()
