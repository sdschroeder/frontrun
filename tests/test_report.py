"""Tests for frontrun_core/report.py -- the designed-report renderer.

Deterministic, NO live API, NO browser. These prove:
  * the shared brief model is built from the gated intel + signals (numbers) plus
    the gate-enforced prose (cards / run-this-week), never by mining the markdown
    for numbers.
  * the renderer produces executive-brief.html + the expected social/*.png with
    no browser (zero-dep baseline: matplotlib + PIL only).
  * the at-a-glance stat counts match the signals.
  * the conditional diffusion-gap timeline appears ONLY when a frontrun term
    cleared the gate (and refuses to fabricate one otherwise).
  * the validator's HTML cross-checks fail a forged demand number and a fabricated
    quote, and pass a clean render.
"""
import importlib.util
import json
import os
import re

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FASTEX = os.path.join(ROOT, "examples", "sample-run-fast")


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, rel))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


sm = _load("stage_map", "frontrun_core/stage_map.py")
report = _load("report", "frontrun_core/report.py")
validate = _load("validate_run", "scripts/validate_run.py")


def _build_model_for(run_dir, *, brand="test brand"):
    signals = json.load(open(os.path.join(run_dir, "movement-signals.json")))["signals"]
    cards = json.load(open(os.path.join(run_dir, "02-evidence-cards.json")))
    cards_by_id = {c["evidence_id"]: c for c in cards}
    md = open(os.path.join(run_dir, "executive-brief.md")).read()
    ex_body = report._section_body(md, report._EXPOSED_RE)
    exposed_ids = set(re.findall(r"ev_\d{3,}", ex_body))
    raw_pool = []
    rp = os.path.join(run_dir, "raw-pool.jsonl")
    if os.path.isfile(rp):
        for ln in open(rp):
            ln = ln.strip()
            if ln:
                raw_pool.append(json.loads(ln))
    intel = sm.build_intelligence(signals, cards, exposed_ids,
                                  raw_pool=raw_pool, objection_signals=[])
    model = report.build_brief_model(brand, "2026-06-03", intel, signals, md,
                                     exposed_ids, cards_by_id)
    return model, signals, cards_by_id


# --------------------------------------------------------------------------- #
# 1. shared model: counts come from signals
# --------------------------------------------------------------------------- #
def test_stat_counts_match_signals():
    model, signals, _ = _build_model_for(FASTEX)
    stats = model["stats"]
    assert stats["n_angles"] == sum(1 for s in signals if isinstance(s, dict))
    expect = {"rising": 0, "mature": 0, "declining": 0, "pre_wave": 0}
    for s in signals:
        sc = (s.get("search_classification") or "unknown").strip().lower()
        if sc in expect:
            expect[sc] += 1
    assert stats["rising"] == expect["rising"]
    assert stats["mature"] == expect["mature"]
    assert stats["declining"] == expect["declining"]


def test_stage_rows_numbers_trace_to_signals():
    model, signals, _ = _build_model_for(FASTEX)
    sig_by_key = {s["concept_key"]: s for s in signals}
    for row in model["stage_rows"]:
        s = sig_by_key.get(row["angle"])
        assert s is not None, f"stage row angle {row['angle']} is not a signal"
        if row["has_metric"]:
            m = (s.get("search_trajectory") or {}).get("metrics") or {}
            assert row["demand_index"] == m.get("current")
            assert row["rise_ratio"] == m.get("rise_ratio")


def test_pull_quote_is_a_real_cited_verbatim():
    model, _, cards_by_id = _build_model_for(FASTEX)
    pq = model.get("pull_quote")
    if pq:  # a clean run has one; guard so the test is robust
        card = cards_by_id[pq["ev_id"]]
        # the displayed text is the card's RAW verbatim (containment by construction)
        norm = validate._normalize_quote_text
        assert norm(pq["text"]) in norm(card["verbatim"])


# --------------------------------------------------------------------------- #
# 1b. stage-map scatter + demand-bars: presentation fixes (FIX 1-4)
# --------------------------------------------------------------------------- #
def _capture_figure(render_fn, model, out_path, **kw):
    """Run a matplotlib renderer and return the Figure it drew (intercepted at
    savefig) without depending on the PNG bytes. Lets a test inspect the drawn
    texts / legend deterministically with no browser."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.figure as mfig
    captured = {}
    orig = mfig.Figure.savefig

    def grab(self, *a, **k):
        captured["fig"] = self
        return orig(self, *a, **k)

    mfig.Figure.savefig = grab
    try:
        render_fn(model, out_path, **kw)
    finally:
        mfig.Figure.savefig = orig
    return captured["fig"]


def _axes_texts(fig):
    out = []
    for ax in fig.axes:
        out.extend(t.get_text() for t in ax.texts)
    return out


def test_scatter_footer_is_honest_plotted_vs_category(tmp_path):
    """FIX 2: the scatter footer must state BOTH the plotted (actionable) count
    and the category total, never just '<category> angles' next to fewer dots."""
    model, signals, _ = _build_model_for(FASTEX)
    n_plotted = sum(1 for r in model["stage_rows"]
                    if r.get("has_metric") and r.get("demand_index") is not None)
    fig = _capture_figure(report.render_stage_map_scatter, model,
                          str(tmp_path / "stage-map.png"))
    blob = " ".join(t.get_text() for t in fig.texts)
    assert f"{n_plotted} actionable angle" in blob, blob
    assert f"{model['stats']['n_angles']} in category" in blob, blob
    # the category breakdown is preserved, not dropped.
    assert f"{model['stats']['rising']} rising" in blob
    assert f"{model['stats']['mature']} mature" in blob


def test_scatter_empty_pre_wave_lane_is_labelled(tmp_path):
    """FIX 3: when no angle sits in the pre-wave lane, a faint intentional note
    is drawn inside the band so the emptiness never reads as missing data."""
    model, _, _ = _build_model_for(FASTEX)  # mature run: no pre-wave dot
    assert model["frontrun"]["present"] is False
    lanes = {(r["stage"] or "").lower() for r in model["stage_rows"]
             if r.get("has_metric") and r.get("demand_index") is not None}
    assert "pre_wave" not in lanes, "fixture unexpectedly has a pre-wave dot"
    fig = _capture_figure(report.render_stage_map_scatter, model,
                          str(tmp_path / "stage-map.png"))
    assert any("no pre-wave call this pull" in t for t in _axes_texts(fig)), \
        "empty pre-wave lane must carry the intentional-emptiness note"


def test_scatter_no_overlapping_labels(tmp_path):
    """FIX 1: the dot labels must not overlap each other, even when 2-5 dots
    cluster at similar y-values (the magnesium-style collision case)."""
    model, _, _ = _build_model_for(FASTEX)
    fig = _capture_figure(report.render_stage_map_scatter, model,
                          str(tmp_path / "stage-map.png"))
    fig.canvas.draw()
    rend = fig.canvas.get_renderer()
    # angle labels are the multi-word, hyphenated concept keys (skip the lane
    # captions / title / footer which live in fig.texts or are short).
    boxes = []
    for ax in fig.axes:
        for t in ax.texts:
            s = t.get_text()
            if "-" in s and len(s) > 6:  # a concept-key style angle label
                boxes.append(t.get_window_extent(renderer=rend))
    assert len(boxes) >= 3, "expected several clustered angle labels to test"
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            a, b = boxes[i], boxes[j]
            overlap = not (a.x1 <= b.x0 or b.x1 <= a.x0
                           or a.y1 <= b.y0 or b.y1 <= a.y0)
            assert not overlap, "two angle labels overlap in the scatter"


def test_demand_bars_has_stage_legend(tmp_path):
    """FIX 4: the standalone demand-bars chart must carry a color legend mapping
    the bar colors to the stages that actually appear (and only those)."""
    model, _, _ = _build_model_for(FASTEX)
    present = {(b.get("search_classification") or "").lower()
               for b in model["demand_bars"]}
    fig = _capture_figure(report.render_demand_bars, model,
                          str(tmp_path / "demand-bars.png"))
    legends = [ax.get_legend() for ax in fig.axes if ax.get_legend() is not None]
    assert legends, "demand-bars must have a legend"
    labels = {t.get_text().replace("-", "_") for t in legends[0].get_texts()}
    # every present stage is in the legend; no absent stage is invented.
    assert {p for p in present if p in
            {"rising", "mature", "declining", "pre_wave"}} == labels, \
        f"legend {labels} != present stages {present}"


# --------------------------------------------------------------------------- #
# 2. renderer: produces HTML + the expected social PNGs with NO browser
# --------------------------------------------------------------------------- #
def test_render_produces_html_and_social_pngs(tmp_path):
    model, _, _ = _build_model_for(FASTEX)
    run = tmp_path / "run"
    run.mkdir()
    # NO browser: render only the zero-dep baseline (HTML + matplotlib/PIL).
    html = report.render_html(model, social_files={
        "stage_map": "social/stage-map.png",
        "demand_bars": "social/demand-bars.png",
    })
    (run / "executive-brief.html").write_text(html, encoding="utf-8")
    social = run / "social"
    social.mkdir()
    report.render_stage_map_scatter(model, str(social / "stage-map.png"))
    report.render_demand_bars(model, str(social / "demand-bars.png"))
    report.render_pull_quote_card(model, str(social / "pull-quote.png"))
    report.render_angle_tile(model, str(social / "angle-tile-1x1.png"), size=(1080, 1080))
    report.render_angle_tile(model, str(social / "angle-tile-4x5.png"), size=(1080, 1350))
    for name in ("stage-map.png", "demand-bars.png", "pull-quote.png",
                 "angle-tile-1x1.png", "angle-tile-4x5.png"):
        p = social / name
        assert p.is_file() and p.stat().st_size > 1000, f"{name} not produced"
    assert "<!doctype html>" in html.lower()
    assert "executive-brief" not in html  # it's the doc itself, not a link to a pdf


def test_no_browser_path_emits_html_and_charts(tmp_path, monkeypatch):
    """Even with playwright unavailable, render_run must still emit the HTML + the
    social charts (the zero-dep baseline) and never raise."""
    model, _, _ = _build_model_for(FASTEX)
    run = tmp_path / "run"
    run.mkdir()
    # simulate no playwright: the import inside _render_document_pdf_png will fail.
    import builtins
    real_import = builtins.__import__

    def fake_import(name, *a, **k):
        if name.startswith("playwright"):
            raise ImportError("playwright not installed (simulated)")
        return real_import(name, *a, **k)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    produced = report.render_run(model, str(run))
    assert os.path.isfile(produced["html"])
    assert "pdf" not in produced and "png" not in produced  # browser path skipped
    assert (run / "social" / "stage-map.png").is_file()
    assert (run / "social" / "demand-bars.png").is_file()


# --------------------------------------------------------------------------- #
# 3. conditional diffusion-gap timeline
# --------------------------------------------------------------------------- #
def test_diffusion_gap_skipped_on_no_frontrun(tmp_path):
    model, _, _ = _build_model_for(FASTEX)  # mature run, no frontrun
    assert model["frontrun"]["present"] is False
    run = tmp_path / "run"
    run.mkdir()
    report.render_run(model, str(run))
    assert not (run / "social" / "diffusion-gap.png").is_file(), \
        "diffusion-gap must NOT be rendered without a frontrun term"


def test_diffusion_gap_appears_with_a_frontrun():
    """A synthetic frontrun model renders the timeline; the real-data mature run
    never does. This guards both branches without fabricating a frontrun on disk."""
    model, _, _ = _build_model_for(FASTEX)
    # inject a frontrun row into a COPY of the model (in memory only).
    model["frontrun"] = {
        "present": True,
        "verdict": "spilanthol: creators minting the language now while search is flat.",
        "why": "the gate cleared an early claim.",
        "rows": [{"concept_key": "spilanthol", "search_classification": "pre_wave",
                  "n_creators": 2, "n_user_cards": 1, "ev_ids": ["ev_001"]}],
    }
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "diffusion-gap.png")
        report.render_diffusion_gap(model, out)
        assert os.path.isfile(out) and os.path.getsize(out) > 1000


def test_diffusion_gap_refuses_to_fabricate():
    model, _, _ = _build_model_for(FASTEX)
    assert model["frontrun"]["present"] is False
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        with pytest.raises(ValueError):
            report.render_diffusion_gap(model, os.path.join(d, "x.png"))


# --------------------------------------------------------------------------- #
# 4. validator HTML cross-checks
# --------------------------------------------------------------------------- #
def _render_html_into(run_dir, dest):
    """Render the HTML for run_dir's data into dest (which carries the signals +
    cards), so the validator's HTML checks have everything they need."""
    model, _, _ = _build_model_for(run_dir)
    html = report.render_html(model, social_files={})
    open(os.path.join(dest, "executive-brief.html"), "w", encoding="utf-8").write(html)
    return model


def test_html_clean_render_passes_validator(tmp_path):
    run = tmp_path / "run"
    run.mkdir()
    import shutil
    shutil.copy(os.path.join(FASTEX, "movement-signals.json"), run / "movement-signals.json")
    shutil.copy(os.path.join(FASTEX, "02-evidence-cards.json"), run / "02-evidence-cards.json")
    _render_html_into(FASTEX, str(run))
    cards = json.load(open(run / "02-evidence-cards.json"))
    r = validate.Report()
    validate._validate_html_brief(str(run), cards, r)
    assert r.errors == [], f"clean HTML should pass: {r.errors}"


def test_html_forged_demand_number_fails(tmp_path):
    run = tmp_path / "run"
    run.mkdir()
    import shutil
    shutil.copy(os.path.join(FASTEX, "movement-signals.json"), run / "movement-signals.json")
    shutil.copy(os.path.join(FASTEX, "02-evidence-cards.json"), run / "02-evidence-cards.json")
    _render_html_into(FASTEX, str(run))
    p = run / "executive-brief.html"
    doc = p.read_text(encoding="utf-8")
    # forge ANY rendered demand index to 999 (a number no signal carries).
    forged = re.sub(r"demand index \d+(?:\.\d+)?/100", "demand index 999/100",
                    doc, count=1)
    assert forged != doc, "fixture had no demand index to forge"
    p.write_text(forged, encoding="utf-8")
    cards = json.load(open(run / "02-evidence-cards.json"))
    r = validate.Report()
    validate._validate_html_brief(str(run), cards, r)
    assert any("999" in e and "fabricated demand index" in e for e in r.errors), \
        f"forged demand number must fail: {r.errors}"


def test_html_fabricated_quote_fails(tmp_path):
    run = tmp_path / "run"
    run.mkdir()
    import shutil
    shutil.copy(os.path.join(FASTEX, "movement-signals.json"), run / "movement-signals.json")
    shutil.copy(os.path.join(FASTEX, "02-evidence-cards.json"), run / "02-evidence-cards.json")
    model = _render_html_into(FASTEX, str(run))
    if not model.get("pull_quote"):
        pytest.skip("this fixture has no pull quote to forge")
    p = run / "executive-brief.html"
    doc = p.read_text(encoding="utf-8")
    # replace the pull quote text with a sentence no card ever contained, keeping
    # the cited ev id chip intact (the exact 'dressed in a real id' attack).
    forged = re.sub(r"<blockquote>.*?</blockquote>",
                    "<blockquote>this market language was never in any card.</blockquote>",
                    doc, count=1, flags=re.DOTALL)
    assert forged != doc, "no blockquote to forge"
    p.write_text(forged, encoding="utf-8")
    cards = json.load(open(run / "02-evidence-cards.json"))
    r = validate.Report()
    validate._validate_html_brief(str(run), cards, r)
    assert any("not contained" in e for e in r.errors), \
        f"forged quote must fail: {r.errors}"


# --------------------------------------------------------------------------- #
# 5. redesign: brand strip, clean hero/spectrum, verdict, CTA, print-safe CSS
# --------------------------------------------------------------------------- #
def test_spectrum_counts_match_stats():
    """The hero spectrum segments render the REAL declining/mature/rising/pre-wave
    counts from the model stats, not hardcoded values."""
    model, _, _ = _build_model_for(FASTEX)
    st = model["stats"]
    html = report.render_html(model, social_files={})
    segs = {label: count for count, label in re.findall(
        r'<span class="n">(\d+)</span><span class="l">([a-z-]+)</span>', html)}
    assert int(segs["declining"]) == st["declining"]
    assert int(segs["mature"]) == st["mature"]
    assert int(segs["rising"]) == st["rising"]
    assert int(segs["pre-wave"]) == st.get("pre_wave", 0)


def test_verdict_mature_shape():
    """A mostly-mature, no-pre-wave shape reads 'already settled' with 'no open
    lane' colored green, the counts bolded, and no em dash."""
    v = report.build_verdict({"rising": 1, "mature": 5, "declining": 0, "pre_wave": 0})
    assert "already settled" in v.lower()
    assert '<span class="em">no open lane</span>' in v
    assert "<b>5 mature</b>" in v
    assert "—" not in v


def test_verdict_frontrun_shape():
    """A pre-wave-bearing shape reads 'open lane here' and colors the pre-wave
    count green, with no em dash."""
    v = report.build_verdict({"rising": 2, "mature": 1, "declining": 1, "pre_wave": 1})
    assert "open lane here" in v.lower()
    assert '<span class="em">1 pre-wave</span>' in v
    assert "<b>1 declining</b>" in v
    assert "—" not in v


def test_no_blurred_box_shadow_glow_in_output():
    """No '0 0' blurred box-shadow glow survives in the generated HTML (Chromium's
    PDF engine renders those as hard rectangles). The only box-shadow left is the
    .doc offset drop-shadow, which is removed in print."""
    model, _, _ = _build_model_for(FASTEX)
    html = report.render_html(model, social_files={})
    # the rectangle-artifact pattern is a zero-offset (glow) box-shadow.
    assert "box-shadow:0 0" not in html.replace(" ", "")
    assert "box-shadow: 0 0" not in html


def test_brand_strip_and_cta_present():
    """The publisher brand strip (top) and the execution CTA (bottom) both render
    with the configured Big Players defaults and the CTA url."""
    model, _, _ = _build_model_for(FASTEX)
    html = report.render_html(model, social_files={})
    assert '<div class="brandbar">' in html
    assert "Big Players" in html
    assert '<div class="cta">' in html
    assert "https://app.youform.com/forms/tpicbmi7" in html
    # the headline apostrophe is HTML-escaped in the rendered doc.
    assert "got the map" in html and "run the play" in html


def test_brand_is_fixed_and_not_overridable(tmp_path, monkeypatch):
    """The free/public build is HARDCODED to Big Players: the rendered HTML always
    carries the fixed Big Players brand + youform CTA, and setting a FRONTRUN_BRAND
    env var (the removed override path) does NOT change the output."""
    model, _, _ = _build_model_for(FASTEX)
    # (a) the fixed Big Players brand + youform CTA url are in the rendered HTML.
    baseline = report.render_html(model, social_files={})
    assert "Big Players · by Matthew Berman" in baseline
    assert "https://app.youform.com/forms/tpicbmi7" in baseline
    # (b) the old override hooks are gone: an env var (and a stray repo json) must
    #     not move the brand. Point FRONTRUN_BRAND at a would-be override file and
    #     prove the output is byte-identical to the baseline.
    cfg = tmp_path / "brand.json"
    cfg.write_text(
        json.dumps({"product": "Acme Recon", "publisher": "Acme",
                    "cta_url": "https://example.com/x"}),
        encoding="utf-8")
    monkeypatch.setenv("FRONTRUN_BRAND", str(cfg))
    overridden = report.render_html(model, social_files={})
    assert overridden == baseline
    assert "Acme Recon" not in overridden
    assert "https://example.com/x" not in overridden
    # the public override entry points themselves no longer exist.
    assert not hasattr(report, "load_brand")


def test_single_page_pdf_path_callable_when_playwright_present(tmp_path):
    """The best-effort PDF/PNG path renders a SINGLE-PAGE PDF when playwright is
    importable, and skips gracefully (no error, no output) when it is not."""
    playwright = pytest.importorskip("playwright.sync_api")  # skip if absent
    model, _, _ = _build_model_for(FASTEX)
    run = tmp_path / "run"
    run.mkdir()
    html = report.render_html(model, social_files={})
    html_path = run / "executive-brief.html"
    html_path.write_text(html, encoding="utf-8")
    try:
        out = report._render_document_pdf_png(str(html_path), str(run), log=lambda *a: None)
    except Exception as e:  # pragma: no cover - browser binary may be absent
        pytest.skip(f"playwright importable but browser unavailable: {e}")
    if not out.get("pdf"):
        pytest.skip("playwright present but chromium not installed")
    data = open(out["pdf"], "rb").read()
    assert len(data) > 1000
    # single page: exactly one /Type /Page (not /Pages) object.
    n_pages = len(re.findall(rb"/Type\s*/Page[^s]", data))
    assert n_pages == 1, f"expected a single-page PDF, got {n_pages} pages"
