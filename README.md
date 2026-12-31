<p align="center"><img src="docs/brand/tidyfigs-banner.png" width="820" alt="tidyfigs: editable, publication-grade figures"></p>

<p align="center">
<a href="https://github.com/anatems1/tidyfigs/actions/workflows/ci.yml"><img src="https://github.com/anatems1/tidyfigs/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
<img src="https://img.shields.io/badge/python-3.9%2B-2f6fd0" alt="Python 3.9+">
<a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-16263f" alt="MIT license"></a>
</p>

<p align="center"><b>Tell Claude what your figure should say. Get a real draw.io file, not a picture.</b></p>

<p align="center">
  <img src="docs/images/hero.png" width="760" alt="Flatten the curve: two infection trees, two epidemic curves against what clinics can handle, and two groups of fifty people">
</p>
<p align="center"><em>One <a href="src/examples/I_flatten_the_curve.py">short script</a>. The curves, the trees and the people are computed from a small epidemic model, and every shape can be clicked and changed in draw.io.</em></p>

Image generators give you pixels. tidyfigs gives you boxes, arrows, text, equations and pictograms that stay **editable** in [draw.io](https://www.drawio.com) (free), print sharply at any size, and can be restyled all at once. It works as a [skill](https://docs.claude.com/en/docs/agents-and-tools/agent-skills/overview) for Claude and as a plain Python toolkit.

## Three ways to start

### 1 · From a picture

Only have a screenshot of that old diagram? It is rebuilt with real shapes, attached arrows and real text.

<p align="center"><img src="docs/images/mode-image.png" width="820" alt="A blurry JPEG of a coffee flow chart next to the same chart rebuilt as sharp, editable shapes"></p>

> Convert `coffee.jpg` into an editable draw.io file.

### 2 · From your words

Paste a paragraph. You get three figures that differ in *structure*, not just in color, and pick one. Labels and numbers are checked against your text, and anything that was interpreted is listed.

<p align="center"><img src="docs/images/mode-text.png" width="820" alt="One paragraph about a literature review drawn as a flow chart, a funnel and a field of 1,284 dots"></p>

> Here is a paragraph from my review. Make me a figure for it.

<sub>The review and its numbers are invented for this example.</sub>

### 3 · From a diagram that has seen better days

Your `.drawio` file is cleaned up for the page it will be printed on: one font, a few sizes, one palette, arrows that really touch their boxes.

<p align="center"><img src="docs/images/mode-enhance.png" width="820" alt="A messy peer-review flow chart before and after the automatic clean-up"></p>

> Get `peer_review.drawio` ready for a two-column journal.

## Quick start

**With Claude Code**

```bash
git clone https://github.com/anatems1/tidyfigs
cd tidyfigs
pip install -r requirements.txt
mkdir -p ~/.claude/skills
cp -r skills/tidyfigs ~/.claude/skills/
```

Start Claude Code in any folder and ask for a figure, as in the quotes above.

**With the Claude apps:** run `python tools/package_skill.py` and upload `dist/tidyfigs.zip` under *Skills* in the settings. Code execution must be on.

**Without Claude:** save this as `hello.py` in the cloned folder and run `python hello.py`.

```python
import sys; sys.path.insert(0, "skills/tidyfigs")
import drawio_toolkit; drawio_toolkit.setup()
from drawio_kit import Diagram

d = Diagram(560, 150)
d.pictogram("coffee", 90, 50, 56, color="primary")
d.text("**coffee**", 90, 100)
d.pictogram("lightbulb", 280, 50, 56, color="secondary")
d.text("**ideas**", 280, 100)
d.pictogram("rocket", 470, 50, 56, color="primary")
d.text("**results**", 470, 100)
d.edge([(140, 50), (230, 50)], sw="thick")
d.edge([(330, 50), (420, 50)], sw="thick")
d.save("hello.drawio")
```

Open `hello.drawio` in draw.io, or make a picture of it:

```bash
python skills/tidyfigs/drawio_toolkit.py render_preview hello.drawio -o hello.png
```

## What it can draw

| | |
|:---:|:---:|
| <img src="docs/images/water-cycle.png" alt="Landscape with sea, clouds, mountain, river and ground water explaining the water cycle"> | <img src="docs/images/attention.png" alt="How a language model finds out what the word it refers to, with arcs, a heat map and the equation"> |
| **Illustrations.** A whole landscape in native shapes: [`J_water_cycle.py`](src/examples/J_water_cycle.py) | **Explainers with real math.** Weights computed, equation in LaTeX: [`K_attention.py`](src/examples/K_attention.py) |

**293 pictograms** in one style, as native shapes: change color, line width or size with a click. `d.pictogram("dna", x, y, 48)`

<p align="center"><img src="docs/images/pictograms.png" width="820" alt="56 of the pictograms, from heart and microscope to bridge"></p>

**One script, any look.** Colors, text sizes and line widths are *roles* in a small theme file. Swap the theme and the whole figure follows.

<p align="center"><img src="docs/images/themes.png" width="820" alt="The coffee chart in four themes: tidytools, navy, Okabe-Ito and grayscale"></p>

Also in the box: flow charts, swimlanes, tables, timelines, cycles, matrices, bar and dot charts, scatter plots, 3-D surfaces, annotated equations, and size presets for IEEE, Elsevier, Springer, theses and slides. All examples are in [`src/examples`](src/examples).

## Why you can trust the figure

- **It is checked before you see it.** A linter finds overlaps, text that does not fit, stray colors and loose arrows.
- **It says what you said.** In text mode every label and number is compared with your passage.
- **It is measured at print size.** Text that would be too small on paper is reported.
- **It can be rebuilt.** The Python script is the source; your later edits in draw.io are detected and kept.

## Command line

Everything Claude does is a normal command. Each one explains itself with `--help`.

```bash
python skills/tidyfigs/drawio_toolkit.py list                     # all tools and examples
python skills/tidyfigs/drawio_toolkit.py unpack my_figures        # as normal files
python my_figures/examples/J_water_cycle.py --out water.drawio    # build an example
```

| You have | Commands, in order |
|---|---|
| a picture | `new_build` → edit `build.py` → `iterate` |
| a text | `new_figures` → edit `build.py` → `prototype` → `finalize` |
| a `.drawio` | `start_enhance` → `brief` → `enhance` → `report` |
| any figure | `render_preview`, `lint_drawio`, `contact_sheet`, `pictograms`, `repair_drawio` |

Optional helpers: the [draw.io desktop app](https://github.com/jgraph/drawio-desktop/releases) for exact previews and PDF/SVG export, `pip install -r requirements-optional.txt` plus Tesseract for reading text in pictures.

## Documentation

| | |
|---|---|
| [`SKILL.md`](skills/tidyfigs/SKILL.md) | the workflow Claude follows |
| [`REFERENCE.md`](skills/tidyfigs/REFERENCE.md) | the full API, figure catalog, style guide, troubleshooting |
| [`EXAMPLES.md`](skills/tidyfigs/EXAMPLES.md) | what each example shows, and patterns worth copying |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) · [`CHANGELOG.md`](CHANGELOG.md) | how to work on it, what changed |

The readable code is in `src/`; `skills/tidyfigs/drawio_toolkit.py` is generated from it, so that the skill is just four files. The pictures on this page are made from the examples by `python tools/make_docs_images.py`.

## Good to know

- Photos and logos stay pictures; only diagrams are rebuilt as shapes.
- The check in text mode compares words and numbers. Whether an arrow points the right way is for you to read.
- The built-in preview is close to draw.io, not identical. With the desktop app installed you get the exact picture (`--engine drawio`).
- Venue presets are typical values; check your journal's guide.

## The tidytools family

| | Tool | Makes |
|:---:|---|---|
| <img src="docs/brand/tidyfigs-logo.svg" width="36" alt=""> | **tidyfigs** | editable figures |
| <img src="docs/brand/tidyclips-logo.svg" width="36" alt=""> | [**tidyclips**](https://github.com/anatems1/tidyclips) | narrated explainer videos |
| <img src="docs/brand/tidyalgos-logo.svg" width="36" alt=""> | [**tidyalgos**](https://github.com/anatems1/tidyalgos) | experiments that find the better algorithm |
| <img src="docs/brand/tidydrafts-logo.svg" width="36" alt=""> | [**tidydrafts**](https://github.com/anatems1/tidydrafts) | sourced, checked documents |

One idea in all four: the script is the source, everything it makes can be edited, and every number can be traced.

## License

[MIT](LICENSE). Most pictograms are [Lucide](https://lucide.dev) icons (ISC license); the rest were drawn for this project.
