"""A flow chart as it looks after three people and two years: for trying mode C (enhance).

Default draw.io colours in five variants, four fonts, seven text sizes, shapes that nearly line up, arrows that touch nothing.
The first command writes it; the second runs only the automatic clean-up passes, no redesign:

    python M_messy_flowchart.py --out peer_review.drawio
    python ../scripts/enhance.py peer_review.drawio --theme ../assets/themes/tidytools.yaml --all --to-theme --flowchart \\
           --map "#dae8fc=secondary@18" ... (all pairs are in MAP below)
"""
import argparse, html
MAP = ["#dae8fc=secondary@18", "#d4e1f5=secondary@18", "#d5e8d4=algos@18", "#cdeb8b=algos@18", "#ffe6cc=amber@35", "#f8cecc=clips@18", "#ffcccc=clips@18",
       "#6c8ebf=secondary", "#0000ff=secondary", "#82b366=algos", "#00cc00=algos", "#d79b00=amber", "#b85450=clips", "#ff0000=clips"]
BOX = [  # id, x, y, w, h, text, fill, line, width, font, size, extra
    ("a", 40, 128, 118, 58, "Submit paper", "#dae8fc", "#6c8ebf", 1, "Verdana", 12, ""),
    ("b", 226, 123, 126, 66, "Editor reads it", "#d4e1f5", "#0000ff", 3, "Times New Roman", 17, "rounded=1;"),
    ("c", 419, 131, 112, 52, "Two reviewers", "#DAE8FC", "#6c8ebf", 1, "Comic Sans MS", 14, "rounded=1;"),
    ("d", 602, 111, 118, 94, "Good enough?", "#ffe6cc", "#d79b00", 1, "Helvetica", 11, "rhombus;"),
    ("e", 784, 126, 104, 62, "Publish!", "#cdeb8b", "#00cc00", 4, "Verdana", 18, "rounded=1;fontStyle=1;"),
    ("f", 236, 262, 109, 47, "Sorry, no", "#ffcccc", "#ff0000", 2, "Times New Roman", 13, ""),
    ("g", 596, 266, 131, 55, "Authors revise", "#d5e8d4", "#82b366", 1, "Comic Sans MS", 15, ""),
]
LINE = [((164, 157), (221, 155), 1, "#000000", "classic"), ((357, 158), (414, 156), 2, "#333333", "block"), ((536, 156), (597, 159), 1, "#000000", "open"),
        ((726, 158), (779, 156), 3, "#000000", "block"), ((291, 194), (289, 257), 1, "#FF0000", "classic"), ((662, 210), (660, 261), 2, "#000000", "block")]
BACK = [(591, 294), (476, 296), (474, 188)]                       # from "revise" back to the reviewers
NOTE = [("yes", 742, 130, 12, "Verdana"), ("not yet", 684, 226, 10, "Times New Roman"), ("not for us", 326, 214, 16, "Comic Sans MS")]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out", default="peer_review.drawio"); a = ap.parse_args()
    c = ['<mxCell id="0"/>', '<mxCell id="1" parent="0"/>']
    for i, x, y, w, h, t, fill, line, sw, font, size, extra in BOX:
        c.append(f'<mxCell id="{i}" value="{html.escape(t)}" style="{extra}whiteSpace=wrap;html=1;fillColor={fill};strokeColor={line};strokeWidth={sw};fontFamily={font};fontSize={size};" '
                 f'vertex="1" parent="1"><mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>')
    pt = lambda p, k: f'<mxPoint x="{p[0]}" y="{p[1]}" as="{k}"/>'  # noqa: E731
    for i, (p, q, sw, col, head) in enumerate(LINE):
        c.append(f'<mxCell id="l{i}" style="endArrow={head};html=1;strokeColor={col};strokeWidth={sw};" edge="1" parent="1"><mxGeometry relative="1" as="geometry">{pt(p, "sourcePoint")}{pt(q, "targetPoint")}</mxGeometry></mxCell>')
    c.append(f'<mxCell id="back" style="endArrow=classic;html=1;dashed=1;strokeColor=#000000;" edge="1" parent="1"><mxGeometry relative="1" as="geometry">{pt(BACK[0], "sourcePoint")}{pt(BACK[2], "targetPoint")}'
             f'<Array as="points"><mxPoint x="{BACK[1][0]}" y="{BACK[1][1]}"/></Array></mxGeometry></mxCell>')
    for i, (t, x, y, size, font) in enumerate(NOTE):
        c.append(f'<mxCell id="n{i}" value="{t}" style="text;html=1;align=center;verticalAlign=middle;fontSize={size};fontFamily={font};" vertex="1" parent="1"><mxGeometry x="{x - 40}" y="{y - 10}" width="80" height="20" as="geometry"/></mxCell>')
    with open(a.out, "w", encoding="utf-8", newline="\n") as f:
        f.write('<mxfile host="app.diagrams.net"><diagram id="p" name="Page-1"><mxGraphModel dx="900" dy="600" grid="1" gridSize="10" guides="1" page="1" pageWidth="930" pageHeight="360" math="0"><root>' + "".join(c) + "</root></mxGraphModel></diagram></mxfile>\n")
    print("wrote", a.out)


if __name__ == "__main__":
    main()
