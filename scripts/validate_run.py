#!/usr/bin/env python3
"""validate_run.py - deterministic gate for a Frontrun run.

A run that silently dropped a file or emitted an evidence card pointing at a
non-existent source produces a beautiful, wrong brief pack. That is the worst
failure mode for a source-backed product: it breaks the "every claim traces to
source" promise invisibly. This validator catches it with no judgment and no API
spend.

Checks (hard errors fail the run, warnings do not):
  - files present: every numbered artifact + run-manifest.json
  - schema conformance: evidence cards + manifest validate against the JSON schemas
  - referential integrity: every card.source_id resolves to a row in
    01-source-index.md; every receipt (ev_xxx) in the slate/briefs resolves to a
    real card
  - receipt rule: the angle slate and each brief cite at least one evidence_id
  - claim anchoring (BLOCKER 1a): every factual claim line in executive-brief.md
    (and every slate opportunity's thesis) must cite >=1 evidence_id that
    resolves to a card. Cards' verbatims are containment-checked, so an anchored
    citation is a real, raw-traceable quote. This proves a claim is ANCHORED to a
    quote; it does NOT prove semantic entailment (that heuristic check is the
    grounding pass in run.py, surfaced in brief-integrity.json, not a hard gate).
  - movement-signals .md/.json agreement (SHOULD-FIX 3): the human-readable
    movement-signals.md must match the authoritative movement-signals.json.
  - hybrid runs (BLOCKER 2): a dir carrying BOTH fast and packet artifacts is
    validated on BOTH surfaces, so tampering on either fails the run.
  - confidence gating: the angle slate references only direct_quote /
    strong_inference cards (weak_pattern / do_not_use_yet belong in the watchlist)
  - manifest truth (warning): recomputed counts/distributions vs the manifest
  - thin pool (warning): below threshold without thin_pool=true
  - banned phrases (warning): vendor slop found in slate/brief copy

Usage:
  python3 scripts/validate_run.py <run_dir> [--json] [--strict]

Exit code 0 = pass (or pass_with_warnings), 1 = fail. With --strict, warnings fail too.
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
SCHEMA_DIR = os.path.normpath(os.path.join(HERE, "..", "shared", "schemas"))

# Two run shapes the validator accepts:
#   PACKET  - the agent-native run (00-intake .. 08-watchlist + the packet manifest).
#             This is what the golden examples are.
#   FAST    - the run.py one-command orchestrator output (00-target.md +
#             executive-brief.md + recall/guard/gate reports + the fast manifest).
# Each shape validates against its OWN required artifact set and manifest shape;
# the shared referential-integrity / receipt / containment checks apply to
# whichever artifacts exist.
PACKET_REQUIRED_FILES = [
    "00-intake.md",
    "00b-scope-contract.md",
    "01-source-index.md",
    "02-evidence-cards.json",
    "03-voice-map.md",
    "04-objection-map.md",
    "04b-competitor-map.md",
    "05-creator-map.md",
    "06-angle-slate.md",
    "07-brief-pack.md",
    "08-watchlist.md",
    "run-manifest.json",
]
# Back-compat alias (some callers/tests import REQUIRED_FILES).
REQUIRED_FILES = PACKET_REQUIRED_FILES

FAST_REQUIRED_FILES = [
    # NOTE: 00-target.md is produced by the target-resolver, which only runs for
    # --url runs. A --query (category) run legitimately has no target resolution,
    # so 00-target.md is NOT hard-required here; it stays a fast-mode detection
    # signal in detect_surfaces. Core fast artifacts below are always present.
    "01-source-index.md",
    "02-evidence-cards.json",
    "executive-brief.md",
    "movement-signals.md",
    # BLOCKER 2: movement-signals.json is the AUTHORITATIVE artifact the brief
    # consumes (run.py stage_brief reads gap_data['signals']). It was previously
    # NOT required and never cross-checked, so a laundered .json (inflated score,
    # flipped classification, ad/search ids smuggled into user_evidence_ids) shipped
    # undetected. It is now required AND recomputed from disk and compared.
    "movement-signals.json",
    # BLOCKER 2: search-receipts.json is the no-spend RAW anchor for the
    # search-trajectory gate. movement-signals.json's search_classification /
    # search_trajectory.metrics / gate_decision / recommended_move are all DERIVED
    # from each term's trajectory; without a persisted receipt a forged early/
    # frontrun framing has nothing to be checked against. The pipeline now always
    # writes this file (empty `terms` when the gate degraded), so its absence means
    # the run never reached the gate -- validation fails closed on any signal that
    # nonetheless presents an early/frontrun framing.
    "search-receipts.json",
    "extracted-frames.gated.json",
    "recall-report.json",
    "guard-report.json",
    "gate-log.json",
    "run-manifest.json",
]

CONFIDENCE_ENUM = {"direct_quote", "strong_inference", "weak_pattern", "do_not_use_yet"}
SLATE_CONFIDENCE = {"direct_quote", "strong_inference"}
SPEAKER_ENUM = {
    "customer", "prospect", "creator", "competitor", "reviewer",
    "support_agent", "sales_rep", "unknown",
}
CARD_REQUIRED = [
    "evidence_id", "source_id", "verbatim", "speaker_type", "theme",
    "tension", "confidence", "usable_for", "why_it_matters", "do_not_claim",
]

BANNED_PHRASES = [
    "actionable insights", "single source of truth", "busy founders want efficiency",
    "customers value authenticity", "seamless", "robust", "synergy", "elevate",
    "unlock", "leverage", "supercharge", "game-changer", "next-gen", "best-in-class",
]

# Canonical thin-pool thresholds. Single source of definition for the whole kit
# (run-contract.md, source-intake SKILL, examples, and README must cite these).
THIN_SOURCE_COUNT = 12
THIN_SOURCE_TYPES = 3

# How closely a stated ranked_score must match the recomputed value.
SCORE_TOLERANCE = 0.1

SRC_RE = re.compile(r"\bsrc_\d{3,}\b")
SRC_ROW_RE = re.compile(r"\|\s*(src_\d{3,})\s*\|\s*([^|]+?)\s*\|")  # captures src_id + source_type col
RAW_PATH_RE = re.compile(r"raw/[\w./%-]+?\.(?:md|txt|csv|json|html|pdf)\b")
EV_RE = re.compile(r"\bev_\d{3,}\b")
JSON_BLOCK_RE = re.compile(r"```json\s*(.*?)```", re.DOTALL)


def _normalize_quote_text(text: str) -> str:
    """Normalize for direct-quote containment: NFC, unescape HTML, drop simple
    HTML/markdown markup, fold smart punctuation, collapse whitespace, lowercase.

    Deliberately lossy and symmetric (applied to BOTH the card verbatim and the
    raw source text) so a real quote survives the round-trip while a fabricated
    sentence does not become a coincidental substring."""
    if not text:
        return ""
    t = unicodedata.normalize("NFC", text)
    t = html.unescape(t)
    t = re.sub(r"<[^>]+>", " ", t)          # strip simple HTML tags
    t = re.sub(r"[*_`>#\[\]]", " ", t)      # strip simple markdown markers
    # fold smart quotes / dashes / ellipsis to ASCII
    for a, b in (
        ("“", '"'), ("”", '"'), ("‘", "'"), ("’", "'"),
        ("—", " "), ("–", "-"), ("…", "..."),
    ):
        t = t.replace(a, b)
    t = re.sub(r"\s+", " ", t).strip().lower()
    return t


def _build_source_raw_text(run_dir: str, index_text: str) -> dict:
    """source_id -> normalized raw source text, for direct-quote containment.

    Two capture conventions exist across run shapes:
      * PACKET runs name a per-source file in the source-index url_or_path column
        (e.g. `raw/source-001.md`); each src maps to that file's text.
      * FAST runs (run.py) also keep a `raw-pool.jsonl` whose rows carry the EXACT
        per-source text keyed by source_id. The per-source raw_path files in a
        fast run are coarse scraped batch blobs (one file holds many sources), so
        the jsonl row is the authoritative per-source text and is preferred when
        present.
    """
    by_src: dict[str, str] = {}

    # 1. raw-pool.jsonl (authoritative per-source text when present)
    pool_path = os.path.join(run_dir, "raw-pool.jsonl")
    if os.path.isfile(pool_path):
        try:
            with open(pool_path, "r", encoding="utf-8") as fh:
                for raw in fh:
                    raw = raw.strip()
                    if not raw:
                        continue
                    try:
                        it = json.loads(raw)
                    except Exception:
                        continue
                    sid = it.get("source_id")
                    if sid and it.get("text"):
                        by_src[sid] = _normalize_quote_text(str(it["text"]))
        except OSError:
            pass

    # 2. per-source raw_path files named in the source-index (fallback / packet).
    #    A row maps its src_id to the raw/ path that appears on the same line.
    for line in index_text.splitlines():
        if not line.strip().startswith("| src_"):
            continue
        sid = line.strip().strip("|").split("|")[0].strip()
        if sid in by_src:
            continue  # jsonl text already authoritative
        m = RAW_PATH_RE.search(line)
        if not m:
            continue
        p = os.path.join(run_dir, m.group(0))
        if os.path.isfile(p):
            try:
                by_src[sid] = _normalize_quote_text(_read(p))
            except OSError:
                pass
    return by_src


# Brief section headers (mirror run.py's tolerant matchers). The two
# market-assertion sections carry factual claims that must be anchored; the
# "run this week" action block is an instruction, not a market assertion, so it
# is deliberately NOT subject to the anchoring check (its mined line still cites
# an id, but its enemy-belief / headline / operator-action lines are agent
# framing).
_BRIEF_MOVING_RE = re.compile(
    r"^#{1,6}\s*where the category(?:'|’)?s?(?:\s+is)? moving\b.*$",
    re.IGNORECASE | re.MULTILINE)
_BRIEF_EXPOSED_RE = re.compile(
    r"^#{1,6}\s*where (?:it(?:'|’)?s?(?:\s+is)?|competitors are|"
    r"the category(?:'|’)?s?(?:\s+is)?) exposed\b.*$",
    re.IGNORECASE | re.MULTILINE)
_BRIEF_RUN_RE = re.compile(r"^#{1,6}\s*run this week\b.*$",
                           re.IGNORECASE | re.MULTILINE)
_ANY_HEADER_RE = re.compile(r"^#{1,6}\s", re.MULTILINE)


def _brief_claim_sections(md: str) -> dict:
    """{'where the category is moving': (start,end), 'where it's exposed': (...)}
    char spans of the two market-assertion section BODIES."""
    spans = {}
    headers = [
        ("where the category is moving", _BRIEF_MOVING_RE.search(md)),
        ("where it's exposed", _BRIEF_EXPOSED_RE.search(md)),
    ]
    for label, hit in headers:
        if not hit:
            continue
        body_start = hit.end()
        # end at the next markdown header of any kind
        nxt = _ANY_HEADER_RE.search(md, body_start)
        body_end = nxt.start() if nxt else len(md)
        spans[label] = (body_start, body_end)
    return spans


def _factual_claim_lines(section_body: str) -> list:
    """Lines in a section body that assert a fact and therefore must be anchored.

    A factual claim line is a non-empty bullet ('- ...' / '* ...') or a prose
    sentence. We skip blank lines, sub-label scaffolding, and lines that are
    purely a header echo. Kept deliberately simple: ANY non-empty content line
    that is not obviously structural is treated as a claim that needs an anchor,
    which is the conservative (fail-toward-requiring-a-receipt) choice."""
    out = []
    for raw in section_body.splitlines():
        ln = raw.strip()
        if not ln:
            continue
        if ln.startswith("#"):
            continue
        # strip a leading bullet marker for emptiness checks
        body = re.sub(r"^[-*]\s*", "", ln)
        if not body:
            continue
        # DESCRIPTIVE SCAFFOLDING (not a market claim): a fully-italic line
        # (_..._) is the section's framing/limitation note, never an asserted
        # market fact. It carries no quoted verbatim and makes no claim about a
        # competitor or customer, so it does not require an evidence anchor. This
        # lets a section state its own scope or an explicit degraded/limitation
        # note (e.g. 'search stage unverified') without tripping the anchoring
        # check. Any line that asserts a fact must still be a bullet/prose with a
        # citation. The italics are stripped before the emptiness check above.
        if re.match(r"^_.*_$", body):
            continue
        out.append(ln)
    return out


_EV_ID_AFTER_QUOTE_RE = re.compile(r"^\s*\(?\s*(ev_\d{3,})")


def _strip_quoted_spans(text: str, verbatim_by_id: dict | None = None) -> str:
    """Return only the brief's OWN generated copy, dropping real card verbatims.

    A quoted span is a protected card verbatim ONLY when it is immediately
    followed by a (ev_###) citation AND the quoted text is actually contained in
    that card's verbatim (BLOCKER 3). The adjacent ev id alone is NOT enough: a
    line like `headline: "Unlock your best-in-class sleep engine now!" (ev_001)`
    hides banned copy + '!' behind a real id that never said it. We resolve the
    id, and require the quoted span to be a substring of that card's verbatim
    after the SAME normalization the raw quote-containment check uses
    (_normalize_quote_text). If it is not contained, the span is the agent's OWN
    copy dressed in a real id and stays IN the check (so banned-phrase /
    exclamation scanning catches it). If a real customer wrote 'unlock' or ended a
    line with '!', the quote IS contained and is correctly excluded as evidence.

    `verbatim_by_id` maps evidence_id -> raw verbatim. When omitted (e.g. a caller
    that has no cards), we fall back to the old id-adjacency rule. Mirrors run.py's
    _clean_generated_copy so the validator and the cleaner agree on what is copy."""
    parts = text.split('"')
    kept = []
    for i, seg in enumerate(parts):
        if i % 2 == 0:
            kept.append(seg)  # outside quotes -> always our copy
        else:
            following = parts[i + 1] if i + 1 < len(parts) else ""
            if _quote_is_protected_verbatim(seg, following, verbatim_by_id):
                continue  # real, contained verbatim -> not our copy
            kept.append(seg)  # generated copy (uncited OR quote not in the card)
    return " ".join(kept)


def _quote_is_protected_verbatim(quoted: str, following: str,
                                 verbatim_by_id: dict | None) -> bool:
    """True iff a quoted span is a real card verbatim: it is immediately followed
    by an (ev_###) citation AND (when card verbatims are available) the quoted text
    is contained in that card's verbatim under _normalize_quote_text. Shared by the
    validator and run.py's cleaner so both agree on what counts as protected."""
    m = _EV_ID_AFTER_QUOTE_RE.match(following)
    if not m:
        return False
    if verbatim_by_id is None:
        return True  # no cards to check against -> id-adjacency is the best we have
    verbatim = verbatim_by_id.get(m.group(1))
    if verbatim is None:
        return False  # cites an id with no card -> treat as our copy (scan it)
    return _normalize_quote_text(quoted) in _normalize_quote_text(verbatim)


def detect_surfaces(run_dir: str) -> set:
    """Return the SET of run surfaces present: any of {'fast', 'packet'}.

    BLOCKER 2: a directory that carries BOTH fast-only artifacts
    (executive-brief.md / 00-target.md) AND packet-only artifacts
    (00-intake.md / 06-angle-slate.md) is a HYBRID. The previous detect_mode
    returned a single mode and preferred 'packet', which meant a hybrid dir's
    tampered fast artifacts (e.g. an executive-brief.md citing ev_999 or a
    laundered movement-signals.json) were never checked. We now validate EVERY
    surface that is present, so tampering on either surface fails the run. A dir
    with neither marker defaults to packet (the historical default)."""
    has_target = os.path.isfile(os.path.join(run_dir, "00-target.md"))
    has_brief = os.path.isfile(os.path.join(run_dir, "executive-brief.md"))
    has_signals = os.path.isfile(os.path.join(run_dir, "movement-signals.json"))
    has_intake = os.path.isfile(os.path.join(run_dir, "00-intake.md"))
    has_slate = os.path.isfile(os.path.join(run_dir, "06-angle-slate.md"))
    surfaces = set()
    if has_target or has_brief or has_signals:
        surfaces.add("fast")
    if has_intake or has_slate:
        surfaces.add("packet")
    if not surfaces:
        surfaces.add("packet")  # historical default for an ambiguous dir
    return surfaces


def detect_mode(run_dir: str) -> str:
    """Back-compat single-label view: 'fast' unless a packet-only artifact makes
    it a pure packet run. Hybrids report 'hybrid'. Prefer detect_surfaces()."""
    s = detect_surfaces(run_dir)
    if s == {"fast"}:
        return "fast"
    if s == {"packet"}:
        return "packet"
    return "hybrid"


def _json_blocks(text: str) -> list:
    """Extract and parse every fenced ```json block. Unparseable blocks are skipped."""
    out = []
    for m in JSON_BLOCK_RE.finditer(text):
        try:
            out.append(json.loads(m.group(1)))
        except Exception:
            pass
    return out


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.info: dict[str, object] = {}

    def err(self, msg: str) -> None:
        self.errors.append(msg)

    def warn(self, msg: str) -> None:
        self.warnings.append(msg)


def _try_jsonschema():
    try:
        import jsonschema  # type: ignore
        return jsonschema
    except Exception:
        return None


def _load_json(path: str):
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def _read(path: str) -> str:
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


# NICE 5: movement scores are rounded to 3 decimals at write time in
# diffusion_gap.classify_and_score, so the on-disk value must match the
# recomputation to within half a unit in the last (3rd) decimal place. A tight
# 0.0005 tolerance means a +0.005 nudge (which the old 0.01 tolerance let pass)
# now fails as score tampering.
MOVEMENT_SCORE_TOLERANCE = 0.0005


def _validate_movement_signals(run_dir: str, cards: list, r: "Report") -> None:
    """BLOCKER 2: recompute the diffusion gap from disk and compare to the on-disk
    movement-signals.json, plus assert per-signal voice-layer purity.

    The recompute reuses frontrun_core.diffusion_gap.classify_and_score so it is
    byte-for-byte the algorithm run.py used. Any divergence in score (beyond a
    tiny float tolerance), classification, or evidence-id sets is a tampered /
    stale signals file and FAILS the run. Independently, every signal's
    user_evidence_ids must be user-layer cards and creator_evidence_ids
    creator-layer cards (a card's own voice_layer is authoritative; the gate
    enforces frame purity, so a signal carrying a cross-layer id is laundering)."""
    sig_path = os.path.join(run_dir, "movement-signals.json")
    try:
        on_disk = _load_json(sig_path)
    except Exception as exc:
        r.err(f"movement-signals.json is not valid JSON: {exc}")
        return
    disk_signals = on_disk.get("signals") if isinstance(on_disk, dict) else None
    if not isinstance(disk_signals, list):
        r.err("movement-signals.json has no 'signals' array")
        return

    # layer map from the cards themselves (authoritative)
    layer_by_id = {c.get("evidence_id"): c.get("voice_layer")
                   for c in cards if isinstance(c, dict)}

    # ---- voice-layer purity of the on-disk signals ----
    for s in disk_signals:
        if not isinstance(s, dict):
            continue
        ck = s.get("concept_key", "?")
        for e in s.get("user_evidence_ids") or []:
            lyr = layer_by_id.get(e)
            if lyr != "user":
                r.err(f"movement-signals.json signal '{ck}': user_evidence_ids "
                      f"contains {e} which is '{lyr}'-layer, not user "
                      f"(non-user evidence laundered into a user signal)")
        for e in s.get("creator_evidence_ids") or []:
            lyr = layer_by_id.get(e)
            if lyr != "creator":
                r.err(f"movement-signals.json signal '{ck}': creator_evidence_ids "
                      f"contains {e} which is '{lyr}'-layer, not creator")

    # ---- recompute the gap from gated frames + cards and compare ----
    gated_path = os.path.join(run_dir, "extracted-frames.gated.json")
    if not os.path.isfile(gated_path):
        r.err("extracted-frames.gated.json missing; cannot recompute movement signals "
              "to verify movement-signals.json")
        return
    try:
        repo_root = os.path.dirname(HERE)
        if repo_root not in sys.path:
            sys.path.insert(0, repo_root)
        from frontrun_core import diffusion_gap as _dg  # type: ignore
    except Exception as exc:
        r.err(f"cannot import frontrun_core.diffusion_gap to verify movement signals: {exc}")
        return

    try:
        frames = _load_json(gated_path)
        frames_key = on_disk.get("frames_key")
        block = None
        if frames_key and frames_key in frames:
            block = frames[frames_key]
        else:
            keys = [k for k in frames.keys() if not str(k).startswith("_")]
            if len(keys) == 1:
                block = frames[keys[0]]
        if not isinstance(block, dict):
            r.err(f"cannot locate frames block (key={frames_key}) in "
                  f"extracted-frames.gated.json to recompute movement signals")
            return
        source_dates = _dg.parse_source_dates(run_dir)
        source_types = _dg.parse_source_types(run_dir)
        cards_by_id, layer_of = _dg.index_cards(cards, source_types)
        recomputed = _dg.classify_and_score(block, cards_by_id, layer_of, source_dates)
    except Exception as exc:
        r.err(f"failed to recompute movement signals from disk: {exc}")
        return

    rec_by_key = {s["concept_key"]: s for s in recomputed}
    disk_by_key = {s.get("concept_key"): s for s in disk_signals if isinstance(s, dict)}

    # every on-disk signal must match a recomputed one
    for ck, s in disk_by_key.items():
        exp = rec_by_key.get(ck)
        if exp is None:
            r.err(f"movement-signals.json signal '{ck}' does not exist in the "
                  f"recomputation from gated frames + cards (fabricated/stale signal)")
            continue
        if s.get("classification") != exp.get("classification"):
            r.err(f"movement-signals.json signal '{ck}': classification "
                  f"'{s.get('classification')}' != recomputed '{exp.get('classification')}'")
        ds = s.get("movement_score")
        es = exp.get("movement_score")
        if isinstance(ds, (int, float)) and isinstance(es, (int, float)):
            if abs(ds - es) > MOVEMENT_SCORE_TOLERANCE:
                r.err(f"movement-signals.json signal '{ck}': movement_score {ds} != "
                      f"recomputed {es} (score tampering)")
        else:
            r.err(f"movement-signals.json signal '{ck}': movement_score "
                  f"'{ds}' is not numeric / disagrees with recomputed '{es}'")
        for field in ("user_evidence_ids", "creator_evidence_ids"):
            if set(s.get(field) or []) != set(exp.get(field) or []):
                r.err(f"movement-signals.json signal '{ck}': {field} "
                      f"{sorted(set(s.get(field) or []))} != recomputed "
                      f"{sorted(set(exp.get(field) or []))} (evidence-id set tampered)")
    # every recomputed signal must be present on disk (none dropped to hide it)
    for ck in rec_by_key:
        if ck not in disk_by_key:
            r.err(f"recomputed movement signal '{ck}' is absent from "
                  f"movement-signals.json (signal dropped from the authoritative file)")

    # SHOULD-FIX 3: movement-signals.md is a HUMAN-READABLE DERIVATIVE of the
    # .json. Only the .json is semantically recomputed above, so a tampered .md
    # (a signal removed, an md-only signal added, or a score edited) would
    # otherwise ship undetected and disagree with the authoritative file. Parse
    # the .md table and require its (concept_key, classification, movement_score)
    # set to match the .json exactly. run.py generates the .md FROM the .json, so
    # in a clean run these are identical by construction; any divergence is
    # post-hoc tampering and FAILS.
    _crosscheck_signals_md(run_dir, disk_by_key, r)


# table row in movement-signals.md. Two formats ship over time:
#   simple: | rank | concept_key | classification | move(=score) | reach | ... |
#   rich:   | rank | concept_key | voice class | search class | gated class |
#                   move | score | reach | ... |
# Rather than hard-code a column position (which silently drops every row when a
# column is added and falsely reports the .md as diverging), we read the HEADER
# row and locate the concept_key, voice-classification, and movement_score columns
# by name. This keeps the cross-check robust to added columns.
_SIG_MD_HEADER_RE = re.compile(r"^\|\s*rank\s*\|", re.IGNORECASE)


def _split_md_row(line: str) -> list:
    """Split a markdown table row into trimmed cell strings (drop the leading/
    trailing empty cells around the outer pipes)."""
    cells = line.strip().split("|")
    # leading and trailing pipes produce empty first/last entries.
    return [c.strip() for c in cells[1:-1]] if len(cells) >= 2 else []


def _crosscheck_signals_md(run_dir: str, disk_by_key: dict, r: "Report") -> None:
    md_path = os.path.join(run_dir, "movement-signals.md")
    if not os.path.isfile(md_path):
        return  # .md is optional; absence is handled by the required-files check
    lines = _read(md_path).splitlines()
    # locate the header row and resolve column indices by name.
    ck_i = cls_i = score_i = None
    for line in lines:
        if _SIG_MD_HEADER_RE.match(line.strip()):
            cols = [c.lower() for c in _split_md_row(line)]
            for i, c in enumerate(cols):
                if c in ("concept_key", "concept key") and ck_i is None:
                    ck_i = i
                # the VOICE classification column: 'classification' (simple) or
                # 'voice class' (rich). Never the search/gated class.
                if c in ("classification", "voice class") and cls_i is None:
                    cls_i = i
                if c in ("score", "movement_score", "movement score") and score_i is None:
                    score_i = i
            # simple format labels the score column 'move' (it holds the score).
            if score_i is None and "move" in cols:
                score_i = cols.index("move")
            break

    md_rows = {}
    if ck_i is None or cls_i is None or score_i is None:
        return  # header unreadable; nothing to cross-check (do not false-fail)
    for line in lines:
        s = line.strip()
        if not s.startswith("|") or _SIG_MD_HEADER_RE.match(s) or set(s) <= set("|-: "):
            continue
        cells = _split_md_row(s)
        if len(cells) <= max(ck_i, cls_i, score_i):
            continue
        if not re.match(r"^\d+$", cells[0]):
            continue  # not a numbered signal row
        ck = cells[ck_i]
        cls = cells[cls_i]
        try:
            score = float(cells[score_i])
        except ValueError:
            continue
        md_rows[ck] = (cls, score)

    json_keys = set(disk_by_key)
    md_keys = set(md_rows)
    for ck in md_keys - json_keys:
        r.err(f"movement-signals.md lists signal '{ck}' that is absent from "
              f"movement-signals.json (md-only signal; .md diverges from the "
              f"authoritative .json)")
    for ck in json_keys - md_keys:
        r.err(f"movement-signals.json signal '{ck}' is missing from "
              f"movement-signals.md (signal dropped from the .md; .md diverges "
              f"from the authoritative .json)")
    for ck in md_keys & json_keys:
        md_cls, md_score = md_rows[ck]
        j = disk_by_key[ck]
        if md_cls != j.get("classification"):
            r.err(f"movement-signals.md signal '{ck}': classification '{md_cls}' "
                  f"!= movement-signals.json '{j.get('classification')}' (.md tampered)")
        js = j.get("movement_score")
        if isinstance(js, (int, float)) and abs(md_score - js) > MOVEMENT_SCORE_TOLERANCE:
            r.err(f"movement-signals.md signal '{ck}': movement_score {md_score} "
                  f"!= movement-signals.json {js} (.md tampered)")


# BLOCKER 2: search classes / moves that constitute an EARLY or FORWARD framing.
# A signal presenting any of these is making a search-trajectory claim and MUST
# trace to a persisted receipt. 'unknown'/'watch' make no such claim and may stand
# without a receipt (the fail-closed default).
_VERIFIED_SEARCH_CLASSES = {"pre_wave", "rising", "mature", "declining"}
_FORWARD_MOVES = {"frontrun", "ride_now", "win_the_fight", "cut"}


def _signal_makes_search_claim(s: dict) -> bool:
    """True iff the signal presents a verified search class, a forward move, an
    early-claim flag, or a leading_edge gated class -- i.e. it asserts something
    about the term's SEARCH trajectory that must be receipt-backed."""
    sc = (s.get("search_classification") or "unknown").strip().lower()
    move = (s.get("recommended_move") or "watch").strip().lower()
    gd = s.get("gate_decision") or {}
    gated = (s.get("gated_classification") or "").strip().lower()
    return (sc in _VERIFIED_SEARCH_CLASSES
            or move in _FORWARD_MOVES
            or bool(gd.get("early_claim_allowed"))
            or gated == "leading_edge")


def _validate_search_gate(run_dir: str, r: "Report") -> None:
    """BLOCKER 2: every signal's search_classification / search_trajectory.metrics /
    gate_decision / gated_classification / recommended_move must trace to the
    persisted search receipt (search-receipts.json) and be re-derivable from it.

    The receipt holds the RAW per-term trajectory the gate fetched (classification
    + metrics + source). For each on-disk signal we:
      1. FAIL CLOSED if it makes a search/forward claim but carries no resolvable
         term receipt (a forged framing with no raw anchor).
      2. require its search_classification to equal the receipt term's
         classification, and its search_trajectory.metrics to equal the receipt
         term's metrics (no laundered demand index / rise_ratio).
      3. re-derive gate_decision (search_gate.gate_decision) and recommended_move
         (stage_map.recommended_move) from the receipt + the signal's own voice
         classification, and require the on-disk gated_classification /
         early_claim_allowed / recommended_move to match. This catches a forged
         gated_classification='leading_edge' + recommended_move='frontrun' +
         early_claim_allowed=True on a mature/declining term.
    No API calls are made: everything is re-derived from the persisted receipt."""
    sig_path = os.path.join(run_dir, "movement-signals.json")
    try:
        on_disk = _load_json(sig_path)
    except Exception:
        return  # already errored in _validate_movement_signals
    disk_signals = on_disk.get("signals") if isinstance(on_disk, dict) else None
    if not isinstance(disk_signals, list):
        return

    receipt_path = os.path.join(run_dir, "search-receipts.json")
    if not os.path.isfile(receipt_path):
        # required-files already flags absence; fail closed on every search claim.
        for s in disk_signals:
            if isinstance(s, dict) and _signal_makes_search_claim(s):
                r.err(f"movement-signals.json signal '{s.get('concept_key','?')}' "
                      f"presents a search/forward framing "
                      f"(search_classification={s.get('search_classification')}, "
                      f"recommended_move={s.get('recommended_move')}) but "
                      f"search-receipts.json is missing (no raw search anchor; "
                      f"fail-closed)")
        return
    try:
        receipts = _load_json(receipt_path)
    except Exception as exc:
        r.err(f"search-receipts.json is not valid JSON: {exc}")
        return
    term_receipts = (receipts.get("terms") if isinstance(receipts, dict) else None) or {}

    # import the gate + stage-map so we re-derive with the EXACT pipeline logic.
    try:
        repo_root = os.path.dirname(HERE)
        if repo_root not in sys.path:
            sys.path.insert(0, repo_root)
        from frontrun_core import search_gate as _sg  # type: ignore
        from frontrun_core import stage_map as _sm  # type: ignore
    except Exception as exc:
        r.err(f"cannot import search_gate/stage_map to verify search gate: {exc}")
        return

    for s in disk_signals:
        if not isinstance(s, dict):
            continue
        ck = s.get("concept_key", "?")
        term = s.get("search_term", "")
        makes_claim = _signal_makes_search_claim(s)
        rcpt = term_receipts.get(term)

        if rcpt is None:
            if makes_claim:
                r.err(f"movement-signals.json signal '{ck}' presents a search/"
                      f"forward framing (search_classification="
                      f"{s.get('search_classification')}, recommended_move="
                      f"{s.get('recommended_move')}) but its term '{term}' has no "
                      f"entry in search-receipts.json (forged/unreceipted search "
                      f"claim; fail-closed)")
            continue  # unknown/watch signal with no receipt is allowed

        # 2. classification + metrics must match the raw receipt exactly.
        r_cls = (rcpt.get("classification") or "unknown")
        s_cls = (s.get("search_classification") or "unknown")
        if s_cls != r_cls:
            r.err(f"movement-signals.json signal '{ck}': search_classification "
                  f"'{s_cls}' != search-receipts.json term '{term}' classification "
                  f"'{r_cls}' (forged search classification)")
        traj = s.get("search_trajectory") or {}
        s_metrics = traj.get("metrics") or {}
        r_metrics = rcpt.get("metrics") or {}
        if s_metrics != r_metrics:
            r.err(f"movement-signals.json signal '{ck}': search_trajectory.metrics "
                  f"do not match search-receipts.json term '{term}' (laundered "
                  f"demand index / rise_ratio / pct-of-peak)")

        # 3. re-derive the gate decision + move from the RECEIPT and compare.
        receipt_traj = {
            "term": term,
            "classification": r_cls,
            "metrics": r_metrics,
            "source": rcpt.get("source", "none"),
        }
        voice_cls = s.get("classification", "")
        try:
            exp_decision = _sg.gate_decision(
                voice_cls, receipt_traj,
                n_creators=s.get("n_creators", 0),
                n_user_cards=s.get("n_user_cards", 0))
            exp_move = _sm.recommended_move(
                r_cls, early_claim_allowed=exp_decision.get("early_claim_allowed", False))
        except Exception as exc:
            r.err(f"movement-signals.json signal '{ck}': failed to re-derive the "
                  f"search gate from the receipt: {exc}")
            continue

        gd = s.get("gate_decision") or {}
        if bool(gd.get("early_claim_allowed")) != bool(exp_decision.get("early_claim_allowed")):
            r.err(f"movement-signals.json signal '{ck}': gate_decision."
                  f"early_claim_allowed={gd.get('early_claim_allowed')} != "
                  f"re-derived {exp_decision.get('early_claim_allowed')} from the "
                  f"receipt (forged early-claim gate)")
        if bool(gd.get("do_not_use_yet")) != bool(exp_decision.get("do_not_use_yet")):
            r.err(f"movement-signals.json signal '{ck}': gate_decision."
                  f"do_not_use_yet={gd.get('do_not_use_yet')} != re-derived "
                  f"{exp_decision.get('do_not_use_yet')} from the receipt")
        s_gated = (s.get("gated_classification") or "").strip()
        exp_gated = (exp_decision.get("gated_classification") or "").strip()
        if s_gated and exp_gated and s_gated != exp_gated:
            r.err(f"movement-signals.json signal '{ck}': gated_classification "
                  f"'{s_gated}' != re-derived '{exp_gated}' from the receipt "
                  f"(forged gated classification)")
        s_move = (s.get("recommended_move") or "watch").strip()
        # recommended_move is written by build_stage_map; an absent value defaults
        # to 'watch' downstream. Only check when the signal actually carries one.
        if s.get("recommended_move") is not None and s_move != exp_move:
            r.err(f"movement-signals.json signal '{ck}': recommended_move "
                  f"'{s_move}' != re-derived '{exp_move}' from the receipt "
                  f"(forged operator move)")


# BLOCKER 1: the deterministic stage-map sections (rendered by
# stage_map.render_stage_sections) print demand index / rise_ratio / pct-of-peak /
# stage / move / saturation counts as first-class claims. Previously the brief
# anchoring check only covered "where the category is moving" / "where it's
# exposed"; the stage sections were unvalidated, so a fabricated row appended to
# "## ride now" (e.g. "demand index 999/100, rise_ratio 999, saturation 42
# distinct advertisers") shipped clean. We now parse every stage section and
# cross-check each rendered number against the persisted artifacts
# (movement-signals.json metrics, recomputed advertiser index), and require every
# angle name to be a real signal concept_key.
_STAGE_HEADERS = [
    "the stage map", "ride now", "the battleground", "fading",
    "saturated angles to avoid", "frontrun",
]
_STAGE_HEADER_RE = re.compile(
    r"^#{1,6}\s*(the stage map|ride now|the battleground|fading|"
    r"saturated angles to avoid|frontrun)\s*$",
    re.IGNORECASE | re.MULTILINE)
# numbers inside the rendered metric phrase
_DEMAND_IDX_RE = re.compile(r"demand index\s+([0-9]+(?:\.[0-9]+)?)\s*/\s*100")
_PCT_PEAK_RE = re.compile(r"([0-9]+(?:\.[0-9]+)?)\s*%\s+of its own peak")
_RISE_RATIO_RE = re.compile(r"rise_ratio\s+([0-9]+(?:\.[0-9]+)?)")
_DISTINCT_ADV_RE = re.compile(r"([0-9]+)\s+distinct advertiser")
_COLLAPSED_LABEL_RE = re.compile(
    r"angles? (?:on|ride) the same '([^']*)' demand curve[*\s]*\(([^)]*)\)",
    re.IGNORECASE)
_BOLD_CK_RE = re.compile(r"\*\*([^*]+?)\*\*")


def _num_eq(a, b, tol: float = 0.05) -> bool:
    try:
        return abs(float(a) - float(b)) <= tol
    except (TypeError, ValueError):
        return False


def _stage_section_spans(md: str) -> list:
    """[(label, body_start, body_end)] for each rendered stage section."""
    out = []
    hits = list(_STAGE_HEADER_RE.finditer(md))
    for i, h in enumerate(hits):
        label = h.group(1).strip().lower()
        body_start = h.end()
        nxt = _ANY_HEADER_RE.search(md, body_start)
        body_end = nxt.start() if nxt else len(md)
        out.append((label, body_start, body_end))
    return out


def _row_concept_keys(line: str) -> list:
    """Concept keys named on a stage row/bullet. Handles the collapsed form
    ('N angles on the same '<term>' demand curve (ck1, ck2)') and the singleton
    '**ck**' / '| ck |' forms."""
    m = _COLLAPSED_LABEL_RE.search(line)
    if m:
        return [c.strip() for c in m.group(2).split(",") if c.strip()]
    # bold singleton: - **ck**: ...
    bolds = _BOLD_CK_RE.findall(line)
    if bolds:
        # skip generic bold labels that are not concept keys
        cand = bolds[0].strip()
        if cand and "angles" not in cand.lower():
            return [cand]
    # table singleton: | ck | stage | move | metric | cites |
    if line.lstrip().startswith("|"):
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if cells and cells[0] and "angles" not in cells[0].lower():
            return [cells[0]]
    return []


def _validate_stage_sections(run_dir: str, r: "Report") -> None:
    brief_path = os.path.join(run_dir, "executive-brief.md")
    if not os.path.isfile(brief_path):
        return
    md = _read(brief_path)
    sig_path = os.path.join(run_dir, "movement-signals.json")
    if not os.path.isfile(sig_path):
        return
    try:
        on_disk = _load_json(sig_path)
    except Exception:
        return
    signals = (on_disk.get("signals") if isinstance(on_disk, dict) else None) or []
    sig_by_key = {s.get("concept_key"): s for s in signals if isinstance(s, dict)}

    def _metrics_of(ck: str) -> dict:
        s = sig_by_key.get(ck) or {}
        return ((s.get("search_trajectory") or {}).get("metrics") or {})

    # recompute the saturation advertiser index from cards + raw-pool, so a
    # fabricated 'N distinct advertisers' count cannot pass.
    sat_by_key = {}
    sat_total = None
    try:
        repo_root = os.path.dirname(HERE)
        if repo_root not in sys.path:
            sys.path.insert(0, repo_root)
        from frontrun_core import stage_map as _sm  # type: ignore
        cards = _load_json(os.path.join(run_dir, "02-evidence-cards.json"))
        raw_pool = []
        rp = os.path.join(run_dir, "raw-pool.jsonl")
        if os.path.isfile(rp):
            with open(rp, "r", encoding="utf-8") as fh:
                for ln in fh:
                    ln = ln.strip()
                    if ln:
                        try:
                            raw_pool.append(json.loads(ln))
                        except Exception:
                            pass
        cards_by_id = {c["evidence_id"]: c for c in cards
                       if isinstance(c, dict) and c.get("evidence_id")}
        advertiser_by_id = _sm.build_advertiser_index(cards, raw_pool=raw_pool)
        sat = _sm.compute_saturation(signals, cards_by_id, advertiser_by_id)
        sat_total = sat.get("n_distinct_advertisers_total")
        for a in sat.get("angles", []):
            sat_by_key[a.get("concept_key")] = a.get("n_distinct_advertisers")
    except Exception:
        sat_by_key = {}
        sat_total = None

    for label, b0, b1 in _stage_section_spans(md):
        body = md[b0:b1]
        for raw_ln in body.splitlines():
            ln = raw_ln.strip()
            if not ln or ln.startswith("#"):
                continue
            # descriptive scaffolding (fully-italic) carries no claim.
            stripped = re.sub(r"^[-*]\s*", "", ln)
            if re.match(r"^_.*_$", stripped):
                continue
            # skip markdown table header + separator rows (not data claims).
            if ln.startswith("|"):
                cells0 = [c.strip() for c in ln.strip().strip("|").split("|")]
                if cells0 and set("".join(cells0)) <= set("-: "):
                    continue  # separator row
                if cells0 and cells0[0].lower() in ("angle", "rank"):
                    continue  # header row
            keys = _row_concept_keys(ln)
            # 1) angle names in a stage row must be real signals.
            for ck in keys:
                if ck not in sig_by_key:
                    r.err(f"executive-brief.md: stage section '{label}' names angle "
                          f"'{ck}' which is not a signal in movement-signals.json "
                          f"(invented angle row)")
            # the metrics on a collapsed/singleton row anchor to the FIRST named
            # real signal (the renderer anchors a collapsed group on its first row).
            anchor = next((k for k in keys if k in sig_by_key), None)

            # 2) demand index / pct-of-peak / rise_ratio must match that signal.
            di = _DEMAND_IDX_RE.search(ln)
            pp = _PCT_PEAK_RE.search(ln)
            rr = _RISE_RATIO_RE.search(ln)
            if (di or pp or rr):
                if anchor is None:
                    r.err(f"executive-brief.md: stage section '{label}' prints a "
                          f"search metric on a line with no resolvable signal: "
                          f"{ln[:100]!r}")
                else:
                    m = _metrics_of(anchor)
                    if di and not _num_eq(di.group(1), m.get("current")):
                        r.err(f"executive-brief.md: stage section '{label}' angle "
                              f"'{anchor}': demand index {di.group(1)} != "
                              f"movement-signals.json current {m.get('current')} "
                              f"(fabricated demand index)")
                    if pp and not _num_eq(pp.group(1), m.get("current_pct_of_peak")):
                        r.err(f"executive-brief.md: stage section '{label}' angle "
                              f"'{anchor}': {pp.group(1)}% of peak != "
                              f"movement-signals.json current_pct_of_peak "
                              f"{m.get('current_pct_of_peak')} (fabricated)")
                    if rr and not _num_eq(rr.group(1), m.get("rise_ratio")):
                        r.err(f"executive-brief.md: stage section '{label}' angle "
                              f"'{anchor}': rise_ratio {rr.group(1)} != "
                              f"movement-signals.json rise_ratio "
                              f"{m.get('rise_ratio')} (fabricated)")

            # 3) the stage-map table row carries stage + move columns -> verify.
            if label == "the stage map" and ln.startswith("|") and anchor:
                cells = [c.strip() for c in ln.strip().strip("|").split("|")]
                if len(cells) >= 3 and not set(cells[0]) <= set("-: "):
                    stage_cell, move_cell = cells[1], cells[2]
                    s = sig_by_key.get(anchor) or {}
                    exp_stage = (s.get("search_classification") or "").strip()
                    exp_move = (s.get("recommended_move") or "").strip()
                    if (exp_stage and stage_cell
                            and stage_cell.lower() != exp_stage.lower()):
                        r.err(f"executive-brief.md: stage map angle '{anchor}': "
                              f"stage '{stage_cell}' != movement-signals.json "
                              f"search_classification '{exp_stage}' (forged stage)")
                    if (exp_move and move_cell
                            and move_cell.lower() != exp_move.lower()):
                        r.err(f"executive-brief.md: stage map angle '{anchor}': "
                              f"move '{move_cell}' != movement-signals.json "
                              f"recommended_move '{exp_move}' (forged move)")

            # 4) saturation: 'N distinct advertiser(s)' must match the recomputed
            #    advertiser index for that angle (or the pool total on the degraded
            #    note line). A fabricated '42 distinct advertisers' fails.
            adv = _DISTINCT_ADV_RE.search(ln)
            if adv:
                claimed = int(adv.group(1))
                if anchor is not None and anchor in sat_by_key:
                    if claimed != sat_by_key[anchor]:
                        r.err(f"executive-brief.md: stage section '{label}' angle "
                              f"'{anchor}': {claimed} distinct advertisers != "
                              f"recomputed {sat_by_key[anchor]} (fabricated "
                              f"saturation count)")
                elif anchor is not None and anchor not in sat_by_key:
                    r.err(f"executive-brief.md: stage section '{label}' angle "
                          f"'{anchor}': claims {claimed} distinct advertisers but "
                          f"that angle has no ad evidence in the recomputed index "
                          f"(fabricated saturation count)")
                elif anchor is None and sat_total is not None and claimed != sat_total:
                    r.err(f"executive-brief.md: stage section '{label}': "
                          f"{claimed} distinct advertisers != recomputed pool "
                          f"total {sat_total} (fabricated saturation count)")

            # 5) frontrun creator/user counts must match the signal.
            if label == "frontrun" and anchor:
                fr = re.search(r"(\d+)\s+creator src\s*->\s*(\d+)\s+user card", ln)
                if fr:
                    s = sig_by_key.get(anchor) or {}
                    if int(fr.group(1)) != int(s.get("n_creators", -1)):
                        r.err(f"executive-brief.md: frontrun angle '{anchor}': "
                              f"{fr.group(1)} creator src != movement-signals.json "
                              f"n_creators {s.get('n_creators')} (fabricated)")
                    if int(fr.group(2)) != int(s.get("n_user_cards", -1)):
                        r.err(f"executive-brief.md: frontrun angle '{anchor}': "
                              f"{fr.group(2)} user card != movement-signals.json "
                              f"n_user_cards {s.get('n_user_cards')} (fabricated)")


# --------------------------------------------------------------------------- #
# HTML BRIEF (new claim surface): the designed executive-brief.html renders demand
# index / pct-of-peak / rise_ratio / stage / move / at-a-glance counts as
# first-class claims, and shows mined verbatims. It is built from the SAME gated
# brief model as the markdown, so it must be held to the SAME fail-closed standard:
# every number it shows must match movement-signals.json, every stat count must be
# recomputable from the signals, and every displayed quote must be a real cited
# verbatim (containment-checked). We do NOT validate the browser-only PDF/PNG.
# --------------------------------------------------------------------------- #
_HTML_DEMAND_IDX_RE = re.compile(r"demand index\s+([0-9]+(?:\.[0-9]+)?)\s*/\s*100")
_HTML_PCT_PEAK_RE = re.compile(r"([0-9]+(?:\.[0-9]+)?)\s*%\s+of own peak")
_HTML_RISE_RE = re.compile(r"rise ratio\s+([0-9]+(?:\.[0-9]+)?)")
_HTML_TAG_RE = re.compile(r"<[^>]+>")


def _html_text(fragment: str) -> str:
    """Strip tags + unescape entities from an HTML fragment to plain text."""
    return html.unescape(_HTML_TAG_RE.sub(" ", fragment))


def _validate_html_brief(run_dir: str, cards: list, r: "Report") -> None:
    html_path = os.path.join(run_dir, "executive-brief.html")
    if not os.path.isfile(html_path):
        return  # the HTML is optional; absence is not a failure
    doc = _read(html_path)
    sig_path = os.path.join(run_dir, "movement-signals.json")
    if not os.path.isfile(sig_path):
        return
    try:
        on_disk = _load_json(sig_path)
    except Exception:
        return
    signals = (on_disk.get("signals") if isinstance(on_disk, dict) else None) or []
    sig_by_key = {s.get("concept_key"): s for s in signals if isinstance(s, dict)}

    def _metrics_of(ck: str) -> dict:
        s = sig_by_key.get(ck) or {}
        return ((s.get("search_trajectory") or {}).get("metrics") or {})

    # ---- 1. STAGE-MAP ROWS: every rendered demand/rise/pct/stage/move must match
    #         the named signal. Each row is a <div class="smrow"> ... </div>; the
    #         angle, the pill (stage), the move bold, and the metric line all sit
    #         inside it. Parse row by row so a forged number is pinned to its angle.
    # Split the stage-map block into rows on the smrow boundary markers (each row
    # has several nested divs, so a non-greedy match to '</div></div>' would clip it
    # before the metric line). A row runs from one smrow marker to the next (or to
    # the end of the stage-map container).
    smblock = ""
    mm = re.search(r'<div class="stage-map">(.*?)(?:<div class="dropped">|</div>\s*</div>\s*(?:<div class="figure"|<div class="pullquote"|<div class="sec"))',
                   doc, re.DOTALL)
    smblock = mm.group(1) if mm else doc
    row_starts = [m.start() for m in re.finditer(r'<div class="smrow">', smblock)]
    rows_html = []
    for i, st in enumerate(row_starts):
        end = row_starts[i + 1] if i + 1 < len(row_starts) else len(smblock)
        rows_html.append(smblock[st:end])
    for row in rows_html:
        # angle = the sm-angle text up to any <span class="sub"> sub-label.
        am = re.search(r'<div class="sm-angle">(.*?)(?:<span class="sub">|</div>)',
                       row, re.DOTALL)
        if not am:
            continue
        angle = _html_text(am.group(1)).strip()
        if angle not in sig_by_key:
            r.err(f"executive-brief.html: stage-map row names angle '{angle}' which "
                  f"is not a signal in movement-signals.json (invented angle row)")
            continue
        met = _metrics_of(angle)
        s = sig_by_key.get(angle) or {}
        di = _HTML_DEMAND_IDX_RE.search(row)
        if di and not _num_eq(di.group(1), met.get("current")):
            r.err(f"executive-brief.html: stage-map angle '{angle}': demand index "
                  f"{di.group(1)} != movement-signals.json current "
                  f"{met.get('current')} (fabricated demand index)")
        pp = _HTML_PCT_PEAK_RE.search(row)
        if pp and not _num_eq(pp.group(1), met.get("current_pct_of_peak")):
            r.err(f"executive-brief.html: stage-map angle '{angle}': {pp.group(1)}% "
                  f"of peak != movement-signals.json current_pct_of_peak "
                  f"{met.get('current_pct_of_peak')} (fabricated)")
        rr = _HTML_RISE_RE.search(row)
        if rr and not _num_eq(rr.group(1), met.get("rise_ratio")):
            r.err(f"executive-brief.html: stage-map angle '{angle}': rise ratio "
                  f"{rr.group(1)} != movement-signals.json rise_ratio "
                  f"{met.get('rise_ratio')} (fabricated)")
        # stage pill text must equal the signal's search_classification.
        pill = re.search(r'<span class="pill[^"]*">(.*?)</span>', row, re.DOTALL)
        if pill:
            stage = _html_text(pill.group(1)).strip().lower()
            exp_stage = (s.get("search_classification") or "").strip().lower()
            if exp_stage and stage and stage != exp_stage:
                r.err(f"executive-brief.html: stage-map angle '{angle}': stage "
                      f"'{stage}' != movement-signals.json search_classification "
                      f"'{exp_stage}' (forged stage)")
        # move text must equal the signal's recommended_move (rendered space-joined).
        mv = re.search(r'class="move">\s*move\s*·\s*<b>(.*?)</b>', row, re.DOTALL)
        if mv:
            move = _html_text(mv.group(1)).strip().lower().replace(" ", "_")
            exp_move = (s.get("recommended_move") or "").strip().lower()
            if exp_move and move and move != exp_move:
                r.err(f"executive-brief.html: stage-map angle '{angle}': move "
                      f"'{move}' != movement-signals.json recommended_move "
                      f"'{exp_move}' (forged move)")

    # ---- 2. AT-A-GLANCE STAT STRIP: every count must be recomputable from the
    #         signals. A forged 'rising' / 'mature' / 'declining' count or demand
    #         leader fails.
    cls_counts = {"rising": 0, "mature": 0, "declining": 0, "pre-wave": 0}
    leader = None
    for s in signals:
        if not isinstance(s, dict):
            continue
        sc = (s.get("search_classification") or "unknown").strip().lower()
        key = "pre-wave" if sc == "pre_wave" else sc
        if key in cls_counts:
            cls_counts[key] += 1
        cur = ((s.get("search_trajectory") or {}).get("metrics") or {}).get("current")
        if isinstance(cur, (int, float)):
            leader = cur if leader is None else max(leader, cur)
    n_angles = sum(1 for s in signals if isinstance(s, dict))
    for m in re.finditer(r'<span class="stat"><b>(.*?)</b>\s*(.*?)</span>', doc, re.DOTALL):
        val = _html_text(m.group(1)).strip()
        label = _html_text(m.group(2)).strip().lower()
        if label == "angles" and val.isdigit() and int(val) != n_angles:
            r.err(f"executive-brief.html: stat strip claims {val} angles but "
                  f"movement-signals.json has {n_angles} (fabricated count)")
        elif label in cls_counts and val.isdigit() and int(val) != cls_counts[label]:
            r.err(f"executive-brief.html: stat strip claims {val} {label} but "
                  f"recomputed {cls_counts[label]} from movement-signals.json "
                  f"(fabricated count)")
        elif label == "demand leader" and leader is not None and not _num_eq(val, leader):
            r.err(f"executive-brief.html: stat strip demand leader {val} != "
                  f"recomputed {leader} from movement-signals.json (fabricated)")

    # ---- 3. EVERY DISPLAYED QUOTE must be a real cited verbatim. The HTML shows
    #         the pull quote and the run-this-week mined line as “...” next to an
    #         (ev_###) chip. A quote shown next to an id MUST be contained in that
    #         card's verbatim (the same containment normalizer the brief uses);
    #         otherwise the HTML is asserting market language no card supports.
    verbatim_by_id = {c.get("evidence_id"): c.get("verbatim", "")
                      for c in cards if isinstance(c, dict) and c.get("evidence_id")}
    # pull-quote block: <blockquote>...</blockquote> ... cite ... ev_###
    for m in re.finditer(
            r'<blockquote>(.*?)</blockquote>.*?(ev_\d{3,})', doc, re.DOTALL):
        quote = _html_text(m.group(1)).strip().strip('"“”')
        ev = m.group(2)
        vb = verbatim_by_id.get(ev)
        if vb is None:
            r.err(f"executive-brief.html: pull quote cites {ev} which is not a card")
        elif _normalize_quote_text(quote) not in _normalize_quote_text(vb):
            r.err(f"executive-brief.html: pull quote shown for {ev} is not contained "
                  f"in that card's verbatim (fabricated/paraphrased quote)")
    # run-this-week mined line: <span class="mined">Mined: “...”</span> ... (ev_###)
    for m in re.finditer(
            r'<span class="mined">Mined:\s*(.*?)</span>.*?(ev_\d{3,})', doc, re.DOTALL):
        quote = _html_text(m.group(1)).strip().strip('"“”')
        ev = m.group(2)
        vb = verbatim_by_id.get(ev)
        if vb is None:
            r.err(f"executive-brief.html: run-this-week mined quote cites {ev} which "
                  f"is not a card")
        elif _normalize_quote_text(quote) not in _normalize_quote_text(vb):
            r.err(f"executive-brief.html: run-this-week mined quote shown for {ev} is "
                  f"not contained in that card's verbatim (fabricated/paraphrased)")

    # ---- 4. every ev id cited anywhere in the HTML must resolve to a card. ----- #
    evidence_ids = set(verbatim_by_id)
    for ev in set(EV_RE.findall(doc)):
        if ev not in evidence_ids:
            r.err(f"executive-brief.html: cited {ev} does not resolve to a card in "
                  f"02-evidence-cards.json (unsourced claim)")


def validate_run(run_dir: str) -> Report:
    r = Report()

    surfaces = detect_surfaces(run_dir)
    mode = detect_mode(run_dir)
    r.info["mode"] = mode
    r.info["surfaces"] = sorted(surfaces)
    # BLOCKER 2: a hybrid dir must satisfy EVERY surface's required artifacts and
    # EVERY surface's checks, so tampering on either surface fails the run.
    required = []
    if "fast" in surfaces:
        required += FAST_REQUIRED_FILES
    if "packet" in surfaces:
        required += PACKET_REQUIRED_FILES
    required = list(dict.fromkeys(required))

    # 1. files present (per detected surfaces' artifact sets)
    present = {}
    for name in required:
        p = os.path.join(run_dir, name)
        ok = os.path.isfile(p)
        present[name] = ok
        if not ok:
            r.err(f"missing required file ({mode} run): {name}")
    if not os.path.isdir(os.path.join(run_dir, "raw")):
        r.err("missing required directory: raw/")

    # 2. load cards + manifest
    cards = []
    cards_path = os.path.join(run_dir, "02-evidence-cards.json")
    if present.get("02-evidence-cards.json"):
        try:
            cards = _load_json(cards_path)
            if not isinstance(cards, list):
                r.err("02-evidence-cards.json must be a JSON array")
                cards = []
        except Exception as exc:
            r.err(f"02-evidence-cards.json is not valid JSON: {exc}")

    manifest = {}
    man_path = os.path.join(run_dir, "run-manifest.json")
    if present.get("run-manifest.json"):
        try:
            manifest = _load_json(man_path)
        except Exception as exc:
            r.err(f"run-manifest.json is not valid JSON: {exc}")

    # 3. schema conformance (if jsonschema available)
    js = _try_jsonschema()
    if js is not None:
        card_schema = _load_json(os.path.join(SCHEMA_DIR, "voice-evidence-card.schema.json"))
        man_schema = _load_json(os.path.join(SCHEMA_DIR, "run-manifest.schema.json"))
        for i, card in enumerate(cards):
            try:
                js.validate(card, card_schema)
            except js.ValidationError as exc:  # type: ignore[attr-defined]
                cid = card.get("evidence_id", f"index {i}") if isinstance(card, dict) else f"index {i}"
                r.err(f"evidence card {cid} fails schema: {exc.message}")
        if manifest:
            try:
                js.validate(manifest, man_schema)
            except js.ValidationError as exc:  # type: ignore[attr-defined]
                r.err(f"run-manifest.json fails schema: {exc.message}")
    else:
        r.warn("jsonschema not installed; running structural checks only (pip install jsonschema for full schema validation)")
        # lightweight required-field check
        for i, card in enumerate(cards):
            if not isinstance(card, dict):
                r.err(f"evidence card at index {i} is not an object")
                continue
            for field in CARD_REQUIRED:
                if field not in card or card[field] in (None, "", []):
                    r.err(f"evidence card {card.get('evidence_id', i)} missing required field: {field}")

    # field-level enum + non-empty checks (always run, schema or not)
    evidence_ids = set()
    card_confidence = {}
    for i, card in enumerate(cards):
        if not isinstance(card, dict):
            continue
        eid = card.get("evidence_id")
        if eid:
            evidence_ids.add(eid)
            card_confidence[eid] = card.get("confidence")
        if card.get("confidence") not in CONFIDENCE_ENUM:
            r.err(f"evidence card {eid}: bad confidence '{card.get('confidence')}'")
        if card.get("speaker_type") not in SPEAKER_ENUM:
            r.err(f"evidence card {eid}: bad speaker_type '{card.get('speaker_type')}'")
        if not str(card.get("verbatim", "")).strip():
            r.err(f"evidence card {eid}: empty verbatim")

    # 4. referential integrity: card.source_id -> 01-source-index.md -> raw/ file
    defined_sources = set()
    index_source_types = []  # source_type column per row, for the thin-pool check
    index_text = ""
    if present.get("01-source-index.md"):
        index_text = _read(os.path.join(run_dir, "01-source-index.md"))
        defined_sources = set(SRC_RE.findall(index_text))
        index_source_types = [t.strip().lower() for _, t in SRC_ROW_RE.findall(index_text)]
        # the traceability chain must actually reach raw/: every raw/ path the index
        # names must exist on disk. (catches a source-index row pointing at a missing file)
        for rawpath in set(RAW_PATH_RE.findall(index_text)):
            if not os.path.isfile(os.path.join(run_dir, rawpath)):
                r.err(f"01-source-index.md references {rawpath} but no such file exists under the run (traceability chain broken)")
    if not defined_sources and cards:
        r.err("01-source-index.md defines no src_xxx ids")
    # raw/ must hold evidence when cards exist
    raw_dir = os.path.join(run_dir, "raw")
    if cards and os.path.isdir(raw_dir) and not any(os.scandir(raw_dir)):
        r.err("raw/ is empty but evidence cards exist (no source language to trace to)")
    for card in cards:
        if not isinstance(card, dict):
            continue
        sid = card.get("source_id")
        if sid and sid not in defined_sources:
            r.err(f"evidence card {card.get('evidence_id')}: source_id {sid} not found in 01-source-index.md")

    # 4b. VERBATIM CONTAINMENT (BLOCKER 1): EVERY card's `verbatim` must actually
    # be a substring of its source's raw text -- regardless of confidence. Per the
    # card schema, `verbatim` is "the exact market language, untouched, never
    # paraphrased"; that is true for EVERY confidence level. Synthesis belongs in
    # the separate `interpretation` field. The previous version only enforced
    # containment for confidence=='direct_quote', which left a hole: a fabricated
    # verbatim labeled strong_inference (or weak_pattern / do_not_use_yet) sailed
    # through, and run.py's extract sanitization actively DOWNGRADED an
    # unverifiable direct_quote to strong_inference, auto-feeding that hole. The
    # source_id->index->raw_path chain only proves the source EXISTS; it never
    # proved the quote is REAL. We read each source's raw text, normalize both
    # sides, and require containment for all cards. FAIL otherwise.
    if cards and index_text:
        src_raw = _build_source_raw_text(run_dir, index_text)
        for card in cards:
            if not isinstance(card, dict):
                continue
            sid = card.get("source_id")
            verbatim = str(card.get("verbatim", ""))
            if not verbatim.strip():
                continue  # empty-verbatim already errored above
            raw = src_raw.get(sid)
            conf = card.get("confidence")
            if raw is None:
                r.err(
                    f"evidence card {card.get('evidence_id')}: no raw source text "
                    f"found for {sid} (cannot verify the verbatim is real)"
                )
                continue
            if _normalize_quote_text(verbatim) not in raw:
                hint = ("downgrade to strong_inference or drop"
                        if conf == "direct_quote"
                        else "move any synthesis into `interpretation` and set "
                             "`verbatim` to a real substring of the raw source")
                r.err(
                    f"evidence card {card.get('evidence_id')}: verbatim does not "
                    f"appear in the raw source {sid} (confidence={conf}; "
                    f"fabricated/paraphrased verbatim; {hint})"
                )

    # 5. receipt rule + confidence gating, scoped to parsed json opportunity/brief
    #    blocks. Prose mentions of EXCLUDED evidence (e.g. inside what_we_would_NOT_say
    #    or a "what didn't make the slate" note) are deliberately not treated as receipts.
    opp_schema = brief_schema = None
    if js is not None:
        full = _load_json(os.path.join(SCHEMA_DIR, "market-voice-run.schema.json"))
        opp_schema = {"$defs": full["$defs"], "$ref": "#/$defs/opportunity"}
        brief_schema = {"$defs": full["$defs"], "$ref": "#/$defs/brief"}

    def _banned_scan(label: str, text_blob: str) -> None:
        low = text_blob.lower()
        for phrase in BANNED_PHRASES:
            if phrase in low:
                r.warn(f"{label}: banned/vendor phrase '{phrase}' in live copy")

    # angle slate
    if present.get("06-angle-slate.md"):
        opps = [b for b in _json_blocks(_read(os.path.join(run_dir, "06-angle-slate.md")))
                if isinstance(b, dict) and "angle_name" in b]
        if not opps:
            r.warn("06-angle-slate.md has no parseable opportunity json blocks; skipping structural angle checks")
        total_receipts = 0
        for opp in opps:
            name = opp.get("angle_name", "?")
            if js is not None and opp_schema is not None:
                try:
                    js.validate(opp, opp_schema)
                except js.ValidationError as exc:  # type: ignore[attr-defined]
                    r.err(f"06-angle-slate.md opportunity '{name}' fails schema: {exc.message}")
            if opp.get("confidence") not in SLATE_CONFIDENCE:
                r.err(f"06-angle-slate.md opportunity '{name}' has confidence '{opp.get('confidence')}' (slate allows only direct_quote/strong_inference)")
            # score laundering: recompute ranked_score from the dimensions and enforce the gate
            dims = opp.get("scored_dimensions") or {}
            if all(isinstance(dims.get(k), int) for k in
                   ("specificity", "recurrence", "emotional_charge", "commercial_intent", "proof_strength", "differentiation")):
                raw_score = sum(dims[k] for k in
                                ("specificity", "recurrence", "emotional_charge", "commercial_intent", "proof_strength", "differentiation"))
                mult = (dims["specificity"] + dims["commercial_intent"] + dims["differentiation"]) / 15
                computed = round(raw_score * mult, 2)
                stated = opp.get("ranked_score")
                if isinstance(stated, (int, float)) and abs(computed - stated) > SCORE_TOLERANCE:
                    r.err(f"06-angle-slate.md opportunity '{name}': ranked_score {stated} != recomputed {computed} (score laundering)")
                # the hard promotion gate
                if not (dims["specificity"] >= 4 and (dims["commercial_intent"] >= 4 or dims["differentiation"] >= 4)):
                    r.err(f"06-angle-slate.md opportunity '{name}': fails the promotion gate (needs specificity>=4 AND (commercial_intent>=4 OR differentiation>=4)); belongs in the watchlist, not the slate")
            receipts = opp.get("source_receipts") or []
            total_receipts += len(receipts)
            # BLOCKER 1(a) ANCHORING (packet): a slate opportunity is a bundle of
            # factual claims (its thesis + mined_version). It must be ANCHORED:
            # carry >=1 receipt that resolves to a card. Cards' verbatims are
            # raw-containment-checked, so a resolving receipt is a real quote.
            # The thesis remaining UNSUPPORTED beyond that quote is caught by the
            # grounding pass, not deterministically (see run.py / README).
            resolving = [ev for ev in receipts if ev in evidence_ids]
            has_factual_claim = bool(str(opp.get("thesis", "")).strip()
                                     or str(opp.get("mined_version", "")).strip())
            if has_factual_claim and not resolving:
                r.err(f"06-angle-slate.md opportunity '{name}': factual thesis/"
                      f"mined_version carries no receipt that resolves to a card "
                      f"(unanchored claim)")
            for ev in receipts:
                if ev not in evidence_ids:
                    r.err(f"06-angle-slate.md opportunity '{name}': receipt {ev} does not resolve to a card")
                elif card_confidence.get(ev) in {"weak_pattern", "do_not_use_yet"}:
                    r.err(f"06-angle-slate.md opportunity '{name}': receipt {ev} is '{card_confidence.get(ev)}' (the slate may not rest on weak or do_not_use_yet evidence)")
            # banned-phrase scan on LIVE copy only (generic_version and what_we_would_NOT_say are meant to hold mush)
            live = " ".join(str(opp.get(k, "")) for k in ("thesis", "mined_version"))
            live += " " + str((opp.get("operator_action") or {}).get("object", ""))
            _banned_scan(f"06-angle-slate.md opportunity '{name}'", live)
        if opps and total_receipts == 0:
            r.err("06-angle-slate.md: opportunities cite zero receipts (receipt rule)")

    # brief pack
    if present.get("07-brief-pack.md"):
        text = _read(os.path.join(run_dir, "07-brief-pack.md"))
        briefs = [b for b in _json_blocks(text) if isinstance(b, dict) and "brief_type" in b]
        if briefs:
            for br in briefs:
                bt = br.get("brief_type", "?")
                if js is not None and brief_schema is not None:
                    try:
                        js.validate(br, brief_schema)
                    except js.ValidationError as exc:  # type: ignore[attr-defined]
                        r.err(f"07-brief-pack.md brief '{bt}' fails schema: {exc.message}")
                receipts = br.get("source_receipts") or []
                if not receipts:
                    r.err(f"07-brief-pack.md brief '{bt}': zero receipts (receipt rule)")
                for ev in receipts:
                    if ev not in evidence_ids:
                        r.err(f"07-brief-pack.md brief '{bt}': receipt {ev} does not resolve to a card")
                live_obj = {k: v for k, v in br.items() if k != "what_we_would_NOT_say"}
                live_text = json.dumps(live_obj).lower()
                _banned_scan(f"07-brief-pack.md brief '{bt}'", live_text)
                # contradiction: a phrase the brief says it would NOT say, used in its own live copy
                not_say_text = json.dumps(br.get("what_we_would_NOT_say") or []).lower()
                for phrase in BANNED_PHRASES:
                    if phrase in not_say_text and phrase in live_text:
                        r.err(f"07-brief-pack.md brief '{bt}': uses banned phrase '{phrase}' in live copy that it also lists under what_we_would_NOT_say (contradiction)")
        elif not EV_RE.search(text):
            r.err("07-brief-pack.md: cites zero evidence_ids (receipt rule)")

    # 5b. FAST-PATH executive brief citation validation (SHOULD-FIX 5):
    # every ev_ cited in executive-brief.md must resolve to a real card. An
    # unknown citation means the brief is making an unsourced claim, which breaks
    # the "every claim traces to source" promise. FAIL the run.
    if present.get("executive-brief.md"):
        brief_text = _read(os.path.join(run_dir, "executive-brief.md"))
        cited = list(dict.fromkeys(EV_RE.findall(brief_text)))
        unknown = [e for e in cited if e not in evidence_ids]
        if not cited:
            r.err("executive-brief.md: cites zero evidence_ids (receipt rule)")
        for e in unknown:
            r.err(f"executive-brief.md: cited {e} does not resolve to a card in 02-evidence-cards.json")
        # BLOCKER 1(a) ANCHORING: every FACTUAL claim line in the brief's two
        # market-assertion sections ("where the category is moving" / "where it's
        # exposed") must carry >=1 inline citation that resolves to a card. Cards'
        # verbatims are already raw-containment-checked (section 4b), so an
        # anchored citation IS a real, traceable quote. A factual line with no
        # such anchor is an unsupported assertion sitting beside (or without) a
        # receipt, which is the exact leak Codex found. This is deterministic and
        # honest: it proves a claim is ANCHORED to a real quote, NOT that the
        # quote semantically entails the claim (that heuristic check is the
        # grounding pass in run.py, surfaced in brief-integrity.json).
        for label, span in _brief_claim_sections(brief_text).items():
            for ln in _factual_claim_lines(brief_text[span[0]:span[1]]):
                line_ids = [e for e in EV_RE.findall(ln) if e in evidence_ids]
                if not line_ids:
                    r.err(f"executive-brief.md: factual claim in '{label}' is "
                          f"unanchored (no citation resolving to a card): "
                          f"{ln.strip()[:120]!r}")

        # FIX 1: the brief's GENERATED copy must contain no exclamation points and
        # no banned vendor-slop phrase. The kit forbids both as ad-hype / AI tells,
        # and the run.py copy-clean post-process guarantees it; this validator
        # check is the independent gate that catches a regression. Scope: the
        # brief's OWN copy only -- a real card verbatim (double-quoted) is
        # raw-traceable market language and is excluded, exactly like the
        # what_we_would_NOT_say context is excluded elsewhere.
        verbatim_by_id = {c.get("evidence_id"): c.get("verbatim", "")
                          for c in cards if isinstance(c, dict) and c.get("evidence_id")}
        brief_own_copy = _strip_quoted_spans(brief_text, verbatim_by_id)
        if "!" in brief_own_copy:
            # surface a short example so the failure is actionable.
            bad_line = next((l.strip() for l in brief_own_copy.splitlines()
                             if "!" in l), "")
            r.err(f"executive-brief.md: exclamation point in generated copy "
                  f"(banned as ad-hype): {bad_line[:120]!r}")
        low_own = brief_own_copy.lower()
        for phrase in BANNED_PHRASES:
            if re.search(r"(?<![a-z])" + re.escape(phrase) + r"(?![a-z])", low_own):
                r.err(f"executive-brief.md: banned/vendor phrase '{phrase}' in "
                      f"generated copy (AI tell; use the plain market word)")

    # 5c. FAST-PATH movement-signals.json integrity (BLOCKER 2):
    # The brief consumes movement-signals.json as authoritative (run.py
    # stage_brief). Previously this file was neither required nor cross-checked, so
    # a tampered .json (inflated movement_score, flipped classification, ad/search
    # ids laundered into user_evidence_ids) shipped undetected. Here we RECOMPUTE
    # the diffusion gap deterministically from the gated frames + evidence cards and
    # compare each on-disk signal's score (within tolerance), classification, and
    # evidence-id sets against the recomputation. We also assert every signal's
    # user_evidence_ids are user-layer cards and creator_evidence_ids creator-layer.
    if "fast" in surfaces and present.get("movement-signals.json"):
        _validate_movement_signals(run_dir, cards, r)

    # 5d. FAST-PATH search-gate integrity (BLOCKER 2):
    # The renderer + runtime trust each signal's search_classification,
    # search_trajectory.metrics, gate_decision, gated_classification, and
    # recommended_move (run.py stage_brief search-gate trust; stage_map renders
    # demand index / rise_ratio / stage / move as first-class claims). Previously
    # NONE of these were cross-checked: forging search_classification='pre_wave' +
    # gated_classification='leading_edge' + recommended_move='frontrun' +
    # gate_decision.early_claim_allowed=True yielded a fake frontrun call that
    # validated clean. We now require those fields to trace to the persisted
    # SEARCH RECEIPT (search-receipts.json) and re-derive the gate from it. A
    # signal carrying an early/frontrun/ride_now/win_the_fight framing with NO
    # receipt FAILS CLOSED.
    if "fast" in surfaces and present.get("movement-signals.json"):
        _validate_search_gate(run_dir, r)

    # 5e. FAST-PATH stage-section integrity (BLOCKER 1):
    # The deterministic stage sections (## the stage map / ## ride now /
    # ## the battleground / ## fading / ## saturated angles to avoid /
    # ## frontrun) print demand index / rise_ratio / pct-of-peak / stage / move /
    # saturation counts as first-class claims. Cross-check every rendered number
    # against the persisted artifacts (movement-signals.json metrics, recomputed
    # advertiser index) and require every angle name to be a real signal.
    if "fast" in surfaces and present.get("executive-brief.md"):
        _validate_stage_sections(run_dir, r)

    # 5f. FAST-PATH designed-HTML integrity (new claim surface):
    # executive-brief.html renders demand index / pct-of-peak / rise_ratio / stage /
    # move / at-a-glance counts as first-class claims and shows mined verbatims. It
    # is built from the same gated brief model as the markdown, so every number must
    # match movement-signals.json, every stat count must be recomputable, and every
    # displayed quote must be a real cited verbatim (containment-checked). The
    # browser-only PDF/PNG are deliberately NOT validated.
    if "fast" in surfaces and os.path.isfile(os.path.join(run_dir, "executive-brief.html")):
        _validate_html_brief(run_dir, cards, r)

    # 6. manifest truth (errors): the manifest must agree with what is on disk
    recomputed = {
        "source_count": len(defined_sources),
        "evidence_count": len(evidence_ids),
    }
    conf_dist = {k: 0 for k in CONFIDENCE_ENUM}
    for card in cards:
        if not isinstance(card, dict):
            continue
        c = card.get("confidence")
        if isinstance(c, str) and c in conf_dist:
            conf_dist[c] += 1
    r.info["recomputed"] = recomputed
    r.info["confidence_distribution"] = conf_dist
    # The packet manifest carries recomputable counts the validator cross-checks.
    # The fast (run.py) manifest does not carry these fields (its stages map is a
    # per-stage record), so the disk-agreement checks apply to packet runs only.
    if manifest and "packet" in surfaces and "fast" not in surfaces:
        if manifest.get("source_count") != recomputed["source_count"]:
            r.err(f"manifest source_count={manifest.get('source_count')} but disk has {recomputed['source_count']}")
        if manifest.get("evidence_count") != recomputed["evidence_count"]:
            r.err(f"manifest evidence_count={manifest.get('evidence_count')} but disk has {recomputed['evidence_count']}")
        md = manifest.get("confidence_distribution")
        if isinstance(md, dict) and {k: md.get(k, 0) for k in CONFIDENCE_ENUM} != conf_dist:
            r.err(f"manifest confidence_distribution {md} disagrees with disk {conf_dist}")

    # 6b. FAST manifest count cross-check (SHOULD-FIX 4): the fast manifest carries
    # recomputable counts inside its stage records. Cross-check them against disk so
    # a manifest cannot misstate what the run produced:
    #   collect.n_pool  == rows in raw-pool.jsonl
    #   extract.n_cards == cards on disk
    #   gap.n_signals   == signals in movement-signals.json
    if manifest and "fast" in surfaces and isinstance(manifest.get("stages"), dict):
        stages = manifest.get("stages") or {}
        # collect.n_pool vs raw-pool.jsonl
        pool_path = os.path.join(run_dir, "raw-pool.jsonl")
        if os.path.isfile(pool_path):
            n_pool_disk = 0
            try:
                with open(pool_path, "r", encoding="utf-8") as fh:
                    n_pool_disk = sum(1 for line in fh if line.strip())
            except OSError:
                n_pool_disk = None
            n_pool_man = (stages.get("collect") or {}).get("n_pool")
            if n_pool_disk is not None and isinstance(n_pool_man, int) and n_pool_man != n_pool_disk:
                r.err(f"manifest collect.n_pool={n_pool_man} but raw-pool.jsonl has {n_pool_disk} rows")
        # extract.n_cards vs cards
        n_cards_man = (stages.get("extract") or {}).get("n_cards")
        if isinstance(n_cards_man, int) and n_cards_man != len(cards):
            r.err(f"manifest extract.n_cards={n_cards_man} but 02-evidence-cards.json has {len(cards)}")
        # gap.n_signals vs movement-signals.json
        n_sig_man = (stages.get("gap") or {}).get("n_signals")
        sig_path = os.path.join(run_dir, "movement-signals.json")
        if isinstance(n_sig_man, int) and os.path.isfile(sig_path):
            try:
                sj = _load_json(sig_path)
                n_sig_disk = len(sj.get("signals") or []) if isinstance(sj, dict) else None
            except Exception:
                n_sig_disk = None
            if n_sig_disk is not None and n_sig_man != n_sig_disk:
                r.err(f"manifest gap.n_signals={n_sig_man} but movement-signals.json has {n_sig_disk} signals")

    # 7. thin pool warning (source types come from the source-index, not the cards)
    distinct_types = len({t for t in index_source_types if t})
    if not distinct_types:
        distinct_types = int(manifest.get("distinct_source_types", 0) or 0)
    thin = recomputed["source_count"] < THIN_SOURCE_COUNT or (0 < distinct_types < THIN_SOURCE_TYPES)
    if thin and "packet" in surfaces and not manifest.get("thin_pool"):
        r.warn(f"pool looks thin (sources={recomputed['source_count']} < {THIN_SOURCE_COUNT} or types={distinct_types} < {THIN_SOURCE_TYPES}) but manifest.thin_pool is not true; cap the angle slate and add a corpus_limitation_note")

    return r


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Validate a Frontrun run directory.")
    ap.add_argument("run_dir")
    ap.add_argument("--json", action="store_true", help="emit a JSON report")
    ap.add_argument("--strict", action="store_true", help="treat warnings as failures")
    args = ap.parse_args(argv)

    if not os.path.isdir(args.run_dir):
        print(f"error: not a directory: {args.run_dir}", file=sys.stderr)
        return 1

    r = validate_run(args.run_dir)
    failed = bool(r.errors) or (args.strict and bool(r.warnings))
    status = "fail" if failed else ("pass_with_warnings" if r.warnings else "pass")

    if args.json:
        print(json.dumps({
            "status": status,
            "errors": r.errors,
            "warnings": r.warnings,
            "info": r.info,
        }, indent=2))
    else:
        print(f"run: {args.run_dir}")
        print(f"status: {status.upper()}")
        if r.errors:
            print(f"\n{len(r.errors)} error(s):")
            for e in r.errors:
                print(f"   x {e}")
        if r.warnings:
            print(f"\n{len(r.warnings)} warning(s):")
            for w in r.warnings:
                print(f"  ! {w}")
        if not r.errors and not r.warnings:
            print("clean. every claim traces to source.")

    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
