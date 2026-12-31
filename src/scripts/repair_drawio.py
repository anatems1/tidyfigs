#!/usr/bin/env python3
"""
repair_drawio.py — fix .drawio files that draw.io (or any XML parser) refuses, and flag labels
whose content was silently eaten by HTML.

    python repair_drawio.py FIG.drawio                 # report only
    python repair_drawio.py FIG.drawio -o FIXED.drawio  # write a repaired copy (never in place)
    python repair_drawio.py *.drawio --check            # exit 1 if any file needs repair

Repairs (seen in generated figures):
  * LaTeX escapes turned into control characters when the XML was written from a non-raw string:
    \\f(rac) -> form feed, \\b(ar) -> backspace, \\t(ext|au|imes|heta|ilde|op|o) -> TAB,
    \\v(ec) -> vertical tab, \\a(lpha) -> bell. Restored to the backslash command.
  * \\" inside attribute values (x=\\"160\\") -> plain quotes.
  * invalid style tokens: dashPattern=dash / dashed=true -> dashed=1.
Warnings (not auto-fixed — check the label against the source):
  * label text containing a bare "<" followed by a letter/digit/"{" (e.g. w_{<t}, "< 0.70" written
    unescaped): draw.io's HTML renderer drops everything after it.
"""
from __future__ import annotations

import argparse
import html
import re
import sys
import xml.etree.ElementTree as ET

LATEX_WORDS = r"(?:ext|extbf|extit|au|imes|heta|ilde|op|o\b|riangle|frac|herefore|ext{)"
CTRL = [("\x0c", "\\f", "form feed (\\f, e.g. \\frac)"), ("\x08", "\\b", "backspace (\\b, e.g. \\bar)"),
        ("\x0b", "\\v", "vertical tab (\\v, e.g. \\vec)"), ("\x07", "\\a", "bell (\\a, e.g. \\alpha)")]


def repair_text(t):
    fixes = []
    for ch, rep, what in CTRL:
        n = t.count(ch)
        if n:
            t = t.replace(ch, rep); fixes.append(f"{n} x {what}")
    t2, n = re.subn(r"\t(?=" + LATEX_WORDS + ")", r"\\t", t)
    if n:
        t = t2; fixes.append(f"{n} x TAB inside LaTeX (\\t, e.g. \\text, \\tau)")
    t2, n = re.subn(r'\\"', '"', t)
    if n:
        t = t2; fixes.append(f'{n} x escaped quote \\"')
    t2, n = re.subn(r"dashPattern=dash(?=[;\"])", "dashed=1", t)
    t2, n2 = re.subn(r"dashed=true(?=[;\"])", "dashed=1", t2)
    if n + n2:
        t = t2; fixes.append(f"{n + n2} x invalid dash style token")
    return t, fixes


def eaten_labels(t):
    """Labels whose decoded HTML contains '<' that is not a tag -> text after it is lost in draw.io."""
    out = []
    try:
        root = ET.fromstring(t)
    except ET.ParseError:
        return out
    for c in root.iter("mxCell"):
        v = c.get("value") or ""
        if not v or "html=1" not in (c.get("style") or ""):
            continue
        for m in re.finditer(r"<(?!/?(?:b|i|u|br|span|div|font|sub|sup|p|strong|em|hr|ul|li|ol|table|tbody|thead|tr|td|th|pre|code|img|a|small|h[1-6])\b)([^>]{0,25})", v):
            out.append((c.get("id"), html.unescape(re.sub(r"<[^>]+>", " ", v))[:70], m.group(0)[:20]))
            break
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+")
    ap.add_argument("-o", "--out", help="output path (single input only)")
    ap.add_argument("--check", action="store_true", help="exit 1 if any file needs repair")
    a = ap.parse_args()
    bad = 0
    for f in a.files:
        raw = open(f, encoding="utf-8", errors="replace").read()
        fixed, fixes = repair_text(raw)
        try:
            ET.fromstring(fixed); ok = True
        except ET.ParseError as e:
            ok = False; err = str(e)
        print(f"== {f}")
        if fixes:
            bad += 1
            for x in fixes:
                print("  fixed:", x)
        if not ok:
            bad += 1; print("  STILL INVALID XML:", err)
        for cid, txt, frag in eaten_labels(fixed):
            print(f"  warn: label {cid} has a bare '<' ({frag!r}) -> draw.io drops the rest: {txt!r}")
        if not fixes and ok:
            print("  ok")
        if a.out and fixes:
            if len(a.files) > 1:
                sys.exit("-o needs a single input file")
            with open(a.out, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(fixed)
            print("  wrote", a.out)
    return 1 if (a.check and bad) else 0


if __name__ == "__main__":
    sys.exit(main())
