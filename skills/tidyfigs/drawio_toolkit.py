#!/usr/bin/env python3
"""
drawio_toolkit.py — single-file bundle of the draw.io academic-figure toolkit
(modes: image -> drawio, text -> drawio, enhance for publication). See SKILL.md / REFERENCE.md.

USAGE
  python drawio_toolkit.py <tool> [args...]     run a tool (auto-unpacks once to a cache dir)
  python drawio_toolkit.py unpack [DIR] [--force]  write scripts/ assets/ examples/ to DIR
                                                 (default ./tidyfigs) — a normal skill folder
  python drawio_toolkit.py path                  print the unpacked scripts/ dir (for sys.path)
  python drawio_toolkit.py list                  list tools and bundled files

  From Python:  import drawio_toolkit; drawio_toolkit.setup()   # unpacks + adds scripts/ to sys.path
                from drawio_kit import Diagram;  from figlib import *;  from drawio_doc import Doc

TOOLS (python drawio_toolkit.py <tool> --help for options)
  image mode : new_build  inspect_image  iterate  compare
  text mode  : analyze_text  new_figures  prototype  finalize
  enhance    : start_enhance  brief  rebuild  enhance  audit_drawio  report
  shared     : render_preview  lint_drawio  faithful  repair_drawio  contact_sheet
               pictograms [search WORD | sheet OUT.svg]
  libraries  : drawio_kit (builder)  figlib (figure components)  drawio_doc (edit existing files)

Cache dir: $DRAWIO_TOOLKIT_HOME, else ~/.cache/drawio_toolkit/<version>-<hash>, else a temp dir.
Requires Python 3.9+, numpy, pillow; matplotlib (math), pyyaml (YAML themes / enhance).
Optional: scipy or opencv-python, pytesseract + tesseract (OCR), python-docx / pypdf, draw.io desktop CLI.
"""
import hashlib
import os
import subprocess
import sys
import tempfile

VERSION = "2.2"
FILES = {}

# ================================================================================================
FILES['scripts/analyze_text.py'] = r'''#!/usr/bin/env python3
"""
analyze_text.py — read academic prose and suggest which figures it supports.

    python analyze_text.py paper_section.md            # .md .txt .tex (.docx/.pdf if libs present)
    python analyze_text.py --text "We propose ..."     # inline text
    python analyze_text.py file.tex --split --json out.json

For each passage it reports: word count, display/inline equations, structure cues per figure
family (process, feedback, causal, comparison, hierarchy, temporal, quantitative, architecture,
equation), enumerations, acronyms, numbers, and the three suggested figure types (always from
different layouts). The agent still reads the passage itself — this is a checklist, not a parser.
"""
from __future__ import annotations

import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):
    _sys.stdout.reconfigure(encoding="utf-8")
import argparse
import json
import os
import re
import subprocess
import sys

CUES = {
    "process": [r"\bthen\b", r"\bnext\b", r"\bfinally\b", r"\bfirst(ly)?\b", r"\bsecond(ly)?\b", r"\bsubsequently\b",
                r"\bafter\b", r"\bbefore\b", r"\bstages?\b", r"\bsteps?\b", r"\bpipeline\b", r"\bworkflow\b",
                r"\b(converted|passed|fed|inserted|encoded|segmented|stored|retrieved|re-?ranked|embedded|generated|reviewed|logged|extracted|filtered|aggregated|trained|evaluated)\b",
                r"\bat (query|run|inference|training) time\b", r"\b(offline|online)\b",
                r"\binputs?\b", r"\boutputs?\b", r"\bprocedure\b"],
    "feedback": [r"\bloop\b", r"\bfeedback\b", r"\biterat", r"\brefine", r"\btune[sd]?\b", r"\bupdate[sd]?\b", r"\bcycle\b"],
    "causal": [r"\bdriv(e|es|en)\b", r"\bleads? to\b", r"\bresults? in\b", r"\bcaus", r"\baffect", r"\binfluenc",
               r"\bmoderat", r"\bmediat", r"\bmanifest", r"\bcontribut", r"\bdetermin", r"\binforms?\b", r"\bdue to\b",
               r"\bbecause\b", r"\bin turn\b", r"\boutcome\b"],
    "comparison": [r"\bwhereas\b", r"\bwhile\b", r"\bcompared\b", r"\bin contrast\b", r"\bunlike\b", r"\btrade-?offs?\b",
                   r"\bversus\b", r"\bvs\.?", r"\boutperform", r"\bbetter\b", r"\bworse\b", r"\badvantages?\b",
                   r"\blimitations?\b", r"\b(two|three|four|several) (families|approaches|methods|models|types)\b",
                   r"\bbest\b", r"\bleast\b", r"\bhighest\b", r"\blowest\b", r"\bdominates?\b"],
    "hierarchy": [r"\bconsists? of\b", r"\bcompris", r"\bcomposed of\b", r"\bcategor", r"\btypes? of\b", r"\bclassif",
                  r"\btaxonom", r"\bincludes?\b", r"\bsubsets?\b", r"\bsub-?(types|classes|categories)\b", r"\bhierarch"],
    "temporal": [r"\b(1[89]|20)\d\d\b", r"\bdecades?\b", r"\bsince\b", r"\bhistor", r"\btimeline\b", r"\beras?\b",
                 r"\bphases?\b", r"\bearly\b", r"\blater\b", r"\brecently\b", r"\bevolv"],
    "quantitative": [r"\d+(\.\d+)?\s?%", r"\bpercent", r"\bincreas", r"\bdecreas", r"\baccuracy\b", r"\bF1\b", r"\bmean\b",
                     r"\bmedian\b", r"\bstatistically\b", r"\bp\s?[<=]", r"\bimprov", r"\breduc"],
    "architecture": [r"\blayers?\b", r"\bmodules?\b", r"\bcomponents?\b", r"\bsystem\b", r"\barchitecture\b", r"\bframework\b",
                     r"\binterfaces?\b"],
    "matrix_computation": [r"\b(matrix|matrices|tensor|factoriz|decompos|singular value|svd|eigenvector|eigenvalue|spectral|inner product|dot product|outer product|hadamard|rank|subspace|low-rank|projection)\b"],
    "geometric_metric_space": [r"\b(metric|distance|euclidean|cosine|manifold|neighborhood|geodesic|coordinate|vector space|angle|unit sphere|hypersphere|chord|dimension|embedding|topology|topological|phase space|trajectory|centroid|clustering)\b"],
    "mechanistic_causal": [r"\b(pathway|reaction|stoichiometry|enzyme|kinetics|concentration|substrate|flux|sir model|compartmental|dag\b|directed acyclic|causal graph|instrumental variable|treatment effect|endogeneity|structural equation)\b"],
    "probabilistic_graphical": [r"\b(bayesian|dirichlet|prior|posterior|likelihood|generative|latent|plate notation|markov|mcmc|stochastic|sampling|discrete distribution|bernoulli|poisson)\b"],
}

# figure families per structure: (key, description). The first entries are preferred.
FAMILIES = {
    "process": [("swimlane_pipeline", "stages as lanes (two phases / actors) with routed connectors"),
                ("layered_architecture", "system layers stacked top-to-bottom with components"),
                ("stage_chain", "single left-to-right chain of numbered stage cards"),
                ("timeline", "stages on a time axis")],
    "feedback": [("numbered_cycle", "stages around a hub; closing arrow = feedback")],
    "causal": [("causal_columns", "drivers -> mechanisms -> indicators -> decisions columns"),
               ("concept_map", "hub entity with labeled relations"),
               ("stepped_funnel", "stages narrowing top-to-bottom (compact overview)"),
               ("nested_containers", "factors grouped inside containers")],
    "comparison": [("rating_matrix", "items x criteria with ordinal dots + source wording"),
                   ("method_cards", "one card per item: how / strengths / limitations / best fit"),
                   ("positioning_chart", "two criteria as axes, third as bubble size")],
    "hierarchy": [("tree", "top-down taxonomy tree"), ("nested_boxes", "containment boxes"),
                  ("outline_columns", "indented columns per level")],
    "temporal": [("timeline", "milestones on a horizontal axis"), ("phase_bands", "eras as colored bands"),
                 ("swimlane_pipeline", "actors as lanes over time")],
    "quantitative": [("dot_or_bar_chart", "only values stated in the text"), ("results_table", "values with units"),
                     ("before_after", "slope chart for two conditions")],
    "architecture": [("layered_architecture", "system layers"), ("block_diagram", "components and interfaces")],
    "equation": [("annotated_equation", "each term color-coded with bracketed explanations"),
                 ("computation_graph", "how the quantity is assembled from inputs"),
                 ("intuition_glossary", "geometric/continuum intuition + symbol table")],
    "matrix_computation": [("matrix_factorization_grid", "populated 2D matrix grids with cell reconstruction dot-product arithmetic"),
                           ("comparative_state_spaces", "orthogonal high-D failure vs compressed low-rank semantic subspace"),
                           ("spectral_decomposition", "eigenvector projection and singular value decomposition axes")],
    "geometric_metric_space": [("metric_geometry_clusters", "continuous 2D metric space with unit sphere arc, chord vs cosine, and cluster centroid attraction"),
                               ("divisive_density_clustering", "hyperplane cutting vs density cores and outlier noise segregation"),
                               ("manifold_projection_spaces", "high-D to 2D projection showing local neighborhood vs global geometry preservation")],
    "mechanistic_causal": [("causal_dag", "directed acyclic graph with signed paths and confounder conditioning"),
                           ("reaction_pathway", "reaction network with stoichiometric fluxes, activation and inhibition"),
                           ("compartmental_flow", "state transition boxes with differential rates and feedback")],
    "probabilistic_graphical": [("hierarchical_generative_plate", "Bayesian plate notation with hyperparameter priors and discrete sampling"),
                                ("markov_state_graph", "transition probability states with emission nodes"),
                                ("probabilistic_simplex", "Dirichlet topic mixture simplices and distribution boundaries")],
}

DISPLAY_EQ = [r"\$\$(.+?)\$\$", r"\\\[(.+?)\\\]", r"\\begin\{(equation|align|gather|multline)\*?\}(.+?)\\end\{\1\*?\}"]
INLINE_EQ = r"(?<![\\$])\$(?!\$)(.+?)(?<!\\)\$"


def read_input(path=None, text=None):
    if text is not None:
        return text
    ext = os.path.splitext(path)[1].lower()
    if ext == ".docx":
        try:
            import docx  # python-docx
            return "\n\n".join(p.text for p in docx.Document(path).paragraphs)
        except ImportError:
            sys.exit("reading .docx needs python-docx (pip install python-docx), or paste the text")
    if ext == ".pdf":
        try:
            return subprocess.run(["pdftotext", "-layout", path, "-"], capture_output=True, text=True, check=True).stdout
        except Exception:
            try:
                import pypdf
                return "\n\n".join(p.extract_text() or "" for p in pypdf.PdfReader(path).pages)
            except ImportError:
                sys.exit("reading .pdf needs pdftotext or pypdf, or paste the text")
    return open(path, encoding="utf-8", errors="replace").read()


def clean_tex(t):
    t = re.sub(r"(?<!\\)%.*", "", t)                                   # comments
    t = re.sub(r"\\(cite|ref|eqref|label)\{[^}]*\}", "", t)
    t = re.sub(r"\\(emph|textit|textbf|underline)\{([^}]*)\}", r"\2", t)
    return t


def split_passages(text):
    """Split into passages at headings / blank lines; keep display equations with their paragraph."""
    text = text.replace("\r\n", "\n")
    blocks, cur, heading = [], [], None
    lines = text.split("\n")
    in_eq = False
    for ln in lines:
        s = ln.strip()
        if re.match(r"^(#{1,6}\s|\\(sub)*section\*?\{)", s):
            if cur:
                blocks.append((heading, "\n".join(cur).strip())); cur = []
            heading = re.sub(r"^#+\s*|\\(sub)*section\*?\{|\}$", "", s)
            continue
        if s.count("$$") % 2 == 1 or re.match(r"\\begin\{(equation|align)", s) or re.match(r"\\end\{(equation|align)", s):
            in_eq = not in_eq if "$$" in s or "\\begin" in s else False
        if not s and not in_eq:
            if cur:
                blocks.append((heading, "\n".join(cur).strip())); cur = []
            continue
        cur.append(ln)
    if cur:
        blocks.append((heading, "\n".join(cur).strip()))
    # merge a block that is only a display equation into the previous paragraph
    merged = []
    for h, b in blocks:
        if merged and re.fullmatch(r"\s*(\$\$.+?\$\$|\\\[.+?\\\]|\\begin\{.+?\\end\{[a-z*]+\})\s*[.,]?\s*", b, re.S):
            ph, pb = merged[-1]; merged[-1] = (ph, pb + "\n" + b)
        else:
            merged.append((h, b))
    return merged


def analyze_passage(t):
    plain = re.sub(r"\$\$.+?\$\$|\\\[.+?\\\]", " EQUATION ", t, flags=re.S)
    words = re.findall(r"[A-Za-z][A-Za-z\-']*", plain)
    disp = []
    for pat in DISPLAY_EQ:
        for m in re.finditer(pat, t, re.S):
            disp.append(m.group(m.lastindex).strip())
    inline = [m.group(1).strip() for m in re.finditer(INLINE_EQ, re.sub(r"\$\$.+?\$\$", "", t, flags=re.S))]
    low = plain.lower()
    cues = {k: sum(len(re.findall(p, low)) for p in pats) for k, pats in CUES.items()}
    cues["architecture"] = cues["architecture"] // 2          # generic words; weak evidence on its own
    if disp or len(inline) >= 3:
        cues["equation"] = 6 + 3 * len(disp) + len(inline) // 2
    enums = re.findall(r"\((?:i{1,3}|iv|v|[a-e]|\d)\)|\b(?:first|second|third|finally)\b", low)
    acr = sorted(set(re.findall(r"\b[A-Z][A-Z0-9\-]{1,}[a-z]?\b", plain)) - {"EQUATION"})
    nums = re.findall(r"\b\d[\d,]*(?:\.\d+)?\s?(?:%|-dimensional|D\b|[a-zA-Z]{1,3}\b)?", plain)
    sentences = [s.strip() for s in re.split(r"(?<=[.;:])\s+(?=[A-Z(])", plain) if len(s.split()) > 3]
    return dict(words=len(words), sentences=len(sentences), display_equations=disp, inline_math=inline,
                cues=cues, enumerations=len(enums), acronyms=acr, numbers=[n.strip() for n in nums][:30])


def suggest(cues):
    """Three distinct figure types. Default: three layouts of the dominant structure; if a second
    structure is strong (>= half the dominant score) use two + one alternative lens from it."""
    ranked = [k for v, k in sorted(((v, k) for k, v in cues.items() if v > 0), reverse=True)]
    if not ranked:
        return [("concept_map", "fallback"), ("stage_chain", "fallback"), ("method_cards", "fallback")]
    # Active scientific/computational families take precedence over generic cards/timelines
    sci_fams = ["geometric_metric_space", "matrix_computation", "mechanistic_causal", "probabilistic_graphical", "equation"]
    sci_candidates = [(cues[k], k) for k in sci_fams if k in cues and cues[k] >= 2]
    if sci_candidates:
        sci_candidates.sort(reverse=True)
        best_sci = sci_candidates[0][1]
        if best_sci in ranked:
            ranked.remove(best_sci)
            ranked.insert(0, best_sci)
    dom = ranked[0]
    second = next((k for k in ranked[1:] if cues[k] >= 0.5 * cues[dom] and k not in ("architecture",)), None)
    if dom in sci_fams and second not in sci_fams:
        second = None
    picks, seen = [], set()

    def take(fam_key, n):
        for fam, desc in FAMILIES.get(fam_key, []):
            if len(picks) < n and fam not in seen:
                picks.append((fam, f"{fam_key}: {desc}")); seen.add(fam)
    take(dom, 2 if second else 3)
    if second:
        take(second, 3)
    for k in ranked[1:]:
        take(k, 3)
    if dom in ("process", "architecture") and cues.get("feedback", 0) >= 2 and "numbered_cycle" not in seen:
        picks[-1] = ("numbered_cycle", "feedback: stages around a hub; closing arrow = feedback")
    return picks[:3]


def slugify(t, n=4):
    w = [x.lower() for x in re.findall(r"[A-Za-z0-9]+", t) if x.lower() not in STOP][:n]
    return "_".join(w) or "passage"


STOP = set("a an the of and or to in on for with by from as at is are was were be been this that these those we our "
           "it its each such their which into using use used than then also both can may".split())


def analyze(text, split=None, min_words=40):
    text = clean_tex(text)
    blocks = split_passages(text)
    total = sum(len(b.split()) for _, b in blocks)
    if split is None:   # long input, or several headed sections -> one passage per paragraph/section
        split = total > 350 or len({h for h, _ in blocks}) >= 2
    if not split:
        blocks = [(blocks[0][0] if blocks else None, "\n\n".join(b for _, b in blocks))]
    out = []
    for i, (h, b) in enumerate(blocks):
        a = analyze_passage(b)
        if a["words"] < min_words and split:
            continue
        a.update(index=len(out) + 1, heading=h, text=b, slug=slugify(h or b), suggestions=suggest(a["cues"]))
        out.append(a)
    return out


def to_markdown(passages):
    md = []
    for p in passages:
        md += [f"## Passage {p['index']}: {p['heading'] or p['slug']}", "",
               f"- words: {p['words']}, sentences: {p['sentences']}, enumerations: {p['enumerations']}",
               f"- display equations: {len(p['display_equations'])}" + "".join(f"\n  - `{e}`" for e in p["display_equations"]),
               f"- inline math: {', '.join('`' + m + '`' for m in p['inline_math'][:12]) or '—'}",
               f"- acronyms: {', '.join(p['acronyms']) or '—'}",
               f"- numbers: {', '.join(p['numbers'][:15]) or '—'}",
               "- structure cues: " + ", ".join(f"{k} {v}" for k, v in sorted(p["cues"].items(), key=lambda kv: -kv[1]) if v),
               "- suggested prototypes:"] + [f"  {j + 1}. **{f}** — {why}" for j, (f, why) in enumerate(p["suggestions"])] + [""]
    return "\n".join(md)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("path", nargs="?"); ap.add_argument("--text")
    ap.add_argument("--split", action="store_true", help="force one passage per paragraph/section")
    ap.add_argument("--whole", action="store_true", help="force the whole input as one passage")
    ap.add_argument("--min-words", type=int, default=40); ap.add_argument("--json")
    a = ap.parse_args()
    if not a.path and a.text is None:
        a.text = sys.stdin.read()
    t = read_input(a.path, a.text)
    ps = analyze(t, True if a.split else False if a.whole else None, a.min_words)
    print(to_markdown(ps))
    if a.json:
        json.dump(ps, open(a.json, "w"), indent=1)


if __name__ == "__main__":
    main()
'''

# ================================================================================================
FILES['scripts/audit_drawio.py'] = r'''#!/usr/bin/env python3
"""
audit_drawio.py — is this figure ready for an academic article?

    python audit_drawio.py fig.drawio [--brief brief.yaml] [--theme theme.yaml] [--out-dir DIR] [--tag before]

Checks (all at the TARGET PRINT SIZE from the brief: width_in, min_font_pt, grayscale, colorblind):
  legibility   font sizes in pt at print size, hairline strokes, low-resolution embedded images
  color        palette size, off-theme colors, text contrast (WCAG), grayscale and color-vision-
               deficiency (deuteranopia / protanopia) separability of category fills
  typography   number of font families / sizes, sizes not in theme
  math         math flag, LaTeX that fails to parse, Unicode math in plain labels (inconsistent notation)
  layout       lint (overlaps, overflow, near-miss alignment, uneven gaps), margins, excess whitespace,
               aspect ratio vs column, in-figure titles, long labels, density
  connectors   dangling edge ends next to shapes, stroke / arrow-head variety
Writes <tag>_audit.md, <tag>_audit.json and <tag>_print_preview.png (actual print size at 150 dpi).
"""
from __future__ import annotations

import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):
    _sys.stdout.reconfigure(encoding="utf-8")
import argparse
import base64
import io
import json
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
from drawio_doc import Doc  # noqa: E402

DEFAULT_BRIEF = dict(width_in=7.0, min_font_pt=7.0, grayscale=False, colorblind=True)
CVD = {"deuteranopia": [[0.367322, 0.860646, -0.227968], [0.280085, 0.672501, 0.047413], [-0.011820, 0.042940, 0.968881]],
       "protanopia": [[0.152286, 1.052583, -0.204868], [0.114503, 0.786281, 0.099216], [-0.003882, -0.048116, 1.051998]]}
UNICODE_MATH = "λθαβγδεσμπρτφωΣΔΩ∑∏∫≤≥≠≈×÷∈∉∞√∂∇±→⇒"


def load_yaml(p):
    if not p or not os.path.exists(p):
        return {}
    if p.endswith((".yaml", ".yml")):
        import yaml
        return yaml.safe_load(open(p, encoding="utf-8")) or {}
    if p.endswith(".json"):
        return json.load(open(p, encoding="utf-8"))
    import tomllib
    return tomllib.loads(open(p, encoding="utf-8").read())


# ---------------- color helpers
def hex2rgb(h):
    h = h.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def lin(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def delin(c):
    c = max(0.0, min(1.0, c))
    return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def luminance(rgb):
    r, g, b = (lin(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def to_lab(rgb):
    r, g, b = (lin(c) for c in rgb)
    x = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    z = (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883
    f = lambda t: t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116  # noqa: E731
    return (116 * f(y) - 16, 500 * (f(x) - f(y)), 200 * (f(y) - f(z)))


def de(a, b):
    return math.dist(to_lab(a), to_lab(b))


def simulate(rgb, kind):
    m = CVD[kind]
    l = [lin(c) for c in rgb]
    return tuple(delin(sum(m[i][j] * l[j] for j in range(3))) for i in range(3))


def blend(rgb, alpha, bg=(1, 1, 1)):
    return tuple(alpha * c + (1 - alpha) * b for c, b in zip(rgb, bg))


def is_hex(v):
    return bool(v) and re.fullmatch(r"#[0-9a-fA-F]{3}([0-9a-fA-F]{3})?", v.strip()) is not None


# ---------------- audit
def category_count(path):
    """Distinct effective fill colors (opacity applied, dE >= 8 apart) — a proxy for color-coded categories."""
    doc = Doc.load(path)
    page_bg = hex2rgb(doc.model.get("background")) if is_hex(doc.model.get("background")) else (1, 1, 1)
    reps = []
    for c in doc.vertices():
        f = c.get("fillColor")
        if not is_hex(f) or c.is_text:
            continue
        a = float(c.get("fillOpacity", 100)) / 100 * float(c.get("opacity", 100)) / 100
        eff = blend(hex2rgb(f), a, page_bg)
        if contrast(eff, page_bg) < 1.04:
            continue
        if all(de(eff, r) >= 8 for r in reps):
            reps.append(eff)
    return len(reps)


def audit(path, brief=None, theme_path=None, accepted=(), reference=None):
    b = dict(DEFAULT_BRIEF); b.update({k: v for k, v in (brief or {}).items() if v is not None})
    doc = Doc.load(path)
    pw, ph = doc.page
    cb = doc.content_bbox()
    fig_w = max(cb[2], 1)
    pt_per_px = b["width_in"] * 72 / max(pw, 1)
    issues = {k: [] for k in ("legibility", "color", "typography", "math", "layout", "connectors")}
    stats = {}
    page_bg = hex2rgb(doc.model.get("background")) if is_hex(doc.model.get("background")) else (1, 1, 1)

    # --- legibility
    sizes, fams = {}, {}
    for c in doc.vertices():
        if not c.plain or c.is_group:
            continue
        fs = float(c.get("fontSize", 11))
        sizes[fs] = sizes.get(fs, 0) + 1
        if not c.is_math:
            fams[c.get("fontFamily", "Helvetica")] = fams.get(c.get("fontFamily", "Helvetica"), 0) + 1
        pt = fs * pt_per_px * (1.0 if not c.is_math else 1.0)
        if pt < b["min_font_pt"] - 0.05:
            issues["legibility"].append(f"{c.id}: '{c.plain[:30]}' is {pt:.1f} pt at {b['width_in']} in wide (min {b['min_font_pt']} pt)")
    for c in doc.cells:
        sw = float(c.get("strokeWidth", 1)) if (c.is_edge or (c.is_vertex and c.get("strokeColor") not in (None, "none"))) else None
        if sw is not None and sw * pt_per_px < 0.45 and not c.is_text:
            issues["legibility"].append(f"{c.id}: stroke {sw:g}px = {sw * pt_per_px:.2f} pt (< 0.5 pt hairline)")
            break
    for c in doc.vertices():
        if c.is_image:
            m = re.match(r"data:image/(png|jpeg|jpg|webp),(.+)", c.get("image", ""), re.S)
            if m:
                try:
                    from PIL import Image
                    im = Image.open(io.BytesIO(base64.b64decode(m.group(2))))
                    g = c.abs_geo()
                    printed_in = g[2] * pt_per_px / 72
                    dpi = im.width / max(printed_in, 1e-6)
                    if dpi < 300:
                        issues["legibility"].append(f"{c.id}: embedded raster is {dpi:.0f} dpi at print size (journals want >= 300)")
                except Exception:
                    pass

    # --- color
    th = load_yaml(theme_path) if theme_path else {}
    palette = {v.lower() for v in (th.get("colors") or {}).values()}
    used = {}
    for c in doc.cells:
        for k in ("fillColor", "strokeColor", "fontColor", "gradientColor"):
            v = c.get(k)
            if is_hex(v):
                used[v.lower()] = used.get(v.lower(), 0) + 1
        for m in re.finditer(r'color="?(#[0-9a-fA-F]{3,6})', c.value):
            used[m.group(1).lower()] = used.get(m.group(1).lower(), 0) + 1
    stats["colors_used"] = used
    chromatic = [h for h in used if max(hex2rgb(h)) - min(hex2rgb(h)) > 0.08]
    if len(chromatic) > 4:
        issues["color"].append(f"{len(chromatic)} distinct hues ({', '.join(sorted(chromatic))}); academic figures read best with <= 3 hues + tints")
    if palette:
        off = sorted(h for h in used if h not in palette)
        if off:
            issues["color"].append(f"off-theme colors: {', '.join(off)}")
    # category fills (effective color after opacity)
    fills = {}
    for c in doc.vertices():
        f = c.get("fillColor")
        if not is_hex(f) or c.is_text:
            continue
        a = float(c.get("fillOpacity", 100)) / 100 * float(c.get("opacity", 100)) / 100
        eff = blend(hex2rgb(f), a, page_bg)
        if contrast(eff, page_bg) < 1.08:
            continue
        key = "#%02x%02x%02x" % tuple(round(x * 255) for x in eff)
        fills.setdefault(key, []).append(c.id)
    keys = sorted(fills)
    stats["category_fills"] = {k: len(v) for k, v in fills.items()}
    for i in range(len(keys)):
        for j in range(i + 1, len(keys)):
            A, B = hex2rgb(keys[i]), hex2rgb(keys[j])
            if de(A, B) < 8:
                continue
            if b.get("grayscale") and abs(to_lab(A)[0] - to_lab(B)[0]) < 12:
                issues["color"].append(f"fills {keys[i]} and {keys[j]} differ by only {abs(to_lab(A)[0] - to_lab(B)[0]):.0f} L* in grayscale "
                                       f"(e.g. {fills[keys[i]][0]} vs {fills[keys[j]][0]}) — add pattern/outline or change lightness")
            if b.get("colorblind"):
                for kind in CVD:
                    d2 = de(simulate(A, kind), simulate(B, kind))
                    if d2 < 8:
                        issues["color"].append(f"fills {keys[i]} vs {keys[j]} nearly identical under {kind} (dE {d2:.1f})")
                        break
    if reference and os.path.exists(reference):
        before, after = category_count(reference), category_count(path)
        stats["category_colors"] = {"before": before, "after": after}
        if after < before:
            issues["color"].append(f"color-coded categories dropped from {before} to {after} distinct fills vs the original — "
                                   "a color pass or edit erased a distinction (restore it or confirm it was intended)")
    # text contrast
    verts = [c for c in doc.vertices() if c.abs_geo()]
    for c in verts:
        if not c.plain or c.is_math and False:
            continue
        fc = c.get("fontColor", "#000000")
        if not is_hex(fc):
            continue
        g = c.abs_geo()
        bgc = None
        if is_hex(c.get("fillColor")) and not c.is_text:
            a = float(c.get("fillOpacity", 100)) / 100
            bgc = blend(hex2rgb(c.get("fillColor")), a, page_bg)
        else:
            cx, cy = g[0] + g[2] / 2, g[1] + g[3] / 2
            best = None
            for o in verts:
                if o is c or not is_hex(o.get("fillColor")) or o.is_text or o.is_image:
                    continue
                og = o.abs_geo()
                if og[0] <= cx <= og[0] + og[2] and og[1] <= cy <= og[1] + og[3]:
                    if best is None or og[2] * og[3] < best[0]:
                        best = (og[2] * og[3], o)
            if best:
                o = best[1]
                bgc = blend(hex2rgb(o.get("fillColor")), float(o.get("fillOpacity", 100)) / 100, page_bg)
        bgc = bgc or page_bg
        ratio = contrast(hex2rgb(fc), bgc)
        big = float(c.get("fontSize", 11)) * pt_per_px >= 14 or (int(float(c.get("fontStyle", 0))) & 1)
        if ratio < (3.0 if big else 4.5):
            issues["color"].append(f"{c.id}: text contrast {ratio:.1f}:1 ('{c.plain[:25]}', {fc} on {'#%02x%02x%02x' % tuple(round(x * 255) for x in bgc)})")

    # --- typography
    stats["font_families"] = fams; stats["font_sizes"] = sizes
    if len(fams) > 2:
        issues["typography"].append(f"{len(fams)} font families: {', '.join(fams)} (use 1, at most 2)")
    if len(sizes) > 6:
        issues["typography"].append(f"{len(sizes)} distinct font sizes {sorted(sizes)} (use <= 5-6 roles)")
    if th.get("sizes"):
        roles = {float(v) for v in th["sizes"].values()}
        odd = sorted(s for s in sizes if s not in roles)
        if odd:
            issues["typography"].append(f"font sizes not in theme: {odd}")

    # --- math
    mlabels = [c for c in doc.vertices() if c.is_math]
    inline = [c for c in doc.vertices() if not c.is_math and re.search(r"\\\(.+?\\\)", c.plain)]
    stats["math_labels"] = len(mlabels); stats["inline_math_labels"] = len(inline)
    if (mlabels or inline) and not doc.math:
        issues["math"].append("labels contain $$…$$ but the diagram math flag is off (draw.io shows raw LaTeX)")
    try:
        from drawio_kit import render_math
        for c in mlabels:
            src = re.fullmatch(r"\s*\$\$(.+)\$\$\s*", c.plain, re.S).group(1)
            if render_math(src, 20) is None:
                issues["math"].append(f"{c.id}: LaTeX may not render: {src[:50]}")
    except Exception:
        pass
    uni = [c for c in doc.vertices() if c.plain and not c.is_math and any(ch in UNICODE_MATH for ch in c.plain)]
    if uni and (mlabels or inline):
        issues["math"].append(f"{len(uni)} plain labels use Unicode math ({', '.join(sorted({ch for c in uni for ch in c.plain if ch in UNICODE_MATH}))}) "
                              f"while {len(mlabels)} use LaTeX — make notation consistent (e.g. {uni[0].id})")
    elif uni:
        issues["math"].append(f"{len(uni)} labels write math in Unicode ({uni[0].id}: '{uni[0].plain[:25]}'); consider $$LaTeX$$ labels matching the paper")

    # --- layout
    try:
        from lint_drawio import lint
        L = lint(path, theme_path)
        # off-theme values are already reported under color / typography
        issues["layout"] += [f"lint: {w}" for w in L["errors"] + L["warnings"] if not w.startswith("off-theme")]
    except Exception as e:
        issues["layout"].append(f"lint failed: {e}")
    m = [cb[0], cb[1], pw - cb[0] - cb[2], ph - cb[1] - cb[3]]
    stats["margins"] = [round(v, 1) for v in m]
    if min(m) < 6:
        issues["layout"].append(f"content touches the page edge (margins l,t,r,b = {[round(v) for v in m]})")
    if m[0] + m[2] > 0.2 * pw or m[1] + m[3] > 0.2 * ph:
        issues["layout"].append(f"excess page whitespace (margins {[round(v) for v in m]}) — fit page to content")
    aspect = cb[3] / max(cb[2], 1)
    stats["aspect_h_over_w"] = round(aspect, 2)
    if b["width_in"] <= 3.6 and aspect > 1.3:
        issues["layout"].append(f"tall figure (h/w = {aspect:.2f}) for a single column; consider a wider layout")
    if b["width_in"] >= 6 and aspect < 0.25:
        issues["layout"].append(f"very flat figure (h/w = {aspect:.2f}); text will be small when scaled to width")
    texts = [c for c in doc.vertices() if c.plain and not c.is_math]
    stats["text_items"] = len(texts)
    if len(texts) > 35:
        issues["layout"].append(f"{len(texts)} text items — dense; move explanations to the caption")
    for c in texts:
        if len(c.plain.split()) > 16:
            issues["layout"].append(f"{c.id}: long label ({len(c.plain.split())} words) — shorten or move to caption")
    if texts:
        top = [c for c in texts if c.abs_geo()[1] < cb[1] + 0.08 * cb[3]]
        mx = max(float(c.get("fontSize", 11)) for c in texts)
        for c in top:
            if float(c.get("fontSize", 11)) >= mx and float(c.get("fontSize", 11)) >= 1.3 * sorted(sizes)[len(sizes) // 2] \
                    and len(c.plain.split()) >= 3 and c.abs_geo()[2] > 0.5 * cb[2]:
                issues["layout"].append(f"{c.id}: in-figure title '{c.plain[:40]}' — journals put titles in the caption")

    # --- connectors
    sws, heads = {}, {}
    for e in doc.edges():
        sws[e.get("strokeWidth", "1")] = 1
        if e.get("endArrow", "classic") != "none":
            heads[e.get("endSize", "6")] = 1
        for side, ptag in (("source", "sourcePoint"), ("target", "targetPoint")):
            if e.el.get(side):
                continue
            p = next((p for p in e.el.iter("mxPoint") if p.get("as") == ptag), None)
            if p is None:
                continue
            x, y = float(p.get("x", 0)), float(p.get("y", 0))
            for v in verts:
                if v.is_text or v.is_group or v.is_image:
                    continue
                g = v.abs_geo()
                dx = max(g[0] - x, 0, x - g[0] - g[2]); dy = max(g[1] - y, 0, y - g[1] - g[3])
                inside = g[0] < x < g[0] + g[2] and g[1] < y < g[1] + g[3]
                if (math.hypot(dx, dy) <= 8 and not inside and g[2] > 1 and g[3] > 1):
                    issues["connectors"].append(f"{e.id}: free {side} end ({x:.0f},{y:.0f}) is {math.hypot(dx, dy):.0f}px from {v.id} — attach it")
                    break
    if len(sws) > 3:
        issues["connectors"].append(f"{len(sws)} different edge stroke widths {sorted(sws, key=float)} (use 2-3 roles)")
    if len(heads) > 2:
        issues["connectors"].append(f"{len(heads)} arrow-head sizes {sorted(heads, key=float)}")

    accepted = [x for x in (accepted or []) if x]
    ignored = 0
    if accepted:
        for k in issues:
            keep = [x for x in issues[k] if not any(s in x for s in accepted)]
            ignored += len(issues[k]) - len(keep); issues[k] = keep
    stats["accepted_ignored"] = ignored
    status = {k: ("pass" if not v else "warn" if len(v) <= 3 else "fail") for k, v in issues.items()}
    n = sum(len(v) for v in issues.values())
    score = max(0, 100 - sum(min(len(v), 8) * w for (k, v), w in zip(issues.items(), (4, 3, 2, 4, 2, 2))))
    return dict(file=path, brief=b, pt_per_px=round(pt_per_px, 3), issues=issues, status=status, stats=stats,
                score=score, n_issues=n)


def write_report(r, out_dir, tag):
    os.makedirs(out_dir, exist_ok=True)
    b = r["brief"]
    md = [f"# Audit ({tag}): `{os.path.basename(r['file'])}`", "",
          f"Target: **{b['width_in']} in** wide, min font **{b['min_font_pt']} pt**, grayscale-safe: {b.get('grayscale')}, "
          f"colorblind-safe: {b.get('colorblind')}  (1 px = {r['pt_per_px']} pt)", "",
          f"**Readiness score: {r['score']}/100**  ({r['n_issues']} issues)", "",
          "| area | status | issues |", "|---|---|---|"]
    for k, v in r["issues"].items():
        md.append(f"| {k} | {r['status'][k]} | {len(v)} |")
    for k, v in r["issues"].items():
        if v:
            md += ["", f"## {k}", ""] + [f"- {x}" for x in v[:40]] + ([f"- … {len(v) - 40} more"] if len(v) > 40 else [])
    s = r["stats"]
    md += ["", "## stats", "", f"- font families: {s.get('font_families')}", f"- font sizes: {s.get('font_sizes')}",
           f"- colors used: {s.get('colors_used')}", f"- margins l,t,r,b: {s.get('margins')}; h/w = {s.get('aspect_h_over_w')}",
           f"- text items: {s.get('text_items')}; math labels: {s.get('math_labels')} (+{s.get('inline_math_labels', 0)} with inline math)",
           f"- accepted warnings ignored (brief review.accepted_warnings): {s.get('accepted_ignored', 0)}"]
    p = os.path.join(out_dir, f"{tag}_audit.md")
    open(p, "w", encoding="utf-8").write("\n".join(md) + "\n")
    json.dump(r, open(os.path.join(out_dir, f"{tag}_audit.json"), "w", encoding="utf-8"), indent=1, default=str)
    return p


def print_preview(path, out_dir, tag, width_in, dpi=150):
    from render_preview import render_kit
    out = os.path.join(out_dir, f"{tag}_print_preview.png")
    render_kit(path, out, scale=2.0, width=int(width_in * dpi))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("drawio"); ap.add_argument("--brief"); ap.add_argument("--theme")
    ap.add_argument("--out-dir", default="."); ap.add_argument("--tag", default="audit")
    ap.add_argument("--width-in", type=float); ap.add_argument("--min-pt", type=float)
    ap.add_argument("--reference", help="original .drawio: report lost color categories")
    a = ap.parse_args()
    br = load_yaml(a.brief) if a.brief else {}
    br = br.get("target", br) if isinstance(br, dict) else {}
    if a.width_in: br["width_in"] = a.width_in
    if a.min_pt: br["min_font_pt"] = a.min_pt
    full = load_yaml(a.brief) if a.brief else {}
    r = audit(a.drawio, br, a.theme, (full.get("review") or {}).get("accepted_warnings", []), a.reference)
    p = write_report(r, a.out_dir, a.tag)
    pp = print_preview(a.drawio, a.out_dir, a.tag, r["brief"]["width_in"])
    print(f"score {r['score']}/100, {r['n_issues']} issues: " + ", ".join(f"{k} {len(v)}" for k, v in r["issues"].items()))
    for k, v in r["issues"].items():
        for x in v[:6]:
            print(f"  [{k}] {x}")
    print("wrote", p, "and", pp)


if __name__ == "__main__":
    main()
'''

# ================================================================================================
FILES['scripts/brief.py'] = r'''#!/usr/bin/env python3
"""
brief.py — record interview answers and derive the concrete targets.

    python brief.py WORK --set target.venue=elsevier --set target.column=one_and_half \
                         --set target.print_mode=grayscale_safe --set style.font="Times New Roman" \
                         --set style.palette=okabe_ito --set intent.takeaway="..."  --resolve
    python brief.py WORK --show

--resolve derives: target.width_in / min_font_pt from assets/venues.yaml (unless set explicitly),
target.grayscale from print_mode, and applies style.palette (okabe_ito | grayscale | navy_default |
keep | a path to a theme file) and style.font (family name | keep) to WORK/theme.yaml, keeping the
theme's other roles, sizes and strokes. Values are parsed as YAML (numbers, booleans, lists).
"""
from __future__ import annotations

import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):
    _sys.stdout.reconfigure(encoding="utf-8")
import argparse
import os
import sys

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
COLUMN_ALIASES = {"single column": "single", "single": "single", "1.5 column": "one_and_half", "1.5": "one_and_half",
                  "one_and_half": "one_and_half", "double": "double", "full text width (double column)": "double",
                  "full": "double", "double column": "double"}
VENUE_ALIASES = {"ieee journal / conference": "ieee", "elsevier journal": "elsevier", "springer (lncs)": "springer_lncs",
                 "thesis / dissertation": "thesis", "lncs": "springer_lncs", "springer": "springer_lncs"}
PALETTES = {"okabe_ito": "okabe_ito.yaml", "color-blind-safe preset (okabe-ito)": "okabe_ito.yaml",
            "grayscale": "grayscale.yaml", "grayscale preset": "grayscale.yaml", "navy_default": "navy_default.yaml"}


def parse_value(v):
    """'a | b' -> list of strings; true/false/numbers -> typed; everything else stays a raw string."""
    v = v.strip()
    if not v:
        return ""
    if " | " in v:
        return [x.strip() for x in v.split(" | ") if x.strip()]
    try:
        x = yaml.safe_load(v)
        return x if isinstance(x, (bool, int, float)) else v
    except yaml.YAMLError:
        return v


def set_key(d, dotted, value):
    ks = dotted.split(".")
    for k in ks[:-1]:
        d = d.setdefault(k, {}) if isinstance(d.get(k), dict) else d.setdefault(k, {}) if k not in d else d[k]
    d[ks[-1]] = value


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("work"); ap.add_argument("--set", action="append", default=[]); ap.add_argument("--resolve", action="store_true")
    ap.add_argument("--show", action="store_true")
    a = ap.parse_args()
    bp = os.path.join(a.work, "brief.yaml")
    b = yaml.safe_load(open(bp, encoding="utf-8")) or {}
    explicit = set()
    for kv in a.set:
        k, v = kv.split("=", 1)
        set_key(b, k.strip(), parse_value(v))
        explicit.add(k.strip())
    if a.resolve:
        venues = yaml.safe_load(open(os.path.join(SKILL, "assets", "venues.yaml"), encoding="utf-8"))
        t = b.setdefault("target", {})
        venue = VENUE_ALIASES.get(str(t.get("venue", "generic")).lower(), str(t.get("venue", "generic")).lower())
        col = COLUMN_ALIASES.get(str(t.get("column", "double")).lower(), str(t.get("column", "double")).lower())
        preset = venues.get(venue, venues["generic"])
        cols = preset["columns"]
        if "target.width_in" not in explicit and col in cols:
            t["width_in"] = cols[col]
        elif "target.width_in" not in explicit and col not in cols:
            t["width_in"] = cols.get("double", 7.0)
        if "target.min_font_pt" not in explicit:
            t["min_font_pt"] = preset["min_font_pt"]
        t["venue"], t["column"] = venue, col
        pm = str(t.get("print_mode", "color")).lower()
        t["grayscale"] = "gray" in pm
        if isinstance(t.get("colorblind"), str):
            t["colorblind"] = t["colorblind"].lower().startswith("y")
        # theme edits
        tp = b.get("style", {}).get("theme") or os.path.join(a.work, "theme.yaml")
        theme = yaml.safe_load(open(tp, encoding="utf-8"))
        pal = str(b.get("style", {}).get("palette", "keep"))
        src = PALETTES.get(pal.lower()) if pal.lower() in PALETTES else (pal if os.path.exists(pal) else None)
        if src:
            p = src if os.path.exists(src) else os.path.join(SKILL, "assets", "themes", src)
            new = yaml.safe_load(open(p, encoding="utf-8"))["colors"]
            theme.setdefault("colors", {}).update(new)
            print(f"palette: applied {os.path.basename(p)} to {tp}")
        font = str(b.get("style", {}).get("font", "keep"))
        if font.lower() not in ("keep", "keep current", ""):
            fam = {"times new roman (times-based journals)": "Times New Roman", "helvetica / arial (sans)": "Helvetica",
                   "latin modern / computer modern (latex look)": "Latin Modern Roman"}.get(font.lower(), font)
            theme.setdefault("fonts", {})["paper"] = {"family": fam}
            theme["default_font"] = "paper"
            print(f"font: default label font -> {fam}")
        yaml.safe_dump(theme, open(tp, "w", encoding="utf-8"), sort_keys=False, allow_unicode=True)
    yaml.safe_dump(b, open(bp, "w", encoding="utf-8"), sort_keys=False, allow_unicode=True)
    if a.show or a.resolve:
        t = b.get("target", {})
        print(f"target: {t.get('venue')} {t.get('column')} -> {t.get('width_in')} in, min {t.get('min_font_pt')} pt, "
              f"grayscale {t.get('grayscale')}, colorblind {t.get('colorblind')}")
        print(f"intent: {b.get('intent')}")
        print(f"content: {b.get('content')}")


if __name__ == "__main__":
    main()
'''

# ================================================================================================
FILES['scripts/compare.py'] = r'''#!/usr/bin/env python3
"""
compare.py — quantify and visualize how closely a rebuilt diagram matches the source image.

    python compare.py SOURCE.png PREVIEW.png --out-dir work/compare --tag iter_03
    python compare.py SOURCE.png fig.drawio  --out-dir work/compare          # renders the .drawio first

Writes (prefix = tag):
  <tag>_side.png      source | preview side by side, shared coordinate grid
  <tag>_overlay.png   50/50 blend (ghosting = misalignment)
  <tag>_edges.png     source edges RED, preview edges CYAN, matches WHITE/GRAY  <- best for alignment work
  <tag>_heat.png      per-cell mismatch heatmap with cell coordinates (worst cells outlined)
  <tag>_metrics.json  scores + worst cells (in source px) — use the boxes with `inspect_image.py zoom`

Scores (0..1, higher is better):
  pixel_similarity  1 - mean |gray difference| (after slight blur) — color/fill agreement
  edge_f1           F1 of edge pixels within a 3 px tolerance — geometry/text placement agreement
  score             0.4 * pixel_similarity + 0.6 * edge_f1
"""
from __future__ import annotations

import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):
    _sys.stdout.reconfigure(encoding="utf-8")
import argparse
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from drawio_kit import find_font_file  # noqa: E402


def _font(px):
    p = find_font_file("Helvetica")
    return ImageFont.truetype(p, max(8, int(px))) if p else ImageFont.load_default()


def edges(gray):
    try:
        import cv2
        return cv2.Canny(gray, 60, 160) > 0
    except ImportError:
        g = gray.astype(float)
        gx = np.zeros_like(g); gy = np.zeros_like(g)
        gx[:, 1:-1] = g[:, 2:] - g[:, :-2]
        gy[1:-1, :] = g[2:, :] - g[:-2, :]
        mag = np.hypot(gx, gy)
        return mag > max(40, np.percentile(mag, 90))


def dilate(mask, r):
    try:
        from scipy import ndimage
        return ndimage.binary_dilation(mask, iterations=r)
    except ImportError:
        out = mask.copy()
        for dy in range(-r, r + 1):
            for dx in range(-r, r + 1):
                out |= np.roll(np.roll(mask, dy, 0), dx, 1)
        return out


def compare(src_path, prev_path, out_dir, tag="cmp", cell=None, tol=3, quiet=False):
    os.makedirs(out_dir, exist_ok=True)
    if prev_path.endswith(".drawio"):
        from render_preview import render_kit
        rendered = os.path.join(out_dir, f"{tag}_preview.png")
        with Image.open(src_path) as s:
            render_kit(prev_path, rendered, width=s.width)
        prev_path = rendered
    A = Image.open(src_path).convert("RGB")
    B = Image.open(prev_path).convert("RGB")
    if B.size != A.size:
        B = B.resize(A.size, Image.LANCZOS)
    W, H = A.size
    ga = np.asarray(A.convert("L").filter(ImageFilter.GaussianBlur(1.2))).astype(float)
    gb = np.asarray(B.convert("L").filter(ImageFilter.GaussianBlur(1.2))).astype(float)
    diff = np.abs(ga - gb) / 255.0
    pix = 1 - diff.mean()
    ea, eb = edges(np.asarray(A.convert("L"))), edges(np.asarray(B.convert("L")))
    da, db = dilate(ea, tol), dilate(eb, tol)
    prec = (eb & da).sum() / max(1, eb.sum())
    rec = (ea & db).sum() / max(1, ea.sum())
    f1 = 2 * prec * rec / max(1e-9, prec + rec)
    score = 0.4 * pix + 0.6 * f1

    # per-cell scores
    cell = cell or max(40, int(round(max(W, H) / 14 / 10) * 10))
    cells = []
    for y in range(0, H, cell):
        for x in range(0, W, cell):
            sl = (slice(y, min(H, y + cell)), slice(x, min(W, x + cell)))
            ca, cb = ea[sl], eb[sl]
            if ca.sum() + cb.sum() < 30 and diff[sl].mean() < 0.03:
                continue
            p = (cb & da[sl]).sum() / max(1, cb.sum()); r = (ca & db[sl]).sum() / max(1, ca.sum())
            cf1 = 2 * p * r / max(1e-9, p + r)
            cpix = 1 - diff[sl].mean()
            cells.append(dict(box=[x, y, min(W, x + cell), min(H, y + cell)], edge_f1=round(float(cf1), 3),
                              pixel=round(float(cpix), 3), bad=round(float(1 - (0.4 * cpix + 0.6 * cf1)), 3),
                              missing_edges=int((ca & ~db[sl]).sum()), extra_edges=int((cb & ~da[sl]).sum())))
    worst = sorted(cells, key=lambda c: -c["bad"])[:8]

    # visuals
    f = _font(max(11, W / 90))
    side = Image.new("RGB", (W * 2 + 10, H), "white")
    side.paste(A, (0, 0)); side.paste(B, (W + 10, 0))
    d = ImageDraw.Draw(side, "RGBA")
    step = 50 if max(W, H) <= 1600 else 100
    for off in (0, W + 10):
        for x in range(0, W, step):
            d.line([(off + x, 0), (off + x, H)], fill=(255, 0, 0, 40))
            if (x // step) % 2 == 0:
                d.text((off + x + 2, 2), str(x), fill=(200, 0, 0, 200), font=f)
        for y in range(0, H, step):
            d.line([(off, y), (off + W, y)], fill=(0, 0, 255, 40))
            if (y // step) % 2 == 0:
                d.text((off + 2, y + 1), str(y), fill=(0, 0, 200, 200), font=f)
    d.text((W - 90, H - 24), "SOURCE", fill=(200, 0, 0), font=f)
    d.text((2 * W - 80, H - 24), "PREVIEW", fill=(0, 120, 200), font=f)
    side_p = os.path.join(out_dir, f"{tag}_side.png"); side.save(side_p)
    over_p = os.path.join(out_dir, f"{tag}_overlay.png"); Image.blend(A, B, 0.5).save(over_p)
    e = np.full((H, W, 3), 255, np.uint8)
    e[ea & ~db] = (230, 0, 0)          # in source only (missing in preview)
    e[eb & ~da] = (0, 170, 220)        # in preview only (extra / misplaced)
    e[ea & db] = (90, 90, 90)          # matched
    edges_p = os.path.join(out_dir, f"{tag}_edges.png"); Image.fromarray(e).save(edges_p)
    heat = A.convert("L").convert("RGB")
    hd = ImageDraw.Draw(heat, "RGBA")
    for c in cells:
        a = int(200 * min(1, c["bad"] * 1.6))
        hd.rectangle(c["box"], fill=(255, 0, 0, a // 2))
    for i, c in enumerate(worst):
        hd.rectangle(c["box"], outline=(255, 0, 0, 255), width=3)
        hd.text((c["box"][0] + 3, c["box"][1] + 2), f"#{i + 1} {c['box'][0]},{c['box'][1]}", fill=(120, 0, 0), font=f)
    heat_p = os.path.join(out_dir, f"{tag}_heat.png"); heat.save(heat_p)

    metrics = dict(tag=tag, source=src_path, preview=prev_path, pixel_similarity=round(float(pix), 4),
                   edge_precision=round(float(prec), 4), edge_recall=round(float(rec), 4),
                   edge_f1=round(float(f1), 4), score=round(float(score), 4), cell_size=cell, worst_cells=worst,
                   images=dict(side=side_p, overlay=over_p, edges=edges_p, heat=heat_p))
    json.dump(metrics, open(os.path.join(out_dir, f"{tag}_metrics.json"), "w", encoding="utf-8"), indent=1)
    if not quiet:
        print(f"[{tag}] score={score:.3f}  pixel={pix:.3f}  edge_f1={f1:.3f} (precision {prec:.3f}, recall {rec:.3f})")
        print("  worst cells (x0,y0,x1,y1): " + "; ".join(f"{c['box']} bad={c['bad']}" for c in worst[:5]))
        print("  images:", side_p, edges_p, heat_p)
    return metrics


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source"); ap.add_argument("preview", help="PNG preview or .drawio file")
    ap.add_argument("--out-dir", default="compare"); ap.add_argument("--tag", default="cmp")
    ap.add_argument("--cell", type=int, default=None); ap.add_argument("--tol", type=int, default=3)
    a = ap.parse_args()
    compare(a.source, a.preview, a.out_dir, a.tag, a.cell, a.tol)


if __name__ == "__main__":
    main()
'''

# ================================================================================================
FILES['scripts/contact_sheet.py'] = r'''#!/usr/bin/env python3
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
'''

# ================================================================================================
FILES['scripts/drawio_doc.py'] = r'''"""
drawio_doc — load, inspect and edit an EXISTING .drawio file (any origin: image-to-drawio,
text-to-drawio, hand-made). Complements drawio_kit (which builds new diagrams).

    from drawio_doc import Doc
    doc = Doc.load("fig.drawio")
    for c in doc.vertices(): print(c.id, c.plain, c.style.get("fillColor"))
    doc.find(text="Encoder")[0].set_style(fillColor="#19355d", fontColor="#ffffff")
    doc.move("box1", dx=4); doc.align(["a", "b", "c"], "top"); doc.distribute(["a", "b", "c"], "x")
    doc.save("fig#ENHANCED.drawio")

Geometry helpers work in ABSOLUTE page coordinates (children of groups are converted for you).
Styles are dicts; base tokens (e.g. "text", "ellipse", "group") are kept in Cell.tokens.
"""
from __future__ import annotations

import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):
    _sys.stdout.reconfigure(encoding="utf-8")
import base64
import copy
import html
import re
import urllib.parse
import xml.etree.ElementTree as ET
import zlib

__all__ = ["Doc", "Cell", "parse_style", "style_to_str", "plain_text"]


def parse_style(s):
    tokens, kv = [], {}
    for part in (s or "").split(";"):
        if not part:
            continue
        if "=" in part:
            k, v = part.split("=", 1)
            kv[k] = v
        else:
            tokens.append(part)
    return tokens, kv


def style_to_str(tokens, kv):
    parts = list(tokens) + [f"{k}={v}" for k, v in kv.items()]
    return ";".join(parts) + (";" if parts else "")


def plain_text(value):
    v = re.sub(r"<br\s*/?>", "\n", value or "")
    v = re.sub(r"</(div|p)>", "\n", v)
    return html.unescape(re.sub(r"<[^>]+>", "", v)).strip()


class Cell:
    def __init__(self, doc, el, wrapper=None):
        self.doc, self.el, self.wrapper = doc, el, wrapper
        self.tokens, self.style = parse_style(el.get("style"))

    # identity / kind
    @property
    def id(self):
        return (self.wrapper if self.wrapper is not None else self.el).get("id")

    @property
    def is_vertex(self):
        return self.el.get("vertex") == "1"

    @property
    def is_edge(self):
        return self.el.get("edge") == "1"

    @property
    def is_group(self):
        return "group" in self.tokens

    @property
    def is_text(self):
        return "text" in self.tokens

    @property
    def is_image(self):
        return self.style.get("shape") == "image"

    @property
    def is_math(self):
        return bool(re.fullmatch(r"\s*\$\$.+\$\$\s*", self.plain, re.S))

    @property
    def parent(self):
        return self.el.get("parent")

    @property
    def value(self):
        w = self.wrapper
        return (w.get("label") if w is not None else self.el.get("value")) or ""

    @value.setter
    def value(self, v):
        (self.wrapper if self.wrapper is not None else self.el).set("label" if self.wrapper is not None else "value", v)

    @property
    def plain(self):
        return plain_text(self.value)

    # style
    def set_style(self, **kv):
        for k, v in kv.items():
            if v is None:
                self.style.pop(k, None)
            else:
                self.style[k] = str(v)
        self._flush()
        return self

    def get(self, k, default=None):
        return self.style.get(k, default)

    def _flush(self):
        self.el.set("style", style_to_str(self.tokens, self.style))

    # geometry
    @property
    def geo_el(self):
        return self.el.find("mxGeometry")

    def rel_geo(self):
        g = self.geo_el
        if g is None:
            return None
        return [float(g.get(k, 0) or 0) for k in ("x", "y", "width", "height")]

    def abs_geo(self):
        g = self.rel_geo()
        if g is None:
            return None
        p = self.doc.get(self.parent) if self.parent not in (None, "0", "1") else None
        if p is not None and p.is_vertex:
            pg = p.abs_geo()
            if pg:
                g[0] += pg[0]; g[1] += pg[1]
        return g

    def set_abs_geo(self, x=None, y=None, w=None, h=None):
        g = self.geo_el
        cur = self.abs_geo()
        rel = self.rel_geo()
        ox, oy = cur[0] - rel[0], cur[1] - rel[1]
        if x is not None: g.set("x", _fmt(x - ox))
        if y is not None: g.set("y", _fmt(y - oy))
        if w is not None: g.set("width", _fmt(w))
        if h is not None: g.set("height", _fmt(h))
        return self

    def __repr__(self):
        kind = "edge" if self.is_edge else "group" if self.is_group else "text" if self.is_text else "vertex"
        return f"<{kind} {self.id} {self.plain[:30]!r}>"


def _fmt(v):
    v = round(float(v), 2)
    return str(int(v)) if v.is_integer() else str(v)


class Doc:
    def __init__(self, tree, root_el, model, diagram, compressed):
        self.tree, self.root_el, self.model, self.diagram, self.compressed = tree, root_el, model, diagram, compressed
        self._index()

    # ---------- io
    @classmethod
    def load(cls, path):
        tree = ET.parse(path)
        top = tree.getroot()
        if top.tag == "mxGraphModel":
            return cls(tree, top, top, None, False)
        diag = top.find("diagram")
        model = diag.find("mxGraphModel")
        compressed = False
        if model is None:
            data = base64.b64decode(diag.text.strip())
            model = ET.fromstring(urllib.parse.unquote(zlib.decompress(data, -15).decode()))
            diag.text = None
            diag.append(model)
            compressed = True
        return cls(tree, top, model, diag, compressed)

    def save(self, path):
        self._index()
        self.tree.write(path, encoding="utf-8", xml_declaration=False)
        return path

    def _index(self):
        self.root = self.model.find("root")
        self.cells, self._by = [], {}
        for o in list(self.root):
            if o.tag == "mxCell":
                c = Cell(self, o)
            else:
                inner = o.find("mxCell")
                if inner is None:
                    continue
                c = Cell(self, inner, wrapper=o)
            self.cells.append(c)
            self._by[c.id] = c

    # ---------- query
    def get(self, cid):
        return self._by.get(cid)

    def vertices(self, include_groups=False):
        return [c for c in self.cells if c.is_vertex and (include_groups or not c.is_group)]

    def edges(self):
        return [c for c in self.cells if c.is_edge]

    def find(self, text=None, style=None, kind=None):
        """text: regex on plain label; style: dict of key->value (or regex string) that must match."""
        out = []
        for c in self.cells:
            if kind == "vertex" and not c.is_vertex: continue
            if kind == "edge" and not c.is_edge: continue
            if kind == "text" and not c.is_text: continue
            if text and not re.search(text, c.plain, re.I): continue
            if style and not all(re.fullmatch(str(v), c.style.get(k, "")) for k, v in style.items()): continue
            out.append(c)
        return out

    @property
    def page(self):
        return float(self.model.get("pageWidth", 850)), float(self.model.get("pageHeight", 1100))

    def set_page(self, w, h):
        self.model.set("pageWidth", _fmt(w)); self.model.set("pageHeight", _fmt(h))
        self.model.set("dx", _fmt(w)); self.model.set("dy", _fmt(h))

    @property
    def math(self):
        return self.model.get("math") == "1"

    @math.setter
    def math(self, on):
        self.model.set("math", "1" if on else "0")

    def content_bbox(self):
        boxes = [c.abs_geo() for c in self.vertices() if c.abs_geo()]
        for e in self.edges():
            for p in e.el.iter("mxPoint"):
                if p.get("as") in ("sourcePoint", "targetPoint", None):
                    x, y = float(p.get("x", 0)), float(p.get("y", 0))
                    boxes.append([x, y, 0, 0])
        if not boxes:
            return [0, 0, 0, 0]
        x0 = min(b[0] for b in boxes); y0 = min(b[1] for b in boxes)
        x1 = max(b[0] + b[2] for b in boxes); y1 = max(b[1] + b[3] for b in boxes)
        return [x0, y0, x1 - x0, y1 - y0]

    # ---------- edit
    def move(self, cid, dx=0, dy=0):
        c = self.get(cid)
        g = c.abs_geo()
        c.set_abs_geo(x=g[0] + dx, y=g[1] + dy)
        return c

    def translate_all(self, dx, dy):
        """Shift every top-level vertex and every free edge point / waypoint."""
        for c in self.cells:
            if c.is_vertex and c.parent in ("1", None):
                g = c.geo_el
                g.set("x", _fmt(float(g.get("x", 0)) + dx)); g.set("y", _fmt(float(g.get("y", 0)) + dy))
            elif c.is_edge and c.parent in ("1", None):
                for p in c.el.iter("mxPoint"):
                    p.set("x", _fmt(float(p.get("x", 0)) + dx)); p.set("y", _fmt(float(p.get("y", 0)) + dy))

    def align(self, ids, edge="top"):
        """Align vertices on left|right|top|bottom|center-x|center-y to their mean."""
        cs = [self.get(i) for i in ids]
        gs = [c.abs_geo() for c in cs]
        f = {"left": lambda g: g[0], "right": lambda g: g[0] + g[2], "center-x": lambda g: g[0] + g[2] / 2,
             "top": lambda g: g[1], "bottom": lambda g: g[1] + g[3], "center-y": lambda g: g[1] + g[3] / 2}[edge]
        target = sum(f(g) for g in gs) / len(gs)
        for c, g in zip(cs, gs):
            d = target - f(g)
            if edge in ("left", "right", "center-x"):
                c.set_abs_geo(x=g[0] + d)
            else:
                c.set_abs_geo(y=g[1] + d)

    def distribute(self, ids, axis="x"):
        """Equal gaps between vertices (sorted by position) keeping the first and last fixed."""
        cs = sorted((self.get(i) for i in ids), key=lambda c: c.abs_geo()[0 if axis == "x" else 1])
        gs = [c.abs_geo() for c in cs]
        k = 0 if axis == "x" else 1
        span = gs[-1][k] + gs[-1][k + 2] - gs[0][k]
        total = sum(g[k + 2] for g in gs)
        gap = (span - total) / (len(gs) - 1) if len(gs) > 1 else 0
        pos = gs[0][k]
        for c, g in zip(cs, gs):
            c.set_abs_geo(**({"x": pos} if axis == "x" else {"y": pos}))
            pos += g[k + 2] + gap

    def equalize(self, ids, width=True, height=True, anchor="center"):
        cs = [self.get(i) for i in ids]
        gs = [c.abs_geo() for c in cs]
        W = max(g[2] for g in gs); H = max(g[3] for g in gs)
        for c, g in zip(cs, gs):
            nw, nh = (W if width else g[2]), (H if height else g[3])
            nx = g[0] - (nw - g[2]) / 2 if anchor == "center" else g[0]
            ny = g[1] - (nh - g[3]) / 2 if anchor == "center" else g[1]
            c.set_abs_geo(nx, ny, nw, nh)

    def remove(self, cid):
        c = self.get(cid)
        if c is None:
            return
        kids = [k.id for k in self.cells if k.parent == cid]
        for k in kids:
            self.remove(k)
        self.root.remove(c.wrapper if c.wrapper is not None else c.el)
        for e in self.edges():  # detach edges pointing to it
            for side in ("source", "target"):
                if e.el.get(side) == cid:
                    del e.el.attrib[side]
        self._index()

    def add_vertex(self, cid, value, style, x, y, w, h, parent="1"):
        el = ET.SubElement(self.root, "mxCell", id=cid, value=value, style=style, vertex="1", parent=parent)
        ET.SubElement(el, "mxGeometry", x=_fmt(x), y=_fmt(y), width=_fmt(w), height=_fmt(h), **{"as": "geometry"})
        self._index()
        return self.get(cid)

    def add_edge(self, cid, style, src=None, tgt=None, points=(), source_point=None, target_point=None, value=""):
        attrs = dict(id=cid, value=value, style=style, edge="1", parent="1")
        if src: attrs["source"] = src
        if tgt: attrs["target"] = tgt
        el = ET.SubElement(self.root, "mxCell", **attrs)
        g = ET.SubElement(el, "mxGeometry", relative="1", **{"as": "geometry"})
        if source_point:
            ET.SubElement(g, "mxPoint", x=_fmt(source_point[0]), y=_fmt(source_point[1]), **{"as": "sourcePoint"})
        if target_point:
            ET.SubElement(g, "mxPoint", x=_fmt(target_point[0]), y=_fmt(target_point[1]), **{"as": "targetPoint"})
        if points:
            arr = ET.SubElement(g, "Array", **{"as": "points"})
            for px, py in points:
                ET.SubElement(arr, "mxPoint", x=_fmt(px), y=_fmt(py))
        self._index()
        return self.get(cid)

    def new_id(self, base="enh"):
        i = 1
        while f"{base}_{i}" in self._by:
            i += 1
        return f"{base}_{i}"

    def clone(self):
        return Doc(copy.deepcopy(self.tree), None, None, None, self.compressed)._reattach()

    def _reattach(self):
        top = self.tree.getroot()
        self.root_el = top
        if top.tag == "mxGraphModel":
            self.model, self.diagram = top, None
        else:
            self.diagram = top.find("diagram"); self.model = self.diagram.find("mxGraphModel")
        self._index()
        return self
'''

# ================================================================================================
FILES['scripts/drawio_kit.py'] = r'''#!/usr/bin/env python3
r"""
drawio_kit — build *editable* draw.io (.drawio) diagrams that replicate a source image.

Design rules baked into this library
  * Coordinates are given in SOURCE-IMAGE pixels (measure them on the inspection grid).
    `scale` multiplies geometry, font sizes and page size at save time.
  * Colors, fonts, font sizes, stroke widths and opacities are referenced by THEME ROLE
    ("primary", "heading", "thick", "tint" ...). Raw hex/numbers still work but are reported
    as off-theme so lint can flag them.
  * Everything that draw.io can represent natively is emitted natively (boxes, text, edges,
    ellipses, stars, groups). Free-form geometry (polygons, blobs, meshes) becomes an embedded
    SVG image; photos are cropped from the source and embedded as JPEG/PNG.

Minimal example
    import sys; sys.path.insert(0, "<skill>/scripts")
    from drawio_kit import Diagram
    d = Diagram.from_source("images/fig.png", theme="theme.yaml")
    d.rect(40, 40, 200, 60, "**Encoder**", fill="primary", color="background", size="heading", rounded=True)
    d.text("Bidirectional context.", 140, 130, size="body", bold=True)
    d.edge([(140, 100), (140, 120)], arrow="end")
    d.save("images/fig.drawio")

Text markup (used by every `label`/`text` argument unless raw=True):
    **bold**   *italic*   __underline__   {role|colored text}   {#ff0000|hex color}   \n = line break
    \* = literal asterisk
"""
from __future__ import annotations

import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):
    _sys.stdout.reconfigure(encoding="utf-8")
import base64
import contextlib
import html
import io
import json
import math
import os
import random
import re
import sys
import urllib.parse
from html.parser import HTMLParser
from xml.sax.saxutils import quoteattr

__all__ = ["Theme", "Diagram", "html_lines", "measure_line", "find_font_file", "catmull_rom", "render_math", "measure_math"]

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(HERE)
DEFAULT_THEME_PATH = os.path.join(SKILL_DIR, "assets", "theme.yaml")

# --------------------------------------------------------------------------------------
# Theme
# --------------------------------------------------------------------------------------
_BUILTIN_THEME = {
    "colors": {"primary": "#19355d", "secondary": "#4276b0", "neutral": "#a4a4a4",
               "text": "#000000", "background": "#ffffff"},
    "fonts": {"sans": {"family": "Helvetica"}, "serif": {"family": "Times New Roman"},
              "mono": {"family": "Courier New"}},
    "default_font": "sans",
    "sizes": {"title": 28, "heading": 20, "subheading": 16, "body": 14, "label": 12,
              "small": 10, "caption": 18},
    "line_height": 1.2,
    "strokes": {"hairline": 0.75, "thin": 1, "normal": 1.5, "thick": 2.5, "heavy": 4},
    "opacity": {"tint": 25, "soft": 45, "faded": 35},
    "shape": {"corner_radius": 8, "shadow": False},
    "spacing": {"padding": 10, "gap": 12},
}


def _deep_merge(base, over):
    out = dict(base)
    for k, v in (over or {}).items():
        out[k] = _deep_merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def _norm_hex(c):
    c = c.strip().lower()
    if re.fullmatch(r"#[0-9a-f]{3}", c):
        c = "#" + "".join(ch * 2 for ch in c[1:])
    return c


class Theme:
    """Role-based theme loaded from YAML / TOML / JSON (merged over built-in defaults)."""

    def __init__(self, data=None, path=None):
        self.data = _deep_merge(_BUILTIN_THEME, data or {})
        self.path = path
        self.colors = {k: _norm_hex(v) for k, v in self.data["colors"].items()}
        self.fonts = self.data["fonts"]
        self.sizes = self.data["sizes"]
        self.strokes = self.data["strokes"]
        self.opacities = self.data["opacity"]
        self.line_height = float(self.data.get("line_height", 1.2))
        self.off_theme = set()   # raw values used that are not part of the theme

    # ---- loading -------------------------------------------------------------------
    @classmethod
    def load(cls, path=None, overrides=None):
        if isinstance(path, Theme):
            return path
        if isinstance(path, dict):
            return cls(_deep_merge(path, overrides or {}))
        path = path or (DEFAULT_THEME_PATH if os.path.exists(DEFAULT_THEME_PATH) else None)
        data = {}
        if path:
            ext = os.path.splitext(path)[1].lower()
            with open(path, "rb") as fh:
                raw = fh.read()
            if ext in (".yaml", ".yml"):
                try:
                    import yaml
                except ImportError as e:  # pragma: no cover
                    raise SystemExit("PyYAML not installed: pip install pyyaml, or use a .toml/.json theme") from e
                data = yaml.safe_load(raw) or {}
            elif ext == ".toml":
                try:
                    import tomllib
                except ImportError:  # Python < 3.11
                    import tomli as tomllib  # type: ignore
                data = tomllib.loads(raw.decode())
            elif ext == ".json":
                data = json.loads(raw)
            else:
                raise ValueError(f"Unsupported theme format: {path}")
        return cls(_deep_merge(data, overrides or {}), path)

    def to_dict(self):
        return self.data

    # ---- resolvers -----------------------------------------------------------------
    def color(self, c):
        if c is None or c == "none":
            return "none"
        if c in self.colors:
            return self.colors[c]
        if isinstance(c, str) and c.startswith("#"):
            c = _norm_hex(c)
            if c not in self.colors.values():
                self.off_theme.add(f"color {c}")
            return c
        raise KeyError(f"Unknown color role '{c}'. Roles: {sorted(self.colors)}")

    def size(self, s):
        if isinstance(s, str):
            if s not in self.sizes:
                raise KeyError(f"Unknown size role '{s}'. Roles: {sorted(self.sizes)}")
            return float(self.sizes[s])
        if float(s) not in [float(v) for v in self.sizes.values()]:
            self.off_theme.add(f"font size {s}")
        return float(s)

    def stroke(self, s):
        if isinstance(s, str):
            return float(self.strokes[s])
        return float(s)

    def opacity(self, o):
        if o is None:
            return None
        if isinstance(o, str):
            return int(self.opacities[o])
        return int(o)

    def font_key(self, f=None):
        f = f or self.data.get("default_font", "sans")
        if f not in self.fonts:
            self.off_theme.add(f"font {f}")
            return None
        return f

    def font_family(self, f=None):
        k = self.font_key(f)
        return self.fonts[k]["family"] if k else f

    def font_source(self, f=None):
        k = self.font_key(f)
        if k and self.fonts[k].get("google"):
            fam = self.fonts[k]["family"].replace(" ", "+")
            return urllib.parse.quote(f"https://fonts.googleapis.com/css?family={fam}", safe="")
        return None


# --------------------------------------------------------------------------------------
# Fonts + text measurement (PIL), shared with render_preview.py and lint_drawio.py
# --------------------------------------------------------------------------------------
_FONT_DIRS = ["/usr/share/fonts", "/usr/local/share/fonts", os.path.expanduser("~/.fonts"),
              os.path.expanduser("~/.local/share/fonts"), "/Library/Fonts", "/System/Library/Fonts",
              os.path.expanduser("~/Library/Fonts"), "C:/Windows/Fonts"]
_FONT_INDEX = None
_FONT_ALIASES = {  # family keyword -> preferred file stems (metric-compatible first)
    "sans": ["LiberationSans", "Arial", "Helvetica", "arial", "DejaVuSans"],
    "serif": ["LiberationSerif", "TimesNewRoman", "Times New Roman", "times", "DejaVuSerif"],
    "mono": ["LiberationMono", "CourierNew", "cour", "DejaVuSansMono"],
}


def _font_index():
    global _FONT_INDEX
    if _FONT_INDEX is None:
        _FONT_INDEX = {}
        for d in _FONT_DIRS:
            if os.path.isdir(d):
                for root, _, files in os.walk(d):
                    for f in files:
                        if f.lower().endswith((".ttf", ".otf", ".ttc")):
                            _FONT_INDEX.setdefault(os.path.splitext(f)[0].lower(), os.path.join(root, f))
    return _FONT_INDEX


def _family_kind(family):
    f = (family or "").lower()
    if any(k in f for k in ("times", "serif", "georgia", "garamond", "cambria", "palatino")) and "sans" not in f:
        return "serif"
    if any(k in f for k in ("courier", "mono", "consol", "menlo")):
        return "mono"
    return "sans"


def find_font_file(family="Helvetica", bold=False, italic=False):
    """Best local TTF for a family (used for measuring/previewing; draw.io uses the real family)."""
    idx = _font_index()
    suffixes = (["-bolditalic", "bi", "-boldoblique", "z"] if bold and italic else
                ["-bold", "bd", "b"] if bold else ["-italic", "-oblique", "i"] if italic else
                ["-regular", "", "-book"])
    stems = [family.replace(" ", ""), family] + _FONT_ALIASES[_family_kind(family)]
    for stem in stems:
        for suf in suffixes:
            p = idx.get((stem + suf).lower())
            if p:
                return p
    for stem in _FONT_ALIASES[_family_kind(family)]:
        p = idx.get(stem.lower())
        if p:
            return p
    return next(iter(idx.values()), None)


_PIL_FONTS = {}


def _pil_font(family, size, bold=False, italic=False):
    key = (family, round(size * 4) / 4, bold, italic)
    if key not in _PIL_FONTS:
        try:
            from PIL import ImageFont
            path = find_font_file(family, bold, italic)
            _PIL_FONTS[key] = ImageFont.truetype(path, max(1, int(round(size)))) if path else None
        except Exception:
            _PIL_FONTS[key] = None
    return _PIL_FONTS[key]


INLINE_MATH = re.compile(r"\\\((.+?)\\\)")


def measure_line(segs, family="Helvetica", size=14.0):
    """Width in px of one line given segments [{'text','bold','italic','size'}].
    Inline LaTeX written as \\( ... \\) is measured as rendered math."""
    w = 0.0
    expanded = []
    for s in segs:
        parts = INLINE_MATH.split(s["text"])
        for i, p in enumerate(parts):
            if not p:
                continue
            if i % 2:
                w += measure_math(p, s.get("size") or size)[0]
            else:
                expanded.append(dict(s, text=p))
    for s in expanded:
        sz = s.get("size") or size
        f = _pil_font(family, sz, s.get("bold"), s.get("italic"))
        if f is None:
            w += len(s["text"]) * sz * (0.6 if s.get("bold") else 0.55)
        else:
            w += f.getlength(s["text"]) * (sz / max(1, int(round(sz))))
    return w


class _SegParser(HTMLParser):
    """Parse draw.io HTML labels into lines of styled segments."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.lines = [[]]
        self.stack = [dict(bold=False, italic=False, underline=False, color=None, size=None)]

    def _push(self, **kw):
        st = dict(self.stack[-1]); st.update({k: v for k, v in kw.items() if v is not None})
        self.stack.append(st)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "br":
            self.lines.append([]); return
        if tag in ("div", "p") and self.lines[-1]:
            self.lines.append([])
        kw = {}
        if tag in ("b", "strong"): kw["bold"] = True
        if tag in ("i", "em"): kw["italic"] = True
        if tag == "u": kw["underline"] = True
        if tag == "font" and a.get("color"): kw["color"] = a["color"]
        css = a.get("style") or ""
        m = re.search(r"color:\s*(#[0-9a-fA-F]{3,6})", css)
        if m: kw["color"] = m.group(1)
        if re.search(r"font-weight:\s*(bold|[6-9]00)", css): kw["bold"] = True
        if "font-style: italic" in css or "font-style:italic" in css: kw["italic"] = True
        m = re.search(r"font-size:\s*([\d.]+)px", css)
        if m: kw["size"] = float(m.group(1))
        self._push(**kw)

    def handle_endtag(self, tag):
        if tag in ("br",):
            return
        if len(self.stack) > 1:
            self.stack.pop()
        if tag in ("div", "p"):
            self.lines.append([])

    def handle_startendtag(self, tag, attrs):
        if tag == "br":
            self.lines.append([])

    def handle_data(self, data):
        if data:
            st = self.stack[-1]
            self.lines[-1].append(dict(text=data, **st))


def html_lines(value, raw_text=False):
    """draw.io label value -> list of lines, each a list of segment dicts."""
    if raw_text or value is None:
        return [[dict(text=l, bold=False, italic=False, underline=False, color=None, size=None)]
                for l in (value or "").split("\n")]
    p = _SegParser()
    p.feed(value)
    lines = p.lines
    while len(lines) > 1 and not lines[-1]:
        lines.pop()
    return lines


# --------------------------------------------------------------------------------------
# Markup -> draw.io HTML
# --------------------------------------------------------------------------------------
def markup_to_html(s, theme):
    s = s.replace("\\*", "\x00")
    s = html.escape(s, quote=False)

    def col(m):
        return f'<font color="{theme.color(m.group(1))}">{m.group(2)}</font>'
    s = re.sub(r"\{(#?[\w]+)\|(.+?)\}", col, s, flags=re.S)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s, flags=re.S)
    s = re.sub(r"(?<![\w*])\*(?=\S)(.+?)(?<=\S)\*(?![\w*])", r"<i>\1</i>", s, flags=re.S)
    s = re.sub(r"__(.+?)__", r"<u>\1</u>", s, flags=re.S)
    return s.replace("\x00", "*").replace("\n", "<br>")


# --------------------------------------------------------------------------------------
# Geometry helpers
# --------------------------------------------------------------------------------------
def catmull_rom(points, samples_per_seg=12, closed=False):
    """Smooth polyline through points (centripetal-ish uniform Catmull-Rom)."""
    pts = [tuple(map(float, p)) for p in points]
    if len(pts) < 3:
        return pts
    if closed:
        pts = pts[-1:] + pts + pts[:2]
    else:
        pts = [pts[0]] + pts + [pts[-1]]
    out = []
    for i in range(1, len(pts) - 2):
        p0, p1, p2, p3 = pts[i - 1], pts[i], pts[i + 1], pts[i + 2]
        for k in range(samples_per_seg):
            t = k / samples_per_seg
            t2, t3 = t * t, t * t * t
            out.append(tuple(0.5 * ((2 * p1[j]) + (-p0[j] + p2[j]) * t +
                                    (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * t2 +
                                    (-p0[j] + 3 * p1[j] - 3 * p2[j] + p3[j]) * t3) for j in (0, 1)))
    out.append(pts[-2])
    return out


def _resample(points, n):
    """Resample a polyline to n points evenly by arc length."""
    pts = [tuple(map(float, p)) for p in points]
    d = [0.0]
    for a, b in zip(pts, pts[1:]):
        d.append(d[-1] + math.dist(a, b))
    L = d[-1] or 1.0
    out, j = [], 0
    for i in range(n):
        t = L * i / (n - 1)
        while j < len(d) - 2 and d[j + 1] < t:
            j += 1
        seg = (d[j + 1] - d[j]) or 1.0
        f = (t - d[j]) / seg
        out.append((pts[j][0] + f * (pts[j + 1][0] - pts[j][0]), pts[j][1] + f * (pts[j + 1][1] - pts[j][1])))
    return out


def point_in_polygon(px, py, poly):
    inside = False
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        if (y1 > py) != (y2 > py) and px < (x2 - x1) * (py - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


def latex_for_preview(latex):
    """MathJax-only constructs -> matplotlib mathtext equivalents (used for measuring/previewing)."""
    t = latex
    t = re.sub(r"\\(?:textcolor|color)\{[^}]*\}\{((?:[^{}]|\{[^{}]*\})*)\}", r"\1", t)
    t = re.sub(r"\\color\{[^}]*\}", "", t)
    t = t.replace(r"\text{", r"\mathrm{").replace(r"\operatorname{", r"\mathrm{")
    # MathJax accepts \ge \le \ne; mathtext only knows \geq \leq \neq
    t = re.sub(r"\\(ge|le|ne)(?![a-zA-Z])", lambda m: "\\" + m.group(1) + "q", t)
    t = t.replace(r"\lVert", r"\Vert").replace(r"\rVert", r"\Vert").replace(r"\displaystyle", "")
    # $$...$$ is display style in MathJax: show fractions full size like MathJax does
    t = re.sub(r"\\(?<![dt])frac", r"\\dfrac", t.replace(r"\tfrac", r"\frac").replace(r"\dfrac", r"\frac"))
    return t


def render_math(latex, size_px, color="#000000"):
    """LaTeX -> transparent RGBA PIL image via matplotlib mathtext (Computer Modern), or None."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        matplotlib.rcParams["mathtext.fontset"] = "cm"
        from matplotlib.figure import Figure
        from PIL import Image
        fig = Figure(figsize=(0.01, 0.01))
        fig.text(0, 0, "$" + latex_for_preview(latex) + "$", fontsize=size_px, color=color)
        buf = io.BytesIO()
        fig.savefig(buf, dpi=72, transparent=True, bbox_inches="tight", pad_inches=0.02, format="png")
        buf.seek(0)
        return Image.open(buf).convert("RGBA")
    except Exception:
        return None


def measure_math(latex, size_px):
    im = render_math(latex, size_px)
    if im is None:
        return len(latex) * size_px * 0.45, size_px * 1.4
    return float(im.width), float(im.height)


SHAPES = {  # friendly name -> draw.io base style
    "rect": "", "ellipse": "ellipse", "circle": "ellipse;aspect=fixed",
    "star": "shape=mxgraph.basic.star", "triangle": "triangle;direction=north",
    "triangle_down": "triangle;direction=south", "triangle_right": "triangle",
    "rhombus": "rhombus", "diamond": "rhombus", "hexagon": "shape=hexagon;perimeter=hexagonPerimeter2;size=0.25",
    "parallelogram": "shape=parallelogram;perimeter=parallelogramPerimeter;size=0.2",
    "trapezoid": "shape=trapezoid;perimeter=trapezoidPerimeter;size=0.2",
    "cylinder": "shape=cylinder3;boundedLbl=1;backgroundOutline=1;size=10",
    "document": "shape=document;boundedLbl=1;size=0.25", "cloud": "ellipse;shape=cloud",
    "process": "shape=process;backgroundOutline=1;size=0.1", "note": "shape=note;size=14",
    "card": "shape=card;size=14", "actor": "shape=umlActor;verticalLabelPosition=bottom;verticalAlign=top",
    "arrow_right": "shape=singleArrow;arrowWidth=0.5;arrowSize=0.3",
    "double_arrow": "shape=doubleArrow;arrowWidth=0.5;arrowSize=0.3",
    "cross": "shape=cross;size=0.25", "plus": "shape=cross;size=0.25",
    "donut": "ellipse;shape=doubleEllipse", "step": "shape=step;perimeter=stepPerimeter;size=0.2",
    "callout_box": "shape=callout;perimeter=calloutPerimeter;position2=0.5;size=12;position=0.4;base=16",
}


# --------------------------------------------------------------------------------------
# Diagram
# --------------------------------------------------------------------------------------
class Diagram:
    """Collects elements in source-pixel coordinates and serializes them as .drawio XML."""

    def __init__(self, width, height, theme=None, scale=1.0, source=None, background="background",
                 name="Page-1", grid=True, coord_scale=(1.0, 1.0), math=False):
        self.theme = Theme.load(theme)
        self.width, self.height, self.S = float(width), float(height), float(scale)
        # coord_scale: multiply every measured x/y (not font sizes) — use when coordinates were read
        # off a resized view of the source, e.g. coord_scale=(src_w / view_w, src_h / view_h)
        self.cs = tuple(map(float, coord_scale))
        self.math_enabled = math   # draw.io renders LaTeX labels ($$...$$); equation() turns it on
        self.source = source
        self._src_img = None
        self.background = background
        self.name = name
        self.grid = grid
        self.els = []
        self._ids = set()
        self._groups = []
        self._counter = 0

    @classmethod
    def from_source(cls, image_path, theme=None, scale=1.0, **kw):
        from PIL import Image
        with Image.open(image_path) as im:
            w, h = im.size
        return cls(w, h, theme=theme, scale=scale, source=image_path, **kw)

    # ---- ids / groups ---------------------------------------------------------------
    def _new_id(self, want=None):
        base = re.sub(r"[^\w\-]", "_", want) if want else None
        if base and base not in self._ids:
            self._ids.add(base); return base
        while True:
            self._counter += 1
            cand = f"{base or 'el'}_{self._counter}"
            if cand not in self._ids:
                self._ids.add(cand); return cand

    def _parent(self):
        return self._groups[-1] if self._groups else None

    @contextlib.contextmanager
    def group(self, name=None):
        """Everything created inside is grouped (moves together in draw.io). Edges stay top-level."""
        gid = self._new_id(name or "group")
        self.els.append(dict(kind="group", id=gid, parent=self._parent()))
        self._groups.append(gid)
        try:
            yield gid
        finally:
            self._groups.pop()

    def get(self, id):
        return next(e for e in self.els if e["id"] == id)

    def bbox(self, id):
        e = self.get(id)
        return e["geo"]

    # ---- style helpers --------------------------------------------------------------
    def _font_style(self, font=None, size="body", color="text", bold=False, italic=False,
                    underline=False, align="center", valign="middle", wrap=True, spacing=None):
        t = self.theme
        st = {"html": "1", "fontFamily": t.font_family(font), "fontSize": t.size(size),
              "fontColor": t.color(color), "align": align, "verticalAlign": valign,
              "whiteSpace": "wrap" if wrap else "nowrap"}
        fs = (1 if bold else 0) | (2 if italic else 0) | (4 if underline else 0)
        if fs:
            st["fontStyle"] = fs
        src = t.font_source(font)
        if src:
            st["fontSource"] = src
        if spacing is not None:
            st["spacing"] = spacing
        return st

    def _shape_style(self, fill="background", stroke="text", sw="normal", rounded=False, dashed=False,
                     dash=None, opacity=None, fill_opacity=None, stroke_opacity=None, shadow=None,
                     gradient=None, gradient_dir="south"):
        t = self.theme
        st = {"fillColor": t.color(fill), "strokeColor": t.color(stroke), "strokeWidth": t.stroke(sw)}
        if gradient:
            st.update(gradientColor=t.color(gradient), gradientDirection=gradient_dir)
        if rounded:
            r = t.data["shape"]["corner_radius"] if rounded is True else rounded
            st.update(rounded=1, absoluteArcSize=1, arcSize=round(2 * r, 1))
        else:
            st["rounded"] = 0
        if dashed:
            st.update(dashed=1, dashPattern=dash or "6 4")
        for k, v in (("opacity", opacity), ("fillOpacity", fill_opacity), ("strokeOpacity", stroke_opacity)):
            if v is not None:
                st[k] = t.opacity(v)
        if shadow if shadow is not None else t.data["shape"].get("shadow"):
            st["shadow"] = 1
        return st

    def _label(self, s, raw):
        if not s:
            return ""
        return s if raw else markup_to_html(s, self.theme)

    def _add_vertex(self, id, x, y, w, h, tokens, style, value=""):
        el = dict(kind="vertex", id=self._new_id(id), parent=self._parent(),
                  geo=[float(x), float(y), float(w), float(h)], tokens=tokens, style=style, value=value)
        self.els.append(el)
        return el["id"]

    # ---- primitives -----------------------------------------------------------------
    def rect(self, x, y, w, h, label="", *, fill="background", stroke="text", sw="normal", rounded=False,
             dashed=False, dash=None, opacity=None, fill_opacity=None, stroke_opacity=None, shadow=None,
             id=None, raw=False, extra=None, font=None, size="body", color="text", bold=False, italic=False,
             underline=False, align="center", valign="middle", wrap=True, spacing=None, shape="rect",
             gradient=None, gradient_dir="south"):
        """Box (or any SHAPES entry via shape=) with an optional centered/aligned label.
        rounded: True (theme corner_radius) or a radius in px. gradient: second color role (top->bottom)."""
        st = self._shape_style(fill, stroke, sw, rounded, dashed, dash, opacity, fill_opacity, stroke_opacity, shadow,
                               gradient, gradient_dir)
        st.update(self._font_style(font, size, color, bold, italic, underline, align, valign, wrap, spacing))
        st.update(extra or {})
        base = SHAPES.get(shape, shape)
        return self._add_vertex(id, x, y, w, h, base, st, self._label(label, raw))

    def shape(self, kind, x, y, w, h, label="", **kw):
        """Any named shape: star, triangle, rhombus, hexagon, cylinder, document, cloud, ... (see SHAPES)
        or a raw draw.io base style such as 'shape=mxgraph.aws4.lambda'."""
        return self.rect(x, y, w, h, label, shape=kind, **kw)

    def pictogram(self, name, cx, cy, size=48, *, color="primary", sw=None, fill="none", fill_opacity=None,
                  opacity=None, id=None):
        """Line pictogram from the shared set (see pictograms.py: 290+ names, search by word), centred on (cx, cy).
        A native draw.io stencil: colour, line width and size stay editable. sw: px or a role (default size/14)."""
        import pictograms
        st = self._shape_style(fill, color, "normal", False, False, None, opacity, fill_opacity)
        st["strokeWidth"] = self.theme.stroke(sw) if isinstance(sw, str) else round(sw or size / 14, 2)
        st.update(html="1", aspect="fixed")
        st.pop("rounded", None)
        return self._add_vertex(id or f"picto_{name}", cx - size / 2, cy - size / 2, size, size,
                                "shape=" + pictograms.stencil(name), st)

    def ellipse(self, x, y, w, h, label="", **kw):
        return self.rect(x, y, w, h, label, shape="ellipse", **kw)

    def circle(self, cx, cy, r, label="", **kw):
        return self.rect(cx - r, cy - r, 2 * r, 2 * r, label, shape="circle", **kw)

    def dot(self, cx, cy, r=4, fill="neutral", stroke="none", **kw):
        """Small marker (scatter point)."""
        kw.setdefault("sw", "thin")
        return self.circle(cx, cy, r, fill=fill, stroke=stroke, **kw)

    def star(self, cx, cy, size, fill="secondary", stroke="primary", **kw):
        return self.shape("star", cx - size / 2, cy - size / 2, size, size, fill=fill, stroke=stroke, **kw)

    def text(self, s, x, y, *, w=None, h=None, anchor="center", size="body", font=None, color="text",
             bold=False, italic=False, underline=False, align=None, valign="middle", wrap=False, rotation=0,
             opacity=None, id=None, raw=False, pad=4, extra=None):
        """Free text. (x, y) is the anchor point: center|n|s|e|w|ne|nw|se|sw. Auto-sizes if w/h omitted.
        bold/italic apply to the whole label; use **..** / *..* for partial styling."""
        value = self._label(s, raw)
        fam, sz = self.theme.font_family(font), self.theme.size(size)
        lines = html_lines(value)
        if bold:
            for l in lines:
                for sg in l: sg["bold"] = True
        if w is None:
            w = max((measure_line(l, fam, sz) for l in lines), default=0) + pad
        if h is None:
            h = len(lines) * sz * self.theme.line_height + 2
        ax = {"w": 0, "nw": 0, "sw": 0, "e": 1, "ne": 1, "se": 1}.get(anchor, 0.5)
        ay = {"n": 0, "nw": 0, "ne": 0, "s": 1, "sw": 1, "se": 1}.get(anchor, 0.5)
        align = align or {0: "left", 1: "right"}.get(ax, "center")
        st = self._font_style(font, size, color, bold, italic, underline, align, valign, wrap, spacing=0)
        st.update(strokeColor="none", fillColor="none")
        if rotation:
            st["rotation"] = rotation
        if opacity is not None:
            st["textOpacity"] = self.theme.opacity(opacity)
        st.update(extra or {})
        return self._add_vertex(id, x - ax * w, y - ay * h, w, h, "text", st, value)

    def icon(self, glyph, cx, cy, size=24, **kw):
        """Emoji / unicode glyph used as an icon placeholder (draw.io renders it as text)."""
        kw.setdefault("raw", True)
        return self.text(glyph, cx, cy, size=size, w=size * 1.4, h=size * 1.4, **kw)

    def equation(self, latex, x, y, *, w=None, h=None, anchor="center", size="body", color="text",
                 align=None, opacity=None, id=None, pad=8, extra=None):
        """LaTeX equation as a native draw.io math label (MathJax; editable in draw.io).
        Enables math for the diagram. Auto-sizes with matplotlib mathtext when w/h are omitted.
        Write plain LaTeX without delimiters, e.g. r"s(q,d)=\\lambda\\,\\mathrm{sim}(\\mathbf{q},\\mathbf{d})".
        To annotate individual terms, place each term as its own equation() (positions are then known)."""
        self.math_enabled = True
        sz = self.theme.size(size)
        if w is None or h is None:
            mw, mh = measure_math(latex, sz)
            w = w or mw * 1.08 + pad
            h = h or mh + pad
        ax = {"w": 0, "nw": 0, "sw": 0, "e": 1, "ne": 1, "se": 1}.get(anchor, 0.5)
        ay = {"n": 0, "nw": 0, "ne": 0, "s": 1, "sw": 1, "se": 1}.get(anchor, 0.5)
        align = align or {0: "left", 1: "right"}.get(ax, "center")
        st = self._font_style(None, size, color, align=align, valign="middle", wrap=False, spacing=0)
        st.update(strokeColor="none", fillColor="none")
        if opacity is not None:
            st["textOpacity"] = self.theme.opacity(opacity)
        st.update(extra or {})
        value = "$$" + html.escape(latex, quote=False) + "$$"
        return self._add_vertex(id or "eq", x - ax * w, y - ay * h, w, h, "text", st, value)

    # ---- edges ----------------------------------------------------------------------
    _HEADS = {"block": ("block", 1), "classic": ("classic", 1), "open": ("open", 0), "oval": ("oval", 1),
              "diamond": ("diamond", 1), "openblock": ("block", 0), "dash": ("dash", 0), "none": ("none", 0)}

    def edge(self, pts=(), src=None, tgt=None, *, color="text", sw="normal", arrow="end", head="block",
             head_size=6, dashed=False, dash=None, route="straight", exit=None, entry=None, label=None,
             label_size="label", opacity=None, id=None, extra=None):
        """Connector/line. pts lists the points draw.io cannot compute, in source px:
            [start (only if no src), *waypoints, end (only if no tgt)].
        e.g. edge([(0,0), (50,0), (50,40)]) free polyline; edge([(50,0)], src="a", tgt="b") one
        waypoint between attached shapes; edge([(10,10)], tgt="b") free start, attached end.
        route: straight | orthogonal | rounded | curved (spline through waypoints).
        exit/entry: (fx, fy) fractions on the source/target bounds, e.g. (1, 0.5) = right middle."""
        t = self.theme
        pts = [tuple(map(float, p)) for p in pts]
        st = {"html": "1", "strokeColor": t.color(color), "strokeWidth": t.stroke(sw)}
        st.update({"straight": {"edgeStyle": "none", "rounded": 0},
                   "orthogonal": {"edgeStyle": "orthogonalEdgeStyle", "rounded": 0},
                   "rounded": {"edgeStyle": "orthogonalEdgeStyle", "rounded": 1},
                   "curved": {"edgeStyle": "none", "curved": 1}}[route])
        end_h, start_h = (head if arrow in ("end", "both") else "none"), (head if arrow in ("start", "both") else "none")
        for side, h in (("end", end_h), ("start", start_h)):
            name, fill = self._HEADS[h]
            st[f"{side}Arrow"] = name
            st[f"{side}Fill"] = fill
            st[f"{side}Size"] = head_size
        if dashed:
            st.update(dashed=1, dashPattern=dash or "6 4")
        if opacity is not None:
            st["opacity"] = t.opacity(opacity)
        if exit:
            st.update(exitX=exit[0], exitY=exit[1], exitDx=0, exitDy=0)
        if entry:
            st.update(entryX=entry[0], entryY=entry[1], entryDx=0, entryDy=0)
        value = ""
        if label:
            st.update(self._font_style(None, label_size, "text", wrap=False))
            st["labelBackgroundColor"] = t.color("background")
            value = self._label(label, False)
        st.update(extra or {})
        el = dict(kind="edge", id=self._new_id(id), parent=None, style=st, tokens="", value=value,
                  src=src, tgt=tgt, pts=pts)
        self.els.append(el)
        return el["id"]

    def line(self, pts, **kw):
        kw.setdefault("arrow", None)
        return self.edge(pts, **kw)

    def arrow(self, pts, **kw):
        return self.edge(pts, arrow="end", **kw)

    def flex_arrow(self, pts, *, width=14, end_width=None, end_size=7, fill="primary", stroke=None,
                   curved=True, opacity=None, id=None):
        """Wide 'block' arrow (draw.io flexArrow). With curved=True and waypoints it becomes a wavy band."""
        t = self.theme
        st = {"html": "1", "shape": "flexArrow", "width": width, "endWidth": end_width or width,
              "endSize": end_size, "fillColor": t.color(fill), "strokeColor": t.color(stroke or fill)}
        st.update({"curved": 1, "edgeStyle": "none"} if curved else {"edgeStyle": "none"})
        if opacity is not None:
            st["opacity"] = t.opacity(opacity)
        el = dict(kind="edge", id=self._new_id(id), parent=None, style=st, tokens="", value="",
                  src=None, tgt=None, pts=[tuple(map(float, p)) for p in pts], scale_keys=("width", "endWidth", "endSize"))
        self.els.append(el)
        return el["id"]

    # ---- free-form geometry (embedded SVG) -------------------------------------------
    def _svg_paint(self, v, default="none"):
        return default if v in (None, "none") else self.theme.color(v)

    def svg_layer(self, polys, id=None, pad=2):
        """Embed free-form geometry as one SVG image element.
        polys: list of dicts with keys
            pts (list of (x,y)) | circle=(cx,cy,r)
            closed=True, smooth=False (Catmull-Rom through pts)
            fill (role/hex), fill_opacity (percent or role), stroke, stroke_opacity, sw, dash ("6 4")."""
        xs, ys = [], []
        for p in polys:
            if "circle" in p:
                cx, cy, r = p["circle"]; xs += [cx - r, cx + r]; ys += [cy - r, cy + r]
            else:
                pts = catmull_rom(p["pts"], closed=p.get("closed", True)) if p.get("smooth") else p["pts"]
                p["_pts"] = pts
                xs += [q[0] for q in pts]; ys += [q[1] for q in pts]
        x0, y0, x1, y1 = min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad
        body = []
        for p in polys:
            fill = self._svg_paint(p.get("fill"))
            stroke = self._svg_paint(p.get("stroke"))
            fo = (self.theme.opacity(p["fill_opacity"]) / 100) if p.get("fill_opacity") is not None else 1
            so = (self.theme.opacity(p["stroke_opacity"]) / 100) if p.get("stroke_opacity") is not None else 1
            sw = self.theme.stroke(p.get("sw", "normal"))
            dash = f' stroke-dasharray="{p["dash"]}"' if p.get("dash") else ""
            attrs = (f'fill="{fill}" fill-opacity="{fo:.3f}" stroke="{stroke}" stroke-opacity="{so:.3f}" '
                     f'stroke-width="{sw}" stroke-linejoin="round" stroke-linecap="round"{dash}')
            if "circle" in p:
                cx, cy, r = p["circle"]
                body.append(f'<circle cx="{cx - x0:.2f}" cy="{cy - y0:.2f}" r="{r:.2f}" {attrs}/>')
            else:
                d = " ".join(f"{q[0] - x0:.2f},{q[1] - y0:.2f}" for q in p["_pts"])
                tag = "polygon" if p.get("closed", True) else "polyline"
                if tag == "polyline":
                    attrs = attrs.replace(f'fill="{fill}"', 'fill="none"') if not p.get("fill") else attrs
                body.append(f'<{tag} points="{d}" {attrs}/>')
        W, H = x1 - x0, y1 - y0
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W:.1f}" height="{H:.1f}" '
               f'viewBox="0 0 {W:.2f} {H:.2f}">' + "".join(body) + "</svg>")
        b64 = base64.b64encode(svg.encode()).decode()
        st = {"shape": "image", "html": "1", "imageAspect": 0, "aspect": "fixed",
              "image": f"data:image/svg+xml,{b64}"}  # NOTE: no ';base64' — draw.io style syntax
        return self._add_vertex(id or "svg", x0, y0, W, H, "", st)

    def freeform(self, pts, *, smooth=False, closed=True, fill="neutral", stroke="none", sw="normal", id=None, **kw):
        """Any outline as ONE NATIVE draw.io shape: click it in draw.io and change fill, line, gradient, opacity, size.
        pts: [(x, y), ...] on the page; a list of such lists makes one shape of several outlines. smooth: a curve through the points.
        closed=False: a line (no fill). kw: gradient, gradient_dir, fill_opacity, stroke_opacity, opacity, dashed, dash, shadow.
        For charts (areas, curves), landscapes, organic shapes. For hundreds of small marks in one object use svg_layer()."""
        import pictograms
        lines = pts if isinstance(pts[0][0], (tuple, list)) else [pts]
        def bez(p):                            # Catmull-Rom through the points, as cubic Beziers
            n = len(p); out = []
            at = (lambda i: p[i % n]) if closed else (lambda i: p[max(0, min(n - 1, i))])
            for i in range(n if closed else n - 1):
                a, b, c, e = at(i - 1), at(i), at(i + 1), at(i + 2)
                out.append(((b[0] + (c[0] - a[0]) / 6, b[1] + (c[1] - a[1]) / 6), (c[0] - (e[0] - b[0]) / 6, c[1] - (e[1] - b[1]) / 6), c))
            return out
        segs = [(p[0], bez(p) if smooth and len(p) > 2 else [(q,) for q in p[1:]]) for p in lines]
        allp = [q for p0, ss in segs for q in [p0, *(q for s in ss for q in s)]]
        x0, y0 = min(q[0] for q in allp), min(q[1] for q in allp)
        w, h = max(1, max(q[0] for q in allp) - x0), max(1, max(q[1] for q in allp) - y0)
        f = lambda q: f"{q[0] - x0:.2f} {q[1] - y0:.2f}"  # noqa: E731
        d = [f"M{f(p0)}" + "".join(("C" if len(s) == 3 else "L") + " ".join(map(f, s)) for s in ss) + ("Z" if closed else "") for p0, ss in segs]
        dashed, dash = kw.pop("dashed", False), kw.pop("dash", None)
        st = self._shape_style(fill if closed else "none", stroke, sw, False, dashed or bool(dash), dash, **kw)
        st.update(html="1")
        st.pop("rounded", None)
        return self._add_vertex(id or "freeform", x0, y0, w, h, "shape=" + pictograms.stencil("freeform", d, round(w, 2), round(h, 2)), st)

    def polygon(self, pts, *, fill="neutral", stroke="none", fill_opacity=None, stroke_opacity=None,
                sw="normal", smooth=False, closed=True, dash=None, id=None):
        return self.svg_layer([dict(pts=pts, fill=fill, stroke=stroke, fill_opacity=fill_opacity,
                                    stroke_opacity=stroke_opacity, sw=sw, smooth=smooth, closed=closed,
                                    dash=dash)], id=id)

    def surface_mesh(self, back, front, *, nu=30, nv=14, bulge=0.0, fill="secondary", fill_opacity="tint",
                     line="primary", line_opacity=55, line_width="hairline", outline="primary", id=None):
        """Pseudo-3-D surface patch (e.g. a manifold) between two edge curves, drawn as a mesh.
        back/front: control points from the left tip to the right tip (same direction).
        bulge: px to lift the middle of the patch (negative y) for a 3-D look."""
        N = 80
        B = _resample(catmull_rom(back), N + 1)
        F = _resample(catmull_rom(front), N + 1)

        def P(i, v):
            u = i / N
            x = (1 - v) * B[i][0] + v * F[i][0]
            y = (1 - v) * B[i][1] + v * F[i][1] - bulge * math.sin(math.pi * v) * math.sin(math.pi * u)
            return (x, y)
        outline_pts = [P(i, 0) for i in range(N + 1)] + [P(N - i, 1) for i in range(N + 1)]
        polys = [dict(pts=outline_pts, fill=fill, fill_opacity=fill_opacity)]
        for k in range(1, nv):
            polys.append(dict(pts=[P(i, k / nv) for i in range(N + 1)], closed=False, stroke=line,
                              stroke_opacity=line_opacity, sw=line_width))
        for k in range(1, nu):
            i = round(N * k / nu)
            polys.append(dict(pts=[P(i, j / 40) for j in range(41)], closed=False, stroke=line,
                              stroke_opacity=line_opacity, sw=line_width))
        if outline:
            polys.append(dict(pts=outline_pts, stroke=outline, stroke_opacity=80, sw="thin"))
        return self.svg_layer(polys, id=id or "surface")

    # ---- raster content ---------------------------------------------------------------
    def _source(self):
        if self._src_img is None:
            from PIL import Image
            if not self.source:
                raise ValueError("Diagram has no source image (use Diagram.from_source)")
            self._src_img = Image.open(self.source).convert("RGB")
        return self._src_img

    def crop(self, bbox, upscale=2):
        from PIL import Image
        x0, y0, x1, y1 = map(int, bbox)
        im = self._source().crop((x0, y0, x1, y1))
        if upscale and upscale != 1:
            im = im.resize((max(1, int((x1 - x0) * upscale)), max(1, int((y1 - y0) * upscale))), Image.LANCZOS)
        return im

    def save_crop(self, bbox, path, upscale=2):
        self.crop(bbox, upscale).save(path)
        return path

    def image_crop(self, bbox, x=None, y=None, w=None, h=None, *, inset=1, upscale=2, fmt="jpeg",
                   quality=85, border=None, id=None):
        """Embed a region of the source image (photo, logo, complex illustration).
        bbox=(x0,y0,x1,y1) in source px; placed at the same spot unless x/y/w/h given.
        inset trims a few px so the source's own border isn't duplicated."""
        x0, y0, x1, y1 = bbox
        im = self.crop((x0 + inset, y0 + inset, x1 - inset, y1 - inset), upscale)
        return self._embed_pil(im, x0 if x is None else x, y0 if y is None else y,
                               (x1 - x0) if w is None else w, (y1 - y0) if h is None else h,
                               fmt, quality, border, id or "image")

    def image_file(self, path, x, y, w, h, *, border=None, id=None):
        from PIL import Image
        im = Image.open(path)
        fmt = "png" if im.mode in ("RGBA", "LA", "P") else "jpeg"
        return self._embed_pil(im.convert("RGBA" if fmt == "png" else "RGB"), x, y, w, h, fmt, 90, border, id)

    def _embed_pil(self, im, x, y, w, h, fmt, quality, border, id):
        buf = io.BytesIO()
        if fmt == "jpeg":
            im.convert("RGB").save(buf, "JPEG", quality=quality)
        else:
            im.save(buf, "PNG", optimize=True)
        b64 = base64.b64encode(buf.getvalue()).decode()
        st = {"shape": "image", "html": "1", "imageAspect": 0, "image": f"data:image/{fmt},{b64}"}
        if border:
            st["imageBorder"] = self.theme.color(border)
        return self._add_vertex(id, x, y, w, h, "", st)

    # ---- composites -------------------------------------------------------------------
    def callout(self, x, y, w, h, label, tip, *, base_width=40, base_at=None, fill="neutral",
                fill_opacity="soft", stroke="text", sw="normal", rounded=True, id=None, **font):
        """Speech-bubble box with a pointer toward tip=(tx,ty). The pointer leaves from the box side
        facing the tip; base_at = position along that side in px (default: nearest to tip)."""
        tx, ty = tip
        side = ("top" if ty < y else "bottom" if ty > y + h else "left" if tx < x else "right")
        horiz = side in ("top", "bottom")
        lo, hi = (x, x + w) if horiz else (y, y + h)
        c = base_at if base_at is not None else min(max(tx if horiz else ty, lo + base_width / 2 + 8), hi - base_width / 2 - 8)
        a, b = c - base_width / 2, c + base_width / 2
        edge_coord = {"top": y, "bottom": y + h, "left": x, "right": x + w}[side]
        inward = {"top": 1, "bottom": -1, "left": 1, "right": -1}[side] * (self.theme.stroke(sw) + 0.5)
        if horiz:
            p0, p1 = (a, edge_coord + inward), (b, edge_coord + inward)
        else:
            p0, p1 = (edge_coord + inward, a), (edge_coord + inward, b)
        font.setdefault("size", "body")
        with self.group(id or "callout") as gid:
            self.rect(x, y, w, h, label, fill=fill, fill_opacity=fill_opacity, stroke=stroke, sw=sw,
                      rounded=rounded, id=f"{gid}_box", spacing=6, **font)
            self.svg_layer([dict(pts=[p0, tip, p1], fill="background"),
                            dict(pts=[p0, tip, p1], fill=fill, fill_opacity=fill_opacity),
                            dict(pts=[p0, tip, p1], closed=False, stroke=stroke, sw=sw)], id=f"{gid}_pointer")
        return gid

    def panel(self, x, y, w, h, title=None, *, header_h=None, header_fill="primary", header_color="background",
              title_size="heading", title_align="center", fill="background", stroke="text", sw="normal",
              rounded=False, header_band=True, header_opacity=None, shadow=None, id=None, **font):
        """Container with an optional header band (or a plain title line if header_band=False).
        Returns (panel_id, (cx, cy, cw, ch)) where the tuple is the content area below the header."""
        pid = self.rect(x, y, w, h, fill=fill, stroke=stroke, sw=sw, rounded=rounded, shadow=shadow, id=id or "panel")
        hh = header_h or (self.theme.size(title_size) * 2.0 if title else 0)
        if title:
            if header_band:
                self.rect(x, y, w, hh, title, fill=header_fill, stroke=header_fill if stroke != "none" else "none",
                          sw=sw, fill_opacity=header_opacity, color=header_color, size=title_size, bold=True,
                          align=title_align, id=f"{pid}_header", spacing=8, **font)
            else:
                pad = self.theme.data["spacing"]["padding"]
                self.rect(x + pad, y, w - 2 * pad, hh, title, fill="none", stroke="none", color=header_color,
                          size=title_size, bold=True, align=title_align, id=f"{pid}_title", **font)
        return pid, (x, y + hh, w, h - hh)

    # ---- layout helpers -------------------------------------------------------------
    def gap(self):
        return self.theme.data["spacing"]["gap"]

    def row(self, x, y, n, w, h, gap=None):
        g = self.gap() if gap is None else gap
        return [(x + i * (w + g), y, w, h) for i in range(n)]

    def row_widths(self, x, y, widths, h, gap=None):
        """Boxes of varying widths left-to-right with one constant gap."""
        g = self.gap() if gap is None else gap
        out, cx = [], x
        for w in widths:
            out.append((cx, y, w, h)); cx += w + g
        return out

    def column(self, x, y, n, w, h, gap=None):
        g = self.gap() if gap is None else gap
        return [(x, y + i * (h + g), w, h) for i in range(n)]

    def fit_row(self, x0, x1, y, n, h, gap=None):
        """n equal boxes spanning [x0, x1] with equal gaps."""
        g = self.gap() if gap is None else gap
        w = (x1 - x0 - g * (n - 1)) / n
        return self.row(x0, y, n, w, h, g)

    def grid_boxes(self, x, y, cols, rows, w, h, gx=None, gy=None):
        gx = self.gap() if gx is None else gx
        gy = gx if gy is None else gy
        return [(x + c * (w + gx), y + r * (h + gy), w, h) for r in range(rows) for c in range(cols)]

    @staticmethod
    def snap(v, step=2):
        return round(v / step) * step

    # ---- scatter helpers --------------------------------------------------------------
    @staticmethod
    def scatter_in_polygon(poly, n, keepout=(), min_dist=8, seed=0, max_tries=200000):
        """n random points inside poly, outside keepout rects (x0,y0,x1,y1), >= min_dist apart."""
        rnd = random.Random(seed)
        xs, ys = [p[0] for p in poly], [p[1] for p in poly]
        pts, tries = [], 0
        while len(pts) < n and tries < max_tries:
            tries += 1
            px, py = rnd.uniform(min(xs), max(xs)), rnd.uniform(min(ys), max(ys))
            if not point_in_polygon(px, py, poly):
                continue
            if any(a <= px <= c and b <= py <= d for a, b, c, d in keepout):
                continue
            if all((px - qx) ** 2 + (py - qy) ** 2 >= min_dist ** 2 for qx, qy in pts):
                pts.append((px, py))
        return pts

    @staticmethod
    def scatter_along(fn, x0, x1, n, spread=10, min_dist=8, seed=0, max_tries=100000):
        """n points near the curve y=fn(x), x in [x0, x1], gaussian spread in y."""
        rnd = random.Random(seed)
        pts, tries = [], 0
        while len(pts) < n and tries < max_tries:
            tries += 1
            x = rnd.uniform(x0, x1); y = fn(x) + rnd.gauss(0, spread)
            if all((x - a) ** 2 + (y - b) ** 2 >= min_dist ** 2 for a, b in pts):
                pts.append((x, y))
        return pts

    @staticmethod
    def scatter_blob(cx, cy, n, sx=20, sy=None, min_dist=8, seed=0, max_tries=100000):
        rnd = random.Random(seed)
        sy = sx if sy is None else sy
        pts, tries = [], 0
        while len(pts) < n and tries < max_tries:
            tries += 1
            x, y = rnd.gauss(cx, sx), rnd.gauss(cy, sy)
            if all((x - a) ** 2 + (y - b) ** 2 >= min_dist ** 2 for a, b in pts):
                pts.append((x, y))
        return pts

    # ---- serialization ----------------------------------------------------------------
    def _style_str(self, tokens, st, scale_keys=()):
        parts = [t for t in tokens.split(";") if t] if tokens else []
        for k, v in st.items():
            if k in ("fontSize", "arcSize") or k in scale_keys:
                v = round(float(v) * self.S, 2)
            if isinstance(v, float) and v.is_integer():
                v = int(v)
            parts.append(f"{k}={v}")
        return ";".join(parts) + ";"

    def _compute_group_bboxes(self):
        kids = {}
        for e in self.els:
            if e.get("parent"):
                kids.setdefault(e["parent"], []).append(e)
        groups = [e for e in self.els if e["kind"] == "group"]

        def bb(g):
            if "geo" in g:
                return g["geo"]
            boxes = []
            for c in kids.get(g["id"], []):
                if c["kind"] == "group":
                    if bb(c): boxes.append(bb(c))
                elif c["kind"] == "vertex":
                    boxes.append(c["geo"])
            if not boxes:
                g["geo"] = None; return None
            x0 = min(b[0] for b in boxes); y0 = min(b[1] for b in boxes)
            x1 = max(b[0] + b[2] for b in boxes); y1 = max(b[1] + b[3] for b in boxes)
            g["geo"] = [x0, y0, x1 - x0, y1 - y0]
            return g["geo"]
        for g in groups:
            bb(g)

    def to_xml(self):
        self._compute_group_bboxes()
        S = self.S
        by_id = {e["id"]: e for e in self.els}
        cells = ['<mxCell id="0"/>', '<mxCell id="1" parent="0"/>']

        def _r(v):
            v = round(v, 2)
            return int(v) if float(v).is_integer() else v

        def fx(v):
            return _r(v * S * self.cs[0])

        def fy(v):
            return _r(v * S * self.cs[1])
        f = fx
        for e in self.els:
            if e["kind"] == "group" and not e.get("geo"):
                continue
            parent = e.get("parent") or "1"
            if e["kind"] in ("vertex", "group"):
                x, y, w, h = e["geo"]
                if e.get("parent"):
                    px, py = by_id[e["parent"]]["geo"][:2]
                    x, y = x - px, y - py
                if e["kind"] == "group":
                    style = "group;"
                    extra = ' connectable="0"'
                    value = ""
                else:
                    style = self._style_str(e["tokens"], e["style"])
                    extra = ""
                    value = e["value"]
                cells.append(f'<mxCell id="{e["id"]}" value={quoteattr(value)} style={quoteattr(style)} '
                             f'vertex="1"{extra} parent="{parent}"><mxGeometry x="{fx(x)}" y="{fy(y)}" '
                             f'width="{fx(w)}" height="{fy(h)}" as="geometry"/></mxCell>')
            else:
                style = self._style_str("", e["style"], e.get("scale_keys", ()))
                a = f'id="{e["id"]}" value={quoteattr(e["value"])} style={quoteattr(style)} edge="1" parent="1"'
                if e["src"]: a += f' source="{e["src"]}"'
                if e["tgt"]: a += f' target="{e["tgt"]}"'
                pts = list(e["pts"])
                g = ""
                # pts = only the points draw.io cannot compute: a free start (no src), waypoints,
                # and a free end (no tgt). With src/tgt given, the remaining points are waypoints.
                if pts and not e["src"]:
                    g += f'<mxPoint x="{fx(pts[0][0])}" y="{fy(pts[0][1])}" as="sourcePoint"/>'
                    pts = pts[1:]
                if pts and not e["tgt"]:
                    g += f'<mxPoint x="{fx(pts[-1][0])}" y="{fy(pts[-1][1])}" as="targetPoint"/>'
                    pts = pts[:-1]
                way = pts
                if way:
                    g += '<Array as="points">' + "".join(f'<mxPoint x="{fx(x)}" y="{fy(y)}"/>' for x, y in way) + "</Array>"
                cells.append(f'<mxCell {a}><mxGeometry relative="1" as="geometry">{g}</mxGeometry></mxCell>')
        bg = self.theme.color(self.background) if self.background else "none"
        did = re.sub(r"[^\w]", "_", self.name)
        return ('<mxfile host="app.diagrams.net" agent="image-to-drawio">'
                f'<diagram id="{did}" name={quoteattr(self.name)}>'
                f'<mxGraphModel dx="{_r(self.width * S)}" dy="{_r(self.height * S)}" grid="{1 if self.grid else 0}" gridSize="10" '
                'guides="1" tooltips="1" connect="1" arrows="1" fold="1" page="1" pageScale="1" '
                f'pageWidth="{_r(self.width * S)}" pageHeight="{_r(self.height * S)}" background="{bg}" math="{1 if self.math_enabled else 0}" shadow="0">'
                "<root>" + "".join(cells) + "</root></mxGraphModel></diagram></mxfile>")

    def save(self, path, quiet=False):
        xml = self.to_xml()
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(xml)
        if not quiet:
            n_v = sum(e["kind"] == "vertex" for e in self.els)
            n_e = sum(e["kind"] == "edge" for e in self.els)
            print(f"wrote {path}  ({n_v} vertices, {n_e} edges, scale={self.S})")
            if self.theme.off_theme:
                print("  off-theme values used:", ", ".join(sorted(self.theme.off_theme)))
        return path


if __name__ == "__main__":
    print(__doc__)
'''

# ================================================================================================
FILES['scripts/enhance.py'] = r'''#!/usr/bin/env python3
"""
enhance.py — deterministic clean-up passes on ANY .drawio (run after structural edits).

    python enhance.py fig.drawio [-o "fig#ENHANCED.drawio"] --theme theme.yaml --brief brief.yaml \
        --colors --fonts --sizes --strokes --align --attach --fit-page 16 --math [--map "#d6d6d6=neutral"]

Passes (each logs what it changed to stdout and, with --log, appends to a CHANGES.md):
  --colors        snap near-identical colors (CIELAB dE <= --max-de, default 10) to theme colors,
                  express tints as theme role + fillOpacity, keep distinct colors (never erased);
                  --map "#hex=role" or "#hex=role@25" (fill at 25 % opacity) forces a mapping — use it to
                  consolidate a palette deliberately; --add-roles writes kept colors into the theme
  --fonts         set every non-math label to the theme's default font family (or --family NAME)
  --sizes         merge near-identical font sizes into consistent levels (--to-theme: snap levels to
                  theme roles), then raise anything below the brief's minimum print size
  --strokes       snap stroke widths to theme stroke roles; unify arrow-head sizes (--head 6)
  --align         snap near-miss alignments (<= --tol px, default 3) among comparable shapes
  --attach        attach free edge ends lying within --attach-tol px (default 8) of a shape border
  --flowchart     only for box-and-arrow charts, not part of --all: attaches both ends of every arrow at the middle of
                  a side, makes near-equal boxes equal, lines up rows, evens gaps, one line width and arrow head, and
                  puts each label next to its arrow. Replaces --align and --attach
  --fit-page M    move content to (M, M) and set the page to content + 2M
  --math          turn the diagram math flag on if any label is $$LaTeX$$
Default output: "<stem>#ENHANCED.drawio" next to the input (suffix configurable with --suffix).
"""
from __future__ import annotations

import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):
    _sys.stdout.reconfigure(encoding="utf-8")
import argparse
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
from audit_drawio import hex2rgb, is_hex, load_yaml, to_lab  # noqa: E402
from drawio_doc import Doc  # noqa: E402

COLOR_KEYS = ("fillColor", "strokeColor", "fontColor", "gradientColor", "imageBorder", "labelBackgroundColor")


def enhanced_path(path, suffix="#ENHANCED"):
    stem, ext = os.path.splitext(path)
    if stem.endswith(suffix):
        return path
    return stem + suffix + (ext or ".drawio")


class Log:
    def __init__(self):
        self.lines = []

    def __call__(self, msg):
        self.lines.append(msg)
        print("  " + msg)


def pass_colors(doc, theme, log, close_de=10.0, forced=None, add_roles=False, theme_path=None):
    """Bring colors onto the theme WITHOUT erasing meaning.
    1. explicit --map wins;  2. a color within `close_de` (CIELAB dE) of a theme color -> that color;
    3. a fill that is a tint of a theme color (theme color at 5-70 % opacity over the page) -> that
       role + fillOpacity;  4. anything else is kept and reported; with --add-roles it is written to
       the theme as a named role so the figure is explicitly on-theme. Never maps a distinct color
       to the background."""
    pal = {r: c.lower() for r, c in (theme.get("colors") or {}).items()}
    fop = {}                                      # forced opacity for fills: "#hex=role@25"
    fx = {}
    for k, v in (forced or {}).items():
        role, _, op = v.partition("@")
        fx[k.lower()] = pal.get(role, role).lower()
        if op:
            fop[k.lower()] = float(op)
    forced = fx
    labs = {c: to_lab(hex2rgb(c)) for c in set(pal.values())}
    page_bg = hex2rgb(doc.model.get("background")) if is_hex(doc.model.get("background")) else (1, 1, 1)

    def near(h):
        L = to_lab(hex2rgb(h))
        best = min(labs, key=lambda c: math.dist(L, labs[c])) if labs else None
        return best, (math.dist(L, labs[best]) if best else 1e9)

    tint_cache = {}

    def as_tint(h):
        if h in tint_cache:
            return tint_cache[h]
        tint_cache[h] = _as_tint(h)
        return tint_cache[h]

    def _as_tint(h):
        rgb = hex2rgb(h)
        best = None
        for role_hex in labs:
            base = hex2rgb(role_hex)
            if max(abs(x - y) for x, y in zip(base, page_bg)) < 0.05:
                continue
            for a100 in range(5, 71):
                a = a100 / 100
                mix = tuple(a * x + (1 - a) * y for x, y in zip(base, page_bg))
                d = math.dist(to_lab(rgb), to_lab(mix))
                if best is None or d < best[0]:
                    best = (d, role_hex, a100)
        return best if best and best[0] <= close_de else None
    mapped = tinted = 0
    kept = {}
    for c in doc.cells:
        for k in COLOR_KEYS:
            v = c.get(k)
            if not is_hex(v):
                continue
            v = v.lower()
            if v in forced:
                c.set_style(**{k: forced[v]}); mapped += 1
                if k == "fillColor" and v in fop:
                    c.set_style(fillOpacity=round(fop[v] * float(c.get("fillOpacity", 100)) / 100))
                continue
            if v in labs:
                continue
            best, dist = near(v)
            if best and dist <= close_de:
                c.set_style(**{k: best}); mapped += 1; continue
            if k == "fillColor":
                t = as_tint(v)
                if t:
                    prev = float(c.get("fillOpacity", 100)) / 100
                    c.set_style(fillColor=t[1], fillOpacity=round(t[2] * prev)); tinted += 1; continue
            kept[v] = kept.get(v, 0) + 1
        val = c.value
        nv = re.sub(r'(color="?)(#[0-9a-fA-F]{3,6})',
                    lambda m: m.group(1) + (forced.get(m.group(2).lower()) or (near(m.group(2))[0] if near(m.group(2))[1] <= close_de else m.group(2))), val)
        if nv != val:
            c.value = nv; mapped += 1
    bg = (doc.model.get("background") or "").lower()
    if is_hex(bg) and bg not in labs:
        nb = forced.get(bg) or (near(bg)[0] if near(bg)[1] <= close_de else None)
        if nb:
            doc.model.set("background", nb); mapped += 1
        else:
            kept[bg] = kept.get(bg, 0) + 1
    if add_roles and kept and theme_path and theme_path.endswith((".yaml", ".yml")):
        import yaml
        t = yaml.safe_load(open(theme_path, encoding="utf-8"))
        cols = t.setdefault("colors", {})
        existing = {v.lower() for v in cols.values()}
        n = 1
        for h in sorted(kept):
            if h in existing:
                continue
            while f"extra_{n}" in cols:
                n += 1
            cols[f"extra_{n}"] = h; n += 1
        yaml.safe_dump(t, open(theme_path, "w", encoding="utf-8"), sort_keys=False, allow_unicode=True)
        log(f"colors: added {len(kept)} figure-specific colors to the theme as extra_* roles (rename them semantically)")
    log(f"colors: {mapped} snapped to theme colors, {tinted} fills expressed as theme role + opacity"
        + (f"; kept {len(kept)} distinct colors not in the theme: {', '.join(sorted(kept))}" if kept else ""))


def pass_fonts(doc, theme, log, family=None):
    fonts = theme.get("fonts") or {}
    key = theme.get("default_font", "sans")
    fam = family or (fonts.get(key) or {}).get("family", "Helvetica")
    n = 0
    for c in doc.vertices():
        if c.plain and not c.is_math and c.get("fontFamily") != fam:
            c.set_style(fontFamily=fam); n += 1
        if c.value and "font-family" in c.value:
            c.value = re.sub(r"font-family:[^;\"]+;?", "", c.value)
    for e in doc.edges():
        if e.plain and e.get("fontFamily") != fam:
            e.set_style(fontFamily=fam); n += 1
    log(f"fonts: {n} labels set to '{fam}'")


def pass_sizes(doc, theme, brief, log, to_theme=False, merge=0.12, theme_path=None):
    """Harmonize font sizes: merge sizes within `merge` (12 %) into one level (the most used size),
    optionally snap levels to theme size roles (--to-theme: only when the figure was built with this
    theme's scale), then raise anything below the brief's minimum print size."""
    cells = [c for c in doc.cells if c.plain and "fontSize" in c.style]
    count = {}
    for c in cells:
        fs = float(c.get("fontSize")); count[fs] = count.get(fs, 0) + 1
    levels, mapping = [], {}
    for fs in sorted(count):
        if levels and fs <= levels[-1][0] * (1 + merge):
            levels[-1][1].append(fs)
        else:
            levels.append([fs, [fs]])
    for _, members in levels:
        rep = max(members, key=lambda m: (count[m], m))
        for m in members:
            mapping[m] = rep
    roles = sorted({float(v) for v in (theme.get("sizes") or {}).values()})
    if to_theme and roles:
        mapping = {k: min(roles, key=lambda r: abs(r - v)) for k, v in mapping.items()}
    pt_per_px = brief.get("width_in", 7.0) * 72 / max(doc.page[0], 1)
    min_px = brief.get("min_font_pt", 7.0) / pt_per_px
    changed = raised = 0
    bumped = {}
    for c in cells:
        fs = float(c.get("fontSize"))
        nfs = mapping.get(fs, fs)
        if nfs < min_px:
            bumped[nfs] = math.ceil(min_px * 2) / 2
            nfs = bumped[nfs]; raised += 1
        if abs(nfs - fs) > 0.01:
            c.set_style(fontSize=round(nfs, 2)); changed += 1
    if bumped and theme_path and theme_path.endswith((".yaml", ".yml")):
        # keep the theme consistent with the figure: raise the affected size roles too
        import yaml
        t = yaml.safe_load(open(theme_path, encoding="utf-8"))
        for role, val in list((t.get("sizes") or {}).items()):
            if float(val) in bumped:
                t["sizes"][role] = bumped[float(val)]
        yaml.safe_dump(t, open(theme_path, "w", encoding="utf-8"), sort_keys=False, allow_unicode=True)
        log(f"sizes: theme roles updated for the print minimum: {bumped}")
    lv = sorted({mapping[k] for k in mapping})
    log(f"sizes: {len(count)} sizes -> {len(lv)} levels {lv}; {changed} labels changed, {raised} raised to the "
        f"{brief.get('min_font_pt', 7)} pt minimum ({min_px:.1f} px at {brief.get('width_in', 7.0)} in)")


def pass_strokes(doc, theme, log, head=None):
    roles = sorted({float(v) for v in (theme.get("strokes") or {}).values()})
    n = h = 0
    for c in doc.cells:
        if "strokeWidth" in c.style and roles:
            sw = float(c.get("strokeWidth"))
            ns = min(roles, key=lambda r: abs(r - sw))
            if abs(ns - sw) > 0.01:
                c.set_style(strokeWidth=ns); n += 1
        if c.is_edge and head and c.get("endArrow", "classic") not in ("none",) and c.get("shape") != "flexArrow":
            if c.get("endSize") != str(head):
                c.set_style(endSize=head); h += 1
    log(f"strokes: {n} widths snapped to theme roles" + (f", {h} arrow heads set to {head}" if head else ""))


def pass_align(doc, log, tol=3.0):
    shapes = [c for c in doc.vertices() if not c.is_text and not c.is_image and c.abs_geo() and c.abs_geo()[2] >= 14 and c.abs_geo()[3] >= 14]
    moved = 0
    for key in ("center-y", "center-x", "top", "left"):
        f = {"left": lambda g: g[0], "top": lambda g: g[1], "center-x": lambda g: g[0] + g[2] / 2,
             "center-y": lambda g: g[1] + g[3] / 2}[key]
        horiz = key in ("left", "center-x")
        parent = {c.id: c.id for c in shapes}

        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]; i = parent[i]
            return i
        for i in range(len(shapes)):
            for j in range(i + 1, len(shapes)):
                a, b = shapes[i].abs_geo(), shapes[j].abs_geo()
                if not (0.01 < abs(f(a) - f(b)) <= tol):
                    continue
                ratio = max(a[2], a[3]) / max(b[2], b[3])
                gap = (max(0, max(a[1], b[1]) - min(a[1] + a[3], b[1] + b[3])) if horiz
                       else max(0, max(a[0], b[0]) - min(a[0] + a[2], b[0] + b[2])))
                contains = lambda p, q: p[0] <= q[0] and p[1] <= q[1] and p[0] + p[2] >= q[0] + q[2] and p[1] + p[3] >= q[1] + q[3]  # noqa: E731
                if 1 / 3 <= ratio <= 3 and gap < 160 and not contains(a, b) and not contains(b, a):
                    parent[find(shapes[i].id)] = find(shapes[j].id)
        groups = {}
        for c in shapes:
            groups.setdefault(find(c.id), []).append(c)
        for members in groups.values():
            if len(members) < 2:
                continue
            vals = sorted(f(m.abs_geo()) for m in members)
            target = vals[len(vals) // 2]
            for m in members:
                g = m.abs_geo(); d = target - f(g)
                if abs(d) > 0.01:
                    m.set_abs_geo(**({"x": g[0] + d} if horiz else {"y": g[1] + d})); moved += 1
    log(f"align: {moved} near-miss alignments snapped (tol {tol}px)")


def pass_attach(doc, log, tol=8.0):
    def _invisible(v):   # label-only boxes (no fill, no stroke) must never capture an axis/arrow end
        st = v.el.get("style") or ""
        return ("fillColor=none" in st or "fillColor" not in st) and ("strokeColor=none" in st)
    verts = [v for v in doc.vertices() if not v.is_text and not v.is_image and not _invisible(v)
             and v.abs_geo() and v.abs_geo()[2] > 1]
    n = 0
    for e in doc.edges():
        st = e.el.get("style") or ""
        heads = {"source": "startArrow=" in st and "startArrow=none" not in st,
                 "target": "endArrow=none" not in st}
        both_free = not e.el.get("source") and not e.el.get("target")
        for side, ptag in (("source", "sourcePoint"), ("target", "targetPoint")):
            if e.el.get(side):
                continue
            # drawn lines (axes, icon strokes, rules) are not connectors: only attach an end that
            # carries an arrowhead, or the free end of an edge already attached at the other end
            if both_free and not heads[side]:
                continue
            g_el = e.geo_el
            p = next((p for p in (g_el.findall("mxPoint") if g_el is not None else []) if p.get("as") == ptag), None)
            if p is None:
                continue
            x, y = float(p.get("x", 0)), float(p.get("y", 0))
            best = None
            for v in verts:
                g = v.abs_geo()
                inside = g[0] < x < g[0] + g[2] and g[1] < y < g[1] + g[3]
                dist = math.hypot(max(g[0] - x, 0, x - g[0] - g[2]), max(g[1] - y, 0, y - g[1] - g[3]))
                if not inside and dist <= tol and (best is None or dist < best[0]):
                    best = (dist, v)
            if best:
                e.el.set(side, best[1].id)
                g_el.remove(p)
                e.set_style(**{("exitX" if side == "source" else "entryX"): None, ("exitY" if side == "source" else "entryY"): None})
                n += 1
    log(f"attach: {n} free edge ends attached to the shape they touch")


def pass_flowchart(doc, theme, log, tol=9.0, attach_tol=16.0):
    """For box-and-arrow charts only (never for plots): every arrow is attached at both ends in the middle of a side, boxes of similar size
    become equal, rows and columns line up with equal gaps, one line width, one arrow head, labels stand next to their arrow."""
    strokes, sizes, colors = theme.get("strokes") or {}, theme.get("sizes") or {}, theme.get("colors") or {}
    line = float(strokes.get("normal", 1.5))
    boxes = [v for v in doc.vertices() if not v.is_text and not v.is_image and v.plain.strip() and v.abs_geo() and v.abs_geo()[2] >= 14]
    med = lambda s: sorted(s)[len(s) // 2]  # noqa: E731
    mid = lambda v: (lambda g: (g[0] + g[2] / 2, g[1] + g[3] / 2))(v.abs_geo())  # noqa: E731
    # 1. arrows: which box, and which of its sides, did each end mean?
    links = []
    for e in doc.edges():
        if e.get("shape") == "flexArrow" or (e.get("endArrow") == "none" and e.get("startArrow", "none") == "none"):
            continue
        ends = []
        for side, ptag in (("source", "sourcePoint"), ("target", "targetPoint")):
            v = next((b for b in boxes if b.id == e.el.get(side)), None)
            p = next((p for p in e.geo_el.findall("mxPoint") if p.get("as") == ptag), None) if e.geo_el is not None else None
            fx = None
            if v is None and p is not None:
                x, y = float(p.get("x", 0)), float(p.get("y", 0))
                def dist(b):
                    g = b.abs_geo(); return math.hypot(max(g[0] - x, 0, x - g[0] - g[2]), max(g[1] - y, 0, y - g[1] - g[3]))
                v = min(boxes, key=dist, default=None)
                if v is not None and dist(v) > attach_tol:
                    v = None
                if v is not None:
                    g = v.abs_geo()
                    fx = min(((0, .5), (1, .5), (.5, 0), (.5, 1)), key=lambda f: math.hypot(g[0] + f[0] * g[2] - x, g[1] + f[1] * g[3] - y))
            ends.append((v, fx, p))
        if ends[0][0] is None or ends[1][0] is None or ends[0][0] is ends[1][0]:
            continue
        links.append([e, *ends])
    # 2. boxes: near-equal ones become equal, then rows, equal gaps, columns
    plain = [b for b in boxes if not any(t in b.tokens or b.get("shape") == t for t in ("rhombus", "ellipse", "triangle"))]
    same = 0
    if len(plain) > 2:
        W, H = med([b.abs_geo()[2] for b in plain]), med([b.abs_geo()[3] for b in plain])
        for b in plain:
            g = b.abs_geo()
            if abs(g[2] / W - 1) <= .25 and abs(g[3] / H - 1) <= .25:
                b.set_abs_geo(x=g[0] + (g[2] - W) / 2, y=g[1] + (g[3] - H) / 2, w=W, h=H); same += 1
    from drawio_kit import measure_line
    for b in boxes:                                                                  # a diamond holds text only in its middle half
        if b not in plain and "rhombus" in (*b.tokens, b.get("shape")):
            g, px = b.abs_geo(), float(sizes.get("body", b.get("fontSize", 12)))
            need = 1.6 * max(measure_line([dict(text=t, bold=False, italic=False)], "Helvetica", px) for t in b.plain.split("\n"))
            if g[2] < need: b.set_abs_geo(x=g[0] - (need - g[2]) / 2, w=need)
    row = {}
    for b in sorted(boxes, key=lambda b: mid(b)[1]):
        k = next((k for k in row if abs(k - mid(b)[1]) <= 2 * tol), None)
        row.setdefault(mid(b)[1] if k is None else k, []).append(b)
    for bs in row.values():
        y = med([mid(b)[1] for b in bs]); bs.sort(key=lambda b: mid(b)[0])
        for b in bs: b.set_abs_geo(y=y - b.abs_geo()[3] / 2)
        gaps = [q.abs_geo()[0] - p.abs_geo()[0] - p.abs_geo()[2] for p, q in zip(bs, bs[1:])]
        if len(gaps) > 1 and min(gaps) > 0 and max(gaps) <= 1.8 * min(gaps):       # meant to be equal
            x = bs[0].abs_geo()[0]
            for b in bs: b.set_abs_geo(x=x); x += b.abs_geo()[2] + sum(gaps) / len(gaps)
    for _, (a, _, _), (b, _, _) in links:                                             # a box straight above or below its partner
        d = mid(a)[0] - mid(b)[0]
        if 0 < abs(d) <= 5 * tol and abs(mid(a)[1] - mid(b)[1]) > b.abs_geo()[3]:
            b.set_abs_geo(x=b.abs_geo()[0] + d)
    # 3. one look
    corner = sum(b.get("rounded") == "1" for b in plain) * 2 >= len(plain)
    for b in boxes:
        b.set_style(strokeWidth=line, fontSize=sizes.get("body", b.get("fontSize")))
        if b in plain:
            b.set_style(rounded=1, absoluteArcSize=1, arcSize=16) if corner else b.set_style(rounded=0)
    ink = colors.get("text", "#000000")
    labels = [t for t in doc.vertices() if t.is_text]
    for e, (a, fa, pa), (b, fb, pb) in links:
        for side, v, f, p, n in (("source", a, fa, pa, "exit"), ("target", b, fb, pb, "entry")):
            if f is None: continue
            e.el.set(side, v.id); e.geo_el.remove(p)
            e.set_style(**{n + "X": f[0], n + "Y": f[1], n + "Dx": 0, n + "Dy": 0})
        way = e.geo_el.find("Array")
        if way is not None and fa and fb and len(way) == 1:                          # one bend: draw.io finds it from the two sides
            e.geo_el.remove(way)
        e.set_style(edgeStyle="orthogonalEdgeStyle", rounded=1, strokeWidth=line, endArrow="block", endFill=1, endSize=6)
        c = e.get("strokeColor", "#000000")
        if not is_hex(c) or math.hypot(*to_lab(hex2rgb(c))[1:]) < 25: e.set_style(strokeColor=ink)      # grey or black; coloured arrows mean something
        if fa is None or fb is None: continue
        A, B = a.abs_geo(), b.abs_geo()
        p, q = (A[0] + fa[0] * A[2], A[1] + fa[1] * A[3]), (B[0] + fb[0] * B[2], B[1] + fb[1] * B[3])
        mx, my = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2
        near = [t for t in labels if math.hypot(mid(t)[0] - mx, mid(t)[1] - my) < 60 and (abs(p[0] - q[0]) < 1 or abs(p[1] - q[1]) < 1)]
        if near:
            t = min(near, key=lambda t: math.hypot(mid(t)[0] - mx, mid(t)[1] - my)); g = t.abs_geo(); labels.remove(t)
            if abs(p[1] - q[1]) < 1: t.set_abs_geo(x=mx - g[2] / 2, y=my - g[3] - 2).set_style(align="center")
            else: t.set_abs_geo(x=mx + 8, y=my - g[3] / 2 - 2).set_style(align="left", spacingLeft=0)
            t.set_style(fontSize=sizes.get("small", t.get("fontSize")), fontColor=ink)
    log(f"flowchart: {len(links)} arrows attached at both ends, {same} boxes made equal, {len(row)} rows lined up, one line width and arrow head")


def pass_fit(doc, log, margin=16.0):
    x, y, w, h = doc.content_bbox()
    dx, dy = margin - x, margin - y
    if abs(dx) > 0.01 or abs(dy) > 0.01:
        doc.translate_all(dx, dy)
    doc.set_page(w + 2 * margin, h + 2 * margin)
    log(f"fit-page: content moved by ({dx:.0f}, {dy:.0f}); page = {w + 2 * margin:.0f} x {h + 2 * margin:.0f}")


def pass_math(doc, log):
    has = any(c.is_math for c in doc.vertices())
    if has and not doc.math:
        doc.math = True
        log("math: diagram math flag turned on")
    else:
        log(f"math: {'on' if doc.math else 'off'} ({sum(c.is_math for c in doc.vertices())} LaTeX labels)")


def run(src, out=None, theme=None, brief=None, **opts):
    doc = Doc.load(src)
    th = load_yaml(theme) if isinstance(theme, str) else (theme or {})
    br = load_yaml(brief) if isinstance(brief, str) else (brief or {})
    br = br.get("target", br)
    log = Log()
    if opts.get("colors"): pass_colors(doc, th, log, opts.get("max_de", 10.0), opts.get("map"), opts.get("add_roles"),
                                       theme if isinstance(theme, str) else None)
    if opts.get("fonts"): pass_fonts(doc, th, log, opts.get("family"))
    if opts.get("sizes"): pass_sizes(doc, th, br, log, opts.get("to_theme", False),
                                     theme_path=theme if isinstance(theme, str) and opts.get("update_theme") else None)
    if opts.get("strokes"): pass_strokes(doc, th, log, opts.get("head"))
    if opts.get("attach") and not opts.get("flowchart"): pass_attach(doc, log, opts.get("attach_tol", 8.0))
    if opts.get("align") and not opts.get("flowchart"): pass_align(doc, log, opts.get("tol", 3.0))
    if opts.get("flowchart"): pass_flowchart(doc, th, log, max(9.0, opts.get("tol", 9.0)), max(16.0, opts.get("attach_tol", 16.0)))
    if opts.get("fit_page") is not None: pass_fit(doc, log, opts["fit_page"])
    if opts.get("math"): pass_math(doc, log)
    out = out or enhanced_path(src, opts.get("suffix", "#ENHANCED"))
    doc.save(out)
    return out, log.lines


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("drawio"); ap.add_argument("-o", "--out")
    ap.add_argument("--theme"); ap.add_argument("--brief")
    ap.add_argument("--suffix", default="#ENHANCED")
    for f in ("colors", "fonts", "sizes", "strokes", "align", "attach", "math", "all"):
        ap.add_argument("--" + f, action="store_true")
    ap.add_argument("--flowchart", action="store_true", help="box-and-arrow charts: attach, equalise, line up, one arrow style (not part of --all)")
    ap.add_argument("--fit-page", type=float, default=None)
    ap.add_argument("--to-theme", action="store_true", help="with --sizes: snap size levels to theme roles")
    ap.add_argument("--update-theme", action="store_true", help="with --sizes: write raised sizes back into the theme")
    ap.add_argument("--add-roles", action="store_true", help="with --colors: add kept colors to the theme as extra_* roles")
    ap.add_argument("--max-de", type=float, default=10.0, help="CIELAB distance treated as 'same color'"); ap.add_argument("--map", action="append", default=[])
    ap.add_argument("--family"); ap.add_argument("--head", type=float); ap.add_argument("--tol", type=float, default=3.0)
    ap.add_argument("--attach-tol", type=float, default=8.0); ap.add_argument("--log", help="append changes to this markdown file")
    a = ap.parse_args()
    if a.all:
        a.colors = a.fonts = a.sizes = a.strokes = a.align = a.attach = a.math = True
        a.fit_page = 16 if a.fit_page is None else a.fit_page
    forced = dict(m.split("=", 1) for m in a.map)
    print("enhance passes:")
    out, lines = run(a.drawio, a.out, a.theme, a.brief, colors=a.colors, fonts=a.fonts, sizes=a.sizes, strokes=a.strokes,
                     align=a.align, attach=a.attach, flowchart=a.flowchart, math=a.math, fit_page=a.fit_page, max_de=a.max_de, map=forced,
                     family=a.family, head=a.head, to_theme=a.to_theme, update_theme=a.update_theme, add_roles=a.add_roles, tol=a.tol, attach_tol=a.attach_tol, suffix=a.suffix)
    if a.log:
        with open(a.log, "a", encoding="utf-8") as fh:
            fh.write(f"\n### enhance.py on `{os.path.basename(a.drawio)}`\n" + "".join(f"- {l}\n" for l in lines))
    print("wrote", out)


if __name__ == "__main__":
    main()
'''

# ================================================================================================
FILES['scripts/faithful.py'] = r'''"""faithful — label words that do not occur in the source text (shared with text-to-drawio).

    from faithful import faithfulness
    missing = faithfulness("fig.drawio", open("passage.md", encoding="utf-8").read(), allowed=["layer"])
"""
from __future__ import annotations

import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):
    _sys.stdout.reconfigure(encoding="utf-8")
import html
import re
import xml.etree.ElementTree as ET

FUNCTION_WORDS = set("""a an the and or of to in on for with by from as at is are be via per vs not no all each
its it this that these those than then into over under between within across e.g i.e etc""".split())


def tokens(s):
    s = s.replace("\u2011", "-").replace("\u2013", "-")
    out = []
    for t in re.findall(r"[A-Za-z][A-Za-z'\-]*|\d[\d,]*(?:\.\d+)?", s):
        for part in t.split("-"):
            part = part.strip("'").lower().replace(",", "") if part[:1].isdigit() else part.strip("'").lower()
            if part:
                out.append(part)
    return out


def latex_words(latex):
    inner = " ".join(re.findall(r"\\(?:mathrm|text|operatorname|mathit|textbf|mathbf)\{([^}]*)\}", latex))
    rest = re.sub(r"\\[A-Za-z]+", " ", latex)
    return inner + " " + rest


def label_texts(drawio_path):
    root = ET.parse(drawio_path).getroot()
    out = []
    for c in root.iter("mxCell"):
        v = c.get("value") or ""
        if not v:
            continue
        plain = html.unescape(re.sub(r"<br\s*/?>", "\n", v))
        plain = re.sub(r"<[^>]+>", "", plain)
        m = re.fullmatch(r"\s*\$\$(.+)\$\$\s*", plain, re.S)
        text = latex_words(m.group(1)) if m else re.sub(r"\\\((.+?)\\\)", lambda mm: latex_words(mm.group(1)), plain)
        out.append((c.get("id"), text, plain))
    return out


def stem(w):
    for suf, rep in (("ations", ""), ("ation", ""), ("ings", ""), ("ing", ""), ("ions", ""), ("ion", ""),
                     ("ies", "y"), ("ied", "y"), ("es", ""), ("ed", ""), ("s", ""), ("ly", ""), ("al", "")):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            return w[: len(w) - len(suf)] + rep
    return w


def faithfulness(drawio_path, passage_text, allowed):
    """Label words that do not occur in the passage (light stemming; acronyms match their expansion)."""
    raw = passage_text + " " + latex_words(passage_text)
    src_list = tokens(raw)
    src = set(src_list)
    stems = {stem(t) for t in src}
    initials = "".join(t[0] for t in src_list if t[0].isalpha())
    allowed = {a.lower() for a in allowed} | FUNCTION_WORDS

    def ok(w):
        if w in src or w in allowed or len(w) <= 2:
            return True
        if w[0].isdigit():
            return w in src
        if stem(w) in stems:
            return True
        if w.isalpha() and 2 <= len(w) <= 6 and w in initials:     # acronym, e.g. llm <- large language model
            return True
        k = min(len(w), 6)
        return any(t[:k] == w[:k] for t in src if len(t) >= k)
    missing = {}
    for cid, text, plain in label_texts(drawio_path):
        for w in tokens(text):
            if not ok(w):
                missing.setdefault(w, set()).add(cid)
    return missing


'''

# ================================================================================================
FILES['scripts/figlib.py'] = r'''"""
figlib — reusable academic-figure components built on drawio_kit.

Every function draws onto a Diagram `d` (source px coordinates, theme roles for colors/sizes) and
returns ids / geometry so you can connect things. Import in build.py:  `from figlib import *`

Style presets (dicts for d.rect(**NODE) etc.):
    NODE   white box, primary outline          — default step / entity
    SOFT   secondary tint, secondary outline   — second category (e.g. online, mechanisms)
    DARK   primary fill, white text            — emphasis (outputs, key results, expert step)
    MUTED  neutral tint, dashed outline        — context / moderators / optional
    GHOST  no fill, dashed neutral outline     — group frames
"""
from __future__ import annotations

import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):
    _sys.stdout.reconfigure(encoding="utf-8")
import math

from drawio_kit import measure_math

NODE = dict(fill="background", stroke="primary", sw="normal", rounded=True, size="body")
SOFT = dict(fill="secondary", fill_opacity="tint", stroke="secondary", sw="normal", rounded=True, size="body")
DARK = dict(fill="primary", stroke="primary", color="background", rounded=True, size="body")
MUTED = dict(fill="neutral", fill_opacity="tint", stroke="neutral", sw="normal", rounded=True, size="body", dashed=True)
GHOST = dict(fill="none", stroke="neutral", sw="thin", rounded=10, dashed=True)

__all__ = ["NODE", "SOFT", "DARK", "MUTED", "GHOST", "style", "pill", "lane", "chain", "cycle", "layers",
           "kpi_tile", "bar_rows", "dot_plot", "icon",
           "frame", "bracket", "spread", "annotated_equation", "rating_dots", "rating_legend", "card",
           "continuum", "legend", "badge", "axes", "table", "connect", "eq", "picto_tile", "picto_flow", "isotype", "token_row"]


def style(base, **over):
    """Copy a preset with overrides: style(NODE, size="label")."""
    s = dict(base); s.update(over); return s


def pill(d, cx, y, text, w=200, h=34, fill="primary", color="background", size="subheading", id=None):
    """Rounded header pill (column / stage heading)."""
    return d.rect(cx - w / 2, y, w, h, f"**{text}**", fill=fill, stroke=fill, color=color, rounded=h / 2, size=size, id=id)


def badge(d, cx, cy, n, r=13, fill="primary", color="background", id=None):
    """Numbered circle (step numbers)."""
    return d.circle(cx, cy, r, f"**{n}**", fill=fill, stroke="background", color=color, size="small", id=id)


def lane(d, x, y, w, h, title, band_w=38, band="primary", wash="neutral", id=None):
    """Swimlane: washed background + rotated title band on the left. Returns content box."""
    d.rect(x, y, w, h, fill=wash, fill_opacity="wash", stroke="neutral", sw="thin", rounded=6, id=id)
    d.rect(x, y, band_w, h, fill=band, stroke=band, rounded=6)
    d.text(f"**{title}**", x + band_w / 2, y + h / 2, size="subheading", color="background", rotation=-90)
    return (x + band_w, y, w - band_w, h)


def connect(d, a, b, side="h", color="primary", sw="thick", **kw):
    """Attach an arrow a->b leaving/entering mid-sides: side 'h' (right->left) or 'v' (bottom->top)."""
    ex, en = ((1, .5), (0, .5)) if side == "h" else ((.5, 1), (.5, 0))
    return d.edge(kw.pop("pts", []), src=a, tgt=b, color=color, sw=sw, exit=ex, entry=en, **kw)


def chain(d, labels, x, y, w, h, gap=30, styles=None, ids=None, direction="h", arrows=True,
          arrow_color="primary", arrow_sw="thick", shapes=None):
    """Row (direction='h') or column ('v') of equal boxes joined by arrows.
    styles: one preset for all or a list per box; shapes: optional list of SHAPES names per box.
    Returns list of ids (in order)."""
    n = len(labels)
    boxes = d.row(x, y, n, w, h, gap) if direction == "h" else d.column(x, y, n, w, h, gap)
    styles = styles if isinstance(styles, list) else [styles or NODE] * n
    ids = ids or [None] * n
    out = []
    for i, ((bx, by, bw, bh), t) in enumerate(zip(boxes, labels)):
        kw = dict(styles[i])
        if shapes and shapes[i]:
            kw["shape"] = shapes[i]
        out.append(d.rect(bx, by, bw, bh, t, id=ids[i], **kw))
    if arrows:
        for a, b in zip(out, out[1:]):
            connect(d, a, b, "h" if direction == "h" else "v", color=arrow_color, sw=arrow_sw)
    return out


def cycle(d, labels, cx, cy, rx, ry, w=156, h=60, styles=None, badges=True, start_deg=-90, close=True,
          close_color="secondary", close_dashed=True, bulge=1.22, arrow_color="primary"):
    """Boxes evenly placed on an ellipse with curved arrows between neighbours (clockwise).
    The closing arrow (last -> first) can be styled separately (feedback). Returns (ids, centers)."""
    n = len(labels)
    styles = styles if isinstance(styles, list) else [styles or NODE] * n
    ids, pos = [], []
    for i, t in enumerate(labels):
        a = math.radians(start_deg) + i * 2 * math.pi / n
        x, y = cx + rx * math.cos(a), cy + ry * math.sin(a)
        pos.append((x, y))
        ids.append(d.rect(x - w / 2, y - h / 2, w, h, t, id=f"cyc{i}", **styles[i]))
        if badges:
            badge(d, x - w / 2, y - h / 2, i + 1)
    for i in range(n if close else n - 1):
        j = (i + 1) % n
        (x1, y1), (x2, y2) = pos[i], pos[j]
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        ctrl = (cx + (mx - cx) * bulge, cy + (my - cy) * bulge)   # control point outside the chord
        last = close and i == n - 1
        d.edge([ctrl], src=ids[i], tgt=ids[j], route="curved", color=close_color if last else arrow_color,
               sw="thick", dashed=last and close_dashed)
    return ids, pos


def layers(d, x, y, w, spec, layer_h=92, gap=26, tab_w=150, comp_h=56, comp_gap=40, styles=None,
           flow_arrows=True, last_highlight=True):
    """Stacked architecture layers. spec = [(layer_name, [component labels...]), ...].
    Components in a layer are joined left->right; a down arrow links consecutive layers.
    styles: optional {layer_index: preset}. Returns {(li, ci): id} and the list of layer boxes."""
    ids, boxes_out = {}, []
    for li, (name, comps) in enumerate(spec):
        ly = y + li * (layer_h + gap)
        last = last_highlight and li == len(spec) - 1
        d.rect(x, ly, w, layer_h, fill="secondary" if last else "neutral", fill_opacity="wash", stroke="neutral",
               sw="thin", rounded=6)
        tab = "secondary" if last else "primary"
        d.rect(x, ly, tab_w, layer_h, f"**{name}**", fill=tab, stroke=tab, color="background", size="subheading", rounded=6)
        cb = d.fit_row(x + tab_w + 25, x + w - 25, ly + (layer_h - comp_h) / 2, len(comps), comp_h, gap=comp_gap)
        st = (styles or {}).get(li, NODE)
        for ci, ((bx, by, bw, bh), t) in enumerate(zip(cb, comps)):
            ids[(li, ci)] = d.rect(bx, by, bw, bh, t, id=f"L{li}c{ci}", **st)
        for ci in range(len(comps) - 1):
            connect(d, ids[(li, ci)], ids[(li, ci + 1)])
        if flow_arrows and li < len(spec) - 1:
            mx = cb[len(cb) // 2][0] + cb[len(cb) // 2][2] / 2
            d.arrow([(mx, ly + layer_h + 2), (mx, ly + layer_h + gap - 2)], color="primary", sw="heavy", head_size=5)
        boxes_out.append((x, ly, w, layer_h))
    return ids, boxes_out


def frame(d, x, y, w, h, color="neutral", id=None, label=None):
    """Dashed group frame (no fill) — e.g. around a column of related items; connect arrows to it."""
    fid = d.rect(x, y, w, h, fill="none", stroke=color, sw="thin", dashed=True, rounded=10, id=id)
    if label:
        d.text(f"*{label}*", x + 8, y - 10, anchor="w", size="small", color=color)
    return fid


def bracket(d, x0, x1, y, color="primary", up=False, tick=8, sw="thick"):
    """Horizontal bracket under (or over, up=True) a span; returns its midpoint x."""
    t = -tick if up else tick
    d.line([(x0, y - t), (x0, y), (x1, y), (x1, y - t)], color=color, sw=sw)
    return (x0 + x1) / 2


def spread(centers, width, gap, lo, hi):
    """Shift box centers left->right so boxes of `width` don't overlap and stay inside [lo, hi]."""
    out = []
    for c in centers:
        c = max(c, lo + width / 2)
        if out and c - out[-1] < width + gap:
            c = out[-1] + width + gap
        out.append(c)
    over = (out[-1] + width / 2 - hi) if out else 0
    return [c - max(0, over) for c in out]


def eq(d, latex, x, y, **kw):
    """Shorthand for d.equation (LaTeX label)."""
    return d.equation(latex, x, y, **kw)


def annotated_equation(d, terms, cx, cy, notes_above=(), notes_below=(), size="equation", term_gap=10,
                       box_w=230, box_h=78, top_y=30, bottom_y=320, lo=30, hi=None, bracket_offset=34):
    """Equation split into terms, each its own LaTeX label, with bracketed callouts.
    terms: [(latex, color_role), ...] in reading order.
    notes_above / notes_below: [(term_index, color_role, markup_text), ...].
    Callout boxes are spread so they never overlap. Returns list of (x0, x1) spans per term."""
    hi = hi or d.width - 30
    sz = d.theme.size(size)
    widths = [measure_math(t, sz)[0] * 1.08 + 6 for t, _ in terms]
    total = sum(widths) + term_gap * (len(terms) - 1)
    x = cx - total / 2
    spans = []
    for (t, col), w in zip(terms, widths):
        d.equation(t, x, cy, w=w, h=sz * 1.9, anchor="w", size=size, color=col)
        spans.append((x, x + w)); x += w + term_gap
    for row, up in ((list(notes_above), True), (list(notes_below), False)):
        if not row:
            continue
        mids = [(spans[i][0] + spans[i][1]) / 2 for i, _, _ in row]
        centers = spread(mids, box_w, 24, lo, hi)
        for (i, col, txt), mx, bx in zip(row, mids, centers):
            x0, x1 = spans[i]
            by = cy - bracket_offset if up else cy + bracket_offset
            bracket(d, x0 + 2, x1 - 2, by, col, up=up)
            top = top_y if up else bottom_y
            yconn = top + box_h if up else top
            ym = (by + yconn) / 2
            d.line([(mx, by), (mx, ym), (bx, ym), (bx, yconn)], color=col, sw="thin")
            d.rect(bx - box_w / 2, top, box_w, box_h, txt, fill="background", stroke=col, sw="normal",
                   rounded=True, size="label")
    return spans


def rating_dots(d, cx, cy, n, of=3, r=7, gap=22, color="primary"):
    """n of `of` filled dots centered at (cx, cy) — Harvey-ball style ordinal rating."""
    for k in range(of):
        d.circle(cx + (k - (of - 1) / 2) * gap, cy, r, fill=color if k < n else "background", stroke=color, sw="normal")


def rating_legend(d, x, y, of=3, best="most favourable", worst="least favourable"):
    rating_dots(d, x + 14, y, of, of, r=5, gap=14)
    d.text(best, x + 14 + of * 9 + 10, y, anchor="w", size="small")
    x2 = x + 190
    rating_dots(d, x2 + 14, y, 1, of, r=5, gap=14)
    d.text(worst, x2 + 14 + of * 9 + 10, y, anchor="w", size="small")


def card(d, x, y, w, h, title, intro=None, sections=(), footer=None, header_fill="primary", id=None):
    """Card with a header band, optional italic intro, bullet sections and a tinted footer.
    sections: [(heading, [items], color_role, marker), ...] e.g. ("Strengths", [...], "secondary", "+")."""
    with d.group(id or f"card_{title.split()[0].lower()}") as gid:
        d.rect(x, y, w, h, fill="background", stroke="neutral", sw="thin", rounded=12, shadow=True)
        d.rect(x, y, w, 54, f"**{title}**", fill=header_fill, stroke=header_fill, color="background", rounded=12, size="heading")
        cy = y + 84
        if intro:
            d.text(f"*{intro}*", x + 18, cy, anchor="w", w=w - 36, h=40, wrap=True, size="label")
            cy += 46
        for head, items, col, mark in sections:
            d.text(f"**{head}**", x + 18, cy, anchor="w", size="body", color=col)
            cy += 28
            for it in items:
                d.text(f"{{{col}|**{mark}**}}  {it}", x + 18, cy, anchor="w", size="label")
                cy += 26
            cy += 20
        if footer:
            d.rect(x + 14, y + h - 84, w - 28, 70, footer, fill="secondary", fill_opacity="tint", stroke="none",
                   rounded=8, size="label")
    return gid


def continuum(d, x0, x1, y, left, right, left_eq=None, right_eq=None, marker=None, marker_label=None,
              colors=("neutral", "secondary")):
    """Horizontal gradient bar with end labels (optionally LaTeX) and an optional marker at fraction `marker`."""
    d.rect(x0, y - 8, x1 - x0, 16, fill=colors[0], gradient=colors[1], gradient_dir="east", stroke="none", rounded=8)
    for x, lab, eq in ((x0, left, left_eq), (x1, right, right_eq)):
        if eq:
            d.equation(eq, x, y + 34, size="eq_small", color="primary")
        d.text(lab, x, y + (62 if eq else 30), size="small")
    if marker is not None:
        xb = x0 + marker * (x1 - x0)
        d.shape("triangle_down", xb - 11, y - 36, 22, 18, fill="primary", stroke="primary")
        if marker_label:
            d.text(marker_label, xb, y - 50, size="small", color="primary")


def legend(d, x, y, items, spacing=190, sw=22, sh=16):
    """items: [(preset_dict, label), ...] drawn left->right."""
    for k, (st, lab) in enumerate(items):
        xx = x + k * spacing
        d.rect(xx, y - sh / 2, sw, sh, **{kk: v for kk, v in st.items() if kk not in ("size", "bold", "color")})
        d.text(lab, xx + sw + 8, y, anchor="w", size="label")


def axes(d, ox, oy, x1, y1, xlabel=None, ylabel=None, xticks=(), yticks=(), color="text", wash=True):
    """Qualitative/quantitative axes with arrowheads. ticks: [(position_px, label), ...]."""
    if wash:
        d.rect(ox, y1, x1 - ox, oy - y1, fill="neutral", fill_opacity="wash", stroke="none")
    d.arrow([(ox, oy), (x1 + 20, oy)], color=color, sw="normal")
    d.arrow([(ox, oy), (ox, y1 - 20)], color=color, sw="normal")
    if xlabel:
        d.text(xlabel, (ox + x1) / 2, oy + 48, size="body")
    if ylabel:
        d.text(ylabel, ox - 62, (oy + y1) / 2, rotation=-90, size="body")
    for x, t in xticks:
        d.text(t, x, oy + 18, size="small", color="neutral")
    for y, t in yticks:
        d.text(t, ox - 30, y, size="small", color="neutral")


def table(d, x, y, col_widths, headers, rows, row_h=52, header_h=36, cell=None, zebra=True):
    """Simple table. rows: list of lists of markup strings; cell(d, ri, ci, box) may draw custom content
    (return True to skip the default text). Returns list of row boxes."""
    cx = x
    for w, h in zip(col_widths, headers):
        d.rect(cx, y, w, header_h, f"**{h}**", fill="primary", stroke="background", color="background", size="label")
        cx += w
    out = []
    total = sum(col_widths)
    for ri, row in enumerate(rows):
        ry = y + header_h + ri * row_h
        odd = zebra and ri % 2 == 0
        d.rect(x, ry, total, row_h, fill="secondary" if odd else "background", fill_opacity="wash" if odd else None,
               stroke="neutral", sw="thin")
        cx = x
        for ci, (w, val) in enumerate(zip(col_widths, row)):
            box = (cx, ry, w, row_h)
            if not (cell and cell(d, ri, ci, box)) and val:
                d.text(val, cx + 14, ry + row_h / 2, anchor="w", size="body")
            cx += w
        out.append((x, ry, total, row_h))
    return out



# ================================================================================================
# Infographic components (added after a 30-figure thesis batch: users preferred icons, headline
# numbers and short labels over text cards). All are drawn from plain primitives, so draw.io and the
# previewer render them identically. Sizes assume the print_780 theme (label = 16 px).

def kpi_tile(d, x, y, w, h, big, label, sub=None, hue="secondary", id=None):
    """Headline-result tile: big number (size 'kpi', bold, in `hue`) over a bold label and an optional
    'from -> to' line. Use 2-4 in a row for the results a figure exists to report."""
    d.rect(x, y, w, h, id=id, fill=hue, fill_opacity="wash", stroke="none", rounded=8)
    d.text(f"**{big}**", x + w / 2, y + h * 0.31, size="kpi", color=hue)
    d.text(f"**{label}**" + (f"\n{sub}" if sub else ""), x + w / 2, y + h * 0.71, size="label")
    return (x, y, w, h)


def bar_rows(d, x, y, rows, label_w=96, bar_w=220, row_h=26, value_fmt="{:.1%}", hue="primary",
             highlight=None, track=True, value_w=60):
    """Horizontal bars with a label column and right-aligned values: rows = [(label, value 0..1)].
    `highlight` = index drawn in `secondary`. Returns the y after the last row."""
    for i, (lab, v) in enumerate(rows):
        yy = y + i * row_h
        d.text(lab, x, yy, anchor="w", size="label")
        if track:
            d.rect(x + label_w, yy - 8, bar_w, 16, fill="neutral", fill_opacity="tint", stroke="none", rounded=3)
        d.rect(x + label_w, yy - 8, max(2, bar_w * v), 16, fill="secondary" if i == highlight else hue,
               stroke="none", rounded=3)
        d.text(value_fmt.format(v), x + label_w + bar_w + value_w, yy, anchor="e", size="label")
    return y + len(rows) * row_h


def dot_plot(d, x0, x1, y, rows, lo, hi, ticks=(), label_x=None, highlight=None, right_col=None,
             row_h=30, marks=(("primary", True), ("primary", False))):
    """Close values on a zoomed axis (e.g. accuracies 85-100 %): rows = [(name, v1, v2[, right_text])].
    v1 = filled dot, v2 = hollow dot, joined by a grey bar; the axis range is printed as ticks so the
    zoom is honest. `right_col` = x of an extra text column (e.g. latency)."""
    X = lambda v: x0 + (v - lo) / (hi - lo) * (x1 - x0)
    lx = label_x if label_x is not None else x0 - 14
    for r, row in enumerate(rows):
        nm, a, b = row[:3]; yy = y + r * row_h; hi_r = r == highlight
        d.text(f"**{nm}**" if hi_r else nm, lx, yy, anchor="e", size="label")
        d.line([(x0, yy), (x1, yy)], color="neutral", sw="hairline", dashed=True)
        d.line([(X(min(a, b)), yy), (X(max(a, b)), yy)], color="neutral", sw="thick")
        d.dot(X(a), yy, r=6, fill=marks[0][0])
        d.dot(X(b), yy, r=6, fill="background", stroke=marks[1][0], sw="thick")
        if right_col is not None and len(row) > 3:
            d.text(f"**{row[3]}**" if hi_r else row[3], right_col, yy, size="label")
    ay = y + len(rows) * row_h - 8
    for t in ticks:
        d.text(f"{t:g}%" if hi > 1 else f"{t:g}", X(t), ay, size="label")
    return ay


def icon(d, kind, cx, cy, col="primary", s=1.0, fill="background"):
    """Small pictograms from primitives (~40-50 px at s=1), for infographic tiles and step circles.
    kinds: page, pages, book, person, funnel, snow (frozen), globe, xmark, db (database stack),
    magnifier, table, image, clipboard, warning. Draw white-on-navy by passing col="background"."""
    k = s
    def ln(pts, sw="normal"):
        d.line([(cx + a * k, cy + b * k) for a, b in pts], color=col, sw=sw)
    if kind in ("page", "pages"):
        offs = [(6, 6), (0, 0), (-6, -6)] if kind == "pages" else [(0, 0)]
        for ox, oy in offs:
            d.rect(cx + (ox - 17) * k, cy + (oy - 22) * k, 34 * k, 44 * k, fill=fill, stroke=col, sw="normal", rounded=3)
        for i in range(3):
            ln([(-10 - 6 * (kind == "pages"), -10 + 9 * i - 6 * (kind == "pages")),
                (10 - 6 * (kind == "pages"), -10 + 9 * i - 6 * (kind == "pages"))])
    elif kind == "book":
        for sx in (-1, 1):
            d.rect(cx + (-22 if sx < 0 else 1) * k, cy - 17 * k, 21 * k, 34 * k, fill=col, fill_opacity="soft",
                   stroke=col, sw="normal", rounded=2)
        for i in range(3):
            ln([(-17, -8 + 8 * i), (-5, -8 + 8 * i)], "thin"); ln([(5, -8 + 8 * i), (17, -8 + 8 * i)], "thin")
    elif kind == "person":
        d.rect(cx - 7 * k, cy - 18 * k, 14 * k, 14 * k, shape="ellipse", fill=col, stroke="none")
        d.rect(cx - 13 * k, cy - 1 * k, 26 * k, 18 * k, fill=col, stroke="none", rounded=int(9 * k))
    elif kind == "funnel":
        ln([(-20, -14), (20, -14)], "thick"); ln([(-20, -14), (-4, 4), (-4, 16)], "thick"); ln([(20, -14), (4, 4), (4, 16)], "thick")
    elif kind == "snow":
        for a in (0, 60, 120):
            r = math.radians(a); ln([(-16 * math.cos(r), -16 * math.sin(r)), (16 * math.cos(r), 16 * math.sin(r))], "thick")
    elif kind == "globe":
        d.rect(cx - 18 * k, cy - 18 * k, 36 * k, 36 * k, shape="ellipse", fill="none", stroke=col, sw="normal")
        d.rect(cx - 8 * k, cy - 18 * k, 16 * k, 36 * k, shape="ellipse", fill="none", stroke=col, sw="thin")
        ln([(-18, 0), (18, 0)], "thin")
    elif kind == "xmark":
        ln([(-14, -14), (14, 14)], "thick"); ln([(-14, 14), (14, -14)], "thick")
    elif kind == "db":
        d.rect(cx - 30 * k, cy - 18 * k, 60 * k, 52 * k, fill=col, stroke="none")
        for yy in (-18, 0, 18):
            d.rect(cx - 30 * k, cy + (yy - 8) * k, 60 * k, 16 * k, shape="ellipse", fill=col, stroke="background", sw="normal")
        d.rect(cx - 30 * k, cy + 26 * k, 60 * k, 16 * k, shape="ellipse", fill=col, stroke=col, sw="normal")
    elif kind == "magnifier":
        d.rect(cx - 14 * k, cy - 16 * k, 26 * k, 26 * k, shape="ellipse", fill=fill, stroke=col, sw="thick")
        ln([(8, 8), (18, 20)], "heavy")
    elif kind == "table":
        for r in range(3):
            for c in range(3):
                d.rect(cx + (-21 + 14 * c) * k, cy + (-18 + 12 * r) * k, 14 * k, 12 * k, fill=fill, stroke=col, sw="thin")
    elif kind == "image":
        d.rect(cx - 22 * k, cy - 18 * k, 44 * k, 34 * k, fill=fill, stroke=col, sw="normal", rounded=3)
        ln([(-18, 12), (-4, -4), (6, 6), (12, 0), (18, 12)]); d.dot(cx + 10 * k, cy - 10 * k, r=3 * k, fill=col)
    elif kind == "clipboard":
        d.rect(cx - 17 * k, cy - 20 * k, 34 * k, 44 * k, fill=col, fill_opacity="soft", stroke=col, sw="normal", rounded=3)
        d.rect(cx - 9 * k, cy - 26 * k, 18 * k, 10 * k, fill=col, stroke="none", rounded=2)
        for i in range(3):
            ln([(-11, -6 + 8 * i), (11, -6 + 8 * i)])
    elif kind == "warning":
        ln([(0, -14), (14, 12), (-14, 12), (0, -14)], "thick"); ln([(0, -5), (0, 4)], "thick")
    else:
        d.pictogram(kind, cx, cy, 44 * s, color=col)      # any name of the shared set (pictograms.py)


# ================================================================================================
# Pictogram components: 290+ line pictograms from one set (pictograms.py), so a whole paper, poster and
# video share the same drawings. d.pictogram(name, cx, cy, size) places one; these arrange several.

def picto_tile(d, x, y, w, h, name, label, sub=None, hue="secondary", size=None, id=None):
    """Tinted tile: pictogram over a bold label and an optional small line."""
    s = size or min(w * 0.42, h * 0.44)
    d.rect(x, y, w, h, id=id, fill=hue, fill_opacity="wash", stroke="none", rounded=True)
    d.pictogram(name, x + w / 2, y + h * (0.34 if sub else 0.38), s, color=hue)
    d.text(f"**{label}**", x + w / 2, y + h * (0.68 if sub else 0.8), size="label")
    if sub:
        d.text(sub, x + w / 2, y + h * 0.86, size="small", color="neutral")
    return (x, y, w, h)


def picto_flow(d, x0, x1, y, steps, r=28, hue="primary", highlight=None, numbered=False):
    """Pictograms in circles on a track, evenly from x0 to x1. steps: [(pictogram, label[, sub])].
    highlight: index drawn in 'secondary'. Returns the circle ids (attach edges to them)."""
    n = len(steps); ids = []
    X = [x0 + (x1 - x0) * i / max(1, n - 1) for i in range(n)]
    for i, (name, label, *sub) in enumerate(steps):
        c = "secondary" if i == highlight else hue
        ids.append(d.circle(X[i], y, r, fill=c, stroke="none", id=f"flow_{name}"))
        d.pictogram(name, X[i], y, r * 1.05, color="background")
        d.text(f"**{i + 1}  {label}**" if numbered else f"**{label}**", X[i], y + r + 18, size="label")
        if sub and sub[0]:
            d.text(sub[0], X[i], y + r + 37, size="small", color="neutral")
    for a, b in zip(ids, ids[1:]):
        d.edge([], src=a, tgt=b, exit=(1, 0.5), entry=(0, 0.5), color=hue, sw="thick", head_size=6)
    return ids


def isotype(d, x, y, name, k, n, *, cols=10, size=26, gap=6, on="secondary", off="neutral", solid=False):
    """'k of n' as pictograms (an isotype chart): the first k in colour, the rest pale. solid: filled shapes. Returns its height."""
    for i in range(n):
        cx, cy = x + (i % cols) * (size + gap) + size / 2, y + (i // cols) * (size + gap) + size / 2
        d.pictogram(name, cx, cy, size, color=on if i < k else off, opacity=None if i < k else 45,
                    fill=(on if i < k else off) if solid else "none")
    return -(-n // cols) * (size + gap) - gap


def token_row(d, x, y, tokens, marks=None, h=30, gap=8, size="label", max_w=None):
    """Words as chips, left to right (wraps at max_w). marks: {token or index: hue}. Returns [(x, y, w, h)]."""
    marks, out, cx, cy = marks or {}, [], x, y
    px = d.theme.size(size)
    for i, t in enumerate(tokens):
        w = max(h, round(len(t) * px * 0.56 + 20))
        if max_w and cx + w > x + max_w:
            cx, cy = x, cy + h + gap
        hue = marks.get(i, marks.get(t))
        d.rect(cx, cy, w, h, t, fill=hue or "background", fill_opacity="tint" if hue else None,
               stroke=hue or "neutral", sw="normal", rounded=h / 2, size=size, bold=bool(hue))
        out.append((cx, cy, w, h)); cx += w + gap
    return out
'''

# ================================================================================================
FILES['scripts/finalize.py'] = r'''#!/usr/bin/env python3
"""
finalize.py — keep the prototype the user picked.

    python finalize.py PASSAGE_DIR --pick v2 [--name rag_pipeline] [--clean]

Copies <pick>_<style>.drawio/.png to <name>.drawio/.png in the same folder (default name: the
passage folder name, or "figure" for a flat folder named *_figures), writes CHOSEN.md with the
draft caption and inferred-content list, and with --clean deletes the other prototypes'
.drawio/.png files (the _work/ snapshots are kept for regeneration).
"""
from __future__ import annotations

import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):
    _sys.stdout.reconfigure(encoding="utf-8")
import argparse
import glob
import importlib.util
import os
import re
import shutil
import sys

sys.dont_write_bytecode = True


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("passage_dir"); ap.add_argument("--pick", required=True)
    ap.add_argument("--name"); ap.add_argument("--clean", action="store_true")
    a = ap.parse_args()
    pdir = os.path.abspath(a.passage_dir)
    src = sorted(glob.glob(os.path.join(pdir, f"{a.pick}_*.drawio")))
    if not src:
        raise SystemExit(f"no {a.pick}_*.drawio in {pdir} (run prototype.py first)")
    folder = os.path.basename(pdir)
    name = a.name or re.sub(r"^p\d+_", "", folder.replace("_figures", "")) or "figure"
    dst = os.path.join(pdir, name + ".drawio")
    shutil.copy(src[0], dst)
    png = src[0][:-7] + ".png"
    if os.path.exists(png):
        shutil.copy(png, dst[:-7] + ".png")
    caption, inferred = "", []
    bp = os.path.join(pdir, "build.py")
    if os.path.exists(bp):
        try:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            spec = importlib.util.spec_from_file_location("b", bp); m = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m)
            v = next((v for v in m.VARIANTS if v["key"] == a.pick), {})
            caption = v.get("caption", "")
            inferred = [x for x in getattr(m, "INFERRED", []) if x.lower().startswith(a.pick + ":") or ":" not in x[:4]]
        except Exception:
            pass
    open(os.path.join(pdir, "CHOSEN.md"), "w", encoding="utf-8").write(
        f"# Chosen figure\n\n- prototype: `{os.path.basename(src[0])}`\n- final: `{os.path.basename(dst)}`\n"
        f"- draft caption: {caption or '—'}\n- inferred content: {'; '.join(inferred) or 'none'}\n")
    if a.clean:
        for f in glob.glob(os.path.join(pdir, "v[0-9]_*.drawio")) + glob.glob(os.path.join(pdir, "v[0-9]_*.png")):
            os.remove(f)
    print("final:", dst)


if __name__ == "__main__":
    main()
'''

# ================================================================================================
FILES['scripts/inspect_image.py'] = r'''#!/usr/bin/env python3
"""
inspect_image.py — measure a source figure before rebuilding it in draw.io.

Subcommands (all coordinates are SOURCE pixels):
  info    SRC                         size, background color, a few dominant colors
  grid    SRC [--step 50] [-o]        coordinate grid overlay (labels every major line)
  zoom    SRC --box X0 Y0 X1 Y1 [--factor 3] [--step 10] [-o]
                                      magnified crop with a fine grid labeled in source coords
  palette SRC [-k 8] [--theme T]      dominant colors (k-means) + swatch; maps to theme roles if given
  boxes   SRC [--min-area 150] [-o]   connected components / rectangles -> JSON + numbered overlay
  ocr     SRC [--upscale 2] [-o]      text lines with bounding boxes + estimated font px (tesseract)
  lines   SRC [--min-len 60]          long straight lines (axes, dividers, borders), needs OpenCV
  all     SRC --out-dir DIR           run everything, write DIR/summary.md (start here)

Typical use:
  python inspect_image.py all images/fig.png --out-dir images/fig_drawio_work/inspect
  python inspect_image.py zoom images/fig.png --box 40 180 200 330 --factor 4
"""
from __future__ import annotations

import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):
    _sys.stdout.reconfigure(encoding="utf-8")
import argparse
import json
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from drawio_kit import Theme, find_font_file, measure_line  # noqa: E402


def load(src):
    return Image.open(src).convert("RGB")


def hexc(rgb):
    return "#%02x%02x%02x" % tuple(int(v) for v in rgb[:3])


def _font(px):
    p = find_font_file("Helvetica")
    return ImageFont.truetype(p, max(8, int(px))) if p else ImageFont.load_default()


def background_color(im):
    a = np.asarray(im).reshape(-1, 3)
    border = np.concatenate([np.asarray(im)[0], np.asarray(im)[-1], np.asarray(im)[:, 0], np.asarray(im)[:, -1]])
    q = (border // 8).astype(np.int32)
    keys, counts = np.unique(q[:, 0] * 10000 + q[:, 1] * 100 + q[:, 2], return_counts=True)
    k = keys[counts.argmax()]
    sel = border[(q[:, 0] * 10000 + q[:, 1] * 100 + q[:, 2]) == k]
    return tuple(int(v) for v in np.median(sel, axis=0))


# ------------------------------------------------------------------ grid / zoom
def cmd_grid(src, step=50, out=None):
    im = load(src)
    W, H = im.size
    ov = im.copy()
    d = ImageDraw.Draw(ov, "RGBA")
    f = _font(max(10, min(W, H) / 70))
    for x in range(0, W, step):
        major = (x // step) % 2 == 0
        d.line([(x, 0), (x, H)], fill=(255, 0, 0, 110 if major else 55), width=1)
        if major:
            d.text((x + 2, 2), str(x), fill=(200, 0, 0, 255), font=f)
            d.text((x + 2, H - f.size - 4), str(x), fill=(200, 0, 0, 255), font=f)
    for y in range(0, H, step):
        major = (y // step) % 2 == 0
        d.line([(0, y), (W, y)], fill=(0, 0, 255, 110 if major else 55), width=1)
        if major:
            d.text((2, y + 1), str(y), fill=(0, 0, 200, 255), font=f)
            d.text((W - 4 * f.size, y + 1), str(y), fill=(0, 0, 200, 255), font=f)
    out = out or os.path.splitext(src)[0] + f".grid{step}.png"
    ov.save(out)
    print("wrote", out)
    return out


def cmd_zoom(src, box, factor=3, step=10, out=None):
    im = load(src)
    x0, y0, x1, y1 = [int(v) for v in box]
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(im.width, x1), min(im.height, y1)
    crop = im.crop((x0, y0, x1, y1)).resize(((x1 - x0) * factor, (y1 - y0) * factor), Image.NEAREST)
    margin = 34
    canvas = Image.new("RGB", (crop.width + margin, crop.height + margin), "white")
    canvas.paste(crop, (margin, margin))
    d = ImageDraw.Draw(canvas, "RGBA")
    f = _font(11)
    start_x = (x0 // step + (x0 % step > 0)) * step
    for x in range(start_x, x1 + 1, step):
        X = margin + (x - x0) * factor
        major = x % (step * 5) == 0
        d.line([(X, margin), (X, canvas.height)], fill=(255, 0, 0, 140 if major else 60))
        if major or step * factor >= 40:
            d.text((X + 1, 2), str(x), fill=(200, 0, 0), font=f)
    start_y = (y0 // step + (y0 % step > 0)) * step
    for y in range(start_y, y1 + 1, step):
        Y = margin + (y - y0) * factor
        major = y % (step * 5) == 0
        d.line([(margin, Y), (canvas.width, Y)], fill=(0, 0, 255, 140 if major else 60))
        if major or step * factor >= 40:
            d.text((1, Y + 1), str(y), fill=(0, 0, 200), font=f)
    out = out or os.path.splitext(src)[0] + f".zoom_{x0}_{y0}_{x1}_{y1}.png"
    canvas.save(out)
    print("wrote", out)
    return out


# ------------------------------------------------------------------ palette
def _srgb_to_lab(rgb):
    c = np.asarray(rgb, dtype=float) / 255.0
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    M = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
    xyz = c @ M.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def kmeans(X, k, iters=25, seed=0):
    rng = np.random.default_rng(seed)
    C = X[rng.choice(len(X), size=min(k, len(X)), replace=False)].astype(float)
    for _ in range(iters):
        d = ((X[:, None, :] - C[None]) ** 2).sum(-1)
        lab = d.argmin(1)
        newC = np.array([X[lab == i].mean(0) if (lab == i).any() else C[i] for i in range(len(C))])
        if np.allclose(newC, C, atol=0.5):
            break
        C = newC
    return C, lab


def cmd_palette(src, k=8, theme=None, out=None, quiet=False, write=True):
    im = load(src)
    im.thumbnail((400, 400))
    X = np.asarray(im).reshape(-1, 3).astype(float)
    bg = np.array(background_color(im))
    C, lab = kmeans(X, k)
    counts = np.bincount(lab, minlength=len(C))
    order = counts.argsort()[::-1]
    rows = []
    for i in order:
        rgb = C[i]
        mx, mn = rgb.max(), rgb.min()
        sat = 0 if mx == 0 else (mx - mn) / mx
        rows.append(dict(hex=hexc(rgb), share=round(float(counts[i] / counts.sum()), 4),
                         lightness=round(float(_srgb_to_lab(rgb)[0]), 1), saturation=round(float(sat), 2),
                         is_background=bool(np.abs(rgb - bg).max() < 18)))
    th = Theme.load(theme) if theme else None
    if th:
        names = list(th.colors)
        T = _srgb_to_lab(np.array([[int(th.colors[n][j:j + 2], 16) for j in (1, 3, 5)] for n in names]))
        for r in rows:
            L = _srgb_to_lab(np.array([int(r["hex"][j:j + 2], 16) for j in (1, 3, 5)]))
            dist = np.sqrt(((T - L) ** 2).sum(-1))
            r["nearest_role"], r["delta_e"] = names[int(dist.argmin())], round(float(dist.min()), 1)
    # swatch
    sw = Image.new("RGB", (520, 34 * len(rows) + 10), "white")
    d = ImageDraw.Draw(sw)
    f = _font(14)
    for j, r in enumerate(rows):
        d.rectangle([10, 8 + 34 * j, 60, 36 + 34 * j], fill=r["hex"], outline="black")
        txt = f'{r["hex"]}  {100 * r["share"]:5.1f}%  L={r["lightness"]:5.1f}  sat={r["saturation"]:.2f}'
        if "nearest_role" in r:
            txt += f'  ~{r["nearest_role"]} (dE {r["delta_e"]})'
        if r["is_background"]:
            txt += "  [bg]"
        d.text((70, 14 + 34 * j), txt, fill="black", font=f)
    out = out or os.path.splitext(src)[0] + ".palette.png"
    if write:
        sw.save(out)
    if not quiet:
        print(f"background ~ {hexc(bg)}")
        for r in rows:
            print(" ", r)
        if write:
            print("wrote", out)
    return dict(background=hexc(bg), colors=rows, swatch=out if write else None)


# ------------------------------------------------------------------ components
def _label(mask):
    try:
        from scipy import ndimage
        lab, n = ndimage.label(mask)
        return lab, n
    except ImportError:
        pass
    try:
        import cv2
        n, lab = cv2.connectedComponents(mask.astype(np.uint8), connectivity=8)
        return lab, n - 1
    except ImportError:
        raise SystemExit("boxes needs scipy or opencv-python")


def cmd_boxes(src, min_area=150, thresh=40, out=None, quiet=False):
    """Components that differ from the background. Classifies each as filled box / outline / text-ish / mark."""
    im = load(src)
    a = np.asarray(im).astype(int)
    bg = np.array(background_color(im))
    diff = np.abs(a - bg).max(-1)
    mask = diff > thresh
    lab, n = _label(mask)
    comps = []
    if n:
        try:
            from scipy import ndimage
            slices = ndimage.find_objects(lab)
        except ImportError:
            slices = []
            for i in range(1, n + 1):
                ys, xs = np.nonzero(lab == i)
                slices.append((slice(ys.min(), ys.max() + 1), slice(xs.min(), xs.max() + 1)) if len(ys) else None)
        for i, sl in enumerate(slices, start=1):
            if sl is None:
                continue
            ys, xs = sl
            h, w = ys.stop - ys.start, xs.stop - xs.start
            region = lab[sl] == i
            area = int(region.sum())
            if w * h < min_area:
                continue
            fill_ratio = area / float(w * h)
            px = a[sl][region]
            med = np.median(px, axis=0)
            kind = ("filled box" if fill_ratio > 0.85 and min(w, h) > 12 else
                    "outline/frame" if fill_ratio < 0.25 and min(w, h) > 20 else
                    "line" if min(w, h) <= 4 else
                    "glyph/text-ish" if max(w, h) < 40 else "mark/shape")
            comps.append(dict(id=len(comps), bbox=[int(xs.start), int(ys.start), int(xs.stop), int(ys.stop)],
                              w=int(w), h=int(h), area=area, fill_ratio=round(fill_ratio, 2),
                              color=hexc(med), kind=kind))
    comps.sort(key=lambda c: -c["w"] * c["h"])
    for j, c in enumerate(comps):
        c["id"] = j
    ov = im.copy()
    d = ImageDraw.Draw(ov, "RGBA")
    f = _font(12)
    for c in comps[:300]:
        if c["kind"] == "glyph/text-ish":
            continue
        x0, y0, x1, y1 = c["bbox"]
        col = {"filled box": (0, 160, 0, 200), "outline/frame": (220, 0, 0, 200), "line": (0, 0, 220, 200)}.get(c["kind"], (200, 120, 0, 200))
        d.rectangle([x0, y0, x1, y1], outline=col, width=2)
        d.text((x0 + 2, y0 + 1), str(c["id"]), fill=col, font=f)
    out = out or os.path.splitext(src)[0] + ".boxes.png"
    ov.save(out)
    js = os.path.splitext(out)[0] + ".json"
    json.dump(dict(background=hexc(bg), components=comps), open(js, "w"), indent=1)
    if not quiet:
        print(f"{len(comps)} components (background {hexc(bg)}); wrote {out} and {js}")
        for c in comps[:40]:
            if c["kind"] != "glyph/text-ish":
                print(" ", c)
    return comps, out, js


def cmd_lines(src, min_len=60, quiet=False):
    try:
        import cv2
    except ImportError:
        print("lines needs opencv-python; skipping")
        return []
    g = cv2.cvtColor(np.asarray(load(src)), cv2.COLOR_RGB2GRAY)
    edges = cv2.Canny(g, 50, 150)
    L = cv2.HoughLinesP(edges, 1, np.pi / 180, threshold=60, minLineLength=min_len, maxLineGap=4)
    out = []
    for l in (L if L is not None else []):
        x1, y1, x2, y2 = map(int, l[0])
        ang = math.degrees(math.atan2(y2 - y1, x2 - x1)) % 180
        kind = "horizontal" if ang < 2 or ang > 178 else "vertical" if abs(ang - 90) < 2 else "diagonal"
        out.append(dict(p1=[x1, y1], p2=[x2, y2], length=round(math.dist((x1, y1), (x2, y2))), kind=kind))
    out.sort(key=lambda r: -r["length"])
    if not quiet:
        for r in out[:40]:
            print(" ", r)
    return out


# ------------------------------------------------------------------ OCR
def cmd_ocr(src, upscale=2, out=None, quiet=False, psm=11, family="Helvetica"):
    try:
        import pytesseract
    except ImportError:
        print("ocr needs pytesseract + tesseract; skipping (read the text visually instead)")
        return []
    im = load(src)
    big = im.resize((im.width * upscale, im.height * upscale), Image.LANCZOS)
    data = pytesseract.image_to_data(big, config=f"--psm {psm}", output_type=pytesseract.Output.DICT)
    words = []
    for i, t in enumerate(data["text"]):
        if t.strip() and float(data["conf"][i]) > 30:
            words.append(dict(text=t, x=data["left"][i] / upscale, y=data["top"][i] / upscale,
                              w=data["width"][i] / upscale, h=data["height"][i] / upscale,
                              key=(data["block_num"][i], data["par_num"][i], data["line_num"][i])))
    # Also run inverted pass for white/light text on dark backgrounds
    try:
        from PIL import ImageOps
        inv = ImageOps.invert(big.convert("L"))
        data_inv = pytesseract.image_to_data(inv, config=f"--psm {psm}", output_type=pytesseract.Output.DICT)
        for i, t in enumerate(data_inv["text"]):
            if t.strip() and float(data_inv["conf"][i]) > 30:
                ix = data_inv["left"][i] / upscale
                iy = data_inv["top"][i] / upscale
                iw = data_inv["width"][i] / upscale
                ih = data_inv["height"][i] / upscale
                overlap = any(abs(ix - w["x"]) < max(iw, w["w"]) * 0.7 and abs(iy - w["y"]) < max(ih, w["h"]) * 0.7 for w in words)
                if not overlap:
                    words.append(dict(text=t, x=ix, y=iy, w=iw, h=ih,
                                      key=(100 + data_inv["block_num"][i], data_inv["par_num"][i], data_inv["line_num"][i])))
    except Exception:
        pass
    # group by tesseract line, then merge horizontally adjacent words at the same baseline
    lines = {}
    for w in words:
        lines.setdefault(w["key"], []).append(w)
    rows = []
    for ws in lines.values():
        ws.sort(key=lambda w: w["x"])
        cur = [ws[0]]
        for w in ws[1:]:
            prev = cur[-1]
            if w["x"] - (prev["x"] + prev["w"]) < 1.2 * max(prev["h"], w["h"]) and abs(w["y"] - prev["y"]) < 0.6 * prev["h"]:
                cur.append(w)
            else:
                rows.append(cur); cur = [w]
        rows.append(cur)
    res = []
    for r in rows:
        x0 = min(w["x"] for w in r); y0 = min(w["y"] for w in r)
        x1 = max(w["x"] + w["w"] for w in r); y1 = max(w["y"] + w["h"] for w in r)
        text = " ".join(w["text"] for w in r)
        has_desc = any(ch in text for ch in "gjpqy(),;")
        caps = text.upper() == text
        est = (y1 - y0) / (1.04 if has_desc else 0.74 if caps else 0.84)   # calibrated on Helvetica/Arial
        # width-based estimate (more robust when OCR text is right): size where measured width == bbox width
        w100 = measure_line([dict(text=text)], family, 100) or 1
        b100 = measure_line([dict(text=text, bold=True)], family, 100) or 1
        res.append(dict(text=text, bbox=[round(x0), round(y0), round(x1), round(y1)],
                        center=[round((x0 + x1) / 2), round((y0 + y1) / 2)], est_font_px=round(est, 1),
                        est_px_if_regular=round(100 * (x1 - x0) / w100, 1),
                        est_px_if_bold=round(100 * (x1 - x0) / b100, 1)))
    res.sort(key=lambda r: (r["bbox"][1] // 8, r["bbox"][0]))
    ov = im.copy()
    d = ImageDraw.Draw(ov, "RGBA")
    f = _font(10)
    for j, r in enumerate(res):
        d.rectangle(r["bbox"], outline=(255, 0, 255, 200), width=1)
        d.text((r["bbox"][0], r["bbox"][3]), f"{j}:{r['est_font_px']:.0f}", fill=(200, 0, 200), font=f)
    out = out or os.path.splitext(src)[0] + ".ocr.png"
    ov.save(out)
    js = os.path.splitext(out)[0] + ".json"
    json.dump(res, open(js, "w"), indent=1)
    if not quiet:
        for j, r in enumerate(res):
            print(f"  [{j}] {r['bbox']} ~{r['est_font_px']}px (width fit: {r['est_px_if_regular']} reg / {r['est_px_if_bold']} bold)  {r['text']}")
        print("wrote", out, js)
    return res


# ------------------------------------------------------------------ all
def cmd_all(src, out_dir, theme=None, step=None):
    os.makedirs(out_dir, exist_ok=True)
    im = load(src)
    W, H = im.size
    step = step or (25 if max(W, H) <= 700 else 50 if max(W, H) <= 1600 else 100)
    stem = os.path.join(out_dir, "source")
    im.save(stem + ".png")
    grid = cmd_grid(stem + ".png", step, stem + f".grid{step}.png")
    fine = cmd_grid(stem + ".png", max(10, step // 2), stem + f".grid{max(10, step // 2)}.png")
    pal = cmd_palette(stem + ".png", 10, theme, stem + ".palette.png", quiet=True)
    comps, boxes_png, boxes_js = cmd_boxes(stem + ".png", out=stem + ".boxes.png", quiet=True)
    ocr = cmd_ocr(stem + ".png", out=stem + ".ocr.png", quiet=True)
    lines = cmd_lines(stem + ".png", quiet=True)
    md = [f"# Inspection summary for `{src}`", "",
          f"- size: **{W} x {H}** px, background ~ `{pal['background']}`",
          f"- grids: `{os.path.basename(grid)}` (step {step}), `{os.path.basename(fine)}`",
          f"- palette swatch: `{os.path.basename(pal['swatch'])}`  |  boxes: `{os.path.basename(boxes_png)}`"
          f"  |  OCR: `source.ocr.png`", "",
          "## Palette (largest share first)", "", "| hex | share | L | sat | note |", "|---|---|---|---|---|"]
    for c in pal["colors"]:
        note = ("background" if c["is_background"] else "") + (f" ~{c['nearest_role']} dE={c['delta_e']}" if "nearest_role" in c else "")
        md.append(f"| `{c['hex']}` | {100 * c['share']:.1f}% | {c['lightness']} | {c['saturation']} | {note} |")
    md += ["", "## Large components (candidate boxes/panels/lines)", "", "| id | bbox x0,y0,x1,y1 | w x h | kind | color |", "|---|---|---|---|---|"]
    for c in [c for c in comps if c["kind"] != "glyph/text-ish"][:60]:
        md.append(f"| {c['id']} | {c['bbox']} | {c['w']}x{c['h']} | {c['kind']} | `{c['color']}` |")
    if lines:
        md += ["", "## Long straight lines", ""] + [f"- {l['kind']} {l['p1']} -> {l['p2']} (len {l['length']})" for l in lines[:30]]
    if ocr:
        sizes = sorted({round(r["est_font_px"]) for r in ocr})
        md += ["", f"## OCR text lines (est. font px; distinct ~ {sizes})", "",
               "| # | bbox | center | ~px (height) | px if regular / bold (width fit) | text |", "|---|---|---|---|---|---|"]
        for j, r in enumerate(ocr):
            md.append(f"| {j} | {r['bbox']} | {r['center']} | {r['est_font_px']} | {r['est_px_if_regular']} / {r['est_px_if_bold']} | {r['text'].replace('|', '/')} |")
        md += ["", "> OCR can misread; always confirm text visually. Prefer the width-fit size when the OCR text is",
               "> correct (pick the regular or bold column by looking); the height estimate is +/-15%."]
    else:
        md += ["", "_OCR unavailable — transcribe text by viewing the image._"]
    path = os.path.join(out_dir, "summary.md")
    open(path, "w").write("\n".join(md) + "\n")
    print("wrote", path)
    return path


def cmd_probe(src, box, ascii_map=True):
    """Deep inspect a region (x0, y0, x1, y1): dominant colors, shapes, text, and ASCII map."""
    im = load(src)
    x0, y0, x1, y1 = [int(v) for v in box]
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(im.width, x1), min(im.height, y1)
    crop = im.crop((x0, y0, x1, y1))
    arr = np.asarray(crop)
    h, w = arr.shape[:2]
    print(f"=== Probe region [{x0}, {y0}, {x1}, {y1}] ({w}x{h} px) ===")

    # 1. Colors
    pixels = arr.reshape(-1, 3)
    u_colors, counts = np.unique(pixels, axis=0, return_counts=True)
    idx = np.argsort(-counts)
    print("Top colors (RGB):")
    for i in range(min(5, len(idx))):
        c = u_colors[idx[i]]
        print(f"  #{c[0]:02x}{c[1]:02x}{c[2]:02x} ({c}): {counts[idx[i]]} px ({counts[idx[i]]/(w*h)*100:.1f}%)")

    # 2. Text in this box (normal and inverted)
    try:
        import pytesseract
        from PIL import ImageOps
        txt_norm = pytesseract.image_to_string(crop).strip()
        txt_inv = pytesseract.image_to_string(ImageOps.invert(crop.convert("L"))).strip()
        if txt_norm:
            print(f"Text (normal): '{txt_norm}'")
        if txt_inv and txt_inv != txt_norm:
            print(f"Text (inverted): '{txt_inv}'")
    except Exception:
        pass

    # 3. Geometric features (OpenCV if available)
    try:
        import cv2
        gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
        circles = cv2.HoughCircles(gray, cv2.HOUGH_GRADIENT, 1, 10, param1=50, param2=20, minRadius=5, maxRadius=max(w, h))
        if circles is not None:
            print(f"Circles detected: {len(circles[0])}")
            for c in circles[0][:5]:
                print(f"  circle: center=({c[0]+x0:.1f}, {c[1]+y0:.1f}), r={c[2]:.1f}")
        edges = cv2.Canny(gray, 50, 150)
        lines = cv2.HoughLinesP(edges, 1, np.pi/180, 15, minLineLength=15, maxLineGap=4)
        if lines is not None:
            print(f"Lines detected: {len(lines)}")
            for l in lines[:5]:
                lx1, ly1, lx2, ly2 = l[0]
                print(f"  line: ({lx1+x0}, {ly1+y0}) -> ({lx2+x0}, {ly2+y0}) len={math.hypot(lx2-lx1, ly2-ly1):.1f}")
    except Exception:
        pass

    # 4. ASCII Density Map
    if ascii_map:
        grid_h = min(25, max(5, h // 2))
        grid_w = min(60, max(10, w // 2))
        small = crop.convert("L").resize((grid_w, grid_h), Image.BILINEAR)
        sm_arr = np.asarray(small)
        print("ASCII density map:")
        for r in range(grid_h):
            line = "".join("#" if sm_arr[r, c] < 80 else "+" if sm_arr[r, c] < 160 else "." if sm_arr[r, c] < 230 else " " for c in range(grid_w))
            print(f"  {line}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("info"); p.add_argument("src")
    p = sub.add_parser("grid"); p.add_argument("src"); p.add_argument("--step", type=int, default=50); p.add_argument("-o", "--out")
    p = sub.add_parser("zoom"); p.add_argument("src"); p.add_argument("--box", type=float, nargs=4, required=True)
    p.add_argument("--factor", type=int, default=3); p.add_argument("--step", type=int, default=10); p.add_argument("-o", "--out")
    p = sub.add_parser("palette"); p.add_argument("src"); p.add_argument("-k", type=int, default=8); p.add_argument("--theme"); p.add_argument("-o", "--out")
    p = sub.add_parser("boxes"); p.add_argument("src"); p.add_argument("--min-area", type=int, default=150)
    p.add_argument("--thresh", type=int, default=40); p.add_argument("-o", "--out")
    p = sub.add_parser("ocr"); p.add_argument("src"); p.add_argument("--upscale", type=int, default=2); p.add_argument("--psm", type=int, default=11); p.add_argument("-o", "--out")
    p = sub.add_parser("lines"); p.add_argument("src"); p.add_argument("--min-len", type=int, default=60)
    p = sub.add_parser("probe"); p.add_argument("src"); p.add_argument("--box", type=float, nargs=4, required=True)
    p.add_argument("--no-ascii", action="store_true")
    p = sub.add_parser("all"); p.add_argument("src"); p.add_argument("--out-dir", required=True); p.add_argument("--theme"); p.add_argument("--step", type=int)
    a = ap.parse_args()
    if a.cmd == "info":
        im = load(a.src)
        print(f"size {im.width}x{im.height}, background ~ {hexc(background_color(im))}")
        cmd_palette(a.src, 6, write=False)
    elif a.cmd == "grid":
        cmd_grid(a.src, a.step, a.out)
    elif a.cmd == "zoom":
        cmd_zoom(a.src, a.box, a.factor, a.step, a.out)
    elif a.cmd == "palette":
        cmd_palette(a.src, a.k, a.theme, a.out)
    elif a.cmd == "boxes":
        cmd_boxes(a.src, a.min_area, a.thresh, a.out)
    elif a.cmd == "ocr":
        cmd_ocr(a.src, a.upscale, a.out, psm=a.psm)
    elif a.cmd == "lines":
        cmd_lines(a.src, a.min_len)
    elif a.cmd == "probe":
        cmd_probe(a.src, a.box, ascii_map=not a.no_ascii)
    elif a.cmd == "all":
        cmd_all(a.src, a.out_dir, a.theme, a.step)


if __name__ == "__main__":
    main()
'''

# ================================================================================================
FILES['scripts/iterate.py'] = r'''#!/usr/bin/env python3
"""
iterate.py — one build/verify cycle: run build.py -> render preview -> compare -> lint -> log.

    python iterate.py WORKDIR [--note "moved header text up 4px"] [--no-snapshot]

Outputs in WORKDIR/iterations/:
    iter_NN.drawio            snapshot of the output (roll back by copying it to the output path)
    iter_NN_preview.png       page-aligned render of the .drawio at source resolution
    iter_NN_side.png          source | preview with a coordinate grid       <- look at this
    iter_NN_edges.png         red = only in source, cyan = only in preview  <- alignment errors
    iter_NN_heat.png          worst cells outlined with their coordinates
    iter_NN_metrics.json, iter_NN_lint.txt
and appends a row to WORKDIR/history.json (printed as a table).
"""
from __future__ import annotations

import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):
    _sys.stdout.reconfigure(encoding="utf-8")
import argparse
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from compare import compare  # noqa: E402
from lint_drawio import lint  # noqa: E402
from render_preview import render_kit  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("workdir"); ap.add_argument("--note", default="")
    ap.add_argument("--no-snapshot", action="store_true")
    a = ap.parse_args()
    work = os.path.abspath(a.workdir)
    cfg = json.load(open(os.path.join(work, "config.json")))
    hist_p = os.path.join(work, "history.json")
    hist = json.load(open(hist_p)) if os.path.exists(hist_p) else []
    n = len(hist) + 1
    tag = f"iter_{n:02d}"
    it = os.path.join(work, "iterations"); os.makedirs(it, exist_ok=True)

    r = subprocess.run([sys.executable, os.path.join(work, "build.py")], capture_output=True, text=True)
    print(r.stdout.strip())
    if r.returncode != 0:
        print(r.stderr)
        sys.exit("build.py failed — fix the error above (no iteration recorded)")
    if r.stderr.strip():
        print(r.stderr.strip())
    out = cfg["out"]
    if not a.no_snapshot:
        shutil.copy(out, os.path.join(it, f"{tag}.drawio"))
    from PIL import Image
    with Image.open(cfg["source"]) as s:
        sw = s.width
    prev = os.path.join(it, f"{tag}_preview.png")
    render_kit(out, prev, width=sw)
    m = compare(cfg["source"], prev, it, tag, quiet=True)
    L = lint(out, cfg["theme"], cfg.get("scale", 1.0))
    with open(os.path.join(it, f"{tag}_lint.txt"), "w") as fh:
        for k in ("errors", "warnings", "info"):
            for line in L[k]:
                fh.write(f"{k[:-1].upper() if k != 'info' else 'INFO'}  {line}\n")
    hist.append(dict(iter=n, score=m["score"], pixel=m["pixel_similarity"], edge_f1=m["edge_f1"],
                     errors=len(L["errors"]), warnings=len(L["warnings"]), note=a.note))
    json.dump(hist, open(hist_p, "w"), indent=1)

    print(f"\n{'iter':>4} {'score':>6} {'pixel':>6} {'edgeF1':>6} {'err':>4} {'warn':>5}  note")
    for h in hist:
        print(f"{h['iter']:>4} {h['score']:>6.3f} {h['pixel']:>6.3f} {h['edge_f1']:>6.3f} {h['errors']:>4} {h['warnings']:>5}  {h['note']}")
    if len(hist) > 1 and hist[-1]["score"] < hist[-2]["score"] - 0.005:
        print(f"\n!! score dropped vs iter {n - 1}; consider reverting (iterations/iter_{n - 1:02d}.drawio)")
    print("\nworst cells (x0,y0,x1,y1):")
    for c in m["worst_cells"][:6]:
        print(f"  {c['box']}  bad={c['bad']}  missing_edges={c['missing_edges']} extra_edges={c['extra_edges']}")
    for e in L["errors"][:10]:
        print("ERROR", e)
    for w in L["warnings"][:15]:
        print("WARN ", w)
    if len(L["warnings"]) > 15:
        print(f"  ... {len(L['warnings']) - 15} more in {tag}_lint.txt")
    print(f"\nVIEW: {m['images']['side']}\n      {m['images']['edges']}\n      {m['images']['heat']}")


if __name__ == "__main__":
    main()
'''

# ================================================================================================
FILES['scripts/lint_drawio.py'] = r'''#!/usr/bin/env python3
"""
lint_drawio.py — catch structural errors, theme drift, text overflow, overlaps and sloppy spacing.

    python lint_drawio.py fig.drawio --theme theme.yaml [--scale 1.0] [--json report.json]

Checks
  ERROR  invalid XML, duplicate ids, missing parent/source/target, ';base64' in image data URIs
         (breaks draw.io style parsing), missing geometry
  WARN   off-theme colors / font families / font sizes, text overflowing its cell, overlapping
         text, elements outside the page, near-miss alignments (1-3 px), unequal sizes or gaps
         among siblings that look like a row/column
  INFO   counts per element type
Exit status 1 when any ERROR is found.
"""
from __future__ import annotations

import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):
    _sys.stdout.reconfigure(encoding="utf-8")
import argparse
import json
import os
import re
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from drawio_kit import Theme, html_lines, measure_line, measure_math  # noqa: E402
import html as _html
from render_preview import load_model, parse_style, fnum  # noqa: E402

COLOR_KEYS = ("fillColor", "strokeColor", "fontColor", "imageBorder", "labelBackgroundColor", "gradientColor")


def lint(path, theme_path=None, scale=1.0, max_items=25):
    errors, warns, infos = [], [], []
    try:
        model = load_model(path)
    except Exception as e:
        return dict(errors=[f"cannot parse: {e}"], warnings=[], info=[])
    root = model.find("root")
    cells = []
    for o in root:
        c = o if o.tag == "mxCell" else o.find("mxCell")
        if c is None:
            continue
        if o.tag != "mxCell":
            c.set("id", o.get("id")); c.set("value", o.get("label", ""))
        cells.append(c)
    ids = Counter(c.get("id") for c in cells)
    for i, n in ids.items():
        if n > 1:
            errors.append(f"duplicate id '{i}' ({n}x)")
    by_id = {c.get("id"): c for c in cells}
    for c in cells:
        p = c.get("parent")
        if c.get("id") not in ("0",) and p and p not in by_id:
            errors.append(f"{c.get('id')}: parent '{p}' missing")
        for k in ("source", "target"):
            if c.get(k) and c.get(k) not in by_id:
                errors.append(f"{c.get('id')}: {k} '{c.get(k)}' missing")
        st = c.get("style") or ""
        if re.search(r"image=data:image/[\w+.-]+;base64", st):
            errors.append(f"{c.get('id')}: image data URI uses ';base64,' — draw.io needs 'data:image/png,<b64>'")
        if (c.get("vertex") == "1" or c.get("edge") == "1") and c.find("mxGeometry") is None:
            errors.append(f"{c.get('id')}: no mxGeometry")

    # absolute geometry
    absg = {}

    def ag(cid):
        if cid in absg:
            return absg[cid]
        c = by_id[cid]
        g = c.find("mxGeometry")
        if g is None:
            absg[cid] = None; return None
        x, y, w, h = (fnum(g.attrib, k, 0) for k in ("x", "y", "width", "height"))
        p = c.get("parent")
        if p in by_id and by_id[p].get("vertex") == "1":
            pg = ag(p)
            if pg:
                x, y = x + pg[0], y + pg[1]
        absg[cid] = (x, y, w, h)
        return absg[cid]

    verts = [c for c in cells if c.get("vertex") == "1"]
    edges = [c for c in cells if c.get("edge") == "1"]
    pw, ph = fnum(model.attrib, "pageWidth", 0), fnum(model.attrib, "pageHeight", 0)

    # theme
    th = Theme.load(theme_path) if theme_path else None
    off_colors, off_fonts, off_sizes = Counter(), Counter(), Counter()
    if th:
        palette = set(th.colors.values()) | {"none", "default", "#ffffff00"}
        families = {v["family"] for v in th.fonts.values()}
        sizes = {round(float(v) * scale, 2) for v in th.sizes.values()}
    kinds = Counter()
    texts = []
    for c in cells:
        tokens, kv = parse_style(c.get("style"))
        if th:
            for k in COLOR_KEYS:
                v = kv.get(k)
                if v and v.lower() not in palette:
                    off_colors[v.lower()] += 1
            for m in re.finditer(r'color="?(#[0-9a-fA-F]{3,6})', c.get("value") or ""):
                if m.group(1).lower() not in palette:
                    off_colors[m.group(1).lower()] += 1
            if c.get("value") and kv.get("fontFamily") and kv["fontFamily"] not in families:
                off_fonts[kv["fontFamily"]] += 1
            if c.get("value") and "fontSize" in kv and round(float(kv["fontSize"]), 2) not in sizes:
                if not re.fullmatch(r"[\W\s]*", re.sub(r"<[^>]+>", "", c.get("value") or "")):  # ignore icon glyphs
                    off_sizes[kv["fontSize"]] += 1
        if c.get("vertex") != "1":
            continue
        g = ag(c.get("id"))
        if g is None:
            continue
        x, y, w, h = g
        kind = ("group" if "group" in tokens else "text" if "text" in tokens else
                "image" if kv.get("shape") == "image" else "pictogram" if (kv.get("shape") or "").startswith("stencil(") else kv.get("shape") or next((t for t in tokens if t in ("ellipse", "rhombus", "triangle")), "rect"))
        kinds[kind] += 1
        rot = abs(fnum(kv, "rotation", 0)) % 180
        bx, by, bw, bh = (x + w / 2 - h / 2, y + h / 2 - w / 2, h, w) if 45 < rot < 135 else (x, y, w, h)
        if pw and (bx < -1 or by < -1 or bx + bw > pw + 1 or by + bh > ph + 1):
            warns.append(f"{c.get('id')}: outside page ({x:.0f},{y:.0f},{w:.0f}x{h:.0f}) vs page {pw:.0f}x{ph:.0f}")
        val = c.get("value") or ""
        if val and kind != "group":
            lines = html_lines(val) if kv.get("html") == "1" else html_lines(val, raw_text=True)
            plain = " / ".join("".join(s["text"] for s in l) for l in lines).strip(" /")
            if not plain:
                continue
            fam = kv.get("fontFamily", "Helvetica"); size = fnum(kv, "fontSize", 11)
            mm = re.fullmatch(r"\s*\$\$(.+)\$\$\s*", _html.unescape(plain), re.S)
            if mm:   # LaTeX label: measure the rendered math, not the source
                mw, mh = measure_math(mm.group(1), size)
                al = kv.get("align", "center")
                tx = x if al == "left" else x + w - mw if al == "right" else x + (w - mw) / 2
                if mw > w * 1.05 + 4:
                    warns.append(f"{c.get('id')}: equation is {mw:.0f}px wide but its box is {w:.0f}px")
                texts.append((c.get("id"), plain, (tx, y + (h - mh) / 2, mw, mh)))
                continue
            bold = int(fnum(kv, "fontStyle", 0)) & 1
            if bold:
                for l in lines:
                    for s in l: s["bold"] = True
            spacing = fnum(kv, "spacing", 2)
            avail = w - 2 * spacing - fnum(kv, "spacingLeft", 0) - fnum(kv, "spacingRight", 0)
            widths = [measure_line(l, fam, size) for l in lines]
            nlines = len(lines)
            if kv.get("whiteSpace") == "wrap" and avail > 0:
                nlines = sum(max(1, int(-(-wd // avail))) for wd in widths)
                text_w = min(max(widths), avail)
            else:
                text_w = max(widths)
                if text_w > w * 1.02 + 2 and kind != "text":
                    warns.append(f"{c.get('id')}: label '{plain[:40]}' is {text_w:.0f}px wide but the box is {w:.0f}px")
            text_h = nlines * size * 1.2
            if text_h > h * 1.05 + 2 and kv.get("verticalLabelPosition") != "bottom" and kind != "text":
                warns.append(f"{c.get('id')}: label '{plain[:40]}' needs ~{text_h:.0f}px height, box is {h:.0f}px ({nlines} lines)")
            al = kv.get("align", "center")
            tx = x + spacing if al == "left" else x + w - spacing - text_w if al == "right" else x + (w - text_w) / 2
            ty = y + (h - text_h) / 2
            if "rotation" not in kv:
                texts.append((c.get("id"), plain, (tx, ty, text_w, text_h)))
    # overlapping text
    for i in range(len(texts)):
        for j in range(i + 1, len(texts)):
            a, b = texts[i][2], texts[j][2]
            ix = max(0, min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]))
            iy = max(0, min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]))
            small = min(a[2] * a[3], b[2] * b[3]) or 1
            if ix * iy / small > 0.15:
                warns.append(f"text overlap: '{texts[i][1][:25]}' ({texts[i][0]}) and '{texts[j][1][:25]}' ({texts[j][0]})")
    # partial overlaps: shapes that intersect without one containing the other, and text that
    # crosses a shape border (both usually mean a crowded or mis-placed element)
    boxes = []
    for c in verts:
        tokens, kv = parse_style(c.get("style"))
        g = ag(c.get("id"))
        if not g or "group" in tokens or "text" in tokens or kv.get("shape") == "image" or (kv.get("shape") or "").startswith("stencil("):
            continue
        if g[2] >= 14 and g[3] >= 14 and kv.get("fillColor", "") != "none" or (g[2] >= 14 and g[3] >= 14 and kv.get("strokeColor") not in (None, "none")):
            boxes.append((c.get("id"), g))

    def inter(a, b):
        return (max(0, min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])),
                max(0, min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])))

    def inside(a, b, tol=1):
        return a[0] >= b[0] - tol and a[1] >= b[1] - tol and a[0] + a[2] <= b[0] + b[2] + tol and a[1] + a[3] <= b[1] + b[3] + tol
    ov = []
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            (ia, a), (ib, b) = boxes[i], boxes[j]
            ix, iy = inter(a, b)
            small = min(a[2] * a[3], b[2] * b[3]) <= 30 * 30   # badges / markers on corners are intentional
            if ix > 2 and iy > 2 and not small and not inside(a, b) and not inside(b, a):
                ov.append(f"shapes overlap: {ia} and {ib} ({ix:.0f}x{iy:.0f}px)")
    for tid, plain, t in texts:
        for bid, b in boxes:
            ix, iy = inter(t, b)
            if ix > 3 and iy > 3 and not inside(t, b, tol=2) and not inside(b, t):
                ov.append(f"text crosses a shape border: '{plain[:30]}' ({tid}) vs {bid}")
    warns += ov[:max_items]
    # alignment / spacing among sized, non-text shapes
    shapes = []
    for c in verts:
        tokens, kv = parse_style(c.get("style"))
        g = ag(c.get("id"))
        if not g or "group" in tokens or "text" in tokens or kv.get("shape") == "image" or (kv.get("shape") or "").startswith("stencil("):
            continue
        if g[2] >= 14 and g[3] >= 14:
            shapes.append((c.get("id"), g))
    near = []
    keys = {"left": (lambda g: g[0], 1), "right": (lambda g: g[0] + g[2], 1), "center-x": (lambda g: g[0] + g[2] / 2, 1),
            "top": (lambda g: g[1], 0), "bottom": (lambda g: g[1] + g[3], 0), "center-y": (lambda g: g[1] + g[3] / 2, 0)}

    def contains(a, b):
        return a[0] <= b[0] and a[1] <= b[1] and a[0] + a[2] >= b[0] + b[2] and a[1] + a[3] >= b[1] + b[3]

    def axis_gap(a, b, vertical):  # gap between boxes along the other axis
        if vertical:
            return max(0, max(a[1], b[1]) - min(a[1] + a[3], b[1] + b[3]))
        return max(0, max(a[0], b[0]) - min(a[0] + a[2], b[0] + b[2]))
    for name, (fn, vertical) in keys.items():
        for i in range(len(shapes)):
            for j in range(i + 1, len(shapes)):
                (ia, a), (ib, b) = shapes[i], shapes[j]
                dv = abs(fn(a) - fn(b))
                ratio = max(a[2], a[3]) / max(1, max(b[2], b[3]))
                if (0.6 < dv <= 3 and 1 / 3 <= ratio <= 3 and not contains(a, b) and not contains(b, a)
                        and axis_gap(a, b, vertical) < 120):
                    near.append(f"near-miss {name}: {ia}={fn(a):.1f} vs {ib}={fn(b):.1f} (snap to one value)")
    warns += near[:max_items]
    # rows: same top & height
    rows = defaultdict(list)
    for i, g in shapes:
        rows[(round(g[1] / 4), round(g[3] / 4))].append((i, g))
    for key, items in rows.items():
        if len(items) < 3:
            continue
        items.sort(key=lambda t: t[1][0])
        ws = [g[2] for _, g in items]
        gaps = [b[1][0] - (a[1][0] + a[1][2]) for a, b in zip(items, items[1:])]
        if max(ws) - min(ws) > 1 and max(ws) - min(ws) <= 0.08 * max(ws):
            warns.append(f"row {[i for i, _ in items]}: widths {['%.0f' % w for w in ws]} differ slightly — make equal")
        if all(g > 0 for g in gaps) and max(gaps) - min(gaps) > 3 and max(gaps) - min(gaps) <= 0.6 * max(gaps):
            warns.append(f"row {[i for i, _ in items]}: uneven gaps {['%.0f' % g for g in gaps]} — distribute evenly")
    if th:
        for v, n in off_colors.most_common(max_items):
            warns.append(f"off-theme color {v} used {n}x")
        for v, n in off_fonts.most_common():
            warns.append(f"off-theme font family '{v}' used {n}x")
        for v, n in off_sizes.most_common(max_items):
            warns.append(f"off-theme font size {v} used {n}x (theme sizes x scale: {sorted(sizes)})")
    infos.append(f"{len(verts)} vertices ({dict(kinds)}), {len(edges)} edges")
    return dict(errors=errors, warnings=warns, info=infos)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("drawio"); ap.add_argument("--theme"); ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--json"); ap.add_argument("--max", type=int, default=25)
    a = ap.parse_args()
    r = lint(a.drawio, a.theme, a.scale, a.max)
    for e in r["errors"]:
        print("ERROR ", e)
    for w in r["warnings"]:
        print("WARN  ", w)
    for i in r["info"]:
        print("INFO  ", i)
    print(f"-- {len(r['errors'])} errors, {len(r['warnings'])} warnings")
    if a.json:
        json.dump(r, open(a.json, "w", encoding="utf-8"), indent=1)
    sys.exit(1 if r["errors"] else 0)


if __name__ == "__main__":
    main()
'''

# ================================================================================================
FILES['scripts/new_build.py'] = r'''#!/usr/bin/env python3
"""
new_build.py — scaffold a work directory for converting one image to .drawio.

    python new_build.py ./images/test_fig1.png [--theme my_theme.yaml] [--scale 1.0] [--no-inspect]

Creates (next to the image):
    images/test_fig1_drawio_work/
        config.json     source/out/theme/scale paths (read by build.py and iterate.py)
        theme.yaml      copy of --theme (or the skill default) — edit roles/fonts here
        build.py        the build script you edit (from assets/build_template_image.py)
        NOTES.md        element inventory / plan / decisions (fill it in)
        inspect/        grids, zoom crops, palette, boxes, OCR, summary.md
        iterations/     previews, comparisons, lint reports, .drawio snapshots per iteration
Final output: images/test_fig1.drawio  (same path, .drawio extension)
"""
from __future__ import annotations

import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):
    _sys.stdout.reconfigure(encoding="utf-8")
import argparse
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)


def scaffold_layout(work):
    boxes_path = os.path.join(work, "inspect", "source.boxes.json")
    ocr_path = os.path.join(work, "inspect", "source.ocr.json")
    if not os.path.exists(boxes_path):
        return ""
    try:
        boxes_data = json.load(open(boxes_path, encoding="utf-8"))
        comps = boxes_data.get("components", [])
    except Exception:
        return ""
    ocr_items = []
    if os.path.exists(ocr_path):
        try:
            ocr_items = json.load(open(ocr_path, encoding="utf-8"))
        except Exception:
            pass

    valid = [c for c in comps if c.get("kind") in ("filled box", "outline/frame", "mark/shape") and c["w"] >= 24 and c["h"] >= 16]
    if not valid:
        return ""

    valid.sort(key=lambda c: -c["w"] * c["h"])
    lines = [
        "    # ------------------------------------------------------------------ DETECTED COMPONENTS (Auto-scaffolded)",
        "    # Initial layout anchors detected from source inspection (coordinates in source px).",
        "    # Review/refine against inspect/source.boxes.png and inspect/source.grid*.png:",
    ]

    for c in valid[:35]:
        cid = c["id"]
        x0, y0, x1, y1 = c["bbox"]
        w, h = c["w"], c["h"]
        matched_text = []
        for o in ocr_items:
            ox0, oy0, ox1, oy1 = o["bbox"]
            cx, cy = (ox0 + ox1) / 2, (oy0 + oy1) / 2
            if x0 <= cx <= x1 and y0 <= cy <= y1:
                matched_text.append(o["text"])
        label = "\\n".join(matched_text).replace('"', '\\"') if matched_text else ""
        fill = "background"  # scaffold uses only built-in roles (was: undefined panel_bg)
        stroke = "neutral" if w * h > 30000 else "primary"
        role_label = f'"{label}"' if label else '""'
        lines.append(f'    d.rect({x0}, {y0}, {w}, {h}, label={role_label}, fill="{fill}", stroke="{stroke}", id="comp_{cid}")')

    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("image")
    ap.add_argument("--theme", help="YAML/TOML/JSON theme to start from (default: assets/theme_image.yaml)")
    ap.add_argument("--scale", type=float, default=1.0, help="output scale vs source px (1.0 = same size)")
    ap.add_argument("--workdir", help="override work dir location")
    ap.add_argument("--force", action="store_true", help="overwrite an existing build.py")
    ap.add_argument("--no-inspect", action="store_true")
    a = ap.parse_args()

    image = os.path.abspath(a.image)
    if not os.path.exists(image):
        sys.exit(f"image not found: {image}")
    stem = os.path.splitext(image)[0]
    out = stem + ".drawio"
    work = os.path.abspath(a.workdir or stem + "_drawio_work")
    for sub in ("", "inspect", "iterations", "crops", "scratch"):
        os.makedirs(os.path.join(work, sub), exist_ok=True)

    theme_src = a.theme or os.path.join(SKILL, "assets", "theme_image.yaml")
    theme_dst = os.path.join(work, "theme" + os.path.splitext(theme_src)[1])
    if not os.path.exists(theme_dst) or a.theme:
        shutil.copy(theme_src, theme_dst)

    cfg = dict(source=image, out=out, theme=theme_dst, scale=a.scale, scripts=HERE, workdir=work)
    json.dump(cfg, open(os.path.join(work, "config.json"), "w", encoding="utf-8"), indent=1)

    if not a.no_inspect:
        subprocess.run([sys.executable, os.path.join(HERE, "inspect_image.py"), "all", image,
                        "--out-dir", os.path.join(work, "inspect"), "--theme", theme_dst], check=False)

    build = os.path.join(work, "build.py")
    if not os.path.exists(build) or a.force:
        t = open(os.path.join(SKILL, "assets", "build_template_image.py"), encoding="utf-8").read()
        scaffold = scaffold_layout(work)
        if scaffold:
            example_marker = "    # Examples (delete when you start):"
            if example_marker in t:
                parts = t.split(example_marker)
                # Keep up to the example marker, insert scaffold, then skip down to 'return d'
                tail = parts[1].split("    return d")[-1]
                t = parts[0] + scaffold + "\n\n    return d" + tail
        t = (t.replace("__IMAGE_NAME__", os.path.basename(image)).replace("__OUT_NAME__", os.path.basename(out))
              .replace("__SCRIPTS__", HERE).replace("__WORKDIR__", work))
        open(build, "w", encoding="utf-8").write(t)
    notes = os.path.join(work, "NOTES.md")
    if not os.path.exists(notes):
        open(notes, "w", encoding="utf-8").write(
            f"# Conversion notes: {os.path.basename(image)}\n\n"
            "## Complexity tier\n(1 simple boxes | 2 tile grid/dashboard | 3 plot/geometric | 4 complex/3-D/photos)\n\n"
            "## Theme mapping (source color -> role)\n\n"
            "## Font sizes (measured px -> size role)\n\n"
            "## Element inventory (region by region, z-order)\n- [ ] \n\n"
            "## Native vs embedded decisions\n\n"
            "## Iteration log\n")
    print(f"\nwork dir : {work}\nbuild    : {build}\ntheme    : {theme_dst}\noutput   : {out}")
    print(f"next     : read {os.path.join(work, 'inspect', 'summary.md')}, view the grid images, fill NOTES.md,\n"
          f"           edit build.py, then: python {os.path.join(HERE, 'iterate.py')} {work} --note 'first pass'")


if __name__ == "__main__":
    main()
'''

# ================================================================================================
FILES['scripts/new_figures.py'] = r'''#!/usr/bin/env python3
"""
new_figures.py — set up output folders for turning prose into three figure prototypes per passage.

    python new_figures.py ./drafts/methods.md                     # -> ./drafts/methods_figures/
    python new_figures.py --text "We propose ..." [--name rag]    # -> ./figures/<name or slug>/
    python new_figures.py paper.tex --split --passages 2,4        # several passages -> subfolders
    python new_figures.py notes.md --out-dir ./paper/figs --theme my_theme.yaml

Output location rules (the user can always override with --out-dir):
    input file  <dir>/<stem>.<ext>   ->  <dir>/<stem>_figures/
    pasted text                      ->  ./figures/<name or slug-of-first-words>/
    one passage   -> files directly in that folder
    several       -> one subfolder per passage: p1_<slug>/, p2_<slug>/, ...

Each passage folder gets:
    passage.md      the exact source text (the only allowed source of figure content)
    NOTES.md        claims inventory + chosen figure families (fill in before building)
    build.py        v1 / v2 / v3 builders (from assets/build_template_text.py, families pre-filled)
    _work/          config.json, analysis, iteration snapshots, lint/faithfulness reports
and the output root gets theme.yaml (shared by all passages) and index.md.
"""
from __future__ import annotations

import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):
    _sys.stdout.reconfigure(encoding="utf-8")
import argparse
import json
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from analyze_text import analyze, read_input, slugify, to_markdown  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("path", nargs="?", help=".md .txt .tex (.docx/.pdf with optional libs)")
    ap.add_argument("--text", help="inline text instead of a file ('-' = stdin)")
    ap.add_argument("--name", help="folder name for pasted text (default: slug of the first words)")
    ap.add_argument("--out-dir", help="explicit output folder (overrides the defaults)")
    ap.add_argument("--theme", help="theme file to copy (default: assets/theme.yaml); kept if already present")
    ap.add_argument("--split", action="store_true", help="one passage per paragraph/section")
    ap.add_argument("--whole", action="store_true", help="treat the whole input as one passage")
    ap.add_argument("--passages", default="all", help="'all' or comma list of passage numbers, e.g. 1,3")
    ap.add_argument("--min-words", type=int, default=40)
    ap.add_argument("--force", action="store_true", help="overwrite existing build.py / NOTES.md")
    a = ap.parse_args()

    if a.text == "-":
        a.text = sys.stdin.read()
    if not a.path and a.text is None:
        sys.exit("give a file path or --text")
    text = read_input(a.path, a.text)
    passages = analyze(text, True if a.split else False if a.whole else None, a.min_words)
    if a.passages != "all":
        keep = {int(x) for x in a.passages.split(",")}
        passages = [p for p in passages if p["index"] in keep]
    if not passages:
        sys.exit("no passages selected (try --whole or a lower --min-words)")

    if a.out_dir:
        root = os.path.abspath(a.out_dir)
    elif a.path:
        stem = os.path.splitext(os.path.abspath(a.path))[0]
        root = stem + "_figures"
    else:
        root = os.path.abspath(os.path.join("figures", a.name or slugify(text, 5)))
    os.makedirs(root, exist_ok=True)

    theme_dst = os.path.join(root, "theme" + os.path.splitext(a.theme or "x.yaml")[1])
    if a.theme or not os.path.exists(theme_dst):
        shutil.copy(a.theme or os.path.join(SKILL, "assets", "theme.yaml"), theme_dst)

    template = open(os.path.join(SKILL, "assets", "build_template_text.py"), encoding="utf-8").read()
    index = [f"# Figure prototypes", "", f"source: `{a.path or '(pasted text)'}`  ", f"theme: `{theme_dst}`", ""]
    flat = len(passages) == 1
    for p in passages:
        pdir = root if flat else os.path.join(root, f"p{p['index']}_{p['slug']}")
        work = os.path.join(pdir, "_work")
        os.makedirs(work, exist_ok=True)
        open(os.path.join(pdir, "passage.md"), "w", encoding="utf-8").write((f"# {p['heading']}\n\n" if p["heading"] else "") + p["text"] + "\n")
        fams = [f for f, _ in p["suggestions"]] + ["figure"] * 3
        cfg = dict(scripts=HERE, theme=theme_dst, passage=os.path.join(pdir, "passage.md"), passage_dir=pdir,
                   suggestions=p["suggestions"], preview_scale=1.5)
        json.dump(cfg, open(os.path.join(work, "config.json"), "w", encoding="utf-8"), indent=1)
        json.dump({k: v for k, v in p.items() if k != "text"}, open(os.path.join(work, "analysis.json"), "w", encoding="utf-8"), indent=1)
        b = os.path.join(pdir, "build.py")
        if a.force or not os.path.exists(b):
            t = (template.replace("__TITLE__", p["heading"] or p["slug"]).replace("__SCRIPTS__", HERE)
                 .replace("__PASSAGE_DIR__", pdir).replace("__FAMILY1__", fams[0]).replace("__FAMILY2__", fams[1])
                 .replace("__FAMILY3__", fams[2]))
            open(b, "w", encoding="utf-8").write(t)
        n = os.path.join(pdir, "NOTES.md")
        if a.force or not os.path.exists(n):
            eqs = "\n".join(f"- `{e}`" for e in p["display_equations"]) or "- (none)"
            open(n, "w", encoding="utf-8").write(
                f"# Notes — {p['heading'] or p['slug']}\n\n"
                "## Claims inventory (every figure label must trace to one of these)\n"
                "| # | element (entity / step / relation / quantity / conclusion) | quote from passage |\n|---|---|---|\n| 1 | | |\n\n"
                f"## Equations\n{eqs}\n\n"
                "## Prototype plan (three DIFFERENT figure families)\n"
                + "".join(f"- v{i + 1}: **{f}** — {why}\n" for i, (f, why) in enumerate(p["suggestions"]))
                + "\n## Inferred / added content (must also be listed in build.py INFERRED)\n- \n\n## Iteration log\n")
        index.append(f"- **{os.path.relpath(pdir, root) if not flat else '.'}** — {p['words']} words; suggested: "
                     + ", ".join(f for f, _ in p["suggestions"]))
    open(os.path.join(root, "index.md"), "w", encoding="utf-8").write("\n".join(index) + "\n\n" + to_markdown(passages))
    print(to_markdown(passages))
    print(f"output root : {root}\ntheme       : {theme_dst}")
    for p in passages:
        pdir = root if flat else os.path.join(root, f"p{p['index']}_{p['slug']}")
        print(f"passage {p['index']:>2}  : {pdir}")
    print(f"next        : fill NOTES.md, write v1-v3 in build.py, then python {os.path.join(HERE, 'prototype.py')} <passage dir>")


if __name__ == "__main__":
    main()
'''

# ================================================================================================
FILES['scripts/pictograms.py'] = r'''#!/usr/bin/env python3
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
'''

# ================================================================================================
FILES['scripts/prototype.py'] = r'''#!/usr/bin/env python3
"""
prototype.py — build all three prototypes of a passage and check them.

    python prototype.py PASSAGE_DIR [--only v2] [--note "what changed"]

Steps: import PASSAGE_DIR/build.py -> for each VARIANTS entry create a Diagram of its canvas size,
call its builder, save  <key>_<name>.drawio  and a preview  <key>_<name>.png  -> lint (theme,
text fit, overlaps, alignment) -> faithfulness check (label words not found in passage.md) ->
prototypes.png contact sheet + prototypes.md summary -> snapshot in _work/iter_NN/ + history.json.

Exit status 1 if a builder raised or any lint ERROR occurred.
"""
from __future__ import annotations

import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):
    _sys.stdout.reconfigure(encoding="utf-8")
import argparse
import html
import importlib.util
import json
import os
import re
import shutil
import sys
import traceback
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True   # keep passage folders free of __pycache__
SKILL = os.path.dirname(HERE)

FUNCTION_WORDS = set("""a an the and or of to in on for with by from as at is are be via per vs not no all each
its it this that these those than then into over under between within across e.g i.e etc""".split())


def load_cfg(pdir):
    p = os.path.join(pdir, "_work", "config.json")
    if os.path.exists(p):
        return json.load(open(p))
    theme = next((t for t in (os.path.join(pdir, "theme.yaml"), os.path.join(os.path.dirname(pdir), "theme.yaml"),
                              os.path.join(SKILL, "assets", "theme.yaml")) if os.path.exists(t)), None)
    return dict(scripts=HERE, theme=theme, passage=os.path.join(pdir, "passage.md"), passage_dir=pdir, preview_scale=1.5)


def tokens(s):
    s = s.replace("\u2011", "-").replace("\u2013", "-")
    out = []
    for t in re.findall(r"[A-Za-z][A-Za-z'\-]*|\d[\d,]*(?:\.\d+)?", s):
        for part in t.split("-"):
            part = part.strip("'").lower().replace(",", "") if part[:1].isdigit() else part.strip("'").lower()
            if part:
                out.append(part)
    return out


def latex_words(latex):
    inner = " ".join(re.findall(r"\\(?:mathrm|text|operatorname|mathit|textbf|mathbf)\{([^}]*)\}", latex))
    rest = re.sub(r"\\[A-Za-z]+", " ", latex)
    return inner + " " + rest


def label_texts(drawio_path):
    root = ET.parse(drawio_path).getroot()
    out = []
    for c in root.iter("mxCell"):
        v = c.get("value") or ""
        if not v:
            continue
        plain = html.unescape(re.sub(r"<br\s*/?>", "\n", v))
        plain = re.sub(r"<[^>]+>", "", plain)
        m = re.fullmatch(r"\s*\$\$(.+)\$\$\s*", plain, re.S)
        out.append((c.get("id"), latex_words(m.group(1)) if m else plain, plain))
    return out


def stem(w):
    for suf, rep in (("ations", ""), ("ation", ""), ("ings", ""), ("ing", ""), ("ions", ""), ("ion", ""),
                     ("ies", "y"), ("ied", "y"), ("es", ""), ("ed", ""), ("s", ""), ("ly", ""), ("al", "")):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            return w[: len(w) - len(suf)] + rep
    return w


def faithfulness(drawio_path, passage_text, allowed):
    """Label words that do not occur in the passage (light stemming; acronyms match their expansion)."""
    raw = passage_text + " " + latex_words(passage_text)
    src_list = tokens(raw)
    src = set(src_list)
    stems = {stem(t) for t in src}
    initials = "".join(t[0] for t in src_list if t[0].isalpha())
    allowed = {a.lower() for a in allowed} | FUNCTION_WORDS

    def ok(w):
        if w in src or w in allowed or len(w) <= 2:
            return True
        if w[0].isdigit():
            return w in src
        if stem(w) in stems:
            return True
        if w.isalpha() and 2 <= len(w) <= 6 and w in initials:     # acronym, e.g. llm <- large language model
            return True
        k = min(len(w), 6)
        return any(t[:k] == w[:k] for t in src if len(t) >= k)
    missing = {}
    for cid, text, plain in label_texts(drawio_path):
        for w in tokens(text):
            if not ok(w):
                missing.setdefault(w, set()).add(cid)
    return missing


def contact_sheet(items, title, out_path):
    from PIL import Image, ImageDraw, ImageFont
    sys.path.insert(0, HERE)
    from drawio_kit import find_font_file
    B = ImageFont.truetype(find_font_file("Helvetica", bold=True), 30)
    R = ImageFont.truetype(find_font_file("Helvetica"), 22)
    W = 1500
    tiles = []
    for png, lab, about in items:
        im = Image.open(png).convert("RGB")
        im = im.resize((W - 60, int(im.height * (W - 60) / im.width)), Image.LANCZOS)
        tiles.append((im, lab, about))
    H = 90 + sum(t[0].height + 110 for t in tiles)
    sheet = Image.new("RGB", (W, H), "#eef1f5")
    dr = ImageDraw.Draw(sheet)
    dr.text((30, 28), title, font=B, fill="#19355d")
    y = 90
    for im, lab, about in tiles:
        dr.text((30, y), lab, font=B, fill="#19355d")
        dr.text((30, y + 40), about[:150], font=R, fill="#333333")
        y += 80
        sheet.paste(im, (30, y)); dr.rectangle([30, y, 30 + im.width, y + im.height], outline="#a4a4a4", width=2)
        y += im.height + 30
    sheet.save(out_path)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("passage_dir"); ap.add_argument("--only", help="comma list of variant keys, e.g. v2")
    ap.add_argument("--note", default=""); ap.add_argument("--no-sheet", action="store_true")
    a = ap.parse_args()
    pdir = os.path.abspath(a.passage_dir)
    cfg = load_cfg(pdir)
    sys.path.insert(0, cfg.get("scripts", HERE))
    from drawio_kit import Diagram, Theme
    from lint_drawio import lint
    from render_preview import render_kit

    spec = importlib.util.spec_from_file_location("build_" + str(abs(hash(pdir))), os.path.join(pdir, "build.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    variants = mod.VARIANTS
    if a.only:
        keep = set(a.only.split(","))
        variants = [v for v in variants if v["key"] in keep]
    theme = Theme.load(cfg["theme"])
    passage = open(cfg["passage"]).read() if os.path.exists(cfg["passage"]) else ""
    allowed = getattr(mod, "ALLOWED_TERMS", [])
    inferred = getattr(mod, "INFERRED", [])
    ignore = getattr(mod, "LINT_IGNORE", [])     # substrings of warnings deliberately accepted

    work = os.path.join(pdir, "_work")
    hist_p = os.path.join(work, "history.json")
    hist = json.load(open(hist_p)) if os.path.exists(hist_p) else []
    it = len(hist) + 1
    snap = os.path.join(work, f"iter_{it:02d}")
    os.makedirs(snap, exist_ok=True)

    results, failed = [], False
    for v in variants:
        base = f"{v['key']}_{v['name']}"
        out = os.path.join(pdir, base + ".drawio")
        png = os.path.join(pdir, base + ".png")
        try:
            d = Diagram(*v["size"], theme=theme, scale=v.get("scale", 1.0))
            v["build"](d)
            d.save(out, quiet=True)
        except Exception:
            failed = True
            print(f"[{v['key']}] BUILD FAILED\n" + traceback.format_exc())
            continue
        render_kit(out, png, scale=cfg.get("preview_scale", 1.5))
        L = lint(out, cfg["theme"], v.get("scale", 1.0))
        kept = [w for w in L["warnings"] if not any(k in w for k in ignore)]
        L["ignored"] = len(L["warnings"]) - len(kept)
        L["warnings"] = kept
        miss = faithfulness(out, passage, allowed)
        shutil.copy(out, snap)
        results.append(dict(v=v, out=out, png=png, lint=L, missing=miss, off_theme=sorted(theme.off_theme)))
        theme.off_theme.clear()
        failed |= bool(L["errors"])

    for r in results:
        v = r["v"]
        print(f"\n[{v['key']}] {v['name']}  ->  {os.path.relpath(r['png'], os.getcwd())}")
        for e in r["lint"]["errors"]:
            print("  ERROR", e)
        for w in r["lint"]["warnings"][:12]:
            print("  WARN ", w)
        if r["lint"].get("ignored"):
            print(f"  ({r['lint']['ignored']} warning(s) matched LINT_IGNORE)")
        if len(r["lint"]["warnings"]) > 12:
            print(f"  ... {len(r['lint']['warnings']) - 12} more warnings")
        if r["missing"]:
            print("  NOT IN PASSAGE:", ", ".join(f"{w} ({', '.join(sorted(ids))[:40]})" for w, ids in sorted(r["missing"].items())))
            print("    -> reword with the passage's terms, add to ALLOWED_TERMS (structural words), or list in INFERRED")
    if inferred:
        print("\nINFERRED (report to the user):")
        for x in inferred:
            print("  -", x)

    if results and not a.no_sheet and not a.only:
        title = os.path.basename(pdir)
        m = re.search(r"^#\s+(.+)$", passage, re.M)
        if m:
            title = m.group(1)
        contact_sheet([(r["png"], f"{r['v']['key']} · {r['v']['name'].replace('_', ' ')}", r["v"].get("about", ""))
                       for r in results], f"Prototypes — {title}", os.path.join(pdir, "prototypes.png"))
        md = [f"# Prototypes — {title}", "", "![prototypes](prototypes.png)", ""]
        for r in results:
            v = r["v"]
            md += [f"## {v['key']} · {v['name'].replace('_', ' ')}", "", f"- file: `{os.path.basename(r['out'])}`",
                   f"- about: {v.get('about', '')}", f"- draft caption: {v.get('caption', '') or '—'}",
                   f"- lint: {len(r['lint']['errors'])} errors, {len(r['lint']['warnings'])} warnings",
                   f"- words not in passage: {', '.join(sorted(r['missing'])) or 'none'}", ""]
        md += ["## Inferred content", ""] + [f"- {x}" for x in inferred or ["none"]]
        open(os.path.join(pdir, "prototypes.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
        print(f"\nVIEW: {os.path.join(pdir, 'prototypes.png')}")

    hist.append(dict(iter=it, note=a.note, variants={r["v"]["key"]: dict(errors=len(r["lint"]["errors"]),
                     warnings=len(r["lint"]["warnings"]), not_in_passage=len(r["missing"])) for r in results}))
    json.dump(hist, open(hist_p, "w", encoding="utf-8"), indent=1)
    print("\niter  " + "  ".join(f"{k}(err/warn/miss)" for k in sorted(hist[-1]["variants"])) + "  note")
    for h in hist[-6:]:
        print(f"{h['iter']:>4}  " + "  ".join(f"{v['errors']}/{v['warnings']}/{v['not_in_passage']:<9}" for _, v in sorted(h["variants"].items()))
              + f"  {h['note']}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
'''

# ================================================================================================
FILES['scripts/rebuild.py'] = r'''#!/usr/bin/env python3
"""
rebuild.py — run the edited copy of the original build script and write the enhanced figure.

    python rebuild.py WORK_DIR [--passes all] [--no-check]

WORK_DIR is the <stem>_enhance_work/ folder made by start_enhance.py. It runs build_enhanced.py
with the enhancement theme (work/theme.yaml), writes brief.figure.output (<stem>#ENHANCED.drawio),
optionally runs enhance.py passes on the result, then checks it:
  text origin  -> faithfulness against passage.md (words not in the passage)
  image origin -> compare.py against the source image (only meaningful when fidelity = exact/polish)
and always the academic audit (after_audit.md + after_print_preview.png).
"""
from __future__ import annotations

import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):
    _sys.stdout.reconfigure(encoding="utf-8")
import argparse
import importlib.util
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
from audit_drawio import audit, load_yaml, print_preview, write_report  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("work"); ap.add_argument("--passes", default="",
                    help="'all' or comma list for enhance.py, e.g. fonts,sizes,align,fit-page=16")
    ap.add_argument("--no-check", action="store_true")
    a = ap.parse_args()
    work = os.path.abspath(a.work)
    ctx = json.load(open(os.path.join(work, "context.json"), encoding="utf-8"))
    brief = load_yaml(os.path.join(work, "brief.yaml"))
    out = brief["figure"]["output"]
    theme = brief.get("style", {}).get("theme") or ctx["theme"]
    build = os.path.join(work, "build_enhanced.py")
    if not os.path.exists(build):
        sys.exit("no build_enhanced.py — this figure uses the edit route (drawio_doc + enhance.py)")
    if ctx["origin"] == "image-to-drawio":
        cfgp = os.path.join(work, "config.json")
        cfg = json.load(open(cfgp, encoding="utf-8")); cfg.update(out=out, theme=theme, scripts=HERE)
        json.dump(cfg, open(cfgp, "w", encoding="utf-8"), indent=1)
        r = subprocess.run([sys.executable, build], capture_output=True, text=True)
        print(r.stdout.strip()); 
        if r.returncode:
            print(r.stderr); sys.exit("build_enhanced.py failed")
    else:
        from drawio_kit import Diagram, Theme
        spec = importlib.util.spec_from_file_location("build_enhanced", build)
        m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
        key = brief.get("figure", {}).get("variant") or ctx.get("variant_key") or m.VARIANTS[0]["key"]
        v = next(v for v in m.VARIANTS if v["key"] == key)
        size = tuple(brief.get("figure", {}).get("canvas") or v["size"])
        d = Diagram(*size, theme=Theme.load(theme), scale=v.get("scale", 1.0))
        v["build"](d)
        d.save(out)
        globals()["_module"] = m
    # fidelity is measured on the raw rebuild: later passes (fit-page) move content
    if not a.no_check and ctx["origin"] == "image-to-drawio" and ctx.get("source_image") and brief.get("content", {}).get("fidelity", "polish") in ("exact", "polish"):
        from compare import compare
        m = compare(ctx["source_image"], out, os.path.join(work, "compare"), "after", quiet=True)
        print(f"fidelity vs source image: score {m['score']:.3f} (pixel {m['pixel_similarity']:.3f}, edge F1 {m['edge_f1']:.3f})")
    if a.passes:
        flags = []
        for p in (["all"] if a.passes == "all" else a.passes.split(",")):
            k, _, val = p.strip().replace("_", "-").partition("=")
            flags += ["--" + k] + ([val] if val else ["16"] if k == "fit-page" else [])
        subprocess.run([sys.executable, os.path.join(HERE, "enhance.py"), out, "-o", out, "--theme", theme,
                        "--brief", os.path.join(work, "brief.yaml"), "--log", os.path.join(work, "CHANGES.md"),
                        "--update-theme", "--add-roles"] + flags, check=True)
    if a.no_check:
        return
    if ctx["origin"] == "text-to-drawio" and ctx.get("source_text") and os.path.exists(ctx["source_text"]):
        from faithful import faithfulness
        allowed = getattr(globals().get("_module"), "ALLOWED_TERMS", []) + list(brief.get("content", {}).get("allowed_terms", []) or [])
        miss = faithfulness(out, open(ctx["source_text"], encoding="utf-8").read(), allowed)
        print("NOT IN SOURCE TEXT:", ", ".join(sorted(miss)) or "none")
    accepted = list((brief.get("review") or {}).get("accepted_warnings", []) or []) + list(getattr(globals().get("_module"), "LINT_IGNORE", []))
    r = audit(out, brief.get("target"), theme, accepted, reference=ctx["figure"])
    write_report(r, work, "after")
    print_preview(out, work, "after", r["brief"]["width_in"])
    print(f"audit after: {r['score']}/100 ({r['n_issues']} issues) -> {os.path.join(work, 'after_audit.md')}")


if __name__ == "__main__":
    main()
'''

# ================================================================================================
FILES['scripts/render_preview.py'] = r'''#!/usr/bin/env python3
"""
render_preview.py — rasterize a .drawio file to PNG so it can be compared with the source image.

    python render_preview.py fig.drawio -o preview.png              # page-aligned, 1 px per unit
    python render_preview.py fig.drawio -o preview.png --width 1408 # resize to match source width
    python render_preview.py fig.drawio -o preview.png --engine drawio   # use draw.io desktop CLI

Engines
  kit    (default) built-in PIL renderer. Page-aligned (pixel (0,0) == page origin), so the output
         overlays exactly on the source image. Approximates draw.io: rects/rounded, ellipses, stars,
         triangles, rhombus, text with HTML bold/italic/color/wrap, images (JPEG/PNG + the SVG
         polygons/polylines/circles/paths drawio_kit emits), straight/orthogonal/curved edges,
         arrowheads, dashes, flexArrow, opacity, groups. Unknown shapes fall back to rectangles.
  drawio the real draw.io desktop app (if installed; uses xvfb-run when there is no display).
         Exact rendering but cropped to the diagram bounds — use for a final visual check, not overlay.
"""
from __future__ import annotations

import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):
    _sys.stdout.reconfigure(encoding="utf-8")
import argparse
import base64
import html
import io
import math
import os
import re
import shutil
import subprocess
import sys
import urllib.parse
import xml.etree.ElementTree as ET
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from drawio_kit import catmull_rom, find_font_file, html_lines, render_math  # noqa: E402

from PIL import Image, ImageDraw, ImageFont  # noqa: E402

SS = 2  # supersampling factor for anti-aliasing


# ------------------------------------------------------------------ parsing
def load_model(path):
    root = ET.parse(path).getroot()
    if root.tag == "mxGraphModel":
        return root
    diag = root.find("diagram")
    model = diag.find("mxGraphModel")
    if model is None:  # compressed diagram
        data = base64.b64decode(diag.text.strip())
        xml = urllib.parse.unquote(zlib.decompress(data, -15).decode())
        model = ET.fromstring(xml)
    return model


def parse_style(s):
    tokens, kv = [], {}
    for part in (s or "").split(";"):
        if not part:
            continue
        if "=" in part:
            k, v = part.split("=", 1)
            kv[k] = v
        else:
            tokens.append(part)
    return tokens, kv


def hex2rgba(c, alpha=255):
    if not c or c == "none" or c == "default":
        return None
    c = c.strip()
    if c.startswith("#"):
        c = c[1:]
        if len(c) == 3:
            c = "".join(ch * 2 for ch in c)
        try:
            return (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16), int(alpha))
        except ValueError:
            return None
    named = {"white": "ffffff", "black": "000000", "red": "ff0000", "gray": "808080", "grey": "808080"}
    return hex2rgba("#" + named[c.lower()], alpha) if c.lower() in named else None


def fnum(kv, k, d):
    try:
        return float(kv.get(k, d))
    except (TypeError, ValueError):
        return d


# ------------------------------------------------------------------ renderer
class Renderer:
    def __init__(self, model, scale=1.0):
        self.model = model
        self.k = scale * SS
        # draw.io also wraps cells in <UserObject>/<object> elements
        self.cells = []
        for o in model.find("root"):
            if o.tag == "mxCell":
                self.cells.append((o, o))
            else:
                c = o.find("mxCell")
                if c is not None:
                    c.set("id", o.get("id")); c.set("value", o.get("label", ""))
                    self.cells.append((c, o))
        self.by_id = {c.get("id"): c for c, _ in self.cells}
        self._abs = {}
        pw = fnum(model.attrib, "pageWidth", 850); ph = fnum(model.attrib, "pageHeight", 1100)
        self.W, self.H = int(math.ceil(pw * self.k)), int(math.ceil(ph * self.k))
        self.math = model.get("math") == "1"
        bg = hex2rgba(model.get("background")) or (255, 255, 255, 255)
        self.img = Image.new("RGB", (self.W, self.H), bg[:3])
        self.draw = ImageDraw.Draw(self.img, "RGBA")

    # ---- geometry
    def abs_geo(self, cid):
        if cid in self._abs:
            return self._abs[cid]
        c = self.by_id.get(cid)
        if c is None or c.find("mxGeometry") is None:
            self._abs[cid] = (0, 0, 0, 0); return self._abs[cid]
        g = c.find("mxGeometry")
        x, y = fnum(g.attrib, "x", 0), fnum(g.attrib, "y", 0)
        w, h = fnum(g.attrib, "width", 0), fnum(g.attrib, "height", 0)
        p = c.get("parent")
        if p and p not in ("0", "1") and p in self.by_id and self.by_id[p].get("vertex") == "1":
            px, py, _, _ = self.abs_geo(p)
            x, y = x + px, y + py
        self._abs[cid] = (x, y, w, h)
        return self._abs[cid]

    def K(self, v):
        return v * self.k

    # ---- helpers
    def color(self, kv, key, default=None, opacity_keys=("opacity",)):
        a = 255
        for ok in opacity_keys:
            if ok in kv:
                a *= fnum(kv, ok, 100) / 100
        return hex2rgba(kv.get(key, default), a)

    def stroke_w(self, kv):
        return max(1, int(round(fnum(kv, "strokeWidth", 1) * self.k)))

    def dashed_line(self, pts, fill, width, pattern):
        on, off = [float(p) * self.k * max(1, width / self.k) ** 0.5 for p in (pattern.split() + ["4"])[:2]]
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            L = math.dist((x1, y1), (x2, y2))
            if L == 0:
                continue
            ux, uy = (x2 - x1) / L, (y2 - y1) / L
            t, draw_on = 0.0, True
            while t < L:
                seg = min(on if draw_on else off, L - t)
                if draw_on:
                    self.draw.line([(x1 + ux * t, y1 + uy * t), (x1 + ux * (t + seg), y1 + uy * (t + seg))],
                                   fill=fill, width=width)
                t += seg; draw_on = not draw_on

    def polyline(self, pts, fill, width, dashed=False, pattern="3 3"):
        if fill is None or len(pts) < 2:
            return
        if dashed:
            self.dashed_line(pts, fill, width, pattern)
        else:
            self.draw.line(pts, fill=fill, width=width, joint="curve")

    # ---- shapes
    def shape_poly(self, kind, x, y, w, h, kv):
        if kind == "star":
            cx, cy, R = x + w / 2, y + h / 2, min(w, h) / 2
            r = R * 0.45
            return [(cx + (R if i % 2 == 0 else r) * math.sin(math.pi * i / 5),
                     cy + 0.06 * h - (R if i % 2 == 0 else r) * math.cos(math.pi * i / 5)) for i in range(10)]
        if kind == "triangle":
            d = kv.get("direction", "east")
            return {"north": [(x, y + h), (x + w / 2, y), (x + w, y + h)],
                    "south": [(x, y), (x + w, y), (x + w / 2, y + h)],
                    "west": [(x + w, y), (x + w, y + h), (x, y + h / 2)]}.get(d, [(x, y), (x + w, y + h / 2), (x, y + h)])
        if kind == "rhombus":
            return [(x + w / 2, y), (x + w, y + h / 2), (x + w / 2, y + h), (x, y + h / 2)]
        if kind == "hexagon":
            s = w * fnum(kv, "size", 0.25)
            return [(x + s, y), (x + w - s, y), (x + w, y + h / 2), (x + w - s, y + h), (x + s, y + h), (x, y + h / 2)]
        if kind == "parallelogram":
            s = w * fnum(kv, "size", 0.2)
            return [(x + s, y), (x + w, y), (x + w - s, y + h), (x, y + h)]
        if kind == "step":        # chevron
            s = w * fnum(kv, "size", 0.2)
            return [(x, y), (x + w - s, y), (x + w, y + h / 2), (x + w - s, y + h), (x, y + h), (x + s, y + h / 2)]
        if kind == "note":        # folded corner
            s = min(fnum(kv, "size", 30) * self.k, w / 2, h / 2)
            return [(x, y), (x + w - s, y), (x + w, y + s), (x + w, y + h), (x, y + h)]
        if kind == "callout":     # box with a tail at the bottom
            sz = fnum(kv, "size", 30) * self.k; pos = fnum(kv, "position", 0.5); pos2 = fnum(kv, "position2", 0.5)
            base = fnum(kv, "base", 20) * self.k; bh = h - sz
            return [(x, y), (x + w, y), (x + w, y + bh), (x + w * pos + base, y + bh), (x + w * pos2, y + h),
                    (x + w * pos, y + bh), (x, y + bh)]
        if kind == "document":    # wavy bottom edge
            a = h * fnum(kv, "size", 0.3) / 2
            pts = [(x + w, y + h - a)] + [(x + w - w * t / 24, y + h - a + a * math.sin(math.pi * 2 * t / 24)) for t in range(25)]
            return [(x, y), (x + w, y)] + pts
        if kind == "trapezoid":
            s = w * fnum(kv, "size", 0.2)
            return [(x + s, y), (x + w - s, y), (x + w, y + h), (x, y + h)]
        return None

    def draw_vertex(self, c):
        tokens, kv = parse_style(c.get("style"))
        x, y, w, h = self.abs_geo(c.get("id"))
        X, Y, Wd, Ht = self.K(x), self.K(y), self.K(w), self.K(h)
        shape = kv.get("shape") or next((t for t in tokens if t in ("ellipse", "rhombus", "triangle", "text",
                                                                    "image", "swimlane", "line")), "rect")
        if "mxgraph.basic.star" in (kv.get("shape") or ""):
            shape = "star"
        if "group" in tokens:
            return
        fill = self.color(kv, "fillColor", None, ("opacity", "fillOpacity"))
        stroke = self.color(kv, "strokeColor", "#000000", ("opacity", "strokeOpacity"))
        if "text" in tokens:
            fill = self.color(kv, "fillColor", None, ("opacity", "fillOpacity")) if kv.get("fillColor") not in (None, "none") else None
            stroke = None if kv.get("strokeColor") in (None, "none") else stroke
        sw = self.stroke_w(kv)
        dashed = kv.get("dashed") == "1"
        if shape == "image":
            self.draw_image(kv, X, Y, Wd, Ht)
        elif shape.startswith("stencil("):
            self.draw_stencil(shape, X, Y, Wd, Ht, fill, stroke, sw)
        elif shape in ("cylinder3", "cylinder"):   # body + bottom arc + top ellipse
            e = min(fnum(kv, "size", 15) * self.k * 2, Ht / 2)
            if fill:
                self.draw.rectangle([X, Y + e / 2, X + Wd, Y + Ht - e / 2], fill=fill)
                self.draw.ellipse([X, Y + Ht - e, X + Wd, Y + Ht], fill=fill)
                self.draw.ellipse([X, Y, X + Wd, Y + e], fill=fill)
            if stroke:
                self.draw.line([(X, Y + e / 2), (X, Y + Ht - e / 2)], fill=stroke, width=sw)
                self.draw.line([(X + Wd, Y + e / 2), (X + Wd, Y + Ht - e / 2)], fill=stroke, width=sw)
                self.draw.arc([X, Y + Ht - e, X + Wd, Y + Ht], 0, 180, fill=stroke, width=sw)
                self.draw.ellipse([X, Y, X + Wd, Y + e], outline=stroke, width=sw)
        elif shape in ("ellipse", "doubleEllipse") or "ellipse" in tokens:
            self.draw.ellipse([X, Y, X + Wd, Y + Ht], fill=fill, outline=None)
            if stroke and dashed:
                ring = [(X + Wd / 2 + Wd / 2 * math.cos(t / 72 * math.tau), Y + Ht / 2 + Ht / 2 * math.sin(t / 72 * math.tau)) for t in range(73)]
                self.polyline(ring, stroke, sw, True, kv.get("dashPattern", "3 3"))
            elif stroke:
                self.draw.ellipse([X, Y, X + Wd, Y + Ht], outline=stroke, width=sw)
        elif shape in ("star", "triangle", "rhombus", "hexagon", "parallelogram", "trapezoid", "step", "note",
                       "callout", "document") or \
                self.shape_poly(shape, X, Y, Wd, Ht, kv):
            pts = self.shape_poly(shape, X, Y, Wd, Ht, kv) or [(X, Y), (X + Wd, Y), (X + Wd, Y + Ht), (X, Y + Ht)]
            self.draw.polygon(pts, fill=fill)
            if stroke:
                self.polyline(pts + pts[:1], stroke, sw, dashed, kv.get("dashPattern", "3 3"))
        elif shape == "line":
            self.draw.line([(X, Y + Ht / 2), (X + Wd, Y + Ht / 2)], fill=stroke, width=sw)
        elif "text" not in tokens or fill or stroke:
            r = 0
            if kv.get("rounded") == "1":
                r = (fnum(kv, "arcSize", 16) / 2 * self.k if kv.get("absoluteArcSize") == "1"
                     else min(Wd, Ht) * fnum(kv, "arcSize", 15) / 100)
                r = max(0, min(r, (min(Wd, Ht) - 4) / 2))
            box = [X, Y, X + Wd, Y + Ht]
            g2 = self.color(kv, "gradientColor", None, ("opacity", "fillOpacity"))
            if fill and g2:   # gradient fill (south/north/east/west) drawn as strips inside a rounded mask
                horiz = kv.get("gradientDirection", "south") in ("east", "west")
                flip = kv.get("gradientDirection", "south") in ("north", "west")
                n = int(Wd if horiz else Ht) or 1
                layer = Image.new("RGBA", (max(1, int(Wd)), max(1, int(Ht))), (0, 0, 0, 0))
                ld = ImageDraw.Draw(layer)
                for i in range(n):
                    t = i / max(1, n - 1)
                    t = 1 - t if flip else t
                    col = tuple(int(fill[j] + (g2[j] - fill[j]) * t) for j in range(4))
                    ld.line([(i, 0), (i, Ht)] if horiz else [(0, i), (Wd, i)], fill=col)
                mask = Image.new("L", layer.size, 0)
                ImageDraw.Draw(mask).rounded_rectangle([0, 0, layer.width - 1, layer.height - 1], radius=r, fill=255)
                alpha = Image.composite(layer.split()[3], Image.new("L", layer.size, 0), mask)
                layer.putalpha(alpha)
                self.img.paste(layer, (int(X), int(Y)), layer)
            elif fill:
                self.draw.rounded_rectangle(box, radius=r, fill=fill)
            if stroke and kv.get("strokeColor") != "none":
                if dashed:
                    self.polyline([(X, Y), (X + Wd, Y), (X + Wd, Y + Ht), (X, Y + Ht), (X, Y)], stroke, sw, True,
                                  kv.get("dashPattern", "3 3"))
                else:
                    self.draw.rounded_rectangle(box, radius=r, outline=stroke, width=sw)
        self.draw_label(c.get("value") or "", kv, tokens, X, Y, Wd, Ht)

    def draw_stencil(self, value, X, Y, Wd, Ht, fill, stroke, sw):
        """Inline draw.io stencils (paths of move/line/curve/quad/close), e.g. pictograms."""
        try:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            from pictograms import read_stencil
            paths, (gw, gh) = read_stencil(value)
        except Exception:                       # noqa: BLE001 - unknown stencil: draw its box
            self.draw.rectangle([X, Y, X + Wd, Y + Ht], outline=stroke, width=sw); return
        T = lambda x, y: (X + x * Wd / gw, Y + y * Ht / gh)
        for seg in paths:
            d = "".join(s[0] + " ".join(f"{v:.4f}" for v in s[1:]) for s in seg)
            for pts, closed in parse_path(d):
                pts = [T(*p) for p in pts]
                if len(pts) < 2:
                    continue
                if fill and closed:
                    self.draw.polygon(pts, fill=fill)
                if stroke:
                    self.draw.line(pts + (pts[:2] if closed else []), fill=stroke, width=max(1, sw), joint="curve")
                    if sw > 2 and not closed:   # round caps
                        for px, py in (pts[0], pts[-1]):
                            self.draw.ellipse([px - sw / 2, py - sw / 2, px + sw / 2, py + sw / 2], fill=stroke)

    # ---- images (raster + the SVG subset drawio_kit emits)
    def draw_image(self, kv, X, Y, Wd, Ht):
        src = kv.get("image", "")
        m = re.match(r"data:image/([\w+.-]+)[,;](?:base64,)?(.*)", src, re.S)
        if not m or Wd < 1 or Ht < 1:
            return
        kind, data = m.group(1), m.group(2)
        try:
            raw = base64.b64decode(data + "=" * (-len(data) % 4))
        except Exception:
            return
        if kind.startswith("svg"):
            self.draw_svg(raw.decode("utf-8", "replace"), X, Y, Wd, Ht, kv)
        else:
            try:
                im = Image.open(io.BytesIO(raw)).convert("RGBA").resize((max(1, int(Wd)), max(1, int(Ht))), Image.LANCZOS)
                self.img.paste(im, (int(X), int(Y)), im)
            except Exception:
                return
        if kv.get("imageBorder"):
            self.draw.rectangle([X, Y, X + Wd, Y + Ht], outline=hex2rgba(kv["imageBorder"]), width=max(1, int(self.k)))

    def draw_svg(self, svg, X, Y, Wd, Ht, kv):
        try:
            root = ET.fromstring(svg)
        except ET.ParseError:
            return
        vb = [float(v) for v in re.split(r"[ ,]+", root.get("viewBox", "").strip())] if root.get("viewBox") else \
            [0, 0, float(re.sub(r"[^\d.]", "", root.get("width", "100"))), float(re.sub(r"[^\d.]", "", root.get("height", "100")))]
        sx, sy = Wd / vb[2], Ht / vb[3]
        op = fnum(kv, "opacity", 100) / 100

        def T(px, py):
            return (X + (px - vb[0]) * sx, Y + (py - vb[1]) * sy)
        for el in root.iter():
            tag = el.tag.split("}")[-1]
            if tag not in ("polygon", "polyline", "circle", "path", "rect", "ellipse", "line"):
                continue
            fill = hex2rgba(el.get("fill", "#000000" if tag != "polyline" else "none"),
                            255 * float(el.get("fill-opacity", 1)) * float(el.get("opacity", 1)) * op)
            stroke = hex2rgba(el.get("stroke", "none"), 255 * float(el.get("stroke-opacity", 1)) * float(el.get("opacity", 1)) * op)
            sw = max(1, int(round(float(el.get("stroke-width", 1)) * sx)))
            dash = el.get("stroke-dasharray")
            polys = []
            if tag in ("polygon", "polyline"):
                nums = [float(v) for v in re.split(r"[ ,]+", el.get("points", "").strip()) if v]
                polys = [([T(nums[i], nums[i + 1]) for i in range(0, len(nums) - 1, 2)], tag == "polygon")]
            elif tag == "line":
                polys = [([T(float(el.get("x1", 0)), float(el.get("y1", 0))), T(float(el.get("x2", 0)), float(el.get("y2", 0)))], False)]
            elif tag == "rect":
                x0, y0 = float(el.get("x", 0)), float(el.get("y", 0)); w0, h0 = float(el.get("width", 0)), float(el.get("height", 0))
                polys = [([T(x0, y0), T(x0 + w0, y0), T(x0 + w0, y0 + h0), T(x0, y0 + h0)], True)]
            elif tag in ("circle", "ellipse"):
                cx, cy = float(el.get("cx", 0)), float(el.get("cy", 0))
                rx = float(el.get("r", el.get("rx", 0))); ry = float(el.get("r", el.get("ry", 0)))
                polys = [([T(cx + rx * math.cos(t / 24 * math.tau), cy + ry * math.sin(t / 24 * math.tau)) for t in range(24)], True)]
            elif tag == "path":
                polys = [(list(map(lambda p: T(*p), sp)), closed) for sp, closed in parse_path(el.get("d", ""))]
            for pts, closed in polys:
                if len(pts) < 2:
                    continue
                if closed and fill:
                    self.draw.polygon(pts, fill=fill)
                if stroke:
                    self.polyline(pts + (pts[:1] if closed else []), stroke, sw, bool(dash), (dash or "3 3").replace(",", " "))

    # ---- labels
    def draw_label(self, value, kv, tokens, X, Y, Wd, Ht):
        if not value:
            return
        if self.math:   # whole-label LaTeX ($$...$$ or \(...\)) -> mathtext image
            plain = html.unescape(re.sub(r"<[^>]+>", "", value)).strip()
            m = re.fullmatch(r"\$\$(.+)\$\$|\\\((.+)\\\)", plain, re.S)
            if m:
                col = kv.get("fontColor", "#000000")
                im = render_math(m.group(1) or m.group(2), fnum(kv, "fontSize", 11) * self.k, col if col.startswith("#") else "#000000")
                if im is not None:
                    al = kv.get("align", "center")
                    px = {"left": X, "right": X + Wd - im.width}.get(al, X + (Wd - im.width) / 2)
                    self.img.paste(im, (int(px), int(Y + (Ht - im.height) / 2)), im)
                    return
        is_html = kv.get("html") == "1"
        lines = html_lines(value) if is_html else html_lines(value, raw_text=True)
        fam = kv.get("fontFamily", "Helvetica")
        size = fnum(kv, "fontSize", 11)
        fstyle = int(fnum(kv, "fontStyle", 0))
        base_color = kv.get("fontColor", "#000000")
        alpha = 255 * fnum(kv, "textOpacity", 100) / 100 * fnum(kv, "opacity", 100) / 100
        spacing = fnum(kv, "spacing", 2)
        pad = {s: (spacing + fnum(kv, "spacing" + s.capitalize(), 0)) * self.k for s in ("left", "right", "top", "bottom")}
        if kv.get("verticalLabelPosition") == "bottom":
            Y, Ht = Y + Ht, size * 2 * self.k
        avail = Wd - pad["left"] - pad["right"]
        # segment fonts
        def seg_font(sg):
            b = bool(fstyle & 1) or sg.get("bold"); i = bool(fstyle & 2) or sg.get("italic")
            sz = (sg.get("size") or size) * self.k
            path = find_font_file(fam, b, i)
            try:
                return ImageFont.truetype(path, max(1, int(round(sz)))) if path else ImageFont.load_default()
            except Exception:
                return ImageFont.load_default()
        # word wrap
        if kv.get("whiteSpace") == "wrap" and avail > 0:
            wrapped = []
            for line in lines:
                cur, cur_w = [], 0.0
                words = []
                for sg in line:
                    # keep inline math atomic: "\(Q_{a}\geq 0.65\)" must not split at its spaces
                    for tok in re.split(r"(\\\(.+?\\\)|\s+)", sg["text"]):
                        if tok:
                            words.append(dict(sg, text=tok))
                for wd in words:
                    mm = re.fullmatch(r"(.*?)\\\((.+?)\\\)(.*)", wd["text"])
                    if mm:   # token containing inline math: measure the rendered math
                        mi = render_math(mm.group(2), (wd.get("size") or size) * self.k)
                        ww = (mi.width if mi is not None else 0) + seg_font(wd).getlength(mm.group(1) + mm.group(3))
                    else:
                        ww = seg_font(wd).getlength(wd["text"])
                    if cur and cur_w + ww > avail + 1 and not wd["text"].isspace():
                        wrapped.append(cur); cur, cur_w = [], 0.0
                    if not cur and wd["text"].isspace():
                        continue
                    cur.append(wd); cur_w += ww
                wrapped.append(cur)
            lines = wrapped
        lh = size * 1.2 * self.k
        total_h = lh * len(lines)
        va = kv.get("verticalAlign", "middle")
        top = {"top": Y + pad["top"], "bottom": Y + Ht - pad["bottom"] - total_h}.get(va, Y + (Ht - total_h) / 2)
        align = kv.get("align", "center")
        rot = fnum(kv, "rotation", 0)
        layer, ox, oy = (None, 0, 0)
        if rot:
            layer = Image.new("RGBA", (int(Wd) + 4, int(Ht) + 4), (0, 0, 0, 0))
            ldraw = ImageDraw.Draw(layer)
            ox, oy = X, Y
        else:
            ldraw = self.draw
        for i, line in enumerate(lines):
            # expand emoji into their own segments (no emoji font is assumed: drawn as placeholders)
            line = [dict(sg, text=run, emoji=e) for sg in line for e, run in split_emoji(sg["text"])]
            # inline LaTeX \( ... \) -> math segments rendered with mathtext
            ml = []
            for sg in line:
                parts = re.split(r"\\\((.+?)\\\)", sg["text"]) if not sg.get("emoji") else [sg["text"]]
                for pi, p in enumerate(parts):
                    if p:
                        ml.append(dict(sg, text=p, math=(pi % 2 == 1)))
            line = ml
            fonts = [seg_font(sg) for sg in line]
            mims = [render_math(sg["text"], (sg.get("size") or size) * self.k, sg.get("color") or (base_color if base_color.startswith("#") else "#000000"))
                    if sg.get("math") else None for sg in line]
            widths = [mi.width if mi is not None else f.size * 1.05 if sg.get("emoji") else f.getlength(sg["text"])
                      for f, sg, mi in zip(fonts, line, mims)]
            lw = sum(widths)
            x0 = {"left": X + pad["left"], "right": X + Wd - pad["right"] - lw}.get(align, X + (Wd - lw) / 2)
            yb = top + i * lh + lh / 2
            cx = x0
            for f, sg, wdt, mi in zip(fonts, line, widths, mims):
                col = hex2rgba(sg.get("color") or base_color, alpha) or (0, 0, 0, int(alpha))
                if mi is not None:
                    tgt = layer if rot and layer is not None else self.img
                    tgt.paste(mi, (int(cx - ox), int(yb - oy - mi.height / 2)), mi)
                    cx += wdt
                    continue
                if sg.get("emoji"):   # icon placeholder: soft rounded square the size of the glyph
                    r = f.size * 0.45
                    ldraw.rounded_rectangle([cx - ox + wdt / 2 - r, yb - oy - r, cx - ox + wdt / 2 + r, yb - oy + r],
                                            radius=r * 0.35, fill=(150, 160, 175, int(alpha * 0.45)),
                                            outline=(90, 100, 115, int(alpha * 0.8)), width=max(1, int(self.k)))
                    cx += wdt
                    continue
                ldraw.text((cx - ox, yb - oy), sg["text"], font=f, fill=col, anchor="lm")
                if (fstyle & 4) or sg.get("underline"):
                    ldraw.line([(cx - ox, yb - oy + f.size * 0.55), (cx - ox + wdt, yb - oy + f.size * 0.55)], fill=col, width=max(1, int(self.k)))
                cx += wdt
        if rot and layer is not None:
            layer = layer.rotate(-rot, expand=True, resample=Image.BICUBIC)
            cxp, cyp = X + Wd / 2, Y + Ht / 2
            self.img.paste(layer, (int(cxp - layer.width / 2), int(cyp - layer.height / 2)), layer)

    # ---- edges
    def endpoint(self, cid, toward, frac=None):
        x, y, w, h = self.abs_geo(cid)
        if frac is not None:
            return (x + w * frac[0], y + h * frac[1])
        cx, cy = x + w / 2, y + h / 2
        dx, dy = toward[0] - cx, toward[1] - cy
        if dx == 0 and dy == 0:
            return (cx, cy)
        tokens, kv = parse_style(self.by_id[cid].get("style"))
        if "ellipse" in tokens or "star" in (kv.get("shape") or ""):
            a = math.atan2(dy, dx)
            return (cx + w / 2 * math.cos(a), cy + h / 2 * math.sin(a))
        sx = (w / 2) / abs(dx) if dx else float("inf")
        sy = (h / 2) / abs(dy) if dy else float("inf")
        s = min(sx, sy)
        return (cx + dx * s, cy + dy * s)

    def draw_edge(self, c):
        tokens, kv = parse_style(c.get("style"))
        g = c.find("mxGeometry")
        if g is None:
            return
        sp = g.find("mxPoint[@as='sourcePoint']"); tp = g.find("mxPoint[@as='targetPoint']")
        arr = g.find("Array[@as='points']")
        way = [(fnum(p.attrib, "x", 0), fnum(p.attrib, "y", 0)) for p in arr] if arr is not None else []
        src, tgt = c.get("source"), c.get("target")

        def frac(prefix):
            return (fnum(kv, prefix + "X", 0.5), fnum(kv, prefix + "Y", 0.5)) if prefix + "X" in kv else None
        if src and src in self.by_id:
            sx, sy, sw_, sh_ = self.abs_geo(src)
            ref = way[0] if way else (self.abs_geo(tgt)[0] + self.abs_geo(tgt)[2] / 2, self.abs_geo(tgt)[1] + self.abs_geo(tgt)[3] / 2) if tgt in self.by_id else \
                ((fnum(tp.attrib, "x", 0), fnum(tp.attrib, "y", 0)) if tp is not None else (sx, sy))
            p0 = self.endpoint(src, ref, frac("exit"))
        else:
            p0 = (fnum(sp.attrib, "x", 0), fnum(sp.attrib, "y", 0)) if sp is not None else (0, 0)
        if tgt and tgt in self.by_id:
            ref = way[-1] if way else p0
            p1 = self.endpoint(tgt, ref, frac("entry"))
        else:
            p1 = (fnum(tp.attrib, "x", 0), fnum(tp.attrib, "y", 0)) if tp is not None else p0
        pts = [p0] + way + [p1]
        style = kv.get("edgeStyle", "")
        if kv.get("curved") == "1" and len(pts) > 2:
            pts = drawio_curve(pts)
        elif "orthogonal" in style or "elbow" in style:
            pts = orthogonalize(pts, kv)
        P = [(self.K(x), self.K(y)) for x, y in pts]
        stroke = self.color(kv, "strokeColor", "#000000")
        sw = self.stroke_w(kv)
        if kv.get("shape") == "flexArrow":
            self.draw_flex(P, kv)
            return
        end, start = kv.get("endArrow", "classic"), kv.get("startArrow", "none")
        P2 = list(P)
        if end not in ("none", "") and len(P2) >= 2:
            P2[-1] = self.arrowhead(P2[-2], P2[-1], end, kv.get("endFill", "1") != "0", fnum(kv, "endSize", 6), stroke, sw)
        if start not in ("none", "") and len(P2) >= 2:
            P2[0] = self.arrowhead(P2[1], P2[0], start, kv.get("startFill", "1") != "0", fnum(kv, "startSize", 6), stroke, sw)
        self.polyline(P2, stroke, sw, kv.get("dashed") == "1", kv.get("dashPattern", "3 3"))
        if c.get("value"):
            mid = P[len(P) // 2] if len(P) > 2 else ((P[0][0] + P[-1][0]) / 2, (P[0][1] + P[-1][1]) / 2)
            w = 200 * self.k
            self.draw_label(c.get("value"), dict(kv, align="center", verticalAlign="middle"), tokens,
                            mid[0] - w / 2, mid[1] - 10 * self.k, w, 20 * self.k)

    def arrowhead(self, a, b, kind, filled, size, color, sw):
        L = math.dist(a, b)
        if L == 0 or color is None:
            return b
        ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        ln = (size * 1.5) * self.k + sw * 0.5
        hw = (size * 0.6) * self.k + sw * 0.5
        base = (b[0] - ux * ln, b[1] - uy * ln)
        left = (base[0] - uy * hw, base[1] + ux * hw); right = (base[0] + uy * hw, base[1] - ux * hw)
        if kind == "oval":
            r = hw
            self.draw.ellipse([b[0] - r, b[1] - r, b[0] + r, b[1] + r], fill=color if filled else None, outline=color)
            return (b[0] - ux * r, b[1] - uy * r)
        if kind == "diamond":
            mid = (b[0] - ux * ln / 2, b[1] - uy * ln / 2)
            pts = [b, (mid[0] - uy * hw, mid[1] + ux * hw), base, (mid[0] + uy * hw, mid[1] - ux * hw)]
        elif kind == "classic":
            notch = (b[0] - ux * ln * 0.7, b[1] - uy * ln * 0.7)
            pts = [b, left, notch, right]; base = notch
        elif kind in ("open", "dash"):
            self.draw.line([left, b, right], fill=color, width=sw)
            return b
        else:
            pts = [b, left, right]
        self.draw.polygon(pts, fill=color if filled else None, outline=color)
        return base

    def draw_flex(self, P, kv):
        fill = self.color(kv, "fillColor", "#ffffff"); stroke = self.color(kv, "strokeColor", "#000000")
        width = fnum(kv, "width", 10) * self.k
        ew = fnum(kv, "endWidth", 20) * self.k
        es = fnum(kv, "endSize", 7) * self.k * 2
        if len(P) < 2:
            return
        b, a = P[-1], P[-2]
        L = math.dist(a, b) or 1
        ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        base = (b[0] - ux * es, b[1] - uy * es)
        body = P[:-1] + [base]
        self.draw.line(body, fill=fill, width=int(width), joint="curve")
        hw = (width + ew) / 2
        self.draw.polygon([b, (base[0] - uy * hw, base[1] + ux * hw), (base[0] + uy * hw, base[1] - ux * hw)], fill=fill, outline=stroke)

    # ---- main
    def render(self):
        for c, _ in self.cells:
            if c.get("vertex") == "1":
                self.draw_vertex(c)
            elif c.get("edge") == "1":
                self.draw_edge(c)
        return self.img.resize((self.W // SS, self.H // SS), Image.LANCZOS)


def drawio_curve(pts, n=14):
    """draw.io 'curved=1': waypoints act as quadratic CONTROL points; the curve passes through the
    midpoints between consecutive waypoints (and the two end points), not through the waypoints."""
    p0, way, p1 = pts[0], pts[1:-1], pts[-1]
    if not way:
        return pts
    anchors = [p0] + [((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b in zip(way, way[1:])] + [p1]
    out = [p0]
    for i, c in enumerate(way):
        a, b = anchors[i], anchors[i + 1]
        for k in range(1, n + 1):
            t = k / n
            out.append(((1 - t) ** 2 * a[0] + 2 * (1 - t) * t * c[0] + t * t * b[0],
                        (1 - t) ** 2 * a[1] + 2 * (1 - t) * t * c[1] + t * t * b[1]))
    return out


def _is_emoji(ch):
    o = ord(ch)
    return o >= 0x1F000 or 0x2600 <= o <= 0x27BF or 0x2B00 <= o <= 0x2BFF or 0x1F900 <= o


def split_emoji(text):
    """Split into (is_emoji, run) pieces; variation selectors / ZWJ are dropped."""
    out = []
    for ch in text:
        if ch in "\ufe0f\u200d":
            continue
        e = _is_emoji(ch)
        if out and out[-1][0] == e and not e:
            out[-1] = (e, out[-1][1] + ch)
        else:
            out.append((e, ch))
    return out


def orthogonalize(pts, kv):
    """Approximate draw.io orthogonal routing: axis-aligned segments honoring exit/entry sides."""
    def side_dir(prefix):
        if prefix + "X" not in kv:
            return None
        fx, fy = fnum(kv, prefix + "X", 0.5), fnum(kv, prefix + "Y", 0.5)
        return "h" if fx in (0.0, 1.0) and 0 < fy < 1 else "v" if fy in (0.0, 1.0) else None
    p0, p1 = pts[0], pts[-1]
    if len(pts) == 2:
        d0 = side_dir("exit") or ("h" if abs(p1[0] - p0[0]) >= abs(p1[1] - p0[1]) else "v")
        d1 = side_dir("entry") or d0
        if p0[0] == p1[0] or p0[1] == p1[1]:
            return pts
        if d0 == "h" and d1 == "h":
            mx = (p0[0] + p1[0]) / 2
            return [p0, (mx, p0[1]), (mx, p1[1]), p1]
        if d0 == "v" and d1 == "v":
            my = (p0[1] + p1[1]) / 2
            return [p0, (p0[0], my), (p1[0], my), p1]
        return [p0, (p1[0], p0[1]), p1] if d0 == "h" else [p0, (p0[0], p1[1]), p1]
    out = [p0]
    horiz = (side_dir("exit") or "h") == "h"
    for p in pts[1:]:
        q = out[-1]
        if q[0] != p[0] and q[1] != p[1]:
            out.append((p[0], q[1]) if horiz else (q[0], p[1]))
        out.append(p)
        horiz = not horiz
    return out


def parse_path(d):
    """Minimal SVG path parser (M L H V C Q Z, abs + rel) -> list of (points, closed)."""
    toks = re.findall(r"[MLHVCQZmlhvcqz]|-?\d*\.?\d+(?:e-?\d+)?", d)
    paths, cur, pos, start, i, cmd = [], [], (0.0, 0.0), (0.0, 0.0), 0, None

    def num():
        nonlocal i
        v = float(toks[i]); i += 1; return v
    while i < len(toks):
        if re.match(r"[A-Za-z]", toks[i]):
            cmd = toks[i]; i += 1
            if cmd in "Zz":
                if cur: paths.append((cur, True)); cur = []
                pos = start; continue
        rel = cmd.islower()
        C = cmd.upper()
        ox, oy = pos if rel else (0, 0)
        if C == "M":
            if cur: paths.append((cur, False))
            pos = (ox + num(), oy + num()); start = pos; cur = [pos]; cmd = "l" if rel else "L"
        elif C == "L":
            pos = (ox + num(), oy + num()); cur.append(pos)
        elif C == "H":
            pos = ((pos[0] if rel else 0) + num(), pos[1]); cur.append(pos)
        elif C == "V":
            pos = (pos[0], (pos[1] if rel else 0) + num()); cur.append(pos)
        elif C in "CQ":
            n = 3 if C == "C" else 2
            ctrl = [(ox + num(), oy + num()) for _ in range(n)]
            p0 = pos
            for k in range(1, 13):
                t = k / 12
                if C == "C":
                    p = tuple((1 - t) ** 3 * p0[j] + 3 * (1 - t) ** 2 * t * ctrl[0][j] + 3 * (1 - t) * t * t * ctrl[1][j] + t ** 3 * ctrl[2][j] for j in (0, 1))
                else:
                    p = tuple((1 - t) ** 2 * p0[j] + 2 * (1 - t) * t * ctrl[0][j] + t * t * ctrl[1][j] for j in (0, 1))
                cur.append(p)
            pos = ctrl[-1]
        else:
            i += 1
    if cur:
        paths.append((cur, False))
    return paths


def render_kit(path, out, scale=1.0, width=None, dpi=None):
    model = load_model(path)
    if dpi and (scale == 1.0 or scale is None):
        scale = dpi / 72.0
    img = Renderer(model, scale).render()
    if width and img.width != width:
        img = img.resize((width, round(img.height * width / img.width)), Image.LANCZOS)
    import time
    for attempt in range(5):
        try:
            save_kw = {"dpi": (dpi, dpi)} if dpi else {}
            img.save(out, **save_kw)
            break
        except OSError:
            if attempt == 4:
                raise
            time.sleep(0.2)
    return out


def render_drawio_cli(path, out, scale=1.0):
    exe = shutil.which("drawio") or shutil.which("draw.io")
    if not exe and sys.platform.startswith("win"):
        cand = os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "draw.io", "draw.io.exe")
        if os.path.exists(cand):
            exe = cand
    if not exe:
        raise SystemExit("draw.io CLI not found (install draw.io desktop) — use --engine kit")
    cmd = [exe, "--export", "--format", "png", "--scale", str(scale), "--output", out, path, "--no-sandbox"]
    if not os.environ.get("DISPLAY") and shutil.which("xvfb-run"):
        cmd = ["xvfb-run", "-a"] + cmd
    subprocess.run(cmd, check=True, capture_output=True, timeout=180)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("drawio")
    ap.add_argument("-o", "--out", default=None)
    ap.add_argument("--scale", type=float, default=1.0, help="output px per draw.io unit")
    ap.add_argument("--dpi", type=int, default=None, help="output DPI (e.g. 300 for print-ready PNG exports)")
    ap.add_argument("--width", type=int, default=None, help="resize output to this width (match source)")
    ap.add_argument("--engine", choices=["kit", "drawio"], default="kit")
    a = ap.parse_args()
    out = a.out or os.path.splitext(a.drawio)[0] + ".preview.png"
    if a.engine == "drawio":
        scale = (a.dpi / 72.0) if (a.dpi and a.scale == 1.0) else a.scale
        render_drawio_cli(a.drawio, out, scale)
    else:
        render_kit(a.drawio, out, a.scale, a.width, a.dpi)
    print("wrote", out)


if __name__ == "__main__":
    main()
'''

# ================================================================================================
FILES['scripts/repair_drawio.py'] = r'''#!/usr/bin/env python3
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
'''

# ================================================================================================
FILES['scripts/report.py'] = r'''#!/usr/bin/env python3
"""
report.py — final before/after report and exports for an enhanced figure.

    python report.py WORK_DIR [--export pdf,svg,png] [--dpi 300]

Writes WORK_DIR/before_after.png (screen previews + actual-print-size previews, with audit scores),
WORK_DIR/REPORT.md (brief summary, audit table before/after, CHANGES.md, remaining issues), and
exports next to the figure. Export names replace '#' with '_' (LaTeX \\includegraphics and URLs
break on '#'): <stem>_ENHANCED.pdf / .svg / .png. Vector export needs the draw.io desktop CLI;
without it a high-resolution PNG is rendered with the built-in previewer (no MathJax / no vector).
"""
from __future__ import annotations

import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):
    _sys.stdout.reconfigure(encoding="utf-8")
import argparse
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
from audit_drawio import audit, load_yaml, print_preview, write_report  # noqa: E402


def drawio_cli():
    exe = shutil.which("drawio") or shutil.which("draw.io")
    if not exe and sys.platform.startswith("win"):
        cand = os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "draw.io", "draw.io.exe")
        if os.path.exists(cand):
            exe = cand
    return exe


def export(src, dst, fmt, scale=1.0):
    exe = drawio_cli()
    if not exe:
        return False
    cmd = [exe, "--export", "--format", fmt, "--crop", "--output", dst, src, "--no-sandbox"]
    if fmt == "png":
        cmd[4:4] = ["--scale", str(scale)]
    if fmt == "svg":
        cmd.insert(4, "--embed-svg-images")
    if not os.environ.get("DISPLAY") and shutil.which("xvfb-run"):
        cmd = ["xvfb-run", "-a"] + cmd
    try:
        subprocess.run(cmd, check=True, capture_output=True, timeout=240)
        return os.path.exists(dst)
    except Exception:
        return False


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("work"); ap.add_argument("--export", default="pdf,svg,png"); ap.add_argument("--dpi", type=int, default=300)
    a = ap.parse_args()
    work = os.path.abspath(a.work)
    ctx = json.load(open(os.path.join(work, "context.json"), encoding="utf-8"))
    brief = load_yaml(os.path.join(work, "brief.yaml"))
    out = brief["figure"]["output"]
    theme = brief.get("style", {}).get("theme") or ctx["theme"]
    from render_preview import render_kit
    render_kit(out, os.path.join(work, "after.png"), scale=1.5)
    accepted = (brief.get("review") or {}).get("accepted_warnings", []) or []
    rb = audit(ctx["figure"], brief.get("target"), theme)
    ra = audit(out, brief.get("target"), theme, accepted, reference=ctx["figure"])
    write_report(rb, work, "before"); write_report(ra, work, "after")
    w_in = ra["brief"]["width_in"]
    print_preview(ctx["figure"], work, "before", w_in); print_preview(out, work, "after", w_in)

    from PIL import Image, ImageDraw, ImageFont
    from drawio_kit import find_font_file
    B = ImageFont.truetype(find_font_file("Helvetica", bold=True), 26); R = ImageFont.truetype(find_font_file("Helvetica"), 20)
    ims = [Image.open(os.path.join(work, p)).convert("RGB") for p in ("before.png", "after.png", "before_print_preview.png", "after_print_preview.png")]
    colw = 900
    big = [im.resize((colw, int(im.height * colw / im.width))) for im in ims[:2]]
    small = [im if im.width <= colw else im.resize((colw, int(im.height * colw / im.width))) for im in ims[2:]]
    scaled = any(im.width > colw for im in ims[2:])
    H = 70 + max(i.height for i in big) + 90 + max(i.height for i in small) + 40
    W = 60 + 2 * colw + 40
    sheet = Image.new("RGB", (W, H), "#eef1f5"); dr = ImageDraw.Draw(sheet)
    for k, (im, lab, r) in enumerate(zip(big, ("BEFORE", "AFTER  (#ENHANCED)"), (rb, ra))):
        x = 30 + k * (colw + 40)
        dr.text((x, 20), f"{lab} — readiness {r['score']}/100, {r['n_issues']} issues", font=B, fill="#19355d")
        sheet.paste(im, (x, 60)); dr.rectangle([x, 60, x + im.width, 60 + im.height], outline="#a4a4a4", width=2)
    y = 60 + max(i.height for i in big) + 30
    for k, im in enumerate(small):
        x = 30 + k * (colw + 40)
        dr.text((x, y), f"print size {w_in} in at 150 dpi" + (" (scaled to fit this sheet)" if scaled else ""), font=R, fill="#333333")
        sheet.paste(im, (x, y + 34)); dr.rectangle([x, y + 34, x + im.width, y + 34 + im.height], outline="#a4a4a4", width=1)
    sheet.save(os.path.join(work, "before_after.png"))

    exported, notes = [], []
    base = os.path.splitext(out)[0].replace("#", "_")
    for fmt in [f.strip() for f in a.export.split(",") if f.strip()]:
        dst = f"{base}.{fmt}"
        if export(out, dst, fmt, scale=a.dpi / 96):
            exported.append(dst)
        elif fmt == "png":
            render_kit(out, dst, width=int(w_in * a.dpi), dpi=a.dpi)
            exported.append(dst); notes.append("PNG rendered with the built-in previewer (approximate; math via matplotlib)")
        else:
            notes.append(f"{fmt.upper()} needs the draw.io desktop CLI (not found) — export from draw.io: File > Export as > {fmt.upper()}")
    changes = open(os.path.join(work, "CHANGES.md"), encoding="utf-8").read() if os.path.exists(os.path.join(work, "CHANGES.md")) else "(none logged)"
    md = [f"# Enhancement report: `{os.path.basename(out)}`", "",
          f"- input: `{ctx['figure']}` ({ctx['origin']})", f"- output: `{out}`",
          f"- target: {brief.get('target', {}).get('venue', '?')} / {w_in} in / min {ra['brief']['min_font_pt']} pt / "
          f"print {brief.get('target', {}).get('print_mode', '?')} / colorblind {brief.get('target', {}).get('colorblind')}",
          f"- purpose: {brief.get('intent', {}).get('purpose', '')} — takeaway: {brief.get('intent', {}).get('takeaway', '')}",
          f"- caption: {brief.get('content', {}).get('caption', '') or '—'}", "",
          "| area | before | after |", "|---|---|---|"]
    for k in ra["issues"]:
        md.append(f"| {k} | {len(rb['issues'][k])} | {len(ra['issues'][k])} |")
    md += [f"| **score** | **{rb['score']}** | **{ra['score']}** |", "", "![before/after](before_after.png)", "",
           "## Changes", "", changes, "", "## Remaining issues", ""]
    md += [f"- [{k}] {x}" for k, v in ra["issues"].items() for x in v] or ["- none"]
    md += ["", "## Exports", ""] + [f"- `{p}`" for p in exported] + [f"- note: {n}" for n in notes]
    open(os.path.join(work, "REPORT.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    print(f"before {rb['score']} -> after {ra['score']}; wrote {os.path.join(work, 'REPORT.md')} and before_after.png")
    for p in exported:
        print("exported", p)
    for n in notes:
        print("note:", n)


if __name__ == "__main__":
    main()
'''

# ================================================================================================
FILES['scripts/start_enhance.py'] = r'''#!/usr/bin/env python3
"""
start_enhance.py — gather everything about a figure and prepare the enhancement work folder.

    python start_enhance.py FIG.drawio [--source-image SRC.png] [--text passage.md]
                            [--artifacts DIR] [--theme THEME.yaml] [--suffix "#ENHANCED"]

Finds associated artifacts automatically:
  image-to-drawio : <stem>_drawio_work/ (config.json, build.py, theme, NOTES.md, inspect/, history)
  text-to-drawio  : the passage folder (passage.md, build.py with VARIANTS, CHOSEN.md, prototypes.md,
                    _work/config.json, theme.yaml in the output root)
Creates  <stem>_enhance_work/  next to the figure with:
  context.json / context.md   origin, artifacts, inventory (labels, colors, fonts, sizes, math, rasters),
                              whether the .drawio was hand-edited after it was generated
  brief.yaml                  pre-filled from context; completed from the interview
  questions.md / .json        the interview, filtered to what is still unknown
  before.png, before_audit.md, before_print_preview.png
  theme.yaml                  theme for the enhanced figure (copy of the original or --theme)
  build_enhanced.py (+ config.json)  copy of the original build script when the rebuild route applies
Output figure (later): <stem>#ENHANCED.drawio next to the input.
"""
from __future__ import annotations

import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):
    _sys.stdout.reconfigure(encoding="utf-8")
import argparse
import glob
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
from audit_drawio import audit, load_yaml, print_preview, write_report  # noqa: E402
from drawio_doc import Doc  # noqa: E402
from enhance import enhanced_path  # noqa: E402


def find_image_artifacts(fig, explicit=None):
    stem = os.path.splitext(fig)[0]
    cands = [explicit] if explicit else [stem + "_drawio_work"]
    for d in cands:
        if d and os.path.exists(os.path.join(d, "config.json")):
            cfg = json.load(open(os.path.join(d, "config.json"), encoding="utf-8"))
            if "source" in cfg:
                return dict(dir=d, cfg=cfg, build=os.path.join(d, "build.py"), notes=os.path.join(d, "NOTES.md"))
    return None


def find_text_artifacts(fig, explicit=None):
    d = explicit or os.path.dirname(fig)
    if not os.path.exists(os.path.join(d, "passage.md")):
        return None
    cfgp = os.path.join(d, "_work", "config.json")
    cfg = json.load(open(cfgp, encoding="utf-8")) if os.path.exists(cfgp) else {}
    key = None
    m = re.match(r"(v\d+)_", os.path.basename(fig))
    if m:
        key = m.group(1)
    chosen = os.path.join(d, "CHOSEN.md")
    if not key and os.path.exists(chosen):
        m = re.search(r"prototype: `(v\d+)_", open(chosen, encoding="utf-8").read())
        key = m.group(1) if m else None
    theme = cfg.get("theme")
    if not theme or not os.path.exists(theme):
        ups = [d, os.path.dirname(d), os.path.dirname(os.path.dirname(d))]
        cands = [os.path.join(u, n) for u in ups for n in ("theme.yaml", "theme.yml", "theme.toml", "theme.json")]
        if cfg.get("scripts"):
            cands.append(os.path.join(os.path.dirname(cfg["scripts"]), "assets", "theme.yaml"))
        cands.append(os.path.join(SKILL, "assets", "theme.yaml"))   # same defaults as text-to-drawio
        theme = next((t for t in cands if os.path.exists(t)), None)
    return dict(dir=d, cfg=cfg, key=key, build=os.path.join(d, "build.py"), passage=os.path.join(d, "passage.md"),
                theme=theme, chosen=chosen if os.path.exists(chosen) else None)


def load_build_module(path, scripts_dir):
    sys.path.insert(0, scripts_dir)
    spec = importlib.util.spec_from_file_location("orig_build_" + str(abs(hash(path))), path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def signature(path):
    doc = Doc.load(path)
    sig = set()
    for c in doc.vertices():
        g = c.abs_geo() or [0, 0, 0, 0]
        sig.add((c.plain[:40], round(g[0]), round(g[1]), round(g[2]), round(g[3]), c.get("fillColor", "")))
    return sig


def rebuild_original(origin, art, tmp):
    """Re-run the original build to a temp file (to detect hand edits). Returns path or None."""
    try:
        if origin == "image-to-drawio":
            cfg = dict(art["cfg"]); out = os.path.join(tmp, "orig.drawio"); cfg["out"] = out
            wd = os.path.join(tmp, "imgwork"); os.makedirs(wd, exist_ok=True)
            shutil.copy(art["build"], os.path.join(wd, "build.py"))
            json.dump(cfg, open(os.path.join(wd, "config.json"), "w", encoding="utf-8"))
            subprocess.run([sys.executable, os.path.join(wd, "build.py")], check=True, capture_output=True, timeout=300)
            return out
        if origin == "text-to-drawio" and art.get("key"):
            from drawio_kit import Diagram, Theme
            m = load_build_module(art["build"], art["cfg"].get("scripts", HERE))
            v = next(v for v in m.VARIANTS if v["key"] == art["key"])
            d = Diagram(*v["size"], theme=Theme.load(art["theme"]), scale=v.get("scale", 1.0))
            v["build"](d)
            out = os.path.join(tmp, "orig.drawio"); d.save(out, quiet=True)
            return out
    except Exception as e:
        print("  (could not rebuild the original for comparison:", str(e).splitlines()[-1] if str(e) else e, ")")
    return None


def inventory(doc):
    v = doc.vertices()
    labels = [c for c in v if c.plain]
    sizes, fams, colors = {}, {}, {}
    for c in labels:
        sizes[c.get("fontSize", "11")] = sizes.get(c.get("fontSize", "11"), 0) + 1
        if not c.is_math:
            fams[c.get("fontFamily", "Helvetica")] = fams.get(c.get("fontFamily", "Helvetica"), 0) + 1
    for c in doc.cells:
        for k in ("fillColor", "strokeColor", "fontColor"):
            x = c.get(k)
            if x and x.startswith("#"):
                colors[x.lower()] = colors.get(x.lower(), 0) + 1
    rasters = [c.id for c in v if c.is_image and re.match(r"data:image/(png|jpe?g|webp)", c.get("image", ""))]
    svgs = [c.id for c in v if c.is_image and "svg+xml" in c.get("image", "")]
    maths = [c.plain for c in v if c.is_math]
    uni = [c.plain for c in labels if not c.is_math and re.search("[λθαβγδσμπΣΔ∑∫≤≥×∈]", c.plain)]
    panels = [c.plain for c in labels if re.match(r"^\(?[a-dA-D1-4][\).]\s", c.plain)]
    pw = doc.page[0]
    emph = sorted((c for c in v if c.plain and not c.is_text and c.abs_geo() and c.abs_geo()[2] < 0.35 * pw
                   and c.get("fillColor", "").lower() not in ("", "none", "#ffffff")),
                  key=lambda c: (-float(c.get("fontStyle", 0) == "1" or "<b>" in c.value), -float(c.get("fontSize", 11))))
    cand = []
    for c in emph + [c for c in labels if c not in emph]:
        t = c.plain.replace("\n", " ")
        if 2 < len(t) <= 40 and t not in cand and not c.is_math:
            cand.append(t)
        if len(cand) >= 3:
            break
    return dict(vertices=len(v), edges=len(doc.edges()), groups=sum(c.is_group for c in doc.cells), labels=len(labels),
                label_texts=[c.plain for c in labels][:80], font_sizes=sizes, font_families=fams, colors=colors,
                raster_images=rasters, svg_layers=svgs, math_labels=maths, unicode_math_labels=uni, panel_labels=panels,
                candidate_emphasis=cand + ["Nothing in particular"], page=list(doc.page), math_flag=doc.math)


def applies(q, ctx):
    a = q.get("applies", "always")
    return {"always": True, "image": ctx["origin"] == "image-to-drawio", "text": ctx["origin"] == "text-to-drawio",
            "math": bool(ctx["inventory"]["math_labels"] or ctx["inventory"]["unicode_math_labels"]),
            "photos": bool(ctx["inventory"]["raster_images"]), "inferred": bool(ctx.get("inferred")),
            "multi_panel": bool(ctx["inventory"]["panel_labels"])}.get(a, True)


def set_key(d, dotted, value):
    ks = dotted.split(".")
    for k in ks[:-1]:
        d = d.setdefault(k, {})
    d[ks[-1]] = value


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("drawio"); ap.add_argument("--source-image"); ap.add_argument("--text")
    ap.add_argument("--artifacts", help="work dir of image-to-drawio or passage dir of text-to-drawio")
    ap.add_argument("--theme", help="theme for the enhanced figure (default: the original's theme)")
    ap.add_argument("--suffix", default="#ENHANCED"); ap.add_argument("--work-dir")
    a = ap.parse_args()

    import yaml
    fig = os.path.abspath(a.drawio)
    stem = os.path.splitext(fig)[0]
    name = os.path.basename(stem)
    out = enhanced_path(fig, a.suffix)
    work = os.path.abspath(a.work_dir or stem + "_enhance_work")
    os.makedirs(work, exist_ok=True)

    img = find_image_artifacts(fig, a.artifacts)
    txt = None if img else find_text_artifacts(fig, a.artifacts)
    origin = "image-to-drawio" if img else "text-to-drawio" if txt else ("image-to-drawio" if a.source_image else
                                                                         "text-to-drawio" if a.text else "unknown")
    art = img or txt or {}
    source_image = a.source_image or (img["cfg"]["source"] if img else "")
    source_text = a.text or (txt["passage"] if txt else "")
    theme_src = a.theme or (img and img["cfg"].get("theme")) or (txt and txt.get("theme")) or \
        os.path.join(SKILL, "assets", "themes", "navy_default.yaml")
    theme_dst = os.path.join(work, "theme.yaml")          # always YAML so brief.py can edit it
    if not os.path.exists(theme_dst) or a.theme:
        from drawio_kit import Theme
        yaml.safe_dump(Theme.load(theme_src).to_dict(), open(theme_dst, "w", encoding="utf-8"), sort_keys=False, allow_unicode=True)

    try:
        doc = Doc.load(fig)
    except Exception as e:   # typically control chars from un-raw LaTeX strings (\frac -> form feed)
        sys.exit(f"cannot parse {fig}: {e}\n  run:  python drawio_toolkit.py repair_drawio "
                 f"\"{fig}\" -o \"<fixed>.drawio\"   then start_enhance on the repaired copy")
    inv = inventory(doc)
    inferred, caption = [], ""
    build_path = art.get("build") if art and os.path.exists(art.get("build", "")) else ""
    if txt and build_path:
        try:
            m = load_build_module(build_path, txt["cfg"].get("scripts", HERE))
            inferred = [x for x in getattr(m, "INFERRED", []) if not txt.get("key") or not re.match(r"v\d+:", x) or x.startswith(txt["key"] + ":")]
            v = next((v for v in m.VARIANTS if v["key"] == txt.get("key")), None)
            caption = (v or {}).get("caption", "")
        except Exception as e:
            print("  (could not read build.py:", e, ")")

    edited, diff = None, None
    if build_path:
        with tempfile.TemporaryDirectory() as tmp:
            orig = rebuild_original(origin, art, tmp)
            if orig:
                s1, s2 = signature(orig), signature(fig)
                diff = len(s1 ^ s2)
                edited = diff > 0
    route = "rebuild" if build_path and edited is False else "edit"

    ctx = dict(figure=fig, name=name, output=out, origin=origin, work_dir=work, artifacts=art.get("dir", ""),
               source_image=source_image, source_text=source_text, build_script=build_path, variant_key=art.get("key"),
               theme=theme_dst, original_theme=theme_src, edited_after_build=edited, signature_diff=diff,
               recommended_route=route, inferred=inferred, draft_caption=caption, inventory=inv)
    json.dump(ctx, open(os.path.join(work, "context.json"), "w", encoding="utf-8"), indent=1, default=str)

    # brief
    brief = load_yaml(os.path.join(SKILL, "assets", "brief_template.yaml"))
    bp = os.path.join(work, "brief.yaml")
    if os.path.exists(bp):
        brief = load_yaml(bp)
    for k, v in {"figure.name": name, "figure.input": fig, "figure.origin": origin, "figure.source_image": source_image,
                 "figure.source_text": source_text, "figure.build_script": build_path, "figure.output": out,
                 "style.theme": theme_dst, "plan.route": route}.items():
        set_key(brief, k, v)
    if caption and not brief.get("content", {}).get("caption"):
        set_key(brief, "content.caption", caption)
    yaml.safe_dump(brief, open(bp, "w", encoding="utf-8"), sort_keys=False, allow_unicode=True)

    # rebuild route setup
    if build_path:
        dst = os.path.join(work, "build_enhanced.py")
        if not os.path.exists(dst):
            shutil.copy(build_path, dst)
        if origin == "image-to-drawio":
            cfg = dict(img["cfg"]); cfg.update(out=out, theme=theme_dst, scripts=HERE, workdir=work)
            json.dump(cfg, open(os.path.join(work, "config.json"), "w", encoding="utf-8"), indent=1)

    # before: preview + audit
    from render_preview import render_kit
    render_kit(fig, os.path.join(work, "before.png"), scale=1.5)
    r = audit(fig, brief.get("target"), theme_dst)
    write_report(r, work, "before")
    print_preview(fig, work, "before", r["brief"]["width_in"])

    # questions
    bank = load_yaml(os.path.join(SKILL, "assets", "questions.yaml"))
    qs_out, md = [], [f"# Interview for `{name}`", "",
                      "Ask round by round (<= 3-4 questions per message, options as buttons when possible). "
                      "Write answers into brief.yaml at the given key. Skip a question if the user already answered it.", ""]
    for rnd in bank["rounds"]:
        items = [q for q in rnd["questions"] if applies(q, ctx)]
        if not items:
            continue
        md += [f"## {rnd['name']}", ""]
        for q in items:
            opts = inv.get(q["options_from"], []) if q.get("options_from") else q.get("options", [])
            extra = ""
            if q["id"] == "inferred":
                extra = "\n  - inferred items: " + "; ".join(inferred)
            if q["id"] == "caption" and caption:
                extra = f"\n  - draft caption: {caption}"
            md.append(f"- **{q['ask']}**  → `{q['brief_key']}`" + (f"\n  - options: {' | '.join(map(str, opts))}" if opts else "\n  - (free text)") + extra)
            qs_out.append(dict(round=rnd["name"], id=q["id"], ask=q["ask"], options=opts, key=q["brief_key"]))
        md.append("")
    open(os.path.join(work, "questions.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    json.dump(qs_out, open(os.path.join(work, "questions.json"), "w", encoding="utf-8"), indent=1)

    cm = [f"# Enhancement context: `{name}`", "",
          f"- origin: **{origin}**; artifacts: `{art.get('dir', '—')}`",
          f"- source image: `{source_image or '—'}`; source text: `{source_text or '—'}`",
          f"- build script: `{build_path or '—'}`" + (f" (variant {art.get('key')})" if art.get("key") else ""),
          f"- hand-edited after generation: {edited if edited is not None else 'unknown'}"
          + (f" ({diff} differing elements)" if diff else ""),
          f"- recommended route: **{route}** — " + ("re-run an edited copy of the build script (build_enhanced.py), then enhance.py"
                                                    if route == "rebuild" else "edit the .drawio directly (drawio_doc API + enhance.py)"),
          f"- theme for enhancement: `{theme_dst}`",
          f"- output: `{out}`", "",
          f"## Inventory", "",
          f"- {inv['vertices']} vertices, {inv['edges']} edges, {inv['groups']} groups, {inv['labels']} labels; page {inv['page']}",
          f"- font families {inv['font_families']}; sizes {inv['font_sizes']}",
          f"- colors {inv['colors']}",
          f"- math labels: {len(inv['math_labels'])} (flag {'on' if inv['math_flag'] else 'off'}); Unicode-math labels: {len(inv['unicode_math_labels'])}",
          f"- raster images: {len(inv['raster_images'])}; SVG layers: {len(inv['svg_layers'])}; panel labels: {inv['panel_labels'] or '—'}",
          f"- inferred content (text origin): {inferred or '—'}", f"- draft caption: {caption or '—'}", "",
          f"## Before", "", f"- audit score **{r['score']}/100** ({r['n_issues']} issues) — see before_audit.md",
          "- previews: before.png, before_print_preview.png (actual print size)"]
    open(os.path.join(work, "context.md"), "w", encoding="utf-8").write("\n".join(cm) + "\n")
    print("\n".join(cm))
    print(f"\nnext: interview the user with {os.path.join(work, 'questions.md')}, fill brief.yaml, then follow SKILL.md (enhance mode, C4)")


if __name__ == "__main__":
    main()
'''

# ================================================================================================
FILES['assets/PICTOGRAMS_LICENSE.txt'] = r'''pictograms.json holds a selection of Lucide icons (lucide-static 1.98.0, shapes rewritten as paths) under the
license below, plus pictograms drawn for tidyfigs (tagged "own"), MIT like the rest of the project.

ISC License

Copyright (c) 2026 Lucide Icons and Contributors

Permission to use, copy, modify, and/or distribute this software for any
purpose with or without fee is hereby granted, provided that the above
copyright notice and this permission notice appear in all copies.

THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES
WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF
MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR
ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES
WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN
ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF
OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.

---

The following Lucide icons are derived from the Feather project:

airplay, alert-circle, alert-octagon, alert-triangle, aperture, arrow-down-circle, arrow-down-left, arrow-down-right, arrow-down, arrow-left-circle, arrow-left, arrow-right-circle, arrow-right, arrow-up-circle, arrow-up-left, arrow-up-right, arrow-up, at-sign, calendar, cast, check, chevron-down, chevron-left, chevron-right, chevron-up, chevrons-down, chevrons-left, chevrons-right, chevrons-up, circle, clipboard, clock, code, columns, command, compass, corner-down-left, corner-down-right, corner-left-down, corner-left-up, corner-right-down, corner-right-up, corner-up-left, corner-up-right, crosshair, database, divide-circle, divide-square, dollar-sign, download, external-link, feather, frown, hash, headphones, help-circle, info, italic, key, layout, life-buoy, link-2, link, loader, lock, log-in, log-out, maximize, meh, minimize, minimize-2, minus-circle, minus-square, minus, monitor, moon, more-horizontal, more-vertical, move, music, navigation-2, navigation, octagon, pause-circle, percent, plus-circle, plus-square, plus, power, radio, rss, search, server, share, shopping-bag, sidebar, smartphone, smile, square, table-2, tablet, target, terminal, trash-2, trash, triangle, tv, type, upload, x-circle, x-octagon, x-square, x, zoom-in, zoom-out

The MIT License (MIT) (for the icons listed above)

Copyright (c) 2013-present Cole Bemis

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
'''

# ================================================================================================
FILES['assets/brief_template.yaml'] = r'''# Figure brief — filled by start_enhance.py from context, completed from the interview.
figure:
  name: ""                 # stem of the input .drawio
  input: ""                # path of the .drawio being enhanced
  origin: ""               # image-to-drawio | text-to-drawio | unknown
  source_image: ""         # image-to-drawio: original raster
  source_text: ""          # text-to-drawio: passage.md
  build_script: ""         # original build.py if any (rebuild route)
  output: ""               # <name>#ENHANCED.drawio
intent:
  purpose: ""
  takeaway: ""
  audience: ""
  emphasis: []
target:
  venue: generic
  column: double           # single | one_and_half | double | custom
  width_in: 7.0
  min_font_pt: 7
  print_mode: color        # color | grayscale_safe | grayscale
  grayscale: false
  colorblind: true
style:
  theme: ""                # theme file used for the enhanced figure
  font: keep
  palette: keep
  panel_labels: none
content:
  fidelity: polish         # exact | polish | redesign   (image origin)
  text_density: keep
  terminology: ""
  inferred: keep           # keep | drop | itemized       (text origin)
  photos: keep
  caption_mode: draft
  caption: ""
  merge_from_prototypes: ""
math:
  notation: keep
  equation_refs: ""
plan:
  route: ""                # rebuild | edit
  steps: []
  approved: false
'''

# ================================================================================================
FILES['assets/build_template_image.py'] = r'''#!/usr/bin/env python3
"""
Build script for __IMAGE_NAME__  ->  __OUT_NAME__
Generated by new_build.py (image mode). Edit the LAYOUT section, then run:
    python __SCRIPTS__/iterate.py __WORKDIR__ --note "what changed"
All coordinates are SOURCE-IMAGE pixels (read them off inspect/source.grid*.png or zoom crops).
Colors / fonts / sizes are THEME ROLES from theme.yaml — never hard-code hex values here.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, "config.json")))
sys.path.insert(0, os.environ.get("IMAGE_TO_DRAWIO_SCRIPTS", CFG["scripts"]))
from drawio_kit import Diagram  # noqa: E402


def build():
    d = Diagram.from_source(CFG["source"], theme=CFG["theme"], scale=CFG.get("scale", 1.0),
                            background=CFG.get("background", "background"))
    W, H = d.width, d.height

    # ------------------------------------------------------------------ LAYOUT
    # Order = z-order: background/panels -> fills/regions -> content shapes -> connectors -> text/annotations.
    # Use d.group("name") for things that move together (tile = box + icon + label).
    # Examples (delete when you start):
    #   pid, (cx, cy, cw, ch) = d.panel(20, 20, 400, 300, "**1. Title**", header_fill="primary")
    #   d.rect(60, 90, 120, 40, "steel", fill="background", stroke="text", size="body", id="box_steel")
    #   d.text("**Bold** caption", 220, 280, size="label", color="primary")
    #   d.edge([], src="box_steel", tgt="box_other", arrow="end", route="orthogonal", exit=(1, .5), entry=(0, .5))
    #   d.image_crop((x0, y0, x1, y1))     # photo / complex illustration copied from the source

    return d


if __name__ == "__main__":
    build().save(CFG["out"])
'''

# ================================================================================================
FILES['assets/build_template_text.py'] = r'''"""
Prototypes for passage: __TITLE__
Edit v1 / v2 / v3 below, then run:   python __SCRIPTS__/prototype.py __PASSAGE_DIR__
Coordinates are px on each variant's canvas; colors / sizes are theme roles (theme.yaml).
Every label must come from passage.md. Anything you infer goes in INFERRED (it is reported to the user).
"""
from figlib import *   # NODE, SOFT, DARK, MUTED, GHOST, pill, lane, chain, cycle, layers, frame, bracket,
                       # spread, annotated_equation, rating_dots, card, continuum, legend, axes, table, connect

# Claims shown in a figure that the passage does NOT state (judgments, added categories, guessed ratings).
INFERRED = [
    # "v1: rating 'moderate' cost for X (not stated)",
]
# Structural words used in labels that are not content claims (e.g. "layer", "input", "output").
ALLOWED_TERMS = []
# Lint warnings you have looked at and accept on purpose (substring match), e.g. ["uneven gaps"].
LINT_IGNORE = []


def v1(d):
    """__FAMILY1__"""
    # d.rect(...), chain(d, [...], x, y, w, h), d.edge([], src=..., tgt=...), d.equation(r"...", x, y) ...
    pass


def v2(d):
    """__FAMILY2__"""
    pass


def v3(d):
    """__FAMILY3__"""
    pass


VARIANTS = [
    # key, file-name style, canvas (w, h), function, one-line description, draft caption (from the text)
    dict(key="v1", name="__FAMILY1__", size=(1100, 500), build=v1, about="", caption=""),
    dict(key="v2", name="__FAMILY2__", size=(1100, 500), build=v2, about="", caption=""),
    dict(key="v3", name="__FAMILY3__", size=(1100, 500), build=v3, about="", caption=""),
]
'''

# ================================================================================================
FILES['assets/pictograms.json'] = r'''{
"a-large-small":{"d":["M15 16L17.54 8.67C17.68 8.26 18.07 7.99 18.5 7.99C18.93 7.99 19.32 8.26 19.46 8.67L22 16","M15.7 14L21.3 14","M2 16L6.04 6.31C6.12 6.12 6.3 6 6.5 6C6.7 6 6.88 6.12 6.96 6.31L11 16","M3.3 13L9.7 13"],"tags":["alphabet","character","text","font","typography","letter","font size","formatting"]},
"activity":{"d":["M22 12L19.52 12C18.62 12 17.83 12.6 17.59 13.46L15.24 21.82C15.21 21.93 15.11 22 15 22C14.89 22 14.79 21.93 14.76 21.82L9.24 2.18C9.21 2.07 9.11 2 9 2C8.89 2 8.79 2.07 8.76 2.18L6.41 10.54C6.17 11.4 5.38 12 4.49 12L2 12"],"tags":["pulse","action","motion","movement","exercise","fitness","healthcare","heart rate monitor"]},
"anchor":{"d":["M12 6L12 22","M19 13L21 12C21 16.97 16.97 21 12 21C7.03 21 3 16.97 3 12L5 13","M9 11L15 11","M10 4C10 5.1 10.9 6 12 6C13.1 6 14 5.1 14 4C14 2.9 13.1 2 12 2C10.9 2 10 2.9 10 4Z"],"tags":["ship"]},
"angle":{"d":["M3 20L21 20","M3 20L17 5","M10 20C10.11 18.02 9.42 16.08 8.1 14.6"],"tags":["cosine","similarity","degrees","own"]},
"apple":{"d":["M12 6.53L12 3C12 2.45 12.45 2 13 2","M18.24 21C20.68 18.24 22.02 14.68 22 11C22 8.63 20.61 6.49 18.45 5.52C16.29 4.56 13.76 4.95 12 6.53C10.24 4.95 7.71 4.56 5.55 5.52C3.39 6.49 2 8.63 2 11C1.99 14.68 3.33 18.24 5.76 21C6.68 22.03 8.19 22.3 9.41 21.65C11.03 20.78 12.97 20.78 14.59 21.65C15.81 22.3 17.32 22.03 18.24 21"],"tags":["fruit","food","healthy","snack","nutrition","fresh","produce","grocery"]},
"archive":{"d":["M3 3L21 3C21.55 3 22 3.45 22 4L22 7C22 7.55 21.55 8 21 8L3 8C2.45 8 2 7.55 2 7L2 4C2 3.45 2.45 3 3 3Z","M4 8L4 19C4 20.1 4.9 21 6 21L18 21C19.1 21 20 20.1 20 19L20 8","M10 12L14 12"],"tags":["index","backup","box","storage","records"]},
"arrow-down":{"d":["M12 5L12 19","M19 12L12 19L5 12"],"tags":["direction","movement","vertical","downward","downwards","south","descend","page down"]},
"arrow-left":{"d":["M12 19L5 12L12 5","M19 12L5 12"],"tags":["direction","movement","horizontal","leftward","leftwards","west","navigation","preceding"]},
"arrow-left-right":{"d":["M8 3L4 7L8 11","M4 7L20 7","M16 21L20 17L16 13","M20 17L4 17"],"tags":["direction","movement","horizontal","leftward","leftwards","west","rightward","rightwards"]},
"arrow-right":{"d":["M5 12L19 12","M12 5L19 12L12 19"],"tags":["direction","movement","horizontal","rightward","rightwards","east","navigation","following"]},
"arrow-up":{"d":["M5 12L12 5L19 12","M12 19L12 5"],"tags":["direction","movement","vertical","upward","upwards","north","ascend","page up"]},
"arrow-up-down":{"d":["M21 16L17 20L13 16","M17 20L17 4","M3 8L7 4L11 8","M7 4L7 20"],"tags":["direction","movement","vertical","upward","upwards","north","ascend","page up"]},
"atom":{"d":["M11 12C11 12.55 11.45 13 12 13C12.55 13 13 12.55 13 12C13 11.45 12.55 11 12 11C11.45 11 11 11.45 11 12Z","M20.2 20.2C22.24 18.17 20.22 12.84 15.7 8.3C11.16 3.78 5.83 1.76 3.8 3.8C1.76 5.83 3.78 11.16 8.3 15.7C12.84 20.22 18.17 22.24 20.2 20.2","M15.7 15.7C20.22 11.16 22.24 5.83 20.2 3.8C18.17 1.76 12.84 3.78 8.3 8.3C3.78 12.84 1.76 18.17 3.8 20.2C5.83 22.24 11.16 20.22 15.7 15.7"],"tags":["atomic","nuclear","physics","particle","element","molecule","electricity","energy"]},
"award":{"d":["M15.48 12.89L16.99 21.42C17.03 21.62 16.93 21.83 16.75 21.93C16.57 22.04 16.34 22.02 16.18 21.89L12.6 19.2C12.25 18.93 11.76 18.93 11.41 19.2L7.82 21.88C7.66 22.02 7.43 22.04 7.25 21.93C7.07 21.83 6.97 21.62 7.01 21.42L8.52 12.89","M6 8C6 11.31 8.69 14 12 14C15.31 14 18 11.31 18 8C18 4.69 15.31 2 12 2C8.69 2 6 4.69 6 8Z"],"tags":["achievement","badge","rosette","prize","winner","skill","skills","expertise"]},
"baby":{"d":["M10 16C10.5 16.3 11.2 16.5 12 16.5C12.8 16.5 13.5 16.3 14 16","M15 12L15.01 12","M19.38 6.81C20.08 7.83 20.56 8.99 20.8 10.2C21.49 10.53 21.93 11.23 21.93 12C21.93 12.77 21.49 13.47 20.8 13.8C19.91 17.95 16.24 20.91 12 20.91C7.76 20.91 4.09 17.95 3.2 13.8C2.51 13.47 2.07 12.77 2.07 12C2.07 11.23 2.51 10.53 3.2 10.2C4.05 6.02 7.73 3.01 12 3C14 3 15.5 4.1 15.5 5.5C15.5 6.9 14.6 8 13.5 8C12.7 8 12 7.6 12 7","M9 12L9.01 12"],"tags":["child","childproof","children"]},
"ban":{"d":["M2 12C2 17.52 6.48 22 12 22C17.52 22 22 17.52 22 12C22 6.48 17.52 2 12 2C6.48 2 2 6.48 2 12Z","M4.93 4.93L19.07 19.07"],"tags":["cancel","no","stop","forbidden","prohibited","error","incorrect","mistake"]},
"bandage":{"d":["M10 10.01L10.01 10.01","M10 14.01L10.01 14.01","M14 10.01L14.01 10.01","M14 14.01L14.01 14.01","M18 6L18 18","M6 6L6 18","M4 6L20 6C21.1 6 22 6.9 22 8L22 16C22 17.1 21.1 18 20 18L4 18C2.9 18 2 17.1 2 16L2 8C2 6.9 2.9 6 4 6Z"],"tags":["plaster","band-aid","first aid","medical","health","wound","injury","care"]},
"banknote":{"d":["M4 6L20 6C21.1 6 22 6.9 22 8L22 16C22 17.1 21.1 18 20 18L4 18C2.9 18 2 17.1 2 16L2 8C2 6.9 2.9 6 4 6Z","M10 12C10 13.1 10.9 14 12 14C13.1 14 14 13.1 14 12C14 10.9 13.1 10 12 10C10.9 10 10 10.9 10 12Z","M6 12L6.01 12M18 12L18.01 12"],"tags":["currency","money","payment","bill","cash","funds","transaction","finance"]},
"battery":{"d":["M22 14L22 10","M4 6L16 6C17.1 6 18 6.9 18 8L18 16C18 17.1 17.1 18 16 18L4 18C2.9 18 2 17.1 2 16L2 8C2 6.9 2.9 6 4 6Z"],"tags":["power","electricity","energy","accumulator","charge"]},
"beam":{"d":["M2 8L22 8L22 12L2 12Z","M5 12L2.5 17L7.5 17Z","M19 12C17.62 12 16.5 13.12 16.51 14.5C16.51 15.88 17.63 17 19.01 17C20.38 17 21.5 15.88 21.5 14.5C21.51 13.12 20.39 12 19.01 12","M12 2L12 6","M10.3 4.4L12 6L13.7 4.4"],"tags":["girder","simply supported","load","structure","own"]},
"bell":{"d":["M10.27 21C10.63 21.62 11.29 22 12 22C12.71 22 13.37 21.62 13.73 21","M3.26 15.33C3 15.62 2.93 16.04 3.09 16.4C3.25 16.77 3.6 17 4 17L20 17C20.4 17 20.75 16.77 20.91 16.4C21.08 16.04 21.01 15.62 20.74 15.33C19.41 13.96 18 12.5 18 8C18 4.69 15.31 2 12 2C8.69 2 6 4.69 6 8C6 12.5 4.59 13.96 3.26 15.33"],"tags":["alarm","notification","sound","reminder"]},
"bike":{"d":["M12 17.5L12 14.83C12 14.3 11.79 13.79 11.41 13.41L9.41 11.41C9.31 11.31 9.25 11.16 9.26 11.02C9.27 10.87 9.34 10.74 9.46 10.65L12.58 8.32C12.69 8.23 12.83 8.2 12.96 8.22C13.1 8.25 13.22 8.33 13.29 8.44L14.41 10.11C14.78 10.67 15.4 11 16.07 11L17 11","M15 5C15 5.55 15.45 6 16 6C16.55 6 17 5.55 17 5C17 4.45 16.55 4 16 4C15.45 4 15 4.45 15 5Z","M15 17.5C15 19.43 16.57 21 18.5 21C20.43 21 22 19.43 22 17.5C22 15.57 20.43 14 18.5 14C16.57 14 15 15.57 15 17.5Z","M2 17.5C2 19.43 3.57 21 5.5 21C7.43 21 9 19.43 9 17.5C9 15.57 7.43 14 5.5 14C3.57 14 2 15.57 2 17.5Z"],"tags":["people","human","body","stick figure","bicycle","bike","cyclist","ride"]},
"binary":{"d":["M16 14L16 14C17.1 14 18 14.9 18 16L18 18C18 19.1 17.1 20 16 20L16 20C14.9 20 14 19.1 14 18L14 16C14 14.9 14.9 14 16 14Z","M8 4L8 4C9.1 4 10 4.9 10 6L10 8C10 9.1 9.1 10 8 10L8 10C6.9 10 6 9.1 6 8L6 6C6 4.9 6.9 4 8 4Z","M6 20L10 20","M14 10L18 10","M6 14L8 14L8 20","M14 4L16 4L16 10"],"tags":["digit","number","numeral","numeric","numerical","code","digits","computer"]},
"bird":{"d":["M16 7L16.01 7","M3.4 18L12 18C16.42 18 20 14.42 20 10L20 7C20 5.25 18.87 3.7 17.21 3.18C15.54 2.65 13.72 3.27 12.72 4.7L2 20","M20 7L22 7.5L20 8","M10 18L10 21","M14 17.75L14 21","M7 18C9.53 18 11.78 16.42 12.64 14.04C13.5 11.67 12.78 9.01 10.84 7.39"],"tags":["peace","freedom","wing","avian","tweet"]},
"blocks":{"d":["M10 22L10 7C10 6.45 9.55 6 9 6L4 6C2.9 6 2 6.9 2 8L2 20C2 21.1 2.9 22 4 22L16 22C17.1 22 18 21.1 18 20L18 15C18 14.45 17.55 14 17 14L2 14","M15 2L21 2C21.55 2 22 2.45 22 3L22 9C22 9.55 21.55 10 21 10L15 10C14.45 10 14 9.55 14 9L14 3C14 2.45 14.45 2 15 2Z"],"tags":["addon","plugin","integration","extension","package","build","stack","toys"]},
"book":{"d":["M4 19.5L4 4.5C4 3.12 5.12 2 6.5 2L19 2C19.55 2 20 2.45 20 3L20 21C20 21.55 19.55 22 19 22L6.5 22C5.12 22 4 20.88 4 19.5C4 18.12 5.12 17 6.5 17L20 17"],"tags":["reading","paperback","booklet","magazine","leaflet","pamphlet","tome","library"]},
"book-open":{"d":["M12 5L12 21","M20 19C21.11 19 22 18.1 22 17L22 5C22 3.9 21.11 3 20 3L16 3C14.43 3 12.94 3.74 12 5C11.06 3.74 9.57 3 8 3L4 3C2.9 3 2 3.9 2 5L2 17C2 18.1 2.89 19 4 19L8 19C9.57 19 11.06 19.74 12 21C12.94 19.74 14.43 19 16 19Z"],"tags":["reading","paperback","booklet","magazine","leaflet","pamphlet","tome","library"]},
"bookmark":{"d":["M17 3C18.1 3 19 3.9 19 5L19 20C19 20.36 18.81 20.69 18.5 20.86C18.19 21.04 17.81 21.04 17.5 20.87L12.99 18.29C12.38 17.94 11.62 17.94 11.01 18.29L6.5 20.87C6.19 21.04 5.81 21.04 5.5 20.86C5.19 20.69 5 20.36 5 20L5 5C5 3.9 5.9 3 7 3Z"],"tags":["save","favorite","favourite","mark","label","attachment","file","stick"]},
"bot":{"d":["M12 8L12 4L8 4","M6 8L18 8C19.1 8 20 8.9 20 10L20 18C20 19.1 19.1 20 18 20L6 20C4.9 20 4 19.1 4 18L4 10C4 8.9 4.9 8 6 8Z","M2 14L4 14","M20 14L22 14","M15 13L15 15","M9 13L9 15"],"tags":["robot","ai","chat","assistant","chatbot","automation","machine-learning","ai-assistant"]},
"box":{"d":["M21 8C21 7.29 20.62 6.63 20 6.27L13 2.27C12.38 1.91 11.62 1.91 11 2.27L4 6.27C3.38 6.63 3 7.29 3 8L3 16C3 16.71 3.38 17.37 4 17.73L11 21.73C11.62 22.09 12.38 22.09 13 21.73L20 17.73C20.62 17.37 21 16.71 21 16Z","M3.3 7L12 12L20.7 7","M12 22L12 12"],"tags":["cube","package","container","storage","geometry","3d","isometric"]},
"boxes":{"d":["M2.97 12.92C2.37 13.28 2 13.93 2 14.63L2 17.87C2 18.57 2.37 19.22 2.97 19.58L5.97 21.38C6.6 21.76 7.4 21.76 8.03 21.38L12 19L12 13.5L7 10.5Z","M7 16.5L2.26 13.65","M7 16.5L12 13.5","M7 16.5L7 21.67","M12 13.5L12 19L15.97 21.38C16.6 21.76 17.4 21.76 18.03 21.38L21.03 19.58C21.63 19.22 22 18.57 22 17.87L22 14.63C22 13.93 21.63 13.28 21.03 12.92L17 10.5Z","M17 16.5L12 13.5","M17 16.5L21.74 13.65","M17 16.5L17 21.67","M7.97 4.42C7.37 4.78 7 5.43 7 6.13L7 10.5L12 13.5L17 10.5L17 6.13C17 5.43 16.63 4.78 16.03 4.42L13.03 2.62C12.4 2.24 11.6 2.24 10.97 2.62Z","M12 8L7.26 5.15","M12 8L16.74 5.15","M12 13.5L12 8"],"tags":["cubes","packages","parts","group","units","collection","cluster","geometry"]},
"braces":{"d":["M8 3L7 3C5.9 3 5 3.9 5 5L5 10C5 11.1 4.1 12 3 12C4.1 12 5 12.9 5 14L5 19C5 20.1 5.9 21 7 21L8 21","M16 21L17 21C18.1 21 19 20.1 19 19L19 14C19 12.9 19.9 12 21 12C19.9 12 19 11.1 19 10L19 5C19 3.9 18.1 3 17 3L16 3"],"tags":["json","code","token","curly brackets","curly braces","data","{","}"]},
"brain":{"d":["M12 18L12 5","M15 13C13.22 12.48 12 10.85 12 9C12 10.85 10.78 12.48 9 13","M17.71 6.29C18.24 5.18 18.04 3.86 17.2 2.96C16.35 2.05 15.05 1.76 13.9 2.21C12.75 2.66 12 3.77 12 5C12 3.77 11.25 2.66 10.1 2.21C8.95 1.76 7.65 2.05 6.8 2.96C5.96 3.86 5.76 5.18 6.29 6.29","M18 5.12C19.19 5.43 20.17 6.27 20.66 7.39C21.16 8.52 21.1 9.81 20.52 10.9","M18 18C19.81 18 21.4 16.78 21.87 15.04C22.33 13.29 21.57 11.44 20 10.54","M19.97 17.48C20.16 18.96 19.51 20.42 18.29 21.27C17.07 22.13 15.47 22.23 14.15 21.54C12.83 20.85 12 19.49 12 18C12 19.49 11.17 20.85 9.85 21.54C8.53 22.23 6.93 22.13 5.71 21.27C4.49 20.42 3.84 18.96 4.03 17.48","M6 18C4.19 18 2.6 16.78 2.13 15.04C1.67 13.29 2.43 11.44 4 10.54","M6 5.12C4.81 5.43 3.83 6.27 3.34 7.39C2.84 8.52 2.9 9.81 3.48 10.89"],"tags":["medical","mind","mental","intellect","cerebral","consciousness","genius","artificial intelligence"]},
"brain-circuit":{"d":["M12 13L16 13","M12 18L18 18C19.1 18 20 18.9 20 20L20 21","M12 8L20 8","M12 9C12 10.85 10.78 12.48 9 13","M16 8L16 5C16 3.9 16.9 3 18 3","M6 18C4.19 18 2.6 16.78 2.13 15.04C1.67 13.29 2.43 11.44 4 10.54","M6 5.12C4.81 5.43 3.83 6.27 3.34 7.39C2.84 8.52 2.9 9.81 3.48 10.89","M6.29 6.29C5.76 5.18 5.96 3.86 6.8 2.95C7.64 2.05 8.95 1.76 10.1 2.21C11.25 2.66 12 3.77 12 5L12 18C12 19.49 11.17 20.86 9.85 21.54C8.53 22.23 6.93 22.13 5.71 21.27C4.49 20.42 3.84 18.96 4.03 17.48","M15.5 13C15.5 13.28 15.72 13.5 16 13.5C16.28 13.5 16.5 13.28 16.5 13C16.5 12.72 16.28 12.5 16 12.5C15.72 12.5 15.5 12.72 15.5 13Z","M17.5 3C17.5 3.28 17.72 3.5 18 3.5C18.28 3.5 18.5 3.28 18.5 3C18.5 2.72 18.28 2.5 18 2.5C17.72 2.5 17.5 2.72 17.5 3Z","M19.5 21C19.5 21.28 19.72 21.5 20 21.5C20.28 21.5 20.5 21.28 20.5 21C20.5 20.72 20.28 20.5 20 20.5C19.72 20.5 19.5 20.72 19.5 21Z","M19.5 8C19.5 8.28 19.72 8.5 20 8.5C20.28 8.5 20.5 8.28 20.5 8C20.5 7.72 20.28 7.5 20 7.5C19.72 7.5 19.5 7.72 19.5 8Z"],"tags":["medical","mind","mental","intellect","cerebral","consciousness","genius","artificial intelligence"]},
"brick-wall":{"d":["M5 3L19 3C20.1 3 21 3.9 21 5L21 19C21 20.1 20.1 21 19 21L5 21C3.9 21 3 20.1 3 19L3 5C3 3.9 3.9 3 5 3Z","M12 9L12 15","M16 15L16 21","M16 3L16 9","M3 15L21 15","M3 9L21 9","M8 15L8 21","M8 3L8 9"],"tags":["bricks","mortar","cement","materials","construction","builder","labourer","quantity surveyor"]},
"bridge":{"d":["M10 9.73L10 16","M14 9.73L14 16","M18 20L18 4","M22 11L18 7C16.58 8.89 14.36 10 12 10C9.64 10 7.42 8.89 6 7L2 11","M22 16L2 16","M6 20L6 4"],"tags":["overpass","cross over","traverse","viaduct","suspension","infrastructure","transportation","crossing"]},
"brush":{"d":["M11 10L14 13","M6.5 21C8.43 21 10 19.43 10 17.5C10 15.57 8.43 14 6.5 14C4.57 14 3 15.57 3 17.5C3 18.17 2.75 18.81 2.29 19.29C2.01 19.58 1.92 20.01 2.07 20.38C2.23 20.76 2.59 21 3 21Z","M9.97 17.03L21.38 5.62C22.21 4.8 22.21 3.45 21.38 2.62C20.55 1.79 19.2 1.79 18.38 2.62L6.97 14.03"],"tags":["clean","sweep","refactor","remove","draw","paint","color","artist"]},
"bug":{"d":["M12 20L12 11","M14 7C16.21 7 18 8.79 18 11L18 14C18 17.31 15.31 20 12 20C8.69 20 6 17.31 6 14L6 11C6 8.79 7.79 7 10 7Z","M14.12 3.88L16 2","M21 21C21 18.86 19.32 17.1 17.19 17","M21 5C21 7.03 19.47 8.74 17.45 8.97","M22 13L18 13","M3 21C3 18.86 4.68 17.1 6.81 17","M3 5C3 7.03 4.53 8.74 6.55 8.97","M6 13L2 13","M8 2L9.88 3.88","M9 7.13L9 6C9 4.34 10.34 3 12 3C13.66 3 15 4.34 15 6L15 7.13"],"tags":["issue","error","defect","testing","troubleshoot","problem","report","debug"]},
"building":{"d":["M12 10L12.01 10","M12 14L12.01 14","M12 6L12.01 6","M16 10L16.01 10","M16 14L16.01 14","M16 6L16.01 6","M8 10L8.01 10","M8 14L8.01 14","M8 6L8.01 6","M9 22L9 19C9 18.45 9.45 18 10 18L14 18C14.55 18 15 18.45 15 19L15 22","M6 2L18 2C19.1 2 20 2.9 20 4L20 20C20 21.1 19.1 22 18 22L6 22C4.9 22 4 21.1 4 20L4 4C4 2.9 4.9 2 6 2Z"],"tags":["organisation","organization"]},
"building-2":{"d":["M10 12L14 12","M10 8L14 8","M14 21L14 18C14 16.9 13.1 16 12 16C10.9 16 10 16.9 10 18L10 21","M6 10L4 10C2.9 10 2 10.9 2 12L2 19C2 20.1 2.9 21 4 21L20 21C21.1 21 22 20.1 22 19L22 9C22 7.9 21.1 7 20 7L18 7","M6 21L6 5C6 3.9 6.9 3 8 3L16 3C17.1 3 18 3.9 18 5L18 21"],"tags":["organisation","organization","business","company","enterprise","skyscraper","city"]},
"bus":{"d":["M8 6L8 12","M15 6L15 12","M2 12L21.6 12","M18 18L21 18C21 18 21.5 16.3 21.8 15.2C21.9 14.8 22 14.4 22 14C22 13.6 21.9 13.2 21.8 12.8L20.4 7.8C20.1 6.8 19.1 6 18 6L4 6C2.9 6 2 6.9 2 8L2 18L5 18","M5 18C5 19.1 5.9 20 7 20C8.1 20 9 19.1 9 18C9 16.9 8.1 16 7 16C5.9 16 5 16.9 5 18Z","M9 18L14 18","M14 18C14 19.1 14.9 20 16 20C17.1 20 18 19.1 18 18C18 16.9 17.1 16 16 16C14.9 16 14 16.9 14 18Z"],"tags":["bus","vehicle","transport","trip","coach","road"]},
"calculator":{"d":["M6 2L18 2C19.1 2 20 2.9 20 4L20 20C20 21.1 19.1 22 18 22L6 22C4.9 22 4 21.1 4 20L4 4C4 2.9 4.9 2 6 2Z","M8 6L16 6","M16 14L16 18","M16 10L16.01 10","M12 10L12.01 10","M8 10L8.01 10","M12 14L12.01 14","M8 14L8.01 14","M12 18L12.01 18","M8 18L8.01 18"],"tags":["count","calculating machine","budget"]},
"calendar":{"d":["M8 2L8 5","M16 2L16 5","M5 3L19 3C20.1 3 21 3.9 21 5L21 19C21 20.1 20.1 21 19 21L5 21C3.9 21 3 20.1 3 19L3 5C3 3.9 3.9 3 5 3Z","M3 9L21 9"],"tags":["day","date","month","year","timestamp","event","birthday","birthdate"]},
"camera":{"d":["M14 4C14.73 4 15.41 4.4 15.76 5.05L16.24 5.95C16.59 6.6 17.27 7 18 7L20 7C21.1 7 22 7.9 22 9L22 18C22 19.1 21.1 20 20 20L4 20C2.9 20 2 19.1 2 18L2 9C2 7.9 2.9 7 4 7L6 7C6.73 7 7.41 6.6 7.76 5.95L8.25 5.05C8.59 4.4 9.27 4 10 4Z","M9 13C9 14.66 10.34 16 12 16C13.66 16 15 14.66 15 13C15 11.34 13.66 10 12 10C10.34 10 9 11.34 9 13Z"],"tags":["photography","lens","focus","capture","shot","visual","image","device"]},
"car":{"d":["M19 17L21 17C21.6 17 22 16.6 22 16L22 13C22 12.1 21.3 11.3 20.5 11.1C18.7 10.6 16 10 16 10C16 10 14.7 8.6 13.8 7.7C13.3 7.3 12.7 7 12 7L5 7C4.4 7 3.9 7.4 3.6 7.9L2.2 10.8C2.07 11.19 2 11.59 2 12L2 16C2 16.6 2.4 17 3 17L5 17","M5 17C5 18.1 5.9 19 7 19C8.1 19 9 18.1 9 17C9 15.9 8.1 15 7 15C5.9 15 5 15.9 5 17Z","M9 17L15 17","M15 17C15 18.1 15.9 19 17 19C18.1 19 19 18.1 19 17C19 15.9 18.1 15 17 15C15.9 15 15 15.9 15 17Z"],"tags":["vehicle","drive","trip","journey"]},
"cat":{"d":["M12 5C12.67 5 13.35 5.09 14 5.26C15.78 3.26 19.03 2.42 20.42 3C21.82 3.58 20 10 20 10C20.57 11.07 21 12.24 21 13.44C21 17.9 16.97 21 12 21C7.03 21 3 18 3 13.44C3 12.19 3.5 11.04 4 10C4 10 2.11 3.58 3.5 3C4.89 2.42 8.22 3.23 10 5.23C10.66 5.08 11.33 5 12 5","M8 14L8 14.5","M16 14L16 14.5","M11.25 16.25L12.75 16.25L12 17Z"],"tags":["animal","pet","kitten","feline"]},
"chart-area":{"d":["M3 3L3 19C3 20.1 3.9 21 5 21L21 21","M7 11.21C7 11.07 7.05 10.95 7.15 10.85L9.15 8.85C9.24 8.76 9.37 8.71 9.5 8.71C9.63 8.71 9.76 8.76 9.85 8.85L13.15 12.15C13.24 12.24 13.37 12.29 13.5 12.29C13.63 12.29 13.76 12.24 13.85 12.15L18.15 7.85C18.29 7.71 18.5 7.67 18.69 7.75C18.88 7.82 19 8 19 8.21L19 16C19 16.55 18.55 17 18 17L8 17C7.45 17 7 16.55 7 16Z"],"tags":["diagram","graph","visualization","data","analytics","analysis","statistics","presentation"]},
"chart-bar":{"d":["M3 3L3 19C3 20.1 3.9 21 5 21L21 21","M7 16L15 16","M7 11L19 11","M7 6L10 6"],"tags":["diagram","graph","visualization","data","analytics","analysis","statistics","presentation"]},
"chart-column":{"d":["M3 3L3 19C3 20.1 3.9 21 5 21L21 21","M18 17L18 9","M13 17L13 5","M8 17L8 14"],"tags":["diagram","graph","visualization","data","analytics","analysis","statistics","presentation"]},
"chart-line":{"d":["M3 3L3 19C3 20.1 3.9 21 5 21L21 21","M19 9L14 14L10 10L7 13"],"tags":["diagram","graph","visualization","data","analytics","analysis","statistics","presentation"]},
"chart-pie":{"d":["M21 12C21.55 12 22 11.55 21.95 11C21.47 6.27 17.73 2.53 13 2.05C12.45 2 12 2.45 12 3L12 11C12 11.55 12.45 12 13 12Z","M21.21 15.89C19.46 20.03 15.16 22.49 10.71 21.91C6.25 21.33 2.73 17.85 2.1 13.4C1.47 8.95 3.88 4.63 8 2.83"],"tags":["diagram","graph","visualization","data","analytics","analysis","statistics","presentation"]},
"chart-scatter":{"d":["M7 7.5C7 7.78 7.22 8 7.5 8C7.78 8 8 7.78 8 7.5C8 7.22 7.78 7 7.5 7C7.22 7 7 7.22 7 7.5Z","M18 5.5C18 5.78 18.22 6 18.5 6C18.78 6 19 5.78 19 5.5C19 5.22 18.78 5 18.5 5C18.22 5 18 5.22 18 5.5Z","M11 11.5C11 11.78 11.22 12 11.5 12C11.78 12 12 11.78 12 11.5C12 11.22 11.78 11 11.5 11C11.22 11 11 11.22 11 11.5Z","M7 16.5C7 16.78 7.22 17 7.5 17C7.78 17 8 16.78 8 16.5C8 16.22 7.78 16 7.5 16C7.22 16 7 16.22 7 16.5Z","M17 14.5C17 14.78 17.22 15 17.5 15C17.78 15 18 14.78 18 14.5C18 14.22 17.78 14 17.5 14C17.22 14 17 14.22 17 14.5Z","M3 3L3 19C3 20.1 3.9 21 5 21L21 21"],"tags":["diagram","graph","visualization","data","analytics","analysis","statistics","presentation"]},
"check":{"d":["M20 6L9 17L4 12"],"tags":["checkmark","done","completed","finished","successful","confirmed","verified","validated"]},
"circle":{"d":["M2 12C2 17.52 6.48 22 12 22C17.52 22 22 17.52 22 12C22 6.48 17.52 2 12 2C6.48 2 2 6.48 2 12Z"],"tags":["off","zero","record","shape"]},
"circle-alert":{"d":["M2 12C2 17.52 6.48 22 12 22C17.52 22 22 17.52 22 12C22 6.48 17.52 2 12 2C6.48 2 2 6.48 2 12Z","M12 8L12 12","M12 16L12.01 16"],"tags":["alert","warning","danger","caution","notice","error","risk","concern"]},
"circle-check":{"d":["M2 12C2 17.52 6.48 22 12 22C17.52 22 22 17.52 22 12C22 6.48 17.52 2 12 2C6.48 2 2 6.48 2 12Z","M16 9L10.5 14.5L8 12"],"tags":["checkmark","done","completed","finished","successful","confirmed","verified","validated"]},
"circle-help":{"d":["M2 12C2 17.52 6.48 22 12 22C17.52 22 22 17.52 22 12C22 6.48 17.52 2 12 2C6.48 2 2 6.48 2 12Z","M9 9.5C9 8.12 10.34 7 12 7C13.66 7 15 8.12 15 9.5C15 11.5 13 11.5 12 13","M12 17L12.01 17"],"tags":["help","assistance","support","guide","tutorial","manual","faq","hint"]},
"circle-x":{"d":["M2 12C2 17.52 6.48 22 12 22C17.52 22 22 17.52 22 12C22 6.48 17.52 2 12 2C6.48 2 2 6.48 2 12Z","M15 9L9 15","M9 9L15 15"],"tags":["x","remove","delete","cancel","clear","close","discard","dismiss"]},
"circuit-board":{"d":["M5 3L19 3C20.1 3 21 3.9 21 5L21 19C21 20.1 20.1 21 19 21L5 21C3.9 21 3 20.1 3 19L3 5C3 3.9 3.9 3 5 3Z","M11 9L15 9C16.1 9 17 8.1 17 7L17 3","M7 9C7 10.1 7.9 11 9 11C10.1 11 11 10.1 11 9C11 7.9 10.1 7 9 7C7.9 7 7 7.9 7 9Z","M7 21L7 17C7 15.9 7.9 15 9 15L13 15","M13 15C13 16.1 13.9 17 15 17C16.1 17 17 16.1 17 15C17 13.9 16.1 13 15 13C13.9 13 13 13.9 13 15Z"],"tags":["computing","electricity","electronics"]},
"clipboard":{"d":["M9 2L15 2C15.55 2 16 2.45 16 3L16 5C16 5.55 15.55 6 15 6L9 6C8.45 6 8 5.55 8 5L8 3C8 2.45 8.45 2 9 2Z","M16 4L18 4C19.1 4 20 4.9 20 6L20 20C20 21.1 19.1 22 18 22L6 22C4.9 22 4 21.1 4 20L4 6C4 4.9 4.9 4 6 4L8 4"],"tags":["copy","paste"]},
"clipboard-check":{"d":["M9 2L15 2C15.55 2 16 2.45 16 3L16 5C16 5.55 15.55 6 15 6L9 6C8.45 6 8 5.55 8 5L8 3C8 2.45 8.45 2 9 2Z","M16 4L18 4C19.1 4 20 4.9 20 6L20 20C20 21.1 19.1 22 18 22L6 22C4.9 22 4 21.1 4 20L4 6C4 4.9 4.9 4 6 4L8 4","M9 14L11 16L15 12"],"tags":["copy","paste","checkmark","done","completed","finished","successful","confirmed"]},
"clipboard-list":{"d":["M9 2L15 2C15.55 2 16 2.45 16 3L16 5C16 5.55 15.55 6 15 6L9 6C8.45 6 8 5.55 8 5L8 3C8 2.45 8.45 2 9 2Z","M16 4L18 4C19.1 4 20 4.9 20 6L20 20C20 21.1 19.1 22 18 22L6 22C4.9 22 4 21.1 4 20L4 6C4 4.9 4.9 4 6 4L8 4","M12 11L16 11","M12 16L16 16","M8 11L8.01 11","M8 16L8.01 16"],"tags":["copy","paste","text","typography","typesetting","formatting","writing","lines"]},
"clock":{"d":["M2 12C2 17.52 6.48 22 12 22C17.52 22 22 17.52 22 12C22 6.48 17.52 2 12 2C6.48 2 2 6.48 2 12Z","M12 6L12 12L16 14"],"tags":["clock","time","hour","minute","second","timestamp","timer","duration"]},
"cloud":{"d":["M17.5 19L9 19C5.4 19 2.38 16.26 2.03 12.67C1.69 9.09 4.12 5.82 7.66 5.13C11.2 4.44 14.68 6.55 15.71 10L17.5 10C19.99 10 22 12.01 22 14.5C22 16.99 19.99 19 17.5 19"],"tags":["weather"]},
"cloud-download":{"d":["M12 21L12 13","M5 16.75C2.48 14.99 1.4 11.8 2.34 8.88C3.27 5.95 6 3.98 9.07 4.01C12.14 4.03 14.83 6.06 15.71 9L17.5 9C19.69 9 21.56 10.58 21.93 12.74C22.3 14.9 21.07 17.01 19 17.74","M9 18L12 21L15 18"],"tags":["import","install","installation"]},
"cloud-rain":{"d":["M4 14.9C1.96 12.82 1.43 9.7 2.65 7.06C3.88 4.42 6.6 2.81 9.51 3.02C12.41 3.23 14.88 5.21 15.71 8L17.5 8C19.48 8 21.23 9.3 21.81 11.19C22.38 13.09 21.65 15.14 20 16.24","M16 14L16 20","M8 14L8 20","M12 16L12 22"],"tags":["weather","rainfall"]},
"cloud-upload":{"d":["M12 13L12 21","M5 16.75C2.48 14.99 1.4 11.8 2.34 8.88C3.27 5.96 6 3.98 9.07 4.01C12.14 4.04 14.83 6.06 15.71 9L17.5 9C19.69 9 21.56 10.58 21.93 12.74C22.3 14.9 21.07 17.01 19 17.74","M9 16L12 13L15 16"],"tags":["file","deploy","deployment"]},
"code":{"d":["M16 18L22 12L16 6","M8 6L2 12L8 18"],"tags":["coding","programming","development","developer","dev","source","html","xml"]},
"coffee":{"d":["M10 2L10 4","M14 2L14 4","M16 8C16.55 8 17 8.45 17 9L17 17C17 19.21 15.21 21 13 21L7 21C4.79 21 3 19.21 3 17L3 9C3 8.45 3.45 8 4 8L18 8C20.21 8 22 9.79 22 12C22 14.21 20.21 16 18 16L17 16","M6 2L6 4"],"tags":["drink","cup","mug","tea","cafe","hot","beverage"]},
"cog":{"d":["M11 10.27L7 3.34","M11 13.73L7 20.66","M12 22L12 20","M12 2L12 4","M14 12L22 12","M17 20.66L16 18.93","M17 3.34L16 5.07","M2 12L4 12","M20.66 17L18.93 16","M20.66 7L18.93 8","M3.34 17L5.07 16","M3.34 7L5.07 8","M10 12C10 13.1 10.9 14 12 14C13.1 14 14 13.1 14 12C14 10.9 13.1 10 12 10C10.9 10 10 10.9 10 12Z","M4 12C4 16.42 7.58 20 12 20C16.42 20 20 16.42 20 12C20 7.58 16.42 4 12 4C7.58 4 4 7.58 4 12Z"],"tags":["cog","cogwheel","gear","pinion","sprocket","settings","configuration","preferences"]},
"coins":{"d":["M13.74 17.74C12.92 20.48 10.26 22.25 7.41 21.97C4.56 21.69 2.31 19.44 2.03 16.59C1.75 13.74 3.52 11.08 6.26 10.26","M15 6L16 6L16 10","M6.13 14.77L7 14.27L9 17.73","M10 8C10 11.31 12.69 14 16 14C19.31 14 22 11.31 22 8C22 4.69 19.31 2 16 2C12.69 2 10 4.69 10 8Z"],"tags":["digit","number","numeral","numeric","numerical","money","cash","finance"]},
"column":{"d":["M5 3L19 3L19 6L5 6Z","M8 6L8 18","M16 6L16 18","M5 18L19 18L19 21L5 21Z"],"tags":["pillar","support","structure","own"]},
"compass":{"d":["M2 12C2 17.52 6.48 22 12 22C17.52 22 22 17.52 22 12C22 6.48 17.52 2 12 2C6.48 2 2 6.48 2 12Z","M16.24 7.76L14.44 13.17C14.24 13.77 13.77 14.24 13.17 14.44L7.76 16.24L9.56 10.83C9.76 10.23 10.23 9.76 10.83 9.56Z"],"tags":["direction","north","east","south","west","browser"]},
"concrete-cylinder":{"d":["M6 5C6 6.38 8.69 7.5 12 7.5C15.31 7.5 18 6.38 18 5C18 3.62 15.31 2.5 12 2.5C8.69 2.5 6 3.62 6 5Z","M6 5L6 19C6 20.38 8.69 21.5 12 21.5C15.31 21.5 18 20.38 18 19L18 5","M12 9L10 12L13 14L11 17.5"],"tags":["core","specimen","compressive strength","astm c39","own"]},
"cone":{"d":["M20.9 18.55L12.9 2.57C12.73 2.23 12.38 2.01 12 2.01C11.62 2.01 11.27 2.23 11.1 2.57L3.1 18.55","M3 19C3 20.66 7.03 22 12 22C16.97 22 21 20.66 21 19C21 17.34 16.97 16 12 16C7.03 16 3 17.34 3 19Z"],"tags":["conical","triangle","triangular","geometry","filter","funnel","hopper","spotlight"]},
"construction":{"d":["M3 6L21 6C21.55 6 22 6.45 22 7L22 13C22 13.55 21.55 14 21 14L3 14C2.45 14 2 13.55 2 13L2 7C2 6.45 2.45 6 3 6Z","M17 14L17 21","M7 14L7 21","M17 3L17 6","M7 3L7 6","M10 14L2.3 6.3","M14 6L21.7 13.7","M8 6L16 14"],"tags":["roadwork","maintenance","blockade","barricade"]},
"copy":{"d":["M10 8L20 8C21.1 8 22 8.9 22 10L22 20C22 21.1 21.1 22 20 22L10 22C8.9 22 8 21.1 8 20L8 10C8 8.9 8.9 8 10 8Z","M4 16C2.9 16 2 15.1 2 14L2 4C2 2.9 2.9 2 4 2L14 2C15.1 2 16 2.9 16 4"],"tags":["clone","duplicate","multiple"]},
"cpu":{"d":["M12 20L12 22","M12 2L12 4","M17 20L17 22","M17 2L17 4","M2 12L4 12","M2 17L4 17","M2 7L4 7","M20 12L22 12","M20 17L22 17","M20 7L22 7","M7 20L7 22","M7 2L7 4","M6 4L18 4C19.1 4 20 4.9 20 6L20 18C20 19.1 19.1 20 18 20L6 20C4.9 20 4 19.1 4 18L4 6C4 4.9 4.9 4 6 4Z","M9 8L15 8C15.55 8 16 8.45 16 9L16 15C16 15.55 15.55 16 15 16L9 16C8.45 16 8 15.55 8 15L8 9C8 8.45 8.45 8 9 8Z"],"tags":["processor","cores","technology","computer","chip","circuit","memory","ram"]},
"crack":{"d":["M3 5L21 5L21 19L3 19Z","M12 5L10 9L14 12L11 15L12.5 19"],"tags":["damage","distress","defect","own"]},
"credit-card":{"d":["M4 5L20 5C21.1 5 22 5.9 22 7L22 17C22 18.1 21.1 19 20 19L4 19C2.9 19 2 18.1 2 17L2 7C2 5.9 2.9 5 4 5Z","M2 10L22 10","M6 14L8 14"],"tags":["bank","purchase","payment","cc","cashier","merchant","banking","wallet"]},
"crosshair":{"d":["M2 12C2 17.52 6.48 22 12 22C17.52 22 22 17.52 22 12C22 6.48 17.52 2 12 2C6.48 2 2 6.48 2 12Z","M22 12L18 12","M6 12L2 12","M12 6L12 2","M12 22L12 18"],"tags":["aim","target"]},
"cylinder":{"d":["M3 5C3 6.66 7.03 8 12 8C16.97 8 21 6.66 21 5C21 3.34 16.97 2 12 2C7.03 2 3 3.34 3 5Z","M3 5L3 19C3 20.66 7.03 22 12 22C16.97 22 21 20.66 21 19L21 5"],"tags":["shape","elliptical","geometry","container","storage","tin","pot"]},
"database":{"d":["M3 5C3 6.66 7.03 8 12 8C16.97 8 21 6.66 21 5C21 3.34 16.97 2 12 2C7.03 2 3 3.34 3 5Z","M3 5L3 19C3 20.66 7.03 22 12 22C16.97 22 21 20.66 21 19L21 5","M3 12C3 13.66 7.03 15 12 15C16.97 15 21 13.66 21 12"],"tags":["storage","memory","container","tin","pot","bytes","servers","sql"]},
"diamond":{"d":["M2.7 10.3C2.25 10.75 1.99 11.37 1.99 12.01C1.99 12.64 2.25 13.26 2.7 13.71L10.29 21.3C10.74 21.75 11.36 22.01 11.99 22.01C12.63 22.01 13.25 21.75 13.7 21.3L21.29 13.71C21.74 13.26 22 12.64 22 12.01C22 11.37 21.74 10.75 21.29 10.3L13.7 2.71C13.25 2.26 12.63 2 11.99 2C11.36 2 10.74 2.26 10.29 2.71Z"],"tags":["square","rectangle","oblique","rhombus","shape","suit","playing","cards"]},
"dices":{"d":["M4 10L12 10C13.1 10 14 10.9 14 12L14 20C14 21.1 13.1 22 12 22L4 22C2.9 22 2 21.1 2 20L2 12C2 10.9 2.9 10 4 10Z","M17.92 14L21.42 10.5C22.19 9.65 22.19 8.35 21.42 7.5L16.42 2.58C15.57 1.81 14.27 1.81 13.42 2.58L10 6","M6 18L6.01 18","M10 14L10.01 14","M15 6L15.01 6","M18 9L18.01 9"],"tags":["dice","random","tabletop","board","game"]},
"divide":{"d":["M11 6C11 6.55 11.45 7 12 7C12.55 7 13 6.55 13 6C13 5.45 12.55 5 12 5C11.45 5 11 5.45 11 6Z","M5 12L19 12","M11 18C11 18.55 11.45 19 12 19C12.55 19 13 18.55 13 18C13 17.45 12.55 17 12 17C11.45 17 11 17.45 11 18Z"],"tags":["calculate","math","division","operator","code","\u00f7","/"]},
"dna":{"d":["M10 16L11.5 17.5","M14 8L12.5 6.5","M15 2C13.2 4 12.48 6 12.19 7.99","M16.5 10.5L17.5 11.5","M17 6L14.11 3.11","M2 15C8.67 9 15.33 15 22 9","M20 9L20.89 9.89","M3.11 14.11L4 15","M6.5 12.5L7.5 13.5","M7 18L9.89 20.89","M9 22C10.8 20 11.52 18 11.81 16.01"],"tags":["gene","gmo","helix","heredity","chromosome","nucleic acid"]},
"dog":{"d":["M11.25 16.25L12.75 16.25L12 17Z","M16 14L16 14.5","M4.42 11.25C4.14 12.33 4 13.44 4 14.56C4 18.73 7.58 21 12 21C16.42 21 20 18.73 20 14.56C20 13.44 19.83 12.32 19.51 11.25","M8 14L8 14.5","M8.5 8.5C8.12 9.55 7.42 10.53 6.16 11C4.23 11.72 2.58 10.7 2.5 10C2.39 9.01 3.68 3.47 6.5 3C8.42 2.68 10.15 3.84 10.15 5.23C11.42 4.91 12.74 4.93 14 5.28C14 3.89 15.84 2.68 17.77 3C20.59 3.47 21.88 9.01 21.77 10C21.69 10.7 20.04 11.72 18.11 11C16.85 10.53 16.26 9.55 15.87 8.5"],"tags":["animal","pet","puppy","hound","canine"]},
"dollar-sign":{"d":["M12 3L12 21","M17 5L9.5 5C7.57 5 6 6.57 6 8.5C6 10.43 7.57 12 9.5 12L14.5 12C16.43 12 18 13.57 18 15.5C18 17.43 16.43 19 14.5 19L6 19"],"tags":["currency","money","cash","banknote","funds","finance","payment","balance"]},
"door-open":{"d":["M10 21L2 21","M10 3L7 3C5.9 3 5 3.9 5 5L5 21","M14 12L14.01 12","M19 21L19 5C19 4.02 18.29 3.19 17.32 3.03L11.16 2.01C10.87 1.97 10.58 2.05 10.35 2.24C10.13 2.43 10 2.71 10 3L10 21C10 21.29 10.12 21.56 10.34 21.75C10.55 21.94 10.84 22.03 11.12 21.99Z","M22 21L19 21"],"tags":["entrance","entry","exit","ingress","egress","gate","gateway","emergency exit"]},
"download":{"d":["M12 15L12 3","M21 15L21 19C21 20.1 20.1 21 19 21L5 21C3.9 21 3 20.1 3 19L3 15","M7 10L12 15L17 10"],"tags":["import","export","save","pull","install","installation"]},
"drain":{"d":["M3 6L21 6","M5 6L8 12L16 12L19 6","M10 12L10 17","M14 12L14 17","M12 19L12 21.5"],"tags":["drainage","water","outlet","own"]},
"drill":{"d":["M10 18C10.55 18 11 18.45 11 19L11 21C11 21.55 10.55 22 10 22L5 22C3.34 22 2 20.66 2 19C2 18.45 2.45 18 3 18Z","M13 10L4 10C2.9 10 2 9.1 2 8L2 4C2 2.9 2.9 2 4 2L13 2C13.55 2 14 2.45 14 3L14 9C14 9.55 13.55 10 13 10L12.19 13.24C12.08 13.69 11.68 14 11.22 14L8 14","M14 4L17 4C17.55 4 18 4.45 18 5L18 7C18 7.55 17.55 8 17 8L14 8","M18 6L22 6","M5 10L3 18","M7 18L9 10"],"tags":["power","bit","head","hole","diy","toolbox","build","construction"]},
"droplet":{"d":["M12 22C15.87 22 19 18.87 19 15C19 13 18 11.1 16 9.5C14 7.9 12.5 5.5 12 3C11.5 5.5 10 7.9 8 9.5C6 11.1 5 13 5 15C5 18.87 8.13 22 12 22"],"tags":["water","weather","liquid","fluid","wet","moisture","damp","bead"]},
"droplets":{"d":["M7 16.3C9.2 16.3 11 14.47 11 12.25C11 11.09 10.43 9.99 9.29 9.06C8.15 8.13 7.29 6.75 7 5.3C6.71 6.75 5.86 8.14 4.71 9.06C3.56 9.98 3 11.1 3 12.25C3 14.47 4.8 16.3 7 16.3","M12.56 6.6C13.25 5.5 13.73 4.29 14 3.02C14.5 5.52 16 7.92 18 9.52C20 11.12 21 13.02 21 15.02C21.01 17.85 19.32 20.4 16.71 21.49C14.1 22.58 11.09 21.99 9.09 19.99"],"tags":["water","weather","liquid","fluid","wet","moisture","damp","bead"]},
"equal":{"d":["M5 9L19 9","M5 15L19 15"],"tags":["calculate","math","operator","assignment","code","="]},
"eraser":{"d":["M21 21L8 21C7.47 21 6.96 20.79 6.58 20.41L2.59 16.41C1.81 15.63 1.81 14.37 2.59 13.59L12.59 3.59C12.96 3.21 13.47 3 14 3C14.53 3 15.04 3.21 15.42 3.59L21.41 9.59C22.19 10.37 22.19 11.63 21.41 12.41L12.83 21","M5.08 11.09L13.91 19.92"],"tags":["minus","remove","delete","cancel","erase","subtract","reduce","clear"]},
"eye":{"d":["M2.06 12.35C1.98 12.12 1.98 11.88 2.06 11.65C3.72 7.63 7.65 5 12 5C16.35 5 20.28 7.63 21.94 11.65C22.02 11.88 22.02 12.12 21.94 12.35C20.28 16.37 16.35 19 12 19C7.65 19 3.72 16.37 2.06 12.35","M9 12C9 13.66 10.34 15 12 15C13.66 15 15 13.66 15 12C15 10.34 13.66 9 12 9C10.34 9 9 10.34 9 12Z"],"tags":["view","watch","see","show","expose","reveal","display","visible"]},
"eye-off":{"d":["M10.73 5.08C15.52 4.51 20.1 7.19 21.94 11.65C22.02 11.88 22.02 12.12 21.94 12.35C21.57 13.24 21.08 14.08 20.49 14.84","M14.08 14.16C12.91 15.29 11.04 15.28 9.88 14.12C8.72 12.96 8.71 11.09 9.84 9.92","M17.48 17.5C14.79 19.09 11.55 19.43 8.59 18.45C5.63 17.46 3.25 15.23 2.06 12.35C1.98 12.12 1.98 11.88 2.06 11.65C2.95 9.5 4.51 7.7 6.51 6.51","M2 2L22 22"],"tags":["view","watch","see","show","expose","reveal","display","visible"]},
"factory":{"d":["M12 16L12.01 16","M16 16L16.01 16","M3 19C3 20.1 3.9 21 5 21L19 21C20.1 21 21 20.1 21 19L21 8.5C21 8.32 20.9 8.15 20.74 8.06C20.58 7.97 20.39 7.98 20.23 8.08L15.77 10.92C15.61 11.02 15.42 11.03 15.26 10.94C15.1 10.85 15 10.68 15 10.5L15 8.5C15 8.32 14.9 8.15 14.74 8.06C14.58 7.97 14.39 7.98 14.23 8.08L9.77 10.92C9.62 11.02 9.42 11.03 9.26 10.94C9.1 10.85 9 10.68 9 10.5L9 5C9 3.9 8.1 3 7 3L5 3C3.9 3 3 3.9 3 5Z","M8 16L8.01 16"],"tags":["building","business","energy","industry","manufacture","sector"]},
"file":{"d":["M6 22C4.9 22 4 21.1 4 20L4 4C4 2.9 4.9 2 6 2L14 2C14.64 2 15.25 2.25 15.7 2.71L19.29 6.29C19.75 6.75 20 7.36 20 8L20 20C20 21.1 19.1 22 18 22Z","M14 2L14 7C14 7.55 14.45 8 15 8L20 8"],"tags":["document"]},
"file-text":{"d":["M6 22C4.9 22 4 21.1 4 20L4 4C4 2.9 4.9 2 6 2L14 2C14.64 2 15.25 2.25 15.7 2.71L19.29 6.29C19.75 6.75 20 7.36 20 8L20 20C20 21.1 19.1 22 18 22Z","M14 2L14 7C14 7.55 14.45 8 15 8L20 8","M10 9L8 9","M16 13L8 13","M16 17L8 17"],"tags":["document","text","typography","typesetting","formatting","writing","lines","paragraph"]},
"files":{"d":["M15 2L11 2C9.9 2 9 2.9 9 4L9 15C9 16.1 9.9 17 11 17L19 17C20.1 17 21 16.1 21 15L21 8","M16.71 2.71C16.25 2.25 15.64 2 15 2L15 7C15 7.55 15.45 8 16 8L21 8C21 7.36 20.75 6.75 20.29 6.29Z","M5 7C3.9 7 3 7.9 3 9L3 20C3 21.1 3.9 22 5 22L13 22C13.71 22 14.37 21.62 14.73 21"],"tags":["multiple","copy","documents"]},
"filter":{"d":["M2 5L22 5","M6 12L18 12","M9 19L15 19"],"tags":["text","typography","typesetting","formatting","writing","lines","paragraph","options"]},
"fish":{"d":["M6.5 12C7.44 8.54 11.44 6 15 6C18.56 6 21.06 8.54 22 12C21.06 15.47 18.56 18 15 18C11.44 18 7.44 15.47 6.5 12","M18 12L18 12.5","M16 17.93C13.33 14.43 13.33 9.57 16 6.07","M7 10.67C7 8 5.58 5.97 2.73 5.5C1.73 7 1.73 10.5 2.96 12C1.72 13.5 1.72 17 2.73 18.5C5.58 18.03 7 16 7 13.33","M10.46 7.26C10.2 5.88 9.17 4.24 8 3L13.8 3C14.78 3 15.62 3.7 15.78 4.67L16.01 6.07","M16.01 17.93L15.78 19.33C15.62 20.3 14.78 21 13.8 21L9.5 21C10.47 19.9 11 18.48 10.99 17.02"],"tags":["dish","restaurant","course","meal","seafood","pet","sea","marine"]},
"flag":{"d":["M4 22L4 4C4 3.69 4.15 3.39 4.4 3.2C5.44 2.42 6.7 2 8 2C11 2 13 4 15.33 4C16.67 4 17.69 3.73 18.4 3.2C18.7 2.97 19.11 2.94 19.45 3.11C19.79 3.27 20 3.62 20 4L20 14C20 14.31 19.85 14.61 19.6 14.8C18.56 15.58 17.3 16 16 16C13 16 11 14 8 14C6.52 14 5.1 14.54 4 15.53"],"tags":["report","marker","notification","warning","milestone","goal","notice","signal"]},
"flame":{"d":["M12 3C12.67 5.67 14 7.83 16 9.5C18 11.17 19 13 19 15C19 18.87 15.87 22 12 22C8.13 22 5 18.87 5 15C5 13.92 5.35 12.87 6 12C6 13.38 7.12 14.5 8.5 14.5C9.88 14.5 11 13.38 11 12C11 10 9.5 9 9.5 7C9.5 5.67 10.33 4.33 12 3"],"tags":["heat","burn","light","glow","ignite","passion","ember","fire"]},
"flask-conical":{"d":["M14 2L14 8C14 8.34 14.08 8.67 14.24 8.96L19.75 19.04C20.09 19.66 20.08 20.41 19.72 21.02C19.36 21.63 18.71 22 18 22L6 22C5.29 22 4.64 21.63 4.28 21.02C3.92 20.41 3.91 19.66 4.25 19.04L9.75 8.96C9.92 8.67 10 8.34 10 8L10 2","M6.45 15L17.55 15","M8.5 2L15.5 2"],"tags":["beaker","erlenmeyer","lab","chemistry","experiment","test"]},
"folder":{"d":["M20 20C21.1 20 22 19.1 22 18L22 8C22 6.9 21.1 6 20 6L12.1 6C11.42 6.01 10.78 5.67 10.41 5.1L9.6 3.9C9.23 3.34 8.6 3 7.93 3L4 3C2.9 3 2 3.9 2 5L2 18C2 19.1 2.9 20 4 20Z"],"tags":["directory"]},
"folder-open":{"d":["M6 14L7.5 11.1C7.83 10.44 8.5 10.02 9.24 10L20 10C20.62 10 21.2 10.28 21.58 10.77C21.96 11.26 22.09 11.9 21.94 12.5L20.4 18.5C20.17 19.39 19.37 20.01 18.45 20L4 20C2.9 20 2 19.1 2 18L2 5C2 3.9 2.9 3 4 3L7.9 3C8.58 2.99 9.22 3.33 9.59 3.9L10.4 5.1C10.77 5.66 11.4 6 12.07 6L18 6C19.1 6 20 6.9 20 8L20 10"],"tags":["directory"]},
"footprints":{"d":["M4 16L4 13.62C4 11.5 2.97 10.5 3 8C3.03 5.28 4.49 2 7.5 2C9.37 2 10 3.8 10 5.5C10 8.61 8 11.16 8 14.18L8 16C8 17.1 7.1 18 6 18C4.9 18 4 17.1 4 16","M20 20L20 17.62C20 15.5 21.03 14.5 21 12C20.97 9.28 19.51 6 16.5 6C14.63 6 14 7.8 14 9.5C14 12.61 16 15.16 16 18.18L16 20C16 21.1 16.9 22 18 22C19.1 22 20 21.1 20 20","M16 17L20 17","M4 13L8 13"],"tags":["steps","walking","foot","feet","trail","shoe"]},
"frame":{"d":["M4 21L4 6L20 6L20 21","M4 13L20 13","M2 21L6 21","M18 21L22 21"],"tags":["portal","building frame","structure","own"]},
"fuel":{"d":["M14 13L16 13C17.1 13 18 13.9 18 15L18 17C18 18.1 18.9 19 20 19C21.1 19 22 18.1 22 17L22 10C22 9.47 21.79 8.96 21.41 8.58L18 5","M14 21L14 5C14 3.9 13.1 3 12 3L5 3C3.9 3 3 3.9 3 5L3 21","M2 21L15 21","M3 9L14 9"],"tags":["filling-station","gas","petrol","tank"]},
"funnel":{"d":["M10 20C10 20.38 10.21 20.73 10.55 20.89L12.55 21.89C12.86 22.05 13.23 22.03 13.53 21.85C13.82 21.67 14 21.35 14 21L14 14C14 13.5 14.18 13.03 14.52 12.66L21.74 4.67C22 4.38 22.07 3.96 21.91 3.59C21.75 3.23 21.39 3 21 3L3 3C2.6 3 2.25 3.23 2.09 3.59C1.93 3.96 1.99 4.38 2.26 4.67L9.48 12.66C9.82 13.03 10 13.5 10 14Z"],"tags":["filter","hopper"]},
"gamepad-2":{"d":["M6 11L10 11","M8 9L8 13","M15 12L15.01 12","M18 10L18.01 10","M17.32 5L6.68 5C4.63 5 2.91 6.55 2.7 8.59L2.68 8.74C2.6 9.42 2 14.46 2 16C2 17.66 3.34 19 5 19C6 19 6.5 18.5 7 18L8.41 16.59C8.79 16.21 9.3 16 9.83 16L14.17 16C14.7 16 15.21 16.21 15.59 16.59L17 18C17.5 18.5 18 19 19 19C20.66 19 22 17.66 22 16C22 14.46 21.4 9.42 21.32 8.74C21.31 8.69 21.3 8.64 21.3 8.59C21.09 6.55 19.37 5 17.32 5"],"tags":["console"]},
"gauge":{"d":["M12 14L16 10","M3.34 19C0.91 14.8 1.85 9.46 5.57 6.34C9.29 3.22 14.71 3.22 18.43 6.34C22.15 9.46 23.09 14.8 20.66 19"],"tags":["dashboard","dial","meter","speed","pressure","measure","level"]},
"gift":{"d":["M12 7L12 21","M20 11L20 19C20 20.1 19.1 21 18 21L6 21C4.9 21 4 20.1 4 19L4 11","M7.5 7C6.12 7 5 5.88 5 4.5C5 3.12 6.12 2 7.5 2C9.47 1.97 11.26 3.95 12 7C12.74 3.95 14.53 1.97 16.5 2C17.88 2 19 3.12 19 4.5C19 5.88 17.88 7 16.5 7","M4 7L20 7C20.55 7 21 7.45 21 8L21 10C21 10.55 20.55 11 20 11L4 11C3.45 11 3 10.55 3 10L3 8C3 7.45 3.45 7 4 7Z"],"tags":["present","box","birthday","party"]},
"git-branch":{"d":["M15 6C10.03 6 6 10.03 6 15L6 3","M15 6C15 7.66 16.34 9 18 9C19.66 9 21 7.66 21 6C21 4.34 19.66 3 18 3C16.34 3 15 4.34 15 6Z","M3 18C3 19.66 4.34 21 6 21C7.66 21 9 19.66 9 18C9 16.34 7.66 15 6 15C4.34 15 3 16.34 3 18Z"],"tags":["code","version control","vcs","repository"]},
"git-merge":{"d":["M15 18C15 19.66 16.34 21 18 21C19.66 21 21 19.66 21 18C21 16.34 19.66 15 18 15C16.34 15 15 16.34 15 18Z","M3 6C3 7.66 4.34 9 6 9C7.66 9 9 7.66 9 6C9 4.34 7.66 3 6 3C4.34 3 3 4.34 3 6Z","M6 21L6 9C6 13.97 10.03 18 15 18"],"tags":["code","version control","ci/cd","cicd"]},
"globe":{"d":["M2 12C2 17.52 6.48 22 12 22C17.52 22 22 17.52 22 12C22 6.48 17.52 2 12 2C6.48 2 2 6.48 2 12Z","M12 2C6.67 7.6 6.67 16.4 12 22C17.33 16.4 17.33 7.6 12 2","M2 12L22 12"],"tags":["world","browser","language","translate","location","country","coverage","publish"]},
"graduation-cap":{"d":["M21.42 10.92C21.79 10.76 22.02 10.4 22.02 10C22.01 9.6 21.77 9.24 21.4 9.08L12.83 5.18C12.3 4.94 11.7 4.94 11.17 5.18L2.6 9.08C2.24 9.24 2 9.6 2 10C2 10.39 2.24 10.75 2.6 10.91L11.17 14.82C11.7 15.06 12.3 15.06 12.83 14.82Z","M22 10L22 16","M6 12.5L6 16C6 17.66 8.69 19 12 19C15.31 19 18 17.66 18 16L18 12.5"],"tags":["school","university","learn","study","mortarboard","education","ceremony","academic"]},
"grid-3x3":{"d":["M5 3L19 3C20.1 3 21 3.9 21 5L21 19C21 20.1 20.1 21 19 21L5 21C3.9 21 3 20.1 3 19L3 5C3 3.9 3.9 3 5 3Z","M3 9L21 9","M3 15L21 15","M9 3L9 21","M15 3L15 21"],"tags":["table","rows","columns"]},
"hammer":{"d":["M15 12L5.63 21.37C4.8 22.2 3.46 22.2 2.63 21.37C1.8 20.55 1.8 19.2 2.63 18.37L12 9","M18 15L22 11","M21.5 11.5L19.59 9.59C19.21 9.21 19 8.7 19 8.17L19 7.83C19 7.3 18.79 6.79 18.41 6.41L16.76 4.76C15.63 3.63 14.11 3 12.52 3L9 3L10.24 4.24C11.37 5.37 12 6.89 12 8.48L12 10L14 12L15.17 12C15.7 12 16.21 12.21 16.59 12.59L18.5 14.5"],"tags":["mallet","nails","diy","toolbox","build","construction"]},
"hand":{"d":["M18 11L18 6C18 4.9 17.1 4 16 4C14.9 4 14 4.9 14 6","M14 10L14 4C14 2.9 13.1 2 12 2C10.9 2 10 2.9 10 4L10 6","M10 10.5L10 6C10 4.9 9.1 4 8 4C6.9 4 6 4.9 6 6L6 14","M18 8C18 6.9 18.9 6 20 6C21.1 6 22 6.9 22 8L22 14C22 18.42 18.42 22 14 22L12 22C9.2 22 7.5 21.14 6.01 19.66L2.41 16.06C1.7 15.27 1.73 14.06 2.48 13.3C3.24 12.55 4.45 12.52 5.24 13.24L7 15"],"tags":["wave","move","mouse","grab","welcome","hello","hi","greeting"]},
"hand-helping":{"d":["M11 12L13 12C14.1 12 15 11.1 15 10C15 8.9 14.1 8 13 8L10 8C9.4 8 8.9 8.2 8.6 8.6L3 14","M7 18L8.6 16.6C8.9 16.2 9.4 16 10 16L14 16C15.1 16 16.1 15.6 16.8 14.8L21.4 10.4C22.2 9.64 22.24 8.37 21.48 7.57C20.72 6.77 19.45 6.73 18.65 7.49L14.45 11.39","M2 13L8 19"],"tags":["agreement","help","proposal","charity","begging","terms"]},
"handshake":{"d":["M11 17L13 19C13.83 19.83 15.17 19.83 16 19C16.83 18.17 16.83 16.83 16 16","M14 14L16.5 16.5C17.33 17.33 18.67 17.33 19.5 16.5C20.33 15.67 20.33 14.33 19.5 13.5L15.62 9.62C14.45 8.45 12.55 8.45 11.38 9.62L10.5 10.5C9.67 11.33 8.33 11.33 7.5 10.5C6.67 9.67 6.67 8.33 7.5 7.5L10.31 4.69C12.19 2.82 15.09 2.46 17.37 3.82L17.84 4.1C18.27 4.36 18.77 4.45 19.26 4.35L21 4","M21 3L22 14L20 14","M3 3L2 14L8.5 20.5C9.33 21.33 10.67 21.33 11.5 20.5C12.33 19.67 12.33 18.33 11.5 17.5","M3 4L11 4"],"tags":["agreement","partnership","deal","business","assistance","cooperation","friendship","union"]},
"hard-drive":{"d":["M10 16L10.01 16","M2.21 11.58C2.07 11.86 2 12.16 2 12.47L2 18C2 19.1 2.9 20 4 20L20 20C21.1 20 22 19.1 22 18L22 12.47C22 12.16 21.93 11.86 21.79 11.58L18.55 5.11C18.21 4.43 17.52 4 16.76 4L7.24 4C6.48 4 5.79 4.43 5.45 5.11Z","M21.95 12.01L2.05 12.01","M6 16L6.01 16"],"tags":["computer","server","memory","data","ssd","disk","hard disk","storage"]},
"hard-hat":{"d":["M10 10L10 5C10 4.45 10.45 4 11 4L13 4C13.55 4 14 4.45 14 5L14 10","M14 6C17.31 6 20 8.69 20 12L20 15","M4 15L4 12C4 8.69 6.69 6 10 6","M3 15L21 15C21.55 15 22 15.45 22 16L22 18C22 18.55 21.55 19 21 19L3 19C2.45 19 2 18.55 2 18L2 16C2 15.45 2.45 15 3 15Z"],"tags":["helmet","construction","safety"]},
"hash":{"d":["M4 9L20 9","M4 15L20 15","M10 3L8 21","M16 3L14 21"],"tags":["hashtag","number","pound"]},
"headphones":{"d":["M3 14L6 14C7.1 14 8 14.9 8 16L8 19C8 20.1 7.1 21 6 21L5 21C3.9 21 3 20.1 3 19L3 12C3 7.03 7.03 3 12 3C16.97 3 21 7.03 21 12L21 19C21 20.1 20.1 21 19 21L18 21C16.9 21 16 20.1 16 19L16 16C16 14.9 16.9 14 18 14L21 14"],"tags":["music","audio","sound"]},
"heart":{"d":["M2 9.5C2 7.22 3.4 5.18 5.53 4.36C7.66 3.55 10.07 4.13 11.59 5.82C11.7 5.94 11.84 6 12 6C12.16 6 12.3 5.94 12.41 5.82C13.93 4.12 16.34 3.53 18.47 4.35C20.61 5.16 22.01 7.22 22 9.5C22 11.79 20.5 13.5 19 15L13.51 20.31C13.13 20.75 12.59 21 12.01 21C11.44 21 10.89 20.76 10.51 20.33L5 15C3.5 13.5 2 11.8 2 9.5"],"tags":["favorite","favourite","like","love","save","wishlist","reaction","health"]},
"hexagon":{"d":["M21 16L21 8C21 7.29 20.62 6.63 20 6.27L13 2.27C12.38 1.91 11.62 1.91 11 2.27L4 6.27C3.38 6.63 3 7.29 3 8L3 16C3 16.71 3.38 17.37 4 17.73L11 21.73C11.62 22.09 12.38 22.09 13 21.73L20 17.73C20.62 17.37 21 16.71 21 16"],"tags":["shape","node.js","logo"]},
"hospital":{"d":["M12 7L12 11","M14 21L14 18C14 16.9 13.1 16 12 16C10.9 16 10 16.9 10 18L10 21","M14 9L10 9","M18 11L20 11C21.1 11 22 11.9 22 13L22 19C22 20.1 21.1 21 20 21L4 21C2.9 21 2 20.1 2 19L2 10C2 8.9 2.9 8 4 8L6 8","M18 21L18 5C18 3.9 17.1 3 16 3L8 3C6.9 3 6 3.9 6 5L6 21"],"tags":["infirmary","sanatorium","healthcare","doctor","hospice","clinic","emergency room","ward"]},
"hourglass":{"d":["M5 22L19 22","M5 2L19 2","M17 22L17 17.83C17 17.3 16.79 16.79 16.41 16.41L12 12L7.59 16.41C7.21 16.79 7 17.3 7 17.83L7 22","M7 2L7 6.17C7 6.7 7.21 7.21 7.59 7.59L12 12L16.41 7.59C16.79 7.21 17 6.7 17 6.17L17 2"],"tags":["clock","time","hour","minute","second","timestamp","timer","duration"]},
"house":{"d":["M15 21L15 13C15 12.45 14.55 12 14 12L10 12C9.45 12 9 12.45 9 13L9 21","M3 10C3 9.41 3.26 8.85 3.71 8.47L10.71 2.47C11.45 1.84 12.55 1.84 13.29 2.47L20.29 8.47C20.74 8.85 21 9.41 21 10L21 19C21 20.1 20.1 21 19 21L5 21C3.9 21 3 20.1 3 19Z"],"tags":["home","living","building","residence","architecture","homepage"]},
"i-beam":{"d":["M5 3L19 3L19 6L14 6L14 18L19 18L19 21L5 21L5 18L10 18L10 6L5 6Z"],"tags":["steel","section","girder","own"]},
"image":{"d":["M5 3L19 3C20.1 3 21 3.9 21 5L21 19C21 20.1 20.1 21 19 21L5 21C3.9 21 3 20.1 3 19L3 5C3 3.9 3.9 3 5 3Z","M7 9C7 10.1 7.9 11 9 11C10.1 11 11 10.1 11 9C11 7.9 10.1 7 9 7C7.9 7 7 7.9 7 9Z","M21 15L17.91 11.91C17.13 11.13 15.87 11.13 15.09 11.91L6 21"],"tags":["picture","photo"]},
"inbox":{"d":["M22 12L16 12L14 15L10 15L8 12L2 12","M5.45 5.11L2 12L2 18C2 19.1 2.9 20 4 20L20 20C21.1 20 22 19.1 22 18L22 12L18.55 5.11C18.21 4.43 17.52 4 16.76 4L7.24 4C6.48 4 5.79 4.43 5.45 5.11"],"tags":["email"]},
"infinity":{"d":["M6 16C11 16 13 8 18 8C20.21 8 22 9.79 22 12C22 14.21 20.21 16 18 16C13 16 11 8 6 8C3.79 8 2 9.79 2 12C2 14.21 3.79 16 6 16"],"tags":["unlimited","forever","loop","math","ci/cd","cicd","devops","pipeline"]},
"info":{"d":["M2 12C2 17.52 6.48 22 12 22C17.52 22 22 17.52 22 12C22 6.48 17.52 2 12 2C6.48 2 2 6.48 2 12Z","M12 16L12 12","M12 8L12.01 8"],"tags":["alphabet","character","text","font","typography","about","advice","clue"]},
"joint":{"d":["M2 9L10 9L10 16L2 16Z","M14 9L22 9L22 16L14 16Z","M7 12.5L17 12.5","M12 3L12 6","M12 19L12 21"],"tags":["expansion joint","dowel","slab","own"]},
"key":{"d":["M2 21L11.6 11.4","M7.5 15.5L9.8 17.8C10.18 18.19 10.18 18.81 9.8 19.2L7.7 21.3C7.31 21.68 6.69 21.68 6.3 21.3L4 19","M10 7.5C10 10.54 12.46 13 15.5 13C18.54 13 21 10.54 21 7.5C21 4.46 18.54 2 15.5 2C12.46 2 10 4.46 10 7.5Z"],"tags":["key","password","security","secure","keychain","key ring","access","credentials"]},
"languages":{"d":["M5 8L11 14","M4 14L10 8L12 5","M2 5L14 5","M7 2L8 2","M22 22L17 12L12 22","M14 18L20 18"],"tags":["alphabet","character","text","font","typography","translate"]},
"laptop":{"d":["M18 5C19.1 5 20 5.9 20 7L20 15.53C20 15.84 20.07 16.14 20.21 16.42L21.28 18.55C21.44 18.86 21.42 19.23 21.24 19.53C21.05 19.82 20.73 20 20.38 20L3.62 20C3.27 20 2.95 19.82 2.76 19.53C2.58 19.23 2.56 18.86 2.72 18.55L3.79 16.42C3.93 16.14 4 15.84 4 15.53L4 7C4 5.9 4.9 5 6 5Z","M20.05 15.99L3.95 15.99"],"tags":["computer","screen","remote"]},
"layers":{"d":["M12.83 2.18C12.3 1.94 11.7 1.94 11.17 2.18L2.6 6.08C2.24 6.24 2 6.6 2 7C2 7.39 2.24 7.75 2.6 7.91L11.18 11.82C11.71 12.06 12.31 12.06 12.84 11.82L21.42 7.92C21.78 7.76 22.02 7.4 22.02 7C22.02 6.61 21.78 6.25 21.42 6.09Z","M2 12C2 12.39 2.23 12.75 2.58 12.91L11.18 16.82C11.7 17.06 12.31 17.06 12.83 16.82L21.41 12.92C21.77 12.76 22 12.4 22 12","M2 17C2 17.39 2.23 17.75 2.58 17.91L11.18 21.82C11.7 22.06 12.31 22.06 12.83 21.82L21.41 17.92C21.77 17.76 22 17.4 22 17"],"tags":["stack","pile","pages","sheets","paperwork","copies","copy"]},
"layout-grid":{"d":["M4 3L9 3C9.55 3 10 3.45 10 4L10 9C10 9.55 9.55 10 9 10L4 10C3.45 10 3 9.55 3 9L3 4C3 3.45 3.45 3 4 3Z","M15 3L20 3C20.55 3 21 3.45 21 4L21 9C21 9.55 20.55 10 20 10L15 10C14.45 10 14 9.55 14 9L14 4C14 3.45 14.45 3 15 3Z","M15 14L20 14C20.55 14 21 14.45 21 15L21 20C21 20.55 20.55 21 20 21L15 21C14.45 21 14 20.55 14 20L14 15C14 14.45 14.45 14 15 14Z","M4 14L9 14C9.55 14 10 14.45 10 15L10 20C10 20.55 9.55 21 9 21L4 21C3.45 21 3 20.55 3 20L3 15C3 14.45 3.45 14 4 14Z"],"tags":["app","home","start","apps","menu","block","applications","collection"]},
"leaf":{"d":["M11 20C16.52 20 21 15.52 21 10C21 7.54 20.65 5.08 19.96 2.72C19.85 2.36 19.55 2.09 19.18 2.02C18.81 1.95 18.43 2.09 18.21 2.39C15.83 5.5 13 5.5 9.8 6.1C6.21 6.71 3.69 9.97 4 13.6C4.32 17.23 7.36 20.01 11 20","M2 21C2 19.05 3.14 17.27 4.91 16.46C7.61 15.21 8.35 15.24 11 13"],"tags":["sustainability","nature","energy","plant","autumn"]},
"leak":{"d":["M2 5L10 5L10 10L2 10Z","M14 5L22 5L22 10L14 10Z","M12 12.5C12 12.5 9.4 15.7 9.4 17.5C9.4 18.94 10.56 20.1 12 20.1C13.44 20.1 14.6 18.94 14.6 17.5C14.6 15.7 12 12.5 12 12.5Z","M12 4L12 9"],"tags":["joint","water","drip","own"]},
"letter-text":{"d":["M8 2L8 6","M12 2L12 6","M16 2L16 6","M6 4L18 4C19.1 4 20 4.9 20 6L20 20C20 21.1 19.1 22 18 22L6 22C4.9 22 4 21.1 4 20L4 6C4 4.9 4.9 4 6 4Z","M8 10L14 10","M8 14L16 14","M8 18L13 18"],"tags":["text","typography","typesetting","formatting","writing","lines","paragraph","notebook"]},
"library":{"d":["M16 6L20 20","M12 6L12 20","M8 8L8 20","M4 4L4 20"],"tags":["books","reading","written","authors","stories","fiction","novels","information"]},
"life-buoy":{"d":["M2 12C2 17.52 6.48 22 12 22C17.52 22 22 17.52 22 12C22 6.48 17.52 2 12 2C6.48 2 2 6.48 2 12Z","M4.93 4.93L9.17 9.17","M14.83 9.17L19.07 4.93","M14.83 14.83L19.07 19.07","M9.17 14.83L4.93 19.07","M8 12C8 14.21 9.79 16 12 16C14.21 16 16 14.21 16 12C16 9.79 14.21 8 12 8C9.79 8 8 9.79 8 12Z"],"tags":["preserver","life belt","lifesaver","help","rescue","ship","ring","raft"]},
"lightbulb":{"d":["M15 14C15.2 13 15.7 12.3 16.5 11.5C17.5 10.6 18 9.3 18 8C18 4.69 15.31 2 12 2C8.69 2 6 4.69 6 8C6 9 6.2 10.2 7.5 11.5C8.2 12.2 8.8 13 9 14","M9 18L15 18","M10 22L14 22"],"tags":["idea","bright","lights","suggest","suggestion"]},
"link":{"d":["M11 6L12.5 4.5C13.94 3.16 16.03 2.78 17.84 3.54C19.66 4.29 20.86 6.04 20.91 8.01C20.92 9.31 20.41 10.57 19.5 11.5L18 13","M13 18L11.5 19.5C10.06 20.84 7.97 21.22 6.16 20.46C4.34 19.71 3.14 17.96 3.09 15.99C3.08 14.69 3.59 13.43 4.5 12.5L6 11","M9 15L15 9"],"tags":["chain","url","www","http","https","website","hyperlink","web address"]},
"list":{"d":["M3 5L3.01 5","M3 12L3.01 12","M3 19L3.01 19","M8 5L21 5","M8 12L21 12","M8 19L21 19"],"tags":["text","typography","typesetting","formatting","writing","lines","paragraph","options"]},
"list-checks":{"d":["M13 5L21 5","M13 12L21 12","M13 19L21 19","M3 17L5 19L9 15","M3 7L5 9L9 5"],"tags":["text","typography","typesetting","formatting","writing","lines","paragraph","checkmark"]},
"list-ordered":{"d":["M11 5L21 5","M11 12L21 12","M11 19L21 19","M4 4L5 4L5 9","M4 9L6 9","M6.5 20L3.4 20C3.4 19 6 18.07 6 16.5C6 15.88 5.62 15.33 5.05 15.1C4.47 14.88 3.82 15.03 3.4 15.48"],"tags":["text","typography","typesetting","formatting","writing","lines","paragraph","digit"]},
"lock":{"d":["M5 11L19 11C20.1 11 21 11.9 21 13L21 20C21 21.1 20.1 22 19 22L5 22C3.9 22 3 21.1 3 20L3 13C3 11.9 3.9 11 5 11Z","M7 11L7 7C7 4.24 9.24 2 12 2C14.76 2 17 4.24 17 7L17 11"],"tags":["lock","padlock","private","privacy","protection","password","secure","security"]},
"lock-open":{"d":["M5 11L19 11C20.1 11 21 11.9 21 13L21 20C21 21.1 20.1 22 19 22L5 22C3.9 22 3 21.1 3 20L3 13C3 11.9 3.9 11 5 11Z","M7 11L7 7C7 4.43 8.94 2.28 11.5 2.02C14.05 1.76 16.39 3.48 16.9 6"],"tags":["lock","padlock","private","privacy","protection","password","secure","security"]},
"magnet":{"d":["M12 15L16 19","M2.35 10.65C1.88 11.12 1.88 11.88 2.35 12.35L4.65 14.65C5.12 15.12 5.88 15.12 6.35 14.65L12.38 8.62C13.21 7.79 14.55 7.79 15.38 8.62C16.21 9.45 16.21 10.79 15.38 11.62L9.35 17.65C8.88 18.12 8.88 18.88 9.35 19.35L11.65 21.65C12.12 22.12 12.88 22.12 13.35 21.65L19.72 15.28C22.75 12.24 22.75 7.32 19.72 4.28C16.68 1.24 11.75 1.24 8.72 4.28Z","M5 8L9 12"],"tags":["horseshoe","lock","science","snap"]},
"mail":{"d":["M22 7L13.01 12.73C12.39 13.09 11.62 13.09 11 12.73L2 7","M4 4L20 4C21.1 4 22 4.9 22 6L22 18C22 19.1 21.1 20 20 20L4 20C2.9 20 2 19.1 2 18L2 6C2 4.9 2.9 4 4 4Z"],"tags":["email","message","letter","unread"]},
"map":{"d":["M14.11 5.55C14.67 5.83 15.33 5.83 15.89 5.55L19.55 3.72C19.86 3.57 20.23 3.58 20.53 3.77C20.82 3.95 21 4.27 21 4.62L21 17.38C21 17.76 20.79 18.11 20.45 18.28L15.89 20.55C15.33 20.84 14.67 20.84 14.11 20.55L9.89 18.45C9.33 18.17 8.67 18.17 8.11 18.45L4.45 20.28C4.14 20.43 3.77 20.42 3.47 20.23C3.18 20.05 3 19.73 3 19.38L3 6.62C3 6.24 3.21 5.89 3.55 5.72L8.11 3.45C8.67 3.17 9.33 3.17 9.89 3.45Z","M15 5.76L15 20.76","M9 3.24L9 18.24"],"tags":["location","navigation","travel"]},
"map-pin":{"d":["M20 10C20 14.99 14.46 20.19 12.6 21.8C12.25 22.07 11.75 22.07 11.4 21.8C9.54 20.19 4 14.99 4 10C4 5.58 7.58 2 12 2C16.42 2 20 5.58 20 10","M9 10C9 11.66 10.34 13 12 13C13.66 13 15 11.66 15 10C15 8.34 13.66 7 12 7C10.34 7 9 8.34 9 10Z"],"tags":["location","waypoint","marker","drop"]},
"merge":{"d":["M8 6L12 2L16 6","M12 2L12 12.3C12.01 13.38 11.59 14.41 10.83 15.17L4 22","M20 22L15 17"],"tags":["combine","join","unite"]},
"message-circle":{"d":["M2.99 16.34C3.14 16.71 3.17 17.12 3.09 17.51L2.02 20.8C1.95 21.14 2.06 21.49 2.31 21.73C2.57 21.97 2.92 22.06 3.26 21.97L6.67 20.97C7.04 20.9 7.42 20.93 7.77 21.06C12.18 23.12 17.43 21.71 20.21 17.71C22.99 13.72 22.49 8.31 19.03 4.89C15.57 1.47 10.15 1.04 6.19 3.86C2.23 6.69 0.88 11.96 2.99 16.34"],"tags":["comment","chat","conversation","dialog","feedback","speech bubble"]},
"message-square":{"d":["M22 17C22 18.1 21.1 19 20 19L6.83 19C6.3 19 5.79 19.21 5.41 19.59L3.21 21.79C3.01 21.99 2.7 22.05 2.44 21.94C2.17 21.83 2 21.57 2 21.29L2 5C2 3.9 2.9 3 4 3L20 3C21.1 3 22 3.9 22 5Z"],"tags":["comment","chat","conversation","dialog","feedback","speech bubble"]},
"messages-square":{"d":["M16 10C16 11.1 15.1 12 14 12L6.83 12C6.3 12 5.79 12.21 5.41 12.59L3.21 14.79C3.01 14.99 2.7 15.05 2.44 14.94C2.17 14.83 2 14.57 2 14.29L2 4C2 2.9 2.9 2 4 2L14 2C15.1 2 16 2.9 16 4Z","M20 9C21.1 9 22 9.9 22 11L22 21.29C22 21.57 21.83 21.83 21.56 21.94C21.3 22.05 20.99 21.99 20.79 21.79L18.59 19.59C18.21 19.21 17.7 19 17.17 19L10 19C8.9 19 8 18.1 8 17L8 16"],"tags":["comment","chat","conversation","dialog","feedback","speech bubbles","copy","multiple"]},
"mic":{"d":["M12 19L12 22","M19 10L19 12C19 15.87 15.87 19 12 19C8.13 19 5 15.87 5 12L5 10","M12 2L12 2C13.66 2 15 3.34 15 5L15 12C15 13.66 13.66 15 12 15L12 15C10.34 15 9 13.66 9 12L9 5C9 3.34 10.34 2 12 2Z"],"tags":["record","sound","listen","radio","podcast","microphone"]},
"microscope":{"d":["M6 18L14 18","M3 22L21 22","M14 22C17.87 22 21 18.87 21 15C21 11.13 17.87 8 14 8L13 8","M9 14L11 14","M9 12C7.9 12 7 11.1 7 10L7 6L13 6L13 10C13 11.1 12.1 12 11 12Z","M12 6L12 3C12 2.45 11.55 2 11 2L9 2C8.45 2 8 2.45 8 3L8 6"],"tags":["medical","education","science","imaging","research"]},
"milestone":{"d":["M12 13L12 21","M12 3L12 6","M18.17 6C18.7 6 19.21 6.21 19.59 6.59L21.65 8.65C21.87 8.87 22 9.18 22 9.5C22 9.82 21.87 10.13 21.65 10.35L19.59 12.41C19.21 12.79 18.7 13 18.17 13L4 13C3.45 13 3 12.55 3 12L3 7C3 6.45 3.45 6 4 6Z"],"tags":["signpost","direction","right","east","forward","version control","waypoint"]},
"minus":{"d":["M5 12L19 12"],"tags":["minus","remove","delete","cancel","erase","subtract","reduce","clear"]},
"monitor":{"d":["M4 3L20 3C21.1 3 22 3.9 22 5L22 15C22 16.1 21.1 17 20 17L4 17C2.9 17 2 16.1 2 15L2 5C2 3.9 2.9 3 4 3Z","M8 21L16 21","M12 17L12 21"],"tags":["tv","computer","desktop","screen","display","external display","screen sharing","virtual machine"]},
"moon":{"d":["M20.98 12.49C20.72 17.32 16.68 21.09 11.84 21C6.99 20.91 3.09 17.01 3 12.16C2.91 7.32 6.67 3.28 11.51 3.01C11.92 2.99 12.13 3.47 11.91 3.82C10.43 6.19 10.78 9.26 12.76 11.24C14.73 13.22 17.81 13.57 20.18 12.09C20.53 11.87 21.01 12.08 20.98 12.49"],"tags":["dark","night"]},
"mountain":{"d":["M9.89 2.55C9.73 2.22 9.39 2.01 9.01 2C8.64 2 8.29 2.2 8.12 2.53L8.06 2.67L2.06 19.67C1.95 19.97 2 20.31 2.18 20.58C2.37 20.84 2.68 21 3 21L21 21C21.33 21 21.63 20.84 21.82 20.58C22 20.31 22.05 19.97 21.94 19.66L16.94 5.66C16.82 5.32 16.53 5.08 16.17 5.01C15.81 4.95 15.45 5.09 15.22 5.37L14.02 7.36C13.83 7.67 13.49 7.86 13.12 7.85C12.76 7.83 12.43 7.62 12.26 7.29Z"],"tags":["climb","hike","rock","peak","summit","terrain","elevation","altitude"]},
"move":{"d":["M12 2L12 22","M15 19L12 22L9 19","M19 9L22 12L19 15","M2 12L22 12","M5 9L2 12L5 15","M9 5L12 2L15 5"],"tags":["arrows"]},
"music":{"d":["M11.65 22L18 22C19.1 22 20 21.1 20 20L20 8C20 7.36 19.75 6.75 19.29 6.29L15.71 2.71C15.25 2.25 14.64 2 14 2L6 2C4.9 2 4 2.9 4 4L4 14.35","M14 2L14 7C14 7.55 14.45 8 15 8L20 8","M8 20L8 13L11 14.47","M4 20C4 21.1 4.9 22 6 22C7.1 22 8 21.1 8 20C8 18.9 7.1 18 6 18C4.9 18 4 18.9 4 20Z"],"tags":["document","audio","sound","noise","track","digital","recording","playback"]},
"network":{"d":["M17 16L21 16C21.55 16 22 16.45 22 17L22 21C22 21.55 21.55 22 21 22L17 22C16.45 22 16 21.55 16 21L16 17C16 16.45 16.45 16 17 16Z","M3 16L7 16C7.55 16 8 16.45 8 17L8 21C8 21.55 7.55 22 7 22L3 22C2.45 22 2 21.55 2 21L2 17C2 16.45 2.45 16 3 16Z","M10 2L14 2C14.55 2 15 2.45 15 3L15 7C15 7.55 14.55 8 14 8L10 8C9.45 8 9 7.55 9 7L9 3C9 2.45 9.45 2 10 2Z","M5 16L5 13C5 12.45 5.45 12 6 12L18 12C18.55 12 19 12.45 19 13L19 16","M12 12L12 8"],"tags":["network","nodes","edges","links","connections","relationships","structure","topology"]},
"neural-net":{"d":["M5 6C4.01 6 3.2 6.81 3.21 7.8C3.21 8.8 4.01 9.6 5 9.6C6 9.6 6.8 8.8 6.8 7.8C6.81 6.81 6 6 5.01 6","M5 14.5C4.01 14.5 3.2 15.31 3.21 16.3C3.21 17.3 4.01 18.1 5 18.1C6 18.1 6.8 17.3 6.8 16.3C6.81 15.31 6 14.5 5.01 14.5","M12 2.5C11.01 2.5 10.2 3.31 10.21 4.3C10.21 5.3 11.01 6.1 12 6.1C13 6.1 13.8 5.3 13.8 4.3C13.81 3.31 13 2.5 12.01 2.5","M12 10.2C11.01 10.2 10.2 11.01 10.21 12C10.21 13 11.01 13.8 12 13.8C13 13.8 13.8 13 13.8 12C13.81 11.01 13 10.2 12.01 10.2","M12 18C11.01 18 10.2 18.81 10.21 19.8C10.21 20.8 11.01 21.6 12 21.6C13 21.6 13.8 20.8 13.8 19.8C13.81 18.81 13 18 12.01 18","M19 10.2C18.01 10.2 17.2 11.01 17.21 12C17.21 13 18.01 13.8 19.01 13.8C20 13.8 20.8 13 20.8 12C20.81 11.01 20 10.2 19.01 10.2","M6.7 7L10.3 4.9","M6.7 8.6L10.3 11.2","M6.7 15.6L10.3 12.8","M6.7 17.1L10.3 19","M13.7 5.2L17.5 10.6","M13.8 12L17.2 12","M13.7 18.8L17.6 13.5"],"tags":["layers","model","deep learning","own"]},
"newspaper":{"d":["M15 18L10 18","M18 14L10 14","M4 22L20 22C21.1 22 22 21.1 22 20L22 4C22 2.9 21.1 2 20 2L8 2C6.9 2 6 2.9 6 4L6 20C6 21.1 5.1 22 4 22C2.9 22 2 21.1 2 20L2 11C2 9.9 2.9 9 4 9L6 9","M11 6L17 6C17.55 6 18 6.45 18 7L18 9C18 9.55 17.55 10 17 10L11 10C10.45 10 10 9.55 10 9L10 7C10 6.45 10.45 6 11 6Z"],"tags":["text","typography","typesetting","formatting","writing","lines","paragraph","news"]},
"notebook":{"d":["M2 6L6 6","M2 10L6 10","M2 14L6 14","M2 18L6 18","M6 2L18 2C19.1 2 20 2.9 20 4L20 20C20 21.1 19.1 22 18 22L6 22C4.9 22 4 21.1 4 20L4 4C4 2.9 4.9 2 6 2Z","M16 2L16 22"],"tags":["notepad","notes","stationery","sketchbook","moleskine","closure","strap","band"]},
"package":{"d":["M11 21.73C11.62 22.09 12.38 22.09 13 21.73L20 17.73C20.62 17.37 21 16.71 21 16L21 8C21 7.29 20.62 6.63 20 6.27L13 2.27C12.38 1.91 11.62 1.91 11 2.27L4 6.27C3.38 6.63 3 7.29 3 8L3 16C3 16.71 3.38 17.37 4 17.73Z","M12 22L12 12","M3.29 7L12 12L20.71 7","M7.5 4.27L16.5 9.42"],"tags":["box","container","storage","sealed","delivery","undelivered","unopened","packed"]},
"palette":{"d":["M12 22C6.48 22 2 17.52 2 12C2 6.48 6.48 2 12 2C17.52 2 22 6.03 22 11C22 13.76 19.76 16 17 16L14.75 16C14.09 16 13.48 16.37 13.18 16.97C12.89 17.56 12.95 18.27 13.35 18.8L13.65 19.2C14.05 19.73 14.11 20.44 13.82 21.03C13.52 21.63 12.91 22 12.25 22Z","M13 6.5C13 6.78 13.22 7 13.5 7C13.78 7 14 6.78 14 6.5C14 6.22 13.78 6 13.5 6C13.22 6 13 6.22 13 6.5Z","M17 10.5C17 10.78 17.22 11 17.5 11C17.78 11 18 10.78 18 10.5C18 10.22 17.78 10 17.5 10C17.22 10 17 10.22 17 10.5Z","M6 12.5C6 12.78 6.22 13 6.5 13C6.78 13 7 12.78 7 12.5C7 12.22 6.78 12 6.5 12C6.22 12 6 12.22 6 12.5Z","M8 7.5C8 7.78 8.22 8 8.5 8C8.78 8 9 7.78 9 7.5C9 7.22 8.78 7 8.5 7C8.22 7 8 7.22 8 7.5Z"],"tags":["colors","colours","theme","scheme","paint","watercolor","watercolour","artist"]},
"pause":{"d":["M15 3L18 3C18.55 3 19 3.45 19 4L19 20C19 20.55 18.55 21 18 21L15 21C14.45 21 14 20.55 14 20L14 4C14 3.45 14.45 3 15 3Z","M6 3L9 3C9.55 3 10 3.45 10 4L10 20C10 20.55 9.55 21 9 21L6 21C5.45 21 5 20.55 5 20L5 4C5 3.45 5.45 3 6 3Z"],"tags":["suspend","hold","halt","wait","freeze","stop","break","interruption"]},
"pavement":{"d":["M2 8L12 4L22 8L12 12Z","M2 12L12 16L22 12","M2 16L12 20L22 16"],"tags":["layers","road structure","asphalt","own"]},
"pen-tool":{"d":["M18 13L17.35 8.26C17.13 6.73 16.06 5.46 14.59 5L5.43 2.1C4.72 1.87 3.94 2.06 3.41 2.59L2.59 3.41C2.06 3.94 1.87 4.72 2.1 5.43L5 14.59C5.46 16.06 6.73 17.13 8.26 17.35L13 18","M18.65 12.35C19.12 11.88 19.88 11.88 20.35 12.35L21.65 13.65C22.12 14.12 22.12 14.88 21.65 15.35L15.35 21.65C14.88 22.12 14.12 22.12 13.65 21.65L12.35 20.35C11.88 19.88 11.88 19.12 12.35 18.65Z","M3 3L9.59 9.59","M9 11C9 12.1 9.9 13 11 13C12.1 13 13 12.1 13 11C13 9.9 12.1 9 11 9C9.9 9 9 9.9 9 11Z"],"tags":["vector","drawing","path"]},
"pencil":{"d":["M21.17 6.81C22.27 5.71 22.28 3.93 21.17 2.83C20.07 1.72 18.29 1.72 17.19 2.83L3.84 16.17C3.61 16.41 3.44 16.69 3.34 17L2.02 21.36C1.97 21.53 2.02 21.72 2.15 21.85C2.28 21.98 2.47 22.03 2.64 21.98L7 20.66C7.31 20.56 7.6 20.39 7.83 20.16Z","M15 5L19 9"],"tags":["edit","modify","update","revise","amend","create","change","write"]},
"percent":{"d":["M19 5L5 19","M4 6.5C4 7.88 5.12 9 6.5 9C7.88 9 9 7.88 9 6.5C9 5.12 7.88 4 6.5 4C5.12 4 4 5.12 4 6.5Z","M15 17.5C15 18.88 16.12 20 17.5 20C18.88 20 20 18.88 20 17.5C20 16.12 18.88 15 17.5 15C16.12 15 15 16.12 15 17.5Z"],"tags":["discount","sale","offer","deal","markdown","savings","reduction","rate"]},
"person-standing":{"d":["M12 8L12 14","M15 21L14.42 19.27C13.81 17.43 13 15.66 12 14C11 15.66 10.19 17.43 9.58 19.27L9 21","M7 13C7 13 9.41 8 12 8C14.59 8 17 13 17 13","M11 4C11 4.55 11.45 5 12 5C12.55 5 13 4.55 13 4C13 3.45 12.55 3 12 3C11.45 3 11 3.45 11 4Z"],"tags":["people","human","body","stick figure","upright","posture","stance","idle"]},
"pickaxe":{"d":["M14 13L5.62 21.38C4.79 22.21 3.45 22.21 2.62 21.38C1.79 20.55 1.79 19.21 2.62 18.38L11 10","M15.97 4.03C12.98 2.13 9.34 1.53 5.9 2.37C4.5 2.72 4.81 4.53 6.18 4.97C8.27 5.65 10.24 6.67 12 8","M16 12C17.32 13.76 18.35 15.73 19.03 17.82C19.47 19.19 21.29 19.5 21.63 18.1C22.47 14.67 21.88 11.05 20 8.07","M18.35 3.35C17.88 2.88 17.12 2.88 16.65 3.35L11.35 8.65C10.88 9.12 10.88 9.88 11.35 10.35L13.65 12.65C14.12 13.12 14.88 13.12 15.35 12.65L20.65 7.35C21.12 6.88 21.12 6.12 20.65 5.65Z"],"tags":["mining","mine","land worker","extraction","labor","construction","progress","advancement"]},
"pill":{"d":["M10.5 20.5L20.5 10.5C21.77 9.25 22.28 7.42 21.82 5.7C21.37 3.98 20.02 2.63 18.3 2.18C16.58 1.72 14.75 2.23 13.5 3.5L3.5 13.5C2.23 14.75 1.72 16.58 2.18 18.3C2.63 20.02 3.98 21.37 5.7 21.82C7.42 22.28 9.25 21.77 10.5 20.5","M8.5 8.5L15.5 15.5"],"tags":["medicine","medication","drug","prescription","tablet","pharmacy","sick","illness"]},
"plane":{"d":["M17.8 19.2L16 11L19.5 7.5C21 6 21.5 4 21 3C20 2.5 18 3 16.5 4.5L13 8L4.8 6.2C4.3 6.1 3.9 6.3 3.7 6.7L3.4 7.2C3.2 7.7 3.3 8.2 3.7 8.5L9 12L7 15L4 15L3 16L6 18L8 21L9 20L9 17L12 15L15.5 20.3C15.8 20.7 16.3 20.8 16.8 20.6L17.3 20.4C17.7 20.1 17.9 19.7 17.8 19.2"],"tags":["plane","trip","airplane"]},
"play":{"d":["M5 5C5 4.28 5.38 3.62 6 3.27C6.62 2.91 7.39 2.91 8.01 3.27L20 10.27C20.62 10.63 21 11.29 21 12C21 12.71 20.62 13.37 20.01 13.73L8.01 20.73C7.39 21.09 6.62 21.09 6 20.73C5.38 20.38 5 19.72 5 19Z"],"tags":["start","run","running","execute","launch","resume","preview","begin"]},
"plug":{"d":["M12 22L12 17","M15 8L15 2","M17 8C17.55 8 18 8.45 18 9L18 13C18 15.21 16.21 17 14 17L10 17C7.79 17 6 15.21 6 13L6 9C6 8.45 6.45 8 7 8Z","M9 8L9 2"],"tags":["electricity","energy","electronics","socket","outlet","power","voltage","current"]},
"plus":{"d":["M5 12L19 12","M12 5L12 19"],"tags":["plus","add","new","create","+","increase","increment","extra"]},
"power":{"d":["M12 2L12 12","M18.4 6.6C21.91 10.11 21.91 15.8 18.41 19.31C14.91 22.83 9.22 22.85 5.7 19.35C2.17 15.86 2.14 10.17 5.63 6.64"],"tags":["on","off","device","switch","toggle","binary","boolean","reboot"]},
"printer":{"d":["M6 18L4 18C2.9 18 2 17.1 2 16L2 11C2 9.9 2.9 9 4 9L20 9C21.1 9 22 9.9 22 11L22 16C22 17.1 21.1 18 20 18L18 18","M6 9L6 3C6 2.45 6.45 2 7 2L17 2C17.55 2 18 2.45 18 3L18 9","M7 14L17 14C17.55 14 18 14.45 18 15L18 21C18 21.55 17.55 22 17 22L7 22C6.45 22 6 21.55 6 21L6 15C6 14.45 6.45 14 7 14Z"],"tags":["fax","office","device"]},
"puzzle":{"d":["M15.39 4.39C15.65 4.65 16.02 4.74 16.37 4.65C16.72 4.55 16.99 4.27 17.07 3.92C17.36 2.72 18.47 1.91 19.7 2.01C20.92 2.1 21.9 3.08 21.99 4.3C22.09 5.53 21.28 6.64 20.08 6.93C19.73 7.02 19.45 7.28 19.35 7.63C19.26 7.98 19.35 8.36 19.61 8.61L21.29 10.29C21.75 10.75 22 11.36 22 12C22 12.64 21.75 13.25 21.29 13.71L19.61 15.39C19.35 15.65 18.98 15.74 18.63 15.65C18.28 15.55 18.01 15.27 17.93 14.92C17.64 13.72 16.53 12.91 15.3 13.01C14.08 13.1 13.1 14.08 13.01 15.3C12.91 16.53 13.72 17.64 14.92 17.93C15.27 18.02 15.55 18.28 15.65 18.63C15.74 18.98 15.65 19.36 15.39 19.61L13.71 21.29C13.25 21.75 12.64 22 12 22C11.36 22 10.75 21.75 10.29 21.29L8.61 19.61C8.35 19.35 7.98 19.26 7.63 19.35C7.28 19.45 7.01 19.73 6.93 20.08C6.64 21.28 5.53 22.09 4.3 21.99C3.08 21.9 2.1 20.92 2.01 19.7C1.91 18.47 2.72 17.36 3.92 17.07C4.27 16.98 4.55 16.72 4.65 16.37C4.74 16.02 4.65 15.64 4.39 15.39L2.71 13.71C2.25 13.25 2 12.64 2 12C2 11.36 2.25 10.75 2.71 10.29L4.39 8.61C4.65 8.35 5.02 8.26 5.37 8.35C5.72 8.45 5.99 8.73 6.07 9.08C6.36 10.28 7.47 11.09 8.7 10.99C9.92 10.9 10.9 9.92 10.99 8.7C11.09 7.47 10.28 6.36 9.08 6.07C8.73 5.98 8.45 5.72 8.35 5.37C8.26 5.02 8.35 4.64 8.61 4.39L10.29 2.71C10.75 2.25 11.36 2 12 2C12.64 2 13.25 2.25 13.71 2.71Z"],"tags":["component","module","part","piece"]},
"pyramid":{"d":["M2.5 16.88C2.26 16.74 2.09 16.51 2.03 16.23C1.97 15.96 2.02 15.68 2.18 15.45L11.18 2.43C11.37 2.16 11.67 2 12 2C12.33 2 12.63 2.16 12.82 2.43L21.82 15.44C21.98 15.67 22.04 15.96 21.98 16.23C21.92 16.5 21.74 16.74 21.5 16.88L12.99 21.74C12.38 22.09 11.62 22.09 11.01 21.74Z","M12 2L12 22"],"tags":["prism","triangle","triangular","hierarchy","structure","geometry","ancient","egyptian"]},
"quote":{"d":["M16 3C14.9 3 14 3.9 14 5L14 11C14 12.1 14.9 13 16 13C16.55 13 17 13.45 17 14L17 15C17 16.1 16.1 17 15 17C14.45 17 14 17.45 14 18L14 20C14 20.55 14.45 21 15 21C18.31 21 21 18.31 21 15L21 5C21 3.9 20.1 3 19 3Z","M5 3C3.9 3 3 3.9 3 5L3 11C3 12.1 3.9 13 5 13C5.55 13 6 13.45 6 14L6 15C6 16.1 5.1 17 4 17C3.45 17 3 17.45 3 18L3 20C3 20.55 3.45 21 4 21C7.31 21 10 18.31 10 15L10 5C10 3.9 9.1 3 8 3Z"],"tags":["quotation"]},
"rebar":{"d":["M3 5L21 5L21 19L3 19Z","M7 9.5C6.17 9.5 5.5 10.18 5.51 11C5.51 11.83 6.18 12.5 7 12.5C7.83 12.5 8.5 11.83 8.5 11C8.51 10.18 7.84 9.5 7.01 9.5","M12 13C11.17 13 10.5 13.68 10.51 14.5C10.51 15.33 11.18 16 12 16C12.83 16 13.5 15.33 13.5 14.5C13.51 13.68 12.84 13 12.01 13","M17 9.5C16.17 9.5 15.5 10.18 15.51 11C15.51 11.83 16.18 12.5 17.01 12.5C17.83 12.5 18.5 11.83 18.5 11C18.51 10.18 17.84 9.5 17.01 9.5"],"tags":["reinforced concrete","section","own"]},
"receipt":{"d":["M12 17L12 7","M16 8L10 8C8.9 8 8 8.9 8 10C8 11.1 8.9 12 10 12L14 12C15.1 12 16 12.9 16 14C16 15.1 15.1 16 14 16L8 16","M4 3C4 2.45 4.45 2 5 2C5.25 2 5.49 2.07 5.7 2.2L6.63 2.8C7.06 3.07 7.61 3.07 8.03 2.8L8.97 2.2C9.39 1.93 9.94 1.93 10.37 2.2L11.3 2.8C11.73 3.07 12.27 3.07 12.7 2.8L13.63 2.2C14.06 1.93 14.61 1.93 15.03 2.2L15.97 2.8C16.39 3.07 16.94 3.07 17.37 2.8L18.3 2.2C18.51 2.07 18.75 2 19 2C19.55 2 20 2.45 20 3L20 21C20 21.55 19.55 22 19 22C18.75 22 18.51 21.93 18.3 21.8L17.37 21.2C16.94 20.93 16.39 20.93 15.97 21.2L15.03 21.8C14.61 22.07 14.06 22.07 13.63 21.8L12.7 21.2C12.27 20.93 11.73 20.93 11.3 21.2L10.37 21.8C9.94 22.07 9.39 22.07 8.97 21.8L8.03 21.2C7.61 20.93 7.06 20.93 6.63 21.2L5.7 21.8C5.49 21.93 5.25 22 5 22C4.45 22 4 21.55 4 21Z"],"tags":["bill","voucher","slip","check","counterfoil","currency","dollar","usd"]},
"recycle":{"d":["M7 19L4.82 19C4.17 19 3.58 18.67 3.24 18.12C2.93 17.57 2.92 16.89 3.24 16.34L7.2 9.5","M11 19L19.2 19C19.84 19 20.43 18.66 20.76 18.11C21.08 17.56 21.08 16.88 20.76 16.34L19.53 14.21","M14 16L11 19L14 22","M8.29 13.6L7.2 9.5L3.1 10.6","M9.34 5.81L10.44 3.92C10.76 3.36 11.34 3.01 11.98 3C12.62 3 13.21 3.34 13.53 3.89L17.47 10.73","M13.38 9.63L17.47 10.73L18.57 6.63"],"tags":["sustainability","salvage","arrows"]},
"refresh-cw":{"d":["M3 12C3 7.03 7.03 3 12 3C14.52 3.01 16.93 3.99 18.74 5.74L21 8","M21 3L21 8L16 8","M21 12C21 16.97 16.97 21 12 21C9.48 20.99 7.07 20.01 5.26 18.26L3 16","M8 16L3 16L3 21"],"tags":["synchronize","synchronise","refresh","reload","update","reconnect","retry","renew"]},
"regex":{"d":["M17 3L17 13","M12.67 5.5L21.33 10.5","M12.67 10.5L21.33 5.5","M5 15L7 15C8.1 15 9 15.9 9 17L9 19C9 20.1 8.1 21 7 21L5 21C3.9 21 3 20.1 3 19L3 17C3 15.9 3.9 15 5 15Z"],"tags":["search","text","code"]},
"repeat":{"d":["M17 2L21 6L17 10","M3 11L3 10C3 7.79 4.79 6 7 6L21 6","M7 22L3 18L7 14","M21 13L21 14C21 16.21 19.21 18 17 18L3 18"],"tags":["loop","arrows"]},
"road":{"d":["M12 17L12 21","M12 5L12 3","M12 9L12 12","M2.08 18.45C1.9 19.05 2.02 19.7 2.4 20.2C2.78 20.71 3.37 21 4 21L20 21C20.63 21 21.22 20.71 21.6 20.2C21.98 19.7 22.1 19.05 21.92 18.45L17.92 4.45C17.68 3.59 16.89 3 16 3L8 3C7.11 3 6.32 3.59 6.08 4.45Z"],"tags":["road","street","highway","route","path","transport","traffic","drive"]},
"rocket":{"d":["M12 15L12 20C12 20 15.03 19.45 16 18C17.08 16.38 16 13 16 13","M4.5 16.5C3 17.76 2.5 21.5 2.5 21.5C2.5 21.5 6.24 21 7.5 19.5C8.21 18.66 8.2 17.37 7.41 16.59C6.61 15.82 5.35 15.78 4.5 16.5","M9 12C9.53 10.62 10.2 9.3 11 8.05C13.37 4.26 17.53 1.97 22 2C22 4.72 21.22 9.5 16 13C14.74 13.8 13.4 14.47 12 15Z","M9 12L4 12C4 12 4.55 8.97 6 8C7.62 6.92 11 8.05 11 8.05"],"tags":["release","boost","launch","space","version","deploy","deployment"]},
"rotate-ccw":{"d":["M3 12C3 16.97 7.03 21 12 21C16.97 21 21 16.97 21 12C21 7.03 16.97 3 12 3C9.48 3.01 7.07 3.99 5.26 5.74L3 8","M3 3L3 8L8 8"],"tags":["arrow","left","counter-clockwise","restart","reload","rerun","refresh","backup"]},
"route":{"d":["M9 5L17.5 5C19.43 5 21 6.57 21 8.5C21 10.43 19.43 12 17.5 12L6.5 12C4.57 12 3 13.57 3 15.5C3 17.43 4.57 19 6.5 19L15 19","M15 19C15 20.66 16.34 22 18 22C19.66 22 21 20.66 21 19C21 17.34 19.66 16 18 16C16.34 16 15 17.34 15 19Z","M3 5C3 6.66 4.34 8 6 8C7.66 8 9 6.66 9 5C9 3.34 7.66 2 6 2C4.34 2 3 3.34 3 5Z"],"tags":["path","journey","planner","points","stops","stations","direction","right"]},
"ruler":{"d":["M21.3 15.3C21.75 15.75 22.01 16.36 22.01 17C22.01 17.64 21.75 18.25 21.3 18.7L18.7 21.3C18.25 21.75 17.64 22.01 17 22.01C16.36 22.01 15.75 21.75 15.3 21.3L2.7 8.7C1.76 7.76 1.76 6.24 2.7 5.3L5.3 2.7C6.24 1.76 7.76 1.76 8.7 2.7Z","M14.5 12.5L16.5 10.5","M11.5 9.5L13.5 7.5","M8.5 6.5L10.5 4.5","M17.5 15.5L19.5 13.5"],"tags":["measurements","centimeters","cm","millimeters","mm","metre","foot","feet"]},
"scale":{"d":["M12 3L12 21","M19 8L22 16C20.22 17.33 17.78 17.33 16 16ZL19 7","M3 7L4 7C6.79 7 9.54 6.31 12 5C14.46 6.31 17.21 7 20 7L21 7","M5 8L8 16C6.22 17.33 3.78 17.33 2 16ZL5 7","M7 21L17 21"],"tags":["balance","legal","license","right","rule","law","justice","weight"]},
"scan-text":{"d":["M3 7L3 5C3 3.9 3.9 3 5 3L7 3","M17 3L19 3C20.1 3 21 3.9 21 5L21 7","M21 17L21 19C21 20.1 20.1 21 19 21L17 21","M7 21L5 21C3.9 21 3 20.1 3 19L3 17","M7 8L15 8","M7 12L17 12","M7 16L13 16"],"tags":["qr-code","barcode","checkout","augmented reality","ar","target","surveillance","camera"]},
"scissors":{"d":["M3 6C3 7.66 4.34 9 6 9C7.66 9 9 7.66 9 6C9 4.34 7.66 3 6 3C4.34 3 3 4.34 3 6Z","M8.12 8.12L12 12","M20 4L8.12 15.88","M3 18C3 19.66 4.34 21 6 21C7.66 21 9 19.66 9 18C9 16.34 7.66 15 6 15C4.34 15 3 16.34 3 18Z","M14.8 14.8L20 20"],"tags":["cut","snip","chop","stationery","crafts"]},
"scroll-text":{"d":["M15 12L10 12","M15 8L10 8","M19 17L19 5C19 3.9 18.1 3 17 3L4 3","M8 21L20 21C21.1 21 22 20.1 22 19L22 18C22 17.45 21.55 17 21 17L11 17C10.45 17 10 17.45 10 18L10 19C10 20.1 9.1 21 8 21C6.9 21 6 20.1 6 19L6 5C6 3.9 5.1 3 4 3C2.9 3 2 3.9 2 5L2 7C2 7.55 2.45 8 3 8L6 8"],"tags":["paper","log","scripture","document","notes","parchment","list","long"]},
"search":{"d":["M21 21L16.66 16.66","M3 11C3 15.42 6.58 19 11 19C15.42 19 19 15.42 19 11C19 6.58 15.42 3 11 3C6.58 3 3 6.58 3 11Z"],"tags":["search","magnifier","scan","scanning","browsing","finding","find","lookup"]},
"server":{"d":["M4 2L20 2C21.1 2 22 2.9 22 4L22 8C22 9.1 21.1 10 20 10L4 10C2.9 10 2 9.1 2 8L2 4C2 2.9 2.9 2 4 2Z","M4 14L20 14C21.1 14 22 14.9 22 16L22 20C22 21.1 21.1 22 20 22L4 22C2.9 22 2 21.1 2 20L2 16C2 14.9 2.9 14 4 14Z","M6 6L6.01 6","M6 18L6.01 18"],"tags":["cloud","storage"]},
"settings":{"d":["M9.67 4.14C9.79 2.93 10.79 2.02 12 2.02C13.21 2.02 14.22 2.93 14.33 4.14C14.4 4.9 14.83 5.58 15.49 5.96C16.15 6.34 16.96 6.37 17.65 6.05C18.75 5.55 20.04 5.97 20.64 7.01C21.24 8.05 20.96 9.38 19.98 10.08C19.35 10.52 18.98 11.24 18.98 12C18.98 12.76 19.35 13.48 19.98 13.91C20.96 14.62 21.24 15.95 20.64 16.99C20.04 18.03 18.75 18.45 17.65 17.95C16.96 17.63 16.15 17.66 15.49 18.04C14.83 18.42 14.4 19.1 14.33 19.86C14.22 21.06 13.21 21.98 12 21.98C10.79 21.98 9.79 21.06 9.67 19.86C9.6 19.1 9.17 18.42 8.51 18.04C7.85 17.66 7.04 17.63 6.35 17.95C5.25 18.45 3.96 18.03 3.36 16.99C2.76 15.95 3.04 14.62 4.02 13.92C4.65 13.48 5.02 12.76 5.02 12C5.02 11.24 4.65 10.52 4.02 10.08C3.04 9.38 2.76 8.05 3.36 7.01C3.96 5.97 5.25 5.56 6.35 6.05C7.04 6.37 7.85 6.34 8.51 5.96C9.17 5.58 9.6 4.9 9.67 4.14","M9 12C9 13.66 10.34 15 12 15C13.66 15 15 13.66 15 12C15 10.34 13.66 9 12 9C10.34 9 9 10.34 9 12Z"],"tags":["cog","cogwheel","gear","pinion","sprocket","settings","configuration","preferences"]},
"shapes":{"d":["M8.3 10C8.04 10.01 7.79 9.88 7.66 9.65C7.52 9.42 7.53 9.14 7.67 8.92L11.4 3C11.52 2.79 11.74 2.65 11.99 2.64C12.23 2.63 12.46 2.75 12.6 2.96L16.3 8.9C16.45 9.11 16.47 9.39 16.35 9.62C16.23 9.85 15.99 10 15.73 10Z","M4 14L9 14C9.55 14 10 14.45 10 15L10 20C10 20.55 9.55 21 9 21L4 21C3.45 21 3 20.55 3 20L3 15C3 14.45 3.45 14 4 14Z","M14 17.5C14 19.43 15.57 21 17.5 21C19.43 21 21 19.43 21 17.5C21 15.57 19.43 14 17.5 14C15.57 14 14 15.57 14 17.5Z"],"tags":["triangle","equilateral","square","circle","classification","different","collection","toy"]},
"share-2":{"d":["M15 5C15 6.66 16.34 8 18 8C19.66 8 21 6.66 21 5C21 3.34 19.66 2 18 2C16.34 2 15 3.34 15 5Z","M3 12C3 13.66 4.34 15 6 15C7.66 15 9 13.66 9 12C9 10.34 7.66 9 6 9C4.34 9 3 10.34 3 12Z","M15 19C15 20.66 16.34 22 18 22C19.66 22 21 20.66 21 19C21 17.34 19.66 16 18 16C16.34 16 15 17.34 15 19Z","M8.59 13.51L15.42 17.49","M15.41 6.51L8.59 10.49"],"tags":["network","connections"]},
"shield":{"d":["M20 13C20 18 16.5 20.5 12.34 21.95C12.12 22.02 11.89 22.02 11.67 21.94C7.5 20.5 4 18 4 13L4 6C4 5.45 4.45 5 5 5C7 5 9.5 3.8 11.24 2.28C11.68 1.91 12.32 1.91 12.76 2.28C14.51 3.81 17 5 19 5C19.55 5 20 5.45 20 6Z"],"tags":["shield","privacy","safeguard","security","cybersecurity","secure","safety","protection"]},
"shield-alert":{"d":["M20 13C20 18 16.5 20.5 12.34 21.95C12.12 22.02 11.89 22.02 11.67 21.94C7.5 20.5 4 18 4 13L4 6C4 5.45 4.45 5 5 5C7 5 9.5 3.8 11.24 2.28C11.68 1.91 12.32 1.91 12.76 2.28C14.51 3.81 17 5 19 5C19.55 5 20 5.45 20 6Z","M12 8L12 12","M12 16L12.01 16"],"tags":["shield","privacy","safeguard","security","cybersecurity","secure","safety","protection"]},
"shield-check":{"d":["M20 13C20 18 16.5 20.5 12.34 21.95C12.12 22.02 11.89 22.02 11.67 21.94C7.5 20.5 4 18 4 13L4 6C4 5.45 4.45 5 5 5C7 5 9.5 3.8 11.24 2.28C11.68 1.91 12.32 1.91 12.76 2.28C14.51 3.81 17 5 19 5C19.55 5 20 5.45 20 6Z","M9 12L11 14L15 10"],"tags":["shield","privacy","safeguard","security","cybersecurity","secure","safety","protection"]},
"ship":{"d":["M12 2L12 4","M12 9.19L12 13","M19 12L19 6C19 4.9 18.1 4 17 4L7 4C5.9 4 5 4.9 5 6L5 12","M19.38 19C20.46 17.18 21.02 15.11 21 13L12.81 9.36C12.3 9.13 11.7 9.13 11.19 9.36L3 13C2.95 15.84 3.95 18.61 5.81 20.76","M2 20C2.6 20.5 3.2 21 4.5 21C7 21 7 19 9.5 19C10.8 19 11.4 19.5 12 20C12.6 20.5 13.2 21 14.5 21C17 21 17 19 19.5 19C20.8 19 21.4 19.5 22 20"],"tags":["boat","knots","nautical mile","maritime","sailing","yacht","cruise","ocean liner"]},
"shopping-bag":{"d":["M16 10C16 12.21 14.21 14 12 14C9.79 14 8 12.21 8 10","M3.1 6.03L20.9 6.03","M3.4 5.47C3.14 5.81 3 6.23 3 6.67L3 20C3 21.1 3.9 22 5 22L19 22C20.1 22 21 21.1 21 20L21 6.67C21 6.23 20.86 5.81 20.6 5.47L18.6 2.8C18.22 2.3 17.63 2 17 2L7 2C6.37 2 5.78 2.3 5.4 2.8Z"],"tags":["ecommerce","cart","purchase","store"]},
"shopping-cart":{"d":["M2.05 2.05L3.15 2.02C3.64 2.01 4.07 2.35 4.16 2.84L6.85 17.18C6.94 17.66 7.35 18 7.83 18L18 18","M4.56 5L21 5C21.3 5 21.58 5.13 21.78 5.37C21.97 5.6 22.04 5.91 21.98 6.2L20.95 12.43C20.75 13.36 19.91 14.02 18.96 14L6.25 14","M16 20C16 21.1 16.9 22 18 22C19.1 22 20 21.1 20 20C20 18.9 19.1 18 18 18C16.9 18 16 18.9 16 20Z","M6 20C6 21.1 6.9 22 8 22C9.1 22 10 21.1 10 20C10 18.9 9.1 18 8 18C6.9 18 6 18.9 6 20Z"],"tags":["trolley","cart","basket","e-commerce","store","purchase","products","items"]},
"shovel":{"d":["M21.56 4.56C21.84 4.84 22 5.22 22 5.62C22 6.02 21.84 6.4 21.56 6.68L21.09 7.15C19.91 8.3 18.04 8.28 16.88 7.12C16.32 6.56 16 5.8 16 5C16 4.2 16.32 3.44 16.88 2.88L17.32 2.44C17.9 1.85 18.85 1.85 19.44 2.44Z","M3 22C2.45 22 2 21.55 2 21L2 17.41C2 17.15 2.11 16.89 2.29 16.71L5.65 13.35C6.12 12.88 6.88 12.88 7.35 13.35L10.65 16.65C11.12 17.12 11.12 17.88 10.65 18.35L7.29 21.71C7.11 21.89 6.85 22 6.59 22Z","M9 15L16.88 7.12"],"tags":["dig","spade","treasure"]},
"shuffle":{"d":["M18 14L22 18L18 22","M18 2L22 6L18 10","M2 18L3.97 18C5.29 18.01 6.52 17.37 7.27 16.3L12.73 7.7C13.48 6.63 14.71 5.99 16.03 6L22 6","M2 6L3.97 6C5.49 5.99 6.89 6.84 7.57 8.2","M22 18L15.96 18C14.63 17.99 13.39 17.31 12.66 16.2L12.3 15.75"],"tags":["music","random","reorder"]},
"sigma":{"d":["M18 7L18 5C18 4.45 17.55 4 17 4L6.5 4C6.31 4 6.14 4.11 6.05 4.28C5.97 4.45 5.99 4.65 6.1 4.8L10.6 10.8C11.13 11.51 11.13 12.49 10.6 13.2L6.1 19.2C5.99 19.35 5.97 19.55 6.05 19.72C6.14 19.89 6.31 20 6.5 20L17 20C17.55 20 18 19.55 18 19L18 17"],"tags":["alphabet","character","text","font","typography","sum","calculate","formula"]},
"signpost":{"d":["M12 13L12 21","M12 3L12 6","M2.35 10.35C2.13 10.13 2 9.82 2 9.5C2 9.18 2.13 8.87 2.35 8.65L4.41 6.59C4.79 6.21 5.3 6 5.83 6L18.17 6C18.7 6 19.21 6.21 19.59 6.59L21.65 8.65C21.87 8.87 22 9.18 22 9.5C22 9.82 21.87 10.13 21.65 10.35L19.59 12.41C19.21 12.79 18.7 13 18.17 13L5.83 13C5.3 13 4.79 12.79 4.41 12.41Z"],"tags":["navigation","direction","arrow","wayfinding","guide","location","pointer","route"]},
"sliders-horizontal":{"d":["M10 5L3 5","M12 19L3 19","M14 3L14 7","M16 17L16 21","M21 12L12 12","M21 19L16 19","M21 5L14 5","M8 10L8 14","M8 12L3 12"],"tags":["settings","filters","controls"]},
"smartphone":{"d":["M8 2L16 2C17.1 2 18 2.9 18 4L18 20C18 21.1 17.1 22 16 22L8 22C6.9 22 6 21.1 6 20L6 4C6 2.9 6.9 2 8 2Z","M12 18L12.01 18"],"tags":["phone","cellphone","device","mobile","screen","display","touchscreen","portable"]},
"snowflake":{"d":["M10 20L8.75 17.5L6 18","M10 4L8.75 6.5L6 6","M14 20L15.25 17.5L18 18","M14 4L15.25 6.5L18 6","M17 21L14 15L10 15","M17 3L14 9L15.5 12","M2 12L8.5 12L10 9","M20 10L18.5 12L20 14","M22 12L15.5 12L14 15","M4 10L5.5 12L4 14","M7 21L10 15L8.5 12","M7 3L10 9L14 9"],"tags":["cold","weather","freeze","snow","winter"]},
"sparkles":{"d":["M11.02 2.81C11.11 2.34 11.52 2 12 2C12.48 2 12.89 2.34 12.98 2.81L14.03 8.37C14.19 9.18 14.82 9.81 15.63 9.97L21.19 11.02C21.66 11.11 22 11.52 22 12C22 12.48 21.66 12.89 21.19 12.98L15.63 14.03C14.82 14.19 14.19 14.82 14.03 15.63L12.98 21.19C12.89 21.66 12.48 22 12 22C11.52 22 11.11 21.66 11.02 21.19L9.97 15.63C9.81 14.82 9.18 14.19 8.37 14.03L2.81 12.98C2.34 12.89 2 12.48 2 12C2 11.52 2.34 11.11 2.81 11.02L8.37 9.97C9.18 9.81 9.81 9.18 9.97 8.37Z","M20 2L20 6","M22 4L18 4","M2 20C2 21.1 2.9 22 4 22C5.1 22 6 21.1 6 20C6 18.9 5.1 18 4 18C2.9 18 2 18.9 2 20Z"],"tags":["sparkle","magic","ai","stars","glitter","shimmer","twinkle","shine"]},
"speech":{"d":["M8.8 20L8.8 15.9L10.7 16.1C11.84 16.04 12.77 15.14 12.86 14L12.86 8.3C12.88 5.3 10.46 2.86 7.46 2.84C4.46 2.83 2.01 5.25 2 8.25C2 11.05 2.66 11.3 3 12.8C3.23 13.7 3.24 14.65 3.03 15.56L2 20","M19.8 17.8C22.73 14.87 22.73 10.13 19.8 7.2","M17 15C17.66 14.34 18.03 13.44 18.03 12.51C18.02 11.57 17.64 10.68 16.98 10.02"],"tags":["disability","disabled","dda","human","accessibility","people","sound"]},
"spell-check":{"d":["M20 15L14.5 20.5L12 18","M4 16L10 4L15.12 14.23","M6 12L14 12"],"tags":["alphabet","character","text","font","typography","checkmark","done","completed"]},
"split":{"d":["M16 3L21 3L21 8","M8 3L3 3L3 8","M12 22L12 13.7C12.01 12.62 11.59 11.59 10.83 10.83L3 3","M15 9L21 3"],"tags":["break","disband","divide","separate","branch","disunite"]},
"sprout":{"d":["M14 9.54L14 7C14 4.79 15.79 3 18 3L19.5 3C19.78 3 20 3.22 20 3.5L20 5C20 7.21 18.21 9 16 9C13.79 9 12 10.79 12 13C12 15 13 16 13 18C13 19.08 12.65 20.13 12 21","M4 9C5.52 7.86 7.54 7.68 9.24 8.53C10.93 9.37 12 11.11 12 13C10.48 14.14 8.46 14.32 6.76 13.47C5.07 12.63 4 10.89 4 9","M5 21L19 21"],"tags":["eco","green","growth","leaf","nature","plant","seed","spring"]},
"square":{"d":["M5 3L19 3C20.1 3 21 3.9 21 5L21 19C21 20.1 20.1 21 19 21L5 21C3.9 21 3 20.1 3 19L3 5C3 3.9 3.9 3 5 3Z"],"tags":["stop","playback","music","audio","video","rectangle","aspect ratio","1:1"]},
"star":{"d":["M11.53 2.29C11.61 2.11 11.8 2 12 2C12.2 2 12.39 2.11 12.47 2.29L14.79 6.97C15.09 7.6 15.69 8.03 16.38 8.13L21.55 8.89C21.75 8.92 21.91 9.06 21.97 9.25C22.04 9.44 21.98 9.65 21.84 9.79L18.1 13.43C17.6 13.92 17.37 14.62 17.49 15.31L18.38 20.45C18.41 20.65 18.33 20.85 18.16 20.97C18 21.09 17.78 21.11 17.6 21.01L12.99 18.58C12.37 18.26 11.63 18.26 11.01 18.58L6.4 21.01C6.22 21.1 6 21.09 5.84 20.97C5.67 20.85 5.59 20.65 5.63 20.45L6.51 15.31C6.63 14.62 6.4 13.92 5.9 13.43L2.16 9.79C2.01 9.65 1.96 9.44 2.02 9.25C2.09 9.06 2.25 8.92 2.45 8.89L7.62 8.13C8.31 8.03 8.91 7.6 9.22 6.97Z"],"tags":["starred","featured","favorite","favourite","save","wishlist","bookmark","highlight"]},
"stethoscope":{"d":["M11 2L11 4","M5 2L5 4","M5 3L4 3C2.9 3 2 3.9 2 5L2 9C2 12.31 4.69 15 8 15C11.31 15 14 12.31 14 9L14 5C14 3.9 13.1 3 12 3L11 3","M8 15C8 18.31 10.69 21 14 21C17.31 21 20 18.31 20 15L20 12","M18 10C18 11.1 18.9 12 20 12C21.1 12 22 11.1 22 10C22 8.9 21.1 8 20 8C18.9 8 18 8.9 18 10Z"],"tags":["phonendoscope","medical","heart","lungs","sound","patient"]},
"sticky-note":{"d":["M21 9C21 8.36 20.75 7.75 20.29 7.29L16.71 3.71C16.25 3.25 15.64 3 15 3L5 3C3.9 3 3 3.9 3 5L3 19C3 20.1 3.9 21 5 21L19 21C20.1 21 21 20.1 21 19Z","M15 3L15 8C15 8.55 15.45 9 16 9L21 9"],"tags":["post-it","comment","annotation","reaction","memo","reminder","todo","task"]},
"sun":{"d":["M8 12C8 14.21 9.79 16 12 16C14.21 16 16 14.21 16 12C16 9.79 14.21 8 12 8C9.79 8 8 9.79 8 12Z","M12 2L12 4","M12 20L12 22","M4.93 4.93L6.34 6.34","M17.66 17.66L19.07 19.07","M2 12L4 12","M20 12L22 12","M6.34 17.66L4.93 19.07","M19.07 4.93L17.66 6.34"],"tags":["brightness","weather","light","summer"]},
"syringe":{"d":["M18 2L22 6","M17 7L20 4","M19 9L8.7 19.3C7.7 20.3 6.2 20.3 5.3 19.3L4.7 18.7C3.7 17.7 3.7 16.2 4.7 15.3L15 5","M9 11L13 15","M5 19L2 22","M14 4L20 10"],"tags":["medicine","medical","needle","pump","plunger","nozzle","blood"]},
"table":{"d":["M12 3L12 21","M5 3L19 3C20.1 3 21 3.9 21 5L21 19C21 20.1 20.1 21 19 21L5 21C3.9 21 3 20.1 3 19L3 5C3 3.9 3.9 3 5 3Z","M3 9L21 9","M3 15L21 15"],"tags":["spreadsheet","grid","csv","xls","xlsx","excel"]},
"tablet":{"d":["M6 2L18 2C19.1 2 20 2.9 20 4L20 20C20 21.1 19.1 22 18 22L6 22C4.9 22 4 21.1 4 20L4 4C4 2.9 4.9 2 6 2Z","M12 18L12.01 18"],"tags":["device","mobile","screen","display","touchscreen","portable","responsive"]},
"tag":{"d":["M12.59 2.59C12.21 2.21 11.7 2 11.17 2L4 2C2.9 2 2 2.9 2 4L2 11.17C2 11.7 2.21 12.21 2.59 12.59L11.29 21.29C12.24 22.23 13.76 22.23 14.71 21.29L21.29 14.71C22.23 13.76 22.23 12.24 21.29 11.29Z","M7 7.5C7 7.78 7.22 8 7.5 8C7.78 8 8 7.78 8 7.5C8 7.22 7.78 7 7.5 7C7.22 7 7 7.22 7 7.5Z"],"tags":["label","badge","ticket","mark","sell","selling","promotion","promo"]},
"tags":{"d":["M13.17 2C13.7 2 14.21 2.21 14.59 2.59L21.3 9.3C21.75 9.75 22.01 10.36 22.01 11C22.01 11.64 21.75 12.25 21.3 12.7L16.7 17.3C16.25 17.75 15.64 18.01 15 18.01C14.36 18.01 13.75 17.75 13.3 17.3L6.59 10.59C6.21 10.21 6 9.7 6 9.17L6 3C6 2.45 6.45 2 7 2Z","M2 7L2 13.17C2 13.7 2.21 14.21 2.59 14.59L9.3 21.3C10.16 22.16 11.53 22.25 12.49 21.49","M10 6.5C10 6.78 10.22 7 10.5 7C10.78 7 11 6.78 11 6.5C11 6.22 10.78 6 10.5 6C10.22 6 10 6.22 10 6.5Z"],"tags":["labels","badges","tickets","marks","copy","multiple"]},
"target":{"d":["M2 12C2 17.52 6.48 22 12 22C17.52 22 22 17.52 22 12C22 6.48 17.52 2 12 2C6.48 2 2 6.48 2 12Z","M6 12C6 15.31 8.69 18 12 18C15.31 18 18 15.31 18 12C18 8.69 15.31 6 12 6C8.69 6 6 8.69 6 12Z","M10 12C10 13.1 10.9 14 12 14C13.1 14 14 13.1 14 12C14 10.9 13.1 10 12 10C10.9 10 10 10.9 10 12Z"],"tags":["logo","bullseye","deadline","projects","overview","work","productivity","result"]},
"telescope":{"d":["M10.06 12.49L3.88 13.81C3.39 13.92 2.89 13.61 2.78 13.11L2.24 10.96C2.11 10.42 2.41 9.87 2.93 9.69L16.43 5.25","M13.56 11.75L17.89 10.82","M16 21L12.89 14.79","M16.48 5.94C16.22 4.87 16.87 3.78 17.94 3.52L19.03 3.24C19.57 3.11 20.11 3.43 20.24 3.97L21.76 10.03C21.89 10.57 21.57 11.11 21.03 11.24L19.94 11.51C18.87 11.78 17.78 11.13 17.51 10.06Z","M6.16 8.63L7.27 13.09","M8 21L11.11 14.79","M10 13C10 14.1 10.9 15 12 15C13.1 15 14 14.1 14 13C14 11.9 13.1 11 12 11C10.9 11 10 11.9 10 13Z"],"tags":["astronomy","space","discovery","exploration","explore","vision","perspective","focus"]},
"terminal":{"d":["M12 19L20 19","M4 17L10 11L4 5"],"tags":["coding","programming","development","developer","dev","code","command line","prompt"]},
"test-tube":{"d":["M14.5 2L14.5 19.5C14.5 20.9 13.4 22 12 22C10.6 22 9.5 20.9 9.5 19.5L9.5 2","M8.5 2L15.5 2","M14.5 16L9.5 16"],"tags":["tube","vial","phial","flask","ampoule","ampule","lab","chemistry"]},
"text-cursor":{"d":["M17 22L16 22C13.79 22 12 20.21 12 18L12 6C12 3.79 13.79 2 16 2L17 2","M7 22L8 22C10.21 22 12 20.21 12 18","M7 2L8 2C10.21 2 12 3.79 12 6"],"tags":["select","caret","type","typing","write","writing","edit","insert"]},
"text-search":{"d":["M21 5L3 5","M10 12L3 12","M10 19L3 19","M14 15C14 16.66 15.34 18 17 18C18.66 18 20 16.66 20 15C20 13.34 18.66 12 17 12C15.34 12 14 13.34 14 15Z","M21 19L19.1 17.1"],"tags":["search","magnifier","scan","scanning","browsing","finding","find","lookup"]},
"thermometer":{"d":["M14 4L14 14.54C15.57 15.45 16.33 17.29 15.86 19.04C15.4 20.79 13.81 22 12 22C10.19 22 8.6 20.79 8.14 19.04C7.67 17.29 8.43 15.45 10 14.54L10 4C10 2.9 10.9 2 12 2C13.1 2 14 2.9 14 4"],"tags":["temperature","celsius","fahrenheit","weather"]},
"thumbs-down":{"d":["M9 18.12L10 14L4.17 14C3.54 14 2.95 13.7 2.57 13.2C2.19 12.7 2.07 12.04 2.25 11.44L4.58 3.44C4.83 2.59 5.61 2 6.5 2L20 2C21.1 2 22 2.9 22 4L22 12C22 13.1 21.1 14 20 14L17.24 14C16.48 14 15.79 14.43 15.45 15.11L12 22C11.04 21.99 10.15 21.54 9.56 20.78C8.98 20.03 8.77 19.05 9 18.12","M17 14L17 2"],"tags":["dislike","bad","emotion"]},
"thumbs-up":{"d":["M15 5.88L14 10L19.83 10C20.46 10 21.05 10.3 21.43 10.8C21.81 11.3 21.93 11.96 21.75 12.56L19.42 20.56C19.17 21.41 18.39 22 17.5 22L4 22C2.9 22 2 21.1 2 20L2 12C2 10.9 2.9 10 4 10L6.76 10C7.52 10 8.21 9.57 8.55 8.89L12 2C12.96 2.01 13.85 2.46 14.44 3.22C15.02 3.97 15.23 4.95 15 5.88","M7 10L7 22"],"tags":["like","good","emotion","recommend","recommendation"]},
"timer":{"d":["M10 2L14 2","M12 14L15 11","M4 14C4 18.42 7.58 22 12 22C16.42 22 20 18.42 20 14C20 9.58 16.42 6 12 6C7.58 6 4 9.58 4 14Z"],"tags":["clock","time","hour","minute","second","timestamp","timer","duration"]},
"token":{"d":["M4 7L20 7C21.1 7 22 7.9 22 9L22 15C22 16.1 21.1 17 20 17L4 17C2.9 17 2 16.1 2 15L2 9C2 7.9 2.9 7 4 7Z","M7 12L17 12"],"tags":["word","chip","unit","own"]},
"tower-control":{"d":["M18.2 12.27L20 6L4 6L5.8 12.27C5.92 12.7 6.31 12.99 6.75 13L17.25 13C17.7 13 18.09 12.7 18.21 12.27Z","M8 13L8 22","M16 22L16 13","M9 6L10 13","M15 6L14 13","M12 6L12 2","M13 2L11 2"],"tags":["airport","travel","tower","transportation","lighthouse"]},
"traffic-cone":{"d":["M16.05 10.97C15.11 11.62 13.6 12 12 12C10.4 12 8.89 11.62 7.95 10.97","M16.92 14.05L21.4 16.09C21.77 16.25 22 16.61 22 17C22 17.4 21.77 17.76 21.4 17.92L12.83 21.82C12.3 22.06 11.7 22.06 11.17 21.82L2.6 17.91C2.23 17.75 2 17.39 2 16.99C2 16.6 2.23 16.24 2.6 16.08L7.08 14.04","M16.95 14.14C17.22 15.11 16.35 16.07 14.7 16.6C13.05 17.12 10.94 17.12 9.3 16.6C7.65 16.07 6.77 15.11 7.05 14.14L10.06 3.5C10.29 2.62 11.09 2 12 2C12.91 2 13.71 2.62 13.94 3.5Z","M9.19 6.57C10.89 7.14 13.11 7.14 14.8 6.57"],"tags":["roadworks","tarmac","safety","block"]},
"train-front":{"d":["M8 3.1L8 7C8 9.21 9.79 11 12 11C14.21 11 16 9.21 16 7L16 3.1","M9 15L8 14","M15 15L16 14","M9 19C6.2 19 4 16.8 4 14L4 10C4 5.58 7.58 2 12 2C16.42 2 20 5.58 20 10L20 14C20 16.8 17.8 19 15 19Z","M8 19L6 22","M16 19L18 22"],"tags":["railway","metro","subway","underground","high-speed","bullet","fast","track"]},
"trash-2":{"d":["M10 11L10 17","M14 11L14 17","M19 6L19 20C19 21.1 18.1 22 17 22L7 22C5.9 22 5 21.1 5 20L5 6","M3 6L21 6","M8 6L8 4C8 2.9 8.9 2 10 2L14 2C15.1 2 16 2.9 16 4L16 6"],"tags":["minus","remove","delete","cancel","erase","subtract","reduce","clear"]},
"trees":{"d":["M10 10L10 10.2C11.35 10.72 12.14 12.13 11.87 13.56C11.6 14.98 10.35 16.01 8.9 16L5 16C3.57 15.96 2.36 14.92 2.12 13.51C1.87 12.1 2.66 10.71 4 10.2L4 10C4 8.34 5.34 7 7 7C8.66 7 10 8.34 10 10","M7 16L7 22","M13 19L13 22","M12 19L20.3 19C20.7 18.99 21.06 18.75 21.21 18.38C21.36 18.01 21.28 17.59 21 17.3L18 14L18.3 14C18.7 13.99 19.06 13.75 19.21 13.38C19.36 13.01 19.28 12.59 19 12.3L16 9L16.2 9C16.62 9.04 17.02 8.81 17.19 8.43C17.37 8.05 17.3 7.6 17 7.3L13 3L11.6 4.5"],"tags":["tree","forest","park","nature"]},
"trending-down":{"d":["M16 17L22 17L22 11","M22 17L13.5 8.5L8.5 13.5L2 7"],"tags":["diagram","graph","visualization","data","analytics","analysis","statistics","presentation"]},
"trending-up":{"d":["M16 7L22 7L22 13","M22 7L13.5 15.5L8.5 10.5L2 17"],"tags":["diagram","graph","visualization","data","analytics","analysis","statistics","presentation"]},
"triangle":{"d":["M13.73 4C13.37 3.38 12.71 3 12 3C11.29 3 10.63 3.38 10.27 4L2.27 18C1.91 18.62 1.91 19.38 2.27 20C2.63 20.62 3.29 21 4 21L20 21C20.71 21 21.37 20.62 21.73 20C22.09 19.38 22.09 18.62 21.73 18Z"],"tags":["equilateral","delta","shape","pyramid","hierarchy"]},
"triangle-alert":{"d":["M21.73 18L13.73 4C13.37 3.37 12.71 2.99 11.99 2.99C11.27 2.99 10.61 3.37 10.25 4L2.25 18C1.89 18.62 1.89 19.39 2.25 20.01C2.62 20.63 3.28 21.01 4 21L20 21C20.71 21 21.37 20.62 21.73 20C22.09 19.38 22.09 18.62 21.73 18","M12 9L12 13","M12 17L12.01 17"],"tags":["alert","warning","danger","caution","notice","error","risk","concern"]},
"trophy":{"d":["M10 14.66L10 17C10 17.55 9.55 18 9 18C7.9 18 7 18.9 7 20L7 22","M14 14.66L14 17C14 17.55 14.45 18 15 18C16.1 18 17 18.9 17 20L17 22","M17.92 10L19.5 10C20.88 10 22 8.88 22 7.5L22 5C22 4.45 21.55 4 21 4L18 4","M4 22L20 22","M6 9C6 12.31 8.69 15 12 15C15.31 15 18 12.31 18 9L18 3C18 2.45 17.55 2 17 2L7 2C6.45 2 6 2.45 6 3Z","M6.08 10L4.5 10C3.12 10 2 8.88 2 7.5L2 5C2 4.45 2.45 4 3 4L6 4"],"tags":["prize","sports","winner","achievement","award","champion","celebration","victory"]},
"truck":{"d":["M14 18L14 6C14 4.9 13.1 4 12 4L4 4C2.9 4 2 4.9 2 6L2 17C2 17.55 2.45 18 3 18L5 18","M15 18L9 18","M19 18L21 18C21.55 18 22 17.55 22 17L22 13.35C22 13.12 21.92 12.9 21.78 12.73L18.3 8.38C18.11 8.14 17.82 8 17.52 8L14 8","M15 18C15 19.1 15.9 20 17 20C18.1 20 19 19.1 19 18C19 16.9 18.1 16 17 16C15.9 16 15 16.9 15 18Z","M5 18C5 19.1 5.9 20 7 20C8.1 20 9 19.1 9 18C9 16.9 8.1 16 7 16C5.9 16 5 16.9 5 18Z"],"tags":["delivery","van","shipping","haulage","lorry"]},
"truss":{"d":["M2 18L22 18","M6 8L18 8","M2 18L6 8L10 18L14 8","M10 18L14 8L18 8L22 18","M18 8L14 18"],"tags":["bridge","steel","structure","own"]},
"type":{"d":["M12 4L12 20","M4 7L4 5C4 4.45 4.45 4 5 4L19 4C19.55 4 20 4.45 20 5L20 7","M9 20L15 20"],"tags":["alphabet","character","text","font","typography"]},
"umbrella":{"d":["M12 13L12 20C12 21.1 12.9 22 14 22C15.1 22 16 21.1 16 20","M12 2L12 4","M20.99 13C21.31 13 21.61 12.86 21.8 12.61C21.99 12.36 22.05 12.03 21.96 11.73C20.8 7.18 16.7 4 12 4C7.3 4 3.21 7.18 2.04 11.73C1.95 12.03 2.01 12.35 2.2 12.6C2.39 12.85 2.69 13 3 13Z"],"tags":["rain","weather","insurance","coverage"]},
"unlink":{"d":["M11.33 5.67L12.5 4.5C13.94 3.16 16.03 2.78 17.84 3.54C19.66 4.29 20.86 6.04 20.91 8.01C20.92 9.31 20.41 10.57 19.5 11.5L18.33 12.67","M13 18L11.5 19.5C10.06 20.84 7.97 21.22 6.16 20.46C4.34 19.71 3.14 17.96 3.09 15.99C3.08 14.69 3.59 13.43 4.5 12.5L6 11","M14.83 9.17L15 9","M2 2L22 22","M9 15L12 12"],"tags":["chain","url","www","http","https","website","hyperlink","web address"]},
"upload":{"d":["M12 3L12 15","M17 8L12 3L7 8","M21 15L21 19C21 20.1 20.1 21 19 21L5 21C3.9 21 3 20.1 3 19L3 15"],"tags":["file"]},
"user":{"d":["M19 21L19 19C19 16.79 17.21 15 15 15L9 15C6.79 15 5 16.79 5 19L5 21","M8 7C8 9.21 9.79 11 12 11C14.21 11 16 9.21 16 7C16 4.79 14.21 3 12 3C9.79 3 8 4.79 8 7Z"],"tags":["user","people","identity","individual","personal","person","account","contact"]},
"user-check":{"d":["M16 11L18 13L22 9","M16 21L16 19C16 16.79 14.21 15 12 15L6 15C3.79 15 2 16.79 2 19L2 21","M5 7C5 9.21 6.79 11 9 11C11.21 11 13 9.21 13 7C13 4.79 11.21 3 9 3C6.79 3 5 4.79 5 7Z"],"tags":["user","people","identity","individual","personal","person","account","contact"]},
"users":{"d":["M14 22L14 21C14 19.34 12.66 18 11 18L5 18C3.34 18 2 19.34 2 21L2 22","M22 16L22 15C22 13.34 20.66 12 19 12L15 12","M13 5C13 6.66 14.34 8 16 8C17.66 8 19 6.66 19 5C19 3.34 17.66 2 16 2C14.34 2 13 3.34 13 5Z","M5 11C5 12.66 6.34 14 8 14C9.66 14 11 12.66 11 11C11 9.34 9.66 8 8 8C6.34 8 5 9.34 5 11Z"],"tags":["user","people","identity","individual","personal","person","account","contact"]},
"utensils":{"d":["M3 2L3 9C3 10.1 3.9 11 5 11L9 11C10.1 11 11 10.1 11 9L11 2","M7 2L7 22","M21 15L21 2C18.24 2 16 4.24 16 7L16 13C16 14.1 16.9 15 18 15ZM21 15L21 22"],"tags":["fork","knife","cutlery","flatware","tableware","silverware","food","restaurant"]},
"vector":{"d":["M8 3L5 3L5 21L8 21","M16 3L19 3L19 21L16 21","M12 7.5C11.72 7.5 11.5 7.73 11.51 8C11.51 8.28 11.73 8.5 12 8.5C12.28 8.5 12.5 8.28 12.5 8C12.51 7.73 12.29 7.5 12.01 7.5","M12 11.5C11.72 11.5 11.5 11.73 11.51 12C11.51 12.28 11.73 12.5 12 12.5C12.28 12.5 12.5 12.28 12.5 12C12.51 11.73 12.29 11.5 12.01 11.5","M12 15.5C11.72 15.5 11.5 15.73 11.51 16C11.51 16.28 11.73 16.5 12 16.5C12.28 16.5 12.5 16.28 12.5 16C12.51 15.73 12.29 15.5 12.01 15.5"],"tags":["list of numbers","embedding","matrix","own"]},
"video":{"d":["M16 13L21.22 16.48C21.38 16.58 21.57 16.59 21.74 16.51C21.9 16.42 22 16.25 22 16.07L22 7.87C22 7.69 21.9 7.53 21.75 7.44C21.59 7.35 21.4 7.35 21.25 7.44L16 10.5","M4 6L14 6C15.1 6 16 6.9 16 8L16 16C16 17.1 15.1 18 14 18L4 18C2.9 18 2 17.1 2 16L2 8C2 6.9 2.9 6 4 6Z"],"tags":["camera","movie","film","recording","motion picture","camcorder","reel"]},
"volume-2":{"d":["M11 4.7C11 4.42 10.83 4.16 10.56 4.05C10.3 3.94 10 4 9.8 4.2L6.41 7.59C6.15 7.85 5.79 8 5.42 8L3 8C2.45 8 2 8.45 2 9L2 15C2 15.55 2.45 16 3 16L5.42 16C5.79 16 6.15 16.15 6.41 16.41L9.8 19.8C10 20 10.3 20.06 10.56 19.95C10.83 19.84 11 19.58 11 19.3Z","M16 9C17.33 10.78 17.33 13.22 16 15","M19.36 18.36C21.05 16.68 22 14.39 22 12C22 9.61 21.05 7.32 19.36 5.64"],"tags":["music","sound","mute","speaker"]},
"wallet":{"d":["M19 7L19 4C19 3.45 18.55 3 18 3L5 3C3.9 3 3 3.9 3 5C3 6.1 3.9 7 5 7L20 7C20.55 7 21 7.45 21 8L21 12L18 12C16.9 12 16 12.9 16 14C16 15.1 16.9 16 18 16L21 16C21.55 16 22 15.55 22 15L22 13C22 12.45 21.55 12 21 12","M3 5L3 19C3 20.1 3.9 21 5 21L20 21C20.55 21 21 20.55 21 20L21 16"],"tags":["money","finance","pocket","budget"]},
"wand-sparkles":{"d":["M21.64 3.64L20.36 2.36C20.13 2.13 19.82 2 19.5 2C19.18 2 18.87 2.13 18.64 2.36L2.36 18.64C2.13 18.87 2 19.18 2 19.5C2 19.82 2.13 20.13 2.36 20.36L3.64 21.64C3.87 21.87 4.18 22 4.5 22C4.82 22 5.13 21.87 5.36 21.64L21.64 5.36C21.87 5.13 22 4.82 22 4.5C22 4.18 21.87 3.87 21.64 3.64","M14 7L17 10","M5 6L5 10","M19 14L19 18","M10 2L10 4","M7 8L3 8","M21 16L17 16","M11 3L9 3"],"tags":["sparkle","magic","ai","stars","glitter","shimmer","twinkle","shine"]},
"warehouse":{"d":["M18 21L18 10C18 9.45 17.55 9 17 9L7 9C6.45 9 6 9.45 6 10L6 21","M22 19C22 20.1 21.1 21 20 21L4 21C2.9 21 2 20.1 2 19L2 8C2 7.23 2.44 6.53 3.13 6.2L11.08 2.22C11.66 1.93 12.34 1.93 12.92 2.22L20.87 6.2C21.56 6.53 22 7.23 22 8Z","M6 13L18 13","M6 17L18 17"],"tags":["storage","storehouse","depot","depository","repository","stockroom","logistics","building"]},
"waves":{"d":["M2 12C3.67 13.33 5.33 13.33 7 12C8.67 10.67 10.33 10.67 12 12C13.67 13.33 15.33 13.33 17 12C18.67 10.67 20.33 10.67 22 12","M2 19C3.67 20.33 5.33 20.33 7 19C8.67 17.67 10.33 17.67 12 19C13.67 20.33 15.33 20.33 17 19C18.67 17.67 20.33 17.67 22 19","M2 5C3.67 6.33 5.33 6.33 7 5C8.67 3.67 10.33 3.67 12 5C13.67 6.33 15.33 6.33 17 5C18.67 3.67 20.33 3.67 22 5"],"tags":["water","sea","sound","hertz","wavelength","vibrate","ocean","swimming"]},
"weight":{"d":["M9 5C9 6.66 10.34 8 12 8C13.66 8 15 6.66 15 5C15 3.34 13.66 2 12 2C10.34 2 9 3.34 9 5Z","M6.5 8C5.61 8.01 4.83 8.6 4.59 9.46L2.1 18.5C1.95 19.09 2.07 19.72 2.44 20.21C2.81 20.7 3.39 20.99 4 21L20 21C20.63 21 21.22 20.71 21.59 20.21C21.97 19.71 22.09 19.06 21.93 18.46L19.4 9.5C19.17 8.62 18.39 8.01 17.48 8Z"],"tags":["mass","heavy","lead","metal","measure","geometry","scales","balance"]},
"whole-word":{"d":["M4 12C4 13.66 5.34 15 7 15C8.66 15 10 13.66 10 12C10 10.34 8.66 9 7 9C5.34 9 4 10.34 4 12Z","M10 9L10 15","M14 12C14 13.66 15.34 15 17 15C18.66 15 20 13.66 20 12C20 10.34 18.66 9 17 9C15.34 9 14 10.34 14 12Z","M14 7L14 15","M22 17L22 18C22 18.5 21.5 19 21 19L3 19C2.5 19 2 18.5 2 18L2 17"],"tags":["alphabet","character","text","font","typography","selection","letters","characters"]},
"wifi":{"d":["M12 20L12.01 20","M2 8.82C7.69 3.73 16.31 3.73 22 8.82","M5 12.86C8.89 9.05 15.11 9.05 19 12.86","M8.5 16.43C10.44 14.52 13.56 14.52 15.5 16.43"],"tags":["connection","signal","wireless","network"]},
"wind":{"d":["M12.8 19.6C13.5 20.12 14.45 20.13 15.16 19.63C15.87 19.13 16.17 18.22 15.91 17.39C15.64 16.56 14.87 16 14 16L2 16","M17.5 8C18.21 7.06 19.47 6.74 20.54 7.23C21.61 7.72 22.19 8.88 21.94 10.03C21.69 11.18 20.68 12 19.5 12L2 12","M9.8 4.4C10.5 3.88 11.45 3.87 12.16 4.37C12.87 4.87 13.17 5.78 12.91 6.61C12.64 7.44 11.87 8 11 8L2 8"],"tags":["weather","air","blow"]},
"word-bag":{"d":["M8.5 7C5 10 3.5 13 3.5 16.2C3.5 19.6 6 21 12 21C18 21 20.5 19.6 20.5 16.2C20.5 13 19 10 15.5 7","M8 7L16 7","M8.5 7L7 3L10 4.2L12 3L14 4.2L17 3L15.5 7","M8.5 13L12 13","M14.5 13L16 13","M8 16.5L10 16.5","M12.5 16.5L16 16.5"],"tags":["bag of words","sack","tokens","own"]},
"workflow":{"d":["M5 3L9 3C10.1 3 11 3.9 11 5L11 9C11 10.1 10.1 11 9 11L5 11C3.9 11 3 10.1 3 9L3 5C3 3.9 3.9 3 5 3Z","M7 11L7 15C7 16.1 7.9 17 9 17L13 17","M15 13L19 13C20.1 13 21 13.9 21 15L21 19C21 20.1 20.1 21 19 21L15 21C13.9 21 13 20.1 13 19L13 15C13 13.9 13.9 13 15 13Z"],"tags":["network","nodes","edges","links","connections","relationships","structure","topology"]},
"wrench":{"d":["M14.7 6.3C14.32 6.69 14.32 7.31 14.7 7.7L16.3 9.3C16.69 9.68 17.31 9.68 17.7 9.3L20.81 6.19C21.13 5.87 21.67 5.97 21.79 6.41C22.41 8.66 21.67 11.05 19.9 12.57C18.13 14.08 15.65 14.43 13.53 13.47L5.62 21.38C4.79 22.21 3.45 22.21 2.62 21.38C1.79 20.55 1.79 19.21 2.62 18.38L10.53 10.47C9.57 8.35 9.92 5.87 11.44 4.1C12.95 2.33 15.34 1.59 17.59 2.21C18.03 2.33 18.13 2.87 17.81 3.19Z"],"tags":["account","settings","spanner","diy","toolbox","build","construction"]},
"x":{"d":["M18 6L6 18","M6 6L18 18"],"tags":["alphabet","character","text","font","typography","x","remove","delete"]},
"zap":{"d":["M15.91 4C16.15 3.34 15.89 2.61 15.3 2.23C14.71 1.86 13.94 1.94 13.44 2.44L4.44 11.44C4.01 11.87 3.88 12.51 4.11 13.07C4.35 13.63 4.89 14 5.5 14L9.5 14C9.66 14 9.82 14.08 9.91 14.21C10 14.34 10.03 14.51 9.97 14.67L8.09 20C7.85 20.66 8.11 21.39 8.7 21.77C9.29 22.14 10.07 22.06 10.56 21.56L19.56 12.56C19.99 12.13 20.12 11.49 19.89 10.93C19.65 10.37 19.11 10 18.5 10L14.5 10C14.34 10 14.19 9.92 14.09 9.79C14 9.66 13.98 9.49 14.03 9.33Z"],"tags":["flash","camera","lightning","electricity","energy","power","quick","thunder"]}
}
'''

# ================================================================================================
FILES['assets/questions.yaml'] = r'''# Interview bank for enhance-drawio. start_enhance.py filters it (skips what the context already
# answers, adds origin-specific questions) and writes questions.md. Ask in rounds of <= 3-4
# questions, offering the options as buttons when the client supports it; record answers in brief.yaml.
# brief_key: where the answer goes in brief.yaml.  applies: always | image | text | math | photos | inferred
rounds:
  - name: Purpose and placement
    questions:
      - id: purpose
        ask: What is this figure's job in the paper?
        options: [Method / system overview, Conceptual framework, Comparison of approaches, Explaining an equation, Results / evidence, Graphical abstract]
        brief_key: intent.purpose
        applies: always
      - id: domain
        ask: What academic or scientific field is this figure for?
        options: [Computer Science / AI / ML, Physics / Engineering, Biology / Medicine, Chemistry / Materials, Economics / Finance, Social Science / Causal Inference, Mathematics / Statistics, Other]
        brief_key: intent.domain
        applies: always
      - id: venue
        ask: Where will it be published?
        options: [IEEE journal / conference, Elsevier journal, Springer (LNCS), Thesis / dissertation, Other (tell me)]
        brief_key: target.venue
        applies: always
        note: sets width presets and minimum font size from assets/venues.yaml (confirm with author guidelines)
      - id: width
        ask: How wide will it be printed?
        options: [Single column, 1.5 column, Full text width (double column), Custom width]
        brief_key: target.column
        applies: always
      - id: takeaway
        ask: In one sentence, what should a reader take away from this figure?
        free_text: true
        brief_key: intent.takeaway
        applies: always

  - name: Audience and content
    questions:
      - id: audience
        ask: Who is the main audience?
        options: [Specialists in this field, Broad engineering audience, Interdisciplinary / general readers]
        brief_key: intent.audience
        applies: always
      - id: emphasis
        ask: Which part should stand out most?
        options_from: candidate_emphasis      # filled from the figure's labels
        brief_key: intent.emphasis
        applies: always
      - id: density
        ask: How much text should stay inside the figure?
        options: [Keep current labels, Shorten labels and move explanations to the caption, Minimal labels (caption carries the detail)]
        brief_key: content.text_density
        applies: always
      - id: terminology
        ask: Any terms, abbreviations or symbols that must match the paper (or elements to remove/rename)?
        free_text: true
        brief_key: content.terminology
        applies: always

  - name: Visual style
    questions:
      - id: presentation_style
        ask: How would you prefer to present the core concepts or equations?
        options: [(Recommended) Active graphical demonstration (populated matrix computation, 2D continuous coordinate spaces, Bayesian plate diagrams, causal DAGs), High-level structural overview (swimlane workflow, summary cards, pipeline architecture)]
        brief_key: style.presentation_style
        applies: always
      - id: print_mode
        ask: How will it be printed or viewed?
        options: [Color only (online), Must also work in grayscale, Grayscale only]
        brief_key: target.print_mode
        applies: always
      - id: colorblind
        ask: Should colors stay distinguishable for color-blind readers?
        options: [Yes (recommended), Not needed]
        brief_key: target.colorblind
        applies: always
      - id: font
        ask: Which font should labels use to match the paper?
        options: [Times New Roman (Times-based journals), Helvetica / Arial (sans), Latin Modern / Computer Modern (LaTeX look), Keep current]
        brief_key: style.font
        applies: always
      - id: palette
        ask: Which colors?
        options: [Keep current theme, My palette (I'll give hex codes), Color-blind-safe preset (Okabe-Ito), Grayscale preset]
        brief_key: style.palette
        applies: always

  - name: Math, labels and caption
    questions:
      - id: notation
        ask: How should math be typeset? (e.g. bold vectors, upright operators, the paper's macros)
        options: [Keep as is, Match my paper's notation (I'll describe it), Plain-text symbols only]
        brief_key: math.notation
        applies: math
      - id: eq_numbers
        ask: Should the figure reference equation numbers from the paper (e.g. "Eq. (3)")?
        options: ["No", "Yes (give numbers)"]
        brief_key: math.equation_refs
        applies: math
      - id: panels
        ask: Panel labels?
        options: [None, "(a), (b), ...", "a, b, ... (bold)"]
        brief_key: style.panel_labels
        applies: multi_panel
      - id: caption
        ask: Caption?
        options: [Use the draft caption, I'll provide one, Write a new one from the paper text]
        brief_key: content.caption_mode
        applies: always

  - name: Origin-specific
    questions:
      - id: fidelity
        ask: How close should it stay to the original image?
        options: [Keep the exact layout, Keep the structure but polish freely, Free redesign of the same content]
        brief_key: content.fidelity
        applies: image
      - id: photos
        ask: The figure embeds photos / raster crops. What should happen to them?
        options: [Keep, Replace with higher-resolution versions I'll supply, Remove]
        brief_key: content.photos
        applies: photos
      - id: inferred
        ask: The prototype shows content the text does not state (listed below). Keep it?
        options: [Keep all, Drop all, Decide item by item]
        brief_key: content.inferred
        applies: inferred
      - id: merge
        ask: Borrow anything from the other prototypes?
        free_text: true
        brief_key: content.merge_from_prototypes
        applies: text

  - name: Confirm
    questions:
      - id: plan_ok
        ask: Here is the enhancement plan (summarized from your answers). Go ahead?
        options: [Yes, Change something first]
        brief_key: plan.approved
        applies: always
'''

# ================================================================================================
FILES['assets/theme.yaml'] = r'''# Default theme (text-to-drawio + enhance). Build scripts use ROLES (fill="primary", size="body"), never raw values.
# YAML, TOML or JSON all work. Every prototype of every passage shares this file -> consistent figures.
colors:
  primary: "#19355d"      # key shapes, headers, main arrows, emphasis text
  secondary: "#4276b0"    # second category, highlights, tints (with opacity roles)
  neutral: "#a4a4a4"      # context, moderators, frames, muted annotations
  text: "#000000"         # body text, outlines of neutral items
  background: "#ffffff"   # canvas and box fills
  # add semantic roles only when the text needs another category (e.g. highlight: "#5b8c4a")

fonts:
  sans:  { family: "Helvetica" }          # labels; set google: true for e.g. "Roboto" / "Inter"
  serif: { family: "Times New Roman" }    # optional: captions in LaTeX-like papers
default_font: sans

sizes:                 # px at 100 % scale (a 1000-px-wide figure in a 6.5-in column => 1 px ~ 0.47 pt)
  title: 20            # rarely used: academic figures carry their title in the caption
  heading: 15          # card / panel headers
  subheading: 13.5     # column pills, lane titles, layer tabs
  body: 13             # box labels
  label: 11.5          # secondary labels, callouts
  small: 10.5          # annotations, legends, axis ticks (do not go smaller)
  equation: 30         # main displayed equation
  eq_term: 20          # equations inside diagrams
  eq_small: 16         # equations in tables / strips

line_height: 1.2
strokes: { hairline: 0.75, thin: 1, normal: 1.5, thick: 2, heavy: 3 }
opacity: { wash: 8, tint: 18, soft: 35, strong: 60 }
shape:   { corner_radius: 8, shadow: false }
spacing: { padding: 10, gap: 30 }
'''

# ================================================================================================
FILES['assets/theme_image.yaml'] = r'''# Theme for image-to-drawio builds (sizes in SOURCE-IMAGE px). Every color / font / size should come from here.
# Build scripts refer to ROLES (e.g. fill="primary", size="heading", font="serif"), never raw values.
colors:
  primary: "#19355d"      # headers, key shapes, main arrows
  secondary: "#4276b0"    # accents, highlights, secondary series
  neutral: "#a4a4a4"      # borders, muted fills, de-emphasized marks
  text: "#000000"         # body text, outlines, axes
  background: "#ffffff"   # canvas and default fills
  # Add figure-specific roles as needed (keep names semantic, not "green"):
  # highlight: "#5b8c4a"
  # cluster_d: "#c2a27a"

fonts:
  # family must be installed where the .drawio is viewed; web-safe families are safest.
  # Set google: true to load a Google Font in draw.io (e.g. family: "Roboto").
  sans:  { family: "Helvetica" }
  serif: { family: "Times New Roman" }
  mono:  { family: "Courier New" }
default_font: sans

sizes:            # font sizes in SOURCE-IMAGE pixels (scaled with the diagram)
  title: 28
  heading: 20
  subheading: 16
  body: 14
  label: 12
  small: 10
  caption: 18

line_height: 1.2

strokes:          # stroke widths in px
  hairline: 0.75
  thin: 1
  normal: 1.5
  thick: 2.5
  heavy: 4

opacity:          # named opacities (percent) for tints / faded marks
  tint: 25
  soft: 45
  faded: 35

shape:
  corner_radius: 8    # px, used when rounded=True
  shadow: false

spacing:
  padding: 10         # inner padding for labeled boxes
  gap: 12             # default gap for row()/grid() helpers
'''

# ================================================================================================
FILES['assets/venues.yaml'] = r'''# Typical figure sizes. ALWAYS confirm against the venue's current author guidelines; these are
# starting points. width_in = printed figure width; min_font_pt = smallest lettering at print size.
generic:
  columns: {single: 3.5, one_and_half: 5.0, double: 7.0}
  min_font_pt: 7
  font: Helvetica
ieee:
  columns: {single: 3.5, double: 7.16}
  min_font_pt: 8
  font: Times New Roman
  note: IEEE column 3.5 in, text width 7.16 in; check the IEEE graphics guidelines for current minimums
elsevier:
  columns: {single: 3.54, one_and_half: 5.51, double: 7.48}     # 90 / 140 / 190 mm
  min_font_pt: 7
  font: Helvetica
  note: Elsevier artwork sizing 90 / 140 / 190 mm; check the journal's guide for authors
springer_lncs:
  columns: {single: 4.8, double: 4.8}                              # 122 mm text width
  min_font_pt: 8
  font: Times New Roman
thesis:
  columns: {single: 6.0, double: 6.5}
  min_font_pt: 9
  font: Times New Roman
slides:
  columns: {single: 10.0, double: 13.33}
  min_font_pt: 18
  font: Helvetica
'''

# ================================================================================================
FILES['assets/themes/grayscale.yaml'] = r'''# Grayscale roles with well-separated lightness (L* ~ 20 / 45 / 70 / 0 / 100).
colors: {primary: "#262626", secondary: "#6b6b6b", neutral: "#aaaaaa", text: "#000000", background: "#ffffff"}
fonts: {sans: {family: "Helvetica"}, serif: {family: "Times New Roman"}}
default_font: sans
sizes: {title: 20, heading: 15, subheading: 13.5, body: 13, label: 11.5, small: 10.5, equation: 30, eq_term: 20, eq_small: 16}
line_height: 1.2
strokes: {hairline: 0.75, thin: 1, normal: 1.5, thick: 2, heavy: 3}
opacity: {wash: 8, tint: 22, soft: 40, strong: 65}
shape: {corner_radius: 8, shadow: false}
spacing: {padding: 10, gap: 30}
'''

# ================================================================================================
FILES['assets/themes/navy_default.yaml'] = r'''# Theme for text-to-drawio figures. Build scripts use ROLES (fill="primary", size="body"), never raw values.
# YAML, TOML or JSON all work. Every prototype of every passage shares this file -> consistent figures.
colors:
  primary: "#19355d"      # key shapes, headers, main arrows, emphasis text
  secondary: "#4276b0"    # second category, highlights, tints (with opacity roles)
  neutral: "#a4a4a4"      # context, moderators, frames, muted annotations
  text: "#000000"         # body text, outlines of neutral items
  background: "#ffffff"   # canvas and box fills
  # add semantic roles only when the text needs another category (e.g. highlight: "#5b8c4a")

fonts:
  sans:  { family: "Helvetica" }          # labels; set google: true for e.g. "Roboto" / "Inter"
  serif: { family: "Times New Roman" }    # optional: captions in LaTeX-like papers
default_font: sans

sizes:                 # px at 100 % scale (a 1000-px-wide figure in a 6.5-in column => 1 px ~ 0.47 pt)
  title: 20            # rarely used: academic figures carry their title in the caption
  heading: 15          # card / panel headers
  subheading: 13.5     # column pills, lane titles, layer tabs
  body: 13             # box labels
  label: 11.5          # secondary labels, callouts
  small: 10.5          # annotations, legends, axis ticks (do not go smaller)
  equation: 30         # main displayed equation
  eq_term: 20          # equations inside diagrams
  eq_small: 16         # equations in tables / strips

line_height: 1.2
strokes: { hairline: 0.75, thin: 1, normal: 1.5, thick: 2, heavy: 3 }
opacity: { wash: 8, tint: 18, soft: 35, strong: 60 }
shape:   { corner_radius: 8, shadow: false }
spacing: { padding: 10, gap: 30 }
'''

# ================================================================================================
FILES['assets/themes/okabe_ito.yaml'] = r'''# Color-blind-safe roles from the Okabe-Ito palette (Okabe & Ito, 2008).
colors: {primary: "#0072b2", secondary: "#e69f00", neutral: "#999999", text: "#000000", background: "#ffffff",
         accent3: "#009e73", accent4: "#d55e00", accent5: "#cc79a7", accent6: "#56b4e9"}
fonts: {sans: {family: "Helvetica"}, serif: {family: "Times New Roman"}}
default_font: sans
sizes: {title: 20, heading: 15, subheading: 13.5, body: 13, label: 11.5, small: 10.5, equation: 30, eq_term: 20, eq_small: 16}
line_height: 1.2
strokes: {hairline: 0.75, thin: 1, normal: 1.5, thick: 2, heavy: 3}
opacity: {wash: 8, tint: 18, soft: 35, strong: 60}
shape: {corner_radius: 8, shadow: false}
spacing: {padding: 10, gap: 30}
'''

# ================================================================================================
FILES['assets/themes/print_780.yaml'] = r'''# Print-first theme: draw on a 780-px-wide canvas (12-px margins -> content 12..768) and every
# label lands at >= 9 pt when the figure is printed 6.5 in wide (thesis full width / journal
# double column): 16 px x 468 pt / 780 px = 9.6 pt.  For a 3.5-in single column use ~420 px.
# Navy / blue / gray carry the message; green and purple are optional accents for a 4th/5th category
# (e.g. "gap" / "rejected" / "loop" in purple). Built in a 30-figure thesis batch (see EXAMPLES.md).
colors:
  primary: "#19355d"      # key shapes, emphasis fills (white text), main arrows
  secondary: "#4276b0"    # highlighted path / winning value / second category
  neutral: "#a4a4a4"      # context, rejected, frames
  text: "#000000"
  background: "#ffffff"
  green: "#2e7b5a"        # accent category 3 (white text contrast >= 4.5)
  purple: "#8a4f9e"       # accent category 4: gaps, OOD / null, loops, rejected-but-kept
fonts:
  sans:  { family: "Helvetica" }
  serif: { family: "Times New Roman" }
  mono:  { family: "Courier New" }
default_font: sans
sizes:
  title: 20        # big words in tiles; never a figure title
  heading: 17
  body: 17
  label: 16        # THE workhorse: every box label, axis tick, legend
  small: 16        # same as label on purpose: nothing prints below 9 pt
  equation: 30
  eq_term: 20
  eq_small: 20
  kpi: 28          # headline numbers in result tiles
line_height: 1.2
strokes: { hairline: 0.75, thin: 1, normal: 1.5, thick: 2, heavy: 3 }
opacity: { wash: 8, tint: 18, soft: 35, strong: 60 }
shape:   { corner_radius: 8, shadow: false }
spacing: { padding: 10, gap: 16 }
'''

# ================================================================================================
FILES['assets/themes/tidytools.yaml'] = r'''# The shared look of the tidytools family (tidyfigs, tidyclips, tidyalgos, tidydrafts).
# Ink carries the message, one accent per tool, amber marks the one thing to look at.
# 780-px canvas = 6.5 in, like print_780. The same colours drive the logos (tools/brand.py) and the videos.
colors:
  primary: "#16263f"      # ink: text on paper, main shapes
  secondary: "#2f6fd0"    # tidyfigs blue: second category, highlights
  neutral: "#8a94a3"      # context, frames, muted notes
  text: "#16263f"
  background: "#ffffff"
  paper: "#f7f5f0"        # warm panel background
  figs: "#2f6fd0"
  clips: "#de5b3a"
  algos: "#12907a"
  drafts: "#7556c9"
  amber: "#eda323"        # one highlight per figure
fonts:
  sans:  { family: "Helvetica" }
  serif: { family: "Times New Roman" }
  mono:  { family: "Courier New" }
default_font: sans
sizes: { kpi: 30, title: 22, heading: 18, body: 16, label: 15, small: 13, equation: 24, eq_term: 18, eq_small: 15 }
line_height: 1.2
strokes: { hairline: 0.75, thin: 1, normal: 1.5, thick: 2.25, heavy: 3.5 }
opacity: { wash: 9, tint: 18, soft: 35, strong: 60 }
shape:   { corner_radius: 10, shadow: false }
spacing: { padding: 12, gap: 24 }
'''

# ================================================================================================
FILES['examples/01_two_panel_simple.py'] = r'''#!/usr/bin/env python3
"""
Tier 1 — simple two-panel comparison (BERT auto-encoding vs GPT autoregressive), 1408x736 source.
Shows: header bands, token boxes in a row with equal gaps, attached connectors, elbow arrow,
partially faded box, mixed bold/regular captions, figure-specific theme roles.
"""
from _common import run

THEME = {  # figure-specific roles layered over the user's theme
    "colors": {"canvas": "#eef1f5", "token": "#d6d6d6", "ghost": "#e9e9e9"},
    "sizes": {"title": 42, "heading": 28, "body": 27, "caption": 25},
    "strokes": {"normal": 4, "thick": 6, "heavy": 9},
}


def layout(d):
    d.background = "canvas"
    d.text("**Transformer Architectures: Two Paths to Language**", 704, 45, size="title", color="primary")
    for side, x0, title, block, caption in (
        ("L", 52, "AUTO-ENCODING (e.g., BERT)", "Encoder",
         "**Bidirectional context.**\nLearns by filling gaps.\n**Best for:** Understanding & Classification."),
        ("R", 750, "AUTOREGRESSIVE (e.g., GPT)", "Decoder",
         "**Unidirectional order.**\nLearns by predicting next word.\n**Best for:** Generation & Creation."),
    ):
        d.panel(x0, 110, 622, 570, title, header_h=70, header_fill="primary", header_color="background",
                title_size="heading", stroke="none", shadow=True, id=f"panel{side}")
        cx = x0 + 311
        d.text(caption, cx + (0 if side == "L" else -2), 592, size="caption", id=f"cap{side}")

    tok = dict(fill="token", stroke="text", sw="normal", rounded=4, size="body")
    # left: input row with [MASK], predicted token above, encoder below
    d.text("**Input:**", 120, 367, size="body")
    xs = d.row_widths(182, 336, [97, 138, 97, 97], 62, gap=13)   # one constant gap, measured widths
    for (x, y, w, h), t in zip(xs, ["[A]", "[MASK]", "[C]", "[D]"]):
        if t == "[MASK]":
            d.rect(x, y, w, h, "**[MASK]**", fill="primary", stroke="secondary", color="background",
                   rounded=4, size="body", id="L_MASK")
        else:
            d.rect(x, y, w, h, t, id=f"L_{t[1]}", **tok)
    mask_cx = xs[1][0] + xs[1][2] / 2
    d.rect(mask_cx - 48, 218, 96, 62, "[B]", id="L_B", **tok)
    d.rect(mask_cx - 85, 455, 170, 62, "**Encoder**", fill="primary", stroke="primary", color="background",
           rounded=4, size="body", id="Enc")
    d.edge([], src="L_MASK", tgt="L_B", color="secondary", sw="thick", exit=(.5, 0), entry=(.5, 1))
    d.edge([], src="Enc", tgt="L_MASK", sw="thick", exit=(.5, 0), entry=(.5, 1))
    d.edge([(108, 486)], tgt="Enc", sw="thick", entry=(0, .5))

    # right: input row with faded last token, decoder -> output -> [D]
    d.text("**Input:**", 822, 249, size="body")
    xs = d.row(885, 218, 4, 97, 62, gap=12)
    d.rect(xs[3][0] + xs[3][2] - 10, 218, 38, 62, fill="ghost", stroke="ghost", rounded=4, opacity="faded")
    for (x, y, w, h), t in zip(xs, ["[A]", "[B]", "[C]", "[D]"]):
        d.rect(x, y, w, h, t, id=f"R_{t[1]}", opacity=75 if t == "[D]" else None, **tok)
    d.rect(978, 336, 197, 62, "**Output:**", fill="primary", stroke="secondary", color="background",
           rounded=4, size="body", id="Out")
    d.rect(978, 455, 197, 62, "**Decoder**", fill="primary", stroke="primary", color="background",
           rounded=4, size="body", id="Dec")
    d.edge([], src="Dec", tgt="Out", sw="thick", exit=(.5, 0), entry=(.5, 1))
    d.edge([(810, 486)], tgt="Dec", sw="thick", entry=(0, .5))
    d.edge([], src="Out", tgt="R_D", color="secondary", sw="thick", route="orthogonal", exit=(1, .5), entry=(.5, 1))

    # divider + direction glyph arrows
    d.line([(710, 110), (710, 715)], color="neutral", sw="thick")
    d.arrow([(330, 676), (395, 676)], color="primary", sw="heavy")
    d.arrow([(395, 706), (330, 706)], color="primary", sw="heavy")
    d.arrow([(1020, 692), (1103, 692)], color="primary", sw="heavy")


if __name__ == "__main__":
    run(layout, (1408, 736), THEME, "01_two_panel_simple")
'''

# ================================================================================================
FILES['examples/02_tile_dashboard.py'] = r'''#!/usr/bin/env python3
"""
Tier 2 — three-column infographic with tiles, icons and mini flow diagrams (NLP / NLU / NLG), 1024x559.
Shows: per-panel tint roles, header+body panels, tiles as groups (box+icon+label) laid out with
fit_row() so gaps are identical, emoji icon placeholders, nested NLI box with branching connectors,
orthogonal routing with explicit waypoints, bullet lists, footer rule with centered label.
Tip: run with --scale 1.5 so small text is comfortable to edit.
"""
from _common import run

THEME = {
    "colors": {
        "canvas": "#f4f7fa", "ink": "#1f2a36", "muted": "#6b7785", "rule": "#c5ced8", "connector": "#8fb3cc",
        "nlp_head": "#dbe9f3", "nlp_body": "#eef5f8", "nlp_line": "#9fb8cc",
        "nlu_head": "#e3e6f3", "nlu_body": "#eef0f7", "nlu_line": "#aab3d3",
        "nlg_head": "#f4ecd8", "nlg_body": "#f8f4ea", "nlg_line": "#cdbd94",
        "tile_green": "#d7ecd6", "tile_green_line": "#8fbf8c", "tile_blue": "#dfe6f6", "tile_blue_line": "#9aa9d4",
        "tile_purple": "#ece2f4", "tile_purple_line": "#b49ac6", "tile_tan": "#f2e4c0", "tile_tan_line": "#c9ad6a",
        "nli_fill": "#f1e8f5", "contra": "#f7dfb5", "contra_line": "#d2a85c", "hyp": "#f5e8c8",
    },
    "sizes": {"title": 21, "heading": 15.5, "body": 13.5, "label": 13, "small": 11, "icon": 30, "icon_sm": 26, "icon_md": 28},
    "strokes": {"thin": 1.2, "normal": 1.5},
}


def tile(d, id, box, col, icon, label, icy, lcy, size="body"):
    x, y, w, h = box
    with d.group(id):
        d.rect(x, y, w, h, fill=f"tile_{col}", stroke=f"tile_{col}_line", sw="normal", rounded=6, id=id + "_box")
        d.icon(icon, x + w / 2, icy, size=d.theme.size("icon"))
        d.text(label, x + w / 2, lcy, size=size, color="ink")


def layout(d):
    d.background = "canvas"
    d.text("**FUNCTIONAL BREAKDOWN OF NATURAL LANGUAGE PROCESSING: NLP, NLU, NLI & NLG**", 512, 35,
           size="title", color="ink")
    cols = [("nlp", 33, 297, "**1. NATURAL LANGUAGE PROCESSING**\n**(NLP)** - Overarching Field", "🧠",
             "Field combining computer science, AI,\nand linguistics to enable interactions\nbetween computers and human language."),
            ("nlu", 364, 297, "**2. NATURAL LANGUAGE UNDERSTANDING**\n**(NLU)** - Intent & Semantics", "📋",
             "Subfield focused on machine understanding\nof text and speech, discerning meaning,\nintent, and relationships."),
            ("nlg", 695, 297, "**3. NATURAL LANGUAGE GENERATION**\n**(NLG)** - Creation & Output", "📝",
             "Process of producing coherent natural\nlanguage text or speech from structured\ndata or conceptual intent.")]
    for key, x, w, head, icon, desc in cols:
        d.rect(x, 65, w, 53, head, fill=f"{key}_head", stroke=f"{key}_line", rounded=6, size="heading", color="ink", id=f"{key}_head")
        d.rect(x, 125, w, 415, fill=f"{key}_body", stroke=f"{key}_line", rounded=6, shadow=True, id=f"{key}_body")
        d.icon(icon, x + 24, 160, size=d.theme.size("icon"))
        d.text(desc, x + 45, 160, anchor="w", size="label", color="ink")
    # connectors between panels (elbow from body up into next header)
    d.arrow([(346, 140), (346, 92), (363, 92)], color="connector", route="straight")
    d.arrow([(678, 140), (678, 92), (694, 92)], color="connector", route="straight")

    # --- NLP panel: two tile rows with equal gaps
    r1 = d.fit_row(43, 320, 198, 3, 102, gap=9)          # symmetric inside the 33..330 panel
    for box, (ic, lb, idn) in zip(r1, [("🗂️", "Information\nExtraction", "ie"), ("🔤", "Machine\nTranslation", "mt"),
                                       ("🔊", "Speech\nRecognition", "sr1")]):
        tile(d, "t_" + idn, box, "green", ic, lb, icy=232, lcy=276)
    r2 = d.row(43, 312, 2, r1[0][2], 108, gap=9)
    for box, (ic, lb, idn) in zip(r2, [("🎙️", "Speech\nRecognition", "sr2"), ("😊", "Sentiment\nAnalysis", "sa")]):
        tile(d, "t_" + idn, box, "green", ic, lb, icy=350, lcy=395)
    with d.group("text_analytics"):
        d.icon("🔍", 274, 350, size=d.theme.size("icon")); d.text("Text\nAnalytics", 274, 392, size="body", color="ink")
    with d.group("raw"):
        d.icon("🗄️", 72, 456, size=d.theme.size("icon_sm")); d.text("Raw\nLanguage\nData", 72, 494, size="body", color="ink")
    d.rect(r2[1][0], 466, 80, 48, "**NLP**\n**System**", fill="tile_green", stroke="tile_green_line", rounded=6, size="body", color="ink", id="nlp_sys")
    with d.group("processed"):
        d.icon("📄", 282, 456, size=d.theme.size("icon_sm")); d.text("Processed\nInformation", 284, 498, size="body", color="ink")
    d.edge([(100, 490)], tgt="nlp_sys", color="ink", entry=(0, .5))
    d.edge([(220, 486), (240, 486), (240, 458), (264, 458)], src="nlp_sys", color="ink", exit=(1, .4))

    # --- NLU panel
    nlu = [("blue", "⚙️", "Semantic Role\nLabeling (SRL)", "srl"), ("purple", "🌳", "Named Entity\nRecognition", "ner"),
           ("purple", "🕸️", "Coreference\nResolution", "cor")]
    for box, (col, ic, lb, idn) in zip(d.fit_row(374, 651, 198, 3, 102, gap=9), nlu):   # same inner margin/gap/height in every panel
        tile(d, "t_" + idn, box, col, ic, lb, icy=230, lcy=274, size="label")
    with d.group("nlu_left"):
        d.rect(374, 308, 111, 222, fill="tile_blue", stroke="tile_blue_line", rounded=6)
        d.icon("🕸️", 398, 345, size=d.theme.size("icon_md")); d.text("Entity\n(NER)", 452, 342, size="body", color="ink")
        d.text("Coreference\nResolution", 428, 396, size="body", color="ink")
        d.icon("🧩", 428, 436, size=d.theme.size("icon_sm")); d.text("Word Sense\nDisambiguation\n(WSD)", 428, 478, size="label", color="ink")
    with d.group("nli"):
        d.rect(492, 308, 159, 222, fill="nli_fill", stroke="tile_purple_line", rounded=6)
        d.text("**NATURAL LANGUAGE**\n**INFERENCE (NLI)**", 572, 332, size="body", color="ink")
        d.text("Premise (P) & Hypothesis (H)", 572, 358, size="small", color="ink")
        d.text("Logical Relations:", 590, 397, size="small", color="ink")
        d.rect(500, 390, 25, 25, "P", fill="tile_blue", stroke="tile_blue_line", rounded=3, size="body", color="ink", id="P")
        d.rect(500, 437, 25, 25, "H", fill="hyp", stroke="tile_tan_line", rounded=3, size="body", color="ink", id="H")
        rel = d.column(538, 408, 3, 97, 22, gap=8)
        for (x, y, w, h), (lb, f, s, idn) in zip(rel, [("Entailment", "tile_green", "tile_green_line", "ent"),
                                                        ("Contradiction", "contra", "contra_line", "con"),
                                                        ("Neutral", "background", "neutral", "neu")]):
            d.rect(x, y, w, h, lb, fill=f, stroke=s, rounded=4, size="label", color="ink", id=idn)
        d.text("*(Examples for examples)*", 572, 506, size="small", color="muted")
    d.edge([], src="P", tgt="H", color="ink", sw="thin", exit=(.5, 1), entry=(.5, 0))
    for t in ("ent", "con", "neu"):  # branch: right out of H, then up/down into each relation
        d.edge([], src="H", tgt=t, color="ink", sw="thin", route="orthogonal", exit=(1, .5), entry=(0, .5))

    # --- NLG panel
    nlg = [("✍️", "Content\nDetermination", "cd"), ("🔀", "Sentence\nPlanning", "sp"), ("🌐", "Surface\nRealization", "sre")]
    boxes = d.fit_row(705, 982, 198, 3, 102, gap=9)
    for box, (ic, lb, idn) in zip(boxes, nlg):
        tile(d, "t_" + idn, box, "tan", ic, lb, icy=266, lcy=219, size="label")
    d.rect(810, 330, 95, 60, "**NLG**\n**Model**", fill="tile_tan", stroke="tile_tan_line", rounded=6, size="heading", color="ink", id="nlg_model")
    for (x, y, w, h), idn in zip(boxes, ("cd", "sp", "sre")):
        cx = x + w / 2
        tx = min(max(cx, 825), 890)
        d.edge([(cx, 300), (cx, 315), (tx, 315), (tx, 330)], src=f"t_{idn}_box", tgt="nlg_model", color="ink",
               exit=(.5, 1), entry=((tx - 810) / 95, 0))
    with d.group("data_intent"):
        d.icon("📄", 742, 354, size=d.theme.size("icon_sm")); d.text("Data/Intent", 742, 386, size="body", color="ink")
    d.edge([(768, 360)], tgt="nlg_model", color="ink", entry=(0, .5))
    d.edge([(927, 360)], src="nlg_model", color="ink", exit=(1, .5))
    with d.group("coherent"):
        d.icon("💬", 946, 352, size=d.theme.size("icon_sm")); d.text("Coherent\nText", 946, 394, size="body", color="ink")
    with d.group("applications"):
        for cy, s in zip((422, 446, 466, 487, 507), ("**APPLICATIONS:**", "•  Document Summarization",
                                                     "•  Dialogue Systems (Chatbots)", "•  Question Answering", "•  Paraphrasing")):
            d.text(s, 712, cy, anchor="w", size="body", color="ink")
    d.icon("💬", 946, 440, size=d.theme.size("icon_md")); d.icon("🔗", 958, 497, size=d.theme.size("icon_sm"))

    # footer rule with centered label
    d.line([(33, 547), (425, 547)], color="rule", sw="thin"); d.line([(600, 547), (990, 547)], color="rule", sw="thin")
    d.text("RESEARCH & EDUCATION", 512, 547, size="small", color="muted")


if __name__ == "__main__":
    run(layout, (1024, 559), THEME, "02_tile_dashboard")
'''

# ================================================================================================
FILES['examples/03_vector_space_plot.py'] = r'''#!/usr/bin/env python3
"""
Tier 3 — conceptual plot / geometry (discrete entities -> continuous vector space), 616x295 source.
Shows: wavy wide arrow (flex_arrow; curve waypoints are CONTROL points), axes with arrowheads,
rotated axis label, invisible anchor so vectors stay attached when points move, dashed cluster
circle, annotation pointers attached to shapes, header bands using a neutral fill at reduced opacity.
All coordinates were measured on the true pixel grid (inspect_image.py zoom / numeric probes).
Tip: run with --scale 2 (the source is small).
"""
from _common import run

THEME = {"sizes": {"heading": 13.5, "body": 15, "subheading": 13, "caption": 12, "label": 12, "note": 10.5, "axis": 8.5},
         "strokes": {"normal": 1.5, "thick": 2.5}}


def layout(d):
    # ---- panel 1: discrete entities
    d.panel(8, 9, 189, 275, "1. Discrete Entities (Input)", header_h=34, header_fill="neutral", header_opacity=55,
            header_color="primary", title_size="heading", stroke="neutral", sw="thick", id="p1")
    for (x, y, w, h), t in zip(d.column(57, 66, 3, 91, 36, gap=23.5), ["steel", "concrete", "banana"]):
        d.rect(x, y, w, h, t, stroke="neutral", sw="thick", size="body", id="e_" + t)
    d.text("**Separate, discrete entities**\n**with no inherent relationship.**", 102, 263, size="caption", color="primary")

    # ---- middle: mapping arrow (anchors pass through the midpoints of consecutive waypoints)
    d.text("**Mapping & Training**\n**Process**", 268, 99, size="subheading", color="primary")
    d.flex_arrow([(186, 149), (220, 124), (260, 140), (310, 160), (347, 140)], width=14, end_width=16, end_size=6,
                 fill="primary")
    d.text("**Assign to vectors &**\n**Train to reflect**\n**relationships**", 265, 190, size="caption", color="primary")

    # ---- panel 2: vector space
    d.panel(343, 9, 264, 275, "2. Continuous Vector Space (Output)", header_h=34, header_fill="neutral",
            header_opacity=55, header_color="primary", title_size="heading", stroke="neutral", sw="thick", id="p2")
    d.arrow([(375, 235), (375, 58)], color="neutral", sw="normal", head="block", head_size=5)   # Dimension 2 axis
    d.arrow([(362, 223), (562, 223)], color="neutral", sw="normal", head="block", head_size=5)  # Dimension 1 axis
    d.text("Dimension 2", 365, 144, size="axis", rotation=-90)
    d.text("Dimension 1", 465, 232, size="axis")
    d.circle(452, 112, 42, fill="none", stroke="neutral", sw="thick", dashed=True, dash="5 4", id="cluster")
    d.circle(375, 223, 1, fill="none", stroke="none", id="origin")            # invisible anchor for the vectors
    for name, (cx, cy) in {"steel": (429, 112), "concrete": (441, 114), "banana": (510, 195)}.items():
        d.dot(cx, cy, 4, fill="primary", stroke="primary", id="pt_" + name)
        d.edge([], src="origin", tgt="pt_" + name, color="primary", sw="thick", head_size=6)
    d.text("steel", 428, 100, size="label"); d.text("concrete", 469, 119, size="label"); d.text("banana", 525, 209, size="label")
    d.text("**Similar entities**\n**have similar vectors**\n**(close together)**", 550, 72, size="note", color="primary")
    d.edge([(523, 93)], tgt="cluster", color="primary", sw="normal", head_size=5)
    d.text("**Dissimilar entity**\n**is far away**", 558, 164, size="note", color="neutral")
    d.edge([(534, 178)], tgt="pt_banana", color="neutral", sw="normal", head_size=5)
    d.text("**Vectors in continuous space reflect**\n**meaningful relationships.**", 477, 263, size="caption", color="primary")


if __name__ == "__main__":
    run(layout, (616, 295), THEME, "03_vector_space_plot")
'''

# ================================================================================================
FILES['examples/04_complex_manifold.py'] = r'''#!/usr/bin/env python3
"""
Tier 4 — complex scientific figure (manifold hypothesis, 3-D surface + 2-D projection), 1408x768.
Shows: pseudo-3-D mesh surface (surface_mesh -> embedded SVG), wireframe cube with back/front edge
z-ordering, seeded scatter points (inside a polygon with keep-out zones, and along a curve),
photos cropped from the source (image_crop), translucent projection beams (polygon), stars,
closed curved loop, dashed straight-line distance attached to two stars, callouts with pointers,
small-caps serif title (raw HTML), justified serif caption with italics, credit line.
Run with --image pointing at the source so the two photo crops can be extracted.
"""
import math

from _common import run

THEME = {
    "colors": {"chunk_b": "#5b8c4a", "cluster_d": "#c2a27a"},
    "sizes": {"title": 30, "heading": 24, "body": 18.5, "label": 17, "subheading": 20, "small": 12.5, "caption": 23.5},
    "opacity": {"tint": 18, "beam": 28, "soft": 35, "chunk_c": 75, "faded": 35},
}


def photo(d, bbox, label):
    if d.source:
        return d.image_crop(bbox, border="text")
    x0, y0, x1, y1 = bbox
    return d.rect(x0, y0, x1 - x0, y1 - y0, f"*[photo: {label}]*", fill="neutral", fill_opacity="soft", size="small")


def layout(d):
    d.text('<span style="font-variant: small-caps">Visualizing the Manifold Hypothesis: Chunk A vs. Chunk B Geometry</span>',
           704, 30, w=1200, size="title", font="serif", raw=True)

    # ================= Panel A =================
    d.rect(35, 57, 665, 538, rounded=12, sw="thick", id="panelA")
    d.text("**A) Ambient High-Dimensional Data Space (D=3,072)**", 50, 85, anchor="w", size="heading")
    for p in ([(330, 110), (330, 410)], [(330, 410), (152, 465)], [(330, 410), (678, 505)]):   # back edges
        d.line(p, color="neutral", sw="thin")
    cube = [(152, 165), (330, 110), (678, 165), (678, 505), (340, 590), (152, 465)]
    keepout = [(40, 120, 218, 192), (470, 105, 660, 182), (572, 203, 684, 352), (500, 368, 692, 432),
               (448, 470, 696, 582), (40, 518, 305, 578), (40, 330, 158, 448), (44, 194, 150, 314)]
    pts = d.scatter_in_polygon(cube, 190, keepout=keepout, min_dist=12, seed=7)
    with d.group("points_behind"):
        for x, y in pts[::2]:
            d.dot(x, y, 4.5, fill="neutral", stroke="text", stroke_opacity=25)
    d.surface_mesh(back=[(172, 345), (240, 240), (330, 185), (430, 200), (510, 255), (548, 320)],
                   front=[(176, 352), (240, 420), (325, 495), (410, 470), (490, 385), (550, 326)],
                   nu=30, nv=14, bulge=38, fill="secondary", fill_opacity="tint", line="primary", id="manifold_surface")
    d.polygon([(143, 203), (143, 307), (282, 286), (280, 276)], fill="secondary", fill_opacity="beam", id="beam_A")
    d.polygon([(581, 215), (581, 343), (500, 309), (500, 301)], fill="chunk_b", fill_opacity="beam", id="beam_B")
    photo(d, (49, 199, 143, 309), "sound concrete")
    photo(d, (581, 211, 676, 346), "alligator cracking")
    loop = [(300, 272), (318, 250), (380, 252), (455, 288), (470, 312), (400, 330), (372, 356), (330, 322), (312, 290), (300, 272)]
    d.line(loop, color="primary", sw=3, route="curved", id="manifold_loop")
    d.star(289, 281, 34, fill="secondary", id="star_A")
    d.star(491, 305, 34, fill="chunk_b", id="star_B")
    d.edge([], src="star_A", tgt="star_B", arrow=None, dashed=True, sw="normal", id="geometric_distance")
    with d.group("points_front"):
        for x, y in pts[1::2]:
            d.dot(x, y, 4.5, fill="neutral", stroke="text", stroke_opacity=25)
    for p in ([(152, 165), (152, 465)], [(152, 165), (330, 110)], [(330, 110), (678, 165)], [(678, 165), (678, 505)],
              [(152, 465), (340, 590)], [(340, 590), (678, 505)]):                                   # front edges
        d.line(p, sw="normal")
    d.text("{secondary|**CHUNK A:**} Sound\nConcrete Pavement\n(3,072-D Vector)", 128, 160)
    d.text("**Latent Manifold** of\nMeaningful Human\nLanguage", 565, 145)
    d.text("{chunk_b|**CHUNK B:**}\nAlligator\nCracking\nDistress\n(3,072-\nD Vector)", 96, 388)
    d.text("**Geometric Distance**\n(Cosine Similarity,\nstraight line - Mismatch)", 592, 402, size="label")
    d.text("**True Semantic**\n**Distance** along Manifold", 170, 548)
    arr = dict(route="curved", sw="normal", head_size=7)
    d.arrow([(205, 150), (275, 160), (281, 265)], **arr)          # middle point = curve CONTROL point
    d.arrow([(458, 162), (412, 170), (408, 215)], **arr)
    d.arrow([(152, 338), (210, 288), (272, 286)], **arr)
    d.arrow([(512, 380), (465, 345), (410, 343)], dashed=True, **arr)
    d.arrow([(180, 502), (182, 462), (240, 462)], **arr)
    d.arrow([(282, 522), (312, 515), (312, 478)], **arr)
    d.callout(455, 475, 235, 100, "**Topological Mismatch:**\nLinear distance metrics often\ncut through empty space\nbetween manifold folds.",
              tip=(444, 402), base_at=497, fill="neutral", fill_opacity="soft", size="label", id="callout_topo")

    # ================= Panel B =================
    d.rect(712, 57, 681, 538, rounded=12, sw="thick", id="panelB")
    d.text("**B) Unfolded Latent Manifold Projection (d=2)**", 727, 85, anchor="w", size="heading")

    def arc_y(x):
        return 270 + (0.0020 if x < 1042 else 0.00247) * (x - 1042) ** 2
    # curved edge: waypoints are control points, so sample densely to pin the curve to the parabola
    d.line([(742, 465)] + [(x, arc_y(x)) for x in range(770, 1340, 30)] + [(1344, 465)], color="secondary", sw=3.5, route="curved")
    with d.group("points_2d"):
        for i, (x, y) in enumerate(d.scatter_along(arc_y, 750, 905, 38, spread=26, min_dist=10.5, seed=1)):
            d.dot(x, y, 5.5, fill="neutral", stroke="text", stroke_opacity=25)
        for i, (x, y) in enumerate(d.scatter_along(arc_y, 905, 950, 6, spread=22, min_dist=10.5, seed=2)):
            d.dot(x, y, 5.5, fill="neutral", stroke="text", stroke_opacity=25, opacity="faded" if i == 5 else None)
        for x, y in d.scatter_along(arc_y, 1040, 1105, 7, spread=14, min_dist=10.5, seed=3):
            d.dot(x, y, 5.5, fill="neutral", stroke="text", stroke_opacity=25)
        for x, y in d.scatter_along(arc_y, 1165, 1312, 34, spread=18, min_dist=10.5, seed=4):
            d.dot(x, y, 5.5, fill="cluster_d", stroke="text", stroke_opacity=25)
    d.star(877, 325, 34, fill="secondary", id="star_A_2d")
    d.star(1067, 276, 34, fill="secondary", opacity="chunk_c", id="star_C_2d")
    d.star(1227, 343, 34, fill="chunk_b", id="star_B_2d")
    d.text("Clustering of related pavement\nengineering concepts", 1032, 157)
    d.arrow([(947, 190), (895, 195), (890, 250)], **arr)
    d.arrow([(1117, 180), (1175, 185), (1178, 228)], **arr)
    d.text("{secondary|**Chunk A:**}", 870, 284, size="subheading")
    d.text("**Chunk C:**\nMinor Joint Spalling", 1068, 236)
    d.text("**Chunk D:**\nModerate\nSurface Scaling", 1262, 242)
    d.text("{chunk_b|**Chunk B:**}\nAlligator Cracking", 1068, 344, size="subheading")
    d.arrow([(842, 402), (1010, 495), (1212, 380)], **arr)
    d.arrow([(848, 412), (1040, 560), (1266, 408)], **arr)
    d.text("**Semantic Continuity**\npreserved by\nManifold Hypothesis", 1043, 520)
    d.callout(1162, 475, 186, 82, "**RAG target:** Retrieve\ncontext based on local\nmanifold proximity.",
              tip=(1228, 384), base_at=1232, size="label", id="callout_rag")

    # ================= credit + caption =================
    d.text("Figure adapted from Mason Smetana\u2019s Doctoral Dissertation (University of Pittsburgh, "
           "Swanson School of Engineering, 2026).", 1393, 607, anchor="e", size="small")
    d.text("Figure 1: Geometric representation of the Manifold Hypothesis applied to two engineering text chunks. "
           "(A) Shows Chunk A and Chunk B in high-dimensional ambient space. While computationally close in D-space, "
           "straight-line distance misinterprets the manifold curvature. (B) Illustrates the same points on an unfolded "
           "2D semantic manifold, where true conceptual *proximity* and *continuity* are revealed, critical for "
           "optimizing semantic retrieval in RAG systems.",
           35, 692, w=1360, h=130, anchor="w", size="caption", font="serif", wrap=True, extra={"align": "left"})


if __name__ == "__main__":
    run(layout, (1408, 768), THEME, "04_complex_manifold")
'''

# ================================================================================================
FILES['examples/05_blurry_jpeg.py'] = r'''#!/usr/bin/env python3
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
'''

# ================================================================================================
FILES['examples/G_infographic_pipeline.py'] = r'''"""Infographic redesign of a text-card pipeline figure (mode C, "redesign" fidelity).

Before: 5 boxes of bullet text (parser names, file names, code names). After: illustrated source
tiles -> six icon circles on a track -> database. One word per step, numbers only where they carry
the method (< 3 sentences, cos >= 0.55, < 64 tokens). Every icon is drawn from primitives, so the
previewer and draw.io match. Built on the print_780 theme (780 px wide -> 9.6 pt labels at 6.5 in).

    python G_infographic_pipeline.py [--out pipeline.drawio]
"""
import argparse, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
from drawio_kit import Diagram
from figlib import *
THEME = os.path.join(HERE, "..", "assets", "themes", "print_780.yaml")
ap = argparse.ArgumentParser(); ap.add_argument("--out", default="pipeline_infographic.drawio"); A = ap.parse_args()
d = Diagram(780, 452, theme=THEME, math=True)
BG = "background"
def page(cx, cy, col, fill="background", w=34, h=44, lines=3, lc=None):
    d.rect(cx - w / 2, cy - h / 2, w, h, fill=fill, stroke=col, sw="normal", rounded=3)
    for i in range(lines):
        y = cy - h / 2 + 12 + i * 9
        d.line([(cx - w / 2 + 7, y), (cx + w / 2 - 7, y)], color=lc or col, sw="normal")
def xmark(cx, cy, r, col):
    d.line([(cx - r, cy - r), (cx + r, cy + r)], color=col, sw="thick")
    d.line([(cx - r, cy + r), (cx + r, cy - r)], color=col, sw="thick")
# ---------- row 1: sources and parsing
def tile(x, hue, cap):
    d.rect(x, 20, 104, 112, fill=hue, fill_opacity="wash", stroke="none", rounded=8)
    d.text(cap, x + 52, 116, size="label")
    return x + 52, 64
# academic papers: stacked pages
cx, cy = tile(12, "primary", "papers")
for k in (2, 1, 0):
    page(cx - 6 + k * 6, cy - 6 + k * 6, "primary")
d.edge([(122, 76), (138, 76)], color="primary", sw="thick")
# layout-aware: page with blocks
cx, cy = tile(142, "primary", "layout blocks")
d.rect(cx - 20, cy - 26, 40, 52, fill=BG, stroke="primary", sw="normal", rounded=3)
d.rect(cx - 14, cy - 20, 28, 12, fill="primary", fill_opacity="soft", stroke="none")
d.rect(cx - 14, cy - 4, 12, 22, fill="secondary", fill_opacity="soft", stroke="none")
d.rect(cx + 2, cy - 4, 12, 22, fill="green", fill_opacity="soft", stroke="none")
d.edge([(252, 76), (268, 76)], color="primary", sw="thick")
# OCR fallback: magnifier on page
cx, cy = tile(272, "primary", "OCR fallback")
page(cx - 8, cy, "primary")
d.rect(cx - 2, cy - 14, 26, 26, shape="ellipse", fill=BG, stroke="primary", sw="thick")
d.line([(cx + 20, cy + 10), (cx + 30, cy + 22)], color="primary", sw="heavy")
# industry manuals: single report
cx, cy = tile(426, "secondary", "manuals")
page(cx, cy, "secondary", w=40, h=52, lines=4)
d.edge([(536, 76), (552, 76)], color="secondary", sw="thick")
# tables out
cx, cy = tile(556, "secondary", "tables out")
for r in range(3):
    for c in range(3):
        d.rect(cx - 21 + c * 14, cy - 18 + r * 12, 14, 12, fill=BG, stroke="secondary", sw="thin")
xmark(cx, cy - 2, 16, "purple")
# images out
cx, cy = tile(664, "secondary", "images out")
d.rect(cx - 22, cy - 18, 44, 34, fill=BG, stroke="secondary", sw="normal", rounded=3)
d.line([(cx - 18, cy + 12), (cx - 4, cy - 4), (cx + 6, cy + 6), (cx + 12, cy), (cx + 18, cy + 12)], color="secondary", sw="normal")
d.dot(cx + 10, cy - 10, r=3, fill="secondary")
xmark(cx, cy - 1, 16, "purple")
# converge into track
d.line([(194, 140), (194, 160)], color="primary", sw="thick")
d.line([(608, 140), (608, 160), (56, 160)], color="secondary", sw="thick")
d.line([(194, 160), (56, 160)], color="primary", sw="thick")
d.edge([(56, 160), (56, 184)], color="primary", sw="thick")
# ---------- row 2: six transforms on a track
TY = 228; R = 40
xs = [16 + R + i * ((748 - 2 * R) / 5) for i in range(6)]
d.line([(xs[0], TY), (xs[-1], TY)], color="primary", sw="heavy")
names = ["normalize", "heal", "filter", "dedupe", "merge", "threshold"]
tags = ["", "", "< 3 sentences", "", "\\(\\cos\\geq 0.55\\)", "< 64 tokens"]
for i, (cx, nm, tg) in enumerate(zip(xs, names, tags)):
    d.rect(cx - R, TY - R, 2 * R, 2 * R, shape="ellipse", fill="primary", stroke=BG, sw="heavy")
    d.text(f"**{nm}**", cx, TY + R + 16, size="label")
    if tg:
        d.text(tg, cx, TY + R + 38, size="label", color="secondary")
    c, y = cx, TY
    if i == 0:      # page with header/footer stripped
        d.rect(c - 14, y - 20, 28, 40, fill="none", stroke=BG, sw="normal", rounded=2)
        d.line([(c - 8, y - 4), (c + 8, y - 4)], color=BG, sw="normal"); d.line([(c - 8, y + 4), (c + 8, y + 4)], color=BG, sw="normal")
        d.line([(c - 10, y - 13), (c + 10, y - 13)], color=BG, sw="normal", dashed=True)
        d.line([(c - 10, y + 13), (c + 10, y + 13)], color=BG, sw="normal", dashed=True)
    elif i == 1:    # broken line rejoined
        d.line([(c - 24, y), (c - 7, y)], color=BG, sw="heavy"); d.line([(c + 7, y), (c + 24, y)], color=BG, sw="heavy")
        d.rect(c - 8, y - 8, 16, 16, shape="ellipse", fill="none", stroke=BG, sw="thick")
    elif i == 2:    # funnel
        d.line([(c - 22, y - 16), (c + 22, y - 16)], color=BG, sw="thick")
        d.line([(c - 22, y - 16), (c - 4, y + 4), (c - 4, y + 18)], color=BG, sw="thick")
        d.line([(c + 22, y - 16), (c + 4, y + 4), (c + 4, y + 18)], color=BG, sw="thick")
        for dx in (-12, 0, 12):
            d.dot(c + dx, y - 24, r=2.5, fill=BG)
    elif i == 3:    # duplicate page crossed out
        d.rect(c - 4, y - 20, 22, 30, fill="none", stroke=BG, sw="normal", rounded=2)
        d.rect(c - 18, y - 10, 22, 30, fill="primary", stroke=BG, sw="normal", rounded=2)
        d.line([(c, y - 16), (c + 22, y + 14)], color=BG, sw="thick") if False else None
        xmark(c + 7, y - 5, 8, BG)
    elif i == 4:    # two blocks merge into one
        d.rect(c - 26, y - 16, 14, 12, fill=BG, stroke="none"); d.rect(c - 26, y + 4, 14, 12, fill=BG, stroke="none")
        d.line([(c - 10, y - 10), (c - 2, y)], color=BG, sw="normal"); d.line([(c - 10, y + 10), (c - 2, y)], color=BG, sw="normal")
        d.rect(c + 2, y - 14, 24, 28, fill=BG, stroke="none")
    else:           # short chunks cut off
        for k, h in enumerate([10, 26, 18, 30]):
            d.rect(c - 22 + k * 12, y + 16 - h, 9, h, fill=BG, stroke="none", opacity=45 if h < 15 else None)
        d.line([(c - 26, y + 3), (c + 26, y + 3)], color=BG, sw="normal", dashed=True)
# ---------- row 3: clean corpus (after the last step)
OY = 352; cx = xs[-1]
d.edge([(cx, TY + R + 52), (cx, OY - 4)], color="primary", sw="thick")
d.rect(cx - 30, OY + 8, 60, 52, fill="primary", stroke="none")
for yy in (OY + 8, OY + 26, OY + 44):
    d.rect(cx - 30, yy - 8, 60, 16, shape="ellipse", fill="primary", stroke=BG, sw="normal")
d.rect(cx - 30, OY + 52, 60, 16, shape="ellipse", fill="primary", stroke="primary", sw="normal")
d.text("**clean corpus**", cx - 44, OY + 26, anchor="e", size="label")
d.text("for topic modeling & probes", cx - 44, OY + 48, anchor="e", size="label", color="text")
d.save(A.out)
'''

# ================================================================================================
FILES['examples/H_pictogram_explainer.py'] = r'''"""Teaching figure from pictograms (tidytools theme): how two sentences become one identical count vector.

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
'''

# ================================================================================================
FILES['examples/I_flatten_the_curve.py'] = r'''"""Graphical abstract for anyone: why slowing an epidemic matters. Everything that looks like data is computed here.

Shows a computed tree of dots, areas and curves as native shapes (d.freeform), an isotype chart, and one takeaway line.
The model is the textbook SIR model with a mean infectious time of 7 days; R0 and the capacity line are assumptions, not data on a real disease.

    python I_flatten_the_curve.py [--out flatten_the_curve.drawio] [--theme FILE]
"""
import argparse, math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
from drawio_kit import Diagram
from figlib import *
ap = argparse.ArgumentParser(); ap.add_argument("--out", default="flatten_the_curve.drawio")
ap.add_argument("--theme", default=os.path.join(HERE, "..", "assets", "themes", "tidytools.yaml")); A = ap.parse_args()

FAST, SLOW, WEEK, CAPACITY = 2.6, 1.5, 7.0, 0.10                       # R0 without and with precautions; days infectious; beds


def sir(r0, days=200, dt=0.1, i0=0.001):
    """Share infected on each day, and the share that ever gets infected."""
    s, i, out = 1 - i0, i0, [i0]
    for n in range(1, int(days / dt) + 1):
        new, rec = r0 / WEEK * s * i * dt, i / WEEK * dt
        s, i = s - new, i + new - rec
        if n % round(1 / dt) == 0: out.append(i)
    return out, 1 - s


(fast, all_fast), (slow, all_slow) = sir(FAST), sir(SLOW)
HOT, COOL = "clips", "figs"
d = Diagram(780, 460, theme=A.theme)

# ---- one case, four rounds later: rings of dots, every dot joined to the one that infected it
def tree(cx, cy, r0, hue, step=23):
    rings = [round(r0 ** k) for k in range(5)]
    parent = [[j * rings[k - 1] // n for j in range(n)] for k, n in enumerate(rings) if k]        # who infected whom
    ang = [[2 * math.pi * (j + .5) / rings[-1] - math.pi / 2 for j in range(rings[-1])]]             # outer ring: evenly around
    for k in range(3, -1, -1):                                                                     # inner rings: amid their children
        kids = [[a for a, p in zip(ang[0], parent[k]) if p == j] for j in range(rings[k])]
        ang.insert(0, [sum(c) / len(c) for c in kids])
    P = [[(cx + step * k * math.cos(a), cy + step * k * math.sin(a)) for a in ring] for k, ring in enumerate(ang)]
    for k in range(1, 5):
        for p, j in zip(P[k], parent[k - 1]): d.line([P[k - 1][j], p], color=hue, sw="thin", opacity="strong")
    for ring in P[1:]:
        for x, y in ring: d.dot(x, y, 4.6, fill=hue)
    d.circle(cx, cy, 9, fill="primary", stroke="none")
    return rings[-1]


for y, r0, hue, name in ((104, FAST, HOT, "no precautions"), (324, SLOW, COOL, "with precautions")):
    n = tree(120, y, r0, hue)
    d.text(f"**{name}**", 226, y - 34, anchor="w", size="label", color=hue)
    d.text(f"{r0} each", 226, y - 12, anchor="w", size="small", color="neutral")
    d.text(f"**{n}**", 226, y + 18, anchor="w", size="kpi", color=hue)
    d.text("new cases in\nthe 4th round", 226, y + 52, anchor="w", size="small", color="neutral")

# ---- the two epidemics
X0, X1, Y0, Y1, TOP = 366, 752, 262, 40, 0.27
X = lambda t: X0 + (X1 - X0) * t / 200
Y = lambda v: Y0 - (Y0 - Y1) * v / TOP
for run, hue in ((fast, HOT), (slow, COOL)):
    pts = [(X(t), Y(run[t])) for t in range(0, 201, 2)]
    d.freeform([(X0, Y0), *pts, (X1, Y0)], fill=hue, fill_opacity="tint", id="area")
    d.freeform(pts, smooth=True, closed=False, stroke=hue, sw="heavy", id="curve")
d.line([(X0, Y(CAPACITY)), (X1, Y(CAPACITY))], color="primary", sw="normal", dashed=True)
d.text("**what clinics can handle**", X1, Y(CAPACITY) - 11, anchor="e", size="small")
d.pictogram("hospital", X1 - 14, Y(CAPACITY) - 38, 28, color="primary")
d.line([(X0, Y0), (X1, Y0)], color="primary")
for t in (0, 50, 100, 150, 200): d.text(str(t), X(t), Y0 + 12, size="small", color="neutral")
d.text("days", X(174), Y0 + 12, size="small", color="neutral")
d.text("infected at the same time", X0, 20, anchor="w", size="small", color="neutral")
for run, hue, dx, dy in ((fast, HOT, 14, 4), (slow, COOL, 30, -16)):
    t = max(range(201), key=run.__getitem__)
    d.dot(X(t), Y(run[t]), 5, fill="background", stroke=hue, sw="thick")
    d.text(f"**{run[t]:.0%}**", X(t) + dx, Y(run[t]) + dy, anchor="w", size="heading", color=hue)

# ---- of 50 people
for x, share, hue in ((366, all_fast, HOT), (576, all_slow, COOL)):
    k = round(50 * share)
    isotype(d, x, 300, "user", k, 50, cols=10, size=14, gap=3.6, on=hue, solid=True)
    d.text(f"**{k} of 50** ever infected", x, 402, anchor="w", size="small", color=hue)

d.text("**Slower is smaller:** the same illness, but the clinics keep up.", 28, 440, anchor="w", size="body")
d.save(A.out)
'''

# ================================================================================================
FILES['examples/J_water_cycle.py'] = r'''"""A landscape instead of boxes: the water cycle, for a classroom wall or a textbook page.

Shows native free-form shapes with gradients (hills, sea, ground water), pictograms, curved arrows, numbered labels.
Every hill and cloud is one draw.io shape: click it and change its colour.

    python J_water_cycle.py [--out water_cycle.drawio]
"""
import argparse, math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
from drawio_kit import Diagram, Theme
from figlib import *
ap = argparse.ArgumentParser(); ap.add_argument("--out", default="water_cycle.drawio"); A = ap.parse_args()
LAND = dict(sky="#dcebfb", haze="#fbf6ea", sea="#4b8fe0", deep="#1d4f9e", leaf="#5fb296", meadow="#8ccab3", fir="#1e6d58", sand="#d9c3a0", soil="#b89c74",
            rock="#a9b7cc", mist="#c9d3e2", rain="#c3cedd", edge="#9db0c9")                 # the colours of this picture, as roles
d = Diagram(780, 440, theme=Theme.load(os.path.join(HERE, "..", "assets", "themes", "tidytools.yaml"), overrides=dict(colors=LAND, sizes=dict(tiny=11))))

d.rect(0, 0, 780, 440, fill="sky", gradient="haze", stroke="none", id="sky")
d.circle(96, 74, 30, fill="amber", stroke="none", id="sun")
for i in range(12):
    a = math.pi * i / 6
    d.line([(96 + 38 * math.cos(a), 74 + 38 * math.sin(a)), (96 + 50 * math.cos(a), 74 + 50 * math.sin(a))], color="amber", sw="heavy")

# ---- land, from far to near
d.freeform([(330, 330), (430, 200), (478, 240), (556, 112), (640, 226), (694, 190), (780, 262), (780, 330)], fill="rock", gradient="mist", id="mountains")
d.freeform([(531, 152), (556, 112), (588, 155), (574, 150), (561, 163), (546, 148)], fill="background", id="snow")
curve = lambda *q: [(x0 + (x1 - x0) * t / 6, y0 + (y1 - y0) * (1 - math.cos(math.pi * t / 6)) / 2) for (x0, y0), (x1, y1) in zip(q, q[1:]) for t in range(7)]  # noqa: E731
d.freeform([(300, 360), *curve((300, 324), (480, 262), (620, 246), (780, 206)), (780, 360)], fill="leaf", gradient="meadow", id="hills")
d.freeform([(270, 440), *curve((270, 344), (480, 336), (780, 312)), (780, 440)], fill="sand", gradient="soil", id="soil")
d.freeform([*curve((270, 414), (520, 384), (780, 362)), *curve((780, 398), (520, 418), (270, 436))], fill="sea", fill_opacity=70, id="ground water")
river = [(566, 250), (540, 264), (556, 276), (500, 290), (512, 303), (440, 315), (310, 330), (310, 342), (452, 326), (534, 310), (522, 294), (580, 280), (560, 266), (582, 249)]
d.freeform(river, smooth=True, fill="sea", id="river")
d.freeform([(0, 440), *[(x, 324 + 3 * math.sin(x / 13)) for x in range(0, 311, 10)], *curve((316, 330), (304, 380), (290, 440))], fill="sea", gradient="deep", id="sea")
for x, y, s in ((66, 352, 1), (150, 374, 1.3), (232, 350, 1), (96, 408, 1.2), (212, 414, 1.1)):
    d.freeform([(x + dx * s, y + 4 * s * math.sin(dx / 5)) for dx in range(0, 41, 4)], smooth=True, closed=False, stroke="background", stroke_opacity=60, id="wave")
d.pictogram("ship", 176, 306, 38, color="primary", fill="background")
for x, y, s in ((632, 230, 30), (662, 220, 38), (696, 214, 32), (730, 200, 42), (424, 266, 26)): d.pictogram("trees", x, y, s, color="fir", fill="meadow")
d.pictogram("house", 384, 294, 26, color="primary", fill="background")


def cloud(x, y, s, hue="background"):
    """The outline around four circles that stand on one line."""
    C = [(-34, 16), (-10, 27), (18, 21), (38, 13)]
    top = lambda u: max((math.sqrt(max(0, r * r - (u - c) ** 2)) for c, r in C if abs(u - c) <= r), default=0)  # noqa: E731
    d.freeform([(x - 50 * s, y + 14 * s), *[(x + u * s, y + (14 - top(u)) * s) for u in range(-49, 51, 3)], (x + 51 * s, y + 14 * s)], fill=hue, stroke="edge", id="cloud")


cloud(262, 92, 1.0); cloud(330, 76, 1.35); cloud(628, 78, 1.7, "rain"); cloud(712, 64, 1.25, "mist")
for i in range(11): d.line([(576 + 13 * i, 108 + 6 * (i % 2)), (569 + 13 * i, 130 + 6 * (i % 2))], color="sea", sw="thick")

# ---- the way of the water
for i, x in enumerate((60, 100, 140)):
    d.freeform([(x + 6 * math.sin(t / 2), 296 - 12 * t) for t in range(0, 11)], smooth=True, closed=False, stroke="clips", sw="thick", id="vapour")
    d.freeform([(x - 7, 180), (x - 1, 166), (x + 7, 178)], fill="clips", id="vapour tip")
d.edge([(170, 150), (206, 112), (230, 96)], color="clips", sw="heavy", route="curved")
d.edge([(410, 58), (470, 42), (532, 56)], color="primary", sw="heavy", route="curved")
d.edge([(566, 334), (574, 350), (568, 384)], color="background", sw="heavy", route="curved")
d.edge([(520, 402), (440, 410), (346, 418)], color="background", sw="heavy", route="curved")
for n, name, sub, x, y in ((1, "Evaporation", "the sun lifts water", 158, 218), (2, "Condensation", "vapour turns into clouds", 250, 138), (3, "Precipitation", "rain and snow", 612, 164),
                           (4, "Run-off", "rivers carry it back", 380, 222), (5, "Infiltration", "the rest sinks in", 590, 344)):
    w = 152 if n != 2 else 172
    d.rect(x, y - 19, w, 38, fill="background", fill_opacity=88, stroke="none", rounded=19)
    badge(d, x + 19, y, n, r=13)
    d.text(f"**{name}**", x + 38, y - 7, anchor="w", size="small"); d.text(sub, x + 38, y + 8, anchor="w", size="tiny", color="neutral")
d.save(A.out)
'''

# ================================================================================================
FILES['examples/K_attention.py'] = r'''"""How attention works, on one sentence: arcs, a heat map and an annotated equation from the same numbers.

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
'''

# ================================================================================================
FILES['examples/M_messy_flowchart.py'] = r'''"""A flow chart as it looks after three people and two years: for trying mode C (enhance).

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
'''

# ================================================================================================
FILES['examples/_common.py'] = r'''"""Shared CLI for the example builds:  python 0X_example.py [--image SRC] [--out OUT.drawio] [--theme T] [--scale S]"""
import argparse
import os
import sys

SCRIPTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts")
sys.path.insert(0, SCRIPTS)
from drawio_kit import Diagram, Theme  # noqa: E402


def run(layout, size, theme_overrides=None, name="example", coord_scale=(1.0, 1.0)):
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", help="source image (needed for image_crop; also sets page size)")
    ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "out", name + ".drawio"))
    ap.add_argument("--theme", default=None, help="theme file (default: assets/theme_image.yaml)")
    ap.add_argument("--scale", type=float, default=1.0)
    a = ap.parse_args()
    theme = Theme.load(a.theme or os.path.join(os.path.dirname(SCRIPTS), "assets", "theme_image.yaml"), overrides=theme_overrides)
    if a.image:
        d = Diagram.from_source(a.image, theme=theme, scale=a.scale, coord_scale=coord_scale)
    else:
        d = Diagram(*size, theme=theme, scale=a.scale, coord_scale=coord_scale)
    layout(d)
    d.save(a.out)
    return a.out
'''

# ================================================================================================
FILES['examples/A_methods_pipeline/build.py'] = r'''"""Prototypes for passage A (methods: RAG pipeline). Run: python ../../scripts/prototype.py ."""
from figlib import *

INFERRED = []
ALLOWED_TERMS = ["layer", "representation", "retrieval", "evaluation", "data", "parameter", "tuning",
                 "practitioner", "online", "answering", "database", "human", "loop", "ingest"]

HL = style(DARK, bold=False)


def v1(d):
    """Swimlane pipeline: offline indexing lane above, online answering lane below, feedback loop."""
    lane(d, 20, 20, 1060, 175, "Offline indexing")
    lane(d, 20, 215, 1060, 170, "Online answering")
    X = [x for x, _, _, _ in d.row(80, 0, 6, 140, 60, gap=30)]
    off = chain(d, ["Inspection reports\n(scanned)", "OCR\nto text", "Semantic\nchunking",
                    "Embedding model\n(3,072-D)", "Vector database"], 80, 78, 140, 60, gap=30,
                shapes=["document", None, None, None, "cylinder"], ids=["o_rep", "o_ocr", "o_chk", "o_emb", "o_db"])
    d.text("*+ route · milepost · year*", X[4] + 64, 154, anchor="e", size="small", color="primary")
    d.rect(X[5], 78, 140, 60, "**Parameter tuning**\nchunk size · k · prompt", id="tune",
           **style(SOFT, dashed=True, size="label"))
    on = chain(d, ["Practitioner\nquestion", "Query\nembedding", "Retrieve top-k\nsimilar chunks", "Cross-encoder\nre-ranking",
                   "Prompt + LLM\ncited answer", "**Engineer review**\naccuracy · usefulness"], 80, 270, 140, 60, gap=30,
               styles=[SOFT] * 5 + [HL], ids=["n_q", "n_emb", "n_topk", "n_rr", "n_llm", "n_rev"])
    d.text("*same embedding model*", X[1] + 70, 346, size="small", color="secondary")
    d.edge([(X[4] + 70, 205), (X[2] + 70, 205)], src="o_db", tgt="n_topk", color="primary", sw="thick",
           exit=(.5, 1), entry=(.5, 0), label="*retrieve*", label_size="small")
    d.edge([], src="n_rev", tgt="tune", color="secondary", sw="thick", dashed=True, exit=(.5, 0), entry=(.5, 1), label="ratings")
    d.edge([(X[5] + 70, 50), (X[2] + 70, 50)], src="tune", tgt="o_chk", color="secondary", sw="thick", dashed=True,
           exit=(.5, 0), entry=(.5, 0))
    d.text("*closes the loop between system output and expert judgment*", (X[2] + X[5]) / 2 + 70, 38, size="small", color="secondary")


def v2(d):
    """Layered architecture: five layers, flow downward, tuning feedback on the right."""
    spec = [("Data\nlayer", ["Scanned inspection\nreports", "OCR\nto text", "Metadata\nroute · milepost · year"]),
            ("Representation\nlayer", ["Semantic\nchunks", "Embeddings\n(3,072-D)", "Vector\ndatabase"]),
            ("Retrieval\nlayer", ["Query\nembedding", "Retrieve top-k\nsimilar chunks", "Cross-encoder\nre-ranking"]),
            ("Generation\nlayer", ["Structured\nprompt", "Large language\nmodel", "Answer with\ncitations"]),
            ("Evaluation\nlayer", ["**Engineer review**\naccuracy · usefulness", "Ratings\nlog", "Parameter\ntuning"])]
    ids, boxes = layers(d, 40, 20, 940, spec, styles={2: SOFT, 3: SOFT})
    d.get(ids[(4, 0)])["style"].update(fillColor=d.theme.color("primary"), fontColor=d.theme.color("background"))
    yb = boxes[4][1] + boxes[4][3] / 2; yr = boxes[1][1] + boxes[1][3] / 2
    d.edge([(980, yb), (1015, yb), (1015, yr), (980, yr)], color="secondary", sw="thick", dashed=True)
    d.text("{secondary|*tune chunk size · k · prompt*}", 1032, (yb + yr) / 2, rotation=-90, size="label")


def v3(d):
    """Numbered cycle around a human-in-the-loop hub; closing arrow = tuning feedback."""
    labels = ["Ingest & OCR\nscanned reports", "Semantic\nchunking", "Embed chunks\n(3,072-D)", "Vector index\n+ metadata",
              "Embed question,\nretrieve top-k", "Cross-encoder\nre-ranking", "LLM answer\nwith citations", "**Engineer**\n**review**"]
    cycle(d, labels, 470, 320, 330, 240, styles=[NODE] * 4 + [SOFT] * 3 + [HL])
    d.text("{secondary|*tune chunk size · k · prompt*}", 245, 58, size="label")
    d.circle(470, 320, 108, "**Human-in-the-loop RAG**\nfor pavement\ninspection reports", fill="primary", stroke="primary",
             color="background", size="subheading")
    legend(d, 220, 648, [(NODE, "Offline indexing"), (SOFT, "Online answering"), (HL, "Expert judgment")])


VARIANTS = [
    dict(key="v1", name="swimlane_pipeline", size=(1100, 400), build=v1,
         about="Offline and online stages as two lanes; retrieval and the tuning loop drawn as routed connectors.",
         caption="Retrieval-augmented generation framework for pavement inspection reports: offline indexing (top) and online answering with engineer review and parameter tuning (bottom)."),
    dict(key="v2", name="layered_architecture", size=(1060, 600), build=v2,
         about="Five system layers stacked top to bottom with their components; tuning feedback on the side.",
         caption="Layered view of the proposed RAG framework, from scanned reports to expert evaluation; engineer ratings tune chunk size, k and the prompt template."),
    dict(key="v3", name="numbered_cycle", size=(940, 680), build=v3,
         about="Eight stages around a human-in-the-loop hub; offline, online and expert stages styled differently.",
         caption="The RAG workflow as a closed loop: engineer review of cited answers feeds back into chunking, retrieval depth and prompting."),
]
'''

# ================================================================================================
FILES['examples/A_methods_pipeline/passage.md'] = r'''# Methods — RAG framework for pavement inspection reports

We propose a retrieval-augmented generation (RAG) framework for answering engineering questions over
pavement inspection reports. In an offline indexing stage, scanned reports are converted to text through
OCR, segmented into semantically coherent chunks, and encoded with a 3,072-dimensional embedding model;
the resulting vectors are stored in a vector database together with metadata such as route, milepost,
and inspection year. At query time, a practitioner's question is embedded with the same model, and the
top-k most similar chunks are retrieved and re-ranked by a cross-encoder. The re-ranked context is
inserted into a structured prompt, and a large language model generates an answer with citations to the
source chunks. Finally, pavement engineers review each answer for factual accuracy and usefulness; their
ratings are logged and used to tune the chunk size, the value of k, and the prompt template, closing the
loop between system output and expert judgment.
'''

# ================================================================================================
FILES['examples/B_conceptual_framework/build.py'] = r'''"""Prototypes for passage B (conceptual framework). Run: python ../../scripts/prototype.py ."""
import math
from figlib import *



def v1(d):
    """Causal columns: drivers -> mechanisms -> indicators -> decisions, moderators beneath."""
    cols = {"drv": 150, "mech": 425, "ind": 700, "dec": 975}
    for k, t in zip(cols, ["External drivers", "Distress mechanisms", "Condition indicators", "M&R decisions"]):
        pill(d, cols[k], 20, t, w=210)
    ys = [80, 150, 220, 290]
    drv = ["Traffic loading", "Temperature cycling", "Moisture infiltration", "Freeze–thaw action"]
    mech = ["**Fatigue (alligator) cracking**\n*load repetitions*", "**Rutting**\n*load + high temperature*",
            "**Thermal cracking**\n*low-temperature contraction*", "**Joint spalling**\n*moisture + freeze–thaw*"]
    for i, (a, b) in enumerate(zip(drv, mech)):
        d.rect(cols["drv"] - 95, ys[i], 190, 50, a, id=f"d{i}", **NODE)
        d.rect(cols["mech"] - 100, ys[i], 200, 50, b, id=f"m{i}", **dict(SOFT, size="label"))
    for a, b in [(0, 0), (0, 1), (1, 1), (1, 2), (2, 3), (3, 3)]:
        d.edge([], src=f"d{a}", tgt=f"m{b}", color="primary", sw="normal", exit=(1, .5), entry=(0, .5))
    d.rect(cols["mech"] - 110, 66, 220, 288, fill="none", stroke="secondary", sw="thin", dashed=True, rounded=10, id="mech_grp")
    d.rect(cols["ind"] - 95, 135, 190, 60, "**Pavement Condition**\n**Index (PCI)**", id="pci", **DARK)
    d.rect(cols["ind"] - 95, 225, 190, 60, "**International Roughness**\n**Index (IRI)**", id="iri", **DARK)
    d.rect(cols["ind"] - 110, 120, 220, 180, fill="none", stroke="primary", sw="thin", dashed=True, rounded=10, id="ind_grp")
    dec = ["Preventive treatment\n*e.g., crack sealing*", "Rehabilitation\n*e.g., overlay*", "Full reconstruction"]
    for i, t in enumerate(dec):
        d.rect(cols["dec"] - 95, 80 + i * 95, 190, 60, t, id=f"r{i}", **NODE)
    d.rect(cols["dec"] - 110, 66, 220, 288, fill="none", stroke="primary", sw="thin", dashed=True, rounded=10, id="dec_grp")
    d.edge([], src="mech_grp", tgt="ind_grp", color="primary", sw="heavy", exit=(1, .5), entry=(0, .5))
    d.text("*quantified by*", (cols["mech"] + 110 + cols["ind"] - 110) / 2, 196, anchor="s", size="small", color="primary")
    d.edge([], src="ind_grp", tgt="dec_grp", color="primary", sw="heavy", exit=(1, .5), entry=(0, .5))
    d.text("*inform*", (cols["ind"] + 110 + cols["dec"] - 110) / 2, 196, anchor="s", size="small", color="primary")
    d.arrow([(1112, 85), (1112, 335)], color="neutral", sw="heavy", head_size=6)
    d.text("*preventive → major rehabilitation*", 1132, 210, rotation=-90, size="small", color="neutral")
    d.rect(55, 400, 500, 64, "**Internal moderators** — material quality · construction practice", id="mod", **MUTED)
    d.edge([(445, 377)], src="mod", tgt="mech_grp", color="neutral", sw="thick", dashed=True, exit=(.78, 0), entry=(.5, 1))
    d.text("*moderate the structural response*", 455, 377, anchor="w", size="small", color="neutral")

def v2(d):
    """Stepped funnel: four stages narrowing top-to-bottom, chips inside, moderators to the side."""
    cx = 440
    stages = [("External drivers", ["Traffic loading", "Temperature cycling", "Moisture infiltration", "Freeze–thaw"], 840, "neutral", 18),
              ("Distress mechanisms", ["Fatigue cracking", "Rutting", "Thermal cracking", "Joint spalling"], 700, "secondary", 18),
              ("Condition indicators", ["PCI", "IRI"], 560, "secondary", 35),
              ("M&R decisions", ["Crack sealing", "Overlay", "Reconstruction"], 440, "primary", 100)]
    y = 20
    for i, (name, chips, w, col, op) in enumerate(stages):
        h = 116
        dark = op == 100
        d.rect(cx - w / 2, y, w, h, fill=col, fill_opacity=op, stroke=col, sw="normal", rounded=14, id=f"st{i}")
        d.text(f"**{name}**", cx, y + 22, size="subheading", color="background" if dark else "primary")
        cw = min(170, (w - 40 - 14 * (len(chips) - 1)) / len(chips))
        if len(chips) == 2:
            cw = 200
        total = cw * len(chips) + 14 * (len(chips) - 1)
        for j, (bx, by, bw, bh) in enumerate(d.row(cx - total / 2, y + 48, len(chips), cw, 46, gap=14)):
            d.rect(bx, by, bw, bh, chips[j], fill="background", stroke="primary" if not dark else "background",
                   rounded=23, size="body", id=f"c{i}{j}")
        if i < 3:
            d.shape("triangle_down", cx - 18, y + h + 6, 36, 18, fill="primary", stroke="primary")
        y += h + 30
    d.text("{background|*preventive → major rehabilitation*}", cx, 20 + 3 * 146 + 102, size="small")
    d.rect(860, 176, 165, 96, "**Moderators**\nmaterial quality\nconstruction practice", fill="neutral", fill_opacity="tint",
           stroke="neutral", dashed=True, rounded=True, size="label", id="mod")
    d.edge([], src="mod", tgt="st1", color="neutral", sw="thick", dashed=True, exit=(0, .5), entry=(1, .5))

def v3(d):
    """Concept map: pavement structure as the hub, labeled relations."""
    hub = (530, 260)
    d.ellipse(hub[0] - 100, hub[1] - 46, 200, 92, "**Pavement**\n**structure**", fill="primary", stroke="primary",
              color="background", size="subheading", id="hub")
    ys = [110, 220, 330, 440]
    for i, t in enumerate(["Traffic\nloading", "Temperature\ncycling", "Moisture\ninfiltration", "Freeze–thaw\naction"]):
        d.rect(60, ys[i] - 28, 150, 56, t, id=f"drv{i}", **NODE)
        d.edge([], src=f"drv{i}", tgt="hub", color="primary", sw="normal")
    d.text("*act on*", 300, 214, size="small", color="primary")
    for i, (t, x) in enumerate([("Material quality", 420), ("Construction\npractice", 640)]):
        d.rect(x - 85, 40, 170, 56, t, id=f"mod{i}", **MUTED)
        d.edge([], src=f"mod{i}", tgt="hub", color="neutral", sw="normal", dashed=True)
    d.text("*moderate*", 530, 150, size="small", color="neutral")
    mech = ["**Fatigue cracking**\n*load repetitions*", "**Rutting**\n*load + high T*",
            "**Thermal cracking**\n*low-T contraction*", "**Joint spalling**\n*moisture + freeze–thaw*"]
    for i, t in enumerate(mech):
        d.rect(840, ys[i] - 28, 180, 56, t, id=f"mech{i}", **dict(SOFT, size="label"))
        d.edge([], src="hub", tgt=f"mech{i}", color="secondary", sw="normal")
    d.text("{secondary|*manifests as*}", 750, 214, size="small")
    d.rect(825, 66, 210, 418, fill="none", stroke="secondary", sw="thin", dashed=True, rounded=12, id="mech_grp")
    d.rect(430, 470, 200, 56, "**PCI · IRI**\ncondition indicators", id="ind", **DARK)
    d.edge([(930, 498)], src="mech_grp", tgt="ind", color="primary", sw="thick", exit=(.5, 1), entry=(1, .5))
    d.text("*quantified by*", 780, 488, anchor="s", size="small", color="primary")
    d.rect(410, 570, 240, 56, "**M&R decisions**\n*crack sealing → reconstruction*", id="dec", **NODE)
    d.edge([], src="ind", tgt="dec", color="primary", sw="thick", exit=(.5, 1), entry=(.5, 0))
    d.text("*inform*", 545, 548, anchor="w", size="small", color="primary")


INFERRED = []
ALLOWED_TERMS = []

VARIANTS = [
    dict(key="v1", name="causal_columns", size=(1150, 500), build=v1,
         about="Drivers -> mechanisms -> indicators -> decisions, with the specific driver-mechanism links and moderators.",
         caption="Conceptual framework of pavement deterioration: external drivers act through distinct distress mechanisms, quantified by PCI and IRI, which inform maintenance and rehabilitation decisions."),
    dict(key="v2", name="stepped_funnel", size=(1040, 610), build=v2,
         about="Four stages narrowing top to bottom; compact overview without individual links.",
         caption="From drivers to decisions: the cumulative effect of distress mechanisms is quantified by condition indicators that inform treatment selection."),
    dict(key="v3", name="concept_map", size=(1060, 640), build=v3,
         about="Pavement structure as the hub with labeled relations (act on, moderate, manifests as, quantified by, inform).",
         caption="Concept map of pavement deterioration: traffic and environmental exposure act on the pavement structure, moderated by material quality and construction practice."),
]
'''

# ================================================================================================
FILES['examples/B_conceptual_framework/passage.md'] = r'''# Conceptual framework — pavement deterioration

Pavement deterioration is commonly understood as the outcome of interacting external drivers and
internal material properties. Repeated traffic loading and environmental exposure (temperature cycling,
moisture infiltration, and freeze-thaw action) act on the pavement structure, whose response is
moderated by material quality and construction practice. These interactions manifest through distinct
distress mechanisms: fatigue (alligator) cracking is driven primarily by load repetitions, rutting by
load combined with high temperatures, thermal cracking by low-temperature contraction, and joint
spalling by moisture and freeze-thaw damage. Agencies quantify the cumulative effect of these distresses
using condition indicators such as the Pavement Condition Index (PCI) and the International Roughness
Index (IRI). These indicators, in turn, inform maintenance and rehabilitation decisions, ranging from
preventive treatments like crack sealing to major rehabilitation such as overlays or full reconstruction.
'''

# ================================================================================================
FILES['examples/C_comparison/build.py'] = r'''"""Prototypes for passage C (comparison of three approaches). Run: python ../../scripts/prototype.py ."""
import math
from figlib import *

METHODS = [("Rule-based", "keyword dictionaries +\nexpert heuristics"),
           ("Classical ML", "e.g., SVM on\nTF-IDF features"),
           ("LLM-based", "prompting or\nfine-tuning")]
# ratings: 3 = most favourable; words come from the text
CRIT = ["Labeled data\nrequired", "Interpretability", "Generalization", "Cost"]
R = [[(3, "none"), (3, "full"), (1, "poor on unseen terms"), (2, "costly to maintain")],
     [(1, "moderate"), (2, "partial (feature weights)"), (2, "within a single agency"), (2, "moderate")],
     [(2, "little task-specific"), (1, "least"), (3, "across agencies & styles"), (1, "highest compute")]]


def v1(d):
    """Comparison matrix with 3-dot ratings and the source wording under each rating."""
    x0, w0, cw, hh, rh = 20, 220, 190, 64, 96
    d.rect(x0, 20, w0, hh, "**Approach**", fill="primary", stroke="background", color="background", size="subheading")
    for j, c in enumerate(CRIT):
        d.rect(x0 + w0 + j * cw, 20, cw, hh, f"**{c}**", fill="primary", stroke="background", color="background", size="subheading")
    for i, (m, desc) in enumerate(METHODS):
        y = 20 + hh + i * rh
        band = "secondary" if i % 2 == 0 else "background"
        d.rect(x0, y, w0 + 4 * cw, rh, fill=band, fill_opacity="wash" if i % 2 == 0 else None, stroke="neutral", sw="thin")
        d.text(f"**{m}**", x0 + 16, y + 30, anchor="w", size="subheading", color="primary")
        d.text(f"*{desc}*", x0 + 16, y + 64, anchor="w", size="label")
        for j, (n, word) in enumerate(R[i]):
            cx = x0 + w0 + j * cw + cw / 2
            rating_dots(d, cx, y + 36, n)
            d.text(word, cx, y + 68, size="small", w=cw - 16, wrap=True)
    yb = 20 + hh + 3 * rh + 18
    rating_dots(d, 40, yb + 12, 3, r=5, gap=14); d.text("most favourable", 66, yb + 12, anchor="w", size="small")
    rating_dots(d, 210, yb + 12, 1, r=5, gap=14); d.text("least favourable", 236, yb + 12, anchor="w", size="small")
    d.rect(400, yb - 4, 580, 34, "**No single approach dominates:** choose by data availability, auditability, and budget.",
           fill="secondary", fill_opacity="tint", stroke="secondary", rounded=17, size="label")

def v2(d):
    """Three cards: how it works, strengths, limitations, best fit; conclusion banner."""
    cards = [("Rule-based", "Keyword dictionaries and expert-defined heuristics.",
              ["No training data needed", "Fully interpretable"], ["Poor generalization to unseen terms", "Costly to maintain"],
              "need for auditability;\nno training data"),
             ("Classical ML", "Support vector machines trained on TF-IDF features.",
              ["Partial interpretability (feature weights)", "Generalizes within a single agency"], ["Needs moderate labeled data", "Vocabulary of a single agency"],
              "moderate labeled data within\na single agency"),
             ("LLM-based", "Prompting or fine-tuning a large language model.",
              ["Little task-specific labeled data", "Best generalization across agencies"], ["Least interpretable", "Highest computational cost"],
              "generalization across agencies;\ndeployment budget available")]
    for i, (name, how, pros, cons, fit) in enumerate(cards):
        x = 20 + i * 333
        w = 313
        with d.group(f"card{i}"):
            d.rect(x, 20, w, 390, fill="background", stroke="neutral", sw="thin", rounded=12, shadow=True)
            d.rect(x, 20, w, 54, f"**{name}**", fill="primary", stroke="primary", color="background", rounded=12, size="heading")
            d.text(f"*{how}*", x + 18, 104, anchor="w", w=w - 36, h=40, wrap=True, size="label")
            d.text("**Strengths**", x + 18, 150, anchor="w", size="body", color="secondary")
            for k, p in enumerate(pros):
                d.text(f"{{secondary|**+**}}  {p}", x + 18, 178 + k * 26, anchor="w", size="label")
            d.text("**Limitations**", x + 18, 250, anchor="w", size="body", color="primary")
            for k, c in enumerate(cons):
                d.text(f"{{primary|**–**}}  {c}", x + 18, 278 + k * 26, anchor="w", size="label")
            d.rect(x + 14, 326, w - 28, 70, f"**Best fit**\n{fit}", fill="secondary", fill_opacity="tint",
                   stroke="none", rounded=8, size="label")
    d.rect(20, 430, 979, 50, "**No single approach dominates** — the choice depends on data availability, the need for auditability, and deployment budget.",
           fill="primary", stroke="primary", color="background", rounded=25, size="body")

def v3(d):
    """Positioning chart: generalization (x) vs interpretability (y); bubble area = computational cost."""
    ox, oy, x1, y1 = 120, 500, 860, 60
    d.rect(ox, y1, x1 - ox, oy - y1, fill="neutral", fill_opacity="wash", stroke="none")
    d.text("{neutral|*ideal*}", x1 - 40, y1 + 80, size="small")
    d.star(x1 - 40, y1 + 48, 26, fill="background", stroke="neutral", dashed=True)
    d.arrow([(ox, oy), (x1 + 20, oy)], color="text", sw="normal")
    d.arrow([(ox, oy), (ox, y1 - 20)], color="text", sw="normal")
    d.text("**Generalization** across agencies and writing styles", (ox + x1) / 2, oy + 48, size="body")
    d.text("**Interpretability**", ox - 62, (oy + y1) / 2, rotation=-90, size="body")
    for t, x in (("poor", ox + 110), ("within a single agency", (ox + x1) / 2), ("across agencies", x1 - 110)):
        d.text(t, x, oy + 18, size="small", color="neutral")
    for t, y in (("least", oy - 70), ("partial", (oy + y1) / 2), ("full", y1 + 70)):
        d.text(t, ox - 30, y, size="small", color="neutral")
    d.line([(ox + 145, y1 + 35), (ox + 440, y1 + 157), (x1 - 65, oy - 115)], color="neutral", sw="thick",
           dashed=True, route="curved")     # middle point = control point (curve bows toward it)
    d.text("{neutral|*trade-off frontier*}", ox + 470, y1 + 150, anchor="w", size="small")
    pts = [("Rule-based", ox + 110, y1 + 70, 16, "no labeled data"), ("Classical ML", (ox + x1) / 2, (oy + y1) / 2, 26, "moderate labeled data"),
           ("LLM-based", x1 - 110, oy - 70, 50, "little labeled data")]
    for i, (name, x, y, r, lab) in enumerate(pts):
        d.circle(x, y, r, fill="secondary" if i < 2 else "primary", fill_opacity=60 if i < 2 else 85, stroke="primary", id=f"b{i}")
        if i == 0:
            d.text(f"**{name}**\n*{lab}*", x, y + r + 8, anchor="n", size="label")
        elif i == 1:
            d.text(f"**{name}**\n*{lab}*", x + r + 14, y + 12, anchor="w", size="label")
        else:
            d.text(f"**{name}**\n*{lab}*", x - r - 14, y, anchor="e", size="label")
    # legend
    lx, ly = 150, 598
    d.text("Bubble size = computational cost", lx, ly, anchor="w", size="small")
    for k, r in enumerate((8, 14, 22)):
        d.circle(lx + 250 + k * 50, ly, r, fill="secondary", fill_opacity=60, stroke="primary")
    d.text("low → highest", lx + 390, ly, anchor="w", size="small", color="neutral")


INFERRED = [
    "v1: Classical ML 'Cost' rating (2 of 3, 'moderate') — the passage does not state ML cost",
    "v1: ordinal ratings (1-3 dots) are an interpretation of the passage's qualitative wording",
    "v2: 'Best fit when' statements are derived from the closing sentence (data availability, auditability, budget)",
    "v3: bubble sizes for rule-based and classical ML (only 'LLM = highest computational cost' is stated)",
    "v3: 'trade-off frontier' and 'ideal' corner are interpretive annotations",
]
ALLOWED_TERMS = ["choose", "most", "none", "approach", "cost", "favourable", "ideal", "frontier", "bubble", "size", "low", "medium", "fit",
                 "strengths", "limitations", "maintenance", "upkeep", "terms", "styles", "tuning"]

VARIANTS = [
    dict(key="v1", name="rating_matrix", size=(1000, 440), build=v1,
         about="Approaches x criteria with 3-dot ratings and the passage's own wording under each rating.",
         caption="Comparison of rule-based, classical machine-learning and LLM-based approaches to distress identification from inspection text."),
    dict(key="v2", name="method_cards", size=(1020, 500), build=v2,
         about="One card per approach: how it works, strengths, limitations, best fit; conclusion banner.",
         caption="Strengths and limitations of three families of methods for automated pavement distress identification."),
    dict(key="v3", name="positioning_chart", size=(940, 630), build=v3,
         about="Generalization vs. interpretability, bubble size = computational cost, trade-off frontier.",
         caption="No approach dominates: interpretability decreases as generalization across agencies increases."),
]
'''

# ================================================================================================
FILES['examples/C_comparison/passage.md'] = r'''# Comparison — methods for distress identification

Three families of methods have been applied to automated pavement distress identification from textual
inspection records. Rule-based systems rely on keyword dictionaries and expert-defined heuristics; they
require no training data and are fully interpretable, but they generalize poorly to unseen terminology
and are costly to maintain. Classical machine-learning models, such as support vector machines trained
on TF-IDF features, require moderate amounts of labeled data, offer partial interpretability through
feature weights, and generalize reasonably within a single agency's vocabulary. Large language model
(LLM) approaches, used either through prompting or fine-tuning, need little task-specific labeled data
and generalize best across agencies and writing styles, but they are the least interpretable and carry
the highest computational cost. These trade-offs suggest that no single approach dominates; the
appropriate choice depends on data availability, the need for auditability, and deployment budget.
'''

# ================================================================================================
FILES['examples/D_equation/build.py'] = r'''"""Prototypes for passage D (equation with explanation). Run: python ../../scripts/prototype.py ."""
import math
from figlib import *
from drawio_kit import measure_math


SIM = r"\mathrm{sim}(\mathbf{q},\mathbf{d})=\frac{\mathbf{q}\cdot\mathbf{d}}{\lVert\mathbf{q}\rVert\,\lVert\mathbf{d}\rVert}"


def v1(d):
    """Annotated equation: each term its own LaTeX label, color-coded, bracketed callouts, definition strip."""
    terms = [(r"s(q,d)", "primary"), (r"=", "text"), (r"\lambda", "secondary"),
             (r"\,\mathrm{sim}(\mathbf{q},\mathbf{d})", "primary"), (r"+", "text"), (r"(1-\lambda)", "secondary"),
             (r"\,\mathrm{BM25}(q,d)", "text")]
    annotated_equation(d, terms, 550, 205,
        notes_above=[(2, "secondary", "**Semantic weight λ** (0 to 1)\nλ = 1 → pure dense retrieval\nλ = 0.7 → best answer accuracy"),
                     (5, "secondary", "**Lexical weight 1 − λ**\nλ = 0 → keyword search")],
        notes_below=[(0, "primary", "**Hybrid relevance score**\nof chunk *d* for query *q*;\ntop-*k* go to the re-ranker"),
                     (3, "primary", "**Cosine similarity** of the\n3,072-D query and chunk\nembeddings (semantic evidence)"),
                     (6, "text", "**BM25 lexical matching**\nscore, normalized to [0, 1]\n(lexical evidence)")])
    d.rect(40, 425, 1020, 60, fill="secondary", fill_opacity="wash", stroke="neutral", sw="thin", rounded=10)
    d.text("**where**", 70, 455, anchor="w", size="label", color="primary")
    d.equation(SIM, 140, 455, anchor="w", size="eq_small", color="primary")
    d.text("is the cosine similarity between the embeddings of the query and the chunk.",
           140 + measure_math(SIM, d.theme.size("eq_small"))[0] + 24, 455, anchor="w", size="body")


def v2(d):
    """Computation graph: how the score is assembled from two evidence paths."""
    d.rect(30, 120, 130, 54, "Query *q*", id="q", **NODE)
    d.rect(30, 290, 130, 54, "Chunk *d*", id="dd", **NODE)
    d.rect(230, 60, 190, 60, "Embedding model\n(3,072-D)", id="emb", **SOFT)
    d.rect(230, 340, 190, 60, "Tokenize +\nBM25 scoring", id="bm", **NODE)
    d.rect(480, 50, 230, 80, "", id="cos", **SOFT)
    d.text("**Cosine similarity**", 595, 66, size="label", color="primary")
    d.equation(r"\frac{\mathbf{q}\cdot\mathbf{d}}{\lVert\mathbf{q}\rVert\,\lVert\mathbf{d}\rVert}", 595, 102, size="eq_small", color="primary")
    d.rect(480, 335, 230, 70, "", id="bmn", **NODE)
    d.text("**Normalized lexical score**", 595, 352, size="label")
    d.equation(r"\mathrm{BM25}(q,d)\in[0,1]", 595, 383, size="eq_small")
    d.circle(800, 90, 28, "", id="m1", fill="background", stroke="secondary", sw="thick")
    d.equation(r"\times\lambda", 800, 90, size="eq_small", color="secondary")
    d.circle(800, 370, 36, "", id="m2", fill="background", stroke="secondary", sw="thick")
    d.equation(r"\times(1-\lambda)", 800, 370, size="label", color="secondary")
    d.circle(890, 230, 30, "", id="plus", fill="primary", stroke="primary")
    d.equation(r"+", 890, 230, size="eq_term", color="background")
    d.rect(960, 195, 140, 70, "", id="s", **DARK)
    d.equation(r"s(q,d)", 1030, 220, size="eq_term", color="background")
    d.text("{background|rank → top-*k*}", 1030, 248, size="small")
    d.rect(620, 200, 170, 60, "", id="lam", fill="secondary", fill_opacity="tint", stroke="secondary", dashed=True, rounded=True)
    d.equation(r"\lambda\in[0,1]", 705, 220, size="eq_small", color="secondary")
    d.text("*0.7 best in our tests*", 705, 246, size="small", color="secondary")
    for a, b, ex, en in [("q", "emb", (1, .5), (0, .5)), ("dd", "emb", (1, .2), (0, .8)), ("q", "bm", (1, .8), (0, .2)),
                         ("dd", "bm", (1, .5), (0, .5)), ("emb", "cos", (1, .5), (0, .5)), ("bm", "bmn", (1, .5), (0, .5)),
                         ("cos", "m1", (1, .5), (0, .5)), ("bmn", "m2", (1, .5), (0, .5)), ("m1", "plus", (1, .5), (.5, 0)),
                         ("m2", "plus", (1, .5), (.5, 1)), ("plus", "s", (1, .5), (0, .5))]:
        d.edge([], src=a, tgt=b, color="primary", sw="thick", exit=ex, entry=en, route="orthogonal" if a in ("m1", "m2") else "straight")
    d.edge([], src="lam", tgt="m1", color="secondary", sw="normal", dashed=True, exit=(.85, 0), entry=(.5, 1))
    d.edge([], src="lam", tgt="m2", color="secondary", sw="normal", dashed=True, exit=(.85, 1), entry=(.5, 0))
    d.text("{secondary|**semantic path**}", 325, 30, size="label")
    d.text("**lexical path**", 325, 430, size="label")

def v3(d):
    """Intuition + glossary: vector angle for cosine similarity, λ continuum, symbol table."""
    # left: geometry
    d.rect(20, 20, 420, 330, fill="secondary", fill_opacity="wash", stroke="neutral", sw="thin", rounded=10)
    d.text("**Dense evidence: angle between embeddings**", 230, 44, size="label", color="primary")
    ox, oy = 90, 300
    d.circle(ox, oy, 1, fill="none", stroke="none", id="o")
    d.circle(380, 120, 1, fill="none", stroke="none", id="qt")
    d.circle(400, 250, 1, fill="none", stroke="none", id="dt")
    d.edge([], src="o", tgt="qt", color="primary", sw="heavy")
    d.edge([], src="o", tgt="dt", color="secondary", sw="heavy")
    d.equation(r"\mathbf{q}", 395, 108, size="eq_term", color="primary")
    d.equation(r"\mathbf{d}", 415, 252, size="eq_term", color="secondary")
    a1, a2 = math.atan2(120 - oy, 380 - ox), math.atan2(250 - oy, 400 - ox)
    arc = [(ox + 110 * math.cos(a1 + (a2 - a1) * t / 20), oy + 110 * math.sin(a1 + (a2 - a1) * t / 20)) for t in range(21)]
    d.polygon(arc, closed=False, stroke="text", fill=None, sw="normal")
    d.equation(r"\theta", ox + 130, oy - 70, size="eq_term")
    d.equation(r"\mathrm{sim}(\mathbf{q},\mathbf{d})=\cos\theta", 230, 330, size="eq_small", color="primary")
    # right: lambda continuum
    d.rect(470, 20, 610, 330, fill="background", stroke="neutral", sw="thin", rounded=10)
    d.text("**Balancing semantic and lexical evidence**", 775, 44, size="label", color="primary")
    d.equation(r"s(q,d)=\lambda\,\mathrm{sim}(\mathbf{q},\mathbf{d})+(1-\lambda)\,\mathrm{BM25}(q,d)", 775, 100, size="eq_term")
    x0, x1, yb = 520, 1030, 210
    d.rect(x0, yb - 8, x1 - x0, 16, fill="neutral", gradient="secondary", gradient_dir="east", stroke="none", rounded=8)
    for v, lab in ((0, "keyword search"), (1, "pure dense retrieval")):
        x = x0 + v * (x1 - x0)
        d.equation(rf"\lambda={v}", x, yb + 34, size="eq_small", color="primary")
        d.text(lab, x, yb + 62, size="small")
    xb = x0 + 0.7 * (x1 - x0)
    d.shape("triangle_down", xb - 11, yb - 36, 22, 18, fill="primary", stroke="primary")
    d.text("**λ = 0.7** best answer accuracy", xb, yb - 50, size="small", color="primary")
    d.text("lexical evidence ← → semantic evidence", 775, yb + 110, size="small", color="neutral")
    # bottom: symbol table
    rows = [(r"s(q,d)", "hybrid relevance score; top-k chunks go to the re-ranker", ""),
            (r"\mathrm{sim}(\mathbf{q},\mathbf{d})", "cosine similarity of 3,072-D query and chunk embeddings", r"[-1,1]"),
            (r"\mathrm{BM25}(q,d)", "lexical (keyword) matching score, normalized", r"[0,1]"),
            (r"\lambda", "weight on semantic vs. lexical evidence", r"[0,1]")]
    ty, rh = 370, 52
    for j, (h, w) in enumerate((("Symbol", 220), ("Meaning", 700), ("Range", 140))):
        xs = [20, 240, 940][j]
        d.rect(xs, ty, w, 36, f"**{h}**", fill="primary", stroke="background", color="background", size="label")
    for i, (sym, mean, rng) in enumerate(rows):
        y = ty + 36 + i * rh
        d.rect(20, y, 1060, rh, fill="secondary" if i % 2 == 0 else "background", fill_opacity="wash" if i % 2 == 0 else None,
               stroke="neutral", sw="thin")
        d.equation(sym, 130, y + rh / 2, size="eq_small", color="primary")
        d.text(mean, 260, y + rh / 2, anchor="w", size="body")
        if rng:
            d.equation(rng, 1010, y + rh / 2, size="eq_small")


INFERRED = [
    "v3: range [-1, 1] for cosine similarity is a mathematical property, not stated in the passage",
    "v3: 'angle between embeddings' (cos theta) is an explanatory interpretation of cosine similarity",
]
LINT_IGNORE = ["uneven gaps"]   # v1 callouts are aligned to their terms, not evenly spaced
ALLOWED_TERMS = ["path", "paths", "rank", "tokenize", "weight", "symbol", "meaning", "range", "angle", "balancing",
                 "kinds", "tests", "normalized", "semantic", "lexical", "evidence", "model"]

VARIANTS = [
    dict(key="v1", name="annotated_equation", size=(1100, 500), build=v1,
         about="Each term is its own LaTeX label, color-coded, with bracketed callouts; definition strip below.",
         caption="Hybrid relevance score: a lambda-weighted combination of embedding cosine similarity and normalized BM25."),
    dict(key="v2", name="computation_graph", size=(1120, 470), build=v2,
         about="How the score is assembled: semantic and lexical paths, weighting by lambda, sum, ranking.",
         caption="Computation of the hybrid score s(q, d) from dense (embedding) and lexical (BM25) evidence."),
    dict(key="v3", name="intuition_glossary", size=(1100, 640), build=v3,
         about="Geometric meaning of cosine similarity, the lambda continuum with the best setting, and a symbol table.",
         caption="Interpreting the hybrid score: lambda moves retrieval between keyword search (0) and pure dense retrieval (1); 0.7 gave the best accuracy."),
]
'''

# ================================================================================================
FILES['examples/D_equation/passage.md'] = r'''# Equation — hybrid relevance score

Each candidate chunk $d$ is scored against the query $q$ with a hybrid relevance function
$$s(q,d) = \lambda\,\mathrm{sim}(\mathbf{q},\mathbf{d}) + (1-\lambda)\,\mathrm{BM25}(q,d),$$
where $\mathrm{sim}(\mathbf{q},\mathbf{d}) = \frac{\mathbf{q}\cdot\mathbf{d}}{\lVert\mathbf{q}\rVert\,\lVert\mathbf{d}\rVert}$
is the cosine similarity between the 3,072-dimensional embeddings of the query and the chunk,
$\mathrm{BM25}(q,d)$ is a lexical matching score normalized to $[0,1]$, and $\lambda \in [0,1]$ controls
the balance between semantic and lexical evidence. Setting $\lambda = 1$ recovers pure dense retrieval,
whereas $\lambda = 0$ reduces to keyword search; in our experiments $\lambda = 0.7$ gave the best answer
accuracy. The top-$k$ chunks ranked by $s(q,d)$ are passed to the re-ranker.
'''

# ================================================================================================
FILES['examples/E_matrix_computation/build.py'] = r'''"""Prototypes for passage E (Matrix Computation & Topic Models: NMF vs. LDA).
Run: python ../../scripts/prototype.py .
"""
import math
import os
import sys

from figlib import *
from drawio_kit import Diagram, measure_math


def v1(d):
    """v1: Explicit populated matrix factorization grid V ≈ W × H with cell dot-product arithmetic."""
    # Outer Panel
    d.rect(20, 15, 1080, 390, fill="panel_bg", stroke="panel_border", sw="thin", rounded=8)
    d.text("Non-negative Matrix Factorization (NMF): Linear Algebra Computation",
           35, 30, anchor="w", size="heading", bold=True, color="primary")
    d.text("Decomposing document-term frequency matrix V into topic word weights W and document topic weights H (V ≈ W × H)",
           35, 48, anchor="w", size="label", italic=True, color="neutral")

    # 1. Document-Term Matrix V (5 words × 5 docs)
    vx_top = 165
    d.text("**Document-Term Matrix V**", vx_top, 72, anchor="center", size="label", bold=True, color="v_matrix")
    d.text("Input frequency / TF-IDF matrix (5 × 5)", vx_top, 86, anchor="center", size="small", italic=True, color="neutral")

    doc_labels = ["d_1", "d_2", "d_3", "d_4", "d_5"]
    grid_vx, grid_vy = 105, 115
    cell_w, cell_h = 36, 26

    for j, d_lab in enumerate(doc_labels):
        d.text(d_lab, grid_vx + j * cell_w + cell_w // 2, grid_vy - 10, anchor="center", size="small", bold=True, color="text")

    word_labels = ["neural", "network", "factor", "topic", "corpus"]
    for i, w_lab in enumerate(word_labels):
        d.text(f"w_{i+1}: {w_lab}", grid_vx - 8, grid_vy + i * cell_h + cell_h // 2, anchor="e", size="small", color="text")

    v_data = [
        ["0.72", "0.00", "0.65", "0.00", "0.00"],
        ["0.55", "0.00", "0.58", "0.00", "0.00"],   # Target cell is (1, 2) -> network in d_3
        ["0.00", "0.45", "0.00", "0.62", "0.00"],
        ["0.00", "0.68", "0.15", "0.54", "0.40"],
        ["0.20", "0.35", "0.00", "0.30", "0.50"],
    ]

    target_r, target_c = 1, 2
    for r in range(5):
        for c in range(5):
            cx = grid_vx + c * cell_w
            cy = grid_vy + r * cell_h
            val = v_data[r][c]
            if r == target_r and c == target_c:
                d.rect(cx, cy, cell_w, cell_h, label=f"**{val}**", fill="calc_light", stroke="calc_highlight", sw="thick", size="small", color="calc_highlight")
            elif val == "0.00":
                d.rect(cx, cy, cell_w, cell_h, label=val, fill="sparse_zero", stroke="panel_border", sw="hairline", size="small", color="neutral")
            else:
                d.rect(cx, cy, cell_w, cell_h, label=val, fill="v_light", stroke="v_matrix", sw="thin", size="small", color="v_matrix")

    d.text("Sparse lexical frequencies", vx_top, 258, anchor="center", size="small", italic=True, color="v_matrix")

    # Approx Symbol
    d.text("≈", 305, 175, anchor="center", size="title", bold=True, color="primary")
    d.text("(Eq. 14)", 305, 198, anchor="center", size="small", bold=True, color="neutral")

    # 2. Topic Matrix W (5 words × 2 topics)
    wx_top = 405
    d.text("**Topic Matrix W**", wx_top, 72, anchor="center", size="label", bold=True, color="w_matrix")
    d.text("Word weights for each topic (K = 2)", wx_top, 86, anchor="center", size="small", italic=True, color="neutral")

    grid_wx, grid_wy = 355, 115
    w_col_w = 50
    d.text("t_1 (DL)", grid_wx + w_col_w // 2, grid_wy - 10, anchor="center", size="small", bold=True, color="w_matrix")
    d.text("t_2 (Mining)", grid_wx + w_col_w + w_col_w // 2, grid_wy - 10, anchor="center", size="small", bold=True, color="w_matrix")

    w_data = [
        ["0.82", "0.05"],
        ["0.75", "0.10"],   # Active Row 2 highlighted!
        ["0.04", "0.70"],
        ["0.08", "0.85"],
        ["0.15", "0.52"],
    ]

    for r in range(5):
        for c in range(2):
            cx = grid_wx + c * w_col_w
            cy = grid_wy + r * cell_h
            val = w_data[r][c]
            if r == target_r:
                d.rect(cx, cy, w_col_w, cell_h, label=f"**{val}**", fill="calc_light", stroke="calc_highlight", sw="normal", size="small", color="calc_highlight")
            else:
                d.rect(cx, cy, w_col_w, cell_h, label=val, fill="w_light", stroke="w_matrix", sw="thin", size="small", color="w_matrix")

    d.text("Word-topic distributions", wx_top, 258, anchor="center", size="small", italic=True, color="w_matrix")
    d.rect(grid_wx - 3, grid_wy + target_r * cell_h - 2, 2 * w_col_w + 6, cell_h + 4, fill="none", stroke="calc_highlight", sw="thick", rounded=4)
    d.text("Row w_2", grid_wx - 8, grid_wy + target_r * cell_h + cell_h // 2, anchor="e", size="small", bold=True, color="calc_highlight")

    # Multiply Symbol
    d.text("×", 485, 175, anchor="center", size="title", bold=True, color="primary")

    # 3. Coefficient Matrix H (2 topics × 5 docs)
    hx_top = 615
    d.text("**Coefficient Matrix H**", hx_top, 72, anchor="center", size="label", bold=True, color="h_matrix")
    d.text("Topic weights for each document", hx_top, 86, anchor="center", size="small", italic=True, color="neutral")

    grid_hx, grid_hy = 525, 145
    h_col_w = 36

    for j, d_lab in enumerate(doc_labels):
        d.text(d_lab, grid_hx + j * h_col_w + h_col_w // 2, grid_hy - 10, anchor="center", size="small", bold=True, color="text")

    d.text("t_1", grid_hx - 6, grid_hy + cell_h // 2, anchor="e", size="small", bold=True, color="h_matrix")
    d.text("t_2", grid_hx - 6, grid_hy + cell_h + cell_h // 2, anchor="e", size="small", bold=True, color="h_matrix")

    h_data = [
        ["0.88", "0.05", "0.70", "0.10", "0.05"],
        ["0.12", "0.85", "0.25", "0.80", "0.75"],
    ]

    for r in range(2):
        for c in range(5):
            cx = grid_hx + c * h_col_w
            cy = grid_hy + r * cell_h
            val = h_data[r][c]
            if c == target_c:
                d.rect(cx, cy, h_col_w, cell_h, label=f"**{val}**", fill="calc_light", stroke="calc_highlight", sw="normal", size="small", color="calc_highlight")
            else:
                d.rect(cx, cy, h_col_w, cell_h, label=val, fill="h_light", stroke="h_matrix", sw="thin", size="small", color="h_matrix")

    d.text("Document mixture weights", hx_top, 258, anchor="center", size="small", italic=True, color="h_matrix")
    d.rect(grid_hx + target_c * h_col_w - 2, grid_hy - 3, h_col_w + 4, 2 * cell_h + 6, fill="none", stroke="calc_highlight", sw="thick", rounded=4)
    d.text("Col d_3", grid_hx + target_c * h_col_w + h_col_w // 2, grid_hy + 2 * cell_h + 12, anchor="center", size="small", bold=True, color="calc_highlight")

    # 4. Calculation Trace Box (Right)
    d.rect(740, 68, 345, 215, fill="background", stroke="calc_highlight", sw="normal", rounded=6)
    d.text("**Actual Dot Product Arithmetic**", 755, 86, anchor="w", size="label", bold=True, color="calc_highlight")
    d.text(
        "**Reconstructing Cell V_{2,3} (word 'network' in doc d_3):**\n\n"
        "**V_{i,j} ≈ ∑_{r=1}^K (W_{i,r} × H_{r,j}) = w_{i,:} · h_{:,j}**\n\n"
        "**V_{2,3} ≈ (W_{2,1} × H_{1,3}) + (W_{2,2} × H_{2,3})**\n"
        "     **= (0.75 × 0.70) + (0.10 × 0.25)**\n"
        "     **= 0.525 + 0.025 = 0.55 ≈ 0.58**\n\n"
        "{neutral|• **Additive Non-negativity:** Both W ≥ 0 and H ≥ 0.}\n"
        "{neutral|• Parts-based representation without cancellation.}",
        755, 162, anchor="w", size="small"
    )
    d.arrow([(grid_wx + 2 * w_col_w + 4, grid_wy + target_r * cell_h + cell_h // 2), (735, 135)], color="calc_highlight", sw="thick")
    d.arrow([(grid_hx + target_c * h_col_w + h_col_w // 2, grid_hy - 6), (735, 155)], color="calc_highlight", sw="thick")
    d.rect(755, 244, 315, 26, label="**Reconstructs Target Cell V_{2,3} = 0.58**", fill="calc_light", stroke="calc_highlight", sw="normal", rounded=4, size="small", color="calc_highlight")

    # Bottom Summary Bar
    d.rect(35, 305, 1050, 68, fill="background", stroke="primary", sw="thin", rounded=6)
    d.text(
        "**Linear Algebra Insight:** High-dimensional sparse frequency matrix **V** (M × N) is factorized into topic matrix **W** (M × K word weights)\n"
        "and coefficient matrix **H** (K × N document weights), reducing dimensionality from M to K (K << M) while capturing thematic structure.",
        560, 339, anchor="center", size="small", align="center", color="primary"
    )


def v2(d):
    """v2: Comparative feature spaces: Raw TF-IDF Orthogonal Failure vs. NMF Low-Rank Space vs. LDA Generative Model."""
    d.rect(20, 15, 1100, 390, fill="panel_bg", stroke="panel_border", sw="thin", rounded=8)
    d.text("Graphical Comparison: Raw TF-IDF Space vs. NMF Low-Rank Space vs. LDA Generative Space",
           35, 30, anchor="w", size="heading", bold=True, color="primary")
    d.text("Demonstrating geometric representations, dimensionality compression, and generative assumptions",
           35, 48, anchor="w", size="label", italic=True, color="neutral")

    # Sub-panel 1: Raw TF-IDF Space
    d.rect(35, 70, 345, 315, fill="background", stroke="v_matrix", sw="thin", rounded=6)
    d.rect(35, 70, 345, 30, "**1. Raw TF-IDF Space** (Prior Concept)", fill="v_matrix", stroke="v_matrix", color="background", rounded=6, size="label")

    o1_x, o1_y = 135, 230
    d.arrow([(o1_x, o1_y), (o1_x + 130, o1_y)], color="neutral", sw="thin")
    d.arrow([(o1_x, o1_y), (o1_x, o1_y - 95)], color="neutral", sw="thin")
    d.arrow([(o1_x, o1_y), (o1_x - 45, o1_y + 35)], color="neutral", sw="thin")
    d.text("w_1 ('car')", o1_x + 135, o1_y, anchor="w", size="small", color="neutral")
    d.text("w_2 ('auto')", o1_x, o1_y - 100, anchor="s", size="small", color="neutral")
    d.text("w_3 ('neural')", o1_x - 50, o1_y + 35, anchor="e", size="small", color="neutral")

    d.arrow([(o1_x, o1_y), (o1_x + 90, o1_y)], color="v_matrix", sw="thick")
    d.circle(o1_x + 90, o1_y, 4, fill="v_matrix", stroke="v_matrix")
    d.text("Doc A ('car')", o1_x + 90, o1_y + 14, anchor="center", size="small", bold=True, color="v_matrix")

    d.arrow([(o1_x, o1_y), (o1_x, o1_y - 70)], color="secondary", sw="thick")
    d.circle(o1_x, o1_y - 70, 4, fill="secondary", stroke="secondary")
    d.text("Doc B ('auto')", o1_x + 6, o1_y - 75, anchor="w", size="small", bold=True, color="secondary")

    d.line([(o1_x + 18, o1_y), (o1_x + 18, o1_y - 18)], color="calc_highlight", sw="thin")
    d.line([(o1_x, o1_y - 18), (o1_x + 18, o1_y - 18)], color="calc_highlight", sw="thin")
    d.text("θ = 90° (cos θ = 0)", o1_x + 25, o1_y - 30, anchor="w", size="small", bold=True, color="calc_highlight")

    d.rect(45, 315, 320, 56, fill="sparse_zero", stroke="panel_border", sw="thin", rounded=4)
    d.text("• **Orthogonality Failure:** Synonyms have 0 similarity.\n"
           "• **Extreme Sparsity:** Dimensionality = |Vocabulary| (M ~ 10⁴).",
           55, 343, anchor="w", size="small", color="text")

    # Sub-panel 2: NMF Latent Semantic Subspace
    d.rect(395, 70, 345, 315, fill="background", stroke="w_matrix", sw="thin", rounded=6)
    d.rect(395, 70, 345, 30, "**2. NMF Latent Topic Space** (Linear Algebra)", fill="w_matrix", stroke="w_matrix", color="background", rounded=6, size="label")

    o2_x, o2_y = 470, 230
    d.arrow([(o2_x, o2_y), (o2_x + 145, o2_y)], color="w_matrix", sw="thin")
    d.arrow([(o2_x, o2_y), (o2_x, o2_y - 95)], color="h_matrix", sw="thin")
    d.text("t_1 (Automotive)", o2_x + 145, o2_y + 14, anchor="center", size="small", bold=True, color="w_matrix")
    d.text("t_2 (Mining)", o2_x, o2_y - 100, anchor="s", size="small", bold=True, color="h_matrix")

    d.rect(o2_x, o2_y - 95, 170, 95, fill="w_light", fill_opacity="wash", stroke="none")
    d.text("Non-negative Orthant (W, H ≥ 0)", o2_x + 75, o2_y - 80, anchor="center", size="small", italic=True, color="neutral")

    d.arrow([(o2_x, o2_y), (o2_x + 115, o2_y - 25)], color="v_matrix", sw="thick")
    d.arrow([(o2_x, o2_y), (o2_x + 105, o2_y - 36)], color="secondary", sw="thick")
    d.circle(o2_x + 115, o2_y - 25, 4, fill="v_matrix", stroke="v_matrix")
    d.circle(o2_x + 105, o2_y - 36, 4, fill="secondary", stroke="secondary")

    d.text("Doc A ('car')", o2_x + 120, o2_y - 20, anchor="w", size="small", bold=True, color="v_matrix")
    d.text("Doc B ('auto')", o2_x + 110, o2_y - 42, anchor="w", size="small", bold=True, color="secondary")
    d.text("θ ≈ 5° (cos θ ≈ 0.99)", o2_x + 40, o2_y - 30, anchor="center", size="small", bold=True, color="calc_highlight")

    d.rect(405, 315, 320, 56, fill="w_light", fill_opacity="soft", stroke="w_matrix", sw="hairline", rounded=4)
    d.text("• **Semantic Clustering:** Synonyms align along Topic 1.\n"
           "• **Low-Rank Compression:** Reduced to K topics (K << M).",
           415, 343, anchor="w", size="small", color="primary")

    # Sub-panel 3: LDA Generative Bayesian Model
    d.rect(755, 70, 345, 315, fill="background", stroke="h_matrix", sw="thin", rounded=6)
    d.rect(755, 70, 345, 30, "**3. LDA Generative Model** (Hierarchical Bayesian)", fill="h_matrix", stroke="h_matrix", color="background", rounded=6, size="label")

    pl_x, pl_y = 770, 115
    plate_cy = 180

    # Hyperparameter alpha
    d.circle(pl_x + 20, plate_cy, 14, fill="lda_light", stroke="lda_accent", sw="normal")
    d.text("α", pl_x + 20, plate_cy, anchor="center", size="label", bold=True, color="lda_accent")
    d.text("Dirichlet", pl_x + 20, 150, anchor="center", size="small", color="neutral")
    d.arrow([(pl_x + 34, plate_cy), (pl_x + 70, plate_cy)], color="primary", sw="thick")

    # Document Plate D
    d.rect(pl_x + 65, 125, 165, 115, fill="none", stroke="neutral", sw="thin", rounded=6)
    d.text("Document d in Corpus (D)", pl_x + 147, 230, anchor="center", size="small", italic=True, color="neutral")

    # theta_d (topic mixture for document d)
    d.circle(pl_x + 95, plate_cy, 14, fill="w_light", stroke="w_matrix", sw="normal")
    d.text("θ_d", pl_x + 95, plate_cy, anchor="center", size="label", bold=True, color="w_matrix")
    d.arrow([(pl_x + 109, plate_cy), (pl_x + 141, plate_cy)], color="primary", sw="thick")

    # Word Plate N
    d.rect(pl_x + 135, 135, 85, 80, fill="none", stroke="neutral", sw="hairline", rounded=4)
    d.text("Word n (N)", pl_x + 177, 205, anchor="center", size="small", color="neutral")

    # z_dn (topic indicator)
    d.circle(pl_x + 155, plate_cy, 12, fill="w_light", stroke="w_matrix", sw="normal")
    d.text("z", pl_x + 155, plate_cy, anchor="center", size="small", bold=True, color="w_matrix")
    d.arrow([(pl_x + 167, plate_cy), (pl_x + 188, plate_cy)], color="primary", sw="thick")

    # w_dn (observed word token)
    d.circle(pl_x + 200, plate_cy, 12, fill="calc_light", stroke="calc_highlight", sw="thick")
    d.text("w", pl_x + 200, plate_cy, anchor="center", size="small", bold=True, color="calc_highlight")

    # Topic Plate K and beta
    d.circle(pl_x + 285, plate_cy, 14, fill="lda_light", stroke="lda_accent", sw="normal")
    d.text("β", pl_x + 285, plate_cy, anchor="center", size="label", bold=True, color="lda_accent")
    d.text("Dirichlet", pl_x + 285, 150, anchor="center", size="small", color="neutral")
    d.arrow([(pl_x + 271, plate_cy), (pl_x + 215, plate_cy)], color="primary", sw="thick")

    d.rect(765, 315, 320, 56, fill="lda_light", fill_opacity="soft", stroke="lda_accent", sw="hairline", rounded=4)
    d.text("• **Generative Mechanism:** Documents are random topic mixtures.\n"
           "• **Probabilistic Foundations:** Discrete Dirichlet distributions.",
           775, 343, anchor="w", size="small", color="text")


def v3(d):
    """v3: Generative Probabilistic Architecture: Complete LDA Plate Model & Comparison with NMF Factorization."""
    d.rect(20, 15, 1080, 420, fill="panel_bg", stroke="panel_border", sw="thin", rounded=8)
    d.text("Latent Dirichlet Allocation (LDA) Generative Mechanism vs. NMF Factorization",
           35, 30, anchor="w", size="heading", bold=True, color="primary")
    d.text("Hierarchical Bayesian plate notation and paradigm contrast (Algebraic vs. Generative Probabilistic)",
           35, 48, anchor="w", size="label", italic=True, color="neutral")

    # Left: Deep Plate Diagram
    d.rect(35, 70, 540, 345, fill="background", stroke="primary", sw="thin", rounded=6)
    d.text("**LDA Hierarchical Bayesian Plate Notation**", 50, 90, anchor="w", size="label", bold=True, color="primary")

    # Priors alpha and beta
    d.circle(80, 195, 16, fill="lda_light", stroke="lda_accent", sw="normal")
    d.text("α", 80, 195, anchor="center", size="heading", bold=True, color="lda_accent")
    d.text("Dirichlet Prior\nover topics", 80, 150, anchor="center", size="small", color="neutral")

    d.arrow([(96, 195), (145, 195)], color="primary", sw="thick")

    # Plate D: Documents
    d.rect(140, 115, 275, 175, fill="none", stroke="primary", sw="thin", rounded=6)
    d.text("Documents d ∈ {1, ..., D}", 277, 280, anchor="center", size="small", bold=True, color="primary")

    # theta_d: topic distribution
    d.circle(180, 195, 16, fill="w_light", stroke="w_matrix", sw="normal")
    d.text("θ_d", 180, 195, anchor="center", size="label", bold=True, color="w_matrix")
    d.text("Topic mixture\nθ_d ~ Dir(α)", 180, 150, anchor="center", size="small", color="neutral")

    d.arrow([(196, 195), (240, 195)], color="primary", sw="thick")

    # Plate N: Words inside Doc d
    d.rect(235, 130, 165, 130, fill="none", stroke="neutral", sw="hairline", rounded=4)
    d.text("Words n ∈ {1, ..., N_d}", 317, 250, anchor="center", size="small", color="neutral")

    # z_dn: latent topic
    d.circle(270, 195, 14, fill="w_light", stroke="w_matrix", sw="normal")
    d.text("z_{dn}", 270, 195, anchor="center", size="small", bold=True, color="w_matrix")
    d.text("Latent topic", 270, 165, anchor="center", size="small", color="neutral")

    d.arrow([(284, 195), (326, 195)], color="primary", sw="thick")

    # w_dn: observed word
    d.circle(340, 195, 14, fill="calc_light", stroke="calc_highlight", sw="heavy")
    d.text("w_{dn}", 340, 195, anchor="center", size="small", bold=True, color="calc_highlight")
    d.text("Observed word", 340, 165, anchor="center", size="small", color="calc_highlight")

    # Topic Plate K and beta
    d.circle(525, 195, 16, fill="lda_light", stroke="lda_accent", sw="normal")
    d.text("β", 525, 195, anchor="center", size="heading", bold=True, color="lda_accent")
    d.text("Dirichlet Prior\nover vocab", 525, 150, anchor="center", size="small", color="neutral")

    d.arrow([(509, 195), (465, 195)], color="primary", sw="thick")

    d.rect(420, 115, 65, 175, fill="none", stroke="secondary", sw="thin", rounded=6)
    d.text("K topics", 452, 280, anchor="center", size="small", bold=True, color="secondary")

    d.circle(452, 195, 14, fill="h_light", stroke="h_matrix", sw="normal")
    d.text("ϕ_k", 452, 195, anchor="center", size="small", bold=True, color="h_matrix")
    d.text("Word dist\nϕ_k ~ Dir(β)", 452, 150, anchor="center", size="small", color="neutral")

    d.arrow([(438, 195), (354, 195)], color="primary", sw="thick")

    # Generative Step Checklist below plate
    d.rect(50, 305, 510, 95, fill="panel_bg", stroke="panel_border", sw="thin", rounded=4)
    d.text("**Generative Story:**\n"
           "1. For each topic k ∈ {1, ..., K}: draw word distribution ϕ_k ~ Dir(β)\n"
           "2. For each document d ∈ {1, ..., D}: draw topic mixture θ_d ~ Dir(α)\n"
           "3. For each word n ∈ {1, ..., N_d}: draw topic z_{dn} ~ Cat(θ_d), then word w_{dn} ~ Cat(ϕ_{z_{dn}})",
           60, 350, anchor="w", size="small", color="text")

    # Right: Paradigm Comparison Table
    d.rect(595, 70, 485, 345, fill="background", stroke="primary", sw="thin", rounded=6)
    d.text("**Comparison: Linear Algebra (NMF) vs. Generative Bayesian (LDA)**", 610, 90, anchor="w", size="label", bold=True, color="primary")

    headers = [("Property", 110), ("NMF (Lee & Seung, 1999)", 175), ("LDA (Blei et al., 2003)", 175)]
    ty, rh = 115, 48
    cx = 610
    for h, w in headers:
        d.rect(cx, ty, w, 28, f"**{h}**", fill="primary", stroke="background", color="background", size="small")
        cx += w

    rows = [
        ("Core Mechanism", "Matrix decomposition\nV ≈ W × H", "Hierarchical Bayesian model\nDirichlet-Multinomial mixtures"),
        ("Mathematical Basis", "Linear algebra\nNon-negative constraints (W, H ≥ 0)", "Probability theory\nLatent prior distributions (α, β)"),
        ("Representation", "Word weights W, doc weights H\nParts-based additive reconstruction", "Discrete word distributions ϕ_k\nRandom topic mixtures θ_d"),
        ("Predecessors", "Built upon BoW and TF-IDF\nSolves synonym orthogonality", "Built upon BoW and TF-IDF\nProbabilistic document mining"),
        ("Dimensionality", "Compresses M words to K topics\nDeterministic low-rank factor space", "Uncovers K latent topics\nFull posterior distribution"),
    ]

    for i, (prop, nmf_val, lda_val) in enumerate(rows):
        y = ty + 28 + i * rh
        bg = "secondary" if i % 2 == 0 else "background"
        op = "wash" if i % 2 == 0 else None
        d.rect(610, y, 110, rh, f"**{prop}**", fill=bg, fill_opacity=op, stroke="panel_border", sw="thin", size="small", color="primary")
        d.rect(720, y, 175, rh, nmf_val, fill=bg, fill_opacity=op, stroke="panel_border", sw="thin", size="small", color="text")
        d.rect(895, y, 175, rh, lda_val, fill=bg, fill_opacity=op, stroke="panel_border", sw="thin", size="small", color="text")


INFERRED = [
    "v1: numerical cell values for V, W, and H are concrete pedagogical instantiations",
    "v2: 3D orthogonal axes and 90° angle illustrate the geometric concept of BoW/TF-IDF term independence",
    "v2 & v3: Dirichlet hyperparameters α, β and latent indicators z, θ, ϕ reflect standard LDA formulation (Blei et al., 2003)",
]

LINT_IGNORE = ["near-miss", "uneven gaps"]

ALLOWED_TERMS = [
    "0.00", "0.025", "0.04", "0.05", "0.08", "0.10", "0.12", "0.15", "0.20", "0.25", "0.30", "0.35",
    "0.40", "0.45", "0.50", "0.52", "0.525", "0.54", "0.55", "0.58", "0.62", "0.65", "0.68", "0.70",
    "0.72", "0.75", "0.80", "0.82", "0.85", "0.88", "0.99", "actual", "arithmetic", "both", "capturing",
    "cell", "col", "computation", "dimensional", "dimensionality", "dot", "high", "lexical", "network",
    "product", "reducing", "representation", "row", "sparse", "while", "without", "align", "along",
    "assumptions", "auto", "automotive", "car", "clustering", "comparison", "compression", "cos",
    "demonstrating", "foundations", "geometric", "graphical", "have", "low", "mechanism", "rank",
    "raw", "reduced", "representations", "semantic", "similarity", "space", "basis", "built", "cat",
    "constraints", "contrast", "core", "deterministic", "draw", "mathematical", "multinomial",
    "notation", "observed", "reconstruction", "theory", "additive", "based", "cancellation", "insight",
    "parts", "reconstructing", "reconstructs", "target", "extreme", "failure", "orthant", "orthogonality",
    "sparsity", "synonyms", "compresses", "full", "paradigm", "plate", "posterior", "predecessors",
    "property", "solves", "story", "synonym"
]

VARIANTS = [
    dict(key="v1", name="matrix_factorization_grid", size=(1120, 420), build=v1,
         about="Populated 2D matrix grids for V ≈ W × H with active row × column dot product reconstruction.",
         caption="Non-negative Matrix Factorization: decomposing document-term matrix V into word topic weights W and document topic weights H."),
    dict(key="v2", name="comparative_feature_spaces", size=(1140, 420), build=v2,
         about="Three comparative feature spaces: Raw TF-IDF orthogonal failure vs. NMF low-rank subspace vs. LDA generative model.",
         caption="Comparison of document representations: TF-IDF orthogonal word axes fail on synonyms, whereas NMF projects documents onto shared semantic topic rays and LDA models topic mixtures."),
    dict(key="v3", name="hierarchical_generative_plate", size=(1120, 450), build=v3,
         about="Hierarchical Bayesian plate notation for LDA with hyperparameters and generative story, contrasted with NMF.",
         caption="Latent Dirichlet Allocation: generative probabilistic plate model with Dirichlet priors and discrete word distributions, contrasted with algebraic NMF."),
]
'''

# ================================================================================================
FILES['examples/E_matrix_computation/passage.md'] = r'''# Passage: Non-negative Matrix Factorization and Latent Dirichlet Allocation

For two decades, the standard unsupervised techniques for literature and document mining were Non-negative Matrix Factorization (NMF) (Lee & Seung, 1999) and Latent Dirichlet Allocation (LDA) (Blei et al., 2003). NMF is a linear algebra technique that decomposes a document-term matrix (the input document-term frequency matrix, V) into two smaller non-negative matrices: 

$$V \approx W \times H \quad (14)$$

where W is the topic matrix, containing the word weights for each topic, and H is the coefficient matrix, containing the topic weights for each document. LDA on the other hand is a generative probabilistic hierarchical Bayesian model. It posits that each document d in a corpus is a random mixture over K latent topics, and each topic k is a discrete distribution over vocabulary words.  
Such approaches build upon the prior concepts of BoW and TF-IDF, providing powerful tools for uncovering latent thematic structure in large, unlabeled text corpora. Since they were modeled long before the advent of more advanced neural processes.
'''

# ================================================================================================
FILES['examples/E_matrix_computation/theme.yaml'] = r'''colors:
  primary: "#1f497d"
  secondary: "#2563eb"
  neutral: "#64748b"
  text: "#0f172a"
  background: "#ffffff"
  
  # Panels & Containers
  panel_bg: "#f8fafc"
  panel_border: "#cbd5e1"
  panel_header: "#1e293b"
  
  # Matrix & Thematic Accents
  v_matrix: "#0f766e"        # Teal for Document-Term Matrix V / TF-IDF
  v_light: "#ccfbf1"
  w_matrix: "#1d4ed8"        # Blue for Topic Matrix W (Words x Topics)
  w_light: "#dbeafe"
  h_matrix: "#7c3aed"        # Purple for Coefficient Matrix H (Topics x Docs)
  h_light: "#ede9fe"
  calc_highlight: "#ea580c"  # Orange for active row/col dot product
  calc_light: "#ffedd5"
  sparse_zero: "#f1f5f9"     # Light gray for zero sparse cells
  dist_line: "#475569"
  lda_accent: "#b45309"      # Amber for LDA Bayesian variables
  lda_light: "#fef3c7"

fonts:
  sans:  { family: "Helvetica" }
  serif: { family: "Times New Roman" }
  mono:  { family: "Courier New" }
default_font: sans

sizes:
  title: 17
  heading: 13
  subheading: 11
  body: 10
  label: 9
  small: 8
  caption: 9.5
  eq_large: 16
  eq_term: 14
  eq_small: 12

line_height: 1.25

strokes:
  hairline: 0.75
  thin: 1
  normal: 1.5
  thick: 2
  heavy: 3

opacity:
  wash: 10
  tint: 25
  soft: 45
  faded: 35

shape:
  corner_radius: 6
'''

# ================================================================================================
FILES['examples/F_metric_manifold_geometry/build.py'] = r'''"""Prototypes for passage F (Metric Geometry, Clustering Objectives, and Manifold Projections).
Run: python ../../scripts/prototype.py .
"""
import math
import os
import sys

from figlib import *
from drawio_kit import Diagram, measure_math


def v1(d):
    """v1: Continuous 2D Metric Space: Unit Hypersphere Arc, Cosine-Euclidean Equivalence, and K-means Centroid Attraction."""
    d.rect(20, 15, 1080, 390, fill="panel_bg", stroke="panel_border", sw="thin", rounded=8)
    d.text("Metric Geometry: Unit Normalization, Cosine Equivalence, and K-means Euclidean Space",
           35, 30, anchor="w", size="heading", bold=True, color="primary")
    d.text("Demonstrating monotonic relation ||u-v||_2^2 = 2 - 2(u·v) and WCSS / SSE centroid minimization (Equations 12 & 13)",
           35, 48, anchor="w", size="label", italic=True, color="neutral")

    # Left Sub-panel: Unit Normalization & Metric Equivalence
    d.rect(35, 70, 510, 320, fill="background", stroke="primary", sw="thin", rounded=6)
    d.text("**1. Unit Normalization & Cosine-Euclidean Equivalence**", 50, 90, anchor="w", size="label", bold=True, color="primary")

    ox, oy = 115, 235
    d.arrow([(ox, oy), (ox + 195, oy)], color="neutral", sw="thin")
    d.arrow([(ox, oy), (ox, oy - 150)], color="neutral", sw="thin")
    d.text("e_1", ox + 200, oy, anchor="w", size="small", color="neutral")
    d.text("e_2", ox, oy - 155, anchor="s", size="small", color="neutral")

    # Unit circle arc (r = 130)
    r = 130
    arc_pts = []
    for deg in range(0, 95, 10):
        rad = math.radians(deg)
        arc_pts.append((ox + int(r * math.cos(rad)), oy - int(r * math.sin(rad))))
    for i in range(len(arc_pts) - 1):
        d.line([arc_pts[i], arc_pts[i+1]], color="unit_circle", sw="thin")

    d.text("Unit circle ||u||_2 = 1", ox + 105, oy - 130, anchor="w", size="small", color="neutral")

    # Vectors u and v
    deg_u, deg_v = 65, 20
    ux = ox + int(r * math.cos(math.radians(deg_u)))
    uy = oy - int(r * math.sin(math.radians(deg_u)))
    vx = ox + int(r * math.cos(math.radians(deg_v)))
    vy = oy - int(r * math.sin(math.radians(deg_v)))

    d.arrow([(ox, oy), (ux, uy)], color="c1_color", sw="thick")
    d.circle(ux, uy, 4, fill="c1_color", stroke="c1_color")
    d.text("u (||u||_2 = 1)", ux - 6, uy - 10, anchor="e", size="small", bold=True, color="c1_color")

    d.arrow([(ox, oy), (vx, vy)], color="c3_color", sw="thick")
    d.circle(vx, vy, 4, fill="c3_color", stroke="c3_color")
    d.text("v (||v||_2 = 1)", vx + 8, vy + 4, anchor="w", size="small", bold=True, color="c3_color")

    # Angle theta and Chord
    d.text("θ", ox + 40, oy - 22, anchor="center", size="label", bold=True, color="primary")
    d.line([(ox + 30, oy - 5), (ox + 26, oy - 25)], color="primary", sw="thin")

    d.line([(ux, uy), (vx, vy)], color="split_line", sw="normal", dashed=True)
    d.text("||u - v||_2", (ux + vx) // 2 + 16, (uy + vy) // 2 - 6, anchor="center", size="small", bold=True, color="split_line")
    d.text("u · v = cos(θ)", ox + 45, oy + 16, anchor="w", size="small", color="primary")

    # Equivalence Card
    d.rect(50, 275, 480, 100, fill="panel_bg", stroke="primary", sw="thin", rounded=6)
    d.text("**Monotonic Equivalence Formulation:**\n\n"
           "**||u - v||_2² = 2 - 2(u · v) = 2 - 2 cos(θ)**\n\n"
           "• As angular proximity θ → 0, cosine similarity u · v → 1.\n"
           "• Minimizing Euclidean distance directly minimizes cosine distance on normalized embeddings.",
           65, 325, anchor="w", size="small", color="text")

    # Right Sub-panel: K-means in Euclidean Space
    d.rect(565, 70, 520, 320, fill="background", stroke="primary", sw="thin", rounded=6)
    d.text("**2. K-means Euclidean Space & Objective Function**", 580, 90, anchor="w", size="label", bold=True, color="primary")

    # Cluster 1 (C_1)
    c1_x, c1_y = 670, 165
    d.ellipse(c1_x - 65, c1_y - 50, 130, 100, fill="c1_light", fill_opacity="wash", stroke="c1_color", sw="hairline", dashed=True)
    d.text("Cluster C_1", c1_x - 20, c1_y - 38, anchor="center", size="small", bold=True, color="c1_color")
    d.rect(c1_x - 12, c1_y - 12, 24, 24, label="**μ_1**", fill="c1_color", stroke="primary", sw="normal", rounded=True, color="background", size="small")

    pts_c1 = [(c1_x - 40, c1_y - 25), (c1_x + 35, c1_y - 20), (c1_x - 25, c1_y + 30), (c1_x + 30, c1_y + 25)]
    for px, py in pts_c1:
        d.circle(px, py, 3, fill="c1_color", stroke="primary")
        d.line([(c1_x, c1_y), (px, py)], color="dist_line", sw="hairline", dashed=True)
    d.text("(x - μ_1)", c1_x - 24, c1_y - 10, anchor="center", size="small", italic=True, color="dist_line")

    # Cluster 2 (C_2)
    c2_x, c2_y = 940, 165
    d.ellipse(c2_x - 65, c2_y - 50, 130, 100, fill="c2_light", fill_opacity="wash", stroke="c2_color", sw="hairline", dashed=True)
    d.text("Cluster C_2", c2_x + 20, c2_y - 38, anchor="center", size="small", bold=True, color="c2_color")
    d.rect(c2_x - 12, c2_y - 12, 24, 24, label="**μ_2**", fill="c2_color", stroke="primary", sw="normal", rounded=True, color="background", size="small")

    pts_c2 = [(c2_x - 35, c2_y - 25), (c2_x + 40, c2_y - 18), (c2_x - 30, c2_y + 28), (c2_x + 30, c2_y + 30)]
    for px, py in pts_c2:
        d.circle(px, py, 3, fill="c2_color", stroke="primary")
        d.line([(c2_x, c2_y), (px, py)], color="dist_line", sw="hairline", dashed=True)
    d.text("(x - μ_2)", c2_x + 24, c2_y + 12, anchor="center", size="small", italic=True, color="dist_line")

    # WCSS Objective Card
    d.rect(580, 275, 490, 100, fill="panel_bg", stroke="primary", sw="thin", rounded=6)
    d.text("**K-means Minimization Objective (Eq. 12 & 13):**\n\n"
           "**WCSS = SSE = ∑_{i=1}^k ∑_{x ∈ C_i} (x - μ_i)²**\n\n"
           "• Evaluates each embedding **x** against cluster centroid **μ_i**.\n"
           "• Output partition: **C = {c_1, c_2, ..., c_k} = K-means[E(x), k]**.",
           595, 325, anchor="w", size="small", color="text")


def v2(d):
    """v2: Alternative Non-Euclidean Clustering: PDDP Divisive Hyperplane vs. HDBSCAN Density Cores & Noise."""
    d.rect(20, 15, 1080, 390, fill="panel_bg", stroke="panel_border", sw="thin", rounded=8)
    d.text("Non-Euclidean Clustering: PDDP Divisive Hyperplane vs. HDBSCAN Density Cores",
           35, 30, anchor="w", size="heading", bold=True, color="primary")
    d.text("Eigenvector SVD variance splitting (deterministic binary trees) vs. hierarchical density reachability with outlier noise segregation",
           35, 48, anchor="w", size="label", italic=True, color="neutral")

    # Left: PDDP
    d.rect(35, 70, 510, 320, fill="background", stroke="eigenvector", sw="thin", rounded=6)
    d.rect(35, 70, 510, 30, "**PDDP: Principal Direction Divisive Clustering** (Boley, 1998)", fill="eigenvector", stroke="eigenvector", color="background", rounded=6, size="label")

    pddp_ox, pddp_oy = 290, 190
    pts_pddp = [
        (-50, -20), (-35, -12), (-20, -5), (-10, -2), (0, 0),
        (15, 5), (30, 10), (48, 18), (-40, -5), (35, 5),
        (-25, -25), (25, 22), (-15, 10), (10, -10)
    ]
    for dx, dy in pts_pddp:
        d.circle(pddp_ox + dx, pddp_oy + dy, 3, fill="neutral", stroke="text")

    # Primary Eigenvector v_1
    d.arrow([(pddp_ox - 75, pddp_oy - 28), (pddp_ox + 75, pddp_oy + 28)], color="eigenvector", sw="thick")
    d.text("v_1 (Primary Eigenvector)", pddp_ox + 40, pddp_oy + 42, anchor="center", size="small", bold=True, color="eigenvector")

    # Splitting Hyperplane
    d.line([(pddp_ox - 22, pddp_oy + 55), (pddp_ox + 22, pddp_oy - 55)], color="split_line", sw="thick", dashed=True)
    d.text("SVD Splitting Hyperplane", pddp_ox + 35, pddp_oy - 50, anchor="w", size="small", bold=True, color="split_line")

    d.rect(50, 280, 480, 95, fill="panel_bg", stroke="panel_border", sw="thin", rounded=4)
    d.text("• **Mechanism:** Iteratively splits clusters along primary eigenvector of variance via SVD.\n"
           "• **Tree Structure:** Creates deterministic binary trees (Boley, 1998; Theocharopoulos et al., 2025).\n"
           "• **Geometry:** Divisive hyperplane partitioning rather than spherical Euclidean centroids.",
           65, 325, anchor="w", size="small", color="text")

    # Right: HDBSCAN
    d.rect(565, 70, 520, 320, fill="background", stroke="c3_color", sw="thin", rounded=6)
    d.rect(565, 70, 520, 30, "**HDBSCAN: Hierarchical Density-Based Clustering** (Campello et al., 2013)", fill="c3_color", stroke="c3_color", color="background", rounded=6, size="label")

    # Dense core 1
    hdb_cx, hdb_cy = 680, 185
    d.ellipse(hdb_cx - 50, hdb_cy - 40, 100, 80, fill="c3_light", fill_opacity="soft", stroke="c3_color", sw="thin")
    d.text("Dense Core 1", hdb_cx, hdb_cy, anchor="center", size="small", bold=True, color="c3_color")
    for dx, dy in [(-25, -10), (-10, 15), (15, -15), (20, 10), (0, -5), (-15, -20), (5, 20)]:
        d.circle(hdb_cx + dx, hdb_cy + dy, 3, fill="c3_color", stroke="primary")

    # Dense core 2
    hdb_c2x, hdb_c2y = 860, 175
    d.ellipse(hdb_c2x - 40, hdb_c2y - 30, 80, 60, fill="c1_light", fill_opacity="soft", stroke="c1_color", sw="thin")
    d.text("Dense Core 2", hdb_c2x, hdb_c2y, anchor="center", size="small", bold=True, color="c1_color")
    for dx, dy in [(-15, -5), (10, 8), (-5, 12), (12, -8)]:
        d.circle(hdb_c2x + dx, hdb_c2y + dy, 3, fill="c1_color", stroke="primary")

    # Outliers / Noise
    outliers = [(780, 155), (800, 215), (710, 240), (620, 235), (930, 210)]
    for ox, oy in outliers:
        d.rect(ox - 5, oy - 5, 10, 10, shape="diamond", fill="noise_color", stroke="primary", sw="thin")

    d.rect(940, 140, 130, 24, fill="noise_light", stroke="noise_color", sw="hairline", rounded=4)
    d.rect(950, 147, 10, 10, shape="diamond", fill="noise_color", stroke="primary", sw="thin")
    d.text("**Outlier Noise**", 1010, 152, anchor="center", size="small", bold=True, color="noise_color")

    d.rect(580, 280, 490, 95, fill="panel_bg", stroke="panel_border", sw="thin", rounded=4)
    d.text("• **Mechanism:** Operates on cluster density across varying scales.\n"
           "• **Noise Segregation:** Explicitly segregates outliers as unassigned noise (Campello et al., 2013).\n"
           "• **Advantage:** Discovers arbitrarily shaped clusters without enforcing spherical partitions.",
           595, 325, anchor="w", size="small", color="text")


def v3(d):
    """v3: Non-Linear Manifold Reduction: High-D Embedding Manifold vs. t-SNE vs. UMAP 2D Projections."""
    d.rect(20, 15, 1100, 390, fill="panel_bg", stroke="panel_border", sw="thin", rounded=8)
    d.text("Non-Linear Manifold Reduction for Clustering: High-D Space vs. t-SNE vs. UMAP",
           35, 30, anchor="w", size="heading", bold=True, color="primary")
    d.text("Comparing local neighborhood preservation against global Riemannian geometry and topological relationships",
           35, 48, anchor="w", size="label", italic=True, color="neutral")

    # Panel 1: High-D Space
    d.rect(35, 70, 260, 315, fill="background", stroke="primary", sw="thin", rounded=6)
    d.rect(35, 70, 260, 30, "**High-Dimensional Space**", fill="primary", stroke="primary", color="background", rounded=6, size="label")

    d.text("Embedding Matrix E(x) in R^(n × d)", 165, 115, anchor="center", size="small", color="neutral")
    d.circle(165, 185, 45, fill="panel_bg", stroke="primary", sw="thin", dashed=True)
    d.text("Complex Non-linear\nManifold (d >> 2)", 165, 185, anchor="center", size="small", align="center", color="primary")
    d.text("Normalized unit length ||u||_2 = 1", 165, 255, anchor="center", size="small", color="neutral")

    d.rect(45, 290, 240, 80, fill="panel_bg", stroke="panel_border", sw="thin", rounded=4)
    d.text("• Dimensionality curse hinders direct clustering.\n"
           "• Embeddings lie on complex non-linear submanifolds.",
           55, 330, anchor="w", size="small", color="text")

    # Projection Arrows
    d.arrow([(295, 160), (335, 130)], color="neutral", sw="thick")
    d.arrow([(295, 210), (335, 240)], color="secondary", sw="thick")
    d.text("t-SNE", 315, 135, anchor="center", size="small", bold=True, color="neutral")
    d.text("UMAP", 315, 235, anchor="center", size="small", bold=True, color="secondary")

    # Panel 2: t-SNE 2D Projection
    d.rect(345, 70, 370, 315, fill="background", stroke="neutral", sw="thin", rounded=6)
    d.rect(345, 70, 370, 30, "**t-SNE 2D Projection** (van der Maaten, 2008)", fill="neutral", stroke="neutral", color="background", rounded=6, size="label")

    d.text("Preserves local neighborhood probabilities in 2D", 530, 115, anchor="center", size="small", color="neutral")

    tsne_cx1, tsne_cy1 = 415, 175
    tsne_cx2, tsne_cy2 = 505, 215
    tsne_cx3, tsne_cy3 = 625, 165

    for cx, cy, col in [(tsne_cx1, tsne_cy1, "c1_color"), (tsne_cx2, tsne_cy2, "c2_color"), (tsne_cx3, tsne_cy3, "c3_color")]:
        d.circle(cx, cy, 18, fill=col, fill_opacity="wash", stroke=col, sw="hairline")
        for dx, dy in [(-8, -4), (6, -6), (-4, 7), (8, 5), (0, 0)]:
            d.circle(cx + dx, cy + dy, 3, fill=col, stroke=col)

    d.line([(tsne_cx1, tsne_cy1), (tsne_cx2, tsne_cy2)], color="split_line", sw="thin", dashed=True)
    d.line([(tsne_cx2, tsne_cy2), (tsne_cx3, tsne_cy3)], color="split_line", sw="thin", dashed=True)
    d.text("Distances distorted", 520, 180, anchor="center", size="small", color="split_line")

    d.rect(355, 290, 350, 80, fill="panel_bg", stroke="panel_border", sw="thin", rounded=4)
    d.text("• **Strength:** Exceptional for 2D visual cluster separation.\n"
           "• **Limitation:** Preserves neither global geometry nor distance scales.\n"
           "• **Scale:** Slow scaling to large document corpora.",
           365, 330, anchor="w", size="small", color="text")

    # Panel 3: UMAP 2D Projection
    d.rect(735, 70, 370, 315, fill="background", stroke="secondary", sw="thin", rounded=6)
    d.rect(735, 70, 370, 30, "**UMAP 2D Projection** (McInnes et al., 2018)", fill="secondary", stroke="secondary", color="background", rounded=6, size="label")

    d.text("Riemannian geometry & algebraic topology", 920, 115, anchor="center", size="small", color="neutral")

    umap_cx1, umap_cy1 = 805, 175
    umap_cx2, umap_cy2 = 890, 215
    umap_cx3, umap_cy3 = 1015, 165

    for cx, cy, col in [(umap_cx1, umap_cy1, "c1_color"), (umap_cx2, umap_cy2, "c2_color"), (umap_cx3, umap_cy3, "c3_color")]:
        d.circle(cx, cy, 18, fill=col, fill_opacity="wash", stroke=col, sw="hairline")
        for dx, dy in [(-8, -4), (6, -6), (-4, 7), (8, 5), (0, 0)]:
            d.circle(cx + dx, cy + dy, 3, fill=col, stroke=col)

    d.line([(umap_cx1, umap_cy1), (umap_cx2, umap_cy2)], color="c3_color", sw="normal")
    d.line([(umap_cx2, umap_cy2), (umap_cx3, umap_cy3)], color="c3_color", sw="normal")
    d.text("Global topology preserved", 910, 180, anchor="center", size="small", bold=True, color="c3_color")

    d.rect(745, 290, 350, 80, fill="panel_bg", stroke="panel_border", sw="thin", rounded=4)
    d.text("• **Strength:** Preserves both local clustering and global relationships.\n"
           "• **Theoretical Basis:** Grounded in Riemannian manifold geometry.\n"
           "• **Efficiency:** Scales efficiently to large document corpora.",
           755, 330, anchor="w", size="small", color="text")


INFERRED = [
    "v1: 2D coordinate frame and unit circle arc are visual geometric projections of high-dimensional unit hyperspheres",
    "v2: synthetic 2D point distributions and splitting hyperplanes illustrate SVD divisive variance and density cores",
    "v3: Swiss roll manifold and 3-cluster projections illustrate topological preservation vs distortion properties",
]

LINT_IGNORE = ["near-miss", "uneven gaps"]

ALLOWED_TERMS = [
    "unit", "circle", "chord", "cosine", "equivalence", "formulation", "proximity", "directly",
    "partition", "divisive", "hyperplane", "structure", "creates", "partitioning", "rather",
    "spherical", "reachability", "discovers", "arbitrarily", "shaped", "enforcing", "partitions",
    "strength", "limitation", "efficiency", "theoretical", "submanifolds", "curse", "hinders",
    "direct", "distorted", "separation", "slow", "scaling", "large", "basis", "grounded", "scales",
    "angular", "demonstrating", "equations", "output", "similarity", "advantage", "core", "cores",
    "dense", "mechanism", "splitting", "varying", "without", "comparing", "complex", "dimensional",
    "dimensionality", "document", "high", "lie", "matrix"
]

VARIANTS = [
    dict(key="v1", name="metric_geometry_clusters", size=(1120, 420), build=v1,
         about="Continuous 2D metric space: unit circle arc, cosine-Euclidean chord equivalence, and K-means centroid attraction.",
         caption="Metric space geometry: normalized transformer embeddings exhibit monotonic equivalence between Euclidean chord distance and cosine distance, while K-means minimizes centroid WCSS/SSE."),
    dict(key="v2", name="divisive_density_clustering", size=(1120, 420), build=v2,
         about="Alternative non-Euclidean clustering: PDDP SVD primary eigenvector splitting vs. HDBSCAN density cores and outlier noise.",
         caption="Non-Euclidean clustering methods: PDDP deterministically splits along principal eigenvectors of variance, whereas HDBSCAN clusters along density reachability and segregates outlier noise."),
    dict(key="v3", name="manifold_projection_spaces", size=(1140, 420), build=v3,
         about="Non-linear manifold reduction: High-D space compared to t-SNE and UMAP 2D projections.",
         caption="Manifold reduction for clustering: High-dimensional embeddings projected into 2D via t-SNE (local neighborhoods only) versus UMAP (preserving both local clustering and global Riemannian topology)."),
]
'''

# ================================================================================================
FILES['examples/F_metric_manifold_geometry/passage.md'] = r'''# Passage: Metric Distance, Clustering Objectives, and Manifold Projection

When transformer embeddings are normalized to unit length (|u|_2=1) squared Euclidean distance is monotonically related to cosine distance: |u-v|_2^2=2-2(u⋅v). K-means in particular operates in the Euclidean space, with an objective functions of minimizing within-cluster sum of squares (WCSS), also known as sum of square error (SSE):

$$\text{WCSS} = \text{SSE} = \sum_{i=1}^k \sum_{x \in C_i} (x - \mu_i)^2 \quad (12)$$

where x is each embedding evaluated against the centroid embedding μ for each cluster C_i it belongs to, such that:

$$C = \{c_1, c_2, \dots, c_k\} = \text{K-means}[E(x), k] \quad (13)$$

Other clustering methods are not inherently Euclidean-based, including principal direction divisive clustering (PDDP) and hierarchal density-based spatial clustering of applications with noise (HDBSCAN). PDDP iteratively splits clusters along their primary eigenvector of variance via singular value decomposition, creating deterministic binary trees (Boley, 1998; Theocharopoulos et al., 2025). Conversely, HDBSCAN operates on cluster density, explicitly segregating outliers as unassigned noise (Campello et al., 2013).
Effective clustering frequently benefits from non-linear manifold reduction, which can be achieved through t-distributed Stochastic Neighborhood Embeddings (t-SNE) or Uniform Manifold Approximation and Projection (UMAP). t-SNE preserves local neighborhood probabilities, exceptional for 2D visualization but preserves neither global geometry nor distance scales (van der Maaten & Hinton, 2008). UMAP is grounded in Riemannian geometry and algebraic topology, preserves both local clustering and global inter-cluster relationships while scaling efficiently to large corpora (McInnes et al., 2018).
'''

# ================================================================================================
FILES['examples/F_metric_manifold_geometry/theme.yaml'] = r'''colors:
  primary: "#1f497d"
  secondary: "#2563eb"
  neutral: "#64748b"
  text: "#0f172a"
  background: "#ffffff"
  
  # Panels
  panel_bg: "#f8fafc"
  panel_border: "#cbd5e1"
  panel_header: "#1e293b"
  
  # Geometric Clusters
  c1_color: "#1d4ed8"
  c1_light: "#dbeafe"
  c2_color: "#7c3aed"
  c2_light: "#ede9fe"
  c3_color: "#059669"
  c3_light: "#d1fae5"
  
  # Metrics & Outliers
  eigenvector: "#ea580c"
  split_line: "#b91c1c"
  noise_color: "#dc2626"
  noise_light: "#fee2e2"
  dist_line: "#475569"
  unit_circle: "#94a3b8"

fonts:
  sans:  { family: "Helvetica" }
  serif: { family: "Times New Roman" }
  mono:  { family: "Courier New" }
default_font: sans

sizes:
  title: 17
  heading: 13
  subheading: 11
  body: 10
  label: 9
  small: 8
  caption: 9.5
  eq_large: 16
  eq_term: 14
  eq_small: 12

line_height: 1.25

strokes:
  hairline: 0.75
  thin: 1
  normal: 1.5
  thick: 2
  heavy: 3

opacity:
  wash: 10
  tint: 25
  soft: 45
  faded: 35

shape:
  corner_radius: 6
'''

# ================================================================================================
FILES['examples/L_screening/build.py'] = r'''"""Prototypes for passage L (study selection, as in every systematic review). Run: python ../../scripts/prototype.py .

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
'''

# ================================================================================================
FILES['examples/L_screening/passage.md'] = r'''# Study selection — does music help people sleep? (invented numbers)

The search of four databases returned 1,284 records. After removing 312 duplicates, two readers screened the titles and abstracts of 972 records
and excluded 821. They read the remaining 151 reports in full and excluded 109 of them: 48 studied the wrong people, 37 had no control group and
24 reported no sleep data. The review includes 42 trials.
'''

# ================================================================================================
FILES['examples/L_screening/theme.yaml'] = r'''# Theme of this example: tidytools, with two pale fills.
# Ink carries the message, one accent per tool, amber marks the one thing to look at.
# 780-px canvas = 6.5 in, like print_780. The same colours drive the logos (tools/brand.py) and the videos.
colors:
  primary: "#16263f"      # ink: text on paper, main shapes
  secondary: "#2f6fd0"    # tidyfigs blue: second category, highlights
  neutral: "#8a94a3"      # context, frames, muted notes
  text: "#16263f"
  background: "#ffffff"
  paper: "#f7f5f0"        # warm panel background
  figs: "#2f6fd0"
  clips: "#de5b3a"
  algos: "#12907a"
  drafts: "#7556c9"
  amber: "#eda323"        # one highlight per figure
fonts:
  sans:  { family: "Helvetica" }
  serif: { family: "Times New Roman" }
  mono:  { family: "Courier New" }
default_font: sans
sizes: { kpi: 30, title: 22, heading: 18, body: 16, label: 15, small: 13, equation: 24, eq_term: 18, eq_small: 15 }
line_height: 1.2
strokes: { hairline: 0.75, thin: 1, normal: 1.5, thick: 2.25, heavy: 3.5 }
opacity: { wash: 9, tint: 18, soft: 35, strong: 60 }
shape:   { corner_radius: 10, shadow: false }
spacing: { padding: 12, gap: 24 }
'''


LIBS = {"drawio_kit", "figlib", "drawio_doc", "faithful"}
TOOLS = sorted(p[len("scripts/"):-3] for p in FILES if p.startswith("scripts/") and p.endswith(".py"))


def _digest():
    h = hashlib.sha1()
    for k in sorted(FILES):
        h.update(k.encode()); h.update(FILES[k].encode("utf-8"))
    return h.hexdigest()[:10]


def unpack(dest, force=False, quiet=False):
    """Write every bundled file under dest/. Existing files are kept unless force=True."""
    dest = os.path.abspath(dest)
    written = 0
    for rel, text in FILES.items():
        p = os.path.join(dest, *rel.split("/"))
        if os.path.exists(p) and not force:
            continue
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        written += 1
    with open(os.path.join(dest, ".toolkit_version"), "w") as f:
        f.write(f"{VERSION}-{_digest()}\n")
    if not quiet:
        print(f"unpacked {written} file(s) to {dest}  (skill root: scripts/ assets/ examples/)")
    return dest


def home():
    """Unpacked copy used by the dispatcher (created on first use)."""
    tag = f"{VERSION}-{_digest()}"
    cands = [os.environ.get("DRAWIO_TOOLKIT_HOME"),
             os.path.join(os.path.expanduser("~"), ".cache", "drawio_toolkit", tag),
             os.path.join(tempfile.gettempdir(), "drawio_toolkit", tag)]
    for c in cands:
        if not c:
            continue
        marker = os.path.join(c, ".toolkit_version")
        try:
            if os.path.exists(marker) and open(marker).read().strip() == tag:
                return c
            os.makedirs(c, exist_ok=True)
            return unpack(c, force=True, quiet=True)
        except OSError:
            continue
    raise SystemExit("drawio_toolkit: no writable location to unpack to (set DRAWIO_TOOLKIT_HOME)")


def setup():
    """Unpack (if needed) and put scripts/ on sys.path. Returns the scripts directory."""
    s = os.path.join(home(), "scripts")
    if s not in sys.path:
        sys.path.insert(0, s)
    return s


def main(argv):
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(__doc__); return 0
    cmd, rest = argv[0], argv[1:]
    if cmd == "unpack":
        force = "--force" in rest
        dirs = [a for a in rest if not a.startswith("--")]
        unpack(dirs[0] if dirs else "tidyfigs", force=force); return 0
    if cmd == "path":
        print(os.path.join(home(), "scripts")); return 0
    if cmd == "list":
        print("tools:", " ".join(t for t in TOOLS if t not in LIBS))
        print("libraries:", " ".join(sorted(LIBS)))
        print("files:"); [print("  " + k) for k in FILES]; return 0
    tool = cmd[:-3] if cmd.endswith(".py") else cmd
    if tool not in TOOLS:
        print(f"unknown tool '{cmd}'. Tools: {', '.join(TOOLS)}", file=sys.stderr); return 2
    script = os.path.join(home(), "scripts", tool + ".py")
    return subprocess.call([sys.executable, script] + rest)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
