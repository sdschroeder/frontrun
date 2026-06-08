#!/usr/bin/env python3
"""report.py -- the designed-report renderer for a Frontrun run.

Every run already emits a plain-markdown executive brief. This module ALSO emits:
  * executive-brief.html  -- a designed, data-driven document (the Emerald
    war-room aesthetic: Inter + JetBrains Mono, OKLCH emerald, grid background,
    dark default + light/print theme), built with pure-python string templating
    (NO browser, NO jinja).
  * social/*.png          -- standalone, share-ready data visuals + branded
    social cards, rendered with matplotlib / PIL (NO browser).
  * executive-brief.pdf / .png (best-effort, ONLY if playwright is importable;
    skipped silently otherwise).

DEFENSIBILITY CONTRACT
----------------------
The HTML + every visual are generated from the SAME gated `brief_model` the
markdown brief is built from -- never by re-parsing the markdown for numbers. The
model is assembled in run.py stage_brief from the in-memory `intel` object
(deterministic stage map) + signals (real DataForSEO metrics) for ALL numbers,
stages, moves, counts, and the frontrun verdict; only the already-gate-enforced
PROSE (moving / exposed cards, run-this-week copy) is carried over verbatim from
the validated brief. No number or quote here can exist without tracing to the run
JSON, and scripts/validate_run.py cross-checks the HTML against
movement-signals.json exactly like it does the markdown.

ZERO-DEP BASELINE
-----------------
The HTML document and the matplotlib/PIL visuals require only matplotlib (already
a kit dependency for the stage-map charts) + Pillow. playwright is the ONLY
optional dependency and is used solely for the best-effort PDF/PNG of the whole
document; its absence is logged and never fails a run.
"""
from __future__ import annotations

import html as _html
import os
import re
import textwrap


# --------------------------------------------------------------------------- #
# BRAND + CTA CONFIG  (FIXED -- this is the public/free build = Big Players)
# --------------------------------------------------------------------------- #
# The publisher strip, the bottom execution CTA, and the footer all read from
# this single in-code constant. The free/public Frontrun is HARDCODED to Matt's
# Big Players brand + the "have us run it" CTA: there is intentionally NO env var,
# NO json file, and NO runtime override, so anyone who clones the repo gets the
# Big Players branding and CANNOT swap it. A future Emerald-branded build is a
# separate private fork that edits this constant in code -- never via public
# config.
BRAND = {
    "publisher": "Big Players · by Matthew Berman",
    "publisher_main": "Big Players",
    "publisher_by": "· by Matthew Berman",
    "product": "Frontrun",
    "wordmark": "Big Players",
    "cta_eyebrow": "From map to move",
    "cta_headline": "You've got the map. Want us to run the play?",
    "cta_body": (
        "Frontrun surfaced the rising angles, where your competitor is exposed, "
        "and the hook your customers actually use. That's the hard part. Hand us "
        "this brief and we'll turn it into the creative, the landing page, and the "
        "campaign, built on these exact receipts."),
    "cta_button_label": "Have us run it →",
    "cta_url": "https://app.youform.com/forms/tpicbmi7",
    "cta_sub": "from map to live campaign",
    "footer": ("Frontrun · category foresight from customer voice + live search "
               "demand."),
}

# matplotlib is imported lazily inside the chart functions so importing this
# module (e.g. for the model builder + HTML, which need no charts) never requires
# matplotlib. The Agg backend is forced on first use (no display needed).


# --------------------------------------------------------------------------- #
# DESIGN TOKENS -- copied from the approved reference brief's :root so the
# generated document and the matplotlib visuals share one palette. The HTML uses
# the OKLCH values directly (modern browsers / playwright); the matplotlib charts
# use the hex approximations from make_diffusion_gap_chart.py so the standalone
# PNGs match without an OKLCH-capable renderer.
# --------------------------------------------------------------------------- #
TOKENS = {
    # OKLCH accents (HTML)
    "green": "oklch(.78 .19 158)",
    "amber": "oklch(.80 .14 80)",
    "hot": "oklch(.70 .22 25)",
    # hex approximations (matplotlib / PIL) -- match the chart reference palette
    "green_hex": "#1fb274",
    "amber_hex": "#caa24a",
    "hot_hex": "#e0603a",
    "blue_hex": "#5b6b78",   # declining / neutral
    "ink_dark": "#e8efe9",
    "sub_dark": "#7d8a83",
    "bg_dark": "#0b0f0e",
    "panel_dark": "#111715",
    "grid_dark": "#1c2622",
}

# matplotlib move -> color, mirroring the HTML pill/bar colors.
_MOVE_COLOR = {
    "frontrun": TOKENS["green_hex"],
    "ride_now": TOKENS["hot_hex"],
    "win_the_fight": TOKENS["amber_hex"],
    "cut": TOKENS["blue_hex"],
    "watch": TOKENS["sub_dark"],
}
# move -> the CSS pill/bar class used in the HTML.
_MOVE_CLASS = {
    "ride_now": "rising", "frontrun": "rising",
    "win_the_fight": "mature", "cut": "declining", "watch": "watch",
}
# search-class -> a lane index on the stage-map scatter (declining..pre-wave).
_LANE_OF = {"declining": 0, "mature": 1, "rising": 2, "pre_wave": 3}
_LANES = ["DECLINING", "MATURE", "RISING", "PRE-WAVE"]
_LANE_SUB = ["past peak", "buyers are here", "in the wave", "open lane"]


def _font():
    """Prefer Inter, fall back through the chart reference's chain. JetBrains Mono
    is not always installed; matplotlib falls back to its bundled mono, which keeps
    the monospace feel without a hard dependency."""
    import matplotlib.font_manager as fm
    for name in ("Inter", "Helvetica Neue", "Arial", "DejaVu Sans"):
        try:
            fm.findfont(name, fallback_to_default=False)
            return name
        except Exception:
            continue
    return "DejaVu Sans"


def _mono_font():
    import matplotlib.font_manager as fm
    for name in ("JetBrains Mono", "DejaVu Sans Mono", "Menlo", "Courier New"):
        try:
            fm.findfont(name, fallback_to_default=False)
            return name
        except Exception:
            continue
    return "DejaVu Sans Mono"


# --------------------------------------------------------------------------- #
# THE SHARED BRIEF MODEL
# --------------------------------------------------------------------------- #
def build_brief_model(brand: str, run_date: str, intel: dict, signals: list,
                      md: str, exposed_ids: set, cards_by_id: dict,
                      *, frontrun_present: bool | None = None) -> dict:
    """Assemble the structured brief model BOTH the markdown brief and the HTML/
    visual renderer consume.

    NUMBERS / STAGES / MOVES / COUNTS / FRONTRUN come ONLY from `intel` (the
    deterministic stage-map intelligence) + `signals` (the gated DataForSEO
    metrics). PROSE (the moving/exposed card text + run-this-week copy) is carried
    over from the already gate-enforced `md` -- this is the validated brief, not a
    fresh claim surface, and it is never mined for numbers.

    Returns a JSON-serializable dict:
      brand, run_date,
      stats{...},                      # at-a-glance counts (from signals)
      moving[{angle, body, ev_ids}],   # prose from md, ids resolved to cards
      exposed[{angle, body, ev_ids, agent_read}],
      exposure_velocity_note,
      stage_rows[{angle, sub, stage, move, move_label, demand_index,
                  pct_of_peak, rise_ratio, ev_ids, pill_class}],
      dropped[concept_key,...],
      demand_bars[{concept_key, current}],  # most-capturable, from demand_sizing
      frontrun{present, verdict, why, rows[...]},
      run_this_week{enemy_belief, generic, mined, mined_ev, headline, action},
      pull_quote{text, ev_id} | None
    """
    rows = intel.get("stage_map", [])
    by_move = intel.get("by_move", {})
    sig_by_key = {s.get("concept_key"): s for s in signals if isinstance(s, dict)}

    # ---- STATS (at-a-glance), counted from the REAL signals ---------------- #
    stats = _compute_stats(signals, intel, frontrun_present)

    # ---- STAGE ROWS: one per actionable angle, numbers from signals -------- #
    stage_rows, dropped = _build_stage_rows(rows, cards_by_id, exposed_ids,
                                            sig_by_key)

    # ---- DEMAND BARS: the most-capturable list the brief already computes -- #
    demand = intel.get("demand_sizing", {})
    demand_bars = []
    if not demand.get("degraded"):
        for t in demand.get("sized", [])[:8]:
            demand_bars.append({"concept_key": t["concept_key"],
                                "current": t["current"],
                                "search_classification": t.get("search_classification")})

    # ---- FRONTRUN: verdict + rows, straight from the frontrun move bucket -- #
    fr_rows = by_move.get("frontrun", [])
    fr_present = bool(fr_rows) if frontrun_present is None else frontrun_present
    frontrun = {
        "present": fr_present,
        "rows": [
            {"concept_key": r.get("concept_key", ""),
             "search_classification": r.get("search_classification", ""),
             "n_creators": r.get("n_creators", 0),
             "n_user_cards": r.get("n_user_cards", 0),
             "ev_ids": [e for e in (r.get("evidence_ids") or []) if e in cards_by_id][:4]}
            for r in fr_rows
        ],
    }
    if fr_present and fr_rows:
        lead = fr_rows[0]
        frontrun["verdict"] = (
            f"{lead.get('concept_key')}: creators are minting the language now "
            f"while search is still flat.")
        frontrun["why"] = (
            "The gate cleared an early claim: creators active, search pre-wave. "
            "The honest claim is qualitative (creators active, search flat), with "
            "no week/day lead-time number.")
    else:
        frontrun["verdict"] = "No term cleared the frontrun gate in this pull."
        frontrun["why"] = (
            "That is the common case for a mature category: there is no rare "
            "pre-wave call here, so the value is the stage map above, not a "
            "frontrun. The gate refuses to invent one, a discipline, not a gap.")

    # ---- PROSE: moving / exposed cards + run-this-week, from the brief md --- #
    moving = _parse_card_section(md, _MOVING_RE, cards_by_id)
    exposed = _parse_card_section(md, _EXPOSED_RE, cards_by_id, exposed=True)
    exposure_velocity_note = _extract_exposure_velocity_note(md)
    run_this_week = _parse_run_this_week(md, cards_by_id)

    # ---- PULL QUOTE: the single strongest MINED verbatim actually cited ----- #
    pull_quote = _pick_pull_quote(run_this_week, moving, cards_by_id)

    return {
        "brand": brand,
        "run_date": run_date,
        "stats": stats,
        "moving": moving,
        "exposed": exposed,
        "exposure_velocity_note": exposure_velocity_note,
        "stage_rows": stage_rows,
        "dropped": dropped,
        "demand_bars": demand_bars,
        "frontrun": frontrun,
        "run_this_week": run_this_week,
        "pull_quote": pull_quote,
    }


def _compute_stats(signals: list, intel: dict, frontrun_present: bool | None) -> dict:
    """At-a-glance counts, every one derived from the REAL signals' search
    classification (not invented). 'demand leader' is the max current index across
    sized terms. 'frontrun' is the frontrun-move count (or 'none')."""
    by_cls = {"rising": 0, "mature": 0, "declining": 0, "pre_wave": 0, "unknown": 0}
    for s in signals:
        if not isinstance(s, dict):
            continue
        sc = (s.get("search_classification") or "unknown").strip().lower()
        by_cls[sc] = by_cls.get(sc, 0) + 1
    demand = intel.get("demand_sizing", {})
    leader = None
    sized = demand.get("sized", []) if not demand.get("degraded") else []
    if sized:
        leader = max(t["current"] for t in sized)
    move_counts = intel.get("move_counts", {})
    fr_count = move_counts.get("frontrun", 0)
    if frontrun_present is not None:
        fr_count = fr_count if frontrun_present else 0
    return {
        "n_angles": sum(1 for s in signals if isinstance(s, dict)),
        "rising": by_cls.get("rising", 0),
        "mature": by_cls.get("mature", 0),
        "declining": by_cls.get("declining", 0),
        "pre_wave": by_cls.get("pre_wave", 0),
        "demand_leader": leader,
        "frontrun": fr_count,
    }


def _build_stage_rows(rows: list, cards_by_id: dict, exposed_ids: set,
                      sig_by_key: dict) -> tuple[list, list]:
    """One stage row per actionable angle (>=1 real, non-exposed voice card),
    collapsing angles that ride the IDENTICAL demand curve into a single row with a
    sub-label. Numbers come straight off each signal's metrics. Returns
    (stage_rows, dropped_concept_keys)."""
    # import here to reuse the kit's own collapse + actionable-id helpers, so the
    # HTML rows are byte-identical to the markdown stage map (no parallel logic).
    from frontrun_core import stage_map as _sm
    keep, drop = _sm._drop_unevidenced(rows, cards_by_id, exposed_ids)
    out = []
    for grp in _sm._collapse_identical_demand(keep[:_sm._MAX_ROWS]):
        members = grp["rows"]
        first = members[0]
        m = first.get("metrics") or {}
        ids = [e for r in members for e in _sm._actionable_ids(r, cards_by_id, exposed_ids)]
        ids = [e for e in dict.fromkeys(ids) if e in cards_by_id][:4]
        angle = members[0]["concept_key"]
        sub = ""
        if len(members) > 1:
            others = ", ".join(x["concept_key"] for x in members[1:])
            sub = (f"+ {others} (same demand curve, head term: "
                   f"“{grp['term']}”)")
        move = first.get("recommended_move", "watch")
        out.append({
            "angle": angle,
            "sub": sub,
            "stage": first.get("search_classification", "unknown"),
            "move": move,
            "move_label": move.replace("_", " "),
            "demand_index": m.get("current"),
            "pct_of_peak": m.get("current_pct_of_peak"),
            "rise_ratio": m.get("rise_ratio"),
            "has_metric": (m.get("source") == "dataforseo_google_trends"
                           and m.get("current") is not None),
            "ev_ids": ids,
            "pill_class": _MOVE_CLASS.get(move, "watch"),
        })
    return out, [d["concept_key"] for d in drop]


# ---- prose parsing (NO numbers are ever read from here) -------------------- #
_MOVING_RE = re.compile(
    r"^#{1,6}\s*where the category(?:'|’)?s?(?:\s+is)? moving\b.*$",
    re.IGNORECASE | re.MULTILINE)
_EXPOSED_RE = re.compile(
    r"^#{1,6}\s*where (?:it(?:'|’)?s?(?:\s+is)?|competitors are|"
    r"the category(?:'|’)?s?(?:\s+is)?) exposed\b.*$",
    re.IGNORECASE | re.MULTILINE)
_RUN_RE = re.compile(r"^#{1,6}\s*run this week\b.*$", re.IGNORECASE | re.MULTILINE)
_ANY_HEADER_RE = re.compile(r"^#{1,6}\s", re.MULTILINE)
_EV_RE = re.compile(r"\bev_\d{3,}\b")
_AGENT_READ_RE = re.compile(r"^\s*\[agent read,?\s*unverified\]\s*", re.IGNORECASE)


def _section_body(md: str, header_re: re.Pattern) -> str:
    hit = header_re.search(md)
    if not hit:
        return ""
    start = hit.end()
    nxt = _ANY_HEADER_RE.search(md, start)
    return md[start: nxt.start() if nxt else len(md)]


def _parse_card_section(md: str, header_re: re.Pattern, cards_by_id: dict,
                        *, exposed: bool = False) -> list:
    """Parse the bullet cards out of a moving/exposed section. Each bullet is
    `- **angle**: prose (ev_xxx, ...)`. Returns [{angle, body, ev_ids, agent_read}].
    Fully-italic scaffolding lines (the exposure-velocity / scope notes) are
    skipped. Numbers are NOT extracted -- the body is prose for typographic
    rendering, ids are resolved to real cards only."""
    body = _section_body(md, header_re)
    cards = []
    for raw in body.splitlines():
        ln = raw.strip()
        if not ln or not ln.startswith("-"):
            continue
        item = re.sub(r"^-\s*", "", ln)
        if re.match(r"^_.*_$", item):  # italic scaffolding, not a card
            continue
        agent_read = bool(_AGENT_READ_RE.search(item))
        item = _AGENT_READ_RE.sub("", item)
        m = re.match(r"^\*\*(.+?)\*\*\s*:?\s*(.*)$", item)
        if m:
            angle, rest = m.group(1).strip(), m.group(2).strip()
        else:
            angle, rest = "", item
        ev_ids = [e for e in _EV_RE.findall(rest) if e in cards_by_id]
        # strip the trailing citation group from the display body; the ids render
        # as their own chip.
        prose = re.sub(r"\s*\(([^()]*ev_\d{3,}[^()]*)\)\s*\.?\s*$", "", rest).strip()
        prose = re.sub(r"\s+\.$", ".", prose)
        cards.append({
            "angle": angle,
            "body": prose,
            "ev_ids": ev_ids,
            "agent_read": agent_read,
        })
    return cards


def _extract_exposure_velocity_note(md: str) -> str:
    body = _section_body(md, _EXPOSED_RE)
    for raw in body.splitlines():
        ln = raw.strip()
        m = re.match(r"^-\s*_exposure velocity:\s*(.+?)_\s*$", ln, re.IGNORECASE)
        if m:
            return m.group(1).strip()
    return ""


def _parse_run_this_week(md: str, cards_by_id: dict) -> dict:
    """Pull the four run-this-week fields out of the brief. Each is a
    `- **label**: value` bullet. The mined quote keeps its ev id."""
    body = _section_body(md, _RUN_RE)
    fields = {"enemy_belief": "", "generic": "", "mined": "", "mined_ev": "",
              "headline": "", "action": ""}
    for raw in body.splitlines():
        ln = raw.strip()
        m = re.match(r"^-\s*\*\*(.+?)\*\*\s*:?\s*(.*)$", ln)
        if not m:
            continue
        label = m.group(1).strip().lower()
        val = m.group(2).strip()
        if "enemy" in label:
            fields["enemy_belief"] = val
        elif "generic" in label and "mined" in label:
            gm = re.search(r"generic:\s*(.+?)\s*mined:\s*(.+)$", val, re.IGNORECASE)
            if gm:
                fields["generic"] = gm.group(1).strip().strip('"“”')
                mined = gm.group(2).strip()
                ev = _EV_RE.findall(mined)
                ev_id = next((e for e in ev if e in cards_by_id), "")
                fields["mined_ev"] = ev_id
                # DEFENSIBILITY: the HTML displays the card's RAW verbatim, not the
                # brief's scrubbed paraphrase. The markdown brief replaces em dashes
                # with commas (its em-dash scrub) and normalizes inner quotes, so the
                # md "mined" line is no longer a byte-substring of the card. Rendering
                # the raw verbatim guarantees the displayed quote is contained in the
                # cited card (the validator's containment check), keeping the HTML
                # honest. Fall back to the md text only when no card is cited.
                if ev_id and (cards_by_id[ev_id].get("verbatim") or "").strip():
                    fields["mined"] = cards_by_id[ev_id]["verbatim"].strip()
                else:
                    fields["mined"] = re.sub(
                        r"\s*\(([^()]*ev_\d{3,}[^()]*)\)\s*\.?\s*$", "",
                        mined).strip().strip('"“”')
        elif "headline" in label:
            fields["headline"] = val.strip().strip('"“”')
        elif "operator" in label or "action" in label:
            fields["action"] = val
    return fields


def _pick_pull_quote(run_this_week: dict, moving: list, cards_by_id: dict) -> dict | None:
    """The single strongest MINED verbatim actually cited in the brief. Prefer the
    run-this-week mined quote (a strong-confidence card by construction). The
    returned text is the card's RAW verbatim (never a paraphrase), so the pull
    quote can be containment-checked exactly like any cited verbatim."""
    ev = run_this_week.get("mined_ev")
    if ev and ev in cards_by_id:
        vb = (cards_by_id[ev].get("verbatim") or "").strip()
        if vb:
            return {"text": vb, "ev_id": ev}
    # fall back to the first moving card's strongest cited verbatim.
    for card in moving:
        for e in card.get("ev_ids", []):
            c = cards_by_id.get(e) or {}
            if c.get("confidence") in ("direct_quote", "strong_inference"):
                vb = (c.get("verbatim") or "").strip()
                if vb:
                    return {"text": vb, "ev_id": e}
    return None


# --------------------------------------------------------------------------- #
# HTML DOCUMENT (pure string templating -- no jinja, no browser)
# --------------------------------------------------------------------------- #
def _esc(s) -> str:
    return _html.escape(str(s if s is not None else ""))


def _fmt_num(v, suffix: str = "") -> str:
    if v is None:
        return "n/a"
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return f"{v}{suffix}"


def _ev_chip(ev_ids: list) -> str:
    if not ev_ids:
        return ""
    return f'<span class="ev">({_esc(", ".join(ev_ids))})</span>'


def _category_word(brand: str) -> str:
    """The plain category noun used in the operator copy (e.g. 'magnesium' from
    'magnesium glycinate sleep'). The first token of the run subject is the
    category root in practice; fall back to the whole subject if it is one word."""
    brand = (brand or "").strip()
    if not brand:
        return "this"
    first = re.split(r"\s+", brand)[0]
    return first or brand


def build_verdict(stats: dict) -> str:
    """Generate the one-line hero VERDICT from the REAL stats, generic across runs.

    Shape:
      lead clause by shape:
        pre_wave > 0          -> "There's an open lane here."
        else mostly mature    -> "The category already settled."
        else                  -> "The category's on the move."
      then a counts clause: "{R} rising, {M} mature[, {D} declining], {and N
      pre-wave | no open lane}." with the counts bolded and the lane phrase in
      green (.em).
      then a short move line that adapts to the shape.
    No em dashes; no banned phrases. The counts come straight from `stats`.
    """
    R = int(stats.get("rising", 0) or 0)
    M = int(stats.get("mature", 0) or 0)
    D = int(stats.get("declining", 0) or 0)
    P = int(stats.get("pre_wave", 0) or 0)
    total_classed = R + M + D + P

    # lead clause by shape
    if P > 0:
        lead = "There's an open lane here."
    elif total_classed > 0 and M >= R and M >= D and M > 0:
        lead = "The category already settled."
    else:
        lead = "The category's on the move."

    # counts clause (bold the counts; lane phrase green)
    parts = [f"<b>{R} rising</b>", f"<b>{M} mature</b>"]
    if D > 0:
        parts.append(f"<b>{D} declining</b>")
    counts = ", ".join(parts)
    lane = (f'<span class="em">{P} pre-wave</span>' if P > 0
            else '<span class="em">no open lane</span>')
    counts_clause = f"{counts}, {lane}."

    # move line, adapted to the shape (no em dashes, no banned phrases)
    if P > 0:
        move_line = "Get there first. Ride the risers while you're at it."
    elif R > 0 and M > 0:
        move_line = "Ride the risers. Win the matures on language, not novelty."
    elif R > 0:
        move_line = "Ride the risers while the wave is still building."
    elif M > 0:
        move_line = "Win the matures on language, not novelty."
    else:
        move_line = "Read the stage map below for where to push."

    return f"{lead} {counts_clause} {move_line}"


def render_html(model: dict, *, social_files: dict | None = None) -> str:
    """Render the designed, data-driven executive-brief.html from the model.

    `social_files` maps a visual key (stage_map, demand_bars, pull_quote,
    diffusion_gap) to the relative path of its PNG, so the chart/visual is embedded
    by <img> when present. Absent visuals are simply not embedded."""
    social_files = social_files or {}
    brand = model["brand"]
    stats = model["stats"]
    # Branding is hardcoded to the Big Players public build. The model is ignored
    # here on purpose so a public cloner cannot inject brand overrides via it.
    cfg = BRAND
    css = _CSS
    parts = [_HTML_HEAD.format(
        title=_esc(cfg["product"] + " Brief — " + brand), css=css)]
    parts.append('<body>\n<div class="doc">\n<div class="accent-bar"></div>\n<div class="pad">')

    # BRAND STRIP (publisher left, product right)
    parts.append(
        f'''
    <div class="brandbar">
      <div class="bp">{_esc(cfg["publisher_main"])} '''
        f'''<span class="by">{_esc(cfg["publisher_by"])}</span></div>
      <div class="tag">{_esc(cfg["product"])}</div>
    </div>''')

    # CLEAN HERO: eyebrow + title + verdict + ONE spectrum bar (no nested boxes)
    parts.append(
        f'''
    <div class="hero">
      <div class="eyebrow2">Category Foresight Brief</div>
      <h1 class="hero-title">{_esc(brand)}</h1>
      <div class="hero-verdict">{build_verdict(stats)}</div>
      {_render_spectrum(stats)}
    </div>''')

    # AT-A-GLANCE STAT STRIP (HTML/CSS, computed from signals)
    parts.append(_render_stat_strip(stats))

    # OPERATOR COPY (plain English, replaces the tech-jargon provenance)
    category = _category_word(brand)
    parts.append(
        f'''
    <div class="provenance">
      Read from real customer reviews, creator captions, and live search demand.
      This is where the {_esc(category)} market actually is right now, not where
      anyone hopes it is. Every angle below traces back to a real quote you can
      check.
    </div>''')

    # 01 DEMAND
    parts.append('<div class="sec"><div class="sec-k">01 — Demand</div>'
                 '<div class="sec-h">Where the category is moving</div>')
    parts.append('<div class="cards">')
    for c in model["moving"]:
        parts.append(
            f'<div class="card moving"><div class="angle">{_esc(c["angle"])}</div>'
            f'<p>{_esc(c["body"])} {_ev_chip(c["ev_ids"])}</p></div>')
    if not model["moving"]:
        parts.append('<div class="micro">No diffusing angle cleared the moving '
                     'allow-list in this pull. The value is the stage map below.</div>')
    parts.append('</div></div>')

    # 02 EXPOSURE
    parts.append('<div class="sec"><div class="sec-k">02 — Exposure</div>'
                 '<div class="sec-h">Where competitors are exposed</div>')
    parts.append('<div class="cards">')
    for c in model["exposed"]:
        flag = ('<span class="flag">agent read · unverified</span>'
                if c.get("agent_read") else "")
        parts.append(
            f'<div class="card exposed"><div class="angle">{flag}{_esc(c["angle"])}</div>'
            f'<p>{_esc(c["body"])} {_ev_chip(c["ev_ids"])}</p></div>')
    parts.append('</div>')
    if model["exposure_velocity_note"]:
        parts.append(f'<div class="micro">Exposure velocity: '
                     f'{_esc(model["exposure_velocity_note"])}</div>')
    parts.append('</div>')

    # 03 THE STAGE MAP (+ scatter + demand bars)
    parts.append('<div class="sec"><div class="sec-k">03 — The Stage Map</div>'
                 '<div class="sec-h">The whole category, by where each angle sits '
                 'in its demand life</div>'
                 '<div class="sec-note">Search stage comes from the DataForSEO '
                 'trajectory gate; the move follows from the stage. Only angles '
                 'carrying real voice evidence are listed.</div>')
    if social_files.get("stage_map"):
        parts.append(f'<div class="figure"><img src="{_esc(social_files["stage_map"])}" '
                     f'alt="Stage-map scatter: every angle by demand lane and index" /></div>')
    parts.append(_render_stage_map(model["stage_rows"], model["dropped"]))
    if social_files.get("demand_bars"):
        parts.append(f'<div class="figure"><img src="{_esc(social_files["demand_bars"])}" '
                     f'alt="Ranked demand bars: most capturable demand by search index" /></div>')

    # PULL QUOTE block
    if model.get("pull_quote"):
        pq = model["pull_quote"]
        parts.append(
            f'<div class="pullquote"><div class="mark">“</div>'
            f'<blockquote>{_esc(pq["text"])}</blockquote>'
            f'<div class="cite">mined market voice · {_esc(pq["ev_id"])}</div></div>')
    parts.append('</div>')

    # 04 FRONTRUN
    parts.append('<div class="sec"><div class="sec-k">04 — Frontrun</div>')
    fr = model["frontrun"]
    parts.append(f'<div class="sec-h">{"The rare pre-wave call" if fr["present"] else "The honest no-call"}</div>')
    parts.append('<div class="frontrun"><div class="lbl">Gate result</div>'
                 f'<div class="verdict">{_esc(fr["verdict"])}</div>'
                 f'<div class="why">{_esc(fr["why"])}</div>')
    if fr["present"] and social_files.get("diffusion_gap"):
        parts.append(f'<div class="figure"><img src="{_esc(social_files["diffusion_gap"])}" '
                     f'alt="Diffusion-gap timeline: creators minting the language now vs flat search" /></div>')
    parts.append('</div></div>')

    # 05 RUN THIS WEEK
    rtw = model["run_this_week"]
    parts.append('<div class="sec"><div class="sec-k">05 — Run This Week</div>'
                 '<div class="sec-h">The angle, ready to ship</div>'
                 '<div class="ritw">')
    if rtw.get("enemy_belief"):
        parts.append(f'<div class="row"><div class="k">Enemy belief</div>'
                     f'<div class="v">{_esc(rtw["enemy_belief"])}</div></div>')
    if rtw.get("mined"):
        gen = (f'<span class="gen">Generic: “{_esc(rtw["generic"])}”</span><br>'
               if rtw.get("generic") else "")
        ev = _ev_chip([rtw["mined_ev"]]) if rtw.get("mined_ev") else ""
        parts.append(f'<div class="row"><div class="k">Generic vs mined</div>'
                     f'<div class="v quote">{gen}'
                     f'<span class="mined">Mined: “{_esc(rtw["mined"])}”</span> {ev}</div></div>')
    if rtw.get("headline"):
        parts.append(f'<div class="row"><div class="k">Headline</div>'
                     f'<div class="v headline">{_esc(rtw["headline"])}</div></div>')
    if rtw.get("action"):
        parts.append(f'<div class="row"><div class="k">Operator action</div>'
                     f'<div class="v">{_esc(rtw["action"])}</div></div>')
    parts.append('</div></div>')

    # EXECUTION CTA (map -> move), then a slim footer
    parts.append(
        f'''
    <div class="cta">
      <div class="k">{_esc(cfg["cta_eyebrow"])}</div>
      <h3>{_esc(cfg["cta_headline"])}</h3>
      <p>{_esc(cfg["cta_body"])}</p>
      <a class="btn" href="{_esc(cfg["cta_url"])}">{_esc(cfg["cta_button_label"])}</a>
      <div class="sub">{_esc(cfg["cta_sub"])}</div>
    </div>''')
    parts.append(
        f'<div class="foot"><div class="l">{_esc(cfg["publisher"])}<br>'
        f'{_esc(cfg["footer"])}</div>'
        f'<div class="wm">{_esc(cfg["wordmark"])}</div></div>')

    parts.append('</div></div>\n' + _THEME_TOGGLE + '\n</body>\n</html>')
    return "\n".join(parts)


def _render_spectrum(stats: dict) -> str:
    """ONE bordered spectrum bar, four internal segments split by hairlines:
    declining / mature / rising / pre-wave. Counts come from the REAL stats.
    Mature is tinted amber, rising tinted green; each segment shows a big number,
    a stage label, and a one-line move. No glows: the rising tint is a solid
    background, no box-shadow (print-safe)."""
    D = int(stats.get("declining", 0) or 0)
    M = int(stats.get("mature", 0) or 0)
    R = int(stats.get("rising", 0) or 0)
    P = int(stats.get("pre_wave", 0) or 0)
    segs = [
        ("", D, "declining", "past peak"),
        ("mat", M, "mature", "win on language"),
        ("ris", R, "rising", "ride now"),
        ("", P, "pre-wave", "open lane"),
    ]
    cells = []
    for cls, n, label, move in segs:
        klass = f"seg {cls}".strip()
        cells.append(
            f'<div class="{klass}"><span class="n">{n}</span>'
            f'<span class="l">{label}</span><span class="m">{move}</span></div>')
    return f'<div class="spectrum">{"".join(cells)}</div>'


def _render_stat_strip(stats: dict) -> str:
    leader = (_fmt_num(stats["demand_leader"]) if stats["demand_leader"] is not None
              else "n/a")
    fr = "none" if not stats["frontrun"] else str(stats["frontrun"])
    bits = [
        (f'{stats["n_angles"]}', "angles"),
        (f'{stats["rising"]}', "rising"),
        (f'{stats["mature"]}', "mature"),
        (f'{stats["declining"]}', "declining"),
    ]
    if stats.get("pre_wave"):
        bits.append((f'{stats["pre_wave"]}', "pre-wave"))
    bits.append((leader, "demand leader"))
    bits.append((fr, "frontrun"))
    cells = "".join(
        f'<span class="stat"><b>{_esc(v)}</b> {_esc(k)}</span>'
        for v, k in bits)
    return f'<div class="statstrip">{cells}</div>'


def _render_stage_map(rows: list, dropped: list) -> str:
    out = ['<div class="stage-map">']
    for r in rows:
        sub = f'<span class="sub">{_esc(r["sub"])}</span>' if r["sub"] else ""
        pill = r["pill_class"]
        if r["has_metric"]:
            di = r["demand_index"]
            width = max(0.0, min(100.0, float(di))) if di is not None else 0.0
            meta_bits = [f'demand index {_fmt_num(di)}/100']
            if r["pct_of_peak"] is not None:
                meta_bits.append(f'{_fmt_num(r["pct_of_peak"])}% of own peak')
            if isinstance(r["rise_ratio"], (int, float)):
                meta_bits.append(f'rise ratio {_fmt_num(r["rise_ratio"])}')
            meta = " · ".join(meta_bits)
            bar = (f'<div class="bar-wrap"><div class="bar-track">'
                   f'<div class="bar-fill {pill}" style="width:{width:.1f}%"></div></div>'
                   f'<div class="bar-meta"><span>{_esc(meta)}</span>'
                   f'<span class="ev">{_esc(", ".join(r["ev_ids"]))}</span></div></div>')
        else:
            bar = ('<div class="bar-wrap"><div class="bar-meta">'
                   '<span>search stage unverified (no DataForSEO data)</span>'
                   f'<span class="ev">{_esc(", ".join(r["ev_ids"]))}</span></div></div>')
        out.append(
            f'<div class="smrow"><div class="sm-angle">{_esc(r["angle"])}{sub}</div>'
            f'<div><span class="pill {pill}">{_esc(r["stage"])}</span></div>'
            f'<div class="move">move · <b>{_esc(r["move_label"])}</b></div>'
            f'{bar}</div>')
    out.append('</div>')
    if dropped:
        names = ", ".join(dropped)
        out.append(f'<div class="dropped">Dropped from the stage map (search signal, '
                   f'no voice evidence yet): {_esc(names)}. These carry a search stage '
                   f'but zero voice cards, so they are not actionable angles.</div>')
    return "\n".join(out)


# --------------------------------------------------------------------------- #
# MATPLOTLIB VISUALS  (PNG, no browser)
# --------------------------------------------------------------------------- #
def _setup_mpl():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["font.family"] = _font()
    return plt


def render_stage_map_scatter(model: dict, out_path: str, *, dark: bool = True) -> str:
    """VISUAL 1 -- the signature stage-map scatter. X = demand-life lane
    (declining -> mature -> rising -> pre-wave), Y = real search-demand index
    (current, 0..100), one dot per angle colored by recommended_move. Spotlights
    any pre-wave / frontrun dot. Reuses make_diffusion_gap_chart.py styling."""
    plt = _setup_mpl()
    rows = [r for r in model["stage_rows"]
            if r.get("has_metric") and r.get("demand_index") is not None]
    bg, panel, ink, sub = (TOKENS["bg_dark"], TOKENS["panel_dark"],
                           TOKENS["ink_dark"], TOKENS["sub_dark"])
    grid = TOKENS["grid_dark"]
    lane_col = {0: TOKENS["blue_hex"], 1: TOKENS["amber_hex"],
                2: TOKENS["hot_hex"], 3: TOKENS["green_hex"]}

    fig, ax = plt.subplots(figsize=(12, 8.6), dpi=200)
    fig.patch.set_facecolor(bg)
    ax.set_facecolor(bg)

    for li in range(4):
        ax.axvspan(li - 0.5, li + 0.5, color=lane_col[li], alpha=0.09, zorder=0)
        if li == 3:
            ax.axvspan(li - 0.5, li + 0.5, color=lane_col[li], alpha=0.14, zorder=0)
    for y in range(0, 101, 20):
        ax.axhline(y, color=grid, lw=0.8, zorder=1)

    # deterministic per-lane jitter so dots in a lane don't stack on one line.
    lane_members: dict[int, list] = {}
    for r in rows:
        lane = _LANE_OF.get((r["stage"] or "").lower())
        if lane is None:
            continue
        lane_members.setdefault(lane, []).append(r)
    # Pass 1: draw every dot and STAGE its label target into one shared list, so
    # the declutter pass (below) can resolve collisions ACROSS lanes too (e.g. a
    # rising-lane label drifting left into a mature singleton). A singleton lane
    # keeps the clean centered-above label. In a crowded lane we DON'T alternate
    # above/below (that lets a label above a low dot collide with one below a
    # high dot); instead we stack the lane's labels in one tidy column on its
    # outer side, each tied to its dot by a thin leader.
    all_placed: list[dict] = []
    for lane, members in lane_members.items():
        members = sorted(members, key=lambda r: float(r["demand_index"]))
        n = len(members)
        # widen the x-spread as a lane gets crowded so dots (and their labels) fan
        # out instead of stacking on one vertical line.
        spread = min(0.40, 0.16 + 0.07 * max(0, n - 1))
        xs = ([0.0] if n == 1
              else [(-spread + 2 * spread * i / (n - 1)) for i in range(n)])
        for i, r in enumerate(members):
            x = lane + xs[i]
            val = float(r["demand_index"])
            c = _MOVE_COLOR.get(r["move"], sub)
            spotlight = (lane == 3) or (r["move"] == "frontrun")
            if spotlight:
                ax.scatter([x], [val], s=540, color=c, edgecolor="#ffffff",
                           linewidth=2.2, zorder=6)
                ax.scatter([x], [val], s=1500, facecolor="none", edgecolor=c,
                           linewidth=1.6, alpha=0.55, zorder=5)
            else:
                ax.scatter([x], [val], s=150, color=c, edgecolor=bg,
                           linewidth=1.2, zorder=4)
            if n == 1:
                all_placed.append({"angle": r["angle"], "dot": (x, val),
                                   "lx": x, "ly": val + 3.4, "ha": "center",
                                   "lane": lane, "lead": False})
            else:
                # outer-side column: right-half lanes (rising/pre-wave) read their
                # names leftward, left-half lanes rightward. Seeded at the dot's
                # own y so leaders stay short before the declutter sweep.
                if lane >= 2:
                    lx, ha = lane - 0.56, "right"
                else:
                    lx, ha = lane + 0.56, "left"
                all_placed.append({"angle": r["angle"], "dot": (x, val),
                                   "lx": lx, "ly": val, "ha": ha,
                                   "lane": lane, "lead": True})

    # DECLUTTER (FIX 1): emit every label once, measure its real rendered box,
    # then iteratively push any overlapping pair apart in y (the box that sits
    # lower moves down, the upper one up) and re-measure. This resolves both the
    # in-lane stacking AND cross-lane drift, so 2-5 dots clustered at similar y
    # never produce overlapping labels or crossing leaders. Leaders are drawn
    # only after positions settle.
    fontsize = 9.0
    texts = []
    for p in all_placed:
        t = ax.annotate(p["angle"], (p["dot"][0], p["dot"][1]),
                        xytext=(p["lx"], p["ly"]), ha=p["ha"], va="center",
                        color=ink, fontsize=fontsize, zorder=7)
        texts.append(t)
    fig.canvas.draw()  # realize text extents for collision math

    def _box(t):
        bb = t.get_window_extent(renderer=fig.canvas.get_renderer())
        return ax.transData.inverted().transform(bb)  # [[x0,y0],[x1,y1]]

    _PAD_Y = 2.2  # data-unit cushion between stacked labels (~1 line of clearance)
    for _ in range(120):
        boxes = [_box(t) for t in texts]
        moved = False
        for a in range(len(texts)):
            for b in range(a + 1, len(texts)):
                ax0, ay0 = boxes[a][0]; ax1, ay1 = boxes[a][1]
                bx0, by0 = boxes[b][0]; bx1, by1 = boxes[b][1]
                if ax1 <= bx0 or bx1 <= ax0:   # no x overlap -> safe
                    continue
                # vertical overlap (with cushion)?
                if ay1 + _PAD_Y <= by0 or by1 + _PAD_Y <= ay0:
                    continue
                # push the lower-centered label down, the higher one up.
                ca = (ay0 + ay1) / 2.0
                cb = (by0 + by1) / 2.0
                shift = ((min(ay1, by1) - max(ay0, by0)) + _PAD_Y) / 2.0 + 0.1
                lo, hi = (a, b) if ca <= cb else (b, a)
                texts[lo].set_position((texts[lo].get_position()[0],
                                        texts[lo].get_position()[1] - shift))
                texts[hi].set_position((texts[hi].get_position()[0],
                                        texts[hi].get_position()[1] + shift))
                moved = True
        if not moved:
            break
        fig.canvas.draw()

    # clamp every label inside the plot band and draw a thin leader to its dot
    # when the label ended up offset from it.
    for p, t in zip(all_placed, texts):
        lx, ly = t.get_position()
        ly = max(3.0, min(101.5, ly))
        t.set_position((lx, ly))
        dot_x, dot_y = p["dot"]
        if abs(ly - dot_y) > 0.6 or abs(lx - dot_x) > 0.05:
            ax.annotate("", (dot_x, dot_y), xytext=(lx, ly), zorder=6,
                        arrowprops=dict(arrowstyle="-", color=sub, lw=0.6,
                                        alpha=0.5))

    # EMPTY PRE-WAVE NOTE (FIX 3): when no angle cleared into the pre-wave lane
    # (no frontrun call this pull), label the empty band so its emptiness reads
    # as intentional, not a missing-data gap. Only when the lane is genuinely
    # empty -- if a frontrun dot is present we never draw it.
    if not lane_members.get(3):
        ax.annotate("no pre-wave call this pull", (3, 50),
                    ha="center", va="center", color=sub, fontsize=9.0,
                    style="italic", alpha=0.62, zorder=2)

    ax.set_xlim(-0.6, 3.6)
    ax.set_ylim(0, 104)
    ax.set_xticks(range(4))
    ax.set_xticklabels(_LANES, fontsize=12.5, fontweight="bold", color=ink)
    ax.tick_params(axis="x", length=0, pad=10)
    for li, lab in enumerate(_LANE_SUB):
        ax.annotate(lab, (li, -10.5), ha="center", color=sub, fontsize=8.6,
                    annotation_clip=False)
    ax.set_ylabel("search demand index  (DataForSEO Google Trends, 0–100)",
                  color=sub, fontsize=10.5)
    ax.tick_params(axis="y", colors=sub, labelsize=9)
    for s in ("top", "right", "bottom"):
        ax.spines[s].set_visible(False)
    ax.spines["left"].set_color(grid)

    fig.text(0.065, 0.965, "The stage map", fontsize=26, fontweight="bold",
             color=ink, ha="left", va="top")
    fig.text(0.065, 0.915,
             f"{model['brand']}: every angle by where it sits in its demand life, "
             f"colored by the move it implies.",
             fontsize=11.5, color=sub, ha="left", va="top")
    # FOOTER (FIX 2): be honest about plotted-vs-category. The scatter only
    # plots angles that carry real voice evidence AND a demand index (`rows`);
    # the at-a-glance counts cover EVERY signal in the category. Show both so
    # "N dots" never reads as a mismatch with the category totals.
    st = model["stats"]
    n_plotted = len(rows)
    cat_bits = [f"{st['rising']} rising", f"{st['mature']} mature",
                f"{st['declining']} declining"]
    if st.get("pre_wave"):
        cat_bits.append(f"{st['pre_wave']} pre-wave")
    fig.text(0.065, 0.028,
             f"{n_plotted} actionable angle{'' if n_plotted == 1 else 's'} shown"
             f"  ·  {st['n_angles']} in category ({' · '.join(cat_bits)})",
             fontsize=10.5, color=sub, ha="left")
    fig.text(0.935, 0.028, "FRONTRUN", fontsize=10.5, color=TOKENS["green_hex"],
             fontweight="bold", ha="right")
    plt.subplots_adjust(left=0.085, right=0.965, top=0.86, bottom=0.155)
    fig.savefig(out_path, facecolor=bg)
    plt.close(fig)
    return out_path


def render_demand_bars(model: dict, out_path: str) -> str:
    """VISUAL 3 -- ranked horizontal bars of the most-capturable demand by index
    (the demand_sizing list the battleground section already computes)."""
    plt = _setup_mpl()
    bars = model["demand_bars"]
    bg, panel, ink, sub = (TOKENS["bg_dark"], TOKENS["panel_dark"],
                           TOKENS["ink_dark"], TOKENS["sub_dark"])
    grid = TOKENS["grid_dark"]
    fig, ax = plt.subplots(figsize=(12, max(4.2, 0.62 * len(bars) + 2.4)), dpi=200)
    fig.patch.set_facecolor(bg)
    ax.set_facecolor(bg)
    if not bars:
        ax.text(0.5, 0.5, "no DataForSEO demand index available for any term",
                ha="center", va="center", color=sub, fontsize=12,
                transform=ax.transAxes)
        ax.axis("off")
        fig.savefig(out_path, facecolor=bg)
        plt.close(fig)
        return out_path
    bars = list(reversed(bars))  # largest at top
    labels = [b["concept_key"] for b in bars]
    vals = [b["current"] for b in bars]
    cls = [(b.get("search_classification") or "").lower() for b in bars]
    colmap = {"rising": TOKENS["hot_hex"], "mature": TOKENS["amber_hex"],
              "declining": TOKENS["blue_hex"], "pre_wave": TOKENS["green_hex"]}
    colors = [colmap.get(c, TOKENS["green_hex"]) for c in cls]
    y = range(len(bars))
    ax.barh(list(y), vals, color=colors, edgecolor=bg, height=0.62, zorder=3)
    # COLOR LEGEND (FIX 4): the bars are colored by search stage, so the chart
    # cannot stand alone when posted without a key. Add a small, unobtrusive
    # legend (top-right) mapping the SAME palette to stage names -- but ONLY for
    # the stages that actually appear in this chart, in a stable order.
    from matplotlib.lines import Line2D
    _STAGE_ORDER = ["pre_wave", "rising", "mature", "declining"]
    _STAGE_LABEL = {"pre_wave": "pre-wave", "rising": "rising",
                    "mature": "mature", "declining": "declining"}
    present = [c for c in _STAGE_ORDER if c in set(cls)]
    if present:
        handles = [Line2D([0], [0], marker="s", linestyle="none", markersize=9,
                          markerfacecolor=colmap[c], markeredgecolor=bg,
                          label=_STAGE_LABEL[c]) for c in present]
        leg = ax.legend(handles=handles, loc="upper right", frameon=True,
                        title="search stage", fontsize=9.5, handletextpad=0.5,
                        borderpad=0.7, labelspacing=0.5,
                        facecolor=panel, edgecolor=grid)
        leg.get_title().set_color(sub)
        leg.get_title().set_fontsize(8.5)
        for txt in leg.get_texts():
            txt.set_color(ink)
        leg.set_zorder(6)
    for gx in range(0, 101, 20):
        ax.axvline(gx, color=grid, lw=0.8, zorder=1)
    for i, v in enumerate(vals):
        ax.annotate(f"{v:g}", (v, i), xytext=(6, 0), textcoords="offset points",
                    va="center", color=ink, fontsize=10, fontweight="bold")
    ax.set_yticks(list(y))
    ax.set_yticklabels(labels, color=ink, fontsize=10.5)
    ax.set_xlim(0, 108)
    ax.set_xlabel("search demand index  (DataForSEO Google Trends, 0–100, "
                  "relative not absolute volume)", color=sub, fontsize=10)
    ax.tick_params(axis="x", colors=sub, labelsize=9)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(grid)
    fig.text(0.065, 0.96, "Most capturable demand", fontsize=22, fontweight="bold",
             color=ink, ha="left", va="top")
    fig.text(0.935, 0.022, "FRONTRUN", fontsize=10, color=TOKENS["green_hex"],
             fontweight="bold", ha="right")
    plt.subplots_adjust(left=0.30, right=0.965, top=0.84, bottom=0.16)
    fig.savefig(out_path, facecolor=bg)
    plt.close(fig)
    return out_path


def render_diffusion_gap(model: dict, out_path: str) -> str:
    """VISUAL 6 (conditional) -- the diffusion-gap timeline strip, rendered ONLY
    when a frontrun term actually cleared the gate. 'creators minting the language
    now' vs 'search still flat', with the angle marked. Caller must guard on
    model['frontrun']['present']; we assert it here too and refuse to fabricate."""
    if not model["frontrun"]["present"] or not model["frontrun"]["rows"]:
        raise ValueError("render_diffusion_gap called with no frontrun term "
                         "(would fabricate a pre-wave call)")
    plt = _setup_mpl()
    bg, panel, ink, sub = (TOKENS["bg_dark"], TOKENS["panel_dark"],
                           TOKENS["ink_dark"], TOKENS["sub_dark"])
    green = TOKENS["green_hex"]
    fig, ax = plt.subplots(figsize=(12, 5.6), dpi=200)
    fig.patch.set_facecolor(bg)
    ax.set_facecolor(bg)
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 4)
    ax.axis("off")
    # two lanes: creators (active now) vs search (flat)
    ax.annotate("CREATORS minting the language now", (0.3, 3.1), color=ink,
                fontsize=13, fontweight="bold")
    ax.annotate("SEARCH still flat (pre-wave)", (0.3, 1.3), color=sub,
                fontsize=13, fontweight="bold")
    # creator lane: a filled climbing arrow (kept inside the frame)
    ax.annotate("", xy=(7.4, 2.8), xytext=(0.4, 2.3),
                arrowprops=dict(arrowstyle="-|>", color=green, lw=3.0,
                                connectionstyle="arc3,rad=-0.12"))
    # search lane: a flat line
    ax.plot([0.4, 9.6], [0.9, 0.95], color=sub, lw=2.4, zorder=3)
    rows = model["frontrun"]["rows"]
    names = ", ".join(r["concept_key"] for r in rows)
    # wrap + right-align the angle names so they never run off the right edge.
    wrapped = "\n".join(textwrap.wrap(names, width=22)) or names
    ax.annotate(wrapped, (9.5, 2.8), color=green, fontsize=11,
                fontweight="bold", va="center", ha="right")
    ax.annotate(
        "FRONTRUN — the diffusion gap\n"
        "creators active while search is flat.\n"
        "honest claim: qualitative, no lead-time number.",
        (5.0, 0.25), ha="center", va="bottom", color=ink, fontsize=10,
        bbox=dict(boxstyle="round,pad=0.7", fc=panel, ec=green, lw=1.6))
    fig.text(0.065, 0.95, "One open lane", fontsize=22, fontweight="bold",
             color=ink, ha="left", va="top")
    fig.text(0.935, 0.04, "FRONTRUN", fontsize=10, color=green,
             fontweight="bold", ha="right")
    plt.subplots_adjust(left=0.05, right=0.965, top=0.82, bottom=0.08)
    fig.savefig(out_path, facecolor=bg)
    plt.close(fig)
    return out_path


# ---- text-heavy social cards (matplotlib/PIL, no browser) ------------------ #
def render_pull_quote_card(model: dict, out_path: str) -> str:
    """VISUAL 4 (standalone) -- the strongest mined verbatim as an oversized
    branded social card. Premium: dark bg, emerald accent bar, the Frontrun
    wordmark, generous padding, the real quote wrapped cleanly."""
    pq = model.get("pull_quote")
    if not pq:
        return _render_text_card(model, out_path, kicker="MINED MARKET VOICE",
                                 big="(no strong mined verbatim cited in this run)",
                                 small="")
    return _render_text_card(
        model, out_path, kicker="MINED MARKET VOICE",
        big="“" + pq["text"].strip() + "”",
        small=f"{model['brand']}  ·  {pq['ev_id']}")


def render_angle_tile(model: dict, out_path: str, *, size: tuple = (1080, 1080)) -> str:
    """VISUAL 5 (standalone) -- the run-this-week angle as a self-contained social
    card: enemy belief + headline + mined proof + the Frontrun mark. Exported in a
    given size (square 1080x1080 or portrait 1080x1350)."""
    rtw = model["run_this_week"]
    return _render_angle_tile_pil(model, rtw, out_path, size=size)


# --- PIL implementation: these are text-dense cards where PIL gives cleaner
#     typographic control than matplotlib text layout. No browser needed. ----- #
def _load_pil_fonts():
    from PIL import ImageFont
    import matplotlib.font_manager as fm

    def _find(names, size):
        for n in names:
            try:
                p = fm.findfont(n, fallback_to_default=False)
                return ImageFont.truetype(p, size)
            except Exception:
                continue
        return ImageFont.load_default()
    return _find


# emoji / pictographs the card TTF fonts (Inter / Arial / DejaVu) can't render —
# they show as tofu boxes (□) on the social cards. The HTML brief renders them fine
# (browser fonts), so this strip is scoped to the PIL cards only.
_EMOJI_RE = re.compile(
    "[\U0001F000-\U0001FAFF"   # emoji, pictographs, flags, skin-tone modifiers
    "\U00002600-\U000027BF"    # misc symbols + dingbats (checkmarks, sparkles, sun)
    "\U00002300-\U000023FF"    # misc technical (alarm clock, hourglass)
    "\U00002B00-\U00002BFF"    # misc symbols & arrows (stars)
    "\U00002190-\U000021FF"    # arrows
    "\U0000FE00-\U0000FE0F"    # variation selectors
    "‍⃣ℹ]+",     # ZWJ, keycap combiner, info source
    flags=re.UNICODE,
)


def _strip_emoji(text: str) -> str:
    """Remove emoji/pictographic glyphs the social-card fonts can't draw. Collapses
    the whitespace the removal leaves, so a quote like "let's talk 👏🏿👏🏿 #tag"
    becomes "let's talk #tag" instead of "let's talk □□□□ #tag"."""
    if not text:
        return text
    cleaned = _EMOJI_RE.sub("", text)
    return re.sub(r"\s{2,}", " ", cleaned).strip()


def _wrap_to_width(draw, text, font, max_w):
    text = _strip_emoji(text)
    words = text.split()
    lines, cur = [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if draw.textlength(trial, font=font) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def _hex(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def _render_text_card(model, out_path, *, kicker, big, small):
    from PIL import Image, ImageDraw
    W, H = 1080, 1080
    bg = _hex(TOKENS["bg_dark"])
    ink = _hex(TOKENS["ink_dark"])
    sub = _hex(TOKENS["sub_dark"])
    green = _hex(TOKENS["green_hex"])
    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img)
    find = _load_pil_fonts()
    f_kick = find(["Inter", "Arial", "DejaVu Sans"], 30)
    f_big = find(["Inter", "Arial", "DejaVu Sans"], 58)
    f_small = find(["JetBrains Mono", "DejaVu Sans Mono", "Menlo"], 28)
    f_wm = find(["JetBrains Mono", "DejaVu Sans Mono", "Menlo"], 30)
    pad = 90
    # emerald accent bar
    d.rectangle([0, 0, W, 8], fill=green)
    # subtle grid texture
    for gx in range(0, W, 60):
        d.line([(gx, 0), (gx, H)], fill=_hex(TOKENS["grid_dark"]), width=1)
    for gy in range(0, H, 60):
        d.line([(0, gy), (W, gy)], fill=_hex(TOKENS["grid_dark"]), width=1)
    d.text((pad, pad), kicker, font=f_kick, fill=green)
    # big quote, wrapped
    lines = _wrap_to_width(d, big, f_big, W - 2 * pad)
    y = pad + 90
    for ln in lines[:9]:
        d.text((pad, y), ln, font=f_big, fill=ink)
        y += 74
    if small:
        d.text((pad, H - pad - 36), small, font=f_small, fill=sub)
    d.text((W - pad - int(d.textlength("FRONTRUN", font=f_wm)), pad),
           "FRONTRUN", font=f_wm, fill=green)
    img.save(out_path)
    return out_path


def _render_angle_tile_pil(model, rtw, out_path, *, size):
    from PIL import Image, ImageDraw
    W, H = size
    bg = _hex(TOKENS["bg_dark"])
    ink = _hex(TOKENS["ink_dark"])
    sub = _hex(TOKENS["sub_dark"])
    green = _hex(TOKENS["green_hex"])
    hot = _hex(TOKENS["hot_hex"])
    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img)
    find = _load_pil_fonts()
    f_kick = find(["Inter", "Arial", "DejaVu Sans"], 28)
    f_head = find(["Inter", "Arial", "DejaVu Sans"], 60)
    f_body = find(["Inter", "Arial", "DejaVu Sans"], 32)
    f_quote = find(["Inter", "Arial", "DejaVu Sans"], 34)
    f_wm = find(["JetBrains Mono", "DejaVu Sans Mono", "Menlo"], 30)
    pad = 84
    d.rectangle([0, 0, W, 8], fill=green)
    for gx in range(0, W, 60):
        d.line([(gx, 0), (gx, H)], fill=_hex(TOKENS["grid_dark"]), width=1)
    for gy in range(0, H, 60):
        d.line([(0, gy), (W, gy)], fill=_hex(TOKENS["grid_dark"]), width=1)
    y = pad
    d.text((pad, y), "RUN THIS WEEK", font=f_kick, fill=green)
    y += 64
    # enemy belief
    if rtw.get("enemy_belief"):
        d.text((pad, y), "ENEMY BELIEF", font=f_kick, fill=hot)
        y += 44
        for ln in _wrap_to_width(d, rtw["enemy_belief"], f_body, W - 2 * pad)[:4]:
            d.text((pad, y), ln, font=f_body, fill=sub)
            y += 42
        y += 30
    # headline
    if rtw.get("headline"):
        for ln in _wrap_to_width(d, rtw["headline"], f_head, W - 2 * pad)[:5]:
            d.text((pad, y), ln, font=f_head, fill=ink)
            y += 74
        y += 24
    # mined proof, with an emerald accent bar to the left
    if rtw.get("mined"):
        bar_top = y
        qlines = _wrap_to_width(d, "“" + rtw["mined"] + "”", f_quote,
                                W - 2 * pad - 30)[:7]
        qy = y
        for ln in qlines:
            d.text((pad + 30, qy), ln, font=f_quote, fill=ink)
            qy += 46
        d.rectangle([pad, bar_top + 4, pad + 6, qy - 6], fill=green)
        y = qy + 16
        if rtw.get("mined_ev"):
            d.text((pad + 30, y), f"mined market voice · {rtw['mined_ev']}",
                   font=f_wm, fill=sub)
    # wordmark
    d.text((W - pad - int(d.textlength("FRONTRUN", font=f_wm)), H - pad - 10),
           "FRONTRUN", font=f_wm, fill=green)
    img.save(out_path)
    return out_path


# --------------------------------------------------------------------------- #
# ORCHESTRATION: produce all outputs for a run
# --------------------------------------------------------------------------- #
def render_run(model: dict, run_dir: str, *, log=print) -> dict:
    """Render every report artifact for a run from the shared model.

    Produces (zero-dep baseline, always):
      executive-brief.html
      social/stage-map.png, social/demand-bars.png, social/pull-quote.png,
      social/angle-tile-1x1.png, social/angle-tile-4x5.png
      social/diffusion-gap.png  (ONLY when a frontrun term cleared the gate)
    Best-effort (only if playwright importable):
      executive-brief.pdf, executive-brief.png

    Returns {html, social{...}, pdf?, png?, note?}. Never raises on an optional
    renderer being unavailable."""
    social_dir = os.path.join(run_dir, "social")
    os.makedirs(social_dir, exist_ok=True)
    produced = {"social": {}}

    # 1. charts + cards (matplotlib / PIL -- zero browser)
    rel = {}
    try:
        p = render_stage_map_scatter(model, os.path.join(social_dir, "stage-map.png"))
        produced["social"]["stage_map"] = p
        rel["stage_map"] = "social/stage-map.png"
    except Exception as e:
        log(f"  ! stage-map scatter failed: {e}")
    try:
        p = render_demand_bars(model, os.path.join(social_dir, "demand-bars.png"))
        produced["social"]["demand_bars"] = p
        rel["demand_bars"] = "social/demand-bars.png"
    except Exception as e:
        log(f"  ! demand bars failed: {e}")
    try:
        p = render_pull_quote_card(model, os.path.join(social_dir, "pull-quote.png"))
        produced["social"]["pull_quote"] = p
        rel["pull_quote"] = "social/pull-quote.png"
    except Exception as e:
        log(f"  ! pull-quote card failed: {e}")
    try:
        produced["social"]["angle_tile_1x1"] = render_angle_tile(
            model, os.path.join(social_dir, "angle-tile-1x1.png"), size=(1080, 1080))
        produced["social"]["angle_tile_4x5"] = render_angle_tile(
            model, os.path.join(social_dir, "angle-tile-4x5.png"), size=(1080, 1350))
    except Exception as e:
        log(f"  ! angle tile failed: {e}")
    # conditional diffusion-gap timeline ONLY when a frontrun term cleared the gate
    if model["frontrun"]["present"] and model["frontrun"]["rows"]:
        try:
            p = render_diffusion_gap(model, os.path.join(social_dir, "diffusion-gap.png"))
            produced["social"]["diffusion_gap"] = p
            rel["diffusion_gap"] = "social/diffusion-gap.png"
        except Exception as e:
            log(f"  ! diffusion-gap timeline failed: {e}")

    # 2. the designed HTML document (always, zero deps)
    html_str = render_html(model, social_files=rel)
    html_path = os.path.join(run_dir, "executive-brief.html")
    open(html_path, "w", encoding="utf-8").write(html_str)
    produced["html"] = html_path
    log(f"  wrote {html_path}")
    log(f"  wrote {len(produced['social'])} social PNG(s) under social/")

    # 3. best-effort PDF + PNG of the whole document (playwright only)
    pdf_png = _render_document_pdf_png(html_path, run_dir, log=log)
    produced.update(pdf_png)

    return produced


def _render_document_pdf_png(html_path: str, run_dir: str, *, log=print) -> dict:
    """Emit executive-brief.pdf + .png from the HTML via playwright IF importable.
    Skips silently (one log line) otherwise. Never hard-fails the run."""
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        log("  note: playwright not installed; skipping executive-brief.pdf/.png "
            "(optional, browser-only). HTML + social PNGs are complete.")
        return {}
    import pathlib
    out = {}
    pdf_path = os.path.join(run_dir, "executive-brief.pdf")
    png_path = os.path.join(run_dir, "executive-brief.png")
    try:
        uri = pathlib.Path(html_path).resolve().as_uri()
        with sync_playwright() as p:
            b = p.chromium.launch()
            pg = b.new_page(viewport={"width": 1100, "height": 1400},
                            device_scale_factor=2)
            pg.goto(uri, wait_until="networkidle")
            # hide the floating theme toggle so it never bleeds into the export.
            pg.add_style_tag(content=".theme-toggle{display:none!important}")
            pg.wait_for_timeout(900)
            pg.screenshot(path=png_path, full_page=True)
            pg.emulate_media(media="screen")
            # SINGLE-PAGE PDF: measure the document's real rendered height and size
            # the PDF page to it (+ a little slack) so the brief renders as ONE
            # continuous page with no awkward mid-content breaks. The break-inside
            # rules on the major blocks are a backstop.
            h = pg.evaluate(
                "Math.ceil(document.querySelector('.doc')"
                ".getBoundingClientRect().height)")
            pg.pdf(path=pdf_path, width="10.2in", height=f"{h + 24}px",
                   print_background=True, prefer_css_page_size=False,
                   margin={"top": "0", "bottom": "0", "left": "0", "right": "0"})
            b.close()
        out["pdf"] = pdf_path
        out["png"] = png_path
        log(f"  wrote {pdf_path} + {png_path} (playwright)")
    except Exception as e:
        log(f"  note: playwright present but document PDF/PNG render failed ({e}); "
            f"HTML + social PNGs are complete.")
    return out


# --------------------------------------------------------------------------- #
# HTML TEMPLATE PIECES  (the approved Emerald war-room tokens, generalized)
# --------------------------------------------------------------------------- #
_HTML_HEAD = """<!doctype html>
<html lang="en" data-theme="dark">
<head>
<meta charset="utf-8" />
<title>{title}</title>
<meta name="viewport" content="width=device-width, initial-scale=1" />
<link rel="preconnect" href="https://fonts.googleapis.com" />
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800;900&family=JetBrains+Mono:wght@400;500;700&display=swap" rel="stylesheet" />
<style>
{css}
</style>
</head>"""

_CSS = """
  :root, [data-theme="dark"] {
    --body-bg:#000; --bg-page:#0a0a0a;
    --doc-shadow:0 30px 80px rgba(0,0,0,.6), 0 0 0 1px rgba(255,255,255,.04);
    --border:rgba(255,255,255,.08); --border-line:rgba(255,255,255,.12); --rule:rgba(255,255,255,.06);
    --fg:hsl(0 0% 95%); --fg-strong:hsl(0 0% 100%); --muted:hsl(0 0% 64%); --dim:hsl(0 0% 42%);
    --surface:rgba(255,255,255,.018); --surface-2:rgba(0,0,0,.4); --hero-bg:rgba(0,0,0,.5);
    --green:oklch(.78 .19 158); --green-soft:oklch(.78 .19 158 / .10); --green-line:oklch(.78 .19 158 / .30); --green-glow:oklch(.78 .19 158 / .45);
    --amber:oklch(.80 .14 80); --amber-soft:oklch(.80 .14 80 / .10); --amber-line:oklch(.80 .14 80 / .32);
    --hot:oklch(.70 .22 25); --hot-soft:oklch(.70 .22 25 / .10); --hot-line:oklch(.70 .22 25 / .30);
    --grid:rgba(255,255,255,.035); --grid-size:44px;
    --bar-track:rgba(255,255,255,.06);
    --sans:"Inter",system-ui,sans-serif; --mono:"JetBrains Mono",ui-monospace,Menlo,monospace;
  }
  [data-theme="light"] {
    --body-bg:#eceee9; --bg-page:#ffffff;
    --doc-shadow:0 18px 50px rgba(20,40,30,.14), 0 0 0 1px rgba(20,40,30,.06);
    --border:rgba(20,40,30,.10); --border-line:rgba(20,40,30,.16); --rule:rgba(20,40,30,.08);
    --fg:hsl(160 12% 16%); --fg-strong:hsl(160 18% 10%); --muted:hsl(160 8% 36%); --dim:hsl(160 6% 50%);
    --surface:rgba(20,40,30,.025); --surface-2:rgba(20,40,30,.02); --hero-bg:rgba(255,255,255,.6);
    --green:oklch(.55 .15 158); --green-soft:oklch(.55 .15 158 / .10); --green-line:oklch(.55 .15 158 / .28); --green-glow:oklch(.55 .15 158 / .25);
    --amber:oklch(.62 .13 80); --amber-soft:oklch(.62 .13 80 / .12); --amber-line:oklch(.62 .13 80 / .30);
    --hot:oklch(.58 .19 25); --hot-soft:oklch(.58 .19 25 / .10); --hot-line:oklch(.58 .19 25 / .28);
    --grid:rgba(20,40,30,.04);
    --bar-track:rgba(20,40,30,.07);
  }
  * { box-sizing:border-box; }
  html,body { margin:0; padding:0; background:var(--body-bg); }
  body { font-family:var(--sans); color:var(--fg); -webkit-font-smoothing:antialiased; text-rendering:geometricPrecision; }
  .doc {
    width:10in; margin:0 auto; background:var(--bg-page); color:var(--fg);
    box-shadow:var(--doc-shadow); position:relative; overflow:hidden;
    background-image:linear-gradient(var(--grid) 1px,transparent 1px),linear-gradient(90deg,var(--grid) 1px,transparent 1px);
    background-size:var(--grid-size) var(--grid-size);
  }
  .pad { padding:64px 68px; }
  .accent-bar { height:3px; background:linear-gradient(90deg,var(--green),transparent 70%); }

  .eyebrow { font-family:var(--mono); font-size:11px; letter-spacing:.28em; text-transform:uppercase; color:var(--green); font-weight:600; }
  .hero { display:flex; justify-content:space-between; align-items:flex-start; gap:24px; }
  h1 { font-size:42px; line-height:1.04; font-weight:800; letter-spacing:-.02em; margin:14px 0 0; color:var(--fg-strong); text-transform:capitalize; }
  .provenance { font-size:13px; line-height:1.6; color:var(--muted); max-width:62ch; margin-top:18px; padding-left:14px; border-left:2px solid var(--green-line); }
  .badge { display:inline-flex; align-items:center; gap:8px; font-family:var(--mono); font-size:10.5px; letter-spacing:.12em; text-transform:uppercase; color:var(--green); background:var(--green-soft); border:1px solid var(--green-line); border-radius:999px; padding:7px 13px; white-space:nowrap; }
  .badge .dot { width:6px; height:6px; border-radius:50%; background:var(--green); }

  .statstrip { display:flex; flex-wrap:wrap; gap:0; margin-top:26px; border:1px solid var(--border); border-radius:10px; overflow:hidden; background:var(--surface-2); font-family:var(--mono); }
  .statstrip .stat { font-size:12px; color:var(--dim); padding:13px 18px; border-right:1px solid var(--rule); text-transform:uppercase; letter-spacing:.08em; }
  .statstrip .stat:last-child { border-right:none; }
  .statstrip .stat b { color:var(--green); font-weight:700; font-size:14px; margin-right:6px; }

  .sec { margin-top:52px; }
  .sec-k { font-family:var(--mono); font-size:11px; letter-spacing:.22em; text-transform:uppercase; color:var(--dim); display:flex; align-items:center; gap:12px; }
  .sec-k::before { content:""; width:22px; height:1px; background:var(--border-line); }
  .sec-h { font-size:23px; font-weight:700; letter-spacing:-.01em; color:var(--fg-strong); margin:10px 0 0; }
  .sec-note { font-size:13px; color:var(--muted); line-height:1.6; margin-top:8px; max-width:74ch; }

  .figure { margin-top:22px; border:1px solid var(--border); border-radius:12px; overflow:hidden; background:var(--surface-2); }
  .figure img { display:block; width:100%; height:auto; }

  .cards { display:grid; gap:14px; margin-top:22px; }
  .card { background:var(--surface); border:1px solid var(--border); border-radius:12px; padding:18px 20px; }
  .card.exposed { border-left:3px solid var(--hot-line); }
  .card .angle { font-family:var(--mono); font-size:13px; font-weight:600; color:var(--fg-strong); }
  .card.moving .angle { color:var(--green); }
  .card.exposed .angle { color:var(--hot); }
  .card p { font-size:14px; line-height:1.62; color:var(--fg); margin:8px 0 0; }
  .ev { font-family:var(--mono); font-size:11px; color:var(--dim); }
  .flag { font-family:var(--mono); font-size:10px; letter-spacing:.08em; text-transform:uppercase; color:var(--amber); background:var(--amber-soft); border:1px solid var(--amber-line); border-radius:5px; padding:2px 7px; margin-right:8px; }
  .micro { font-family:var(--mono); font-size:11.5px; color:var(--dim); line-height:1.6; margin-top:14px; font-style:italic; }

  .stage-map { margin-top:24px; border:1px solid var(--border); border-radius:14px; overflow:hidden; background:var(--surface-2); }
  .smrow { display:grid; grid-template-columns: 1fr 132px 120px; gap:0; align-items:center; padding:18px 22px; border-top:1px solid var(--rule); }
  .smrow:first-child { border-top:none; }
  .sm-angle { font-family:var(--mono); font-size:12.5px; color:var(--fg-strong); font-weight:500; line-height:1.45; padding-right:18px; }
  .sm-angle .sub { display:block; font-size:10.5px; color:var(--dim); margin-top:5px; font-weight:400; }
  .pill { font-family:var(--mono); font-size:10px; letter-spacing:.1em; text-transform:uppercase; font-weight:600; border-radius:999px; padding:5px 11px; display:inline-block; }
  .pill.rising { color:var(--green); background:var(--green-soft); border:1px solid var(--green-line); }
  .pill.mature { color:var(--amber); background:var(--amber-soft); border:1px solid var(--amber-line); }
  .pill.declining { color:var(--hot); background:var(--hot-soft); border:1px solid var(--hot-line); }
  .pill.watch { color:var(--dim); background:var(--surface); border:1px solid var(--border-line); }
  .move { font-family:var(--mono); font-size:11px; color:var(--muted); text-align:right; }
  .move b { color:var(--fg-strong); font-weight:600; }
  .bar-wrap { grid-column:1 / -1; margin-top:14px; }
  .bar-track { height:7px; background:var(--bar-track); border-radius:99px; overflow:hidden; position:relative; }
  .bar-fill { height:100%; border-radius:99px; }
  .bar-fill.rising { background:linear-gradient(90deg,var(--green-line),var(--green)); }
  .bar-fill.mature { background:linear-gradient(90deg,var(--amber-line),var(--amber)); }
  .bar-fill.declining { background:linear-gradient(90deg,var(--hot-line),var(--hot)); }
  .bar-fill.watch { background:linear-gradient(90deg,var(--border-line),var(--dim)); }
  .bar-meta { display:flex; justify-content:space-between; font-family:var(--mono); font-size:10.5px; color:var(--dim); margin-top:7px; gap:14px; }
  .dropped { font-family:var(--mono); font-size:11px; color:var(--dim); line-height:1.6; margin-top:16px; padding:14px 18px; background:var(--surface); border:1px dashed var(--border-line); border-radius:10px; }

  .pullquote { margin-top:30px; border:1px solid var(--green-line); border-radius:14px; padding:30px 34px 26px; background:var(--green-soft); position:relative; }
  .pullquote .mark { font-family:var(--sans); font-size:72px; line-height:.6; color:var(--green); opacity:.5; }
  .pullquote blockquote { margin:8px 0 0; font-size:24px; line-height:1.4; font-weight:600; letter-spacing:-.01em; color:var(--fg-strong); }
  .pullquote .cite { font-family:var(--mono); font-size:11px; letter-spacing:.12em; text-transform:uppercase; color:var(--green); margin-top:16px; }

  .frontrun { margin-top:24px; border:1px solid var(--border-line); border-radius:14px; padding:26px 28px; background:var(--surface); position:relative; }
  .frontrun .lbl { font-family:var(--mono); font-size:11px; letter-spacing:.2em; text-transform:uppercase; color:var(--muted); }
  .frontrun .verdict { font-size:18px; font-weight:600; color:var(--fg-strong); margin-top:10px; line-height:1.45; }
  .frontrun .why { font-size:13.5px; color:var(--muted); line-height:1.65; margin-top:10px; }

  .ritw { margin-top:24px; display:grid; gap:1px; background:var(--border); border:1px solid var(--border); border-radius:14px; overflow:hidden; }
  .ritw .row { background:var(--bg-page); padding:20px 24px; }
  .ritw .k { font-family:var(--mono); font-size:10.5px; letter-spacing:.16em; text-transform:uppercase; color:var(--green); }
  .ritw .v { font-size:15px; line-height:1.6; color:var(--fg); margin-top:9px; }
  .ritw .v.headline { font-size:21px; font-weight:700; color:var(--fg-strong); letter-spacing:-.01em; }
  .ritw .v .gen { color:var(--dim); }
  .ritw .v .mined { color:var(--fg-strong); }
  .ritw .quote { border-left:2px solid var(--green-line); padding-left:14px; }

  .foot { margin-top:56px; padding-top:24px; border-top:1px solid var(--rule); display:flex; justify-content:space-between; align-items:center; gap:18px; }
  .foot .l { font-family:var(--mono); font-size:11px; color:var(--dim); line-height:1.6; }
  .foot .wm { font-family:var(--mono); font-size:13px; letter-spacing:.18em; text-transform:uppercase; color:var(--green); font-weight:700; }

  .theme-toggle { position:fixed; top:18px; right:18px; z-index:50; font-family:var(--mono); font-size:11px; letter-spacing:.1em; text-transform:uppercase; color:var(--green); background:var(--green-soft); border:1px solid var(--green-line); border-radius:999px; padding:8px 14px; cursor:pointer; }
  @media print { .theme-toggle { display:none; } .doc { box-shadow:none; } }

  /* ---- brand strip (top) ---- */
  .brandbar { display:flex; justify-content:space-between; align-items:center; margin:0 0 22px; padding:0 2px; }
  .brandbar .bp { font-family:var(--mono); font-weight:700; font-size:13px; letter-spacing:.22em; text-transform:uppercase; color:var(--fg-strong); }
  .brandbar .bp .by { color:var(--dim); font-weight:400; letter-spacing:.1em; }
  .brandbar .tag { font-family:var(--mono); font-size:11px; letter-spacing:.2em; text-transform:uppercase; color:var(--green); font-weight:700; }

  /* ---- HERO (clean, no nested boxes; block overrides the legacy flex above) ---- */
  .hero { display:block; margin:4px 0 0; }
  .hero .eyebrow2 { font-family:var(--mono); font-size:11px; letter-spacing:.24em; text-transform:uppercase; color:var(--green); font-weight:600; }
  .hero-title { font-size:54px; line-height:1.0; font-weight:800; letter-spacing:-.032em; margin:14px 0 0; color:var(--fg-strong); text-transform:capitalize; }
  .hero-verdict { font-size:19px; line-height:1.45; color:var(--muted); margin:16px 0 0; max-width:62ch; }
  .hero-verdict b { color:var(--fg-strong); font-weight:700; }
  .hero-verdict .em { color:var(--green); font-weight:700; }

  /* one clean demand-spectrum bar (solid tints + hairlines, no glow) */
  .spectrum { display:flex; margin:30px 0 0; border:1px solid var(--border-line); border-radius:14px; overflow:hidden; }
  .spectrum .seg { flex:1; padding:22px 22px 19px; border-left:1px solid var(--rule); background:var(--surface-2); }
  .spectrum .seg:first-child { border-left:none; }
  .spectrum .seg .n { font-family:var(--sans); font-size:40px; font-weight:800; letter-spacing:-.04em; line-height:1; color:var(--dim); display:block; }
  .spectrum .seg .l { font-family:var(--mono); font-size:11px; letter-spacing:.18em; text-transform:uppercase; color:var(--muted); margin-top:11px; display:block; }
  .spectrum .seg .m { font-family:var(--mono); font-size:9.5px; letter-spacing:.06em; text-transform:uppercase; color:var(--dim); margin-top:4px; display:block; }
  .spectrum .seg.mat { background:var(--amber-soft); } .spectrum .seg.mat .n, .spectrum .seg.mat .l { color:var(--amber); }
  .spectrum .seg.ris { background:var(--green-soft); border-left:2px solid var(--green); } .spectrum .seg.ris .n, .spectrum .seg.ris .l { color:var(--green); }

  /* ---- CTA (bottom) ---- */
  .cta { margin:48px 0 0; border:1px solid var(--green-line); border-radius:18px; background:linear-gradient(158deg, var(--green-soft) 0%, var(--surface-2) 62%); padding:38px 36px 34px; text-align:center; }
  .cta .k { font-family:var(--mono); font-size:11px; letter-spacing:.2em; text-transform:uppercase; color:var(--green); font-weight:700; }
  .cta h3 { font-size:27px; font-weight:800; letter-spacing:-.02em; color:var(--fg-strong); margin:12px 0 0; line-height:1.12; }
  .cta p { font-size:15px; line-height:1.55; color:var(--muted); margin:13px auto 0; max-width:52ch; }
  .cta .btn { display:inline-block; margin:24px 0 0; font-family:var(--mono); font-size:13.5px; letter-spacing:.1em; text-transform:uppercase; font-weight:700; color:#04140d; background:var(--green); border-radius:11px; padding:16px 30px; text-decoration:none; }
  .cta .sub { font-family:var(--mono); font-size:10.5px; letter-spacing:.08em; text-transform:uppercase; color:var(--dim); margin-top:15px; }

  /* ---- keep blocks intact across PDF page breaks ---- */
  .sec, .card, .smrow, .figure, .pullquote, .frontrun, .ritw, .cta, .hero, .spectrum, .stage-map, .statstrip { break-inside:avoid; }
"""

_THEME_TOGGLE = """<button class="theme-toggle" onclick="(function(){var h=document.documentElement;h.setAttribute('data-theme',h.getAttribute('data-theme')==='dark'?'light':'dark');})()">theme</button>"""
