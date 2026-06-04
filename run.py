#!/usr/bin/env python3
"""run.py -- the top-level Frontrun orchestrator. URL in, clean brief out.

Chains every stage into ONE command:

  1. COLLECT  collectors/collect.py            -> raw-pool.jsonl + 01-source-index.md
  2. EXTRACT  (LLM, in this file)              -> 02-evidence-cards.json + extracted-frames.json
  3. RECALL   frontrun_core/embeddings_recall.py -> recall-report.json
  4. GUARD    frontrun_core/polarity_guard.py    -> guard-report.json
  5. GATE     (deterministic, in this file)    -> extracted-frames.gated.json (+ gate-log.json)
  6. GAP      frontrun_core/diffusion_gap.py     -> movement-signals.md/.json
              + search-trajectory gate (frontrun_core/search_gate.py) -> search-receipts.json
                (the raw per-term anchor validation re-derives every early/frontrun call from)
  7. BRIEF    (LLM, in this file)              -> executive-brief.md

Each stage degrades on its own: a failed/skipped stage is noted and the run
continues on whatever survived. A run-manifest.json records every stage.

Usage:
  python3 run.py --url https://bioptimizers.com --out frontrun-runs/2026-06-02-bioptimizers --limit 6
  python3 run.py --query "magnesium glycinate sleep" --out frontrun-runs/2026-06-02-mag

Key discovery is centralized in frontrun_core.keys: real env vars first, then
the repo-local .env (`cp .env.example .env` and paste your keys there; export
prefixes and quotes ok). No SDK; urllib for OpenAI.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
# frontrun_core is a real package at the repo root. Ensure it's importable when
# run.py is invoked from anywhere, so the GATE can reuse the guard's card-level
# polarity scoring directly (not just consume guard-report.json).
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from frontrun_core import keys

COLLECT = os.path.join(HERE, "collectors", "collect.py")
RECALL = os.path.join(HERE, "frontrun_core", "embeddings_recall.py")
GUARD = os.path.join(HERE, "frontrun_core", "polarity_guard.py")
GAP = os.path.join(HERE, "frontrun_core", "diffusion_gap.py")
SCHEMA = os.path.join(HERE, "shared", "schemas", "voice-evidence-card.schema.json")

OPENAI_CHAT_URL = "https://api.openai.com/v1/chat/completions"
CHAT_MODEL = "gpt-4o"


# --------------------------------------------------------------------------- #
# logging / secrets
# --------------------------------------------------------------------------- #
def log(msg: str = "") -> None:
    print(msg, flush=True)


def stage(n: int, name: str) -> None:
    log(f"\n{'='*64}\n[{n}/7] {name}\n{'='*64}")


def load_secrets() -> list[str]:
    """Populate os.environ from the centralized discovery (public .env first)."""
    return keys.load_env()


def openai_key() -> str | None:
    return keys.get_key("OPENAI_API_KEY", "OPENAI_KEY")


# --------------------------------------------------------------------------- #
# subprocess helper
# --------------------------------------------------------------------------- #
def run_script(script: str, args: list[str], timeout: int = 900) -> dict:
    """Run a stage script; capture rc/stdout/stderr. Never raises."""
    if not os.path.isfile(script):
        return {"ok": False, "rc": None, "stdout": "", "stderr": "not found", "note": "script missing"}
    try:
        p = subprocess.run(
            [sys.executable, script, *args],
            capture_output=True, text=True, timeout=timeout, cwd=HERE,
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "rc": None, "stdout": "", "stderr": "", "note": "timed out"}
    tail = (p.stdout or "").strip().splitlines()
    if tail:
        log("  " + tail[-1])
    if p.returncode != 0:
        errtail = (p.stderr or "").strip().splitlines()
        log(f"  ! exit {p.returncode}: {errtail[-1] if errtail else ''}")
    return {
        "ok": p.returncode == 0,
        "rc": p.returncode,
        "stdout": p.stdout or "",
        "stderr": p.stderr or "",
    }


# --------------------------------------------------------------------------- #
# OpenAI chat (urllib, JSON mode)
# --------------------------------------------------------------------------- #
def openai_chat(messages: list[dict], *, json_mode: bool = True,
                max_tokens: int = 4096, temperature: float = 0.2,
                retries: int = 3) -> str:
    key = openai_key()
    if not key:
        raise RuntimeError("no OPENAI_API_KEY discoverable")
    body = {
        "model": CHAT_MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    data = json.dumps(body).encode("utf-8")
    last = None
    for attempt in range(retries):
        req = urllib.request.Request(
            OPENAI_CHAT_URL, data=data,
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=180) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            return payload["choices"][0]["message"]["content"]
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code}: {e.read().decode('utf-8', 'ignore')[:300]}"
            if e.code in (429, 500, 502, 503) and attempt < retries - 1:
                time.sleep(2 * (attempt + 1))
                continue
            raise RuntimeError(last)
        except Exception as e:  # network blips
            last = str(e)
            if attempt < retries - 1:
                time.sleep(2 * (attempt + 1))
                continue
            raise RuntimeError(last)
    raise RuntimeError(last or "openai_chat failed")


# --------------------------------------------------------------------------- #
# Stage 2a: DISTINCT-VARIANT PRE-SCAN (deterministic, category-agnostic)
# --------------------------------------------------------------------------- #
# Why this exists: the bulk LLM extractor reliably mines the loud, recurrent
# claims (glycinate-over-oxide, 3am-wakeup) but DROPS rare-but-strategic
# variants/forms/sub-types that appear only a handful of times in a dense pool
# (e.g. magnesium L-threonate, taurate). Those rare mentions ARE the frontrun
# form-edge signal. This pre-scan surfaces them deterministically BEFORE the
# LLM runs, so coverage no longer depends on pool density or the model's
# sampling. It is GENERIC: it harvests frequency-counted candidate distinct
# entities (forms / features / named approaches) from ANY category, with only a
# small extensible MORPHOLOGY HINT lexicon -- never a hardcoded per-category
# whitelist.

# Extensible hint: morphological signatures of "distinct variant / form / named
# approach" language across categories. These are SUFFIX/SHAPE hints, not a list
# of specific products. A token that matches a hint is allowed to surface as a
# candidate even on a SINGLE mention (rare-but-strategic), because these shapes
# almost always name a real sub-type. Add shapes here to extend to new domains;
# do NOT add specific product names.
_VARIANT_MORPHOLOGY_HINTS = (
    # chemistry / supplement form signatures -- deliberately NARROW so common
    # English words (side, rate, state, provide, oxide-the-word) do not flood in.
    # These multi-letter endings are characteristic of compound/salt forms:
    # glyc-INATE, thre-ONATE, cit-RATE-as-salt, mal-ATE, taur-ATE, or-OTATE,
    # sulf-ATE, ox-IDE, pic-OLINATE, asp-ARTATE, biz-GLYCINATE.
    r".+(?:inate|onate|otate|aurate|itrate|malate|orotate|ulfate|xide|spartate|icolinate)$",
    # "L-" / "D-" / "N-acetyl" prefixed compounds (l-threonate, n-acetyl-cysteine)
    r"^(?:l|d|n-acetyl|acetyl)-[a-z].+",
    # bare strategic form roots that are themselves the variant word
    r"^(?:threonate|taurate|glycinate|bisglycinate|citrate|malate|orotate|"
    r"oxide|sulfate|aspartate|picolinate|chloride|gluconate)$",
    # version / tier / generation named approaches (works for SaaS/tech too)
    r"^v\d+(?:\.\d+)?$",
)
_VARIANT_HINT_RE = [re.compile(p, re.IGNORECASE) for p in _VARIANT_MORPHOLOGY_HINTS]

# Stopwords that look like candidates but carry no variant signal.
_VARIANT_STOP = {
    "the", "this", "that", "with", "from", "your", "have", "they", "them",
    "their", "what", "when", "which", "would", "could", "should", "about",
    "really", "great", "good", "love", "best", "well", "than", "then", "into",
    "just", "like", "more", "most", "very", "much", "some", "also", "after",
    "before", "because", "product", "review", "reviews", "stars", "star",
    "rating", "effectiveness", "ease", "use", "comfort", "noise", "level",
    "durability", "quality", "price", "value", "tier", "list", "top", "comments",
    "title", "deleted", "edit", "update", "honestly", "literally", "actually",
    # common verbs/words that slip past narrow chemical-suffix morphology
    "donate", "rotate", "titrate", "dictate", "vibrate", "hesitate", "irritate",
    "peroxide", "d-pad", "outside", "inside", "alongside", "downside", "upside",
}


def _variant_candidates_text(it: dict) -> str:
    txt = (it.get("text") or "")
    meta = it.get("_meta") or {}
    if meta.get("product_title"):
        txt = txt + " " + str(meta["product_title"])
    return txt


def _harvest_phrase_candidates(text: str) -> set[str]:
    """Pull candidate distinct-variant phrases from one pool item, generically.

    Two harvesters, unioned:
      1. token-shape: single tokens whose morphology matches a variant hint
         (chemical forms, L-/N-acetyl compounds, vN versions).
      2. multiword named entities: 2-3 word Capitalized / mixed-case runs and
         hyphenated compounds, which is how categories name distinct approaches
         ("Magnesium Taurate", "L-Threonate", a SaaS "Smart Inbox", a method
         "Zero Trust"). Frequency across items decides what is real later.
    """
    cands: set[str] = set()
    # 1. token-shape hits (lowercased, hyphen-aware tokenization)
    for tok in re.findall(r"[A-Za-z][A-Za-z0-9'\-]{2,}", text):
        low = tok.lower().strip("-'")
        if len(low) < 4 or low in _VARIANT_STOP:
            continue
        if any(rx.match(low) for rx in _VARIANT_HINT_RE):
            cands.add(low)
    # 2. multiword Capitalized / hyphenated named entities (2-3 words)
    for m in re.finditer(
        r"\b([A-Z][A-Za-z0-9'\-]+(?:\s+(?:[A-Z][A-Za-z0-9'\-]+|of|the|and)){1,2})\b",
        text,
    ):
        phrase = re.sub(r"\s+", " ", m.group(1).strip())
        words = [w for w in re.split(r"\s+", phrase) if w.lower() not in {"of", "the", "and"}]
        if len(words) < 2:
            continue
        low = phrase.lower()
        if any(w.lower() in _VARIANT_STOP for w in words):
            # allow it through only if a word also matches a morphology hint
            if not any(any(rx.match(w.lower()) for rx in _VARIANT_HINT_RE) for w in words):
                continue
        cands.add(low)
    # also catch hyphenated single-string compounds (l-threonate, n-acetyl-taurate)
    for tok in re.findall(r"[A-Za-z]+(?:-[A-Za-z]+){1,3}", text):
        low = tok.lower()
        if any(rx.match(low) for rx in _VARIANT_HINT_RE) or low.startswith(("l-", "d-", "n-acetyl", "acetyl-")):
            cands.add(low)
    return cands


def prescan_variants(items: list, topic_hint: str = "", max_candidates: int = 18) -> list[dict]:
    """Deterministic, category-agnostic distinct-variant surfacing.

    Counts candidate variant/form/sub-type/named-approach phrases across DISTINCT
    pool items and returns the rare-but-recurring ones the bulk extractor skips.
    A candidate qualifies if it appears in >=2 distinct items, OR appears once but
    matches a variant-morphology hint (rare-but-strategic forms like a single
    'taurate' mention). Hint-matched candidates are prioritized because they are
    the leading-edge form-edge signal.

    Returns a ranked list of dicts:
      {"variant": str, "n_items": int, "hint_matched": bool,
       "source_ids": [...up to 4], "example": "verbatim snippet"}
    """
    from collections import defaultdict
    doc_count: dict[str, int] = defaultdict(int)
    srcs: dict[str, list] = defaultdict(list)
    example: dict[str, str] = {}
    hint_matched: dict[str, bool] = {}

    for it in items:
        text = _variant_candidates_text(it)
        if not text.strip():
            continue
        sid = it.get("source_id")
        cands = _harvest_phrase_candidates(text)
        seen_here = set()
        for c in cands:
            if c in seen_here:
                continue
            seen_here.add(c)
            doc_count[c] += 1
            if len(srcs[c]) < 4 and sid:
                srcs[c].append(sid)
            if c not in example:
                low = text.lower()
                idx = low.find(c.split()[0])
                snip = text[max(0, idx - 50): idx + 90].replace("\n", " ").strip() if idx >= 0 else ""
                example[c] = snip
            hint_matched[c] = any(
                any(rx.match(w) for rx in _VARIANT_HINT_RE)
                for w in re.split(r"[\s\-]+", c)
            ) or c.startswith(("l-", "d-", "n-acetyl"))

    out = []
    for c, n in doc_count.items():
        if not (n >= 2 or hint_matched.get(c)):
            continue
        # drop candidates that are just the category root itself (e.g. the topic
        # word appearing everywhere is not a *distinct* variant)
        root = (topic_hint or "").lower().split()[0] if topic_hint else ""
        if root and c == root:
            continue
        out.append({
            "variant": c,
            "n_items": n,
            "hint_matched": bool(hint_matched.get(c)),
            "source_ids": srcs[c],
            "example": example.get(c, ""),
        })

    # rank: hint-matched first (the rare strategic forms), then by recurrence,
    # then shorter/cleaner phrases first.
    out.sort(key=lambda d: (not d["hint_matched"], -d["n_items"], len(d["variant"])))
    return out[:max_candidates]


# --------------------------------------------------------------------------- #
# Stage 2: EXTRACT
# --------------------------------------------------------------------------- #
EXTRACT_SYSTEM = """You are the Frontrun voice-extractor. You read a noisy pool of scraped market language (reviews, forum posts, creator transcripts, ad copy, search terms) and mint two artifacts:

(A) EVIDENCE CARDS -- one card per distinct, quotable piece of market language that reveals a real tension. Each card MUST obey this schema exactly:
  - evidence_id: "ev_001" ascending, zero-padded to 3+ digits.
  - source_id: the EXACT src_xxx id given for that pool item. Never invent one.
  - verbatim: the EXACT words from the pool item, copied unedited (you may trim to the load-bearing sentence(s) but never paraphrase or clean up). Real and unedited.
  - interpretation: (optional) YOUR reading, kept separate from verbatim.
  - voice_layer: one of user|creator|search|ad. user=reviews/forum/comments. creator=influencer/expert video transcripts. search=rising queries. ad=ad-library copy.
  - speaker_type: customer|prospect|creator|competitor|reviewer|support_agent|sales_rep|unknown
  - captured_at: the item's ISO date (YYYY-MM-DD) if given, else "".
  - platform: lowercased platform from the item.
  - theme: pricing|trust|onboarding|status|speed|support|outcome|switching|other
  - tension: one line, the fight this phrase reveals. If there is no tension, DROP the item (do not mint a card).
  - confidence: direct_quote|strong_inference|weak_pattern|do_not_use_yet
  - usable_for: array, >=1 of ads|landing_page|seo|positioning|creator_partnerships|product_messaging|watchlist
  - why_it_matters: one sentence, why an operator should care.
  - do_not_claim: one sentence, what this evidence does NOT prove (anti-overclaim).

MINING DEPTH (do not under-sample):
  - Target 30-45 evidence cards. The pool is large; mine it BROADLY, especially the user layer (reviews/forum/comments). Most usable items in the pool deserve a card. Do NOT stop at 10. Under-mining is a defect.
  - Cover the full spread of themes. Use the REAL theme enum per card (pricing|trust|onboarding|status|speed|support|outcome|switching|other). A form-preference card may be "switching" or "trust"; a "too expensive vs cheap oxide" card is "pricing"; a "which form / how to choose" query is "onboarding" or "trust". Do NOT collapse everything to "outcome".

CONFIDENCE DISCIPLINE (stop flattening):
  - confidence=direct_quote when the verbatim IS a literal, unedited quote pulled straight from the pool item (most user/creator cards ARE direct quotes -- use direct_quote for them).
  - confidence=strong_inference ONLY when you synthesized or paraphrased a claim rather than quoting it verbatim.
  - weak_pattern / do_not_use_yet for thin or single-mention signals you are flagging for the watchlist.
  - A run where every card is strong_inference is WRONG. Reflect reality: most are direct_quote.

FORM HIERARCHY (this is the frontrun signal -- mine it explicitly):
  - Magnesium comes in FORMS that the market is actively re-ranking: oxide (cheap, poorly absorbed, laxative), citrate (better absorbed, can loosen stool), glycinate (gentle, calming, sleep), magnesium L-threonate (crosses the blood-brain barrier, cognition/sleep -- leading edge), taurate / acetyl-taurate (heart, calm -- emerging).
  - EXPLICITLY mint cards for any mention of these forms and how they rank against each other. Rare-but-strategic mentions of threonate and taurate are the leading-edge frontrun signal: they MUST become their own frames where present, even on a single strong mention.

(B) FRAMES -- conceptual frames extracted from the cards, split by voice layer, for the diffusion-gap engine. Shape:
  {
    "<topic-slug>": {
      "creator_frames": [ {"concept_key": "...", "frame": "one line", "evidence_ids": ["ev_..."], "note": "..."} ],
      "user_frames":    [ {"concept_key": "...", "frame": "one line", "evidence_ids": ["ev_..."], "note": "..."} ]
    }
  }
  - concept_key is a short kebab-case label. It is the UNIT of cross-layer matching: a creator frame and a user frame that carry the SAME claim AND SAME POLARITY MUST share the SAME concept_key so the engine can detect diffusion.
  - CONCEPT_KEY DISCIPLINE (this re-enables the polarity guard -- get it right):
      * When the SAME claim (same object + same polarity) shows up in BOTH creator AND user voice, give it the SAME concept_key across both layers. Shared keys are what let the engine see a creator-minted idea diffuse into user voice. Disjoint keys hide diffusion and blind the guard -- do not do that.
      * Canonical shared keys to use when the claim is present (use these EXACT keys so creator and user frames line up):
          - "glycinate-over-oxide"      : glycinate beats cheap oxide (absorption / not-a-laxative / actually works). POSITIVE.
          - "glycinate-gentle-stomach"  : glycinate is gentle on the stomach. POSITIVE.
          - "glycinate-sleep-calm"      : glycinate improves sleep / calms / relaxes. POSITIVE.
          - "threonate-crosses-bbb"     : L-threonate crosses the blood-brain barrier for cognition/sleep. LEADING-EDGE.
          - "taurate-emerging-form"     : taurate / acetyl-taurate as an emerging heart/calm form. LEADING-EDGE.
      * COUNTER-KEYS (keep SEPARATE, never merge into a positive frame):
          - "glycinate-causes-3am-wakeup"   : users report glycinate caused 3am/4am waking, heart-rate spikes, anxiety. NEGATIVE.
          - "glycinate-adverse-reaction"    : users report brain fog, cognitive decline, no effect, other adverse reactions. NEGATIVE.
        These are "where you're exposed" signals. They MUST live under their own user-only counter-key. An adverse-reaction or 3am-wakeup card must NEVER be placed in a positive sleep/calm/gentle/blood-pressure frame.
  - CRITICAL POLARITY RULE: never merge opposite-polarity claims under one concept_key. If creators say "X FIXES the problem" and some users say "X CAUSES the problem", those are TWO concept_keys. Merging them manufactures a fake diffusion signal.
  - evidence_ids must reference cards you actually minted.

DISTINCT-VARIANT COVERAGE (REQUIRED -- this is category-agnostic, not magnesium-specific):
  - A deterministic pre-scan of the pool will hand you a CANDIDATE-VARIANTS list: distinct forms / sub-types / named approaches that recur in the pool but are EASY TO MISS because they appear only a handful of times. (For supplements these are forms like threonate or taurate; for a SaaS they would be distinct features or named approaches; for any category they are the rare-but-recurring sub-types.)
  - For EACH candidate variant that carries a REAL claim in the pool (someone says something substantive about it -- they switched to it, ranked it, it worked/failed, it does X), you MUST mint at least ONE evidence card citing the real src_xxx, AND at least one FRAME with a stable, descriptive concept_key.
  - Use a stable kebab-case concept_key that names the variant + its claim, e.g. "threonate-crosses-bbb", "taurate-emerging-form", "<variant>-<what-is-claimed>". Reuse the canonical shared keys above when they apply.
  - These rare variant mentions are the LEADING-EDGE frontrun signal and outrank generic praise. A single strong, substantive mention is enough to mint its card + frame. Do NOT skip a candidate just because it appears once or twice.
  - If a candidate carries NO real claim (just a passing word, a product title fragment, or an unrelated token), skip it -- do not fabricate a claim to satisfy coverage. Coverage means "mine every variant that DOES carry a claim," never "invent claims."
  - Respect polarity: if the only thing said about a variant is adverse (it failed, caused a problem), its frame is a user-only counter-key, never a positive frame.

NOISE DISCIPLINE (this is the whole point):
  - DROP pure noise, generic praise with no tension ("love it!!"), and off-topic ad bleed (ads for unrelated products that leaked into the pool).
  - DEDUPE identical/near-identical ad copy: keep ONE card per distinct ad message.
  - Do NOT hallucinate verbatims. If you can't quote it from the pool, it is not a card.
  - Do NOT over-merge: distinct claims get distinct cards/keys.

Output ONE JSON object: {"cards": [...], "frames": {"<topic>": {...}}}. The topic slug should describe the category (e.g. "magnesium-sleep")."""


def stage_extract(run_dir: str, topic_hint: str) -> dict:
    pool_path = os.path.join(run_dir, "raw-pool.jsonl")
    if not os.path.isfile(pool_path):
        return {"ok": False, "note": "no raw-pool.jsonl", "n_cards": 0}
    items = []
    for raw in open(pool_path, encoding="utf-8"):
        raw = raw.strip()
        if not raw:
            continue
        try:
            items.append(json.loads(raw))
        except Exception:
            continue
    if not items:
        return {"ok": False, "note": "raw-pool empty", "n_cards": 0}

    # Compact each pool item to what the model needs (cap text length to stay frugal).
    compact = []
    for it in items:
        txt = (it.get("text") or "").strip()
        if not txt:
            continue
        meta = it.get("_meta") or {}
        extra = ""
        if meta.get("product_title"):
            extra = f" [product_context: {meta['product_title']}]"
        compact.append({
            "source_id": it.get("source_id"),
            "platform": it.get("platform"),
            "voice_layer": it.get("voice_layer"),
            "speaker_type": it.get("speaker_type"),
            "captured_at": it.get("captured_at") or "",
            "source_type": it.get("source_type"),
            "text": (txt[:1800] + ("..." if len(txt) > 1800 else "")) + extra,
        })

    if not compact:
        return {"ok": False, "note": "no usable text in pool", "n_cards": 0}

    # ---- distinct-variant pre-scan (deterministic, before the LLM) --------- #
    variants = prescan_variants(items, topic_hint=topic_hint)
    if variants:
        shown = ", ".join(
            f"{v['variant']}(x{v['n_items']}{'*' if v['hint_matched'] else ''})"
            for v in variants
        )
        log(f"  variant pre-scan surfaced {len(variants)} candidate(s): {shown}")
    coverage_block = ""
    if variants:
        coverage_block = (
            "\n\nCANDIDATE-VARIANTS (deterministic pre-scan -- distinct forms / "
            "sub-types / named approaches that recur in this pool and are easy to "
            "miss). For EACH that carries a real claim, mint at least one card + a "
            "frame with a stable concept_key. Each entry lists the variant, how "
            "many distinct pool items mention it, and example src ids to start "
            "from:\n"
            + json.dumps(
                [{"variant": v["variant"], "n_items": v["n_items"],
                  "source_ids": v["source_ids"], "example": v["example"]}
                 for v in variants],
                ensure_ascii=False,
            )
        )

    log(f"  feeding {len(compact)} pool items to {CHAT_MODEL} (json mode)")
    user_msg = (
        f"Category hint: {topic_hint}\n\n"
        "Here is the raw pool (each item carries a real src_xxx id you MUST cite):\n\n"
        + json.dumps(compact, ensure_ascii=False)
        + coverage_block
    )
    try:
        content = openai_chat(
            [{"role": "system", "content": EXTRACT_SYSTEM},
             {"role": "user", "content": user_msg}],
            json_mode=True, max_tokens=12000, temperature=0.2,
        )
    except Exception as e:
        return {"ok": False, "note": f"openai error: {e}", "n_cards": 0}

    try:
        parsed = json.loads(content)
    except Exception as e:
        return {"ok": False, "note": f"model returned non-json: {e}", "n_cards": 0}

    cards = parsed.get("cards") or []
    frames = parsed.get("frames") or {}

    # ---- targeted second pass: guarantee variant coverage ------------------ #
    # Independent of pool density: for any pre-scan variant that the bulk pass did
    # NOT cover (no card verbatim mentions it), force-scan ONLY the pool items
    # that mention it and merge the resulting cards/frames (deduped) into the set.
    if variants:
        cards, frames = _ensure_variant_coverage(
            variants, items, cards, frames, topic_hint, valid_src={it.get("source_id") for it in items}
        )

    valid_src = {it.get("source_id") for it in items}
    # BLOCKER 1: source_id -> raw text (normalized for containment, and original
    # for excerpt recovery). EVERY card's verbatim must be a substring of its raw
    # source; a non-contained verbatim is repaired to a real raw excerpt (synthesis
    # moved to interpretation) or dropped -- never relabeled to slip past the
    # validator.
    src_text = {
        it.get("source_id"): _norm_quote(it.get("text") or "")
        for it in items if it.get("source_id")
    }
    src_text_orig = {
        it.get("source_id"): (it.get("text") or "")
        for it in items if it.get("source_id")
    }
    cards, dropped = _sanitize_cards(cards, valid_src, src_text, src_text_orig)
    frames = _sanitize_frames(frames, {c["evidence_id"] for c in cards})

    json.dump(cards, open(os.path.join(run_dir, "02-evidence-cards.json"), "w", encoding="utf-8"),
              indent=2, ensure_ascii=False)
    json.dump(frames, open(os.path.join(run_dir, "extracted-frames.json"), "w", encoding="utf-8"),
              indent=2, ensure_ascii=False)

    # Schema-validate (best-effort; jsonschema if present, else our own required-field check).
    schema_errors = _validate_cards(cards)
    n_creator = n_user = 0
    for blk in frames.values():
        if isinstance(blk, dict):
            n_creator += len(blk.get("creator_frames") or [])
            n_user += len(blk.get("user_frames") or [])
    # which pre-scan variants ended up covered by a real card verbatim
    covered = _variants_covered(variants, cards) if variants else {}
    n_repaired = getattr(_sanitize_cards, "n_verbatim_repaired", 0)
    n_dropped_uncontained = getattr(_sanitize_cards, "n_dropped_uncontained", 0)
    log(f"  minted {len(cards)} cards ({dropped} dropped in sanitize, "
        f"{n_repaired} non-substring verbatim repaired to a raw excerpt, "
        f"{n_dropped_uncontained} dropped for no raw-contained excerpt), "
        f"{n_creator} creator frames + {n_user} user frames; schema errors: {len(schema_errors)}")
    if variants:
        miss = [v["variant"] for v in variants if not covered.get(v["variant"])]
        log(f"  variant coverage: {sum(1 for v in covered.values() if v)}/{len(variants)} "
            f"candidates carried into cards" + (f"; uncovered (no real claim): {miss}" if miss else ""))
    return {
        "ok": len(cards) > 0,
        "n_cards": len(cards),
        "n_dropped": dropped,
        "n_creator_frames": n_creator,
        "n_user_frames": n_user,
        "schema_errors": schema_errors[:10],
        "topic_keys": [k for k in frames.keys() if not k.startswith("_")],
        "variant_candidates": [v["variant"] for v in variants],
        "variants_covered": [v for v, ok in covered.items() if ok],
    }


# --------------------------------------------------------------------------- #
# Variant-coverage helpers (pre-scan -> guaranteed cards/frames)
# --------------------------------------------------------------------------- #
def _variant_tokens(variant: str) -> list[str]:
    """The matchable tokens for a candidate variant (the variant word itself plus
    its meaningful sub-words), used to test whether a card verbatim covers it."""
    toks = [variant.lower()]
    for w in re.split(r"[\s\-]+", variant.lower()):
        if len(w) >= 4 and w not in _VARIANT_STOP:
            toks.append(w)
    return sorted(set(toks))


def _variants_covered(variants: list, cards: list) -> dict:
    """variant -> bool: did any minted card's verbatim/interpretation mention it?"""
    blob_by_card = [
        ((c.get("verbatim") or "") + " " + (c.get("interpretation") or "") + " "
         + (c.get("tension") or "")).lower()
        for c in cards if isinstance(c, dict)
    ]
    covered = {}
    for v in variants:
        toks = _variant_tokens(v["variant"])
        covered[v["variant"]] = any(
            any(t in blob for t in toks) for blob in blob_by_card
        )
    return covered


def _ensure_variant_coverage(variants, items, cards, frames, topic_hint, valid_src):
    """Force-scan the pool ONLY for uncovered variants and merge cards/frames.

    Guarantees coverage independent of pool density. Runs at most ONE extra LLM
    call, over the small slice of pool items that mention the uncovered variants.
    Deduped against existing cards by (source_id, variant). Degrades to the
    bulk-pass result on any error -- never raises, never drops existing cards."""
    items_by_src = {it.get("source_id"): it for it in items}
    covered = _variants_covered(variants, cards)
    uncovered = [v for v in variants if not covered.get(v["variant"])]
    if not uncovered:
        return cards, frames

    # gather the pool items that actually mention an uncovered variant
    target_srcs, target_for = set(), {}
    for v in uncovered:
        toks = _variant_tokens(v["variant"])
        for it in items:
            txt = _variant_candidates_text(it).lower()
            if any(t in txt for t in toks):
                sid = it.get("source_id")
                target_srcs.add(sid)
                target_for.setdefault(sid, set()).add(v["variant"])

    if not target_srcs:
        return cards, frames
    log(f"  targeted variant pass: force-scanning {len(target_srcs)} item(s) "
        f"for {len(uncovered)} uncovered variant(s): {[v['variant'] for v in uncovered]}")

    slice_items = []
    for sid in target_srcs:
        it = items_by_src.get(sid)
        if not it:
            continue
        txt = (it.get("text") or "").strip()
        if not txt:
            continue
        slice_items.append({
            "source_id": sid,
            "platform": it.get("platform"),
            "voice_layer": it.get("voice_layer"),
            "speaker_type": it.get("speaker_type"),
            "captured_at": it.get("captured_at") or "",
            "source_type": it.get("source_type"),
            "text": txt[:2400] + ("..." if len(txt) > 2400 else ""),
        })

    targeted_system = (
        EXTRACT_SYSTEM
        + "\n\nTARGETED VARIANT PASS: This is a focused second pass. The pool slice "
        "below is FILTERED to items that mention specific distinct variants the "
        "bulk pass missed. Mine ONLY claims about those named variants. For each "
        "variant that carries a real, substantive claim, mint a card (cite the "
        "real src_xxx) AND a frame with a stable kebab-case concept_key naming the "
        "variant + claim. Respect polarity (adverse-only variants get a user-only "
        "counter-key). If a slice item says nothing substantive about its variant, "
        "mint nothing for it. Do NOT invent claims. Output the SAME JSON shape: "
        '{"cards":[...],"frames":{"<topic>":{...}}}.'
    )
    want = sorted({v for s in target_for.values() for v in s})
    targeted_user = (
        f"Category hint: {topic_hint}\n"
        f"Variants to mine in this slice: {want}\n\n"
        "Pool slice (each item carries a real src_xxx id you MUST cite):\n\n"
        + json.dumps(slice_items, ensure_ascii=False)
    )
    try:
        content = openai_chat(
            [{"role": "system", "content": targeted_system},
             {"role": "user", "content": targeted_user}],
            json_mode=True, max_tokens=3000, temperature=0.2,
        )
        extra = json.loads(content)
    except Exception as e:
        log(f"  ! targeted variant pass degraded ({e}); keeping bulk-pass result")
        return cards, frames

    extra_cards = [c for c in (extra.get("cards") or []) if isinstance(c, dict)]
    extra_frames = extra.get("frames") or {}

    # dedupe: drop targeted cards whose (source_id, verbatim-prefix) already exists
    existing_sig = {
        (c.get("source_id"), (c.get("verbatim") or "")[:80].lower().strip())
        for c in cards if isinstance(c, dict)
    }
    merged_new = []
    for c in extra_cards:
        if c.get("source_id") not in valid_src:
            continue
        sig = (c.get("source_id"), (c.get("verbatim") or "")[:80].lower().strip())
        if sig in existing_sig or not (c.get("verbatim") or "").strip():
            continue
        existing_sig.add(sig)
        merged_new.append(c)

    if not merged_new:
        log("  targeted variant pass: no new cards after dedupe")
        return cards, frames

    cards = cards + merged_new
    frames = _merge_frame_blocks(frames, extra_frames)
    log(f"  targeted variant pass merged {len(merged_new)} new card(s) "
        f"covering {want}")
    return cards, frames


def _merge_frame_blocks(base: dict, extra: dict) -> dict:
    """Merge extra topic blocks into base, unioning frames by concept_key+layer.

    Pre-sanitize merge (ev ids still in model-space): we union evidence_ids and
    keep one frame per (topic, layer, concept_key). _sanitize_frames remaps ids
    afterward, so a frame referencing the same concept across passes lines up."""
    if not isinstance(extra, dict):
        return base
    base = dict(base or {})
    # prefer to merge into the existing primary topic block if there is one
    primary = next((k for k in base if not str(k).startswith("_")), None)
    for topic, blk in extra.items():
        if str(topic).startswith("_") or not isinstance(blk, dict):
            continue
        tgt_topic = primary or topic
        tgt = base.setdefault(tgt_topic, {})
        for layer in ("creator_frames", "user_frames"):
            existing = {f.get("concept_key"): f for f in (tgt.get(layer) or [])
                        if isinstance(f, dict) and f.get("concept_key")}
            for fr in blk.get(layer) or []:
                if not isinstance(fr, dict) or not fr.get("concept_key"):
                    continue
                ck = fr["concept_key"]
                if ck in existing:
                    ids = set(existing[ck].get("evidence_ids") or []) | set(fr.get("evidence_ids") or [])
                    existing[ck]["evidence_ids"] = sorted(ids)
                else:
                    existing[ck] = fr
            tgt[layer] = list(existing.values())
        primary = tgt_topic
    return base


_CARD_ENUMS = {
    "speaker_type": {"customer", "prospect", "creator", "competitor", "reviewer",
                     "support_agent", "sales_rep", "unknown"},
    "theme": {"pricing", "trust", "onboarding", "status", "speed", "support",
              "outcome", "switching", "other"},
    "confidence": {"direct_quote", "strong_inference", "weak_pattern", "do_not_use_yet"},
    "voice_layer": {"user", "creator", "search", "ad"},
}
_USABLE = {"ads", "landing_page", "seo", "positioning", "creator_partnerships",
           "product_messaging", "watchlist"}


import html as _html
import unicodedata as _ud


def _norm_quote(text: str) -> str:
    """Normalize for direct-quote containment. MUST match validate_run's
    _normalize_quote_text so a quote the generator accepts also passes validation:
    NFC, HTML unescape, strip simple HTML/markdown, fold smart punctuation,
    collapse whitespace, lowercase."""
    if not text:
        return ""
    t = _ud.normalize("NFC", text)
    t = _html.unescape(t)
    t = re.sub(r"<[^>]+>", " ", t)
    t = re.sub(r"[*_`>#\[\]]", " ", t)
    for a, b in (("“", '"'), ("”", '"'), ("‘", "'"), ("’", "'"),
                 ("—", " "), ("–", "-"), ("…", "...")):
        t = t.replace(a, b)
    t = re.sub(r"\s+", " ", t).strip().lower()
    return t


def _best_raw_excerpt(verbatim: str, raw_norm: str, raw_orig: str) -> str | None:
    """Find a real, raw-contained excerpt to stand in for a non-contained verbatim.

    The validator requires EVERY card's `verbatim` (any confidence) to be a
    normalized substring of its raw source. When the model returns a synthesized /
    paraphrased verbatim, we salvage the card by replacing the verbatim with the
    longest run of consecutive verbatim words that DOES appear verbatim in the raw
    source (>=4 words), drawn from the ORIGINAL raw text so casing/punctuation are
    preserved. Returns None if no such run exists (caller then drops the card)."""
    words = re.findall(r"\S+", verbatim or "")
    if len(words) < 4 or not raw_norm:
        return None
    best = None
    # try the longest window first so we keep the most context
    for size in range(len(words), 3, -1):
        for i in range(0, len(words) - size + 1):
            window = " ".join(words[i:i + size])
            wn = _norm_quote(window)
            if wn and wn in raw_norm:
                # map back to a real, original-cased excerpt in the raw text
                idx = _norm_quote(raw_orig).find(wn)
                excerpt = window
                if idx >= 0:
                    # recover original-cased slice by re-finding the first word
                    first = words[i].strip(".,!?\"'")
                    pos = raw_orig.lower().find(first.lower())
                    if pos >= 0:
                        excerpt = raw_orig[pos:pos + len(window) + 20].strip()
                        # trim to roughly the window length on a word boundary
                        ew = re.findall(r"\S+", excerpt)[:size]
                        excerpt = " ".join(ew)
                        if _norm_quote(excerpt) not in raw_norm:
                            excerpt = window  # fall back to the normalized window
                best = excerpt
                return best
    return None


def _sanitize_cards(cards: list, valid_src: set, src_text: dict | None = None,
                    src_text_orig: dict | None = None) -> tuple[list, int]:
    """Coerce ids, drop cards that can't be made schema-valid, renumber ev ids.

    BLOCKER 1: when src_text (source_id -> normalized raw text) is supplied, EVERY
    card's verbatim must be a substring of its raw source -- regardless of
    confidence -- because `verbatim` is "the exact market language, untouched,
    never paraphrased" at every confidence level (synthesis goes in
    `interpretation`). For a non-contained verbatim we do NOT relabel
    direct_quote->strong_inference (that just laundered the fabrication past the
    old confidence-gated check). Instead we try to REPLACE the verbatim with a real
    raw-contained excerpt, folding the original (synthesized) text into
    `interpretation`; if no real excerpt exists, we DROP the card. This keeps the
    shipped artifact honest: a verbatim always traces to raw source."""
    src_text = src_text or {}
    src_text_orig = src_text_orig or {}
    clean = []
    dropped = 0
    _sanitize_cards.n_quote_downgraded = 0  # type: ignore[attr-defined]
    _sanitize_cards.n_verbatim_repaired = 0  # type: ignore[attr-defined]
    _sanitize_cards.n_dropped_uncontained = 0  # type: ignore[attr-defined]
    for c in cards:
        if not isinstance(c, dict):
            dropped += 1
            continue
        src = c.get("source_id")
        if src not in valid_src:
            dropped += 1
            continue
        if not (c.get("verbatim") or "").strip():
            dropped += 1
            continue
        # enum coercion
        if c.get("speaker_type") not in _CARD_ENUMS["speaker_type"]:
            c["speaker_type"] = "unknown"
        if c.get("theme") not in _CARD_ENUMS["theme"]:
            c["theme"] = "other"
        if c.get("confidence") not in _CARD_ENUMS["confidence"]:
            c["confidence"] = "weak_pattern"
        # BLOCKER 1: EVERY card's verbatim must literally appear in its raw source,
        # at any confidence level. If it does not (paraphrase, stitched-across-a-gap,
        # or fabricated), we do NOT relabel direct_quote->strong_inference to sneak
        # it past validation. Instead we try to replace the verbatim with a real
        # raw-contained excerpt (folding the synthesized text into interpretation);
        # if no real excerpt exists, the card is dropped. A verbatim always traces
        # to raw source.
        if src in src_text:
            vb = c.get("verbatim") or ""
            if _norm_quote(vb) not in src_text[src]:
                excerpt = _best_raw_excerpt(vb, src_text[src], src_text_orig.get(src, ""))
                if excerpt and _norm_quote(excerpt) in src_text[src]:
                    interp = (c.get("interpretation") or "").strip()
                    synth_note = f"synthesis (not a raw quote): {vb.strip()}"
                    c["interpretation"] = (interp + " " + synth_note).strip() if interp else synth_note
                    c["verbatim"] = excerpt
                    # a repaired (excerpted) verbatim is a real quote again
                    if c.get("confidence") == "strong_inference":
                        c["confidence"] = "direct_quote"
                    _sanitize_cards.n_verbatim_repaired = getattr(
                        _sanitize_cards, "n_verbatim_repaired", 0) + 1
                else:
                    # no real excerpt to stand on -> drop rather than ship a
                    # fabricated/paraphrased verbatim labeled as market language.
                    _sanitize_cards.n_dropped_uncontained = getattr(
                        _sanitize_cards, "n_dropped_uncontained", 0) + 1
                    dropped += 1
                    continue
        if c.get("voice_layer") not in _CARD_ENUMS["voice_layer"]:
            c["voice_layer"] = "user"
        uf = [u for u in (c.get("usable_for") or []) if u in _USABLE]
        c["usable_for"] = uf or ["watchlist"]
        for req in ("tension", "why_it_matters", "do_not_claim"):
            if not (c.get(req) or "").strip():
                c[req] = c.get(req) or "unspecified"
        cap = c.get("captured_at") or ""
        c["captured_at"] = cap if re.match(r"^\d{4}-\d{2}-\d{2}$", cap) else ""
        clean.append(c)
    # renumber to guarantee ascending ev_001 and keep a remap for frames
    remap = {}
    for i, c in enumerate(clean, 1):
        new = f"ev_{i:03d}"
        remap[c.get("evidence_id")] = new
        c["evidence_id"] = new
    _sanitize_cards.remap = remap  # type: ignore[attr-defined]
    return clean, dropped


def _sanitize_frames(frames: dict, valid_ev: set) -> dict:
    remap = getattr(_sanitize_cards, "remap", {})
    out = {}
    for topic, blk in frames.items():
        if topic.startswith("_") or not isinstance(blk, dict):
            continue
        nb = {}
        for layer in ("creator_frames", "user_frames"):
            fl = []
            for fr in blk.get(layer) or []:
                if not isinstance(fr, dict) or not fr.get("concept_key"):
                    continue
                ids = []
                for e in fr.get("evidence_ids") or []:
                    e2 = remap.get(e, e)
                    if e2 in valid_ev:
                        ids.append(e2)
                if not ids:
                    continue
                fr["evidence_ids"] = sorted(set(ids))
                fl.append(fr)
            nb[layer] = fl
        out[topic] = nb
    return out


def _validate_cards(cards: list) -> list:
    try:
        import jsonschema  # type: ignore
        schema = json.load(open(SCHEMA))
        errs = []
        for c in cards:
            for e in jsonschema.Draft202012Validator(schema).iter_errors(c):
                errs.append(f"{c.get('evidence_id')}: {e.message}")
        return errs
    except ImportError:
        # minimal required-field check
        req = ["evidence_id", "source_id", "verbatim", "speaker_type", "theme",
               "tension", "confidence", "usable_for", "why_it_matters", "do_not_claim"]
        errs = []
        for c in cards:
            for r in req:
                if r not in c or c[r] in (None, "", []):
                    errs.append(f"{c.get('evidence_id')}: missing {r}")
        return errs


# --------------------------------------------------------------------------- #
# Stage 5: GATE (the interlock)
# --------------------------------------------------------------------------- #
def _concept_key_drift_audit(block, cards_by_id, recall, _pg, rejected_log, guard,
                             sim_threshold: float = 0.55):
    """SHOULD-FIX 7: detect cross-layer concept-key drift.

    The polarity guard only checks a creator/user pair that SHARES a concept_key.
    A creator frame and a user frame can describe the SAME claim under DIFFERENT
    keys (deliberately or by extractor drift), dodging the guard. This audit
    re-links creator/user frame pairs that are about the same object/form (shared
    object OR form tokens) or whose cards exceed a recall-similarity threshold, but
    that carry DISJOINT concept_keys. A pair is ACCOUNTED-FOR (skipped) when:
      * they already share a concept_key, OR
      * an explicit counter relationship exists (one key is the other + COUNTER, or
        either key reads as a counter/adverse key), OR
      * the link already shows up as a gate-log rejection or a guard object
        collision.
    Otherwise it is FLAGGED and routed through polarity scoring so an equivalent
    claim cannot dodge the polarity check. Deterministic; degrades to [] if the
    polarity helpers are unavailable."""
    if not _pg:
        return []

    creator_frames = block.get("creator_frames") or []
    user_frames = block.get("user_frames") or []
    creator_keys = {cf.get("concept_key") for cf in creator_frames}

    def _frame_tokens(fr):
        ids = fr.get("evidence_ids") or []
        blob = (fr.get("frame") or "") + " " + " ".join(
            _pg.card_text(cards_by_id[e]) for e in ids if e in cards_by_id)
        return _pg.objects_in(blob) | _pg.forms_in(blob), blob

    # recall similarity index: (creator_id, user_id) -> sim, plus per-user max sim
    user_best_sim = {}
    if recall:
        for fr in recall.get("frames", []) or []:
            for cand in fr.get("missed_echo_candidates", []) or []:
                eid = cand.get("evidence_id")
                sim = cand.get("similarity") or 0.0
                if eid and sim > user_best_sim.get(eid, 0.0):
                    user_best_sim[eid] = sim

    # links already accounted for by an existing rejection or guard collision
    rejected_pairs = {(r.get("concept_key"), r.get("evidence_id")) for r in rejected_log}
    collision_keys = set()
    for oc in (guard or {}).get("object_collisions", []) or []:
        collision_keys.update(oc.get("positive_frames") or [])
        collision_keys.update(oc.get("negative_frames") or [])

    flags = []
    for uf in user_frames:
        ukey = uf.get("concept_key")
        if not ukey or ukey in creator_keys:
            continue  # shares a key with a creator frame -> guard already covers it
        u_tokens, _ = _frame_tokens(uf)
        u_ids = uf.get("evidence_ids") or []
        for cf in creator_frames:
            ckey = cf.get("concept_key")
            if not ckey or ckey == ukey:
                continue
            # explicit counter relationship -> intentionally separate, accounted for
            if (ukey == ckey + "-COUNTER" or ckey == ukey + "-COUNTER"
                    or _is_counter_concept_key(ukey) or _is_counter_concept_key(ckey)):
                continue
            c_tokens, _ = _frame_tokens(cf)
            shared = u_tokens & c_tokens
            sim_link = max((user_best_sim.get(e, 0.0) for e in u_ids), default=0.0)
            # a bare shared FORM name (e.g. "glycinate") is too generic to imply the
            # same claim -- every magnesium frame mentions a form. Mirror the guard's
            # own GENERIC_OBJECTS philosophy: such a pair only counts as drift when a
            # recall-similarity link backs it. A shared OUTCOME object (3am-wakeup,
            # anxiety, etc.) or a real recall link is what signals true equivalence.
            generic_only = bool(shared) and shared.issubset(set(_pg.FORM_PATTERNS.keys()))
            meaningful_shared = shared and not generic_only
            if not meaningful_shared and sim_link < sim_threshold:
                continue  # not about the same thing -> no drift concern
            # already surfaced as a rejection or guard collision?
            if any((ckey, e) in rejected_pairs for e in u_ids):
                continue
            if ckey in collision_keys or ukey in collision_keys:
                continue
            # FLAG + route through polarity scoring (this is the dodge we close)
            claim_sign = 0
            pos = neg = 0
            for e in cf.get("evidence_ids") or []:
                c = cards_by_id.get(e)
                if not c:
                    continue
                s = _pg.polarity_of_text(_pg.card_text(c))[0]
                pos += s > 0
                neg += s < 0
            claim_sign = 1 if pos > neg else (-1 if neg > pos else 0)
            upos = uneg = 0
            for e in u_ids:
                c = cards_by_id.get(e)
                if not c:
                    continue
                s = _pg.polarity_of_text(_pg.card_text(c))[0]
                upos += s > 0
                uneg += s < 0
            user_sign = 1 if upos > uneg else (-1 if uneg > upos else 0)
            if claim_sign != 0 and user_sign != 0 and claim_sign != user_sign:
                rel = "opposite"
            elif claim_sign != 0 and user_sign == claim_sign:
                rel = "aligned"
            else:
                rel = "unresolved"
            flags.append({
                "user_concept_key": ukey,
                "creator_concept_key": ckey,
                "link_reason": (sorted(shared) if meaningful_shared
                                else f"recall_sim>={sim_threshold} ({round(sim_link,3)})"),
                "user_evidence_ids": list(u_ids),
                "creator_claim_sign": claim_sign,
                "user_sign": user_sign,
                "relationship": rel,
                "routed_through_polarity_check": True,
            })
    return flags


def stage_gate(run_dir: str) -> dict:
    """Merge recall-proposed echoes into frames ONLY when neither the guard NOR a
    direct card-level polarity check flags them as opposite-polarity /
    counter-frame / layer-leak. Write gated frames.

    The card-level polarity check (FIX 2) is the load-bearing interlock: the
    guard's frame-level reports only fire when creator and user voices SHARE a
    concept_key, so when the extractor hands us disjoint keys the guard signs off
    on nothing and every recall echo would merge unchecked. Here we score each
    proposed echo's polarity directly against the target creator frame's claim
    polarity, reusing polarity_guard.polarity_of_text / card_text, and REJECT any
    echo whose polarity opposes the frame it would join."""
    frames_path = os.path.join(run_dir, "extracted-frames.json")
    frames = json.load(open(frames_path))
    topic = next((k for k in frames if not k.startswith("_")), None)
    if topic is None:
        return {"ok": False, "note": "no topic block in frames"}
    block = frames[topic]

    recall = _load_json(os.path.join(run_dir, "recall-report.json"))
    guard = _load_json(os.path.join(run_dir, "guard-report.json"))
    cards = _load_json(os.path.join(run_dir, "02-evidence-cards.json")) or []
    cards_by_id = {c["evidence_id"]: c for c in cards if isinstance(c, dict)}

    # ---- reuse the guard's card-level polarity scoring directly --------- #
    # Import here (not at module top) so a missing/broken module degrades the
    # gate to guard-report-only filtering rather than killing the whole run.
    try:
        from frontrun_core import polarity_guard as _pg
    except Exception as e:  # pragma: no cover
        _pg = None
        log(f"  ! polarity_guard import failed ({e}); gate falls back to guard-report only")

    def _frame_claim_sign(evidence_ids: list) -> int:
        """Net polarity sign (+1/-1/0) of a creator frame's own claim cards."""
        if not _pg:
            return 0
        pos = neg = 0
        for e in evidence_ids or []:
            c = cards_by_id.get(e)
            if not c:
                continue
            s, _, _, _ = _pg.polarity_of_text(_pg.card_text(c))
            if s > 0:
                pos += 1
            elif s < 0:
                neg += 1
        return 1 if pos > neg else (-1 if neg > pos else 0)

    def _card_sign(eid: str) -> int:
        if not _pg:
            return 0
        c = cards_by_id.get(eid)
        if not c:
            return 0
        s, _, _, _ = _pg.polarity_of_text(_pg.card_text(c))
        return s

    # Map each evidence_id to the user-frame the EXTRACTOR placed it in, and that
    # frame's own polarity (signed over its label). A single adverse verbatim can
    # read lexically neutral/positive (it often quotes the praise it is rebutting:
    # "everyone SWEARS by it... then I woke up at 4am"), so the card-level sign
    # alone can miss it. The frame the extractor assigned it to is a stronger
    # signal of its real polarity, and the frame LABEL is clean. We reject an echo
    # whose home user-frame is itself negative-signed or counter-named.
    home_frame_of = {}
    home_frame_sign = {}
    for uf in block.get("user_frames") or []:
        lbl = uf.get("frame", "")
        ck = uf.get("concept_key", "")
        sign = _pg.polarity_of_text(lbl)[0] if _pg else 0
        for e in uf.get("evidence_ids") or []:
            home_frame_of[e] = ck
            home_frame_sign[e] = sign

    # ---- build the guard's reject set ----------------------------------- #
    rejected_ids: set[str] = set()
    counter_frame_ids: set[str] = set()
    leak_ids: set[str] = set()
    if guard:
        for fr in guard.get("frame_polarity_reports", []):
            rejected_ids.update(fr.get("opposing_echo_ids") or [])
            decomp = fr.get("proposed_decomposition") or {}
            cnf = decomp.get("counter_narrative_frame") or {}
            counter_frame_ids.update(cnf.get("opposing_user_echo_ids") or [])
        for coll in guard.get("object_collisions", []):
            # negatives in a collision are counter-narrative, not diffusion reach
            counter_frame_ids.update(coll.get("negative_evidence_ids") or [])
        for leak in (guard.get("hard_layer_leaks") or []):
            if isinstance(leak, dict):
                # the guard emits per-leak {"leaked_evidence_id": "ev_xxx"}; also
                # accept legacy evidence_ids/evidence_id shapes defensively.
                ids = (leak.get("evidence_ids")
                       or ([leak.get("leaked_evidence_id")] if leak.get("leaked_evidence_id") else [])
                       or ([leak.get("evidence_id")] if leak.get("evidence_id") else []))
                leak_ids.update(i for i in ids if i)

    # A candidate is also rejected if recall itself notes it lives in a
    # user frame that is a known counter-frame (name ends -COUNTER or contains
    # "causes"/"backfire"/"skeptic"/"debunk"/"mostly-marketing").
    def _is_counter_named(name: str) -> bool:
        n = (name or "").lower()
        return any(t in n for t in ("counter", "causes", "backfire", "skeptic",
                                    "debunk", "mostly-marketing", "duped", "adverse",
                                    "wakeup", "wake-up"))

    # index existing user-frame evidence by concept_key for merge target
    user_frames = {f["concept_key"]: f for f in block.get("user_frames") or []}
    creator_keys = {f["concept_key"] for f in block.get("creator_frames") or []}
    creator_frame_by_key = {f["concept_key"]: f for f in block.get("creator_frames") or []}

    added, rejected_log = [], []
    if recall:
        for fr in recall.get("frames", []):
            ckey = fr["concept_key"]
            if ckey not in creator_keys:
                continue
            # the polarity of the frame this echo would join (creator claim sign)
            target_cf = creator_frame_by_key.get(ckey) or {}
            frame_sign = _frame_claim_sign(target_cf.get("evidence_ids") or fr.get("creator_evidence_ids"))
            for cand in fr.get("missed_echo_candidates", []):
                eid = cand.get("evidence_id")
                sim = cand.get("similarity")
                in_other = cand.get("in_other_user_frame") or []
                reason = None
                # BLOCKER 2: voice-layer interlock. A recall echo merges into a
                # USER frame, so the candidate card MUST itself be user-layer. The
                # guard's leak_ids only catches ids it tagged as ad/search leaks
                # inside an existing frame; a recall candidate that the extractor
                # never placed in any frame can still be ad/search/creator and is
                # not in leak_ids. Reject any non-user candidate here, before
                # polarity scoring, so ad/search/creator language can never be
                # laundered into user diffusion via recall.
                cand_layer = (cards_by_id.get(eid) or {}).get("voice_layer")
                if cand_layer != "user":
                    reason = (f"voice-layer leak: candidate {eid} is '{cand_layer}'-layer, "
                              f"not user; cannot merge into user frame '{ckey}'")
                elif eid in leak_ids:
                    reason = "layer-leak (ad/search id)"
                elif eid in rejected_ids:
                    reason = "guard: opposite-polarity echo"
                elif eid in counter_frame_ids:
                    reason = "guard: counter-narrative object collision"
                elif any(_is_counter_named(n) for n in in_other):
                    reason = f"sits in counter-frame {in_other}"
                elif _is_counter_named(home_frame_of.get(eid, "")):
                    reason = (f"home user-frame '{home_frame_of.get(eid)}' is a counter/adverse "
                              f"frame; do not merge into positive '{ckey}'")
                else:
                    # FIX 2: card-level polarity interlock. Independent of whether
                    # the guard signed anything (it can't when keys are disjoint).
                    # Two complementary signals: (a) the echo card's own lexical
                    # sign, and (b) the polarity of the user-frame the extractor
                    # placed it in (cleaner on adverse cards that quote the praise
                    # they rebut). Either one opposing the target frame rejects.
                    cand_sign = _card_sign(eid)
                    home_sign = home_frame_sign.get(eid, 0)
                    if frame_sign > 0 and cand_sign < 0:
                        reason = (f"card-polarity: echo card is NEGATIVE (sign {cand_sign}) "
                                  f"but target frame '{ckey}' is POSITIVE (sign {frame_sign}); "
                                  f"adverse/counter card must not merge into a positive frame")
                    elif frame_sign > 0 and home_sign < 0:
                        reason = (f"card-polarity: echo's home user-frame "
                                  f"'{home_frame_of.get(eid)}' is NEGATIVE (sign {home_sign}) "
                                  f"but target frame '{ckey}' is POSITIVE (sign {frame_sign}); "
                                  f"adverse/counter card must not merge into a positive frame")
                    elif frame_sign < 0 and cand_sign > 0:
                        reason = (f"card-polarity: echo card is POSITIVE (sign {cand_sign}) "
                                  f"but target frame '{ckey}' is NEGATIVE (sign {frame_sign})")
                if reason:
                    rejected_log.append({
                        "concept_key": ckey, "evidence_id": eid, "similarity": sim,
                        "in_other_user_frame": in_other,
                        "home_user_frame": home_frame_of.get(eid),
                        "frame_claim_sign": frame_sign,
                        "echo_card_sign": _card_sign(eid),
                        "echo_home_frame_sign": home_frame_sign.get(eid, 0),
                        "rejected_by": reason,
                    })
                    continue
                # ACCEPT: merge into matching user frame (create if absent)
                if ckey not in user_frames:
                    nf = {
                        "concept_key": ckey,
                        "frame": f"(recall-added user echo of '{fr.get('frame','')}')",
                        "evidence_ids": [],
                        "note": "user frame created by gate from a recall-proposed echo "
                                "the guard did not flag.",
                    }
                    block.setdefault("user_frames", []).append(nf)
                    user_frames[ckey] = nf
                tgt = user_frames[ckey]
                if eid not in tgt["evidence_ids"]:
                    tgt["evidence_ids"] = sorted(set(tgt["evidence_ids"] + [eid]))
                    added.append({
                        "concept_key": ckey, "evidence_id": eid, "similarity": sim,
                        "matched_creator_id": cand.get("matched_creator_id"),
                    })

    # BLOCKER 2 (post-gate purity): every gated user frame must contain ONLY
    # user-layer cards and every creator frame ONLY creator-layer cards. The
    # voice-layer interlock above stops recall from MERGING a non-user card; here
    # we also scrub any pre-existing cross-layer evidence the extractor placed in a
    # frame (the downstream gap engine already ignores mislayered ids, so dropping
    # them makes the gated artifact honest), then ASSERT purity and FAIL if any
    # violation survives.
    def _layer_of(eid):
        return (cards_by_id.get(eid) or {}).get("voice_layer")

    stripped_cross_layer = []
    for uf in block.get("user_frames") or []:
        kept = []
        for e in uf.get("evidence_ids") or []:
            if _layer_of(e) == "user":
                kept.append(e)
            else:
                stripped_cross_layer.append(
                    {"frame_kind": "user", "concept_key": uf.get("concept_key"),
                     "evidence_id": e, "layer": _layer_of(e)})
        uf["evidence_ids"] = kept
    for cf in block.get("creator_frames") or []:
        kept = []
        for e in cf.get("evidence_ids") or []:
            if _layer_of(e) == "creator":
                kept.append(e)
            else:
                stripped_cross_layer.append(
                    {"frame_kind": "creator", "concept_key": cf.get("concept_key"),
                     "evidence_id": e, "layer": _layer_of(e)})
        cf["evidence_ids"] = kept
    for s in stripped_cross_layer:
        log(f"  - scrubbed cross-layer card {s['evidence_id']} ({s['layer']}) from "
            f"{s['frame_kind']} frame '{s['concept_key']}'")

    # hard assertion: nothing impure may remain
    violations = []
    for uf in block.get("user_frames") or []:
        violations += [(uf.get("concept_key"), e, _layer_of(e))
                       for e in (uf.get("evidence_ids") or []) if _layer_of(e) != "user"]
    for cf in block.get("creator_frames") or []:
        violations += [(cf.get("concept_key"), e, _layer_of(e))
                       for e in (cf.get("evidence_ids") or []) if _layer_of(e) != "creator"]
    if violations:
        raise SystemExit(
            f"[gate] FATAL: voice-layer purity violated after gating: {violations}")

    # SHOULD-FIX 7: cross-layer concept-key drift audit. The polarity guard only
    # fires when a creator frame and a user frame SHARE a concept_key. An extractor
    # can dodge the guard by giving the same claim DIFFERENT keys across layers.
    # Here we deterministically re-link creator/user frame pairs that are about the
    # same thing (shared object/form tokens OR a high recall similarity between
    # their cards) but carry DISJOINT keys. Such a pair must be accounted for by
    # one of: a shared key, an explicit counter relationship, or an existing
    # gate-log/guard rejection. Otherwise we FLAG it and route it through polarity
    # scoring so an equivalent claim cannot slip past the guard unchecked. A flag
    # whose user side opposes the creator claim is recorded as a drift counter so
    # the brief's exposed-id computation cannot treat it as clean diffusion.
    drift_flags = _concept_key_drift_audit(
        block, cards_by_id, recall, _pg, rejected_log, guard)
    for d in drift_flags:
        log(f"  ~ concept-key drift: user '{d['user_concept_key']}' ~ creator "
            f"'{d['creator_concept_key']}' (shared {d['link_reason']}); "
            f"polarity={d['relationship']}")

    gated_path = os.path.join(run_dir, "extracted-frames.gated.json")
    json.dump(frames, open(gated_path, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    gate_log = {
        "topic": topic,
        "recall_candidates_seen": sum(
            len(f.get("missed_echo_candidates", [])) for f in (recall or {}).get("frames", [])
        ) if recall else 0,
        "echoes_added": added,
        "echoes_rejected": rejected_log,
        "rejections_by_card_polarity": sum(
            1 for r in rejected_log
            if str(r.get("rejected_by", "")).startswith(("card-polarity", "home user-frame"))
        ),
        "guard_overall_gate": (guard or {}).get("gate_summary", {}).get("overall_gate"),
        "guard_polarity_splits": (guard or {}).get("gate_summary", {}).get("polarity_splits_found"),
        "concept_key_drift_flags": drift_flags,
    }
    json.dump(gate_log, open(os.path.join(run_dir, "gate-log.json"), "w", encoding="utf-8"),
              indent=2, ensure_ascii=False)
    for a in added:
        log(f"  + merged echo {a['evidence_id']} into '{a['concept_key']}' (sim {a.get('similarity')})")
    for r in rejected_log:
        log(f"  - rejected {r['evidence_id']} for '{r['concept_key']}': {r['rejected_by']}")
    log(f"  gate: {len(added)} echo(es) added, {len(rejected_log)} rejected "
        f"({gate_log['rejections_by_card_polarity']} by card-polarity interlock)")
    return {
        "ok": True, "gated_frames_path": gated_path,
        "echoes_added": len(added), "echoes_rejected": len(rejected_log),
        "guard_gate": gate_log["guard_overall_gate"],
        "polarity_splits": gate_log["guard_polarity_splits"],
    }


# --------------------------------------------------------------------------- #
# Stage 6 helper: run gap, persist md + json
# --------------------------------------------------------------------------- #
def _write_search_receipts(run_dir: str, gate_summary: dict, signals: list) -> None:
    """BLOCKER 2: persist search-receipts.json -- the no-spend anchor for the
    search-trajectory gate.

    Structure:
      {
        "schema": "search-receipts/v1",
        "terms": {
          "<search_term>": {term, classification, metrics, source,
                            clipped_partial_last_month, note},
          ...
        },
        "signals": {
          "<concept_key>": {search_term, search_classification,
                            gated_classification, recommended_move,
                            early_claim_allowed, do_not_use_yet},
          ...
        }
      }

    `terms` is the raw per-term trajectory cache (one entry per DISTINCT term the
    gate queried). `signals` records the per-signal resolved term + the gate's
    own outputs, so the validator can re-derive gate_decision/recommended_move
    from the receipt and confirm the on-disk signal matches. Written even when the
    gate degraded (then `terms` is empty), so a missing receipt always means the
    pipeline never reached the gate -- which the validator treats as fail-closed."""
    term_receipts = (gate_summary or {}).get("term_receipts", {}) or {}
    sig_receipts = {}
    for s in signals:
        if not isinstance(s, dict):
            continue
        ck = s.get("concept_key", "")
        if not ck:
            continue
        gd = s.get("gate_decision") or {}
        sig_receipts[ck] = {
            "search_term": s.get("search_term", ""),
            "search_classification": s.get("search_classification", "unknown"),
            "gated_classification": s.get("gated_classification", s.get("classification", "")),
            "recommended_move": s.get("recommended_move", "watch"),
            "early_claim_allowed": bool(gd.get("early_claim_allowed")),
            "do_not_use_yet": bool(gd.get("do_not_use_yet")),
        }
    receipts = {
        "schema": "search-receipts/v1",
        "terms": term_receipts,
        "signals": sig_receipts,
    }
    json.dump(receipts, open(os.path.join(run_dir, "search-receipts.json"), "w",
                             encoding="utf-8"), indent=2, ensure_ascii=False)


def stage_gap(run_dir: str, frames_path: str, topic_hint: str = "") -> dict:
    res = run_script(GAP, [run_dir, "--frames-path", frames_path])
    if not res["ok"] or not res["stdout"].strip():
        return {"ok": False, "note": res.get("note") or "gap failed", "signals": []}
    try:
        data = json.loads(res["stdout"])
    except Exception as e:
        return {"ok": False, "note": f"gap non-json: {e}", "signals": []}
    signals = data.get("signals", [])

    # ---- MOVE 3: SEARCH-TRAJECTORY GATE (run-time enrichment between GAP and ---
    # BRIEF). diffusion_gap classifies leading_edge/diffusing/established from
    # creator-vs-user VOICE only; it never checks whether the term's actual SEARCH
    # demand is flat (genuinely early), rising, mature, or declining. A term whose
    # search already peaked (threonate) would otherwise be sold as "ahead of the
    # market". Here we attach each signal's search trajectory + a gate decision
    # that BLOCKS any early/leading-edge/frontrun framing on a mature/declining
    # term and reclassifies it to "established / the settled war". Non-blocking on
    # a missing DataForSEO key (degrades to 'unknown', labeled unverified-search).
    try:
        from frontrun_core import search_gate as _sg
        gate_summary = _sg.enrich_signals(signals, topic_hint=topic_hint, logger=log)
        data["search_gate"] = gate_summary
        log(f"  search-gate: {gate_summary.get('n_blocked', 0)} signal(s) blocked from "
            f"early framing; classes {gate_summary.get('by_search_class', {})}")
        # BLOCKER 2: persist the SEARCH RECEIPT. movement-signals.json's
        # search_classification / search_trajectory.metrics / gate_decision /
        # recommended_move are DERIVED from the trajectory of each term. Persisting
        # the raw per-term trajectory (classification + metrics + source) as
        # search-receipts.json gives validate_run.py a no-spend anchor to re-derive
        # the gate from. A signal that carries an early/frontrun framing whose term
        # is absent from (or disagrees with) this receipt is then a HARD FAIL: the
        # forged framing has no receipt to stand on.
        _write_search_receipts(run_dir, gate_summary, signals)
    except Exception as e:  # never let the gate kill the run
        data["search_gate"] = {"error": f"{type(e).__name__}: {e}", "n_blocked": 0,
                               "by_search_class": {}, "blocked_signals": [], "terms": {}}
        log(f"  ! search-gate degraded ({e}); proceeding without search-trajectory enrichment")
        # still write a receipts file (possibly empty) so validation has an explicit
        # artifact rather than an ambiguous absence.
        _write_search_receipts(run_dir, {}, signals)

    # ---- STAGE MAP: attach `recommended_move` + `stage_metrics` to every signal #
    # The search gate above assigned each signal a SEARCH stage (pre_wave/rising/
    # mature/declining/unknown). build_stage_map turns that stage into the
    # operator move (frontrun/ride_now/win_the_fight/cut/watch) and records the
    # REAL gate metrics on each signal. This is the broad, mature-brand value:
    # every stage gets a move, not just the rare pre_wave. Non-blocking; on any
    # failure the run proceeds with signals unenriched (move defaults to 'watch'
    # downstream).
    try:
        from frontrun_core import stage_map as _sm
        rows = _sm.build_stage_map(signals)
        data["move_counts"] = {m: len(v) for m, v in _sm.group_by_move(rows).items()}
        log(f"  stage-map: moves {data['move_counts']}")
    except Exception as e:
        log(f"  ! stage-map degraded ({e}); signals carry no recommended_move")

    json.dump(data, open(os.path.join(run_dir, "movement-signals.json"), "w", encoding="utf-8"),
              indent=2, ensure_ascii=False)
    _write_signals_md(run_dir, data)
    log(f"  scored {len(signals)} movement signals -> movement-signals.md")
    return {"ok": True, "n_signals": len(signals), "signals": signals,
            "data": data}


def _write_signals_md(run_dir: str, data: dict) -> None:
    sig = data.get("signals", [])
    lines = ["# movement signals", "",
             f"frames_key: `{data.get('frames_key')}` | {len(sig)} signals, "
             "ranked by movement_score.", ""]
    lines += ["| rank | concept_key | voice class | search class | gated class | move | score | reach | fresh | spec | creators->users |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
    for i, s in enumerate(sig, 1):
        lines.append(
            f"| {i} | {s['concept_key']} | {s['classification']} | "
            f"{s.get('search_classification','-')} | "
            f"{s.get('gated_classification', s['classification'])} | "
            f"{s.get('recommended_move','watch')} | "
            f"{s['movement_score']} | {s['reach']} | {s['freshness']} | "
            f"{s['specificity']} | {s['n_creators']}->{s['n_user_cards']} |"
        )
    lines.append("")
    for i, s in enumerate(sig, 1):
        gd = s.get("gate_decision") or {}
        traj = s.get("search_trajectory") or {}
        lines += [f"### {i}. {s['concept_key']} ({s.get('gated_classification', s['classification'])})",
                  f"- frame: {s['frame']}",
                  f"- {s['why_leading_edge']}",
                  f"- movement_score {s['movement_score']} "
                  f"(reach {s['reach']}, fresh {s['freshness']}, spec {s['specificity']}, "
                  f"premium {s['diffusing_premium']})"]
        lines.append(f"- recommended move: **{s.get('recommended_move','watch')}**")
        if traj:
            lines.append(
                f"- search trajectory: **{traj.get('classification','unknown')}** "
                f"(term: `{s.get('search_term','')}`). {traj.get('note','')}")
        if gd:
            early = "allowed" if gd.get("early_claim_allowed") else "BLOCKED"
            lines.append(f"- early/ahead-of-search framing: **{early}**. {gd.get('reason','')}")
            if gd.get("do_not_use_yet") and gd.get("reframe"):
                lines.append(f"- reframe: {gd['reframe']}")
        lines.append("")
    open(os.path.join(run_dir, "movement-signals.md"), "w", encoding="utf-8").write("\n".join(lines))


# --------------------------------------------------------------------------- #
# Stage 7: BRIEF
# --------------------------------------------------------------------------- #
BRIEF_SYSTEM = """You are the Frontrun brief-writer. You turn gated movement signals, top evidence cards, and the polarity guard's counter-narratives into a tight executive brief for a marketing operator.

VOICE (non-negotiable):
- lowercase section headers.
- accuse, don't explain. name the move, then the receipt.
- NO em dashes anywhere. use periods or commas.
- NO exclamation points anywhere. end every sentence with a period. an exclamation point reads as ad-copy hype and is banned in this brief, INCLUDING inside the 'run this week' headline.
- BANNED WORDS / VENDOR SLOP. never use any of these in your own generated copy (headline, enemy belief, operator action, prose): actionable insights, single source of truth, seamless, robust, synergy, elevate, unlock, leverage, supercharge, game-changer, next-gen, best-in-class. these are AI tells. write the plain market word instead (e.g. say "better sleep", never "unlock superior sleep"). this also applies to the 'run this week' headline.
- every factual claim MUST cite an evidence id inline like (ev_012). if you can't cite it, don't claim it.
- short. operator reads this in 90 seconds.

QUOTES vs INTERPRETATION (non-negotiable, this is what keeps the brief honest):
- the ONLY market language you may put in quotation marks is a card `verbatim` from top_cards. those are real, raw-traceable quotes.
- `agent_read`, `agent_frame_label`, and the `frame` / `tension` style fields are the AGENT'S interpretation, NOT something a person said. NEVER present them as a market quote. you may paraphrase them as your own read ("the agent read here is...", "this looks like...") but never in quotation marks and never attributed to a customer or creator.
- every factual market claim must rest on a verbatim you cite. if your only support for a sentence is an agent_read, soften it to a labeled interpretation, do not assert it as fact.

GROUNDING (non-negotiable, this is what keeps the brief from contradicting itself):
- you are given two explicit per-section allow-lists of evidence ids: ALLOWED_MOVING_IDS (keyed by concept_key) and ALLOWED_EXPOSED_IDS.
- in "where the category is moving" you may cite an id for a signal ONLY if it appears in that signal's ALLOWED_MOVING_IDS list. never pull an id from anywhere else, never guess, never reuse an id from a different signal.
- in "where it's exposed" you may cite an id ONLY if it appears in ALLOWED_EXPOSED_IDS.
- NEVER cite the same id in both sections. the lists are already disjoint. if a card is adverse it belongs ONLY in exposed.
- if a signal has an empty ALLOWED_MOVING_IDS list, do not write a moving claim for it.

SEARCH-TRAJECTORY GATE (non-negotiable, this is what keeps a peaked term from being sold as early):
- each movement signal carries a `search_classification` (pre_wave | rising | mature | declining | unknown) and a `gated_classification`. SEARCH_SETTLED_KEYS lists the concept_keys whose search demand is already mature or declining.
- a concept_key in SEARCH_SETTLED_KEYS is where the category ALREADY IS, not where it is going. you may mention it ONLY as the settled / established state. NEVER call it the frontrun call, the leading edge, "ahead of the market", "early", or imply a lead time. it has no ALLOWED_MOVING_IDS, so you cannot cite it as a moving claim anyway.
- only a signal whose `early_claim_allowed` is true (search pre_wave + creators active) may be framed as the leading edge / the call. for those, the honest claim is qualitative: creators are active while search is still flat. NEVER state a number of weeks or days ahead. we have no validated lead time, so any "X weeks early" is a fabrication and is banned.
- a `rising` signal is real and diffusing, but the market is moving WITH you. do not claim "ahead of the market" or a lead time for it.

STRUCTURE (use these exact lowercase headers as markdown ##):
## where the category is moving
  - the diffusing + leading-edge signals. for each: what creators minted, whether users picked it up (diffusing) or not yet (leading edge = your lead time / frontrun window). cite ev ids ONLY from that signal's ALLOWED_MOVING_IDS.
## where it's exposed
  - the guard's counter-narratives and live objections. the angles the market actively contradicts. cite ev ids ONLY from ALLOWED_EXPOSED_IDS. this is what NOT to claim.
## run this week
  - ONE ad angle, concrete:
    - enemy belief: the false belief in the buyer's head you attack.
    - generic vs mined: the generic line everyone runs, then the mined line from real market language (quote a verbatim, cite its ev id).
    - headline: one scroll-stopping line in market words.
    - operator action: the single next step to ship it.

Output markdown only. No preamble, no sign-off."""


# concept_keys whose user echoes are adverse/counter-narrative by construction.
_COUNTER_KEY_TOKENS = ("counter", "causes", "backfire", "skeptic", "debunk",
                       "mostly-marketing", "duped", "adverse", "wakeup", "wake-up",
                       "ineffective", "-over-", "stimulation")


def _is_counter_concept_key(name: str) -> bool:
    n = (name or "").lower()
    return any(t in n for t in _COUNTER_KEY_TOKENS)


def _compute_exposed_ids(run_dir: str, guard: dict, cards_by_id: dict,
                         signals: list) -> set[str]:
    """The ONLY ids the brief may cite under 'where it's exposed'.

    Built deterministically in code from the guard report + gate log:
      (1) guard frame_polarity_reports[].opposing_echo_ids
      (2) guard ...proposed_decomposition.counter_narrative_frame.opposing_user_echo_ids
      (3) guard object_collisions[].negative_evidence_ids
      (4) gate-log echoes_rejected[].evidence_id where the rejection was a
          polarity/counter rejection (NOT a layer-leak -- a leaked ad id is not a
          'where you're exposed' user signal).
      (5) user_evidence_ids of any movement signal whose concept_key is itself a
          counter/adverse frame (e.g. *-causes-3am-wakeup, *-adverse-reaction,
          *-ineffectiveness, *-over-glycinate, taurate-initial-stimulation).
    Only ids that actually exist as cards are kept."""
    exposed: set[str] = set()
    for fr in (guard or {}).get("frame_polarity_reports", []):
        exposed.update(fr.get("opposing_echo_ids") or [])
        decomp = fr.get("proposed_decomposition") or {}
        cnf = decomp.get("counter_narrative_frame") or {}
        exposed.update(cnf.get("opposing_user_echo_ids") or [])
    for coll in (guard or {}).get("object_collisions", []):
        exposed.update(coll.get("negative_evidence_ids") or [])

    gate_log = _load_json(os.path.join(run_dir, "gate-log.json")) or {}
    for r in gate_log.get("echoes_rejected", []) or []:
        reason = str(r.get("rejected_by", ""))
        if reason.startswith("layer-leak"):
            continue  # an ad/search leak is not an exposed user objection
        eid = r.get("evidence_id")
        if not eid:
            continue
        # Only ADVERSE rejections are exposure signals. A positive card rejected
        # for trying to join a negative frame (echo_card_sign > 0) is NOT an
        # objection, so it must not contaminate the exposed list. Keep the
        # rejection if the echo card is negative, sits in a counter frame, or the
        # guard flagged it as opposite-polarity / counter-narrative.
        is_adverse = (
            (r.get("echo_card_sign") or 0) < 0
            or (r.get("echo_home_frame_sign") or 0) < 0
            or _is_counter_concept_key(str(r.get("home_user_frame", "")))
            or any(_is_counter_concept_key(n) for n in (r.get("in_other_user_frame") or []))
            or "opposite-polarity" in reason
            or "counter-narrative" in reason
            or "counter/adverse" in reason
        )
        if is_adverse:
            exposed.add(eid)

    for s in signals:
        if _is_counter_concept_key(s.get("concept_key", "")):
            exposed.update(s.get("user_evidence_ids") or [])

    # SHOULD-FIX 7: a concept-key drift pair the audit found to OPPOSE the creator
    # claim is a counter-narrative the guard would have missed (disjoint keys).
    # Its user ids belong in 'exposed' so the brief cannot present them as clean
    # diffusion reach.
    for d in (gate_log.get("concept_key_drift_flags") or []):
        if d.get("relationship") == "opposite":
            exposed.update(d.get("user_evidence_ids") or [])

    return {e for e in exposed if e in cards_by_id}


def _extract_cited_ids(section_text: str) -> list[str]:
    """All ev ids cited in a markdown section, in order of appearance."""
    return re.findall(r"\bev_\d{3,}\b", section_text or "")


# Tolerant header matchers: anchored to the known brief headers but resilient to
# apostrophe variants (it's / its / it is) and whitespace drift, so the enforcer
# can never silently fail to locate a section and skip the disjointness guard.
# Broadened to tolerate curly/straight apostrophes, "the category's moving"
# vs "the category is moving", and "where competitors are exposed" as an alias
# for the exposed section. Case-insensitive, multiline. If a header drifts beyond
# these, the enforcer fails CLOSED (see _enforce_disjoint_brief) rather than
# silently shipping an unenforced brief.
_MOVING_RE = re.compile(
    r"^#{1,6}\s*where the category(?:'|’)?s?(?:\s+is)? moving\b.*$",
    re.IGNORECASE | re.MULTILINE)
_EXPOSED_RE = re.compile(
    r"^#{1,6}\s*where (?:it(?:'|’)?s?(?:\s+is)?|competitors are|the category(?:'|’)?s?(?:\s+is)?) exposed\b.*$",
    re.IGNORECASE | re.MULTILINE)
_RUN_RE = re.compile(r"^#{1,6}\s*run this week\b.*$", re.IGNORECASE | re.MULTILINE)


def _split_brief_sections(md: str) -> dict:
    """Return {'moving': (start,end), 'exposed': (start,end)} char spans for the
    two cited sections, so we can read/rewrite citations in place. Header matching
    tolerates apostrophe/whitespace variants so a slightly-reworded header never
    lets a section escape the disjointness enforcement."""
    spans = {}
    mm = _MOVING_RE.search(md)
    me = _EXPOSED_RE.search(md)
    mr = _RUN_RE.search(md)

    # The next markdown header of ANY level also bounds a section. This matters
    # when the LLM 'run this week' section is absent (deterministic stage-map
    # brief): without it the exposed span would otherwise run to EOF and swallow
    # the deterministic stage-map sections below, falsely counting their cited ids
    # as 'exposed'. Clipping to the next header keeps each cited section tight.
    _any_header = re.compile(r"^#{1,6}\s", re.MULTILINE)

    def _span(hit, *next_hits):
        if not hit:
            return None
        body_start = hit.end()
        ends = [h.start() for h in next_hits if h and h.start() >= body_start]
        nh = _any_header.search(md, body_start)
        if nh:
            ends.append(nh.start())
        return (body_start, min(ends) if ends else len(md))

    m = _span(mm, me, mr)
    e = _span(me, mr)
    if m:
        spans["moving"] = m
    if e:
        spans["exposed"] = e
    return spans


def _enforce_disjoint_brief(md: str, allowed_exposed: set, valid_ids: set) -> tuple[str, dict]:
    """Deterministic, LLM-independent guarantee that a brief can never ship
    contradicting. After the LLM writes the brief, in code:
      - find ids cited in 'moving' vs 'exposed'.
      - any id in BOTH: ADVERSE/EXPOSED WINS. strip it from every citation list in
        the moving section. if stripping empties a moving claim's '(...)' citation
        group, drop that claim line entirely.
      - flag any cited id absent from the evidence cards.
    Returns (rewritten_md, integrity_record)."""
    spans = _split_brief_sections(md)
    moving_span = spans.get("moving")
    exposed_span = spans.get("exposed")

    moving_text = md[moving_span[0]:moving_span[1]] if moving_span else ""
    exposed_text = md[exposed_span[0]:exposed_span[1]] if exposed_span else ""

    moving_ids = _extract_cited_ids(moving_text)
    exposed_ids = _extract_cited_ids(exposed_text)
    overlap = sorted(set(moving_ids) & set(exposed_ids))

    all_cited = set(moving_ids) | set(exposed_ids) | set(_extract_cited_ids(md))
    unknown_cited = sorted(i for i in all_cited if i not in valid_ids)

    # BLOCKER 4: fail CLOSED. If either required cited section cannot be located,
    # the disjointness guard cannot run; we must NOT ship an unenforced brief.
    # Record which sections were found so stage_brief can fail the run.
    sections_found = {"moving": bool(moving_span), "exposed": bool(exposed_span)}

    record = {
        "moving_cited_ids_before": sorted(set(moving_ids)),
        "exposed_cited_ids_before": sorted(set(exposed_ids)),
        "overlap_ids": overlap,
        "stripped_from_moving": [],
        "dropped_moving_lines": [],
        "unknown_cited_ids": unknown_cited,
        "sections_found": sections_found,
        "enforcement_parseable": sections_found["moving"] and sections_found["exposed"],
        "rewritten": False,
    }

    if not overlap or not moving_span:
        # nothing to resolve (no overlap) or moving section unparseable. The
        # unparseable case is surfaced via enforcement_parseable=False and is
        # failed CLOSED by stage_brief; the no-overlap case is genuinely clean.
        return md, record

    # ADVERSE WINS: strip every overlapping id from the moving section only.
    new_moving = moving_text
    dropped_lines = []
    out_lines = []
    for line in new_moving.split("\n"):
        cited = set(_extract_cited_ids(line))
        bad = cited & set(overlap)
        if not bad:
            out_lines.append(line)
            continue
        # remove each bad id (and tidy the citation punctuation around it)
        fixed = line
        for bid in bad:
            # drop "bid" plus an adjacent separator (comma OR semicolon) inside a
            # citation group, then the bare id if it stood alone.
            fixed = re.sub(r"\s*[,;]\s*" + re.escape(bid) + r"\b", "", fixed)
            fixed = re.sub(r"\b" + re.escape(bid) + r"\s*[,;]\s*", "", fixed)
            fixed = re.sub(r"[\(\[]\s*" + re.escape(bid) + r"\s*[\)\]]", "", fixed)
            fixed = re.sub(r"\b" + re.escape(bid) + r"\b", "", fixed)
        # NICE-TO-HAVE 7: after stripping, remove EMPTY bracket/paren citation
        # artifacts of BOTH kinds ( () and [] ) and normalize dangling separators,
        # so a mixed-citation line that lost one id never ships a bare "()"/"[]" or
        # a stray leading comma. This runs before deciding whether the line still
        # has a valid citation.
        fixed = re.sub(r"\(\s*\)", "", fixed)        # empty ()
        fixed = re.sub(r"\[\s*\]", "", fixed)        # empty []
        fixed = re.sub(r"\(\s*[,;]\s*", "(", fixed)  # "( , ev_x" -> "(ev_x"
        fixed = re.sub(r"\s*[,;]\s*\)", ")", fixed)  # "ev_x , )" -> "ev_x)"
        fixed = re.sub(r"\[\s*[,;]\s*", "[", fixed)
        fixed = re.sub(r"\s*[,;]\s*\]", "]", fixed)
        fixed = re.sub(r"[,;]\s*[,;]", ",", fixed)   # collapse doubled separators
        fixed = re.sub(r"[ \t]{2,}", " ", fixed).rstrip()
        record["stripped_from_moving"].extend(sorted(bad))
        # SHOULD-FIX 6: a factual line is only allowed to stay if it still carries
        # >=1 valid citation. If stripping removed ALL of its citations, drop the
        # whole line, PROSE INCLUDED (not just bullets). An uncited factual claim
        # in the moving section is exactly the leak we are closing: a claim that
        # kept its words but lost the adverse receipt that disqualified it.
        had_citations = bool(set(_extract_cited_ids(line)))
        now_has = bool(set(_extract_cited_ids(fixed)))
        if had_citations and not now_has:
            dropped_lines.append(line.strip())
            continue
        out_lines.append(fixed)

    new_moving = "\n".join(out_lines)
    record["stripped_from_moving"] = sorted(set(record["stripped_from_moving"]))
    record["dropped_moving_lines"] = dropped_lines
    record["rewritten"] = True

    md2 = md[:moving_span[0]] + new_moving + md[moving_span[1]:]
    return md2, record


# headers of the two market-assertion sections (mirror the validator).
_GP_MOVING_RE = re.compile(
    r"^#{1,6}\s*where the category(?:'|’)?s?(?:\s+is)? moving\b.*$",
    re.IGNORECASE | re.MULTILINE)
_GP_EXPOSED_RE = re.compile(
    r"^#{1,6}\s*where (?:it(?:'|’)?s?(?:\s+is)?|competitors are|"
    r"the category(?:'|’)?s?(?:\s+is)?) exposed\b.*$",
    re.IGNORECASE | re.MULTILINE)
_GP_ANY_HEADER_RE = re.compile(r"^#{1,6}\s", re.MULTILINE)
_GP_GROUNDING_SYSTEM = (
    "You are a strict grounding judge for a market-research brief. You are given "
    "ONE factual claim and the EXACT verbatim quotes it cites. Decide whether the "
    "quotes SUPPORT the claim. Reply with a single JSON object: "
    '{"verdict": "supported" | "unsupported" | "contradicted", "reason": "<=20 words"}. '
    "supported = the quotes plainly back the claim. unsupported = the quotes do not "
    "establish the claim (off-topic, too weak, or about something else). contradicted "
    "= the quotes say the OPPOSITE of the claim. Judge only against the given quotes, "
    "not outside knowledge. Be conservative: when the quotes clearly back the claim, "
    "say supported."
)


def _grounding_pass(md: str, cards_by_id: dict) -> tuple[str, dict]:
    """BLOCKER 1(c): HEURISTIC, NON-DETERMINISTIC best-effort grounding check.

    For each factual claim line in the moving/exposed sections, gather the
    verbatims of the ev ids it cites and ask an LLM whether those verbatims
    support the claim. This is explicitly NOT a deterministic gate:
      * with no OpenAI key (or on any API error) it degrades to a logged no-op;
      * 'unsupported' verdicts are SURFACED (returned in ungrounded_claims) but
        never hard-fail the run;
      * only a confident 'contradicted' verdict relabels the line, prefixing it
        with '[agent read, unverified]' so the brief stops asserting it as fact.
    Returns (possibly_rewritten_md, {'ungrounded_claims': [...], 'meta': {...}}).
    """
    out = {"ungrounded_claims": [], "meta": {"ran": False, "n_claims": 0,
                                             "n_relabeled": 0, "heuristic": True,
                                             "note": ""}}
    if not openai_key():
        out["meta"]["note"] = "no OPENAI_API_KEY; grounding pass skipped"
        return md, out

    # collect factual claim lines from the two market-assertion sections
    sections = []
    for hit in (_GP_MOVING_RE.search(md), _GP_EXPOSED_RE.search(md)):
        if not hit:
            continue
        nxt = _GP_ANY_HEADER_RE.search(md, hit.end())
        sections.append((hit.end(), nxt.start() if nxt else len(md)))

    claims = []  # (line_text, [ev_ids])
    for start, end in sections:
        for raw in md[start:end].splitlines():
            ln = raw.strip()
            if not ln or ln.startswith("#"):
                continue
            ids = re.findall(r"\bev_\d{3,}\b", ln)
            ids = [e for e in ids if e in cards_by_id]
            if not ids:
                continue  # unanchored lines are the validator's job, not this one
            claims.append((ln, ids))

    if not claims:
        out["meta"]["note"] = "no anchored factual claims to judge"
        return md, out

    out["meta"]["ran"] = True
    out["meta"]["n_claims"] = len(claims)
    relabel_map = {}
    for ln, ids in claims:
        quotes = "\n".join(f"- ({e}) \"{cards_by_id[e].get('verbatim','')[:300]}\""
                           for e in ids)
        try:
            resp = openai_chat(
                [{"role": "system", "content": _GP_GROUNDING_SYSTEM},
                 {"role": "user", "content":
                  f"CLAIM: {ln}\n\nCITED VERBATIMS:\n{quotes}"}],
                json_mode=True, max_tokens=120, temperature=0.0,
            )
            verdict_obj = json.loads(resp)
            verdict = str(verdict_obj.get("verdict", "")).lower().strip()
            reason = str(verdict_obj.get("reason", ""))[:160]
        except Exception as e:  # heuristic: any failure -> skip this claim, never fail
            out["meta"]["note"] = f"partial: judge error on a claim ({e})"
            continue
        if verdict in ("unsupported", "contradicted"):
            out["ungrounded_claims"].append(
                {"claim": ln, "cited_ids": ids, "verdict": verdict, "reason": reason})
            if verdict == "contradicted":
                relabel_map[ln] = ln  # marked below
    # relabel contradicted lines in place (drop/relabel; we relabel to preserve the receipt)
    if relabel_map:
        new_lines = []
        for raw in md.splitlines():
            s = raw.strip()
            if s in relabel_map and not s.startswith("["):
                indent = raw[:len(raw) - len(raw.lstrip())]
                body = re.sub(r"^([-*]\s*)", r"\1[agent read, unverified] ", s)
                if body == s:  # no bullet marker
                    body = "[agent read, unverified] " + s
                new_lines.append(indent + body)
                out["meta"]["n_relabeled"] += 1
            else:
                new_lines.append(raw)
        md = "\n".join(new_lines)
    return md, out


def _render_deterministic_core(brand: str, allowed_moving: dict, exposed_ids: set,
                               counter: list, cards_by_id: dict) -> str:
    """Render the two REQUIRED brief sections (moving / exposed) deterministically
    from the code-computed allow-lists, used when the LLM brief-writer is
    unavailable. Cites only real ids; makes no market-quote claims it cannot
    anchor. This keeps the brief shippable (and the disjointness enforcer
    parseable) so the stage-map sections still deliver mature-brand value with no
    OpenAI key. Every line cites real evidence ids inline."""
    out = [f"_the one-line read: see the stage map below. the LLM brief-writer was "
           f"unavailable, so this brief is the deterministic stage map plus the "
           f"code-computed moving/exposed allow-lists. every id is a real card._",
           ""]
    out.append("## where the category is moving")
    out.append("")
    if allowed_moving:
        out.append("_diffusing / leading-edge signals, with the real converting "
                   "customer language behind each (verbatim quoted from the cited "
                   "card):_")
        for ck, ids in list(allowed_moving.items())[:12]:
            real = [e for e in ids if e in cards_by_id][:4]
            if not real:
                continue
            # surface the actual market verbatim so the operator sees the
            # converting language, not just an id. quote ONLY the raw verbatim.
            vb = (cards_by_id[real[0]].get("verbatim") or "").strip().replace("\n", " ")
            vb = (vb[:160] + "...") if len(vb) > 160 else vb
            quote = f' "{vb}"' if vb else ""
            out.append(f"- **{ck}**:{quote} ({', '.join(real)}).")
    else:
        out.append("_no signal cleared the moving allow-list (all counter/adverse or "
                   "search-settled). the value here is the stage map below._")
    out.append("")
    out.append("## where it's exposed")
    out.append("")
    rendered = False
    for c in counter:
        ids = [e for e in (c.get("opposing_echo_ids") or c.get("negative_evidence_ids") or [])
               if e in exposed_ids and e in cards_by_id][:4]
        label = c.get("concept_key") or c.get("object") or "objection"
        if ids:
            out.append(f"- **{label}**: the market actively contradicts this angle "
                       f"({', '.join(ids)}).")
            rendered = True
    if not rendered:
        # still emit at least the raw exposed ids so the section is non-empty and
        # anchored when the guard produced bare exposed ids without frame grouping.
        bare = [e for e in sorted(exposed_ids) if e in cards_by_id][:6]
        if bare:
            out.append(f"- live objections / counter-narratives in the pool "
                       f"({', '.join(bare)}).")
        else:
            out.append("- _no adverse/counter evidence isolated in this pull._")
    out.append("")
    return "\n".join(out)


# Headers of the deterministic positive (moving-family) stage sections. Any id
# cited in these may NOT also be cited in the exposed section: adverse wins.
_POSITIVE_STAGE_HEADERS = (
    "the stage map", "ride now", "the battleground", "fading",
    "saturated angles to avoid", "frontrun",
)
_POSITIVE_STAGE_RE = re.compile(
    r"^#{1,6}\s*(?:" + "|".join(re.escape(h) for h in _POSITIVE_STAGE_HEADERS) + r")\b.*$",
    re.IGNORECASE | re.MULTILINE)


def _inject_stage_map(md: str, run_dir: str, signals: list, cards: list,
                      exposed_ids: set, cards_by_id: dict, valid_ids: set,
                      guard: dict) -> tuple[str, dict]:
    """Build the deterministic stage-map + mature-brand intelligence and splice it
    into the brief. Returns (new_md, integrity_record).

    Placement:
      * the exposure-velocity (freshest-first) bullets are appended to the END of
        the 'where it's exposed' section, so they are exposed-side evidence the
        disjointness enforcer already governs.
      * the positive stage sections (stage map / ride now / battleground / fading
        / saturated angles / frontrun) are appended AFTER the existing brief body
        but BEFORE 'run this week' if present, else at the end.

    DISJOINTNESS EXTENSION (extends, does not bypass, the integrity enforcer): any
    evidence id cited in the positive stage sections that ALSO appears in the
    exposed section is stripped from the positive side (adverse wins), mirroring
    the moving/exposed rule. Anchoring is preserved: cited ids are real cards by
    construction (the renderer filters to cards_by_id)."""
    try:
        from frontrun_core import stage_map as _sm
    except Exception as e:
        return md, {"ran": False, "note": f"stage_map import failed ({e})"}

    raw_pool = []
    rp = os.path.join(run_dir, "raw-pool.jsonl")
    if os.path.isfile(rp):
        for ln in open(rp, encoding="utf-8"):
            ln = ln.strip()
            if ln:
                try:
                    raw_pool.append(json.loads(ln))
                except Exception:
                    pass

    # objection signals = counter/adverse concept_keys (so exposure velocity can
    # name WHICH objection is accelerating).
    objection_signals = [s for s in signals
                         if _is_counter_concept_key(s.get("concept_key", ""))]

    intel = _sm.build_intelligence(
        signals, cards, exposed_ids,
        raw_pool=raw_pool, objection_signals=objection_signals)

    # 1. splice exposure-velocity bullets into the exposed section.
    ev_lines = _sm.render_exposure_velocity_lines(intel, cards_by_id)
    spans = _split_brief_sections(md)
    if ev_lines and spans.get("exposed"):
        s0, s1 = spans["exposed"]
        block = "\n" + "\n".join(ev_lines) + "\n"
        md = md[:s1].rstrip("\n") + "\n" + block + md[s1:]

    # 2. render + append the positive stage sections.
    stage_md = _sm.render_stage_sections(intel, cards_by_id, exposed_ids=exposed_ids)
    run_hit = _RUN_RE.search(md)
    if run_hit:
        md = md[:run_hit.start()].rstrip("\n") + "\n\n" + stage_md.rstrip("\n") + "\n\n" + md[run_hit.start():]
    else:
        md = md.rstrip("\n") + "\n\n" + stage_md.rstrip("\n") + "\n"

    # 3. DISJOINTNESS EXTENSION: adverse (exposed) wins over the positive stage
    #    sections too. Strip any exposed id cited inside a positive stage section.
    exposed_now = set(_collect_exposed_cited_ids(md))
    md, stripped = _strip_exposed_from_positive_stages(md, exposed_now)

    # 4. anchoring audit on the stage block: list any cited id absent from cards.
    stage_text = "\n".join(
        _section_bodies(md, _POSITIVE_STAGE_RE))
    stage_cited = set(_extract_cited_ids(stage_text))
    unknown = sorted(i for i in stage_cited if i not in valid_ids)

    return md, {
        "ran": True,
        "intel": intel,  # shared with the report renderer (same gated data)
        "move_counts": intel.get("move_counts", {}),
        "risers": [r["concept_key"] for r in intel["risers_faders"]["risers"]],
        "faders": [r["concept_key"] for r in intel["risers_faders"]["faders"]],
        "risers_faders_note": intel["risers_faders"]["note"],
        "saturation_note": intel["saturation"]["note"],
        "saturation_degraded": intel["saturation"]["degraded"],
        "saturated_angles": [a["concept_key"] for a in intel["saturation"]["angles"]
                             if a.get("saturated")],
        "exposure_velocity_note": intel["exposure_velocity"]["note"],
        "exposure_velocity_degraded": intel["exposure_velocity"]["degraded"],
        "exposure_direction": intel["exposure_velocity"]["direction"],
        "demand_sizing_note": intel["demand_sizing"]["note"],
        "stage_cited_ids": sorted(stage_cited),
        "stripped_exposed_from_positive": stripped,
        "unknown_cited_in_stage": unknown,
    }


def _collect_exposed_cited_ids(md: str) -> list:
    """All ev ids cited inside the 'where it's exposed' section (now including the
    spliced exposure-velocity bullets).

    IMPORTANT: bound the section at the NEXT markdown header. The brief's exposed
    span from _split_brief_sections ends at 'run this week' or EOF; when the LLM
    brief is unavailable there is no 'run this week', so that span would run to EOF
    and swallow the whole deterministic stage map below it. We re-clip to the next
    header of any level so the stage-map sections are NOT misread as exposed."""
    spans = _split_brief_sections(md)
    if not spans.get("exposed"):
        return []
    s0, s1 = spans["exposed"]
    nxt = re.compile(r"^#{1,6}\s", re.MULTILINE).search(md, s0)
    if nxt and nxt.start() < s1:
        s1 = nxt.start()
    return _extract_cited_ids(md[s0:s1])


def _section_bodies(md: str, header_re: re.Pattern) -> list:
    """Return the body text of every section whose header matches header_re, up to
    the next markdown header of any level."""
    bodies = []
    any_header = re.compile(r"^#{1,6}\s", re.MULTILINE)
    for hit in header_re.finditer(md):
        nxt = any_header.search(md, hit.end())
        bodies.append(md[hit.end(): nxt.start() if nxt else len(md)])
    return bodies


def _strip_exposed_from_positive_stages(md: str, exposed_ids: set) -> tuple[str, list]:
    """Adverse wins: strip any exposed id cited inside a positive stage section.
    Mirrors _enforce_disjoint_brief's id-stripping on the positive stage sections
    so a card that is adverse can never be presented as a positive stage signal.
    Returns (new_md, stripped_ids)."""
    if not exposed_ids:
        return md, []
    any_header = re.compile(r"^#{1,6}\s", re.MULTILINE)
    # collect (start, end) spans of positive stage sections, last-first so edits
    # don't shift earlier offsets.
    spans = []
    for hit in _POSITIVE_STAGE_RE.finditer(md):
        nxt = any_header.search(md, hit.end())
        spans.append((hit.end(), nxt.start() if nxt else len(md)))
    stripped = set()
    for s0, s1 in sorted(spans, reverse=True):
        body = md[s0:s1]
        bad = set(_extract_cited_ids(body)) & exposed_ids
        if not bad:
            continue
        fixed = body
        for bid in bad:
            fixed = re.sub(r"\s*[,;]\s*" + re.escape(bid) + r"\b", "", fixed)
            fixed = re.sub(r"\b" + re.escape(bid) + r"\s*[,;]\s*", "", fixed)
            fixed = re.sub(r"[\(\[]\s*" + re.escape(bid) + r"\s*[\)\]]", "", fixed)
            fixed = re.sub(r"\b" + re.escape(bid) + r"\b", "", fixed)
        fixed = re.sub(r"\(\s*\)", "", fixed)
        fixed = re.sub(r"\[\s*\]", "", fixed)
        fixed = re.sub(r"\(\s*[,;]\s*", "(", fixed)
        fixed = re.sub(r"\s*[,;]\s*\)", ")", fixed)
        fixed = re.sub(r"[ \t]{2,}", " ", fixed)
        stripped |= bad
        md = md[:s0] + fixed + md[s1:]
    return md, sorted(stripped)


# --------------------------------------------------------------------------- #
# FIX 1: banned-phrase / no-exclamation enforcement on the brief's GENERATED copy
# --------------------------------------------------------------------------- #
# The kit forbids vendor slop ("unlock", "leverage", "supercharge", ...) and
# exclamation points in shipped copy. The BRIEF_SYSTEM prompt now states the rule,
# but a prompt is not a guarantee: the LLM produced 'Unlock Superior Sleep: ...!'
# in the live demo. This deterministic post-process is the load-bearing fix. It
# runs AFTER the LLM writes (and after the em-dash scrub) and BEFORE the brief is
# enforced/written, so the shipped artifact is always clean.
#
# Canonical source of the banned list is scripts/validate_run.py BANNED_PHRASES
# (the kit's rules). Mirrored here so run.py needs no import of scripts/. Keep in
# sync if the validator's list changes.
BRIEF_BANNED_PHRASES = [
    "actionable insights", "single source of truth", "busy founders want efficiency",
    "customers value authenticity", "seamless", "robust", "synergy", "elevate",
    "unlock", "leverage", "supercharge", "game-changer", "next-gen", "best-in-class",
]

# A deterministic, voice-preserving rewrite for each banned word so a stripped
# headline still reads as a sentence. We REMOVE the banned word (the safest
# anti-overclaim move) and tidy the surrounding whitespace/punctuation. We do NOT
# invent a louder replacement (that would just smuggle in new hype).
_BANNED_DROP_RE = {
    p: re.compile(r"(?<![A-Za-z])" + re.escape(p) + r"(?![A-Za-z])", re.IGNORECASE)
    for p in BRIEF_BANNED_PHRASES
}


def _clean_generated_copy(md: str, verbatim_by_id: dict | None = None) -> tuple[str, dict]:
    """Deterministically strip exclamation points and banned phrases from the
    brief's GENERATED copy. Returns (cleaned_md, corrections_record).

    This NEVER touches a quoted card verbatim: verbatims are raw-traceable market
    language and stay exact. We scope the cleaner to text OUTSIDE double-quotes,
    so a real customer quote that happens to contain '!' or a banned word is left
    intact (it is evidence, not our copy), while every line of the agent's own
    generated prose/headline is cleaned. The post-process is belt-and-suspenders
    over the prompt rule, so a banned word can never ship in our copy.

    BLOCKER 3: a quoted span is a protected verbatim ONLY when it is followed by an
    (ev_###) citation AND the quoted text is actually contained in that card's
    verbatim (under the same normalization the raw quote-containment check uses).
    A line like `headline: "Unlock your best-in-class sleep engine now!" (ev_001)`
    cites a real id but the card never said that, so it is OUR copy and MUST be
    cleaned. `verbatim_by_id` maps evidence_id -> raw verbatim; when omitted we
    fall back to the id-adjacency rule (no cards to check containment against)."""
    corrections = {"exclamations_removed": 0, "banned_phrases_removed": []}

    # Split on double quotes: odd segments are INSIDE quotes. A quoted span is a
    # protected card verbatim ONLY when it is immediately followed by a (ev_###)
    # citation AND the quoted text is contained in that card's verbatim. A quoted
    # span with NO adjacent ev citation, or one whose text is NOT in the cited
    # card (a hype headline dressed in a real id), is the agent's OWN generated
    # copy and MUST be cleaned.
    parts = md.split('"')
    _ev_id_after = re.compile(r"^\s*\(?\s*(ev_\d{3,})")

    def _scrub(seg: str) -> str:
        nonlocal corrections
        n_bang = seg.count("!")
        if n_bang:
            corrections["exclamations_removed"] += n_bang
            seg = seg.replace("!", ".")
        for phrase, rx in _BANNED_DROP_RE.items():
            if rx.search(seg):
                corrections["banned_phrases_removed"].append(phrase)
                seg = rx.sub("", seg)
        return seg

    def _protected(quoted: str, following: str) -> bool:
        m = _ev_id_after.match(following)
        if not m:
            return False
        if verbatim_by_id is None:
            return True  # no cards -> id-adjacency is the best signal available
        verbatim = verbatim_by_id.get(m.group(1))
        if verbatim is None:
            return False  # cites an id with no card -> our copy, scan it
        return _norm_quote(quoted) in _norm_quote(verbatim)

    for i in range(len(parts)):
        if i % 2 == 1:
            # inside a quoted span. protect it ONLY if it is a real, contained
            # card verbatim (cited id + quote actually in that card's verbatim).
            following = parts[i + 1] if i + 1 < len(parts) else ""
            if _protected(parts[i], following):
                continue  # real verbatim -- never alter market language
            parts[i] = _scrub(parts[i])
        else:
            parts[i] = _scrub(parts[i])
    cleaned = '"'.join(parts)

    # tidy artifacts the drops can leave behind in OUR copy only (whitespace,
    # doubled punctuation, a stray leading colon/space). Conservative: collapse
    # runs of spaces, fix " ." / " ," / " :", and de-dupe a doubled period.
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r"\s+([.,:;!?])", r"\1", cleaned)
    cleaned = re.sub(r"\.\.(?=\s|$)", ".", cleaned)        # ".." -> "." (not "...")
    cleaned = re.sub(r":\s*\.", ".", cleaned)              # dangling ": ." after a drop
    cleaned = re.sub(r"[ \t]+\n", "\n", cleaned)
    corrections["banned_phrases_removed"] = sorted(set(corrections["banned_phrases_removed"]))
    corrections["any"] = bool(corrections["exclamations_removed"]
                              or corrections["banned_phrases_removed"])
    return cleaned, corrections


def stage_brief(run_dir: str, brand: str, gap_data: dict, cards: list, guard: dict) -> dict:
    signals = gap_data.get("signals", [])
    if not signals:
        return {"ok": False, "note": "no signals to brief on"}
    cards_by_id = {c["evidence_id"]: c for c in cards}
    valid_ids = set(cards_by_id)

    # ---- pre-compute the EXPOSED allow-list (adverse / counter ids) -------- #
    exposed_ids = _compute_exposed_ids(run_dir, guard, cards_by_id, signals)

    # ---- MOVE 3: search-gate decisions per signal -------------------------- #
    # Each signal was enriched in stage_gap with a search trajectory + gate
    # decision. A signal whose search demand is mature/declining (do_not_use_yet)
    # must NEVER be presented as the frontrun call / "ahead of the market". It may
    # still be cited as the SETTLED/established state. We collect:
    #   * search_blocked_keys: concept_keys the gate forbids any early framing for.
    #   * search_class_by_key: the trajectory class, passed to the writer so it can
    #     describe a mature term as the settled war, not the leading edge.
    search_blocked_keys = set()
    search_class_by_key = {}
    for s in signals:
        ck = s.get("concept_key", "")
        gd = s.get("gate_decision") or {}
        search_class_by_key[ck] = s.get("search_classification", "unknown")
        if gd.get("do_not_use_yet"):
            search_blocked_keys.add(ck)

    # ---- pre-compute per-signal MOVING allow-lists, scrubbed of exposed ids #
    # Ground "where the category is moving" in the gated frames' ACTUAL post-gate
    # member ids per signal, minus anything that belongs in exposed. This is what
    # stops the brief LLM from free-associating adverse ids back into a positive
    # frame: it may only cite a signal's own members, and never an exposed id.
    # MOVE 3: a search-blocked signal (mature/declining demand) is ALSO excluded
    # from the moving allow-list, so its ids can never be cited as "ahead of the
    # market". Its raw verbatims stay available (the brief may cite it as the
    # settled state in prose), but it earns no leading-edge framing.
    allowed_moving: dict[str, list] = {}
    for s in signals:
        ck = s.get("concept_key", "")
        if _is_counter_concept_key(ck):
            continue  # counter signals are not "moving" claims
        if ck in search_blocked_keys:
            continue  # mature/declining search -> not a "frontrun / ahead" claim
        members = list(dict.fromkeys(
            (s.get("creator_evidence_ids") or []) + (s.get("user_evidence_ids") or [])
        ))
        clean = [e for e in members if e in valid_ids and e not in exposed_ids]
        if clean:
            allowed_moving[ck] = clean

    # top cards: pull verbatims, restricted to ids that survive into an allow-list
    citeable = set(exposed_ids)
    for ids in allowed_moving.values():
        citeable.update(ids)
    seen, top_cards = set(), []
    for eid in (list(exposed_ids) + [e for ids in allowed_moving.values() for e in ids]):
        if eid in seen or eid not in cards_by_id:
            continue
        seen.add(eid)
        c = cards_by_id[eid]
        # BLOCKER 1(b): the RECEIPT is the raw-contained `verbatim` only. The
        # card's `tension` is the agent's synthesized read, not a market quote, so
        # it is passed under an explicitly labeled `agent_read` key (never as
        # quotable market language) and the prompt forbids quoting it.
        top_cards.append({"evidence_id": eid, "voice_layer": c.get("voice_layer"),
                          "verbatim": c["verbatim"][:400], "theme": c.get("theme"),
                          "agent_read": c.get("tension"),
                          "section": "exposed" if eid in exposed_ids else "moving"})

    counter = []
    for fr in (guard or {}).get("frame_polarity_reports", []):
        if fr.get("opposing_echo_ids"):
            counter.append({
                "concept_key": fr["concept_key"], "frame": fr.get("frame"),
                "opposing_echo_ids": [e for e in fr["opposing_echo_ids"] if e in exposed_ids],
                "opposing_verbatims": [
                    {"evidence_id": e, "verbatim": cards_by_id[e]["verbatim"][:300]}
                    for e in fr["opposing_echo_ids"] if e in cards_by_id
                ],
            })
    for coll in (guard or {}).get("object_collisions", []):
        counter.append({
            "object": coll.get("object"), "note": coll.get("note"),
            "negative_evidence_ids": [e for e in coll.get("negative_evidence_ids", [])
                                      if e in exposed_ids],
            "negative_verbatims": [
                {"evidence_id": e, "verbatim": cards_by_id[e]["verbatim"][:300]}
                for e in coll.get("negative_evidence_ids", []) if e in cards_by_id
            ],
        })

    payload = {
        "brand": brand,
        # BLOCKER 1(b)/(d): a movement signal carries its anchored evidence id
        # sets (creator_/user_evidence_ids) as the attribution path. The `frame`
        # label and the `why_leading_edge` sentence are LLM/agent-generated
        # SYNTHESIS, not market quotes, so they are passed under explicitly
        # labeled `agent_frame_label` / `agent_read` keys. The prompt instructs
        # the writer to quote ONLY verbatims (via top_cards) and to treat these
        # as the agent's read, never as a market quote.
        "movement_signals": [
            {
                "concept_key": s["concept_key"],
                "classification": s["classification"],
                # MOVE 3: the gated classification is the one the brief must
                # respect. A search-mature/declining term reads "established" here
                # even if voice said leading_edge/diffusing.
                "gated_classification": s.get("gated_classification", s["classification"]),
                "search_classification": s.get("search_classification", "unknown"),
                "early_claim_allowed": (s.get("gate_decision") or {}).get("early_claim_allowed", False),
                "movement_score": s["movement_score"],
                "creator_evidence_ids": s["creator_evidence_ids"],
                "user_evidence_ids": s["user_evidence_ids"],
                "agent_frame_label": s.get("frame"),
                "agent_read": s.get("why_leading_edge"),
            }
            for s in signals[:10]
            if not _is_counter_concept_key(s.get("concept_key", ""))
        ],
        "ALLOWED_MOVING_IDS": allowed_moving,
        "ALLOWED_EXPOSED_IDS": sorted(exposed_ids),
        # MOVE 3: concept_keys whose SEARCH demand is mature/declining. The writer
        # may cite these ONLY as the settled/established state, NEVER as the
        # frontrun call or "ahead of the market". They carry no ALLOWED_MOVING_IDS.
        "SEARCH_SETTLED_KEYS": sorted(search_blocked_keys),
        "SEARCH_CLASS_BY_KEY": search_class_by_key,
        "top_cards": top_cards[:16],
        "counter_narratives": counter,
    }
    llm_ok = True
    llm_note = ""
    try:
        md = openai_chat(
            [{"role": "system", "content": BRIEF_SYSTEM},
             {"role": "user", "content":
              f"brand: {brand}\n\nhere is the gated, guard-filtered evidence. cite "
              f"ONLY from ALLOWED_MOVING_IDS (per signal) and ALLOWED_EXPOSED_IDS, "
              f"and never the same id in both sections:\n\n"
              + json.dumps(payload, ensure_ascii=False)}],
            json_mode=False, max_tokens=2200, temperature=0.4,
        )
    except Exception as e:
        # STAGE-MAP value does NOT depend on the LLM. When the brief-writer is
        # unavailable (no OpenAI key, API error) we still ship the deterministic
        # stage map + mature-brand intelligence, which is the whole point for a
        # mature brand. We render a minimal, fully-anchored scaffold for the two
        # required (moving/exposed) sections from the allow-lists in code, then the
        # deterministic stage sections below carry the real operator value.
        llm_ok = False
        llm_note = f"brief openai unavailable ({e}); rendered deterministic stage-map brief"
        md = _render_deterministic_core(brand, allowed_moving, exposed_ids, counter, cards_by_id)
        log(f"  ! {llm_note}")

    md = md.replace("—", ", ").replace("–", "-")  # belt-and-suspenders: kill em/en dashes

    # ---- FIX 1: BANNED-PHRASE / NO-EXCLAMATION CLEAN ON GENERATED COPY ------ #
    # The kit forbids vendor slop ("unlock", "leverage", ...) and exclamation
    # points in shipped copy. The prompt states the rule; this deterministic pass
    # GUARANTEES it. Scoped to OUR generated copy (never a quoted card verbatim).
    # Any correction is logged to brief-integrity.json so the cleanup is auditable.
    md, copy_corrections = _clean_generated_copy(
        md, {eid: c.get("verbatim", "") for eid, c in cards_by_id.items()})
    if copy_corrections["any"]:
        log(f"  brief-copy clean: removed {copy_corrections['exclamations_removed']} "
            f"exclamation(s); dropped banned phrase(s): "
            f"{copy_corrections['banned_phrases_removed']}")

    # ---- DETERMINISTIC DISJOINTNESS ENFORCEMENT (runs every time) ---------- #
    # The durable guarantee, independent of the LLM. Adverse/exposed wins on any
    # overlap; the moving section is rewritten. Logged to brief-integrity.json.
    md, integrity = _enforce_disjoint_brief(md, exposed_ids, valid_ids)
    integrity["generated_copy_corrections"] = copy_corrections
    integrity["allowed_moving_ids"] = allowed_moving
    integrity["allowed_exposed_ids"] = sorted(exposed_ids)
    # MOVE 3: record the search-trajectory gate decisions so the brief's integrity
    # record shows which terms were blocked from early/frontrun framing and why.
    integrity["search_gate"] = {
        "settled_keys": sorted(search_blocked_keys),
        "search_class_by_key": search_class_by_key,
        "summary": (gap_data.get("search_gate") or {}),
    }

    # ---- BLOCKER 1(c): BEST-EFFORT GROUNDING PASS (HEURISTIC, NOT A GATE) ----- #
    # For each factual claim line + the verbatims it cites, an LLM judges whether
    # the verbatim(s) SUPPORT the claim. This is a non-deterministic heuristic: it
    # degrades to a no-op with no OpenAI key, and it NEVER hard-fails the run. Its
    # only job is to SURFACE claims a real quote does not support (recorded under
    # integrity['ungrounded_claims']) and, when the judge is confident a claim is
    # CONTRADICTED, to relabel that line as a clearly-marked agent read so the
    # brief stops asserting it as fact. The deterministic guarantees (anchoring,
    # disjointness, citation resolution) remain the load-bearing checks.
    md, grounding = _grounding_pass(md, cards_by_id)
    integrity["ungrounded_claims"] = grounding["ungrounded_claims"]
    integrity["grounding_pass"] = grounding["meta"]

    # ---- CATEGORY STAGE-MAP + MATURE-BRAND INTELLIGENCE (deterministic) ------ #
    # The broad-value layer for a mature brand. Built entirely in code from the
    # gated signals, the evidence cards, and the deterministic exposed-id set, so
    # every number is a real distinct-advertiser COUNT, a real captured_at
    # TIMESTAMP BIN, or a real DataForSEO STAGE/metric -- never a fabrication.
    # Rendered as stage-appropriate sections that always ship (even with no LLM
    # brief / no DataForSEO key, which just degrades the relevant section with an
    # explicit note). The exposure-velocity ordering is spliced INTO the exposed
    # section so the disjointness enforcer treats it as exposed-side evidence.
    md, stage_integrity = _inject_stage_map(
        md, run_dir, signals, cards, exposed_ids, cards_by_id, valid_ids, guard)
    # The deterministic stage-map intelligence is shared with the report renderer
    # so the HTML + visuals are built from the SAME gated numbers as the markdown,
    # never by re-parsing it. Pop it off the integrity record (it is not part of the
    # audit log and would bloat brief-integrity.json).
    _stage_intel = stage_integrity.pop("intel", None)
    integrity["stage_map"] = stage_integrity

    header = (f"# frontrun brief: {brand}\n\n"
              f"_generated {_dt.date.today().isoformat()} by run.py. "
              f"every claim cites an evidence id traceable to 02-evidence-cards.json. "
              f"the stage map + mature-brand signals are computed deterministically "
              f"in code (real ad counts, timestamp bins, search stages); no "
              f"fabricated velocity/saturation/lead numbers._\n\n")
    path = os.path.join(run_dir, "executive-brief.md")
    open(path, "w", encoding="utf-8").write(header + md.strip() + "\n")

    # final assertions on the written file
    final_moving = _split_brief_sections(md)
    fm = md[final_moving["moving"][0]:final_moving["moving"][1]] if "moving" in final_moving else ""
    fe = md[final_moving["exposed"][0]:final_moving["exposed"][1]] if "exposed" in final_moving else ""
    final_overlap = sorted(set(_extract_cited_ids(fm)) & set(_extract_cited_ids(fe)))
    integrity["final_overlap_ids"] = final_overlap
    integrity["final_unknown_cited_ids"] = sorted(
        i for i in set(_extract_cited_ids(md)) if i not in valid_ids
    )
    # STAGE-MAP disjointness assertion: no positive stage section may cite an id
    # that also appears in the exposed section (adverse wins, extended to the new
    # sections). Computed on the FINAL written md so it covers the spliced
    # exposure-velocity ids too.
    fe_ids = set(_collect_exposed_cited_ids(md))
    fstage_ids = set(_extract_cited_ids("\n".join(_section_bodies(md, _POSITIVE_STAGE_RE))))
    stage_overlap = sorted(fstage_ids & fe_ids)
    integrity["final_stage_exposed_overlap_ids"] = stage_overlap
    integrity["llm_brief"] = {"ok": llm_ok, "note": llm_note}
    json.dump(integrity, open(os.path.join(run_dir, "brief-integrity.json"), "w",
                              encoding="utf-8"), indent=2, ensure_ascii=False)

    if final_overlap:
        log(f"  ! brief-integrity: overlap STILL present after enforcement: {final_overlap}")
    if integrity["final_unknown_cited_ids"]:
        log(f"  ! brief-integrity: cited ids absent from cards: {integrity['final_unknown_cited_ids']}")
    gmeta = integrity.get("grounding_pass", {})
    if not gmeta.get("ran"):
        log(f"  grounding pass: SKIPPED ({gmeta.get('note')}) "
            f"[heuristic, non-deterministic; not a gate]")
    else:
        ug = integrity.get("ungrounded_claims") or []
        log(f"  grounding pass (HEURISTIC, not a gate): judged {gmeta.get('n_claims')} "
            f"claim(s), {len(ug)} flagged unsupported, "
            f"{gmeta.get('n_relabeled')} relabeled as agent read")
        for u in ug:
            log(f"    ! ungrounded: {u.get('verdict')}: {u.get('claim','')[:90]}")
    log(f"  wrote {path}")
    log(f"  brief-integrity: overlap_before={integrity['overlap_ids']} "
        f"stripped_from_moving={integrity['stripped_from_moving']} "
        f"dropped_lines={len(integrity['dropped_moving_lines'])} "
        f"final_overlap={final_overlap}")

    # ---- FAIL CLOSED on any unenforceable / contradicting / unsourced brief ---
    failures = []
    # BLOCKER 4: a brief whose required sections could not be parsed was never
    # enforced. Do not ship it.
    if not integrity.get("enforcement_parseable", False):
        failures.append(
            f"disjointness enforcement could not parse required sections "
            f"(found={integrity.get('sections_found')}); brief is unenforced")
    # SHOULD-FIX 5: any cited id absent from the cards is an unsourced claim.
    if integrity["final_unknown_cited_ids"]:
        failures.append(
            f"executive brief cites ids absent from cards: "
            f"{integrity['final_unknown_cited_ids']}")
    # belt: a residual overlap means adverse/moving still contradict.
    if final_overlap:
        failures.append(f"moving/exposed still overlap after enforcement: {final_overlap}")
    # STAGE-MAP: a positive stage section citing an exposed id is the same
    # contradiction, extended to the new sections. Fail closed.
    if stage_overlap:
        failures.append(
            f"positive stage section(s) still cite exposed ids after enforcement: "
            f"{stage_overlap}")

    if failures:
        note = "; ".join(failures)
        log(f"  ! brief stage FAILED: {note}")
        return {"ok": False, "note": note, "brief_path": path,
                "overlap_resolved": integrity["overlap_ids"],
                "final_overlap": final_overlap,
                "unknown_cited": integrity["final_unknown_cited_ids"]}

    # ---- SHARED BRIEF MODEL (for the markdown's twin: HTML + visuals) -------- #
    # Built from the SAME gated `intel` (deterministic stage map) + `signals` (real
    # DataForSEO metrics) the markdown uses for every number/stage/move/count, plus
    # the already gate-enforced prose carried over from the final brief md. The HTML
    # renderer (stage_render) cannot invent a number the markdown does not have.
    brief_model = None
    if _stage_intel is not None:
        try:
            from frontrun_core import report as _report
            brief_model = _report.build_brief_model(
                brand=brand, run_date=_dt.date.today().isoformat(),
                intel=_stage_intel, signals=signals, md=md,
                exposed_ids=exposed_ids, cards_by_id=cards_by_id)
            json.dump(brief_model,
                      open(os.path.join(run_dir, "brief-model.json"), "w",
                           encoding="utf-8"), indent=2, ensure_ascii=False)
        except Exception as e:
            log(f"  ! brief-model build failed (HTML/visuals will be skipped): {e}")
            brief_model = None

    return {"ok": True, "brief_path": path,
            "overlap_resolved": integrity["overlap_ids"],
            "final_overlap": final_overlap,
            "stage_exposed_overlap": stage_overlap,
            "llm_brief_ok": llm_ok,
            "stage_map": integrity.get("stage_map", {}).get("move_counts", {}),
            "note": (llm_note or None),
            "brief_model": brief_model,
            "unknown_cited": integrity["final_unknown_cited_ids"]}


# --------------------------------------------------------------------------- #
def stage_render(run_dir: str, brief: dict) -> dict:
    """RENDER stage: emit the designed executive-brief.html, the social/*.png
    visuals, and (best-effort) executive-brief.pdf/.png from the shared brief
    model. Every number/quote traces to the same gated data the markdown uses.

    Never hard-fails the run: a missing model or a renderer error degrades to a
    logged note. The markdown brief (the load-bearing artifact) is already written
    and validated before this stage runs."""
    model = brief.get("brief_model")
    if not model:
        # rebuild from disk if the in-memory model was unavailable (e.g. stage_brief
        # ran in a context that did not retain it).
        model = _load_json(os.path.join(run_dir, "brief-model.json"))
    if not model:
        note = "no brief model available; skipped HTML + visuals"
        log(f"  ! {note}")
        return {"ok": False, "note": note}
    try:
        from frontrun_core import report as _report
    except Exception as e:
        note = f"frontrun_core.report import failed ({e}); skipped HTML + visuals"
        log(f"  ! {note}")
        return {"ok": False, "note": note}
    try:
        produced = _report.render_run(model, run_dir, log=log)
    except Exception as e:
        note = f"report render failed ({e})"
        log(f"  ! {note}")
        return {"ok": False, "note": note}
    return {
        "ok": True,
        "html": produced.get("html"),
        "social": sorted(os.path.basename(p) for p in produced.get("social", {}).values()),
        "pdf": produced.get("pdf"),
        "png": produced.get("png"),
    }


# --------------------------------------------------------------------------- #
def _load_json(path: str):
    try:
        return json.load(open(path, encoding="utf-8"))
    except Exception:
        return None


def _resolve_brand(run_dir: str, url: str | None, query: str | None) -> str:
    t = _load_json(os.path.join(run_dir, "_collected", "target.json"))
    if t and t.get("brand"):
        return t["brand"]
    if url:
        return re.sub(r"^www\.", "", re.sub(r"^https?://", "", url).split("/")[0])
    return query or "unknown"


# --------------------------------------------------------------------------- #
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Frontrun top-level orchestrator: URL in, brief out.")
    ap.add_argument("--url")
    ap.add_argument("--query")
    ap.add_argument("--out", required=True)
    ap.add_argument("--limit", type=int, default=6)
    args = ap.parse_args(argv)
    if not args.url and not args.query:
        log("error: pass --url or --query")
        return 1

    run_dir = os.path.abspath(args.out)
    os.makedirs(run_dir, exist_ok=True)
    t0 = time.time()
    manifest = {
        "run_dir": run_dir, "url": args.url, "query": args.query, "limit": args.limit,
        "started_at": _dt.datetime.now().isoformat(timespec="seconds"),
        "model": CHAT_MODEL, "stages": {},
    }

    loaded = load_secrets()
    if loaded:
        log(f"loaded {len(loaded)} secret(s): {', '.join(sorted(set(loaded)))}")
    if not openai_key():
        log("WARNING: no OPENAI_API_KEY found; extract + brief will degrade.")

    def record(name, info):
        manifest["stages"][name] = info
        json.dump(manifest, open(os.path.join(run_dir, "run-manifest.json"), "w"), indent=2)

    # 1. COLLECT
    stage(1, "COLLECT")
    cargs = (["--url", args.url] if args.url else []) + \
            (["--query", args.query] if args.query else []) + \
            ["--out", run_dir, "--limit", str(args.limit)]
    r = run_script(COLLECT, cargs, timeout=900)
    pool = os.path.join(run_dir, "raw-pool.jsonl")
    n_pool = sum(1 for _ in open(pool, encoding="utf-8")) if os.path.isfile(pool) else 0
    record("collect", {"ok": r["ok"] and n_pool > 0, "n_pool": n_pool})
    if n_pool == 0:
        log("\nFATAL: collection produced no sources. cannot continue. (try --query)")
        return 2

    brand = _resolve_brand(run_dir, args.url, args.query)
    topic_hint = args.query or brand

    # 2. EXTRACT
    stage(2, "EXTRACT (gpt-4o)")
    ext = stage_extract(run_dir, topic_hint)
    record("extract", ext)
    if not ext.get("ok"):
        log(f"\nFATAL: extraction failed ({ext.get('note')}). cannot continue.")
        return 2

    # 3. RECALL
    stage(3, "RECALL (embeddings second pass)")
    rec = run_script(RECALL, [run_dir])
    record("recall", {"ok": rec["ok"], "note": rec.get("note")})
    if not rec["ok"]:
        log("  recall degraded; gate will run guard-only (no echo expansion).")

    # 4. GUARD
    stage(4, "GUARD (polarity / layer-leak)")
    g = run_script(GUARD, [run_dir])
    # guard exits 2 on BLOCK, which is a real signal, not a failure.
    guard_json = _load_json(os.path.join(run_dir, "guard-report.json"))
    guard_ok = guard_json is not None
    record("guard", {"ok": guard_ok, "rc": g.get("rc"),
                     "gate": (guard_json or {}).get("gate_summary", {}).get("overall_gate")})
    if not guard_ok:
        log("  guard degraded; gate cannot filter (will reject nothing). proceeding cautiously.")

    # 5. GATE (interlock)
    stage(5, "GATE (merge recall echoes the guard cleared)")
    gate = stage_gate(run_dir)
    record("gate", gate)
    gated_frames = gate.get("gated_frames_path") or os.path.join(run_dir, "extracted-frames.json")

    # 6. GAP
    stage(6, "GAP (diffusion scoring on gated frames)")
    gap = stage_gap(run_dir, gated_frames, topic_hint=topic_hint)
    record("gap", {"ok": gap["ok"], "n_signals": gap.get("n_signals"), "note": gap.get("note")})
    if not gap.get("ok"):
        log(f"\nFATAL: gap scoring failed ({gap.get('note')}); no brief possible.")
        return 2

    # 7. BRIEF
    stage(7, "BRIEF (gpt-4o, frontrun voice)")
    cards = _load_json(os.path.join(run_dir, "02-evidence-cards.json")) or []
    brief = stage_brief(run_dir, brand, gap["data"], cards, guard_json or {})
    # the full brief model is persisted to brief-model.json; keep it out of the
    # manifest record (which is a compact per-stage log).
    record("brief", {k: v for k, v in brief.items() if k != "brief_model"})

    # 8. RENDER (designed HTML + social visuals + best-effort PDF/PNG)
    if brief.get("ok"):
        stage(8, "RENDER (designed HTML + social visuals)")
        render = stage_render(run_dir, brief)
        record("render", render)

    manifest["ended_at"] = _dt.datetime.now().isoformat(timespec="seconds")
    manifest["elapsed_s"] = round(time.time() - t0, 1)
    json.dump(manifest, open(os.path.join(run_dir, "run-manifest.json"), "w"), indent=2)

    # ---- final summary -------------------------------------------------- #
    log("\n" + "=" * 64)
    if brief.get("ok"):
        top = gap["data"]["signals"][0]
        log(f"DONE in {manifest['elapsed_s']}s. brief -> {brief['brief_path']}")
        log(f"summary: {brand} | {ext['n_cards']} cards, {gap['n_signals']} signals | "
            f"top: '{top['concept_key']}' ({top['classification']}, move {top['movement_score']}) | "
            f"gate +{gate.get('echoes_added',0)}/-{gate.get('echoes_rejected',0)} | "
            f"guard {gate.get('guard_gate')}")
        return 0
    log(f"DONE but brief stage degraded: {brief.get('note')}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
