#!/usr/bin/env python3
"""
pictograms.py - one set of line pictograms for figures, posters, videos and plots.

    python pictograms.py                        # names by theme
    python pictograms.py search water joint     # find by name or tag
    python pictograms.py sheet out.svg [name ...]    # look at them (SVG; open in a browser or draw.io)

assets/pictograms.json holds {name: {"d": [paths], "tags": [...]}} on a 24 x 24 grid, drawn with round 2-unit
strokes. Every path uses absolute M, L, C and Z only, so any renderer can read it in a few lines:

    draw.io     d.pictogram("bridge", cx, cy, 48)        native stencil: colour, width, size stay editable
    SVG / HTML  svg("bridge", size=48, color="#19355d")
    points      polylines("bridge")                      [(points, closed)], e.g. for matplotlib

Standard library only. Most shapes are Lucide icons (ISC, see assets/PICTOGRAMS_LICENSE.txt).
"""
import base64
import json
import math
import os
import re
import sys
import urllib.parse
import zlib

GRID = 24
_HERE = os.path.dirname(os.path.abspath(__file__))
_CACHE = {}


def load(extra=None):
    """All pictograms. extra: a JSON file of your own, same format (any SVG path syntax is accepted)."""
    if "all" not in _CACHE:
        for p in (os.path.join(_HERE, "..", "assets", "pictograms.json"), os.path.join(_HERE, "pictograms.json")):
            if os.path.exists(p):
                with open(p, encoding="utf-8") as f:
                    _CACHE["all"] = json.load(f)
                break
        else:
            raise FileNotFoundError("assets/pictograms.json")
    if extra:
        with open(extra, encoding="utf-8") as f:
            for k, v in json.load(f).items():
                _CACHE["all"][k] = dict(d=[normalize(p) for p in v["d"]], tags=v.get("tags", []))
    return _CACHE["all"]


def get(name):
    allp = load()
    if name not in allp:
        near = search(*re.split(r"[-_ ]+", name))[:8]
        raise KeyError(f"no pictogram '{name}'" + (f"; close: {', '.join(near)}" if near else "; see: pictograms.py search WORD"))
    return allp[name]


def search(*words):
    """Names that match any word, best first."""
    out = []
    for n, p in load().items():
        s = 0
        for w in (w.lower() for w in words if w):
            s += 4 * (w == n) + 2 * (w in n.split("-")) + (w in n) + 2 * (w in p["tags"]) + any(w in t for t in p["tags"])
        if s:
            out.append((-s, n))
    return [n for _, n in sorted(out)]


# ------------------------------------------------------------------ paths
def _arc(x0, y0, rx, ry, phi, large, sweep, x, y):
    """SVG arc -> list of cubic segments (x1, y1, x2, y2, x, y)."""
    if rx == 0 or ry == 0 or (x0 == x and y0 == y):
        return [(x0, y0, x, y, x, y)]
    rx, ry, ph = abs(rx), abs(ry), math.radians(phi)
    c, s = math.cos(ph), math.sin(ph)
    dx, dy = (x0 - x) / 2, (y0 - y) / 2
    xp, yp = c * dx + s * dy, -s * dx + c * dy
    lam = (xp / rx) ** 2 + (yp / ry) ** 2
    if lam > 1:
        rx, ry = rx * math.sqrt(lam), ry * math.sqrt(lam)
    num = max(0.0, rx * rx * ry * ry - rx * rx * yp * yp - ry * ry * xp * xp)
    k = math.sqrt(num / (rx * rx * yp * yp + ry * ry * xp * xp)) * (-1 if large == sweep else 1)
    cxp, cyp = k * rx * yp / ry, -k * ry * xp / rx
    cx, cy = c * cxp - s * cyp + (x0 + x) / 2, s * cxp + c * cyp + (y0 + y) / 2
    a0 = math.atan2((yp - cyp) / ry, (xp - cxp) / rx)
    da = math.atan2((-yp - cyp) / ry, (-xp - cxp) / rx) - a0
    if sweep and da < 0:
        da += math.tau
    if not sweep and da > 0:
        da -= math.tau
    n = max(1, math.ceil(abs(da) / (math.pi / 2) - 1e-9))
    h, t, out = da / n, 4 / 3 * math.tan(da / n / 4), []

    def P(a, b):
        return cx + rx * a * c - ry * b * s, cy + rx * a * s + ry * b * c
    for i in range(n):
        a, b = a0 + i * h, a0 + (i + 1) * h
        out.append((*P(math.cos(a) - t * math.sin(a), math.sin(a) + t * math.cos(a)),
                    *P(math.cos(b) + t * math.sin(b), math.sin(b) - t * math.cos(b)), *P(math.cos(b), math.sin(b))))
    return out


def segments(d):
    """Any SVG path -> absolute [('M', x, y) | ('L', x, y) | ('C', x1, y1, x2, y2, x, y) | ('Z',)]."""
    num = re.compile(r"[\s,]*([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)")
    flag = re.compile(r"[\s,]*([01])")
    out, i, x, y, sx, sy, cmd, last = [], 0, 0.0, 0.0, 0.0, 0.0, None, None

    def take(kind):
        nonlocal i
        vals = []
        for k in kind:
            m = (flag if k == "f" else num).match(d, i)
            if not m:
                raise ValueError(f"bad path at {i}: {d[i:i + 20]!r}")
            vals.append(float(m.group(1))); i = m.end()
        return vals
    while True:
        m = re.compile(r"[\s,]*([A-Za-z])").match(d, i)
        if m:
            cmd = m.group(1); i = m.end()
        elif not num.match(d, i):
            break
        C, ox, oy = cmd.upper(), (x if cmd.islower() else 0), (y if cmd.islower() else 0)
        if C == "Z":
            out.append(("Z",)); x, y = sx, sy; last = None
            continue
        if C == "M":
            a, b = take("nn"); x, y = ox + a, oy + b; sx, sy = x, y; out.append(("M", x, y)); cmd = "l" if cmd == "m" else "L"
        elif C == "L":
            a, b = take("nn"); x, y = ox + a, oy + b; out.append(("L", x, y))
        elif C == "H":
            x = ox + take("n")[0]; out.append(("L", x, y))
        elif C == "V":
            y = oy + take("n")[0]; out.append(("L", x, y))
        elif C in "CS":
            if C == "C":
                v = take("nnnnnn"); x1, y1 = ox + v[0], oy + v[1]; v = v[2:]
            else:
                v = take("nnnn"); x1, y1 = (2 * x - last[1], 2 * y - last[2]) if last and last[0] == "C" else (x, y)
            x2, y2, x, y = ox + v[0], oy + v[1], ox + v[2], oy + v[3]
            out.append(("C", x1, y1, x2, y2, x, y)); last = ("C", x2, y2)
            continue
        elif C in "QT":
            if C == "Q":
                v = take("nn"); qx, qy = ox + v[0], oy + v[1]
            else:
                qx, qy = (2 * x - last[1], 2 * y - last[2]) if last and last[0] == "Q" else (x, y)
            v = take("nn"); x3, y3 = ox + v[0], oy + v[1]
            out.append(("C", x + 2 / 3 * (qx - x), y + 2 / 3 * (qy - y), x3 + 2 / 3 * (qx - x3), y3 + 2 / 3 * (qy - y3), x3, y3))
            x, y = x3, y3; last = ("Q", qx, qy)
            continue
        elif C == "A":
            rx, ry, ph, lf, sf, a, b = take("nnnffnn")
            for s in _arc(x, y, rx, ry, ph, lf, sf, ox + a, oy + b):
                out.append(("C", *s))
            x, y = ox + a, oy + b
        else:
            raise ValueError(f"unknown path command {cmd!r}")
        last = None
    return out


def normalize(d, digits=2):
    def f(v):
        s = f"{v:.{digits}f}".rstrip("0").rstrip(".")
        return "0" if s in ("-0", "") else s
    return "".join(s[0] + " ".join(f(v) for v in s[1:]) for s in segments(d))


def polylines(name, n=8):
    """[(points, closed)] on the 24-grid; curves cut into n pieces."""
    out = []
    for d in get(name)["d"]:
        cur = []
        for s in segments(d):
            if s[0] == "M":
                if len(cur) > 1:
                    out.append((cur, False))
                cur = [s[1:]]
            elif s[0] == "L":
                cur.append(s[1:])
            elif s[0] == "C":
                p, (x1, y1, x2, y2, x3, y3) = cur[-1], s[1:]
                for k in range(1, n + 1):
                    t = k / n; u = 1 - t
                    cur.append(tuple(u ** 3 * a + 3 * u * u * t * b + 3 * u * t * t * c + t ** 3 * e
                                     for a, b, c, e in ((p[0], x1, x2, x3), (p[1], y1, y2, y3))))
            else:
                if cur:
                    out.append((cur, True)); cur = [cur[0]]
        if len(cur) > 1:
            out.append((cur, False))
    return out


# ------------------------------------------------------------------ outputs
def svg_paths(name):
    return "".join(f'<path d="{p}"/>' for p in get(name)["d"])


def svg(name, size=24, color="currentColor", width=2, fill="none"):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 24 24" fill="{fill}" '
            f'stroke="{color}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round">{svg_paths(name)}</svg>')


def stencil(name, paths=None, w=24, h=24):
    """draw.io style value 'stencil(...)' - a native vector shape. paths: your own SVG paths on a w x h grid (then name is only a label)."""
    out = []
    for d in paths or get(name)["d"]:
        out.append("<path>")
        for s in segments(d):
            v = [f"{a:.2f}" for a in s[1:]]
            out.append({"M": '<move x="{0}" y="{1}"/>', "L": '<line x="{0}" y="{1}"/>', "Z": "<close/>",
                        "C": '<curve x1="{0}" y1="{1}" x2="{2}" y2="{3}" x3="{4}" y3="{5}"/>'}[s[0]].format(*v))
        out.append("</path><fillstroke/>")
    xml = ('<shape name="%s" w="%g" h="%g" aspect="%s" strokewidth="inherit"><foreground><linejoin join="round"/>'
           '<linecap cap="round"/>%s</foreground></shape>' % (name, w, h, "variable" if paths else "fixed", "".join(out)))
    z = zlib.compressobj(9, zlib.DEFLATED, -15)
    raw = z.compress(urllib.parse.quote(xml, safe="~()*!.'").encode()) + z.flush()
    return "stencil(" + base64.b64encode(raw).decode() + ")"


def read_stencil(value):
    """'stencil(...)' -> [(segments)] per path, plus (w, h). Used by the previewer; reads any simple stencil."""
    import xml.etree.ElementTree as ET
    raw = zlib.decompress(base64.b64decode(value[len("stencil("):-1]), -15).decode()
    root = ET.fromstring(urllib.parse.unquote(raw))
    paths = []
    for p in root.iter("path"):
        seg = []
        for e in p:
            g = lambda *k: tuple(float(e.get(a)) for a in k)
            if e.tag == "move": seg.append(("M", *g("x", "y")))
            elif e.tag == "line": seg.append(("L", *g("x", "y")))
            elif e.tag == "curve": seg.append(("C", *g("x1", "y1", "x2", "y2", "x3", "y3")))
            elif e.tag == "quad":
                (x1, y1, x2, y2), (x0, y0) = g("x1", "y1", "x2", "y2"), seg[-1][-2:]
                seg.append(("C", x0 + 2 / 3 * (x1 - x0), y0 + 2 / 3 * (y1 - y0), x2 + 2 / 3 * (x1 - x2), y2 + 2 / 3 * (y1 - y2), x2, y2))
            elif e.tag == "close": seg.append(("Z",))
        paths.append(seg)
    return paths, (float(root.get("w", 100)), float(root.get("h", 100)))


def sheet(out, names=None, cols=14, color="#19355d"):
    names = names or sorted(load())
    cw, ch = 104, 92
    rows = -(-len(names) // cols)
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{cols * cw}" height="{rows * ch}" font-family="Helvetica,Arial" '
         f'font-size="11" text-anchor="middle"><rect width="100%" height="100%" fill="#fff"/>']
    for i, n in enumerate(names):
        x, y = i % cols * cw, i // cols * ch
        s.append(f'<g transform="translate({x + cw / 2 - 21},{y + 12}) scale(1.75)" fill="none" stroke="{color}" '
                 f'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">{svg_paths(n)}</g>'
                 f'<text x="{x + cw / 2}" y="{y + 72}" fill="#444">{n}</text>')
    with open(out, "w", encoding="utf-8") as f:
        f.write("".join(s) + "</svg>")
    return out


def main(argv):
    if argv and argv[0] in ("-h", "--help"):
        print(__doc__); return 0
    if argv and argv[0] == "search":
        for n in search(*argv[1:]):
            print(f"{n:22s} {', '.join(load()[n]['tags'][:6])}")
        return 0
    if argv and argv[0] == "sheet":
        if len(argv) < 2:
            print("sheet needs an output file", file=sys.stderr); return 2
        print("wrote", sheet(argv[1], argv[2:] or None)); return 0
    print(f"{len(load())} pictograms:\n" + " ".join(sorted(load()))); return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
