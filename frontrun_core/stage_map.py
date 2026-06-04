#!/usr/bin/env python3
"""stage_map.py -- the CATEGORY STAGE-MAP + mature-brand intelligence layer.

Frontrun's original framing hunts for the rare pre-wave "frontrun" call (roughly
1 term in 200, and only in fast categories). For the MATURE brand -- which is
most of the market -- that hunt returns an empty foresight: "no frontrun found."
This module turns the same gated signals into broad, defensible value for a
mature brand by surfacing the WHOLE stage map, not just the pre-wave slice.

The search-trajectory gate (frontrun_core/search_gate.py) already classifies
every term's SEARCH demand into pre_wave / rising / mature / declining / unknown.
Each stage implies a different operator move:

    pre_wave   -> frontrun       (the rare bonus: creators active, search flat)
    rising     -> ride_now       (get in before saturation; market moves WITH you)
    mature     -> win_the_fight  (the battleground: demand is here, win on language)
    declining  -> cut            (past its moment; stop spending here)
    unknown    -> watch          (search stage unverified; do not over-claim)

On top of the stage map this module computes four mature-brand signals, each
ANCHORED to real evidence so it can never fabricate a number:

  RISERS vs FADERS   -- ranked by the gate's real rise_ratio (recent/earlier
                        search-window average). "get in / get out."
  SATURATION         -- count of DISTINCT advertisers running each angle in the
                        ad library (voice_layer=ad). Many distinct advertisers ->
                        commoditized -> "your creative will blend in." Degrades to
                        an explicit thin-pool note when the ad pool is small.
  EXPOSURE VELOCITY  -- time-bin the adverse/objection cards by captured_at
                        (recent window vs prior). Objections whose mention
                        frequency is RISING are the freshest wedge. Degrades to an
                        explicit note when timestamps are missing.
  DEMAND SIZING      -- attach the real per-term search metric the gate already
                        fetched (current 0..100 level / peak / pct-of-peak from
                        DataForSEO) so the operator sees which sub-angles carry the
                        most capturable demand. Degrades when no DataForSEO value.

HONESTY BAR (non-negotiable). Every number rendered into the brief by this module
traces to ONE of: a real distinct-advertiser COUNT from ad cards, a real
captured_at TIMESTAMP BIN, or a real DataForSEO STAGE/metric. There are NO
fabricated velocity / saturation / lead numbers. Where a signal cannot be
computed (thin ad pool, missing timestamps, no DataForSEO key) this module says
so explicitly via a `degraded`/`note` field and renders the section as a stated
limitation, never an invented figure. The rendered sections cite evidence ids
inline (ev_###) exactly like the rest of the brief, so the existing
brief-integrity enforcer (anchoring, no-claim-in-two-sections) covers them too.

Zero dependencies beyond the Python standard library. Pure functions over the
already-collected signals + cards, so it runs even when the LLM brief and the
DataForSEO search gate are unavailable (it just degrades the relevant section).
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

# --------------------------------------------------------------------------- #
# Stage -> move mapping (deterministic, the core of the stage map)
# --------------------------------------------------------------------------- #
# The five honest moves. Keep these strings stable: tests and the brief headers
# key off them.
MOVE_FRONTRUN = "frontrun"          # pre_wave + creators active (the rare call)
MOVE_RIDE_NOW = "ride_now"          # rising: get in before saturation
MOVE_WIN_THE_FIGHT = "win_the_fight"  # mature: the battleground
MOVE_CUT = "cut"                    # declining: stop spending
MOVE_WATCH = "watch"                # unknown: search stage unverified

# Human-readable one-liners per move, used in the rendered stage-map overview.
MOVE_LABEL = {
    MOVE_FRONTRUN: "frontrun (pre-wave): creators active while search is still flat",
    MOVE_RIDE_NOW: "ride now (rising): demand is climbing, get in before it saturates",
    MOVE_WIN_THE_FIGHT: "win the fight (mature): demand is here, win on language not novelty",
    MOVE_CUT: "cut (declining): demand peaked and is fading, stop spending to teach it",
    MOVE_WATCH: "watch (unverified): search stage unknown, do not over-claim either way",
}


def recommended_move(search_classification: str, *,
                     early_claim_allowed: bool = False) -> str:
    """Map a signal's SEARCH-trajectory class to the recommended operator move.

    This is the single source of truth for the stage->move mapping. It keys off
    the gated SEARCH classification (the honest one), not the voice-only class.

    Rules:
      pre_wave  -> frontrun, but ONLY if the gate actually cleared an early claim
                   (creators active + search flat). A pre_wave term with no
                   creator signal to lead it is not a frontrun call -> watch.
      rising    -> ride_now
      mature    -> win_the_fight
      declining -> cut
      anything else (unknown / missing) -> watch
    """
    sc = (search_classification or "unknown").strip().lower()
    if sc == "pre_wave":
        return MOVE_FRONTRUN if early_claim_allowed else MOVE_WATCH
    if sc == "rising":
        return MOVE_RIDE_NOW
    if sc == "mature":
        return MOVE_WIN_THE_FIGHT
    if sc == "declining":
        return MOVE_CUT
    return MOVE_WATCH


# --------------------------------------------------------------------------- #
# Per-signal stage rows (the STAGE MAP overview)
# --------------------------------------------------------------------------- #
def _signal_metrics(signal: dict) -> dict:
    """Pull the REAL, gate-computed metrics off a signal's search_trajectory.

    Returns only numbers that actually exist (no fabrication). Missing values are
    left out so the renderer can say 'unverified' rather than print a fake 0."""
    traj = signal.get("search_trajectory") or {}
    m = traj.get("metrics") or {}
    out = {}
    for k in ("current", "peak", "current_pct_of_peak", "rise_ratio",
              "recent_avg", "earlier_avg", "peak_month", "n_months"):
        v = m.get(k)
        if v is not None:
            out[k] = v
    out["source"] = traj.get("source", "none")
    return out


def build_stage_map(signals: list) -> list:
    """Build the per-signal stage-map rows. Mutates each signal in place to carry
    `recommended_move` + `stage_metrics`, and returns the ordered rows.

    Every row carries the REAL search class, the move, the gate metrics that
    actually exist, and the signal's own anchored evidence ids. No numbers are
    invented: a term with no DataForSEO data simply has `search_classification`
    'unknown' and move 'watch'."""
    rows = []
    for s in signals:
        if not isinstance(s, dict):
            continue
        sc = s.get("search_classification", "unknown")
        gd = s.get("gate_decision") or {}
        early = bool(gd.get("early_claim_allowed"))
        move = recommended_move(sc, early_claim_allowed=early)
        metrics = _signal_metrics(s)
        s["recommended_move"] = move
        s["stage_metrics"] = metrics
        rows.append({
            "concept_key": s.get("concept_key", ""),
            "frame": s.get("frame", ""),
            "search_classification": sc,
            "voice_classification": s.get("classification", ""),
            "gated_classification": s.get("gated_classification", s.get("classification", "")),
            "recommended_move": move,
            "movement_score": s.get("movement_score", 0),
            "search_term": s.get("search_term", ""),
            "metrics": metrics,
            "evidence_ids": list(dict.fromkeys(
                (s.get("creator_evidence_ids") or []) + (s.get("user_evidence_ids") or [])
            )),
            "n_creators": s.get("n_creators", 0),
            "n_user_cards": s.get("n_user_cards", 0),
        })
    return rows


def group_by_move(rows: list) -> dict:
    """Group stage-map rows by recommended_move, each list ranked by
    movement_score desc."""
    by_move: dict[str, list] = {}
    for r in rows:
        by_move.setdefault(r["recommended_move"], []).append(r)
    for lst in by_move.values():
        lst.sort(key=lambda r: r.get("movement_score", 0), reverse=True)
    return by_move


# --------------------------------------------------------------------------- #
# RISERS vs FADERS (ranked by the gate's REAL rise_ratio)
# --------------------------------------------------------------------------- #
def rank_risers_faders(rows: list, *, rise_threshold: float = 1.40,
                       fade_threshold: float = 0.80) -> dict:
    """Rank signals by the gate's real rise_ratio (recent search-window avg /
    earlier window avg). > rise_threshold => momentum up (riser). < fade_threshold
    => momentum down (fader). Only rows whose search stage was actually computed
    (a real rise_ratio exists) qualify; the rest are 'unscored' and reported as
    such, never invented.

    Returns {risers, faders, unscored, degraded, note}."""
    scored, unscored = [], []
    for r in rows:
        rr = (r.get("metrics") or {}).get("rise_ratio")
        if isinstance(rr, (int, float)):
            scored.append((rr, r))
        else:
            unscored.append(r)

    risers = [r for rr, r in sorted(scored, key=lambda x: x[0], reverse=True)
              if rr_is(rr, ">=", rise_threshold)]
    faders = [r for rr, r in sorted(scored, key=lambda x: x[0])
              if rr_is(rr, "<", fade_threshold)]

    degraded = len(scored) == 0
    if degraded:
        note = ("no search rise_ratio available for any signal (no DataForSEO key "
                "or no trends data); risers/faders unscored.")
    else:
        note = (f"{len(scored)} signal(s) carry a real search rise_ratio; "
                f"{len(unscored)} unscored (search stage unverified).")
    return {
        "risers": risers,
        "faders": faders,
        "unscored": unscored,
        "degraded": degraded,
        "note": note,
    }


def rr_is(value, op: str, threshold: float) -> bool:
    """Tiny comparison helper that tolerates None safely."""
    if not isinstance(value, (int, float)):
        return False
    if op == ">=":
        return value >= threshold
    if op == "<":
        return value < threshold
    return False


# --------------------------------------------------------------------------- #
# SATURATION (distinct advertisers per angle in the ad library)
# --------------------------------------------------------------------------- #
_ADVERTISER_RE = re.compile(r"(?im)^\s*advertiser\s*:\s*(.+?)\s*$")


def advertiser_for_card(card: dict, raw_text_by_source: dict | None = None) -> str | None:
    """Recover the ad advertiser name for an ad card.

    The ad collector writes each ad's text as 'Advertiser: <name>\\nHeadline: ...'
    into the raw pool. The evidence card keeps `source_id`, so we look the raw
    text up by source_id and parse the leading 'Advertiser:' line. Falls back to
    scanning the card's own verbatim if the source text is unavailable. Returns
    None when no advertiser can be recovered (never invents one)."""
    if (card.get("voice_layer") or "") != "ad":
        return None
    texts = []
    sid = card.get("source_id")
    if raw_text_by_source and sid in raw_text_by_source:
        texts.append(raw_text_by_source[sid] or "")
    texts.append(card.get("verbatim") or "")
    for t in texts:
        m = _ADVERTISER_RE.search(t or "")
        if m:
            name = m.group(1).strip()
            if name and name.lower() not in ("unknown advertiser", "unknown"):
                return name
    return None


def build_advertiser_index(cards: list, raw_pool: list | None = None) -> dict:
    """Return {evidence_id: advertiser_name} for every ad card we can attribute.

    `raw_pool` is the parsed raw-pool.jsonl entries (each carrying source_id +
    full 'Advertiser:'-prefixed text). When supplied, advertiser recovery is
    exact; without it we fall back to the card verbatim."""
    raw_text_by_source = {}
    for entry in (raw_pool or []):
        sid = entry.get("source_id")
        if sid:
            raw_text_by_source[sid] = entry.get("text") or ""
    idx = {}
    for c in cards:
        if (c.get("voice_layer") or "") != "ad":
            continue
        adv = advertiser_for_card(c, raw_text_by_source)
        if adv:
            idx[c["evidence_id"]] = adv
    return idx


# An ad-pool with fewer than this many DISTINCT advertisers cannot support a
# 'this angle is commoditized across the market' claim -- we degrade and say so.
MIN_ADVERTISERS_FOR_SATURATION = 3
# Within the (already small) ad pool, an angle run by this many distinct
# advertisers is flagged commoditized/saturated.
SATURATED_DISTINCT_ADVERTISERS = 2


def compute_saturation(signals: list, cards_by_id: dict,
                       advertiser_by_id: dict) -> dict:
    """Count DISTINCT advertisers running each angle in the ad library.

    An angle's ad evidence = the ad-layer cards among that signal's member ids
    (creator/user ids never count; only voice_layer=ad). We count the number of
    DISTINCT advertiser names. An angle with >= SATURATED_DISTINCT_ADVERTISERS
    distinct advertisers is flagged 'saturated' -> your creative will blend in.

    Degrades gracefully: if the whole ad pool has fewer than
    MIN_ADVERTISERS_FOR_SATURATION distinct advertisers, we cannot claim
    market-wide commoditization and say so (degraded=True, note set). Every count
    is a real distinct-advertiser count over real ad evidence ids; nothing is
    invented.

    Returns {angles:[...], degraded, n_distinct_advertisers_total, note}."""
    total_distinct = len(set(advertiser_by_id.values()))
    angles = []
    for s in signals:
        if not isinstance(s, dict):
            continue
        members = list(dict.fromkeys(
            (s.get("creator_evidence_ids") or []) + (s.get("user_evidence_ids") or [])
        ))
        ad_ids = [e for e in members
                  if (cards_by_id.get(e) or {}).get("voice_layer") == "ad"]
        advs = {advertiser_by_id[e] for e in ad_ids if e in advertiser_by_id}
        if not ad_ids:
            continue
        angles.append({
            "concept_key": s.get("concept_key", ""),
            "frame": s.get("frame", ""),
            "ad_evidence_ids": ad_ids,
            "advertisers": sorted(advs),
            "n_distinct_advertisers": len(advs),
            "saturated": len(advs) >= SATURATED_DISTINCT_ADVERTISERS,
        })
    angles.sort(key=lambda a: a["n_distinct_advertisers"], reverse=True)

    degraded = total_distinct < MIN_ADVERTISERS_FOR_SATURATION
    if degraded:
        note = (f"ad pool is thin: only {total_distinct} distinct advertiser(s) "
                f"in the whole pull (need >= {MIN_ADVERTISERS_FOR_SATURATION} to "
                f"call an angle commoditized market-wide). reporting per-angle ad "
                f"presence as a directional read only, not a saturation verdict.")
    else:
        n_sat = sum(1 for a in angles if a["saturated"])
        note = (f"{total_distinct} distinct advertisers in the ad pull; "
                f"{n_sat} angle(s) run by >= {SATURATED_DISTINCT_ADVERTISERS} "
                f"distinct advertisers (flagged saturated).")
    return {
        "angles": angles,
        "n_distinct_advertisers_total": total_distinct,
        "degraded": degraded,
        "note": note,
    }


# --------------------------------------------------------------------------- #
# EXPOSURE VELOCITY (time-bin adverse/objection cards by captured_at)
# --------------------------------------------------------------------------- #
def _parse_date(s: str) -> date | None:
    if not s:
        return None
    s = str(s)[:10]
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return None


def compute_exposure_velocity(exposed_ids, cards_by_id: dict, *,
                              today: date | None = None,
                              window_days: int = 90,
                              objection_signals: list | None = None) -> dict:
    """Time-bin the adverse/objection (exposed) cards by captured_at into a RECENT
    window (last `window_days`) vs a PRIOR window of equal length, and flag whose
    mention frequency is RISING -> the freshest wedge.

    The `exposed_ids` are exactly the ids the brief is allowed to cite under
    'where you're exposed' (competitor weakness + live objections), computed
    deterministically upstream. We optionally group them by their home objection
    signal (concept_key) when `objection_signals` is given, so the renderer can
    name WHICH objection is accelerating; otherwise we report the pool as a whole.

    Degrades gracefully: cards with no/invalid captured_at are counted as
    'undated' and excluded from the velocity math, and if FEWER than 2 dated
    exposed cards exist we cannot bin at all (degraded=True, note set). Every
    count is a real timestamp bin; rising/falling is a real recent-vs-prior
    comparison; nothing is fabricated.

    Returns {recent_count, prior_count, undated_count, direction, by_objection,
             degraded, note, window_days, recent_since, prior_since}."""
    today = today or date.today()
    recent_cut = today - timedelta(days=window_days)
    prior_cut = today - timedelta(days=2 * window_days)

    exposed_ids = [e for e in exposed_ids if e in cards_by_id]
    recent, prior, undated = [], [], []
    for e in exposed_ids:
        d = _parse_date((cards_by_id[e] or {}).get("captured_at", ""))
        if d is None:
            undated.append(e)
        elif d >= recent_cut:
            recent.append(e)
        elif d >= prior_cut:
            prior.append(e)
        # older than prior window: counted as dated-but-out-of-window (ignored in
        # the recent-vs-prior comparison, still not fabricated).

    dated_total = len(recent) + len(prior)
    # An empty PRIOR window means every dated card lands in the recent window, so
    # a recent-vs-prior comparison is uninformative (it is a data-window artifact,
    # not a real trend). We must NOT call that 'rising'. We require at least one
    # card in EACH window before we will assert a direction; otherwise the
    # velocity is 'indeterminate' and we say so. This keeps us from manufacturing a
    # rising-objection claim out of a short, all-recent pool.
    both_windows_populated = len(recent) > 0 and len(prior) > 0
    degraded = (dated_total < 2) or (not both_windows_populated)
    direction = "flat"
    if both_windows_populated:
        if len(recent) > len(prior):
            direction = "rising"
        elif len(recent) < len(prior):
            direction = "falling"
        else:
            direction = "flat"
    else:
        direction = "indeterminate"

    # Optional per-objection breakdown so we can name the freshest wedge.
    by_objection = []
    if objection_signals:
        for s in objection_signals:
            sids = [e for e in (s.get("user_evidence_ids") or []) if e in exposed_ids]
            if not sids:
                continue
            r = [e for e in sids
                 if (_d := _parse_date((cards_by_id[e] or {}).get("captured_at", "")))
                 and _d >= recent_cut]
            p = [e for e in sids
                 if (_d := _parse_date((cards_by_id[e] or {}).get("captured_at", "")))
                 and recent_cut > _d >= prior_cut]
            # same rule: a direction is only meaningful when BOTH windows have a
            # card. An all-recent objection is 'indeterminate', never 'rising'.
            if len(r) > 0 and len(p) > 0:
                obj_dir = "rising" if len(r) > len(p) else ("falling" if len(r) < len(p) else "flat")
            else:
                obj_dir = "indeterminate"
            by_objection.append({
                "concept_key": s.get("concept_key", ""),
                "frame": s.get("frame", ""),
                "recent_ids": r,
                "prior_ids": p,
                "recent_count": len(r),
                "prior_count": len(p),
                "direction": obj_dir,
            })
        # freshest first: rising objections by recent_count, then everything else.
        by_objection.sort(
            key=lambda o: (o["direction"] == "rising", o["recent_count"]),
            reverse=True,
        )

    if degraded:
        if undated and not (recent or prior):
            note = (f"{len(undated)} exposed card(s) carry no usable captured_at; "
                    f"cannot time-bin objection velocity. reporting objections "
                    f"unranked.")
        elif len(prior) == 0 and len(recent) > 0:
            note = (f"all {len(recent)} dated exposed card(s) fall in the recent "
                    f"{window_days}-day window (prior window empty); cannot "
                    f"establish a recent-vs-prior trend. reporting objections "
                    f"unranked, NOT as rising.")
        else:
            note = ("too few dated exposed cards to compute recent-vs-prior "
                    "velocity. reporting objections unranked.")
    else:
        note = (f"{dated_total} dated exposed card(s) over a {window_days}-day "
                f"window: {len(recent)} recent vs {len(prior)} prior -> "
                f"{direction}. {len(undated)} undated (excluded).")
    return {
        "recent_count": len(recent),
        "prior_count": len(prior),
        "undated_count": len(undated),
        "recent_ids": recent,
        "prior_ids": prior,
        "direction": direction,
        "by_objection": by_objection,
        "degraded": degraded,
        "note": note,
        "window_days": window_days,
        "recent_since": recent_cut.isoformat(),
        "prior_since": prior_cut.isoformat(),
    }


# --------------------------------------------------------------------------- #
# DEMAND SIZING (real per-term search metric, where the gate has it)
# --------------------------------------------------------------------------- #
def attach_demand_sizing(rows: list) -> dict:
    """Attach the real per-term DataForSEO demand metric to each stage-map row.

    The gate already fetched a 0..100 trends level (current) + peak + pct-of-peak
    per term. We surface those as the relative demand size so the operator knows
    which sub-angles carry the most capturable demand. We do NOT invent absolute
    search-volume numbers (the gate's series is the normalized 0..100 Trends
    scale); we present it as a RELATIVE current-demand index and say so.

    Returns {sized:[...rows with a real current level...], degraded, note}.
    Degrades when no row has a real DataForSEO source."""
    sized = []
    for r in rows:
        m = r.get("metrics") or {}
        if m.get("source") == "dataforseo_google_trends" and isinstance(m.get("current"), (int, float)):
            sized.append({
                "concept_key": r["concept_key"],
                "search_term": r.get("search_term", ""),
                "current": m["current"],
                "peak": m.get("peak"),
                "current_pct_of_peak": m.get("current_pct_of_peak"),
                "search_classification": r.get("search_classification"),
            })
    sized.sort(key=lambda x: x["current"], reverse=True)
    degraded = len(sized) == 0
    if degraded:
        note = ("no DataForSEO demand level for any term (no key or no data); "
                "demand sizing unavailable.")
    else:
        note = (f"{len(sized)} term(s) carry a real DataForSEO current-demand index "
                f"(0..100 Google Trends scale, relative not absolute volume).")
    return {"sized": sized, "degraded": degraded, "note": note}


# --------------------------------------------------------------------------- #
# Top-level: build the whole mature-brand intelligence bundle
# --------------------------------------------------------------------------- #
def build_intelligence(signals: list, cards: list, exposed_ids,
                       *, raw_pool: list | None = None,
                       objection_signals: list | None = None,
                       today: date | None = None) -> dict:
    """One call that produces the full stage-map + mature-brand intelligence
    bundle from the already-gated signals, the evidence cards, and the
    deterministically-computed exposed-id set.

    Returns a dict with: stage_map (rows), by_move, risers_faders, saturation,
    exposure_velocity, demand_sizing. Every figure inside is anchored to a real
    advertiser count, a real timestamp bin, or a real DataForSEO metric, with an
    explicit degraded/note wherever a signal could not be computed."""
    cards_by_id = {c["evidence_id"]: c for c in cards if c.get("evidence_id")}
    rows = build_stage_map(signals)
    by_move = group_by_move(rows)
    advertiser_by_id = build_advertiser_index(cards, raw_pool=raw_pool)
    return {
        "stage_map": rows,
        "by_move": by_move,
        "risers_faders": rank_risers_faders(rows),
        "saturation": compute_saturation(signals, cards_by_id, advertiser_by_id),
        "exposure_velocity": compute_exposure_velocity(
            exposed_ids, cards_by_id, today=today,
            objection_signals=objection_signals),
        "demand_sizing": attach_demand_sizing(rows),
        "advertiser_by_id": advertiser_by_id,
        "move_counts": {m: len(v) for m, v in by_move.items()},
    }


# --------------------------------------------------------------------------- #
# Renderer: deterministic markdown for the stage-appropriate brief sections.
# --------------------------------------------------------------------------- #
# These sections are written IN CODE, not by the LLM, so every number is a real
# count/bin/metric and can never be a fabrication. Each factual line cites the
# real evidence ids inline (ev_###) so the brief-integrity enforcer's anchoring +
# disjointness checks cover them exactly like the LLM-written sections.
#
# HEADER CONTRACT (the enforcer keys off these exact lowercase headers):
#   ## the stage map
#   ## ride now
#   ## the battleground
#   ## fading
#   ## saturated angles to avoid
#   ## frontrun
# 'where you're exposed' is rendered by run.py alongside the LLM exposed section;
# the exposure-velocity ORDERING produced here is injected there.

# Cap how many ids/rows we print so the deterministic block stays operator-tight.
_MAX_ROWS = 12
_MAX_IDS_PER_LINE = 4


def _fmt_ids(ids: list, cards_by_id: dict, limit: int = _MAX_IDS_PER_LINE) -> str:
    """Render a citation group '(ev_001, ev_002)' from real, existing ids only.
    De-dupes while preserving first-seen order (a collapsed multi-angle row can
    otherwise repeat a shared id)."""
    real = [e for e in dict.fromkeys(ids) if e in cards_by_id][:limit]
    return f"({', '.join(real)})" if real else ""


def _actionable_ids(row: dict, cards_by_id: dict, exposed_ids: set) -> list:
    """FIX 3: the evidence ids a positive stage section may actually cite for a row.

    An actionable angle must carry >=1 real VOICE evidence card behind it. An id
    counts only when it (a) resolves to a real card and (b) is NOT an exposed /
    adverse id (those are stripped from positive sections anyway -- adverse wins).
    A stage-mapped angle that survives with ZERO such ids has a search stage but no
    voice evidence to act on; it is not actionable and must be DROPPED from the
    stage map / ride-now / battleground / fading sections, never shown with an
    empty '()' citation as if it were a finding."""
    return [e for e in (row.get("evidence_ids") or [])
            if e in cards_by_id and e not in exposed_ids]


def _drop_unevidenced(rows: list, cards_by_id: dict, exposed_ids: set) -> tuple[list, list]:
    """Partition rows into (actionable, dropped) by the >=1-real-evidence rule."""
    keep, drop = [], []
    for r in rows:
        (keep if _actionable_ids(r, cards_by_id, exposed_ids) else drop).append(r)
    return keep, drop


def _demand_signature(row: dict) -> tuple | None:
    """A hashable key identifying a row's SEARCH demand: (term, current, peak,
    pct_of_peak, rise_ratio). Two rows that share this key resolved to the SAME
    head term and carry byte-identical metrics, so presenting them as independent
    findings is misleading. Returns None when the row carries no real demand
    metric (nothing to collapse on)."""
    m = row.get("metrics") or {}
    if m.get("source") != "dataforseo_google_trends" or m.get("current") is None:
        return None
    term = (row.get("search_term") or "").strip().lower()
    return (term, m.get("current"), m.get("peak"),
            m.get("current_pct_of_peak"), m.get("rise_ratio"))


def _collapse_identical_demand(rows: list) -> list:
    """FIX 2: group rows that ride the IDENTICAL demand curve (same head term +
    identical metrics) so they render as ONE collapsed finding instead of N
    repeated rows. Preserves input order: each group is anchored at the first row
    that introduced its signature; rows with no collapsible metric (or a unique
    metric) stay as singleton groups. Returns a list of
    {'term': str, 'rows': [row, ...]} in first-seen order."""
    groups: list[dict] = []
    by_sig: dict[tuple, dict] = {}
    for r in rows:
        sig = _demand_signature(r)
        if sig is None:
            groups.append({"term": (r.get("search_term") or "").strip(), "rows": [r]})
            continue
        g = by_sig.get(sig)
        if g is None:
            g = {"term": (r.get("search_term") or "").strip(), "rows": []}
            by_sig[sig] = g
            groups.append(g)
        g["rows"].append(r)
    return groups


def _render_collapsed_bullet(grp: dict, cards_by_id: dict, exposed_ids: set) -> str:
    """Render ONE bullet for a (possibly collapsed) demand group. A singleton
    reads as before; a multi-angle group names every angle on the shared curve and
    labels the metric as category-level so it is never read as angle-specific.
    Cites only actionable (real, non-exposed) ids -- adverse ids never leak in."""
    members = grp["rows"]
    metric = _move_metric_phrase(members[0].get("metrics", {}))
    ids = [e for r in members for e in _actionable_ids(r, cards_by_id, exposed_ids)]
    cites = _fmt_ids(ids, cards_by_id)
    if len(members) == 1:
        return f"- **{members[0]['concept_key']}**: {metric}. {cites}"
    angles = ", ".join(m["concept_key"] for m in members)
    term = grp["term"]
    return (f"- **{len(members)} angles ride the same '{term}' demand curve** "
            f"({angles}): category-level demand (head term: {term}). {metric}. {cites}")


def _move_metric_phrase(metrics: dict) -> str:
    """A short, HONEST metric phrase for a stage-map row. Only prints numbers that
    actually exist; otherwise states the stage is unverified."""
    if metrics.get("source") == "dataforseo_google_trends" and "current" in metrics:
        bits = [f"demand index {metrics['current']}/100"]
        if metrics.get("current_pct_of_peak") is not None:
            bits.append(f"{metrics['current_pct_of_peak']}% of its own peak")
        if isinstance(metrics.get("rise_ratio"), (int, float)):
            bits.append(f"rise_ratio {metrics['rise_ratio']}")
        return ", ".join(bits)
    return "search stage unverified (no DataForSEO key/data)"


def render_stage_sections(intel: dict, cards_by_id: dict,
                          *, exposed_ids: set | None = None) -> str:
    """Render the deterministic stage-map brief sections as markdown.

    Returns a markdown string with the headers above. Pure: cites only real ids,
    prints only real numbers, and states a limitation wherever a signal degraded.
    """
    exposed_ids = exposed_ids or set()
    rows = intel.get("stage_map", [])
    by_move = intel.get("by_move", {})
    out = []

    # FIX 3: drop stage-mapped angles with no real voice evidence behind them.
    # An angle whose only ids are exposed/adverse (stripped from positive sections)
    # or absent from the cards is not actionable and must not appear as a finding.
    rows, dropped_rows = _drop_unevidenced(rows, cards_by_id, exposed_ids)

    # ---- THE STAGE MAP: the overview, every angle -> stage -> move ---------- #
    out.append("## the stage map")
    out.append("")
    out.append("the whole category, by where each angle sits in its search-demand "
               "life and the move that implies. search stage comes from the "
               "DataForSEO trajectory gate; 'unverified' means no search data was "
               "available (no fabricated stage). only angles carrying real voice "
               "evidence are listed.")
    out.append("")
    out.append("| angle | stage | move | metric | evidence |")
    out.append("|---|---|---|---|---|")
    # FIX 2: collapse angles that resolve to the SAME search term AND the SAME
    # metrics into ONE row, so 7 identical 74.8/100 lines do not read as 7
    # independent findings. The collapsed row names every angle riding that one
    # demand curve. Distinct-metric rows are printed individually as before.
    for grp in _collapse_identical_demand(rows[:_MAX_ROWS]):
        members = grp["rows"]
        cites = _fmt_ids(
            [e for r in members for e in _actionable_ids(r, cards_by_id, exposed_ids)],
            cards_by_id,
        )
        metric = _move_metric_phrase(members[0].get("metrics", {}))
        if len(members) == 1:
            r0 = members[0]
            out.append(
                f"| {r0['concept_key']} | {r0['search_classification']} | "
                f"{r0['recommended_move']} | {metric} | {cites} |"
            )
        else:
            angles = ", ".join(m["concept_key"] for m in members)
            term = grp["term"]
            label = (f"{len(members)} angles on the same '{term}' demand curve "
                     f"({angles})")
            out.append(
                f"| {label} | {members[0]['search_classification']} | "
                f"{members[0]['recommended_move']} | "
                f"category-level demand (head term: {term}). {metric} | {cites} |"
            )
    if dropped_rows:
        names = ", ".join(d["concept_key"] for d in dropped_rows[:_MAX_ROWS])
        out.append("")
        out.append(f"_dropped from the stage map (search signal, no voice evidence "
                   f"yet): {names}. these carry a search stage but zero voice cards, "
                   f"so they are not actionable angles._")
    out.append("")

    # ---- RIDE NOW (rising) -------------------------------------------------- #
    out.append("## ride now")
    out.append("")
    risers, _ = _drop_unevidenced(by_move.get(MOVE_RIDE_NOW, []), cards_by_id, exposed_ids)
    if risers:
        out.append("rising search demand. get in before it saturates. the market is "
                   "moving WITH you, so do not claim 'ahead of the market'.")
        for grp in _collapse_identical_demand(risers[:_MAX_ROWS]):
            out.append(_render_collapsed_bullet(grp, cards_by_id, exposed_ids))
    else:
        out.append("no angle is in a verified rising search stage in this pull "
                   "(none cleared the gate's rise threshold, or search stage was "
                   "unverified, or no angle carries voice evidence). nothing to "
                   "ride yet.")
    out.append("")

    # ---- THE BATTLEGROUND (mature) ----------------------------------------- #
    out.append("## the battleground")
    out.append("")
    mature, _ = _drop_unevidenced(by_move.get(MOVE_WIN_THE_FIGHT, []), cards_by_id, exposed_ids)
    demand = intel.get("demand_sizing", {})
    if mature:
        out.append("mature search demand: this is where the buyers already are. you "
                   "win here on language and on answering objections, not on novelty. "
                   "do not sell it as 'early' or 'ahead'.")
        for grp in _collapse_identical_demand(mature[:_MAX_ROWS]):
            out.append(_render_collapsed_bullet(grp, cards_by_id, exposed_ids))
    else:
        out.append("no angle is in a verified mature search stage in this pull "
                   "(search stage unverified for all, or none classified mature, or "
                   "no angle carries voice evidence).")
    # demand sizing line (real DataForSEO index, relative not absolute)
    if not demand.get("degraded"):
        top = demand.get("sized", [])[:3]
        if top:
            sizes = "; ".join(f"{t['concept_key']} ({t['current']}/100)" for t in top)
            out.append("")
            out.append(f"most capturable demand by relative search index: {sizes}. "
                       f"({demand.get('note')})")
    else:
        out.append("")
        out.append(f"demand sizing: {demand.get('note')}")
    out.append("")

    # ---- FADING (declining) ------------------------------------------------- #
    out.append("## fading")
    out.append("")
    faders, _ = _drop_unevidenced(by_move.get(MOVE_CUT, []), cards_by_id, exposed_ids)
    if faders:
        out.append("declining search demand: peaked and fading. cut spend here, do "
                   "not pay to teach a category that is on its way down.")
        for grp in _collapse_identical_demand(faders[:_MAX_ROWS]):
            out.append(_render_collapsed_bullet(grp, cards_by_id, exposed_ids))
    else:
        out.append("no angle is in a verified declining search stage in this pull "
                   "(or no declining angle carries voice evidence).")
    out.append("")

    # ---- SATURATED ANGLES TO AVOID (ad convergence) ------------------------ #
    out.append("## saturated angles to avoid")
    out.append("")
    sat = intel.get("saturation", {})
    if sat.get("degraded"):
        out.append(f"{sat.get('note')}")
        # still surface directional ad presence (real ids), labeled as directional.
        for a in sat.get("angles", [])[:_MAX_ROWS]:
            cites = _fmt_ids(a.get("ad_evidence_ids", []), cards_by_id)
            advs = ", ".join(a.get("advertisers", [])) or "advertiser not recoverable"
            out.append(f"- {a['concept_key']}: {a['n_distinct_advertisers']} distinct "
                       f"advertiser(s) in the ad pull ({advs}) {cites}")
    else:
        flagged = [a for a in sat.get("angles", []) if a.get("saturated")]
        if flagged:
            out.append("these angles are already run by multiple distinct advertisers "
                       "in the ad library. your creative will blend in. differentiate "
                       "the angle or do not run it.")
            for a in flagged[:_MAX_ROWS]:
                cites = _fmt_ids(a.get("ad_evidence_ids", []), cards_by_id)
                advs = ", ".join(a.get("advertisers", []))
                out.append(f"- **{a['concept_key']}**: {a['n_distinct_advertisers']} "
                           f"distinct advertisers ({advs}) {cites}")
        else:
            out.append(f"no single angle is run by multiple distinct advertisers in "
                       f"the ad pull. {sat.get('note')}")
    out.append("")

    # ---- FRONTRUN (pre_wave bonus, gated) ---------------------------------- #
    out.append("## frontrun")
    out.append("")
    fr = by_move.get(MOVE_FRONTRUN, [])
    if fr:
        out.append("the rare bonus: creators are active while search demand is still "
                   "flat (pre-wave), and the gate cleared an early claim. the honest "
                   "claim is qualitative (creators active, search flat). NO week/day "
                   "lead-time number, ever.")
        for r in fr[:_MAX_ROWS]:
            cites = _fmt_ids(r.get("evidence_ids", []), cards_by_id)
            out.append(f"- **{r['concept_key']}**: search {r['search_classification']}, "
                       f"{r['n_creators']} creator src -> {r['n_user_cards']} user card(s). {cites}")
    else:
        out.append("no term cleared the frontrun gate in this pull. that is the "
                   "common case for a mature category: there is no rare pre-wave "
                   "call here, so the value is the stage map above, not a frontrun.")
    out.append("")

    return "\n".join(out)


def render_exposure_velocity_lines(intel: dict, cards_by_id: dict) -> list:
    """Render the freshest-first exposure-velocity bullets to inject into the
    'where you're exposed' section. Each line cites real exposed ids and states a
    real recent-vs-prior bin. Returns a list of markdown bullet strings (possibly
    a single degraded note)."""
    ev = intel.get("exposure_velocity", {})
    lines = []
    # the velocity lead + any degraded note are DESCRIPTIVE scaffolding, not a
    # market claim, so they are emitted as fully-italic lines the brief-integrity
    # anchoring check treats as scope notes (they carry no quoted verbatim).
    if ev.get("degraded"):
        lines.append(f"- _exposure velocity: {ev.get('note')}_")
        return lines
    lines.append(f"- _exposure velocity (freshest wedge first): {ev.get('note')}_")
    rising = [o for o in ev.get("by_objection", []) if o.get("direction") == "rising"]
    for o in rising[:_MAX_ROWS]:
        cites = _fmt_ids(o.get("recent_ids", []), cards_by_id)
        lines.append(f"- **{o['concept_key']}** is the freshest wedge: "
                     f"{o['recent_count']} recent vs {o['prior_count']} prior mention(s) "
                     f"-> rising. {cites}")
    return lines
