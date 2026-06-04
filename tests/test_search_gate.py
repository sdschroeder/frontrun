"""Tests for search_gate.py -- the Move 3 search-trajectory gate.

Deterministic, NO live API. Every series is a synthetic in-memory fixture fed
through `classify_search_trajectory(term, monthly=...)`, so these tests prove the
classification rules and the gate decision without spending a DataForSEO call.

The load-bearing proofs:
  * a MATURE (threonate-shaped) curve -> classification 'mature' AND the gate
    BLOCKS the leading-edge/"frontrun" label and reclassifies to 'established'.
    This is "threonate would have hit mature and never made the slate."
  * a PRE_WAVE (flat-low, no prior wave) curve -> 'pre_wave' AND the gate PASSES
    it as leading_edge / the call.
  * a PARTIAL-LAST-MONTH curve (peaked, with a fake trailing drop) -> the clip
    works and the term is NOT misread as 'declining'.
  * no fabricated lead time: the gate NEVER emits a weeks/days-ahead number.
"""
import importlib.util
import os
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load_search_gate():
    spec = importlib.util.spec_from_file_location(
        "search_gate", os.path.join(ROOT, "frontrun_core", "search_gate.py")
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


sg = _load_search_gate()


# --------------------------------------------------------------------------- #
# Synthetic series builders
# --------------------------------------------------------------------------- #
def _months(values, end=date(2026, 5, 1)):
    """Turn a list of monthly values into [{month,value}] ending at `end`.

    Oldest first. Months step backward from `end` by len(values)-1, so the LAST
    point is `end`'s month."""
    out = []
    y, m = end.year, end.month
    # walk back to the start month
    n = len(values)
    sy, sm = y, m
    for _ in range(n - 1):
        sm -= 1
        if sm == 0:
            sm = 12
            sy -= 1
    cy, cm = sy, sm
    for v in values:
        out.append({"month": f"{cy:04d}-{cm:02d}", "value": float(v)})
        cm += 1
        if cm == 13:
            cm = 1
            cy += 1
    return out


# Threonate shape: low for years, rose ~2 years ago, climbed to a high plateau,
# now sitting near its own ceiling. High vs its own history -> MATURE.
THREONATE_MATURE = _months([
    8, 7, 9, 10, 8, 9, 11, 10, 12, 14, 13, 15,     # flat-low ~2 years ago
    18, 22, 30, 38, 45, 52, 60, 66, 70, 74, 78, 80,  # the wave climbs
    82, 85, 88, 90, 92, 90, 91, 93, 95, 92, 94, 96,  # high plateau, near peak now
])

# Flat-low, never a real wave -> PRE_WAVE (the only class that earns "early").
PRE_WAVE_FLAT = _months([
    5, 6, 4, 7, 5, 6, 8, 5, 7, 6, 9, 7,
    6, 8, 5, 7, 9, 6, 8, 7, 5, 9, 8, 10,
    7, 6, 8, 9, 7, 6, 8, 10, 9, 11, 8, 12,
])

# Had a real peak years ago, now sustainably collapsed to a fraction of it ->
# DECLINING.
DECLINING = _months([
    40, 55, 70, 85, 95, 90, 80, 70, 60, 50, 42, 35,
    30, 26, 22, 20, 18, 16, 15, 14, 13, 12, 11, 10,
    9, 11, 10, 8, 9, 10, 8, 7, 9, 8, 10, 9,
])

# Rising: climbing hard from a low base, not yet topped out.
RISING = _months([
    6, 7, 5, 8, 6, 7, 9, 8, 10, 9, 11, 10,
    12, 14, 16, 18, 20, 24, 28, 33, 39, 46, 54, 63,
])


# --------------------------------------------------------------------------- #
# 1. classification rules
# --------------------------------------------------------------------------- #
def test_mature_curve_classifies_mature():
    res = sg.classify_search_trajectory("magnesium l-threonate", monthly=THREONATE_MATURE,
                                         today=date(2026, 6, 15))
    assert res["classification"] == "mature", res
    assert res["metrics"]["current_pct_of_peak"] >= 50.0


def test_pre_wave_curve_classifies_pre_wave():
    res = sg.classify_search_trajectory("flat term", monthly=PRE_WAVE_FLAT,
                                        today=date(2026, 6, 15))
    assert res["classification"] == "pre_wave", res


def test_declining_curve_classifies_declining():
    res = sg.classify_search_trajectory("faded term", monthly=DECLINING,
                                        today=date(2026, 6, 15))
    assert res["classification"] == "declining", res


def test_rising_curve_classifies_rising():
    res = sg.classify_search_trajectory("rising term", monthly=RISING,
                                        today=date(2026, 6, 15))
    assert res["classification"] == "rising", res


# --------------------------------------------------------------------------- #
# 2. THE THREONATE REGRESSION: mature -> gate BLOCKS leading-edge/frontrun
# --------------------------------------------------------------------------- #
def test_threonate_mature_blocks_leading_edge():
    traj = sg.classify_search_trajectory("magnesium l-threonate", monthly=THREONATE_MATURE,
                                         today=date(2026, 6, 15))
    assert traj["classification"] == "mature"
    # voice-only said leading_edge (creators minting, no user echoes yet) -- exactly
    # how threonate slipped through before Move 3.
    decision = sg.gate_decision("leading_edge", traj, n_creators=3, n_user_cards=0)
    assert decision["early_claim_allowed"] is False, decision
    assert decision["do_not_use_yet"] is True, decision
    assert decision["gated_classification"] == "established", decision
    assert "settled" in (decision["reframe"] or "").lower()


def test_threonate_mature_blocks_even_when_diffusing():
    traj = sg.classify_search_trajectory("magnesium l-threonate", monthly=THREONATE_MATURE,
                                         today=date(2026, 6, 15))
    decision = sg.gate_decision("diffusing", traj, n_creators=2, n_user_cards=4)
    assert decision["gated_classification"] == "established"
    assert decision["early_claim_allowed"] is False


def test_declining_also_blocks():
    traj = sg.classify_search_trajectory("faded term", monthly=DECLINING,
                                        today=date(2026, 6, 15))
    decision = sg.gate_decision("leading_edge", traj, n_creators=2, n_user_cards=0)
    assert decision["gated_classification"] == "established"
    assert decision["do_not_use_yet"] is True


# --------------------------------------------------------------------------- #
# 3. pre_wave PASSES as leading_edge
# --------------------------------------------------------------------------- #
def test_pre_wave_passes_as_leading_edge():
    traj = sg.classify_search_trajectory("flat term", monthly=PRE_WAVE_FLAT,
                                        today=date(2026, 6, 15))
    assert traj["classification"] == "pre_wave"
    decision = sg.gate_decision("leading_edge", traj, n_creators=2, n_user_cards=0)
    assert decision["early_claim_allowed"] is True, decision
    assert decision["do_not_use_yet"] is False
    assert decision["gated_classification"] == "leading_edge"


def test_rising_is_real_but_no_ahead_claim():
    traj = sg.classify_search_trajectory("rising term", monthly=RISING,
                                        today=date(2026, 6, 15))
    decision = sg.gate_decision("diffusing", traj, n_creators=2, n_user_cards=3)
    assert decision["early_claim_allowed"] is False, decision
    assert decision["do_not_use_yet"] is False
    assert decision["gated_classification"] == "diffusing"


# --------------------------------------------------------------------------- #
# 4. partial-last-month clip: a peaking term must NOT be misread as declining
# --------------------------------------------------------------------------- #
def test_partial_last_month_clip_prevents_false_decline():
    # A peaked/mature term whose CURRENT (incomplete) month shows a fake collapse.
    # Build the mature curve, then append a partial current month with a huge drop.
    series = [dict(p) for p in THREONATE_MATURE]
    # the run's "today" is in 2026-06; append a fake-low 2026-06 partial point.
    series.append({"month": "2026-06", "value": 9.0})  # incomplete-month fake drop

    today = date(2026, 6, 20)
    # WITHOUT the clip we would misread it: confirm the raw last point is the trap.
    assert series[-1]["value"] < 20

    res = sg.classify_search_trajectory("magnesium l-threonate", monthly=series, today=today)
    # the clip drops 2026-06, so we classify through 2026-05 and still see MATURE,
    # not 'declining'.
    assert res["clipped_partial_last_month"] is True, res
    assert res["metrics"]["classified_through_month"] == "2026-05"
    assert res["classification"] == "mature", res


def test_clip_leaves_completed_trailing_month_alone():
    # If the series already ends at a PRIOR month (API didn't include the partial
    # current month), nothing is clipped.
    today = date(2026, 6, 20)
    res = sg.classify_search_trajectory("magnesium l-threonate", monthly=THREONATE_MATURE,
                                        today=today)
    assert res["clipped_partial_last_month"] is False
    assert res["metrics"]["classified_through_month"] == "2026-05"


# --------------------------------------------------------------------------- #
# 5. graceful degradation: no key / no data -> unknown, NON-blocking
# --------------------------------------------------------------------------- #
def test_no_key_degrades_to_unknown_nonblocking(monkeypatch):
    monkeypatch.setattr(sg, "discover_credentials", lambda: ("", ""))
    res = sg.classify_search_trajectory("anything")
    assert res["classification"] == "unknown"
    assert res["source"] == "none"
    # unknown must NOT block the early claim path (it only labels it unverified).
    decision = sg.gate_decision("leading_edge", res)
    assert decision["do_not_use_yet"] is False
    assert decision["gated_classification"] == "leading_edge"


def test_empty_series_is_unknown():
    res = sg.classify_search_trajectory("x", monthly=[])
    assert res["classification"] == "unknown"


# --------------------------------------------------------------------------- #
# 6. HONESTY: no fabricated lead-time number anywhere
# --------------------------------------------------------------------------- #
def test_gate_never_emits_lead_time_number():
    for monthly, voice in (
        (THREONATE_MATURE, "leading_edge"),
        (PRE_WAVE_FLAT, "leading_edge"),
        (RISING, "diffusing"),
        (DECLINING, "leading_edge"),
    ):
        traj = sg.classify_search_trajectory("t", monthly=monthly, today=date(2026, 6, 15))
        decision = sg.gate_decision(voice, traj, n_creators=2, n_user_cards=1)
        # lead_time_days is the ONLY lead-number field and must stay None until a
        # real backtest median exists.
        assert decision["lead_time_days"] is None
        # and no "<n> weeks/days ahead/early" phrasing leaks into the reason/reframe.
        import re
        blob = (decision.get("reason", "") + " " + (decision.get("reframe") or "")).lower()
        assert not re.search(r"\d+\s*(?:weeks?|days?)\s*(?:ahead|early|before)", blob), blob
    assert sg.LEAD_TIME_DAYS is None


# --------------------------------------------------------------------------- #
# 7. term extraction: concept_key / frame -> searchable phrase
# --------------------------------------------------------------------------- #
def test_term_extraction_threonate():
    sig = {"concept_key": "threonate-crosses-bbb",
           "frame": "L-threonate crosses the blood-brain barrier for cognition."}
    assert sg.term_for_signal(sig) == "magnesium l-threonate"


def test_term_extraction_from_frame_subject():
    sig = {"concept_key": "glycinate-sleep-calm",
           "frame": "Magnesium glycinate is effective for sleep improvement and calmness."}
    assert sg.term_for_signal(sig) == "magnesium glycinate"


def test_term_extraction_taurate():
    sig = {"concept_key": "taurate-emerging-form", "frame": "Taurate is an emerging form."}
    assert sg.term_for_signal(sig) == "magnesium taurate"


# --------------------------------------------------------------------------- #
# FIX 2: a MORE SPECIFIC per-angle query is built from the head term + the
# angle's distinguishing use-case token, so seven glycinate angles do not all
# resolve to the bare head term with identical metrics.
# --------------------------------------------------------------------------- #
def test_specific_term_appends_distinguishing_token():
    sleep = {"concept_key": "glycinate-sleep-calm"}
    stomach = {"concept_key": "glycinate-gentle-stomach"}
    assert sg.specific_term_for_signal(sleep, "magnesium glycinate") == "magnesium glycinate sleep"
    assert sg.specific_term_for_signal(stomach, "magnesium glycinate") == "magnesium glycinate stomach"


def test_specific_term_none_when_no_distinguishing_token():
    # a relationship/claim-only concept_key (no concrete use-case token) gets no
    # specific query -> caller uses the head term, labeled category-level.
    sig = {"concept_key": "glycinate-over-oxide"}
    assert sg.specific_term_for_signal(sig, "magnesium glycinate") is None


def test_specific_term_not_duplicating_head_token():
    # if the angle's ONLY distinguishing token is already in the head term, do
    # not append it (no redundant 'magnesium glycinate sleep sleep').
    sig = {"concept_key": "glycinate-sleep-quality"}
    assert sg.specific_term_for_signal(sig, "magnesium glycinate sleep") is None
    # but a second concrete token not yet in the head IS appended.
    sig2 = {"concept_key": "glycinate-sleep-anxiety"}
    assert sg.specific_term_for_signal(sig2, "magnesium glycinate sleep") == "magnesium glycinate sleep anxiety"


def test_enrich_prefers_specific_query_when_it_has_data():
    # the specific 'magnesium glycinate sleep' query returns rising data, so the
    # signal is tagged angle-scoped with the specific term (not the bare head).
    signals = [{"concept_key": "glycinate-sleep-calm",
                "frame": "Magnesium glycinate is good for sleep.",
                "classification": "diffusing", "n_creators": 1, "n_user_cards": 1,
                "creator_evidence_ids": ["ev_001"], "user_evidence_ids": ["ev_002"]}]

    def fake_traj(term):
        return sg.classify_search_trajectory(term, monthly=RISING, today=date(2026, 6, 15))

    sg.enrich_signals(signals, topic_hint="magnesium glycinate", trajectory_fn=fake_traj)
    s = signals[0]
    assert s["search_term"] == "magnesium glycinate sleep"
    assert s["demand_scope"] == "angle"
    assert s["head_term"] == "magnesium glycinate"


def test_enrich_falls_back_to_head_term_when_specific_is_unknown():
    # the specific query returns unknown (no data); fall back to the head term and
    # label the metric category-level (demand_scope='category').
    signals = [{"concept_key": "glycinate-sleep-calm",
                "frame": "Magnesium glycinate is good for sleep.",
                "classification": "diffusing", "n_creators": 1, "n_user_cards": 1,
                "creator_evidence_ids": ["ev_001"], "user_evidence_ids": ["ev_002"]}]

    def fake_traj(term):
        # the specific (longer) query has no data; the bare head term is rising.
        if term == "magnesium glycinate sleep":
            return sg.classify_search_trajectory(term, monthly=[], today=date(2026, 6, 15))
        return sg.classify_search_trajectory(term, monthly=RISING, today=date(2026, 6, 15))

    sg.enrich_signals(signals, topic_hint="magnesium glycinate", trajectory_fn=fake_traj)
    s = signals[0]
    assert s["search_term"] == "magnesium glycinate"
    assert s["demand_scope"] == "category"


# --------------------------------------------------------------------------- #
# 8. enrich_signals: end-to-end attach + cache + block, injectable trajectory fn
# --------------------------------------------------------------------------- #
def test_enrich_signals_blocks_mature_passes_prewave():
    signals = [
        {"concept_key": "threonate-crosses-bbb",
         "frame": "L-threonate crosses the blood-brain barrier.",
         "classification": "leading_edge", "n_creators": 3, "n_user_cards": 0,
         "creator_evidence_ids": ["ev_001"], "user_evidence_ids": []},
        {"concept_key": "newform-pre-wave",
         "frame": "Newform is an emerging approach.",
         "classification": "leading_edge", "n_creators": 2, "n_user_cards": 0,
         "creator_evidence_ids": ["ev_002"], "user_evidence_ids": []},
    ]

    def fake_traj(term):
        # threonate term -> mature; everything else -> pre_wave
        monthly = THREONATE_MATURE if "threonate" in term else PRE_WAVE_FLAT
        return sg.classify_search_trajectory(term, monthly=monthly, today=date(2026, 6, 15))

    summary = sg.enrich_signals(signals, topic_hint="magnesium", trajectory_fn=fake_traj)

    thr = next(s for s in signals if s["concept_key"] == "threonate-crosses-bbb")
    new = next(s for s in signals if s["concept_key"] == "newform-pre-wave")

    assert thr["search_classification"] == "mature"
    assert thr["gated_classification"] == "established"
    assert thr["gate_decision"]["do_not_use_yet"] is True

    assert new["search_classification"] == "pre_wave"
    assert new["gated_classification"] == "leading_edge"
    assert new["gate_decision"]["early_claim_allowed"] is True

    assert summary["n_blocked"] == 1
    assert "threonate-crosses-bbb" in [b["concept_key"] for b in summary["blocked_signals"]]


def test_enrich_signals_caches_one_call_per_term():
    calls = []

    def counting_traj(term):
        calls.append(term)
        return sg.classify_search_trajectory(term, monthly=PRE_WAVE_FLAT, today=date(2026, 6, 15))

    signals = [
        {"concept_key": "a", "frame": "Magnesium glycinate is calm.", "classification": "leading_edge"},
        {"concept_key": "b", "frame": "Magnesium glycinate is calm.", "classification": "leading_edge"},
    ]
    sg.enrich_signals(signals, topic_hint="magnesium", trajectory_fn=counting_traj)
    # both signals resolve to the same term -> exactly ONE trajectory call.
    assert len(set(calls)) == len(calls) == 1
