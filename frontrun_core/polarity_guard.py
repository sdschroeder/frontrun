#!/usr/bin/env python3
"""
polarity_guard.py -- the safety gate that runs BEFORE a frame is promoted as a
clean "diffusing" signal by diffusion_gap.py.

It defends against the single most dangerous failure mode of the diffusion-gap
algorithm: minting a FAKE diffusing signal by merging opposite-polarity echoes.

    Real example (this corpus):
      creators say magnesium glycinate FIXES the 3am wake-up.
      a Reddit faction says glycinate CAUSES the 3am wake-up.
    If both get counted as one "3am" frame diffusing, the brief tells the brand
    to run an angle the market actively contradicts.

What it does (deterministic-first, optional LLM assist on borderline pairs):

  1. POLARITY CHECK. For every frame that diffusion_gap.py WOULD classify as
     diffusing (creator-minted concept_key that also appears in user voice), it
     assigns a polarity sign (+1 / -1 / 0) to the creator claim and to each user
     echo about the SAME object, using a negation/contrast cue lexicon over the
     verbatim + tension text. If the user echoes are materially mixed / opposite
     to the creator claim it flags the frame POLARITY_SPLIT: it must NOT be
     promoted as one clean diffusing signal. It proposes the two-frame
     decomposition (a positive frame + a counter-narrative).

  2. OBJECT COLLISION CHECK. Even when the extractor (correctly) kept the two
     halves under two different concept_keys -- as this run does with
     night-waking-mag-calms vs glycinate-causes-3am-wakeup -- the guard re-links
     them by shared OBJECT (e.g. "3am wake-up") and reports the managed split as
     a "where you're exposed" counter-narrative. This is also the regression
     trip-wire: if a future extractor ever merges the two objects under one key,
     the in-frame polarity check above fires.

  3. LAYER LEAK CHECK.
     a) HARD leak: any ad-layer or search-layer evidence_id that has slipped
        INTO a frame being counted as user/creator diffusion reach.
     b) SOFT leak / collision: an ad whose copy is running an ORGANIC user pain
        as a selling angle (e.g. TryAlveta selling "stop juggling bottles," the
        user multi-form-blend-one-cap frame). The ad is not diffusion reach;
        counting its volume would inflate organic diffusion and it is a
        competitor-already-here warning, not a green light.

Output: guard-report.json and guard-report.md in the run dir, with a per-frame
polarity verdict (aligned | split + the opposing evidence_ids) and any layer
leaks. Intended to run as a GATE: a frame that comes back POLARITY_SPLIT or with
a HARD layer leak should be blocked from "diffusing" promotion (or split first).

Zero third-party dependencies. Optional LLM assist uses urllib only and degrades
silently to heuristic-only when OPENAI_API_KEY is absent.

Usage:
    python3 polarity_guard.py <run-dir>
    python3 polarity_guard.py <run-dir> --no-llm        # force heuristic-only
    python3 polarity_guard.py <run-dir> --frames-key magnesium-sleep

<run-dir> must contain 02-evidence-cards.json and extracted-frames.json. This
tool NEVER edits diffusion_gap.py or the run inputs; it only reads them and
writes the two guard-report.* files.
"""

import json
import os
import re
import sys

# Allow running as a standalone script (python3 frontrun_core/polarity_guard.py)
# as well as `from frontrun_core import polarity_guard`.
if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from frontrun_core import keys


# --------------------------------------------------------------------------- #
# Polarity lexicon (deterministic core).
#
# These are intentionally narrow, high-precision cues. The whole point of the
# guard is to be CONSERVATIVE: a false "split" alarm only delays a promotion,
# whereas a missed split ships a contradicted angle. So negatives are weighted
# to win ties (an "opposite" word present beats an absent one), and ambiguous
# text scores 0 (neutral) rather than guessing.
# --------------------------------------------------------------------------- #

# Words/phrases that read as the claim WORKING / the desired direction.
POSITIVE_CUES = [
    r"\bfix(?:es|ed)?\b", r"\bstop(?:s|ped)?\b", r"\bhelp(?:s|ed)?\b",
    r"\bhelpful\b", r"\bwork(?:s|ed)?\b", r"\bcalm(?:s|ed|ing)?\b",
    r"\bbetter\b", r"\bdeeper\b", r"\bimprov(?:e|ed|ement|es)\b",
    r"\brelax(?:es|ed|ing)?\b", r"\bsolved?\b", r"\beasier\b",
    r"\bfalling asleep faster\b", r"\bwaking up less\b", r"\bnoticeably (?:deeper|better)\b",
    r"\bdialed down\b", r"\bquieter\b", r"\bgentle\b", r"\beffective\b",
    r"\bgreat\b", r"\bcured?\b", r"\brelief\b", r"\bsleep better\b",
]

# Words/phrases that read as the claim FAILING / the opposite direction.
NEGATIVE_CUES = [
    r"\bcause(?:s|d)?\b", r"\bworse\b", r"\bkept me awake\b", r"\bkeeps me (?:up|awake|wired)\b",
    r"\bwired\b", r"\bheightens?\b", r"\bno chance (?:of )?sleep(?:ing)?\b",
    r"\bdidn'?t (?:work|help|do anything)\b", r"\bdoes ?n'?t (?:work|help|do anything)\b",
    r"\bdid nothing\b", r"\bno (?:noticeable )?(?:effect|difference|change)\b",
    r"\bnothing noticeable\b", r"\bmostly marketing\b", r"\bhype\b",
    r"\bwake (?:up )?(?:at )?3 ?-? ?4? ?am\b", r"\bwaking up at 3am\b",
    r"\b3am\b", r"\bawake\b", r"\balert\b", r"\bstimulant\b", r"\bgroggy?\b",
    r"\bgrogginess\b", r"\bhangover\b", r"\bdiarrhea\b", r"\bupset stomach\b",
    r"\bmade it worse\b", r"\bcan'?t sleep\b", r"\bfailed\b", r"\buseless\b",
    r"\bplacebo\b", r"\bunreliable\b",
]

# Negators that FLIP a positive cue ("doesn't help", "no improvement"). Applied
# as a guard: a positive cue immediately preceded (within ~3 tokens) by a
# negator is discounted and counted as negative instead.
NEGATORS = re.compile(
    r"\b(?:no|not|n'?t|never|didn'?t|doesn'?t|don'?t|without|stopped)\b", re.I
)

POS_RE = [re.compile(p, re.I) for p in POSITIVE_CUES]
NEG_RE = [re.compile(p, re.I) for p in NEGATIVE_CUES]


def load_json(path):
    with open(path, "r") as f:
        return json.load(f)


def load_openai_key():
    """Optional OpenAI key for the LLM assist. Env first, then repo .env.

    Delegated to frontrun_core.keys (public .env path first). None if absent;
    the guard then runs heuristic-only, which is the primary path.
    """
    return keys.get_key("OPENAI_API_KEY")


# --------------------------------------------------------------------------- #
# Card-level polarity scoring
# --------------------------------------------------------------------------- #

def card_text(card):
    """The text we judge polarity over: verbatim + the curator's tension line.

    `tension` is a one-line human summary of the claim's direction and is far
    cleaner than the raw multilingual verbatim, so we include it. We do NOT use
    `interpretation`/`why_it_matters` (too editorialized) to keep the signal
    close to the speaker's own words.
    """
    parts = [card.get("verbatim", ""), card.get("tension", "")]
    return " ".join(p for p in parts if p)


def _count_with_negation(text, base_re, flip_re):
    """Count base cues, discounting ones immediately negated, and crediting the
    negated ones to the opposite side. Returns (kept, flipped)."""
    kept = 0
    flipped = 0
    for rx in base_re:
        for m in rx.finditer(text):
            start = max(0, m.start() - 24)
            window = text[start:m.start()]
            if flip_re.search(window):
                flipped += 1
            else:
                kept += 1
    return kept, flipped


def polarity_of_text(text):
    """Return (sign, pos_score, neg_score, hits). sign in {+1, -1, 0}.

    Conservative: ties and empty evidence => 0 (neutral/abstain) so we never
    fabricate a direction. Negatives win exact ties because a present 'opposite'
    cue is stronger evidence of contradiction than a present 'works' cue is of
    agreement (people qualify praise more than they qualify complaints)."""
    if not text:
        return 0, 0, 0, {"pos": [], "neg": []}

    pos_kept, pos_flipped = _count_with_negation(text, POS_RE, NEGATORS)
    neg_kept, _ = _count_with_negation(text, NEG_RE, NEGATORS)

    pos = pos_kept
    neg = neg_kept + pos_flipped  # negated positives count as negative

    hits = {
        "pos": sorted({m.group(0).lower() for rx in POS_RE for m in rx.finditer(text)}),
        "neg": sorted({m.group(0).lower() for rx in NEG_RE for m in rx.finditer(text)}),
    }

    if pos == 0 and neg == 0:
        return 0, pos, neg, hits
    if neg >= pos and neg > 0:
        return -1, pos, neg, hits
    if pos > neg:
        return 1, pos, neg, hits
    return 0, pos, neg, hits


# --------------------------------------------------------------------------- #
# Object extraction (for re-linking opposite-polarity frames the extractor kept
# in two concept_keys, and for the regression trip-wire).
# --------------------------------------------------------------------------- #

# Salient objects in this domain. Kept explicit & small (not a guess) so a
# collision report is auditable. Each maps to a canonical object label.
OBJECT_PATTERNS = {
    "3am-wakeup": re.compile(r"\b3 ?-? ?4? ?am\b|night ?-? ?wak(?:e|ing)|wake (?:up )?at night|3am", re.I),
    "glycinate": re.compile(r"\bglycinate\b", re.I),
    "anxiety": re.compile(r"\banxiety\b|mental chatter|nervous system", re.I),
    "grogginess": re.compile(r"\bgrog|hangover\b", re.I),
    "juggling-bottles": re.compile(r"juggl|multiple (?:forms|bottles|pills)|one (?:cap|capsule|dose)|bottles and timing", re.I),
    "oxide-absorption": re.compile(r"\boxide\b|bioavailab|absorb", re.I),
    "deficiency": re.compile(r"deficien", re.I),
    "blood-test": re.compile(r"blood test", re.I),
}


def objects_in(text):
    return {label for label, rx in OBJECT_PATTERNS.items() if rx.search(text or "")}


# Forms a frame can be ABOUT. Used to decide whether an echo's negative polarity
# attaches to the frame's own subject (a real contradiction) or to a FOIL the
# frame already disparages / a different form the user simply left (NOT a
# contradiction -- e.g. "oxide failed me" under a glycinate-over-oxide frame, or
# "glycinate gave me a hangover so I switched to threonate" under a threonate
# frame). Without this, the per-frame check false-flags aligned echoes as splits.
FORM_PATTERNS = {
    "oxide": re.compile(r"\boxide\b", re.I),
    "glycinate": re.compile(r"\bglycinate\b", re.I),
    "threonate": re.compile(r"\bthreonate\b|\b308\b|l-?threonate", re.I),
    "citrate": re.compile(r"\bcitrate\b", re.I),
    "malate": re.compile(r"\bmalate\b", re.I),
    "taurate": re.compile(r"\btaurate\b", re.I),
    "carbonate": re.compile(r"\bcarbonate\b", re.I),
    "complex": re.compile(r"\bcomplex\b|multiple forms|8 (?:essential )?forms|multi-?form", re.I),
}


def forms_in(text):
    return {label for label, rx in FORM_PATTERNS.items() if rx.search(text or "")}


_CLAUSE_SPLIT = re.compile(r"(?<=[.!?])\s+|\s+but\s+|\s+however\s+|;\s*|,\s*(?=(?:and\s+)?\bmag)", re.I)


# "switched/left/migrated TO <form>" or "<form> now" means the destination form
# is ENDORSED, even when a foil form in the same breath is being complained
# about ("glycinate gave me a hangover so I left it for threonate"). This is the
# dominant non-responder migration pattern and must not read as anti-subject.
def is_migration_destination(text, subject_form):
    rx = FORM_PATTERNS.get(subject_form)
    if not rx:
        return False
    for m in rx.finditer(text or ""):
        pre = text[max(0, m.start() - 60): m.start()]
        post = text[m.end(): m.end() + 25]
        if re.search(r"\b(?:switch(?:ed)?|moved|migrat\w+|left it for|went|changed)\b.*$", pre, re.I):
            return True
        if re.search(r"^\s*now\b", post, re.I):
            return True
    return False


def subject_clause(text, subject_form):
    """Return the clause(s) of `text` that mention the subject form, so polarity
    is judged on what is said ABOUT the subject, not a sibling clause about a
    different form. Falls back to full text if no clause matches."""
    rx = FORM_PATTERNS.get(subject_form)
    if not rx:
        return text
    parts = _CLAUSE_SPLIT.split(text)
    hits = [p for p in parts if rx.search(p)]
    return " ".join(hits) if hits else text


def frame_subject_form(frame_label):
    """The form a frame is primarily ABOUT (its claim subject). Heuristic: the
    first form named in the label. Returns a form label or None."""
    best = None
    best_pos = 1e9
    for label, rx in FORM_PATTERNS.items():
        m = rx.search(frame_label or "")
        if m and m.start() < best_pos:
            best, best_pos = label, m.start()
    return best


# --------------------------------------------------------------------------- #
# Optional LLM assist (urllib only). Only invoked on BORDERLINE pairs:
# a creator/user pair where the heuristic returned a 0 (abstain) on either side,
# or a same-frame mix that is close (so we don't over- or under-call a split).
# --------------------------------------------------------------------------- #

def llm_polarity(claim_text, echo_text, api_key, model="gpt-4o-mini"):
    """Ask whether echo agrees, contradicts, or is unrelated to claim, on the
    SAME object. Returns 'aligned' | 'opposite' | 'unrelated' | None (on error)."""
    import urllib.request
    prompt = (
        "You are a polarity checker for market-research claims. Two short texts "
        "are about a supplement. Decide whether TEXT B, regarding the SAME "
        "outcome/object, AGREES with, CONTRADICTS, or is UNRELATED to TEXT A.\n\n"
        f"TEXT A (claim): {claim_text}\n\n"
        f"TEXT B (echo): {echo_text}\n\n"
        "Answer with exactly one word: aligned, opposite, or unrelated."
    )
    body = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0,
        "max_tokens": 3,
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://api.openai.com/v1/chat/completions",
        data=body,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        ans = data["choices"][0]["message"]["content"].strip().lower()
        for k in ("aligned", "opposite", "unrelated"):
            if k in ans:
                return k
        return None
    except Exception:
        return None


# --------------------------------------------------------------------------- #
# Core guard
# --------------------------------------------------------------------------- #

def index_cards(cards):
    by_id = {}
    for c in cards:
        by_id[c["evidence_id"]] = c
    return by_id


def resolve_frames_key(frames, run_dir):
    keys = [k for k in frames.keys() if not k.startswith("_")]
    if len(keys) == 1:
        return keys[0]
    name = os.path.basename(run_dir.rstrip("/"))
    for k in keys:
        if k in name:
            return k
    return keys[0]


def frame_polarity(claim_ids, echo_ids, by_id, api_key, use_llm, frame_label=""):
    """Score a creator claim vs its user echoes. Returns a verdict dict.

    Object-aware: an echo only counts as OPPOSITE when its negative polarity
    plausibly attaches to the frame's own subject form. If an echo's only forms
    are FOILS (a different form the user disparages or left behind -- e.g. 'oxide
    failed me' under a glycinate-over-oxide frame, or 'glycinate gave me a
    hangover so I switched to threonate' under a threonate frame), the negative
    is treated as NON-opposing. This is the false-positive guard for section 1;
    the genuine same-object split is caught cross-frame in section 2."""
    subject = frame_subject_form(frame_label)

    # claim sign: aggregate over creator cards
    claim_signs = []
    for e in claim_ids:
        c = by_id.get(e)
        if not c:
            continue
        s, _, _, _ = polarity_of_text(card_text(c))
        claim_signs.append((e, s))
    # net claim sign
    pos = sum(1 for _, s in claim_signs if s > 0)
    neg = sum(1 for _, s in claim_signs if s < 0)
    claim_sign = 1 if pos > neg else (-1 if neg > pos else 0)

    echoes = []
    opposing = []
    aligned = []
    neutral = []
    for e in echo_ids:
        c = by_id.get(e)
        if not c:
            continue
        text = card_text(c)
        s, ps, ns, hits = polarity_of_text(text)

        # Object-attachment gate: if this echo's negative reading is really about
        # a FOIL form (not the frame's subject), do not let it create a split.
        attaches_to_subject = True
        foil_only = False
        echo_forms = forms_in(text)
        if s < 0 and subject:
            if subject not in echo_forms and echo_forms:
                # the echo names form(s), none of which is the frame subject:
                # its complaint is about a different form -> not a contradiction.
                attaches_to_subject = False
                foil_only = True
            elif subject in echo_forms and len(echo_forms) > 1:
                # subject named alongside another form. Only treat as opposite if
                # the negative attaches to the CLAUSE that mentions the subject,
                # not to a sibling clause about a different form ("glycinate gave
                # me a hangover but threonate has been good to me" -> aligned).
                if is_migration_destination(text, subject):
                    # subject is the form the user switched TO -> endorsed.
                    attaches_to_subject = False
                    foil_only = True
                else:
                    clause = subject_clause(text, subject)
                    # drop foil-form clauses from the subject clause before signing
                    clause_sign, _, _, _ = polarity_of_text(clause)
                    if clause_sign >= 0:
                        attaches_to_subject = False
                        foil_only = True

        verdict = "neutral"
        used_llm = False
        # LLM assist only on borderline: claim or echo abstained (sign 0), or the
        # object-attachment heuristic flipped a negative (an LLM can confirm).
        if use_llm and api_key and (s == 0 or claim_sign == 0 or foil_only):
            claim_blob = " | ".join(card_text(by_id[x]) for x in claim_ids if x in by_id)
            llm = llm_polarity(claim_blob, text, api_key)
            if llm == "opposite":
                s, verdict, used_llm, attaches_to_subject = -1, "opposite", True, True
            elif llm == "aligned":
                s, verdict, used_llm = (claim_sign or 1), "aligned", True
            elif llm == "unrelated":
                verdict = "neutral"
        if verdict == "neutral":
            if s < 0 and not attaches_to_subject:
                # negative about a foil form, not the subject -> not opposing
                verdict = "neutral"
            elif s == 0 or claim_sign == 0:
                verdict = "neutral"
            elif s == claim_sign:
                verdict = "aligned"
            else:
                verdict = "opposite"
        echoes.append({
            "evidence_id": e,
            "sign": s,
            "verdict": verdict,
            "subject_form": subject,
            "echo_forms": sorted(echo_forms),
            "attaches_to_subject": attaches_to_subject,
            "pos_cues": hits["pos"],
            "neg_cues": hits["neg"],
            "llm_used": used_llm,
        })
        if verdict == "opposite":
            opposing.append(e)
        elif verdict == "aligned":
            aligned.append(e)
        else:
            neutral.append(e)

    # Any subject-attached opposing echo in a would-be-diffusing frame is
    # disqualifying: the frame cannot be promoted as a single clean signal.
    verdict = "split" if opposing else "aligned"

    return {
        "claim_sign": claim_sign,
        "claim_card_signs": [{"evidence_id": e, "sign": s} for e, s in claim_signs],
        "verdict": verdict,
        "aligned_echo_ids": aligned,
        "opposing_echo_ids": opposing,
        "neutral_echo_ids": neutral,
        "echoes": echoes,
    }


def run_guard(run_dir, use_llm=True):
    cards = load_json(os.path.join(run_dir, "02-evidence-cards.json"))
    frames_all = load_json(os.path.join(run_dir, "extracted-frames.json"))
    key = resolve_frames_key(frames_all, run_dir)
    block = frames_all[key]
    by_id = index_cards(cards)
    api_key = load_openai_key() if use_llm else None
    llm_active = bool(api_key) and use_llm

    creator_frames = block.get("creator_frames", [])
    user_frames = block.get("user_frames", [])

    # concept_key -> user evidence ids (user-layer only)
    user_by_key = {}
    for uf in user_frames:
        ids = [e for e in uf["evidence_ids"] if by_id.get(e, {}).get("voice_layer") == "user"]
        user_by_key.setdefault(uf["concept_key"], []).extend(ids)
    creator_keys = {cf["concept_key"] for cf in creator_frames}

    ad_ids = {c["evidence_id"] for c in cards if c.get("voice_layer") == "ad"}
    search_ids = {c["evidence_id"] for c in cards if c.get("voice_layer") == "search"}

    # ----- 1 & 2: polarity per would-be-diffusing frame ----------------------
    frame_reports = []
    for cf in creator_frames:
        ckey = cf["concept_key"]
        echo_ids = user_by_key.get(ckey, [])
        if not echo_ids:
            continue  # leading_edge, not a diffusing promotion -> not our gate
        claim_ids = [e for e in cf["evidence_ids"] if by_id.get(e, {}).get("voice_layer") == "creator"]
        pol = frame_polarity(claim_ids, echo_ids, by_id, api_key, llm_active, frame_label=cf["frame"])

        rep = {
            "concept_key": ckey,
            "frame": cf["frame"],
            "would_classify_as": "diffusing",
            "creator_evidence_ids": claim_ids,
            "user_echo_ids": echo_ids,
            "polarity_verdict": "aligned" if pol["verdict"] == "aligned" else "split",
            "claim_sign": pol["claim_sign"],
            "aligned_echo_ids": pol["aligned_echo_ids"],
            "opposing_echo_ids": pol["opposing_echo_ids"],
            "neutral_echo_ids": pol["neutral_echo_ids"],
            "echo_detail": pol["echoes"],
            "gate": "PASS" if pol["verdict"] == "aligned" else "BLOCK",
        }
        if pol["verdict"] != "aligned":
            rep["proposed_decomposition"] = {
                "positive_frame": {
                    "concept_key": ckey,
                    "frame": cf["frame"],
                    "creator_evidence_ids": claim_ids,
                    "aligned_user_echo_ids": pol["aligned_echo_ids"],
                },
                "counter_narrative_frame": {
                    "concept_key": ckey + "-COUNTER",
                    "frame": "OPPOSITE polarity: users report the inverse outcome for this object",
                    "opposing_user_echo_ids": pol["opposing_echo_ids"],
                    "value": "this is a 'where you're exposed' signal; do not promote as diffusing reach",
                },
            }
        frame_reports.append(rep)

    # ----- 2b: cross-frame OBJECT collisions (managed splits + trip-wire) -----
    # Restrict to OUTCOME objects (3am-wakeup, anxiety, grogginess, juggling),
    # NOT form-names. Two frames both mentioning "glycinate" is not a collision;
    # two frames disagreeing on whether the 3am wake-up gets FIXED is. We sign
    # each frame by its LABEL (the curator's claim direction), which is far
    # cleaner than a mixed evidence blob.
    OUTCOME_OBJECTS = {"3am-wakeup", "anxiety", "grogginess", "juggling-bottles"}

    def frame_object_polarity(frame_obj, layer):
        ids = [e for e in frame_obj["evidence_ids"] if by_id.get(e, {}).get("voice_layer") == layer]
        sign, _, _, _ = polarity_of_text(frame_obj["frame"])
        objs = objects_in(frame_obj["frame"]) & OUTCOME_OBJECTS
        return ids, sign, objs

    object_index = {}
    for cf in creator_frames:
        ids, sign, objs = frame_object_polarity(cf, "creator")
        for o in objs:
            object_index.setdefault(o, []).append(
                {"concept_key": cf["concept_key"], "layer": "creator", "sign": sign, "ids": ids, "frame": cf["frame"]}
            )
    for uf in user_frames:
        ids, sign, objs = frame_object_polarity(uf, "user")
        for o in objs:
            object_index.setdefault(o, []).append(
                {"concept_key": uf["concept_key"], "layer": "user", "sign": sign, "ids": ids, "frame": uf["frame"]}
            )

    object_collisions = []
    for obj, entries in object_index.items():
        signs = {e["sign"] for e in entries if e["sign"] != 0}
        keys = {e["concept_key"] for e in entries}
        if 1 in signs and -1 in signs and len(keys) > 1:
            pos_entries = [e for e in entries if e["sign"] == 1]
            neg_entries = [e for e in entries if e["sign"] == -1]
            merged_into_one_key = len({e["concept_key"] for e in entries}) == 1
            object_collisions.append({
                "object": obj,
                "status": "MERGED_UNDER_ONE_KEY -> in-frame split (DANGER)"
                          if merged_into_one_key
                          else "kept under separate concept_keys (managed split, correct)",
                "positive_frames": sorted({e["concept_key"] for e in pos_entries}),
                "negative_frames": sorted({e["concept_key"] for e in neg_entries}),
                "positive_evidence_ids": sorted({i for e in pos_entries for i in e["ids"]}),
                "negative_evidence_ids": sorted({i for e in neg_entries for i in e["ids"]}),
                "note": (
                    "Opposite-polarity frames about the same object. Counter-narrative "
                    "must be reported as a 'where you're exposed' signal and never merged "
                    "into the positive frame's diffusion reach."
                ),
            })

    # ----- 3a: HARD layer leaks (ad/search ids inside a diffusing frame) ------
    hard_leaks = []
    for cf in creator_frames + user_frames:
        leaked = [e for e in cf["evidence_ids"] if e in ad_ids or e in search_ids]
        for e in leaked:
            layer = by_id.get(e, {}).get("voice_layer")
            hard_leaks.append({
                "concept_key": cf["concept_key"],
                "leaked_evidence_id": e,
                "leaked_layer": layer,
                "severity": "BLOCK" if layer == "ad" else "WARN",
                "why": (f"{layer}-layer card is inside a frame; counting it as "
                        f"user/creator diffusion reach inflates organic diffusion."),
            })

    # ----- 3b: SOFT leaks (an AD running an organic user pain as copy) --------
    # Match on SPECIFIC pain/outcome objects only. A bare shared form-name like
    # "glycinate" is too generic (every magnesium ad and every magnesium thread
    # mentions it) and would drown the real collision. The load-bearing case is
    # an ad selling a specific organic PAIN as copy (e.g. "stop juggling bottles"
    # == multi-form-blend-one-cap via the juggling-bottles object).
    GENERIC_OBJECTS = set(FORM_PATTERNS.keys()) | {"oxide-absorption", "deficiency"}
    soft_leaks = []
    for c in cards:
        if c.get("voice_layer") != "ad":
            continue
        ad_objs = objects_in(card_text(c))
        for uf in user_frames:
            if uf["concept_key"] in creator_keys:
                continue  # already creator-minted; the collision worth flagging is on ORGANIC user pain
            u_ids = [e for e in uf["evidence_ids"] if by_id.get(e, {}).get("voice_layer") == "user"]
            blob = uf["frame"] + " " + " ".join(card_text(by_id[e]) for e in u_ids if e in by_id)
            u_objs = objects_in(blob)
            shared = (ad_objs & u_objs) - GENERIC_OBJECTS
            if shared:
                soft_leaks.append({
                    "ad_evidence_id": c["evidence_id"],
                    "ad_excerpt": (c.get("verbatim", "") or "")[:160],
                    "user_frame_concept_key": uf["concept_key"],
                    "user_frame": uf["frame"],
                    "shared_objects": sorted(shared),
                    "user_evidence_ids": u_ids,
                    "why": ("a competitor ad is already selling this organic user pain as "
                            "copy. It is NOT organic diffusion reach; treat as a "
                            "'competitor already here' warning, not a green light."),
                })

    n_split = sum(1 for r in frame_reports if r["polarity_verdict"] == "split")
    n_hard = len(hard_leaks)
    # A "merged-under-one-key" object collision is the dangerous regression case
    # (the extractor fused two polarities) and must BLOCK. A managed collision
    # (kept under separate keys) is correct -- it WARNs so the operator surfaces
    # the counter-narrative, but does not block promotion of the positive frame.
    n_merged_collisions = sum(1 for o in object_collisions if o["status"].startswith("MERGED"))

    if n_split or n_hard or n_merged_collisions:
        overall = "BLOCK"
    elif object_collisions or soft_leaks:
        overall = "WARN"
    else:
        overall = "PASS"

    report = {
        "run_dir": run_dir,
        "frames_key": key,
        "llm_assist_active": llm_active,
        "llm_assist_note": (
            "OPENAI_API_KEY found; LLM used on borderline (abstained) pairs only."
            if llm_active else
            "No OPENAI_API_KEY available -> heuristic-only (deterministic cues). "
            "This is the primary path; LLM is a borderline tie-breaker only."
        ),
        "gate_summary": {
            "would_be_diffusing_frames_checked": len(frame_reports),
            "polarity_splits_found": n_split,
            "object_collisions_found": len(object_collisions),
            "merged_polarity_collisions": n_merged_collisions,
            "hard_layer_leaks": n_hard,
            "soft_layer_leaks": len(soft_leaks),
            "overall_gate": overall,
            "gate_legend": "BLOCK=do not promote (in-frame split / merged collision / ad inside frame); "
                           "WARN=promote positive frame but report counter-narrative + competitor-ad collision; "
                           "PASS=clean.",
        },
        "frame_polarity_reports": frame_reports,
        "object_collisions": object_collisions,
        "hard_layer_leaks": hard_leaks,
        "soft_layer_leaks": soft_leaks,
    }
    return report


# --------------------------------------------------------------------------- #
# Markdown rendering
# --------------------------------------------------------------------------- #

def render_md(report):
    L = []
    gs = report["gate_summary"]
    L.append("# Polarity / Layer-Leak Guard Report")
    L.append("")
    L.append(f"- run: `{report['run_dir']}`")
    L.append(f"- frames key: `{report['frames_key']}`")
    L.append(f"- LLM assist: {'ON' if report['llm_assist_active'] else 'OFF (heuristic-only)'}")
    L.append(f"- **overall gate: {gs['overall_gate']}**")
    L.append("")
    L.append("| metric | count |")
    L.append("| --- | --- |")
    L.append(f"| would-be-diffusing frames checked | {gs['would_be_diffusing_frames_checked']} |")
    L.append(f"| in-frame polarity splits | {gs['polarity_splits_found']} |")
    L.append(f"| object collisions (cross-frame) | {gs['object_collisions_found']} |")
    L.append(f"| ...of which MERGED under one key (danger) | {gs['merged_polarity_collisions']} |")
    L.append(f"| hard layer leaks (ad/search inside a frame) | {gs['hard_layer_leaks']} |")
    L.append(f"| soft layer leaks (ad runs user pain as copy) | {gs['soft_layer_leaks']} |")
    L.append("")
    L.append(f"> {gs['gate_legend']}")
    L.append("")

    L.append("## 1. Per-frame polarity verdicts (diffusing candidates)")
    L.append("")
    if not report["frame_polarity_reports"]:
        L.append("_No creator-minted frame had user echoes; nothing to gate._")
    for r in report["frame_polarity_reports"]:
        flag = "ALIGNED" if r["polarity_verdict"] == "aligned" else "POLARITY_SPLIT"
        L.append(f"### `{r['concept_key']}` -> {flag} ({r['gate']})")
        L.append(f"> {r['frame']}")
        L.append("")
        L.append(f"- creator claim ids: {r['creator_evidence_ids']} (claim sign {r['claim_sign']})")
        L.append(f"- aligned echoes: {r['aligned_echo_ids']}")
        L.append(f"- opposing echoes: {r['opposing_echo_ids']}")
        L.append(f"- neutral echoes: {r['neutral_echo_ids']}")
        if r["polarity_verdict"] != "aligned":
            d = r["proposed_decomposition"]
            L.append("")
            L.append("**Proposed two-frame decomposition:**")
            L.append(f"- positive frame `{d['positive_frame']['concept_key']}` "
                     f"keeps echoes {d['positive_frame']['aligned_user_echo_ids']}")
            L.append(f"- counter-narrative `{d['counter_narrative_frame']['concept_key']}` "
                     f"holds {d['counter_narrative_frame']['opposing_user_echo_ids']} "
                     f"-- {d['counter_narrative_frame']['value']}")
        L.append("")

    L.append("## 2. Cross-frame object collisions")
    L.append("")
    if not report["object_collisions"]:
        L.append("_None._")
    for oc in report["object_collisions"]:
        L.append(f"### object: `{oc['object']}` -- {oc['status']}")
        L.append(f"- positive frame(s): {oc['positive_frames']} ids {oc['positive_evidence_ids']}")
        L.append(f"- negative frame(s): {oc['negative_frames']} ids {oc['negative_evidence_ids']}")
        L.append(f"- {oc['note']}")
        L.append("")

    L.append("## 3a. Hard layer leaks")
    L.append("")
    if not report["hard_layer_leaks"]:
        L.append("_None. No ad/search evidence id is embedded inside any frame._")
    for hl in report["hard_layer_leaks"]:
        L.append(f"- **{hl['severity']}** `{hl['leaked_evidence_id']}` ({hl['leaked_layer']}) "
                 f"in frame `{hl['concept_key']}` -- {hl['why']}")
    L.append("")

    L.append("## 3b. Soft layer leaks (competitor ad running organic user pain)")
    L.append("")
    if not report["soft_layer_leaks"]:
        L.append("_None._")
    for sl in report["soft_layer_leaks"]:
        L.append(f"### ad `{sl['ad_evidence_id']}` <-> user frame `{sl['user_frame_concept_key']}`")
        L.append(f"- shared objects: {sl['shared_objects']}")
        L.append(f"- ad copy: \"{sl['ad_excerpt']}\"")
        L.append(f"- user evidence: {sl['user_evidence_ids']}")
        L.append(f"- {sl['why']}")
        L.append("")

    return "\n".join(L) + "\n"


# --------------------------------------------------------------------------- #

def main():
    args = sys.argv[1:]
    use_llm = "--no-llm" not in args
    args = [a for a in args if a != "--no-llm"]
    # --frames-key is accepted for parity but resolve_frames_key auto-detects.
    if "--frames-key" in args:
        i = args.index("--frames-key")
        del args[i:i + 2]
    if not args:
        print(__doc__)
        sys.exit(1)
    run_dir = os.path.abspath(args[0])

    report = run_guard(run_dir, use_llm=use_llm)

    json_path = os.path.join(run_dir, "guard-report.json")
    md_path = os.path.join(run_dir, "guard-report.md")
    with open(json_path, "w") as f:
        json.dump(report, f, indent=2)
    with open(md_path, "w") as f:
        f.write(render_md(report))

    gs = report["gate_summary"]
    print(json.dumps(report, indent=2))
    sys.stderr.write(
        f"\n[guard] overall_gate={gs['overall_gate']} "
        f"splits={gs['polarity_splits_found']} "
        f"object_collisions={gs['object_collisions_found']} "
        f"hard_leaks={gs['hard_layer_leaks']} soft_leaks={gs['soft_layer_leaks']}\n"
        f"[guard] wrote {json_path} and {md_path}\n"
    )
    # Non-zero exit when the gate blocks, so it can be wired as a CI/pipeline gate.
    sys.exit(2 if gs["overall_gate"] == "BLOCK" else 0)


if __name__ == "__main__":
    main()
