"""
Smoke tests: the shipped bundle is in sync with src/, unpacks, and its core tools run end to end.
Run:  pytest -q
"""
import os
import shutil
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUNDLE = os.path.join(ROOT, "skills", "tidyfigs", "drawio_toolkit.py")
sys.path.insert(0, os.path.join(ROOT, "tools"))


@pytest.fixture(scope="session")
def env(tmp_path_factory):
    e = dict(os.environ)
    e["DRAWIO_TOOLKIT_HOME"] = str(tmp_path_factory.mktemp("toolkit_home"))  # keep ~/.cache clean
    e["MPLBACKEND"] = "Agg"
    return e


def T(env, *args, cwd=None, check=True):
    r = subprocess.run([sys.executable, BUNDLE, *map(str, args)], cwd=cwd, env=env,
                       capture_output=True, text=True, timeout=600)
    if check and r.returncode != 0:
        raise AssertionError(f"T {' '.join(map(str, args))} failed ({r.returncode}):\n{r.stdout}\n{r.stderr}")
    return r


def test_bundle_in_sync_with_src():
    import build_bundle
    with open(BUNDLE, encoding="utf-8") as f:
        assert f.read() == build_bundle.build(), "run: python tools/build_bundle.py"


def test_list_tools(env):
    out = T(env, "list").stdout
    for tool in ("new_build", "prototype", "start_enhance", "lint_drawio", "render_preview"):
        assert tool in out


def test_unpack(env, tmp_path):
    T(env, "unpack", tmp_path / "fw")
    for rel in ("scripts/drawio_kit.py", "assets/theme.yaml", "examples/A_methods_pipeline/build.py"):
        assert (tmp_path / "fw" / rel).exists()


def test_image_mode_example_builds_lints_renders(env, tmp_path):
    T(env, "unpack", tmp_path / "fw")
    out = tmp_path / "01.drawio"
    subprocess.run([sys.executable, tmp_path / "fw" / "examples" / "01_two_panel_simple.py", "--out", out],
                   env=env, check=True, capture_output=True)
    assert out.exists()
    lint = T(env, "lint_drawio", out)                    # exit 1 only on errors
    assert "0 errors" in lint.stdout
    T(env, "render_preview", out, "-o", tmp_path / "01.png")
    assert (tmp_path / "01.png").stat().st_size > 10_000


def test_text_mode_prototype_and_finalize(env, tmp_path):
    T(env, "unpack", tmp_path / "fw")
    passage = tmp_path / "A"
    shutil.copytree(tmp_path / "fw" / "examples" / "A_methods_pipeline", passage)
    T(env, "prototype", passage, "--note", "ci")
    assert (passage / "prototypes.png").exists()
    T(env, "finalize", passage, "--pick", "v1", "--name", "rag_pipeline")
    assert (passage / "rag_pipeline.drawio").exists()


def test_enhance_mode_starts(env, tmp_path):
    T(env, "unpack", tmp_path / "fw")
    fig = tmp_path / "fig.drawio"
    subprocess.run([sys.executable, tmp_path / "fw" / "examples" / "03_vector_space_plot.py", "--out", fig],
                   env=env, check=True, capture_output=True)
    T(env, "start_enhance", fig)
    work = tmp_path / "fig_enhance_work"
    assert (work / "brief.yaml").exists() and (work / "questions.md").exists()


def test_pictograms_are_native_and_render(env, tmp_path):
    assert "leak" in T(env, "pictograms", "search", "joint").stdout
    T(env, "pictograms", "sheet", tmp_path / "s.svg", "beam", "bridge")
    assert (tmp_path / "s.svg").read_text(encoding="utf-8").count("<g ") == 2
    T(env, "unpack", tmp_path / "fw")
    out = tmp_path / "H.drawio"
    subprocess.run([sys.executable, tmp_path / "fw" / "examples" / "H_pictogram_explainer.py", "--out", out],
                   env=env, check=True, capture_output=True)
    xml = out.read_text(encoding="utf-8")
    assert xml.count("shape=stencil(") == 12 and "Cosine similarity 1.00" in xml
    lint = T(env, "lint_drawio", out, "--theme", tmp_path / "fw" / "assets" / "themes" / "tidytools.yaml").stdout
    assert "0 errors" in lint and "'pictogram': 12" in lint
    T(env, "render_preview", out, "-o", tmp_path / "H.png")


def test_every_pictogram_path_is_simple():
    """Consumers (video, plots) read only absolute M, L, C, Z; a stencil gives back what went in."""
    import re
    sys.path.insert(0, os.path.join(ROOT, "src", "scripts"))
    import pictograms as P
    for n, p in P.load().items():
        assert p["d"] and all(re.fullmatch(r"[MLCZ0-9 .\-]+", d) for d in p["d"]), n
        paths, size = P.read_stencil(P.stencil(n))
        assert len(paths) == len(p["d"]) and size == (24.0, 24.0), n


@pytest.mark.parametrize("name", ["05_blurry_jpeg", "I_flatten_the_curve", "J_water_cycle", "K_attention"])
def test_showcase_examples_build_without_errors(env, tmp_path, name):
    ex = os.path.join(ROOT, "src", "examples", name + ".py")
    out = tmp_path / (name + ".drawio")
    subprocess.run([sys.executable, ex, "--out", out], env=env, check=True, capture_output=True)
    assert "0 errors" in T(env, "lint_drawio", out).stdout


def test_flowchart_cleanup_attaches_every_arrow(env, tmp_path):
    sys.path.insert(0, os.path.join(ROOT, "src", "scripts"))
    from drawio_doc import Doc
    src, out = tmp_path / "m.drawio", tmp_path / "clean.drawio"
    subprocess.run([sys.executable, os.path.join(ROOT, "src", "examples", "M_messy_flowchart.py"), "--out", src], env=env, check=True, capture_output=True)
    T(env, "enhance", src, "-o", out, "--theme", os.path.join(ROOT, "src", "assets", "themes", "tidytools.yaml"), "--all", "--to-theme", "--flowchart")
    before, after = Doc.load(str(src)), Doc.load(str(out))
    assert not any(e.el.get("source") for e in before.edges())
    assert len(after.edges()) == 7 and all(e.el.get("source") and e.el.get("target") for e in after.edges())
    assert [v.plain for v in before.vertices()] == [v.plain for v in after.vertices()]
    top = {v.plain: v.abs_geo()[1] + v.abs_geo()[3] / 2 for v in after.vertices() if not v.is_text}
    assert len({round(top[t], 1) for t in ("Submit paper", "Editor reads it", "Two reviewers", "Good enough?", "Publish!")}) == 1
