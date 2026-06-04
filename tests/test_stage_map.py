"""Tests for frontrun_core/stage_map.py -- the category stage-map + mature-brand
intelligence layer.

Deterministic, NO live API. These prove:
  * the stage -> move mapping (pre_wave->frontrun gated on early-claim, rising->
    ride_now, mature->win_the_fight, declining->cut, unknown->watch).
  * saturation counts DISTINCT advertisers per angle from real ad cards, flags
    commoditized angles, and DEGRADES on a thin ad pool (says so, invents nothing).
  * exposure velocity time-bins objection cards by captured_at into recent-vs-
    prior, asserts a direction ONLY when both windows are populated (never
    manufactures 'rising' from an all-recent pool), and degrades on missing dates.
  * demand sizing surfaces only REAL DataForSEO levels and degrades otherwise.
  * the rendered stage sections cite only real ids (anchoring) and the renderer
    + run.py disjointness extension keep an exposed id out of a positive section.
"""
import importlib.util
import os
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, rel))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


sm = _load("stage_map", "frontrun_core/stage_map.py")


# --------------------------------------------------------------------------- #
# 1. stage -> move mapping
# --------------------------------------------------------------------------- #
def test_pre_wave_with_early_claim_maps_frontrun():
    assert sm.recommended_move("pre_wave", early_claim_allowed=True) == sm.MOVE_FRONTRUN


def test_pre_wave_without_early_claim_maps_watch():
    # pre_wave search but no creator signal cleared -> NOT a frontrun call.
    assert sm.recommended_move("pre_wave", early_claim_allowed=False) == sm.MOVE_WATCH


def test_rising_maps_ride_now():
    assert sm.recommended_move("rising") == sm.MOVE_RIDE_NOW


def test_mature_maps_win_the_fight():
    assert sm.recommended_move("mature") == sm.MOVE_WIN_THE_FIGHT


def test_declining_maps_cut():
    assert sm.recommended_move("declining") == sm.MOVE_CUT


def test_unknown_maps_watch():
    assert sm.recommended_move("unknown") == sm.MOVE_WATCH
    assert sm.recommended_move("") == sm.MOVE_WATCH
    assert sm.recommended_move("garbage") == sm.MOVE_WATCH


def test_build_stage_map_writes_move_and_metrics():
    signals = [
        {"concept_key": "a", "classification": "diffusing",
         "search_classification": "mature",
         "gate_decision": {"early_claim_allowed": False},
         "search_trajectory": {"source": "dataforseo_google_trends",
                               "metrics": {"current": 80.0, "peak": 90.0,
                                           "current_pct_of_peak": 88.9,
                                           "rise_ratio": 1.1}},
         "creator_evidence_ids": ["ev_001"], "user_evidence_ids": ["ev_002"]},
    ]
    rows = sm.build_stage_map(signals)
    assert signals[0]["recommended_move"] == sm.MOVE_WIN_THE_FIGHT
    assert rows[0]["metrics"]["current"] == 80.0
    assert rows[0]["evidence_ids"] == ["ev_001", "ev_002"]


# --------------------------------------------------------------------------- #
# 2. risers vs faders (from the gate's REAL rise_ratio)
# --------------------------------------------------------------------------- #
def test_risers_and_faders_rank_by_rise_ratio():
    rows = [
        {"concept_key": "up", "recommended_move": sm.MOVE_RIDE_NOW,
         "metrics": {"rise_ratio": 1.9}, "movement_score": 0.5},
        {"concept_key": "down", "recommended_move": sm.MOVE_CUT,
         "metrics": {"rise_ratio": 0.4}, "movement_score": 0.5},
        {"concept_key": "flat", "recommended_move": sm.MOVE_WIN_THE_FIGHT,
         "metrics": {"rise_ratio": 1.0}, "movement_score": 0.5},
        {"concept_key": "noscore", "recommended_move": sm.MOVE_WATCH,
         "metrics": {}, "movement_score": 0.5},
    ]
    rf = sm.rank_risers_faders(rows)
    assert [r["concept_key"] for r in rf["risers"]] == ["up"]
    assert [r["concept_key"] for r in rf["faders"]] == ["down"]
    assert [r["concept_key"] for r in rf["unscored"]] == ["noscore"]
    assert rf["degraded"] is False


def test_risers_faders_degrade_when_no_rise_ratio():
    rows = [{"concept_key": "x", "metrics": {}, "movement_score": 0.1}]
    rf = sm.rank_risers_faders(rows)
    assert rf["degraded"] is True
    assert rf["risers"] == [] and rf["faders"] == []


# --------------------------------------------------------------------------- #
# 3. saturation (distinct advertisers per angle)
# --------------------------------------------------------------------------- #
def _ad_card(eid, advertiser):
    return {"evidence_id": eid, "voice_layer": "ad",
            "verbatim": f"Advertiser: {advertiser}\nHeadline: x\nPrimary text: y"}


def test_saturation_counts_distinct_advertisers_and_flags_commoditized():
    cards = [
        _ad_card("ev_010", "BrandA"),
        _ad_card("ev_011", "BrandB"),
        _ad_card("ev_012", "BrandC"),  # makes the pool >= MIN_ADVERTISERS
    ]
    cards_by_id = {c["evidence_id"]: c for c in cards}
    advertiser_by_id = sm.build_advertiser_index(cards)
    assert advertiser_by_id == {"ev_010": "BrandA", "ev_011": "BrandB", "ev_012": "BrandC"}
    signals = [
        # one angle run by TWO distinct advertisers -> saturated.
        {"concept_key": "convenience", "creator_evidence_ids": [],
         "user_evidence_ids": ["ev_010", "ev_011"]},
        # one angle run by a single advertiser -> not saturated.
        {"concept_key": "premium", "creator_evidence_ids": [],
         "user_evidence_ids": ["ev_012"]},
    ]
    sat = sm.compute_saturation(signals, cards_by_id, advertiser_by_id)
    assert sat["degraded"] is False
    angles = {a["concept_key"]: a for a in sat["angles"]}
    assert angles["convenience"]["n_distinct_advertisers"] == 2
    assert angles["convenience"]["saturated"] is True
    assert angles["premium"]["saturated"] is False


def test_saturation_degrades_on_thin_ad_pool():
    cards = [_ad_card("ev_010", "BrandA"), _ad_card("ev_011", "BrandA")]
    cards_by_id = {c["evidence_id"]: c for c in cards}
    advertiser_by_id = sm.build_advertiser_index(cards)  # 1 distinct advertiser
    signals = [{"concept_key": "x", "creator_evidence_ids": [],
                "user_evidence_ids": ["ev_010", "ev_011"]}]
    sat = sm.compute_saturation(signals, cards_by_id, advertiser_by_id)
    assert sat["degraded"] is True
    assert sat["n_distinct_advertisers_total"] == 1
    assert "thin" in sat["note"]


# --------------------------------------------------------------------------- #
# 4. exposure velocity (time-bin objection cards)
# --------------------------------------------------------------------------- #
def _card(eid, captured_at):
    return {"evidence_id": eid, "voice_layer": "user", "captured_at": captured_at}


def test_exposure_velocity_rising_when_recent_exceeds_prior():
    today = date(2026, 6, 1)
    # window 90d: recent >= 2026-03-03; prior 2025-12-03..2026-03-03.
    cards = [
        _card("ev_001", "2026-05-01"), _card("ev_002", "2026-04-15"),
        _card("ev_003", "2026-03-20"),                     # 3 recent
        _card("ev_004", "2026-01-10"),                     # 1 prior
    ]
    cards_by_id = {c["evidence_id"]: c for c in cards}
    objs = [{"concept_key": "complaint", "frame": "f",
             "user_evidence_ids": ["ev_001", "ev_002", "ev_003", "ev_004"]}]
    ev = sm.compute_exposure_velocity(
        ["ev_001", "ev_002", "ev_003", "ev_004"], cards_by_id,
        today=today, objection_signals=objs)
    assert ev["recent_count"] == 3 and ev["prior_count"] == 1
    assert ev["direction"] == "rising"
    assert ev["degraded"] is False
    assert ev["by_objection"][0]["direction"] == "rising"


def test_exposure_velocity_falling_when_prior_exceeds_recent():
    today = date(2026, 6, 1)
    cards = [
        _card("ev_001", "2026-05-01"),                     # 1 recent
        _card("ev_002", "2026-01-10"), _card("ev_003", "2026-02-10"),  # 2 prior
    ]
    cards_by_id = {c["evidence_id"]: c for c in cards}
    ev = sm.compute_exposure_velocity(
        ["ev_001", "ev_002", "ev_003"], cards_by_id, today=today)
    assert ev["recent_count"] == 1 and ev["prior_count"] == 2
    assert ev["direction"] == "falling"


def test_exposure_velocity_all_recent_is_indeterminate_not_rising():
    # THE honesty guard: an all-recent (empty prior) pool must NOT read 'rising'.
    today = date(2026, 6, 1)
    cards = [_card("ev_001", "2026-05-01"), _card("ev_002", "2026-04-15")]
    cards_by_id = {c["evidence_id"]: c for c in cards}
    ev = sm.compute_exposure_velocity(["ev_001", "ev_002"], cards_by_id, today=today)
    assert ev["direction"] == "indeterminate"
    assert ev["degraded"] is True
    assert "prior window empty" in ev["note"]


def test_exposure_velocity_degrades_on_missing_timestamps():
    cards = {"ev_001": _card("ev_001", ""), "ev_002": _card("ev_002", None)}
    ev = sm.compute_exposure_velocity(["ev_001", "ev_002"], cards)
    assert ev["degraded"] is True
    assert ev["undated_count"] == 2


# --------------------------------------------------------------------------- #
# 5. demand sizing (real DataForSEO levels only)
# --------------------------------------------------------------------------- #
def test_demand_sizing_uses_only_real_levels():
    rows = [
        {"concept_key": "big", "search_term": "big",
         "metrics": {"source": "dataforseo_google_trends", "current": 90.0,
                     "peak": 100.0, "current_pct_of_peak": 90.0},
         "search_classification": "mature"},
        {"concept_key": "noidx", "search_term": "n",
         "metrics": {"source": "none"}, "search_classification": "unknown"},
    ]
    ds = sm.attach_demand_sizing(rows)
    assert ds["degraded"] is False
    assert [s["concept_key"] for s in ds["sized"]] == ["big"]


def test_demand_sizing_degrades_with_no_dataforseo():
    rows = [{"concept_key": "x", "metrics": {"source": "none"},
             "search_classification": "unknown"}]
    ds = sm.attach_demand_sizing(rows)
    assert ds["degraded"] is True


# --------------------------------------------------------------------------- #
# 6. renderer anchoring: stage sections cite only real ids
# --------------------------------------------------------------------------- #
def test_render_stage_sections_cites_only_real_ids():
    signals = [
        {"concept_key": "rise", "classification": "diffusing",
         "search_classification": "rising",
         "gate_decision": {"early_claim_allowed": False},
         "search_trajectory": {"source": "dataforseo_google_trends",
                               "metrics": {"current": 40.0, "peak": 60.0,
                                           "current_pct_of_peak": 66.7,
                                           "rise_ratio": 1.8}},
         "movement_score": 0.7,
         "creator_evidence_ids": ["ev_001"], "user_evidence_ids": ["ev_002"]},
    ]
    cards = [{"evidence_id": "ev_001", "voice_layer": "creator", "verbatim": "x"},
             {"evidence_id": "ev_002", "voice_layer": "user", "verbatim": "y",
              "captured_at": "2026-05-01"}]
    intel = sm.build_intelligence(signals, cards, exposed_ids=set())
    cards_by_id = {c["evidence_id"]: c for c in cards}
    md = sm.render_stage_sections(intel, cards_by_id)
    assert "## the stage map" in md
    assert "## ride now" in md
    assert "## frontrun" in md
    import re
    cited = set(re.findall(r"\bev_\d+\b", md))
    # every cited id is a real card -> anchoring holds in the rendered block.
    assert cited <= {"ev_001", "ev_002"}
    # the rising signal lands in ride_now with its real metric.
    assert "ride_now" in [r["recommended_move"] for r in intel["stage_map"]]


# --------------------------------------------------------------------------- #
# 7. run.py disjointness EXTENSION: an exposed id may not survive in a positive
#    stage section (adverse wins, extended to the new sections).
# --------------------------------------------------------------------------- #
run = _load("run", "run.py")


def test_strip_exposed_from_positive_stage_section():
    md = (
        "## the battleground\n"
        "- **angle**: demand is here (ev_001, ev_900).\n"
        "\n"
        "## where it's exposed\n"
        "- the market contradicts this (ev_900).\n"
    )
    # ev_900 is an exposed id; it must be stripped from the battleground section.
    new_md, stripped = run._strip_exposed_from_positive_stages(md, {"ev_900"})
    assert "ev_900" in stripped
    # battleground no longer cites ev_900, but keeps the clean ev_001.
    battle = new_md.split("## where it's exposed")[0]
    assert "ev_900" not in battle
    assert "ev_001" in battle
    # exposed section still carries ev_900.
    assert "ev_900" in new_md.split("## where it's exposed")[1]


def test_brief_integrity_enforcer_covers_new_sections():
    # the positive-stage header regex must recognize every new section header so
    # the disjointness extension cannot silently skip one.
    for header in ("the stage map", "ride now", "the battleground", "fading",
                   "saturated angles to avoid", "frontrun"):
        assert run._POSITIVE_STAGE_RE.search(f"## {header}\nbody\n"), header



# --------------------------------------------------------------------------- #
# 8. FIX 3: stage-mapped angles with NO real voice evidence are dropped from the
#    actionable sections (never shown with an empty citation).
# --------------------------------------------------------------------------- #
def _row(ck, ev_ids, *, current=70.0, peak=80.0, rr=1.5, term="t",
         move="ride_now", sc="rising"):
    return {
        "concept_key": ck, "frame": "", "search_classification": sc,
        "recommended_move": move, "movement_score": 0.5, "search_term": term,
        "evidence_ids": ev_ids, "n_creators": 0, "n_user_cards": 0,
        "metrics": {"source": "dataforseo_google_trends", "current": current,
                    "peak": peak, "current_pct_of_peak": round(current / peak * 100, 1),
                    "rise_ratio": rr},
    }


def test_drop_unevidenced_filters_empty_and_exposed_only_rows():
    cards_by_id = {"ev_001": {}, "ev_002": {}}
    rows = [
        _row("has-voice", ["ev_001"]),
        _row("empty", []),                       # no ids at all
        _row("exposed-only", ["ev_002"]),        # only an exposed id
        _row("absent", ["ev_999"]),              # id not a real card
    ]
    keep, drop = sm._drop_unevidenced(rows, cards_by_id, exposed_ids={"ev_002"})
    assert [r["concept_key"] for r in keep] == ["has-voice"]
    assert {r["concept_key"] for r in drop} == {"empty", "exposed-only", "absent"}


def test_render_drops_unevidenced_angle_and_notes_it():
    # one angle has voice evidence; one has a search stage but zero voice cards.
    signals = [
        {"concept_key": "real-angle", "classification": "diffusing",
         "search_classification": "rising", "search_term": "term-a",
         "gate_decision": {"early_claim_allowed": False},
         "search_trajectory": {"source": "dataforseo_google_trends",
                               "metrics": {"current": 70.0, "peak": 80.0,
                                           "current_pct_of_peak": 87.5, "rise_ratio": 1.5}},
         "movement_score": 0.8, "creator_evidence_ids": ["ev_001"], "user_evidence_ids": []},
        {"concept_key": "ghost-angle", "classification": "established",
         "search_classification": "rising", "search_term": "term-b",
         "gate_decision": {"early_claim_allowed": False},
         "search_trajectory": {"source": "dataforseo_google_trends",
                               "metrics": {"current": 65.0, "peak": 80.0,
                                           "current_pct_of_peak": 81.2, "rise_ratio": 1.4}},
         "movement_score": 0.5, "creator_evidence_ids": [], "user_evidence_ids": []},
    ]
    cards = [{"evidence_id": "ev_001", "voice_layer": "creator", "verbatim": "x"}]
    cards_by_id = {c["evidence_id"]: c for c in cards}
    intel = sm.build_intelligence(signals, cards, exposed_ids=set())
    md = sm.render_stage_sections(intel, cards_by_id, exposed_ids=set())
    # the evidenced angle is present; the ghost angle is NOT an actionable row.
    table = md.split("## ride now")[0]
    assert "real-angle" in table
    # ghost-angle appears ONLY in the dropped note, never as an actionable row.
    assert "no voice evidence yet" in md
    assert "ghost-angle" in md.split("no voice evidence yet")[1]
    # no empty "()" citation artifact anywhere.
    assert "()" not in md


# --------------------------------------------------------------------------- #
# 9. FIX 2: angles that resolve to the SAME term + identical metrics collapse to
#    ONE row, labeled category-level, instead of N repeated identical rows.
# --------------------------------------------------------------------------- #
def test_collapse_identical_demand_groups_same_term_and_metric():
    rows = [
        _row("a", ["ev_001"], term="magnesium glycinate", current=74.8, rr=1.42),
        _row("b", ["ev_002"], term="magnesium glycinate", current=74.8, rr=1.42),
        _row("c", ["ev_003"], term="magnesium glycinate", current=74.8, rr=1.42),
        _row("d", ["ev_004"], term="magnesium glycinate stomach", current=71.0, rr=2.2),
    ]
    groups = sm._collapse_identical_demand(rows)
    # the three identical-metric same-term rows collapse into one group.
    sizes = sorted(len(g["rows"]) for g in groups)
    assert sizes == [1, 3]
    big = [g for g in groups if len(g["rows"]) == 3][0]
    assert {r["concept_key"] for r in big["rows"]} == {"a", "b", "c"}
    assert big["term"] == "magnesium glycinate"


def test_render_collapses_identical_rows_not_repeated():
    cards_by_id = {f"ev_00{i}": {} for i in range(1, 5)}
    rows = [
        _row("a", ["ev_001"], term="mag", current=74.8, rr=1.42),
        _row("b", ["ev_002"], term="mag", current=74.8, rr=1.42),
        _row("c", ["ev_003"], term="mag", current=74.8, rr=1.42),
    ]
    intel = {"stage_map": rows,
             "by_move": {sm.MOVE_RIDE_NOW: rows},
             "demand_sizing": {"degraded": True, "note": "n/a"},
             "saturation": {"degraded": True, "note": "n/a", "angles": []}}
    md = sm.render_stage_sections(intel, cards_by_id, exposed_ids=set())
    # the identical metric string appears ONCE in the stage-map table, not 3x.
    table = md.split("## ride now")[0]
    assert table.count("74.8/100") == 1
    # the collapsed row names all three angles and labels it category-level.
    assert "3 angles on the same 'mag' demand curve" in table
    assert "category-level demand (head term: mag)" in table
