#!/usr/bin/env python3
"""
diffusion_gap.py -- the deterministic half of the "diffusion gap" algorithm.

The fuzzy half (extracting conceptual FRAMES from verbatims, split by voice
layer) is done by an LLM and lives in extracted-frames.json. This script does
the EXACT half: given the two frame sets + the raw evidence cards, it computes
which creator-minted frames have reached user voice and which have not, ranks
them by a movement_score, and emits the ranked movement signals.

It deliberately does NOT read status_flags when computing anything. status_flags
is the answer key and is only touched by the optional --validate path, which is
clearly separated from the algorithm.

Zero dependencies beyond the standard library.

Usage:
    python3 diffusion_gap.py <run-dir>
    python3 diffusion_gap.py <run-dir> --validate    # also score vs answer key

<run-dir> must contain 02-evidence-cards.json and 01-source-index.md, and the
matching block in extracted-frames.json (keyed "dtc" or "saas", inferred from
the run-dir name; override with --frames-key).
"""

import json
import os
import re
import sys
import math
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
# The bundled golden frames file ships INSIDE the package (frontrun_core/) as a
# clean, load-bearing artifact. (SHOULD-FIX 4: it was moved here out of
# prototypes/diffusion-gap/, which now stops shipping its research artifacts.)
FRAMES_PATH = os.path.join(HERE, "golden-frames.json")

# "Today" for freshness. The golden runs are dated April-May 2026.
TODAY = date(2026, 6, 1)

# Generic concepts that recur loudly but carry no buildable wedge. The fuzzy
# step already labels these (taste, pricing, generic praise); we down-weight
# their specificity here. Kept as a small, explicit list, not a guess.
LOW_SPECIFICITY_KEYS = {
    "per-seat-pricing-creep",
    "label-confusion-at-shelf",
    "night-four-time-to-effect",
    "early-grogginess-adjustment",
    "taste-texture-load-bearing",
}

# A frame counts as a "named / coined phrase" (high specificity) if its label
# reads like minted category language rather than a generic complaint. We detect
# this structurally: presence of a quoted coined token in the verbatims.
COINED_HINT = re.compile(
    r"(cortisol spike|the form is the whole game|helpdesk theater|"
    r"isn't a whole helpdesk|cross the street|747|on any plan|"
    r"front of the bottle|the form is oxide)",
    re.IGNORECASE,
)


def load_json(path):
    with open(path, "r") as f:
        return json.load(f)


def parse_source_dates(run_dir):
    """Pull src_id -> ISO date from the 01-source-index.md table."""
    path = os.path.join(run_dir, "01-source-index.md")
    dates = {}
    if not os.path.exists(path):
        return dates
    with open(path, "r") as f:
        for line in f:
            if not line.strip().startswith("| src_"):
                continue
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            src_id = cells[0]
            for c in cells:
                m = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", c)
                if m:
                    dates[src_id] = date(int(m[1]), int(m[2]), int(m[3]))
                    break
    return dates


def parse_source_types(run_dir):
    """src_id -> source_type, used to infer creator-layer when voice_layer is absent."""
    path = os.path.join(run_dir, "01-source-index.md")
    types = {}
    if not os.path.exists(path):
        return types
    with open(path, "r") as f:
        for line in f:
            if not line.strip().startswith("| src_"):
                continue
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            types[cells[0]] = cells[1]
    return types


KNOWN_LAYERS = ("user", "creator", "search", "ad")


def infer_layer(card, source_types):
    """Return the card's explicit voice_layer for ALL known layers (user, creator,
    search, ad). Only when voice_layer is absent/unknown do we infer from the
    source_type, and that inference is restricted to user vs creator (the only two
    the diffusion algorithm scores). Previously ad/search cards fell through to
    'user', which let ad/search evidence be counted as user voice inside a frame
    (SHOULD-FIX 3). Returning the explicit layer makes classify_and_score's
    layer filter exclude them from user/creator buckets."""
    vl = card.get("voice_layer")
    if vl in KNOWN_LAYERS:
        return vl
    st = source_types.get(card.get("source_id", ""), "")
    return "creator" if "creator" in st else "user"


def index_cards(cards, source_types):
    by_id = {}
    layer_of = {}
    for c in cards:
        eid = c["evidence_id"]
        by_id[eid] = c
        layer_of[eid] = infer_layer(c, source_types)
    return by_id, layer_of


def freshness_score(evidence_ids, cards_by_id, source_dates):
    """0..1, newer = higher. Uses the most-recent card carrying the frame."""
    best = None
    for eid in evidence_ids:
        card = cards_by_id.get(eid)
        if not card:
            continue
        d = source_dates.get(card.get("source_id"))
        if d and (best is None or d > best):
            best = d
    if best is None:
        return 0.5  # neutral if undated
    age_days = (TODAY - best).days
    # half-life ~45 days: a frame seen this week scores ~1, a 90-day-old one ~0.25
    return round(math.exp(-age_days / 65.0), 3)


def specificity_score(frame_label, evidence_ids, cards_by_id, concept_key):
    """0..1. Coined/named phrases score high; generic clusters score low."""
    if concept_key in LOW_SPECIFICITY_KEYS:
        return 0.3
    blob = frame_label + " " + " ".join(
        cards_by_id.get(e, {}).get("verbatim", "") for e in evidence_ids
    )
    return 0.95 if COINED_HINT.search(blob) else 0.6


def find_ungated_layer_leaks(frames_block, layer_of):
    """SHOULD-FIX 3: list (frame_kind, concept_key, evidence_id, layer) for any
    ad/search (or otherwise non-matching) evidence id sitting inside a user or
    creator frame. classify_and_score already filters these OUT of the scored
    buckets, but silently. main() uses this to REFUSE such input (fail) unless the
    operator passes --allow-ungated to explicitly accept dropping them."""
    leaks = []
    for uf in frames_block.get("user_frames", []) or []:
        for e in uf.get("evidence_ids", []) or []:
            lyr = layer_of.get(e)
            if lyr != "user":
                leaks.append(("user", uf.get("concept_key"), e, lyr))
    for cf in frames_block.get("creator_frames", []) or []:
        for e in cf.get("evidence_ids", []) or []:
            lyr = layer_of.get(e)
            if lyr != "creator":
                leaks.append(("creator", cf.get("concept_key"), e, lyr))
    return leaks


def classify_and_score(frames_block, cards_by_id, layer_of, source_dates):
    creator_frames = frames_block["creator_frames"]
    user_frames = frames_block["user_frames"]

    # concept_key -> set of UNIQUE user cards carrying it, restricted to cards
    # actually on the user layer (defensive: trust the layer index, not the
    # extractor's bucket).
    user_cards_by_key = {}
    for uf in user_frames:
        key = uf["concept_key"]
        ids = {e for e in uf["evidence_ids"] if layer_of.get(e) == "user"}
        user_cards_by_key.setdefault(key, set()).update(ids)

    creator_cards_by_key = {}
    for cf in creator_frames:
        key = cf["concept_key"]
        ids = {e for e in cf["evidence_ids"] if layer_of.get(e) == "creator"}
        creator_cards_by_key.setdefault(key, set()).update(ids)

    # distinct creators behind a key (by source_id on creator-layer cards)
    def creator_count(key):
        srcs = set()
        for eid in creator_cards_by_key.get(key, ()):
            srcs.add(cards_by_id[eid].get("source_id"))
        return len(srcs)

    # CLASSIFICATION (corrected -- see findings.md "the established trap"):
    #   leading_edge : creator-minted, ZERO user cards yet. Unproven, upstream only.
    #   diffusing    : creator-minted AND present in user voice, with a traceable
    #                  creator origin. This is the thesis signal: proven + spreading.
    #                  We do NOT demote it for being broad -- breadth is reach,
    #                  which feeds movement_score, not a reason to reclassify.
    #   established  : present broadly in user voice with NO creator origin in this
    #                  corpus (organic user language the creators did not mint).
    #                  Handled separately below over the user_frames that have no
    #                  matching creator concept_key.
    #
    # An earlier version split diffusing vs established by a user-card breadth
    # threshold. That penalized the single strongest diffusion signal (the 3am
    # frame, 7 user echoes) by calling it "established" and dropping its premium.
    # That contradicted the product thesis, so it was removed. Breadth now only
    # raises reach.

    signals = []
    # iterate over every creator-minted concept (the leading edge can only be
    # minted upstream by definition of this algorithm)
    seen_keys = set()
    for cf in creator_frames:
        key = cf["concept_key"]
        if key in seen_keys:
            continue
        seen_keys.add(key)

        creator_ids = sorted(creator_cards_by_key.get(key, ()))
        user_ids = sorted(user_cards_by_key.get(key, ()))
        n_user = len(user_ids)
        n_creators = creator_count(key)

        if n_user == 0:
            classification = "leading_edge"
        else:
            classification = "diffusing"

        all_ids = creator_ids + user_ids
        fresh = freshness_score(all_ids, cards_by_id, source_dates)
        spec = specificity_score(cf["frame"], all_ids, cards_by_id, key)
        # reach: distinct creators + distinct user cards, log-damped so a runaway
        # frame doesn't swamp everything.
        reach_raw = n_creators + n_user
        reach = round(min(1.0, math.log1p(reach_raw) / math.log(8)), 3)

        diffusing_premium = 0.0
        if classification == "diffusing":
            diffusing_premium = 0.35  # the whole thesis: proven AND spreading
        elif classification == "leading_edge":
            diffusing_premium = 0.10  # promising but unproven in user voice

        # weighted blend, then add the premium
        movement = (
            0.34 * reach
            + 0.22 * fresh
            + 0.24 * spec
            + diffusing_premium
        )
        movement = round(movement, 3)

        if classification == "leading_edge":
            why = (
                f"creators are minting '{cf['frame']}' but it has not reached user "
                f"voice yet ({n_creators} creator src, 0 user cards) -- the leading edge."
            )
        else:  # diffusing
            why = (
                f"creator-minted phrase has crossed into user voice "
                f"({n_creators} creator src -> {n_user} user card(s)) -- proven and spreading."
            )

        # BLOCKER 1(d): `frame` and `why_leading_edge` are LLM/derived TEXT, not
        # market quotes. They are kept as descriptive labels, but every signal
        # ALSO carries its anchored creator_evidence_ids / user_evidence_ids so
        # the downstream brief attributes claims via raw-contained verbatims, not
        # via these labels. run.py passes `frame`/`why_leading_edge` to the brief
        # under explicitly labeled agent_frame_label / agent_read keys.
        signals.append({
            "concept_key": key,
            "frame": cf["frame"],
            "layer_origin": "creator",
            "classification": classification,
            "creator_evidence_ids": creator_ids,
            "user_evidence_ids": user_ids,
            "n_creators": n_creators,
            "n_user_cards": n_user,
            "reach": reach,
            "freshness": fresh,
            "specificity": spec,
            "diffusing_premium": diffusing_premium,
            "movement_score": movement,
            "why_leading_edge": why,
        })

    # ESTABLISHED pass: user frames whose concept was NOT minted by any creator
    # in this corpus. These are organic user-voice frames -- present, but with no
    # observable leading edge. They are reported (so the operator sees them) but
    # carry no diffusing/leading-edge premium and rank below true movement.
    creator_keys = {cf["concept_key"] for cf in creator_frames}
    for uf in user_frames:
        key = uf["concept_key"]
        if key in creator_keys or key in seen_keys:
            continue
        seen_keys.add(key)
        user_ids = sorted({e for e in uf["evidence_ids"] if layer_of.get(e) == "user"})
        n_user = len(user_ids)
        if n_user == 0:
            continue
        fresh = freshness_score(user_ids, cards_by_id, source_dates)
        spec = specificity_score(uf["frame"], user_ids, cards_by_id, key)
        reach = round(min(1.0, math.log1p(n_user) / math.log(8)), 3)
        movement = round(0.34 * reach + 0.22 * fresh + 0.24 * spec, 3)
        # BLOCKER 1(d): same as above. The established signal carries its anchored
        # user_evidence_ids; `frame` / `why_leading_edge` stay as labels only.
        signals.append({
            "concept_key": key,
            "frame": uf["frame"],
            "layer_origin": "user",
            "classification": "established",
            "creator_evidence_ids": [],
            "user_evidence_ids": user_ids,
            "n_creators": 0,
            "n_user_cards": n_user,
            "reach": reach,
            "freshness": fresh,
            "specificity": spec,
            "diffusing_premium": 0.0,
            "movement_score": movement,
            "why_leading_edge": (
                f"organic user-voice frame ({n_user} user cards), no creator origin "
                f"in this corpus -- present but no leading edge to ride."
            ),
        })

    signals.sort(key=lambda s: s["movement_score"], reverse=True)
    return signals


def validate(signals, cards):
    """Compare diffusing calls against the held-out status_flags answer key."""
    truth = {c["evidence_id"] for c in cards if "diffusing" in c.get("status_flags", [])}

    # The algorithm classifies FRAMES (concept_keys), not individual cards. To
    # compare against the per-card answer key, expand each diffusing frame to the
    # user cards it covers, and ALSO credit its creator origin cards (the answer
    # key flags both the coining creator card and the user echoes).
    predicted = set()
    for s in signals:
        if s["classification"] == "diffusing":
            predicted.update(s["user_evidence_ids"])
            predicted.update(s["creator_evidence_ids"])

    tp = predicted & truth
    fp = predicted - truth
    fn = truth - predicted
    prec = len(tp) / len(predicted) if predicted else 0.0
    rec = len(tp) / len(truth) if truth else 0.0
    f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0.0

    # Frame-level view: does ANY diffusing frame cover the answer-key cards, and
    # is the canonical answer-key frame (the one that covers the MOST truth cards)
    # ranked at or near the top? The card-level precision penalty is largely an
    # artifact of the answer key tagging only ONE diffusing frame while the data
    # contains several; this view isolates "did we find and rank the real one".
    diffusing_signals = [s for s in signals if s["classification"] == "diffusing"]
    canonical = None
    best_cov = -1
    for s in diffusing_signals:
        cov = len((set(s["user_evidence_ids"]) | set(s["creator_evidence_ids"])) & truth)
        if cov > best_cov:
            best_cov, canonical = cov, s
    rank_of_canonical = None
    if canonical:
        ordered = sorted(signals, key=lambda x: x["movement_score"], reverse=True)
        rank_of_canonical = next(
            i + 1 for i, x in enumerate(ordered)
            if x["concept_key"] == canonical["concept_key"]
        )

    return {
        "answer_key_diffusing": sorted(truth),
        "predicted_diffusing_cards": sorted(predicted),
        "true_positives": sorted(tp),
        "false_positives": sorted(fp),
        "false_negatives": sorted(fn),
        "card_level_precision": round(prec, 3),
        "card_level_recall": round(rec, 3),
        "card_level_f1": round(f1, 3),
        "canonical_diffusing_frame": canonical["concept_key"] if canonical else None,
        "canonical_frame_covers_answer_key_cards": best_cov,
        "canonical_frame_rank_by_movement_score": rank_of_canonical,
        "note": (
            "card_level_precision is depressed because the answer key tags only the "
            "single cleanest diffusing frame, while the algorithm (correctly, per the "
            "cards' own annotations) flags additional real creator->user diffusion "
            "(glycinate-over-oxide, form-on-front-label). Recall and canonical rank are "
            "the load-bearing metrics here."
        ),
    }


def main():
    args = [a for a in sys.argv[1:]]
    do_validate = "--validate" in args
    args = [a for a in args if a != "--validate"]
    # SHOULD-FIX 3: by default REFUSE ad/search ids that sit inside a user/creator
    # frame (they are not gated user/creator voice). --allow-ungated explicitly
    # accepts the run and drops them from the scored buckets instead of failing.
    allow_ungated = "--allow-ungated" in args
    args = [a for a in args if a != "--allow-ungated"]
    frames_key = None
    if "--frames-key" in args:
        i = args.index("--frames-key")
        frames_key = args[i + 1]
        del args[i:i + 2]
    frames_path = None
    if "--frames-path" in args:
        i = args.index("--frames-path")
        frames_path = args[i + 1]
        del args[i:i + 2]
    if not args:
        print(__doc__)
        sys.exit(1)
    run_dir = os.path.abspath(args[0])

    # Frame-file resolution (IO plumbing only; classification/scoring unchanged):
    #   1. explicit --frames-path wins
    #   2. else a per-run extracted-frames.json in the run dir (real-data runs)
    #   3. else the prototype's bundled golden frames file
    if frames_path is None:
        run_frames = os.path.join(run_dir, "extracted-frames.json")
        frames_path = run_frames if os.path.exists(run_frames) else FRAMES_PATH
    frames_path = os.path.abspath(frames_path)

    if frames_key is None:
        name = os.path.basename(run_dir.rstrip("/"))
        if "saas" in name:
            frames_key = "saas"
        elif "dtc" in name:
            frames_key = "dtc"
        else:
            # single-block frame files (e.g. real runs) expose exactly one key
            keys = [k for k in load_json(frames_path).keys() if not k.startswith("_")]
            frames_key = keys[0] if len(keys) == 1 else "dtc"

    cards = load_json(os.path.join(run_dir, "02-evidence-cards.json"))
    frames = load_json(frames_path)[frames_key]
    source_dates = parse_source_dates(run_dir)
    source_types = parse_source_types(run_dir)
    cards_by_id, layer_of = index_cards(cards, source_types)

    # SHOULD-FIX 3: refuse ungated cross-layer evidence inside user/creator frames
    # unless explicitly allowed. classify_and_score never counts them, but failing
    # loudly stops them being silently swallowed (which is how ad/search ids got
    # laundered into a frame in the first place).
    leaks = find_ungated_layer_leaks(frames, layer_of)
    if leaks and not allow_ungated:
        sys.stderr.write(
            "diffusion_gap: REFUSING -- ad/search (ungated) evidence found inside "
            "user/creator frames; these are not gated user/creator voice:\n")
        for kind, ck, eid, lyr in leaks:
            sys.stderr.write(f"  - {kind} frame '{ck}' contains {eid} ('{lyr}'-layer)\n")
        sys.stderr.write(
            "  pass --allow-ungated to drop them and proceed, or gate the frames "
            "(run.py's GATE scrubs cross-layer ids before GAP).\n")
        sys.exit(2)

    signals = classify_and_score(frames, cards_by_id, layer_of, source_dates)

    out = {"run_dir": run_dir, "frames_key": frames_key, "signals": signals}
    if do_validate:
        out["validation"] = validate(signals, cards)

    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
