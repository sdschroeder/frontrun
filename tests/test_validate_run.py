"""Tests for validate_run.py. The golden runs must pass; deliberate corruption must fail."""
import importlib.util
import os
import shutil

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAAS = os.path.join(ROOT, "examples", "sample-run-saas")
DTC = os.path.join(ROOT, "examples", "sample-run-dtc")
FAST = os.path.join(ROOT, "frontrun-runs", "2026-06-02-bioptimizers-v4")
# Committed fast-shape golden run (always present, unlike frontrun-runs/ which is
# gitignored). Used by the BLOCKER 1/2/3 stage-map / search-receipt / cited-quote
# tests so they run in CI without depending on a local-only run dir.
FASTEX = os.path.join(ROOT, "examples", "sample-run-fast")


def _load_validator():
    spec = importlib.util.spec_from_file_location(
        "validate_run", os.path.join(ROOT, "scripts", "validate_run.py")
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


validate = _load_validator()


def test_saas_golden_passes():
    report = validate.validate_run(SAAS)
    assert report.errors == [], f"unexpected errors: {report.errors}"


def test_dtc_golden_passes():
    report = validate.validate_run(DTC)
    assert report.errors == [], f"unexpected errors: {report.errors}"


def test_missing_file_fails(tmp_path):
    run = tmp_path / "run"
    shutil.copytree(SAAS, run)
    os.remove(run / "02-evidence-cards.json")
    report = validate.validate_run(str(run))
    assert any("02-evidence-cards.json" in e for e in report.errors)


def test_dangling_source_fails(tmp_path):
    run = tmp_path / "run"
    shutil.copytree(SAAS, run)
    cards_path = run / "02-evidence-cards.json"
    text = cards_path.read_text(encoding="utf-8")
    # repoint the first source_id at a source that does not exist in 01-source-index.md
    text = text.replace('"source_id": "src_001"', '"source_id": "src_999"', 1)
    cards_path.write_text(text, encoding="utf-8")
    report = validate.validate_run(str(run))
    assert any("src_999" in e for e in report.errors)


def test_weak_card_in_slate_fails(tmp_path):
    run = tmp_path / "run"
    shutil.copytree(SAAS, run)
    slate = run / "06-angle-slate.md"
    text = slate.read_text(encoding="utf-8")
    # corrupt the first promoted opportunity's confidence to a barred label
    corrupted = text.replace('"confidence": "strong_inference"', '"confidence": "weak_pattern"', 1)
    assert corrupted != text, "fixture did not contain the expected confidence field"
    slate.write_text(corrupted, encoding="utf-8")
    report = validate.validate_run(str(run))
    assert any("weak_pattern" in e and "slate" in e for e in report.errors)


def test_score_laundering_fails(tmp_path):
    run = tmp_path / "run"
    shutil.copytree(SAAS, run)
    slate = run / "06-angle-slate.md"
    t = slate.read_text(encoding="utf-8")
    # keep ranked_score 26.0 but gut the dimensions to a loser profile
    t = t.replace(
        '"scored_dimensions": {"specificity": 5, "recurrence": 3, "emotional_charge": 4, "commercial_intent": 5, "proof_strength": 4, "differentiation": 5}',
        '"scored_dimensions": {"specificity": 1, "recurrence": 5, "emotional_charge": 2, "commercial_intent": 2, "proof_strength": 1, "differentiation": 1}',
        1,
    )
    slate.write_text(t, encoding="utf-8")
    report = validate.validate_run(str(run))
    assert any("score laundering" in e or "promotion gate" in e for e in report.errors)


def test_weak_receipt_promoted_fails(tmp_path):
    run = tmp_path / "run"
    shutil.copytree(SAAS, run)
    slate = run / "06-angle-slate.md"
    t = slate.read_text(encoding="utf-8")
    t = t.replace(
        '"source_receipts": ["ev_001", "ev_018", "ev_025", "ev_031", "ev_002"]',
        '"source_receipts": ["ev_007"]', 1,
    )
    slate.write_text(t, encoding="utf-8")
    report = validate.validate_run(str(run))
    assert any("ev_007" in e and "weak_pattern" in e for e in report.errors)


def test_manifest_mismatch_fails(tmp_path):
    run = tmp_path / "run"
    shutil.copytree(SAAS, run)
    import json as _json
    man_path = run / "run-manifest.json"
    man = _json.loads(man_path.read_text(encoding="utf-8"))
    man["source_count"] = 999
    man_path.write_text(_json.dumps(man), encoding="utf-8")
    report = validate.validate_run(str(run))
    assert any("source_count" in e for e in report.errors)


def test_broken_raw_path_fails(tmp_path):
    run = tmp_path / "run"
    shutil.copytree(SAAS, run)
    idx = run / "01-source-index.md"
    t = idx.read_text(encoding="utf-8").replace("raw/source-001.md", "raw/does-not-exist.md", 1)
    idx.write_text(t, encoding="utf-8")
    report = validate.validate_run(str(run))
    assert any("does-not-exist.md" in e for e in report.errors)


def test_packet_mode_detected():
    assert validate.detect_mode(SAAS) == "packet"


def test_fast_run_validates():
    # uses the committed fast golden (the legacy frontrun-runs/ dir predates the
    # search-receipts.json artifact and is gitignored / absent in CI).
    assert validate.detect_mode(FASTEX) == "fast"
    report = validate.validate_run(FASTEX)
    assert report.errors == [], f"unexpected errors: {report.errors}"


def test_fabricated_direct_quote_fails(tmp_path):
    """BLOCKER 1: a direct_quote whose verbatim is not in its raw source fails."""
    run = tmp_path / "run"
    shutil.copytree(SAAS, run)
    cards_path = run / "02-evidence-cards.json"
    t = cards_path.read_text(encoding="utf-8")
    t = t.replace(
        '"i churned the day they removed CSV export. four years of conversation history '
        "and i couldn't pull it out without buying the enterprise tier. that's not a "
        'missing feature, that\'s a hostage situation. we moved the whole team off in a weekend."',
        '"this product single-handedly tripled revenue overnight, a sentence no review ever held."',
        1,
    )
    assert t != cards_path.read_text(encoding="utf-8")
    cards_path.write_text(t, encoding="utf-8")
    report = validate.validate_run(str(run))
    assert any("direct_quote" in e and "does not appear" in e for e in report.errors), report.errors


def test_real_direct_quote_passes(tmp_path):
    """BLOCKER 1 negative control: an unmodified golden run still validates."""
    run = tmp_path / "run"
    shutil.copytree(SAAS, run)
    report = validate.validate_run(str(run))
    assert report.errors == [], report.errors


@pytest.mark.skipif(not os.path.isdir(FAST), reason="fast-path run dir absent")
def test_unknown_executive_brief_citation_fails(tmp_path):
    """SHOULD-FIX 5: an unknown ev_ cited in executive-brief.md fails."""
    run = tmp_path / "run"
    shutil.copytree(FAST, run)
    brief = run / "executive-brief.md"
    brief.write_text(brief.read_text(encoding="utf-8") + "\n\nbonus (ev_999)\n", encoding="utf-8")
    report = validate.validate_run(str(run))
    assert any("ev_999" in e for e in report.errors), report.errors


def test_fabricated_strong_inference_verbatim_fails(tmp_path):
    """BLOCKER 1 (re-review): containment now applies to EVERY confidence, so a
    fabricated verbatim labeled strong_inference can no longer escape."""
    import json
    run = tmp_path / "run"
    shutil.copytree(SAAS, run)
    cards_path = run / "02-evidence-cards.json"
    cards = json.loads(cards_path.read_text(encoding="utf-8"))
    si = next(c for c in cards if c.get("confidence") == "strong_inference")
    si["verbatim"] = "FABRICATED ABSENT QUOTE 12345"
    cards_path.write_text(json.dumps(cards, indent=2), encoding="utf-8")
    report = validate.validate_run(str(run))
    assert any("does not appear" in e and si["evidence_id"] in e
               for e in report.errors), report.errors


@pytest.mark.skipif(not os.path.isdir(FAST), reason="fast-path run dir absent")
def test_movement_signals_score_tampering_fails(tmp_path):
    """BLOCKER 2: a movement-signals.json whose score/classification/ids are
    tampered no longer validates (recomputed from gated frames + cards)."""
    import json
    run = tmp_path / "run"
    shutil.copytree(FAST, run)
    sig_path = run / "movement-signals.json"
    d = json.loads(sig_path.read_text(encoding="utf-8"))
    d["signals"][0]["movement_score"] = 999
    sig_path.write_text(json.dumps(d, indent=2), encoding="utf-8")
    report = validate.validate_run(str(run))
    assert any("movement_score" in e and "999" in e for e in report.errors), report.errors


@pytest.mark.skipif(not os.path.isdir(FAST), reason="fast-path run dir absent")
def test_movement_signals_ad_layer_leak_fails(tmp_path):
    """BLOCKER 2: an ad-layer id smuggled into a signal's user_evidence_ids fails."""
    import json
    run = tmp_path / "run"
    shutil.copytree(FAST, run)
    cards = json.loads((run / "02-evidence-cards.json").read_text(encoding="utf-8"))
    ad_id = next(c["evidence_id"] for c in cards if c.get("voice_layer") == "ad")
    sig_path = run / "movement-signals.json"
    d = json.loads(sig_path.read_text(encoding="utf-8"))
    d["signals"][0]["user_evidence_ids"] = sorted(
        set(d["signals"][0]["user_evidence_ids"] + [ad_id]))
    sig_path.write_text(json.dumps(d, indent=2), encoding="utf-8")
    report = validate.validate_run(str(run))
    assert any(ad_id in e and "not user" in e for e in report.errors), report.errors


@pytest.mark.skipif(not os.path.isdir(FAST), reason="fast-path run dir absent")
def test_missing_movement_signals_json_fails(tmp_path):
    """BLOCKER 2: movement-signals.json is now a required fast artifact."""
    run = tmp_path / "run"
    shutil.copytree(FAST, run)
    os.remove(run / "movement-signals.json")
    report = validate.validate_run(str(run))
    assert any("movement-signals.json" in e for e in report.errors), report.errors


def test_diffusion_gap_refuses_ungated_ad_in_user_frame(tmp_path):
    """SHOULD-FIX 3: ad/search ids inside a user frame are refused (not counted as
    user voice). With --allow-ungated they are dropped, never emitted as user ids."""
    import importlib.util
    import json
    spec = importlib.util.spec_from_file_location(
        "diffusion_gap", os.path.join(ROOT, "frontrun_core", "diffusion_gap.py"))
    dg = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(dg)
    run = tmp_path / "run"
    shutil.copytree(FAST, run)
    cards = json.loads((run / "02-evidence-cards.json").read_text(encoding="utf-8"))
    ad_id = next(c["evidence_id"] for c in cards if c.get("voice_layer") == "ad")
    frames = json.loads((run / "extracted-frames.gated.json").read_text(encoding="utf-8"))
    key = next(k for k in frames if not k.startswith("_"))
    frames[key]["user_frames"][0]["evidence_ids"] = sorted(
        set(frames[key]["user_frames"][0]["evidence_ids"] + [ad_id]))
    source_types = dg.parse_source_types(str(run))
    cards_by_id, layer_of = dg.index_cards(cards, source_types)
    leaks = dg.find_ungated_layer_leaks(frames[key], layer_of)
    assert any(e == ad_id and lyr == "ad" for _, _, e, lyr in leaks), leaks
    # classify_and_score never emits the ad id as a user_evidence_id
    signals = dg.classify_and_score(frames[key], cards_by_id, layer_of,
                                    dg.parse_source_dates(str(run)))
    assert not any(ad_id in s.get("user_evidence_ids", []) for s in signals)


@pytest.mark.skipif(not os.path.isdir(FAST), reason="fast-path run dir absent")
def test_brief_unanchored_factual_claim_fails(tmp_path):
    """BLOCKER 1(a): a factual claim line in the brief's market sections with no
    citation that resolves to a card is rejected as unanchored."""
    run = tmp_path / "run"
    shutil.copytree(FAST, run)
    p = run / "executive-brief.md"
    t = p.read_text(encoding="utf-8")
    # inject an uncited factual claim under the moving section
    t = t.replace(
        "## where the category is moving\n",
        "## where the category is moving\n- the entire market has switched to a "
        "competitor that beats everyone.\n", 1)
    p.write_text(t, encoding="utf-8")
    report = validate.validate_run(str(run))
    assert any("unanchored" in e for e in report.errors), report.errors


@pytest.mark.skipif(not os.path.isdir(FAST), reason="fast-path run dir absent")
def test_hybrid_dir_validates_fast_surface(tmp_path):
    """BLOCKER 2: a packet golden with fast artifacts added (a tampered
    executive-brief.md citing an unknown id) is validated on the fast surface."""
    import json
    run = tmp_path / "run"
    shutil.copytree(SAAS, run)
    shutil.copy(os.path.join(FAST, "executive-brief.md"), run / "executive-brief.md")
    shutil.copy(os.path.join(FAST, "movement-signals.json"), run / "movement-signals.json")
    p = run / "executive-brief.md"
    p.write_text(p.read_text(encoding="utf-8") +
                 "\n\n## tampered\n- fabricated (ev_999).\n", encoding="utf-8")
    report = validate.validate_run(str(run))
    assert "fast" in report.info["surfaces"] and "packet" in report.info["surfaces"]
    assert any("ev_999" in e for e in report.errors), report.errors


@pytest.mark.skipif(not os.path.isdir(FAST), reason="fast-path run dir absent")
def test_movement_signals_md_divergence_fails(tmp_path):
    """SHOULD-FIX 3: movement-signals.md that diverges from the .json fails."""
    import json, re as _re
    run = tmp_path / "run"
    shutil.copytree(FAST, run)
    md_path = run / "movement-signals.md"
    out, removed = [], False
    for line in md_path.read_text(encoding="utf-8").splitlines():
        if not removed and _re.match(
                r"^\|\s*\d+\s*\|\s*[^|]+\|\s*[a-z_]+\s*\|\s*[0-9.]+", line.strip()):
            removed = True
            continue
        out.append(line)
    md_path.write_text("\n".join(out), encoding="utf-8")
    report = validate.validate_run(str(run))
    assert any("movement-signals.md" in e and "diverges" in e
               for e in report.errors), report.errors


@pytest.mark.skipif(not os.path.isdir(FAST), reason="fast-path run dir absent")
def test_movement_score_tight_tolerance(tmp_path):
    """NICE 5: a +0.005 score nudge (within the old 0.01 tolerance) now fails."""
    import json
    run = tmp_path / "run"
    shutil.copytree(FAST, run)
    p = run / "movement-signals.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    d["signals"][0]["movement_score"] = round(
        d["signals"][0]["movement_score"] + 0.005, 3)
    p.write_text(json.dumps(d, indent=2), encoding="utf-8")
    report = validate.validate_run(str(run))
    assert any("score tampering" in e for e in report.errors), report.errors


# --------------------------------------------------------------------------- #
# FIX 1: the brief's GENERATED copy must carry no banned vendor phrase and no
# exclamation point. A real card verbatim (a quoted span followed by an ev cite)
# is excluded -- it is raw-traceable market language, not our copy.
# --------------------------------------------------------------------------- #
@pytest.mark.skipif(not os.path.isdir(FAST), reason="fast-path run dir absent")
def test_banned_word_in_generated_copy_fails(tmp_path):
    run = tmp_path / "run"
    shutil.copytree(FAST, run)
    brief = run / "executive-brief.md"
    brief.write_text(
        brief.read_text(encoding="utf-8")
        + '\n\n- **headline**: "Unlock Superior Sleep with Magnesium."\n',
        encoding="utf-8")
    report = validate.validate_run(str(run))
    assert any("unlock" in e.lower() and "generated copy" in e for e in report.errors), report.errors


@pytest.mark.skipif(not os.path.isdir(FAST), reason="fast-path run dir absent")
def test_exclamation_in_generated_copy_fails(tmp_path):
    run = tmp_path / "run"
    shutil.copytree(FAST, run)
    brief = run / "executive-brief.md"
    brief.write_text(
        brief.read_text(encoding="utf-8")
        + '\n\n- **headline**: "Sleep deeper tonight!"\n',
        encoding="utf-8")
    report = validate.validate_run(str(run))
    assert any("exclamation point" in e for e in report.errors), report.errors


def test_banned_word_inside_cited_verbatim_passes(tmp_path):
    # a real customer quote that happens to contain a banned word + '!' is
    # evidence, not our copy: it is a quoted span FOLLOWED by an ev citation AND
    # the quoted text is actually a substring of that card's verbatim (BLOCKER 3),
    # so it must NOT trip the banned-copy / exclamation check. We construct a card
    # whose verbatim genuinely contains the banned word + '!' so the quote is real.
    import json
    run = tmp_path / "run"
    shutil.copytree(FASTEX, run)
    cards_path = run / "02-evidence-cards.json"
    cards = json.loads(cards_path.read_text(encoding="utf-8"))
    real_ev = cards[0]["evidence_id"]
    quote = "this will unlock better sleep!"
    # make the card's verbatim genuinely contain the quoted span + record a raw
    # source line that contains it, so verbatim-containment (section 4b) still
    # passes. We point the card at a dedicated raw file.
    cards[0]["verbatim"] = quote
    cards[0]["confidence"] = "strong_inference"
    cards_path.write_text(json.dumps(cards, indent=2), encoding="utf-8")
    # ensure raw-pool.jsonl carries this exact text for the card's source_id.
    pool = run / "raw-pool.jsonl"
    sid = cards[0]["source_id"]
    lines = [l for l in pool.read_text(encoding="utf-8").splitlines() if l.strip()]
    out = []
    replaced = False
    for l in lines:
        try:
            row = json.loads(l)
        except Exception:
            out.append(l)
            continue
        if row.get("source_id") == sid and not replaced:
            row["text"] = quote
            replaced = True
        out.append(json.dumps(row, ensure_ascii=False))
    if not replaced:
        out.append(json.dumps({"source_id": sid, "text": quote}, ensure_ascii=False))
    pool.write_text("\n".join(out) + "\n", encoding="utf-8")
    brief = run / "executive-brief.md"
    brief.write_text(
        brief.read_text(encoding="utf-8")
        + f'\n\n- a buyer literally said "{quote}" ({real_ev})\n',
        encoding="utf-8")
    report = validate.validate_run(str(run))
    assert not any("generated copy" in e for e in report.errors), report.errors
    assert not any("exclamation point" in e for e in report.errors), report.errors


# --------------------------------------------------------------------------- #
# FIX 1: run.py's deterministic copy-clean post-process.
# --------------------------------------------------------------------------- #
def _load_run():
    spec = importlib.util.spec_from_file_location(
        "run_mod", os.path.join(ROOT, "run.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


run_mod = _load_run()


def test_clean_generated_copy_strips_banned_and_exclamation():
    md = '- **headline**: "Unlock Superior Sleep with Magnesium!"\n'
    cleaned, corr = run_mod._clean_generated_copy(md)
    assert corr["any"] is True
    assert "unlock" not in cleaned.lower()
    assert "!" not in cleaned
    assert corr["exclamations_removed"] == 1
    assert "unlock" in corr["banned_phrases_removed"]


def test_clean_generated_copy_preserves_cited_verbatim():
    # a quoted span FOLLOWED by an ev cite is a real verbatim and must be left
    # exact, even if it contains a banned word or '!'.
    md = 'a buyer said "this will unlock better sleep!" (ev_007).\n'
    cleaned, corr = run_mod._clean_generated_copy(md)
    assert "unlock better sleep!" in cleaned   # verbatim untouched
    assert corr["any"] is False


# --------------------------------------------------------------------------- #
# Committed fast example sanity: the golden fast run validates clean.
# --------------------------------------------------------------------------- #
def test_fast_example_golden_passes():
    assert validate.detect_mode(FASTEX) == "fast"
    report = validate.validate_run(FASTEX)
    assert report.errors == [], f"unexpected errors: {report.errors}"


# --------------------------------------------------------------------------- #
# BLOCKER 1: stage-map sections must validate their rendered numbers.
# A fabricated row appended to a stage section (demand index / rise_ratio /
# saturation count + an invented angle name) must FAIL.
# --------------------------------------------------------------------------- #
def _real_ev(run_dir) -> str:
    import json
    cards = json.loads(
        open(os.path.join(run_dir, "02-evidence-cards.json")).read())
    return cards[0]["evidence_id"]


def test_b1_fabricated_stage_row_fails(tmp_path):
    """B1: a forged '## ride now' row with fabricated demand index / rise_ratio /
    saturation + an invented angle name no longer validates clean."""
    run = tmp_path / "run"
    shutil.copytree(FASTEX, run)
    ev = _real_ev(str(run))
    brief = run / "executive-brief.md"
    t = brief.read_text(encoding="utf-8")
    t = t.replace(
        "## ride now\n",
        "## ride now\n- **fabricated-stage-row**: demand index 999/100, "
        f"rise_ratio 999, saturation 42 distinct advertisers. ({ev})\n", 1)
    assert "fabricated-stage-row" in t
    brief.write_text(t, encoding="utf-8")
    report = validate.validate_run(str(run))
    # invented angle name + fabricated saturation count both fail.
    assert any("fabricated-stage-row" in e and "invented angle" in e
               for e in report.errors), report.errors
    assert any("42 distinct advertisers" in e and "fabricated" in e
               for e in report.errors), report.errors


def test_b1_legit_stage_sections_pass(tmp_path):
    """B1 negative control: the unmodified fast golden's stage sections validate."""
    run = tmp_path / "run"
    shutil.copytree(FASTEX, run)
    report = validate.validate_run(str(run))
    assert report.errors == [], report.errors


def test_b1_forged_demand_index_fails(tmp_path):
    """B1: editing a real angle's demand index in the stage map to a number that
    does not match movement-signals.json fails (fabricated metric)."""
    run = tmp_path / "run"
    shutil.copytree(FASTEX, run)
    brief = run / "executive-brief.md"
    t = brief.read_text(encoding="utf-8")
    # the gentle-stomach singleton row prints 'demand index 71.0/100'
    assert "demand index 71.0/100" in t
    t = t.replace("demand index 71.0/100", "demand index 12.3/100")
    brief.write_text(t, encoding="utf-8")
    report = validate.validate_run(str(run))
    assert any("demand index 12.3" in e and "fabricated" in e
               for e in report.errors), report.errors


# --------------------------------------------------------------------------- #
# BLOCKER 2: movement-signals.json search-gate fields must trace to a receipt.
# Forging search_classification='pre_wave' + gated_classification='leading_edge'
# + recommended_move='frontrun' + early_claim_allowed=True must FAIL.
# --------------------------------------------------------------------------- #
def test_b2_forged_frontrun_without_receipt_fails(tmp_path):
    """B2: a signal laundered into a fake frontrun call (search/gated class, move,
    early-claim gate, and metrics all forged) no longer validates: every forged
    field disagrees with the persisted search receipt."""
    import json
    run = tmp_path / "run"
    shutil.copytree(FASTEX, run)
    sig_path = run / "movement-signals.json"
    d = json.loads(sig_path.read_text(encoding="utf-8"))
    s = d["signals"][0]
    s["search_classification"] = "pre_wave"
    s["gated_classification"] = "leading_edge"
    s["recommended_move"] = "frontrun"
    s["gate_decision"] = {"early_claim_allowed": True, "do_not_use_yet": False}
    traj = s.setdefault("search_trajectory", {})
    traj["metrics"] = {"current": 999, "rise_ratio": 999, "current_pct_of_peak": 999}
    sig_path.write_text(json.dumps(d, indent=2), encoding="utf-8")
    report = validate.validate_run(str(run))
    # the forged classification, metrics, early-claim gate, and move all fail.
    assert any("search_classification 'pre_wave'" in e and "forged" in e
               for e in report.errors), report.errors
    assert any("early_claim_allowed" in e and "re-derived" in e
               for e in report.errors), report.errors
    assert any("recommended_move 'frontrun'" in e and "forged operator move" in e
               for e in report.errors), report.errors


def test_b2_unreceipted_search_claim_fails_closed(tmp_path):
    """B2 fail-closed: a signal carrying a forward framing whose term has NO entry
    in search-receipts.json fails (no raw anchor)."""
    import json
    run = tmp_path / "run"
    shutil.copytree(FASTEX, run)
    rcpt_path = run / "search-receipts.json"
    rcpt = json.loads(rcpt_path.read_text(encoding="utf-8"))
    # drop every term receipt: now every forward-framed signal is unreceipted.
    rcpt["terms"] = {}
    rcpt_path.write_text(json.dumps(rcpt, indent=2), encoding="utf-8")
    report = validate.validate_run(str(run))
    assert any("no entry in search-receipts.json" in e and "fail-closed" in e
               for e in report.errors), report.errors


def test_b2_legit_signals_with_receipt_pass(tmp_path):
    """B2 negative control: the unmodified fast golden's signals trace to the
    receipt and validate clean."""
    run = tmp_path / "run"
    shutil.copytree(FASTEX, run)
    report = validate.validate_run(str(run))
    assert report.errors == [], report.errors


def test_b2_missing_search_receipts_fails(tmp_path):
    """B2: search-receipts.json is a required fast artifact AND its absence makes
    every forward-framed signal fail closed."""
    run = tmp_path / "run"
    shutil.copytree(FASTEX, run)
    os.remove(run / "search-receipts.json")
    report = validate.validate_run(str(run))
    assert any("search-receipts.json" in e for e in report.errors), report.errors


# --------------------------------------------------------------------------- #
# BLOCKER 3: a quoted span cited with a real ev_### that the card never said is
# generated copy, not a protected verbatim. It must be scanned and FAIL on banned
# phrase / exclamation.
# --------------------------------------------------------------------------- #
def test_b3_fake_cited_quote_fails(tmp_path):
    """B3: a hype headline dressed in a real ev id whose verbatim does NOT contain
    the quoted text is treated as generated copy and fails on unlock / best-in-
    class / exclamation."""
    run = tmp_path / "run"
    shutil.copytree(FASTEX, run)
    ev = _real_ev(str(run))
    brief = run / "executive-brief.md"
    brief.write_text(
        brief.read_text(encoding="utf-8")
        + f'\n\n## run this week\n- headline: "Unlock your best-in-class sleep '
          f'engine now!" ({ev})\n',
        encoding="utf-8")
    report = validate.validate_run(str(run))
    assert any("unlock" in e.lower() and "generated copy" in e
               for e in report.errors), report.errors
    assert any("best-in-class" in e.lower() and "generated copy" in e
               for e in report.errors), report.errors
    assert any("exclamation point" in e for e in report.errors), report.errors


def test_b3_real_cited_quote_passes(tmp_path):
    """B3 negative control: a quoted span that IS contained in the cited card's
    verbatim (even with a banned word / '!') is real evidence and must NOT trip the
    generated-copy scan."""
    import json
    run = tmp_path / "run"
    shutil.copytree(FASTEX, run)
    cards = json.loads((run / "02-evidence-cards.json").read_text(encoding="utf-8"))
    # pick a card and quote a real substring of its verbatim.
    card = cards[0]
    ev = card["evidence_id"]
    verbatim = card["verbatim"]
    # take a short real substring of the verbatim
    snippet = " ".join(verbatim.split()[:8])
    brief = run / "executive-brief.md"
    brief.write_text(
        brief.read_text(encoding="utf-8")
        + f'\n\n- a buyer literally said "{snippet}" ({ev})\n',
        encoding="utf-8")
    report = validate.validate_run(str(run))
    # quoting a real substring must not be flagged as generated copy.
    assert not any("generated copy" in e for e in report.errors), report.errors


def test_b3_clean_generated_copy_scrubs_fake_cited_quote():
    """B3 (run.py side): _clean_generated_copy with a verbatim map scrubs a fake
    cited quote (the card never said it) and preserves a real cited verbatim."""
    fake_map = {"ev_001": "i churned the day they removed CSV export."}
    md = '- headline: "Unlock your best-in-class sleep engine now!" (ev_001)\n'
    cleaned, corr = run_mod._clean_generated_copy(md, fake_map)
    assert corr["any"] is True
    assert "unlock" not in cleaned.lower()
    assert "best-in-class" not in cleaned.lower()
    assert "!" not in cleaned
    # a real cited verbatim is preserved exactly.
    real_map = {"ev_001": "this will unlock better sleep! i swear by it."}
    md2 = 'a buyer said "this will unlock better sleep!" (ev_001)\n'
    cleaned2, corr2 = run_mod._clean_generated_copy(md2, real_map)
    assert "unlock better sleep!" in cleaned2
    assert corr2["any"] is False


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
