#!/usr/bin/env python3
"""search_gate.py -- the SEARCH-TRAJECTORY GATE ("Move 3").

The diffusion-gap engine (diffusion_gap.py) classifies a frame as
leading_edge / diffusing / established from CREATOR-vs-USER voice ONLY. It never
asks the one question that decides whether a "frontrun" claim is honest: is the
term's actual SEARCH demand still flat (genuinely early), rising, mature, or
already declining? A term whose search demand peaked years ago (e.g. magnesium
l-threonate) can light up the creator/user voice signal and get sold as "ahead
of the market" when in reality the category already settled there. That is the
threonate failure.

This module is the permanent integrity fix. For each candidate term it asks
DataForSEO Google Trends for the last 5 years of monthly demand and classifies
the trajectory deterministically:

    pre_wave   current level bottom-quartile AND no sustained prior uptrend.
               THE ONLY class that earns "early / leading-edge / frontrun".
    rising     clear recent sustained uptrend, not yet near its own peak.
    mature     current level high relative to its own history (>=50% of peak)
               and elevated for a sustained stretch / recent peak.
    declining  had a real peak in the past, now materially+sustainably below it.
    unknown    no DataForSEO key, API error, or too little data -- NON-blocking,
               labeled unverified-search.

Then `gate_decision(...)` combines this with the existing creator/user diffusion
signal and decides whether the "early / leading-edge / frontrun / ahead of
search" framing survives, or is reclassified to "established / the settled war".

HONESTY CONSTRAINT: this module NEVER emits an "X weeks/days ahead" number. We
have no validated backtest median, so a fabricated lead time would itself be a
lie. For pre_wave the honest claim is qualitative: "creators are active while
search is still flat." A real lead number can be wired in later via
`LEAD_TIME_DAYS` (left None on purpose) once a backtest produces one.

CRITICAL google-trends gotcha (do not relearn the hard way): the most recent
month in a Google Trends series is INCOMPLETE -- it covers only the days elapsed
so far this month -- and shows a fake drop. If you classify on it you misread a
PEAKING term as "declining". We CLIP the trailing partial month before
classifying (see `_clip_partial_last_month`).

Zero dependencies beyond the Python standard library. Credential discovery is
centralized in frontrun_core.keys (real env first, then the repo-local .env).
"""
from __future__ import annotations

import base64
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
try:
    from frontrun_core import keys  # type: ignore
except Exception:  # pragma: no cover - allow running as a loose module
    sys.path.insert(0, os.path.dirname(HERE))
    from frontrun_core import keys  # type: ignore

# --------------------------------------------------------------------------- #
# DataForSEO Google Trends (the proven endpoint -- mirrors backtest/collect.py)
# --------------------------------------------------------------------------- #
TRENDS_URL = "https://api.dataforseo.com/v3/keywords_data/google_trends/explore/live"
HTTP_TIMEOUT = 90

# Same credential-name candidates the search_velocity collector accepts.
LOGIN_KEYS = ("DATAFORSEO_LOGIN", "DFS_LOGIN", "DATAFORSEO_USERNAME", "DFS_USERNAME")
PASSWORD_KEYS = ("DATAFORSEO_PASSWORD", "DFS_PASSWORD", "DATAFORSEO_PASS", "DFS_PASS")

# HONESTY HOOK: no validated backtest lead time exists yet, so we emit no
# "weeks ahead" number anywhere. When a real backtest median lands, set this and
# update gate_decision's pre_wave note to cite it. Until then it stays None and
# the gate makes only the qualitative "search is still flat" claim.
LEAD_TIME_DAYS = None


# --------------------------------------------------------------------------- #
# Classification thresholds (deterministic, explicit, tunable)
# --------------------------------------------------------------------------- #
PRE_WAVE_CEILING = 20.0        # bottom-quartile of the 0..100 scale -> "flat low"
MATURE_PEAK_FRACTION = 0.50    # current >= 50% of peak -> "high vs its own history"
DECLINE_PEAK_FRACTION = 0.50   # current < 50% of a real prior peak -> "declining"
REAL_PEAK_FLOOR = 40.0         # a "real peak" must have reached at least this high
RISING_RATIO = 1.40            # recent window >= 1.4x an earlier window -> uptrend
SUSTAINED_MONTHS = 3           # an uptrend/elevation must hold this many months
RECENT_WINDOW = 6             # months counted as "recent"


def discover_credentials() -> tuple[str, str]:
    """Return (login, password) or ("", "") if not discoverable."""
    login, password = keys.get_credentials(LOGIN_KEYS, PASSWORD_KEYS)
    if login and password:
        return login, password
    return "", ""


def _auth_header(login: str, password: str) -> str:
    tok = base64.b64encode(f"{login}:{password}".encode("utf-8")).decode("ascii")
    return "Basic " + tok


def fetch_trends_monthly(term: str, login: str, password: str) -> list[dict]:
    """Return [{month:'YYYY-MM', value: float}] monthly-averaged from the weekly
    Google Trends graph, oldest first. Raises on transport/HTTP error so the
    caller can degrade to 'unknown'. Mirrors backtest/collect.py's proven parse:
    items[type=='google_trends_graph'].data, skipping points flagged
    missing_data, averaging the weekly 0..100 values into months."""
    payload = json.dumps(
        [{"keywords": [term], "time_range": "past_5_years", "type": "web"}]
    ).encode("utf-8")
    req = urllib.request.Request(TRENDS_URL, data=payload, method="POST")
    req.add_header("Authorization", _auth_header(login, password))
    req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as r:
        d = json.loads(r.read().decode("utf-8", errors="replace"))
    return _parse_trends_monthly(d)


def _parse_trends_monthly(api_resp: dict) -> list[dict]:
    """Pure parser, split out so tests can feed a recorded response with no API."""
    tasks = api_resp.get("tasks") or [{}]
    res = (tasks[0] or {}).get("result") or []
    weekly: list[tuple[str, float]] = []
    if res:
        for item in (res[0] or {}).get("items") or []:
            if item.get("type") != "google_trends_graph":
                continue
            for pt in item.get("data") or []:
                if pt.get("missing_data"):
                    continue
                df = pt.get("date_from")
                vals = pt.get("values") or []
                v = vals[0] if vals else None
                if df and v is not None:
                    weekly.append((df[:7], float(v)))
    bym: dict[str, list] = {}
    for m, v in weekly:
        bym.setdefault(m, []).append(v)
    return [
        {"month": m, "value": round(sum(vs) / len(vs), 1)}
        for m, vs in sorted(bym.items())
    ]


# --------------------------------------------------------------------------- #
# The partial-last-month clip (THE gotcha)
# --------------------------------------------------------------------------- #
def _clip_partial_last_month(monthly: list[dict], today: date | None = None) -> list[dict]:
    """Drop the trailing month if it is the CURRENT (still-incomplete) month.

    Google Trends' most recent month only covers the days elapsed so far, so it
    reads as a fake drop. Classifying on it makes a still-peaking term look like
    it is "declining". We therefore drop the final point when its YYYY-MM equals
    the run's current month. If the series already ends in a prior month (the API
    didn't include the current partial month), we leave it untouched."""
    if not monthly:
        return monthly
    today = today or date.today()
    cur = f"{today.year:04d}-{today.month:02d}"
    if monthly[-1].get("month") == cur:
        return monthly[:-1]
    return monthly


# --------------------------------------------------------------------------- #
# Classification (deterministic rules over the CLIPPED monthly series)
# --------------------------------------------------------------------------- #
def _classify_series(monthly: list[dict]) -> dict:
    """Apply the deterministic trajectory rules to a clipped monthly series.

    Returns {classification, metrics}. classification in
    {pre_wave, rising, mature, declining, unknown}. 'unknown' here means the
    series is too short to read (we never guess from <6 months)."""
    vals = [m["value"] for m in monthly if isinstance(m.get("value"), (int, float))]
    n = len(vals)
    if n < 6:
        return {
            "classification": "unknown",
            "metrics": {"n_months": n, "reason": "series too short to classify"},
        }

    peak = max(vals)
    peak_idx = vals.index(peak)
    current = vals[-1]
    recent = vals[-RECENT_WINDOW:]
    recent_avg = sum(recent) / len(recent)

    # "earlier" baseline = the window just before 'recent', for an uptrend ratio.
    earlier = vals[-(2 * RECENT_WINDOW):-RECENT_WINDOW] or vals[:RECENT_WINDOW]
    earlier_avg = (sum(earlier) / len(earlier)) if earlier else 0.0

    peak_frac = (current / peak) if peak > 0 else 0.0
    rise_ratio = (recent_avg / earlier_avg) if earlier_avg > 0 else (
        float("inf") if recent_avg > 0 else 0.0
    )

    # has there ever been a REAL wave? (a genuine peak well above the flat-low band)
    had_real_peak = peak >= REAL_PEAK_FLOOR

    # elevated-for-a-sustained-stretch: the recent window has stayed high.
    sustained_recent = sum(
        1 for v in recent if v >= MATURE_PEAK_FRACTION * peak
    ) >= min(SUSTAINED_MONTHS, len(recent))

    # prior sustained uptrend anywhere in history (used to disqualify pre_wave:
    # a term that already had a real wave is NOT still "pre-wave").
    prior_uptrend = had_real_peak and peak_idx <= (n - 2)

    metrics = {
        "n_months": n,
        "current": round(current, 1),
        "peak": round(peak, 1),
        "peak_month": monthly[peak_idx].get("month"),
        "current_pct_of_peak": round(peak_frac * 100, 1),
        "recent_avg": round(recent_avg, 1),
        "earlier_avg": round(earlier_avg, 1),
        "rise_ratio": round(rise_ratio, 2) if rise_ratio != float("inf") else None,
        "had_real_peak": had_real_peak,
        "sustained_recent_high": sustained_recent,
    }

    # ---- RULE ORDER matters. Check the disqualifying / decisive cases first. -- #

    # pre_wave: still flat-low AND never had a real wave. The ONLY class that
    # earns "early". A term sitting in the bottom quartile that already peaked in
    # the past is NOT pre_wave -- it is declining (handled below).
    if current <= PRE_WAVE_CEILING and recent_avg <= PRE_WAVE_CEILING and not prior_uptrend:
        return {"classification": "pre_wave", "metrics": metrics}

    # declining: had a real peak, now materially+sustainably below it.
    if had_real_peak and peak_frac < DECLINE_PEAK_FRACTION and peak_idx < (n - SUSTAINED_MONTHS):
        # confirm it is SUSTAINED below, not a single dip: the recent window
        # average is also well under the peak.
        if (recent_avg / peak) < DECLINE_PEAK_FRACTION:
            return {"classification": "declining", "metrics": metrics}

    # mature: current high relative to its own history (>=50% of peak) AND it has
    # been elevated for a sustained stretch / the peak is recent. THIS is where
    # threonate lands: high now, peaked recently, sitting near its own ceiling.
    if peak_frac >= MATURE_PEAK_FRACTION and (sustained_recent or peak_idx >= (n - RECENT_WINDOW)):
        # but if it is ALSO clearly still accelerating from a much lower base,
        # call it rising (a steep recent climb that has not topped out).
        if rise_ratio >= RISING_RATIO and current >= recent_avg and peak_idx >= (n - 2):
            return {"classification": "rising", "metrics": metrics}
        return {"classification": "mature", "metrics": metrics}

    # rising: clear recent sustained uptrend, not yet near peak.
    if rise_ratio >= RISING_RATIO and recent_avg > earlier_avg:
        return {"classification": "rising", "metrics": metrics}

    # fall-through: a real-peaked term that drifted down but not past the decline
    # floor reads as mature-ish settled demand; an otherwise low flat term that
    # had a small peak reads as declining. Default to the more conservative
    # (non-"early") side so we never over-promise.
    if had_real_peak and peak_frac < MATURE_PEAK_FRACTION:
        return {"classification": "declining", "metrics": metrics}
    return {"classification": "mature", "metrics": metrics}


# --------------------------------------------------------------------------- #
# Public: classify_search_trajectory
# --------------------------------------------------------------------------- #
def classify_search_trajectory(
    term: str,
    *,
    monthly: list[dict] | None = None,
    today: date | None = None,
    login: str | None = None,
    password: str | None = None,
) -> dict:
    """Classify a term's SEARCH-demand trajectory.

    Returns a dict:
        {
          "term": str,
          "classification": pre_wave|rising|mature|declining|unknown,
          "metrics": {...the numbers used...},
          "source": "dataforseo_google_trends" | "fixture" | "none",
          "clipped_partial_last_month": bool,
          "note": "<human-readable>",
        }

    DATA SOURCE: DataForSEO Google Trends (past_5_years, monthly). Credentials are
    discovered via frontrun_core.keys. With no key (or any API error) this
    degrades to classification "unknown" -- NON-blocking, logged via the returned
    note -- so a missing key never fails the run.

    `monthly` may be supplied directly (tests / cached series) to skip the API.
    """
    base = {
        "term": term,
        "classification": "unknown",
        "metrics": {},
        "source": "none",
        "clipped_partial_last_month": False,
        "note": "",
    }

    # 1. resolve the monthly series (supplied fixture first, else the API).
    if monthly is None:
        if login is None or password is None:
            login, password = discover_credentials()
        if not (login and password):
            base["note"] = (
                "no DataForSEO key discoverable; search trajectory unverified "
                "(non-blocking)"
            )
            return base
        try:
            monthly = fetch_trends_monthly(term, login, password)
            base["source"] = "dataforseo_google_trends"
        except (urllib.error.URLError, urllib.error.HTTPError, ValueError, OSError) as e:
            base["note"] = f"DataForSEO trends error ({type(e).__name__}); unverified (non-blocking)"
            return base
    else:
        base["source"] = "fixture"

    if not monthly:
        base["note"] = "no trends data returned; unverified (non-blocking)"
        return base

    # 2. CLIP the trailing partial month (the gotcha) BEFORE classifying.
    raw_last = monthly[-1].get("month")
    clipped = _clip_partial_last_month(monthly, today=today)
    base["clipped_partial_last_month"] = (len(clipped) != len(monthly))
    if base["clipped_partial_last_month"]:
        base.setdefault("metrics", {})

    # 3. classify the clipped series.
    result = _classify_series(clipped)
    base["classification"] = result["classification"]
    base["metrics"] = result["metrics"]
    base["metrics"]["raw_last_month"] = raw_last
    base["metrics"]["classified_through_month"] = clipped[-1].get("month") if clipped else None

    cls = base["classification"]
    if cls == "pre_wave":
        base["note"] = ("search demand is still flat-low with no prior wave -- "
                        "genuinely early. creators can be active while search is flat.")
    elif cls == "rising":
        base["note"] = "search demand is in a sustained recent uptrend, not yet at its peak."
    elif cls == "mature":
        base["note"] = ("search demand is high relative to its own history and has been "
                        "elevated for a sustained stretch -- the category already settled here.")
    elif cls == "declining":
        base["note"] = ("search demand had a real peak and is now sustainably below it -- "
                        "past its moment.")
    else:
        base["note"] = base["note"] or "search trajectory unknown."
    return base


# --------------------------------------------------------------------------- #
# The GATE: combine the creator/user diffusion signal with the search trajectory
# --------------------------------------------------------------------------- #
# Classes that BLOCK any early / leading-edge / frontrun / ahead-of-search claim.
_BLOCKING_SEARCH_CLASSES = {"mature", "declining"}


def gate_decision(diffusion_classification: str, search: dict,
                  *, n_creators: int = 0, n_user_cards: int = 0) -> dict:
    """Combine the diffusion (creator/user) classification with the search
    trajectory and return the gate decision.

    Inputs:
      diffusion_classification : 'leading_edge' | 'diffusing' | 'established'
                                 (the diffusion_gap.py voice-only call).
      search                   : the classify_search_trajectory(...) dict.

    Returns:
      {
        "search_classification": str,
        "gated_classification": str,   # what the signal should ACTUALLY be called
        "early_claim_allowed": bool,   # may any "ahead of search / leading-edge / frontrun" framing survive?
        "do_not_use_yet": bool,        # forbid any "ahead of search" use of this signal
        "reframe": str | None,         # the honest reframe ("established / the settled war ...") when blocked
        "lead_time_days": None,        # ALWAYS None until a real backtest median exists (no fabricated leads)
        "reason": str,
      }

    GATE RULES (per the Move 3 spec):
      creators present + search pre_wave  -> KEEP leading_edge / "the call".
      creators + user, search rising      -> diffusing, real, but NO "weeks early /
                                             ahead of the market" claim.
      search mature OR declining          -> BLOCK early/frontrun/leading-edge.
                                             Reclassify to "established / settled".
                                             do_not_use_yet for any ahead-of-search use.
      unknown (no DFS key)                -> do not block; label unverified-search.
    """
    sc = (search or {}).get("classification", "unknown")
    creators_present = n_creators > 0 or diffusion_classification in ("leading_edge", "diffusing")

    decision = {
        "search_classification": sc,
        "gated_classification": diffusion_classification,
        "early_claim_allowed": False,
        "do_not_use_yet": False,
        "reframe": None,
        "lead_time_days": LEAD_TIME_DAYS,  # honesty: no fabricated lead time
        "reason": "",
    }

    # BLOCK: search already mature or declining. This is the threonate case.
    if sc in _BLOCKING_SEARCH_CLASSES:
        decision["gated_classification"] = "established"
        decision["early_claim_allowed"] = False
        decision["do_not_use_yet"] = True
        decision["reframe"] = (
            "established / the settled war: this is where the category already is. "
            "cite it as the settled state, never as the frontrun call or 'ahead of the market'."
        )
        decision["reason"] = (
            f"search trajectory is '{sc}' -- demand already peaked/settled. "
            f"voice-only said '{diffusion_classification}', but an early/leading-edge/"
            f"frontrun framing would overclaim, so it is reclassified to established."
        )
        return decision

    # UNKNOWN: do not block; just label it unverified so the brief can flag it.
    if sc == "unknown":
        decision["gated_classification"] = diffusion_classification
        decision["early_claim_allowed"] = diffusion_classification == "leading_edge"
        decision["do_not_use_yet"] = False
        decision["reason"] = (
            "search trajectory unverified (no DataForSEO key or no data); keeping the "
            "voice-only classification but flag any early claim as unverified-search."
        )
        return decision

    # PRE_WAVE: the only class that earns 'early'. Keep leading_edge / the call.
    if sc == "pre_wave":
        if creators_present:
            decision["gated_classification"] = (
                "leading_edge" if diffusion_classification != "diffusing" else "diffusing"
            )
            decision["early_claim_allowed"] = True
            decision["reason"] = (
                "creators are active and search demand is still flat (pre_wave) -- "
                "the honest leading-edge call. claim it qualitatively (creators active, "
                "search flat), never with a fabricated week-count."
            )
        else:
            decision["gated_classification"] = diffusion_classification
            decision["early_claim_allowed"] = False
            decision["reason"] = "search is pre_wave but no creator signal to lead it."
        return decision

    # RISING: real and diffusing, but NO 'weeks early / ahead of the market' claim.
    if sc == "rising":
        decision["gated_classification"] = (
            "diffusing" if diffusion_classification in ("diffusing", "leading_edge")
            else diffusion_classification
        )
        decision["early_claim_allowed"] = False
        decision["reason"] = (
            "search demand is already rising -- this is real and diffusing, but the "
            "market is moving WITH you, so do not claim 'ahead of the market' or a lead time."
        )
        return decision

    # defensive default: keep voice-only, no early claim.
    decision["reason"] = f"unhandled search class '{sc}'; keeping voice-only, no early claim."
    return decision


# --------------------------------------------------------------------------- #
# Term extraction: derive a searchable phrase from a signal
# --------------------------------------------------------------------------- #
# Frame labels and concept_keys carry the searchable term. We derive ONE clean
# phrase per signal so the gate makes a single, frugal Trends call per term.
#
# Strategy (category-agnostic, no per-category whitelist):
#   1. Prefer a quoted/parenthetical noun phrase or the leading subject of the
#      `frame` sentence (frames read like "Magnesium glycinate is gentle...").
#   2. Else fall back to the concept_key, de-kebab'd, with trailing
#      claim/verb/adverb words trimmed (threonate-crosses-bbb -> "threonate").
# A small, EXTENSIBLE lexicon maps bare form roots to their full searchable head
# noun for the supplement domain (threonate -> "magnesium l-threonate"), which is
# exactly the threonate-crosses-bbb -> "magnesium l-threonate" mapping the spec
# calls out. It is a HINT map, never a hardcoded slate.

# kebab tokens that are claim/relationship words, not part of the search phrase.
_CLAIM_TOKENS = {
    "crosses", "bbb", "over", "vs", "beats", "causes", "cause", "fixes", "fix",
    "emerging", "form", "adverse", "reaction", "gentle", "stomach", "sleep",
    "calm", "wakeup", "wake", "up", "3am", "4am", "spike", "creep", "fear",
    "lock", "in", "theater", "confusion", "at", "shelf", "front", "label",
    "time", "to", "effect", "ineffective", "ineffectiveness", "initial",
    "stimulation", "load", "bearing", "is", "the", "whole", "game", "on", "any",
    "plan", "today", "double", "reply", "department", "small", "team", "best",
    "for", "and", "with", "a",
}

# Extensible domain hint: bare variant roots -> full searchable head noun. Add
# shapes here to extend to new domains; never add a specific competitor product.
_TERM_HEAD_HINTS = {
    "threonate": "magnesium l-threonate",
    "l-threonate": "magnesium l-threonate",
    "taurate": "magnesium taurate",
    "acetyl-taurate": "magnesium taurate",
    "glycinate": "magnesium glycinate",
    "bisglycinate": "magnesium bisglycinate",
    "citrate": "magnesium citrate",
    "malate": "magnesium malate",
    "orotate": "magnesium orotate",
    "oxide": "magnesium oxide",
}


# Distinguishing tokens that, appended to a head term, make a MORE SPECIFIC and
# still-real search query (e.g. "magnesium glycinate" + "sleep" -> "magnesium
# glycinate sleep"). These are user-intent / use-case words that people actually
# search, not claim/relationship glue. Category-agnostic: a token qualifies if it
# is a concrete noun a buyer would type. We keep a small curated set so we never
# build a nonsense query out of a relationship word ("over", "vs", "crosses").
_SPECIFIC_QUERY_TOKENS = {
    "sleep", "stomach", "anxiety", "calm", "cramps", "constipation", "headache",
    "migraine", "energy", "cognition", "memory", "focus", "heart", "muscle",
    "insomnia", "absorption", "bioavailability", "dosage", "deficiency",
}


def specific_term_for_signal(signal: dict, head_term: str) -> str | None:
    """FIX 2: build a MORE SPECIFIC per-angle query from a head term + the angle's
    distinguishing use-case token, so seven glycinate angles do not all collapse
    to the bare head term. Returns e.g. 'magnesium glycinate sleep' for
    glycinate-sleep-calm, or None when the concept_key carries no concrete
    distinguishing token (then the caller uses the head term, labeled
    category-level). The token must NOT already be in the head term."""
    if not head_term:
        return None
    head_words = set(head_term.lower().split())
    ck = (signal.get("concept_key") or "").lower()
    ck_tokens = [t for t in re.split(r"[\s\-]+", ck) if t]
    for t in ck_tokens:
        if t in _SPECIFIC_QUERY_TOKENS and t not in head_words:
            return f"{head_term} {t}"
    return None


def term_for_signal(signal: dict, topic_hint: str = "") -> str:
    """Derive ONE searchable phrase for a movement signal.

    Uses the signal's `frame` sentence subject when it is clean, else the
    concept_key with claim/verb words trimmed, then applies the form-root head
    hint. Falls back to topic_hint when nothing usable can be extracted."""
    frame = (signal.get("frame") or "").strip()
    ck = (signal.get("concept_key") or "").strip()

    # 1. bare form-root hint on the concept_key's first token (most reliable).
    ck_tokens = [t for t in re.split(r"[\s\-]+", ck.lower()) if t]
    for t in ck_tokens:
        if t in _TERM_HEAD_HINTS:
            return _TERM_HEAD_HINTS[t]

    # 2. subject of the frame sentence: leading run of Capitalized / lowercase
    #    nouns up to the first verb-ish word. Frames look like
    #    "Magnesium glycinate is gentle on the stomach."
    if frame:
        # take up to the first " is / are / causes / beats / vs " boundary.
        head = re.split(r"\b(?:is|are|causes?|beats?|vs|crosses|adds?|takes?|works?)\b",
                        frame, maxsplit=1, flags=re.IGNORECASE)[0].strip()
        head = re.sub(r"[^A-Za-z0-9'\- ]", " ", head)
        head = re.sub(r"\s+", " ", head).strip().lower()
        words = [w for w in head.split() if w not in ("the", "a", "an")]
        # apply head hint if a form root appears in the subject
        for w in words:
            if w in _TERM_HEAD_HINTS:
                return _TERM_HEAD_HINTS[w]
        if 1 <= len(words) <= 5 and any(len(w) >= 4 for w in words):
            return " ".join(words)

    # 3. de-kebab the concept_key, trimming claim/verb tokens.
    keep = [t for t in ck_tokens if t and t not in _CLAIM_TOKENS]
    for t in keep:
        if t in _TERM_HEAD_HINTS:
            return _TERM_HEAD_HINTS[t]
    if keep:
        phrase = " ".join(keep)
        # prepend the topic head noun when the kept tokens look like a bare form.
        if topic_hint and len(keep) == 1 and keep[0] not in topic_hint.lower():
            return f"{topic_hint.strip()} {phrase}".strip()
        return phrase

    return (topic_hint or ck or frame or "").strip()


# --------------------------------------------------------------------------- #
# Run-level enrichment: attach trajectory + gate decision to every signal
# --------------------------------------------------------------------------- #
def enrich_signals(signals: list, topic_hint: str = "", *,
                   trajectory_fn=None, logger=None) -> dict:
    """Attach `search_trajectory` + `gate_decision` to each signal in place.

    For each signal: derive its searchable term, classify the term's trajectory
    (ONE Trends call per DISTINCT term, cached within this call), then compute the
    gate decision and write both onto the signal. Returns a summary dict for
    logging / brief-integrity. Never raises: a per-term failure degrades that
    signal to 'unknown' (non-blocking).

    `trajectory_fn(term) -> dict` is injectable for tests (defaults to the live
    classify_search_trajectory). `logger` is an optional callable(str)."""
    log = logger or (lambda *_: None)
    fn = trajectory_fn or (lambda term: classify_search_trajectory(term))

    cache: dict[str, dict] = {}
    blocked, reframed = [], []
    summary = {"terms": {}, "blocked_signals": [], "by_search_class": {}}

    def _classify_cached(term: str) -> dict:
        if term not in cache:
            try:
                cache[term] = fn(term)
            except Exception as e:  # never let a term failure kill the run
                cache[term] = {
                    "term": term, "classification": "unknown", "metrics": {},
                    "source": "none", "clipped_partial_last_month": False,
                    "note": f"trajectory error ({type(e).__name__}); unverified (non-blocking)",
                }
            log(f"  search-gate: '{term}' -> {cache[term]['classification']} "
                f"({cache[term].get('note','')})")
        return cache[term]

    for s in signals:
        if not isinstance(s, dict):
            continue
        head_term = term_for_signal(s, topic_hint=topic_hint)
        # FIX 2: attempt a MORE SPECIFIC per-angle query first (head term + the
        # angle's distinguishing use-case token, e.g. 'magnesium glycinate sleep').
        # If that specific query returns real search data, the metric is genuinely
        # angle-specific. If it returns unknown/insufficient data, FALL BACK to the
        # head term and LABEL the metric as category-level so it is never presented
        # as angle-specific.
        specific = specific_term_for_signal(s, head_term)
        traj = None
        term = head_term
        demand_scope = "category"
        if specific:
            sp_traj = _classify_cached(specific)
            if sp_traj.get("classification", "unknown") != "unknown":
                traj = sp_traj
                term = specific
                demand_scope = "angle"
        if traj is None:
            traj = _classify_cached(head_term)
            term = head_term
            demand_scope = "category"
        # tag the resolved scope + head term so the renderer can label a head-term
        # metric as 'category-level demand (head term: X)'.
        s["search_term"] = term
        s["demand_scope"] = demand_scope
        s["head_term"] = head_term
        s["search_trajectory"] = traj
        s["search_classification"] = traj.get("classification", "unknown")

        decision = gate_decision(
            s.get("classification", ""), traj,
            n_creators=s.get("n_creators", 0),
            n_user_cards=s.get("n_user_cards", 0),
        )
        s["gate_decision"] = decision
        # the gated classification is what downstream (brief) must respect.
        s["gated_classification"] = decision["gated_classification"]

        cls = traj.get("classification", "unknown")
        summary["by_search_class"][cls] = summary["by_search_class"].get(cls, 0) + 1
        summary["terms"][s.get("concept_key", term)] = {
            "term": term,
            "search_classification": cls,
            "voice_classification": s.get("classification"),
            "gated_classification": decision["gated_classification"],
            "early_claim_allowed": decision["early_claim_allowed"],
            "do_not_use_yet": decision["do_not_use_yet"],
        }
        if decision["do_not_use_yet"]:
            blocked.append(s.get("concept_key", term))
            summary["blocked_signals"].append({
                "concept_key": s.get("concept_key"),
                "term": term,
                "search_classification": cls,
                "voice_classification": s.get("classification"),
                "reframe": decision["reframe"],
                "reason": decision["reason"],
            })
            log(f"  search-gate: BLOCKED early framing for '{s.get('concept_key')}' "
                f"(search {cls}); reclassified to '{decision['gated_classification']}'")
    summary["n_blocked"] = len(blocked)
    # BLOCKER 2: expose the per-term trajectory cache so the pipeline can persist a
    # SEARCH RECEIPT (search-receipts.json). The receipt is the raw, no-spend
    # anchor the validator re-derives the gate from: term -> classification +
    # metrics + source. Without it, a forged search_classification/gated_class/
    # recommended_move on a signal has nothing to be checked against. Keyed by the
    # resolved search term (one entry per DISTINCT term queried).
    summary["term_receipts"] = {
        term: {
            "term": traj.get("term", term),
            "classification": traj.get("classification", "unknown"),
            "metrics": traj.get("metrics", {}),
            "source": traj.get("source", "none"),
            "clipped_partial_last_month": traj.get("clipped_partial_last_month", False),
            "note": traj.get("note", ""),
        }
        for term, traj in cache.items()
    }
    return summary


# --------------------------------------------------------------------------- #
# CLI (manual probe / debugging; not used by the pipeline directly)
# --------------------------------------------------------------------------- #
def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="Frontrun search-trajectory gate (Move 3).")
    ap.add_argument("term", help="search phrase to classify")
    args = ap.parse_args(argv)
    res = classify_search_trajectory(args.term)
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
