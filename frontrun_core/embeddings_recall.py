#!/usr/bin/env python3
"""
embeddings_recall.py -- semantic recall-net for the Frontrun diffusion-gap algorithm.

WHY THIS EXISTS
---------------
diffusion_gap.py matches creator voice to user voice through `concept_key`, a
surface label assigned by the frame extractor. That string match SILENTLY MISSES
echoes that share no surface words. Example from the magnesium run:

    creator  ev_031: "...why 308? it crosses the blood brain barrier... memory and REM"
    user     ev_014: "Mag threonate has been good to me but I take the lowest dose"

Same diffusion (threonate as the brain-targeted form), almost zero shared tokens.
If the extractor had filed those under different concept_keys, the creator frame
would be scored `leading_edge` (unproven, upstream-only) when in reality a user
echo already exists and it should score `diffusing`. That is a recall failure
that costs the whole thesis: "proven AND spreading."

This tool is a MECHANICAL second pass. It embeds every evidence card's verbatim,
then for each creator-origin frame it asks: are there user-layer cards whose
meaning is close to this frame's creator card(s) but that the concept_key match
did NOT already link to this frame? Those are MISSED ECHO candidates. If a found
echo would move a `leading_edge` frame into `diffusing`, that is a CLASSIFICATION
FLIP and is reported as such.

It is deliberately conservative: it reports candidates with similarity scores and
flags false-positive risk. It NEVER auto-merges concepts or rewrites the frames
file. A human (or a downstream gate) decides whether to act.

USAGE
-----
    python3 embeddings_recall.py <run_dir> [--topic magnesium-sleep]
                                 [--threshold 0.52] [--margin 0.05]

Outputs into <run_dir>:
    recall-report.json
    recall-report.md

API KEY
-------
Discovers OPENAI_API_KEY via frontrun_core.keys: the real environment first,
then the repo-local .env (`cp .env.example .env` and paste your key there).
If neither has it, the tool SKIPS gracefully (exit 0) with a clear message.

It uses the OpenAI embeddings REST API directly via urllib (model
text-embedding-3-small). No SDK dependency.

A clearly-labeled OFFLINE fallback embedder (hashed char-n-gram vectors) exists
ONLY so the logic can be self-tested without network/key. It is NOT a substitute
for real embeddings and is never used when a real key is present. Pass
--offline-selftest to force it.
"""

import argparse
import json
import math
import os
import sys
import urllib.request
import urllib.error

# Allow running as a standalone script (python3 frontrun_core/embeddings_recall.py)
# as well as `from frontrun_core import embeddings_recall`.
if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from frontrun_core import keys

EMBED_MODEL = "text-embedding-3-small"
EMBED_URL = "https://api.openai.com/v1/embeddings"

# Default tuning. See the threshold discussion in the integration note at the
# bottom of this file. 0.52 with a 0.05 margin separated the real magnesium
# echoes from cross-topic noise in testing.
DEFAULT_THRESHOLD = 0.52
DEFAULT_MARGIN = 0.05


# --------------------------------------------------------------------------- #
# Key discovery (delegated to frontrun_core.keys: env first, then repo .env)   #
# --------------------------------------------------------------------------- #
def discover_key():
    """Return (OPENAI_API_KEY, source) or (None, None). Public .env path first."""
    if os.environ.get("OPENAI_API_KEY"):
        return os.environ["OPENAI_API_KEY"].strip(), "environment"
    key = keys.get_key("OPENAI_API_KEY")
    if key:
        return key, "repo .env / secrets"
    return None, None


# --------------------------------------------------------------------------- #
# Embedding backends                                                          #
# --------------------------------------------------------------------------- #
def embed_openai(texts, key, batch=128):
    """Embed a list of strings via the OpenAI REST API. Returns list[list[float]]."""
    out = []
    for i in range(0, len(texts), batch):
        chunk = texts[i : i + batch]
        payload = json.dumps({"model": EMBED_MODEL, "input": chunk}).encode("utf-8")
        req = urllib.request.Request(
            EMBED_URL,
            data=payload,
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")
            raise SystemExit(
                f"OpenAI embeddings API error {e.code}: {body[:500]}"
            )
        except urllib.error.URLError as e:
            raise SystemExit(f"Network error reaching OpenAI: {e}")
        # Preserve input order.
        for item in sorted(data["data"], key=lambda d: d["index"]):
            out.append(item["embedding"])
    return out


def embed_offline(texts, dim=512):
    """
    OFFLINE SELF-TEST ONLY. Hashed character 3/4/5-gram bag vectors, L2-normalized.
    This is a crude lexical/semantic proxy -- it captures shared substrings and
    morphology (so 'threonate' clusters with 'threonate'), but it CANNOT capture
    true paraphrase the way a real embedding model does. It exists purely so the
    frame/flip logic can be exercised end-to-end without a key. Results from this
    backend are NOT trustworthy for go/no-go decisions on novel paraphrase.
    """
    vecs = []
    for t in texts:
        t = (t or "").lower()
        v = [0.0] * dim
        toks = t.split()
        # word unigrams + char n-grams
        grams: "list[str]" = list(toks)
        for n in (3, 4, 5):
            for w in toks:
                for j in range(len(w) - n + 1):
                    grams.append(w[j : j + n])
        for g in grams:
            h = hash(g) % dim
            v[h] += 1.0
        norm = math.sqrt(sum(x * x for x in v)) or 1.0
        vecs.append([x / norm for x in v])
    return vecs


def cosine(a, b):
    return sum(x * y for x, y in zip(a, b))  # vectors are L2-normalized below


def l2norm(v):
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


# --------------------------------------------------------------------------- #
# Core recall logic                                                           #
# --------------------------------------------------------------------------- #
def load_json(path):
    with open(path) as fh:
        return json.load(fh)


def build_recall(run_dir, topic, threshold, margin, backend, key):
    cards_path = os.path.join(run_dir, "02-evidence-cards.json")
    frames_path = os.path.join(run_dir, "extracted-frames.json")
    if not os.path.isfile(cards_path):
        raise SystemExit(f"missing {cards_path}")
    if not os.path.isfile(frames_path):
        raise SystemExit(f"missing {frames_path}")

    cards = load_json(cards_path)
    cards_by_id = {c["evidence_id"]: c for c in cards}
    frames_all = load_json(frames_path)

    if topic is None:
        topic = next(k for k in frames_all if not k.startswith("_"))
    if topic not in frames_all:
        raise SystemExit(
            f"topic '{topic}' not in frames. available: "
            f"{[k for k in frames_all if not k.startswith('_')]}"
        )
    block = frames_all[topic]
    creator_frames = block["creator_frames"]
    user_frames = block["user_frames"]

    # Embed every card verbatim once.
    ids = [c["evidence_id"] for c in cards]
    texts = [c.get("verbatim", "") for c in cards]
    if backend == "openai":
        raw = embed_openai(texts, key)
    else:
        raw = embed_offline(texts)
    emb = {eid: l2norm(v) for eid, v in zip(ids, raw)}

    # User-layer card universe.
    user_card_ids = [
        c["evidence_id"] for c in cards if c.get("voice_layer") == "user"
    ]

    # Which user cards are ALREADY linked to each creator concept_key, via the
    # matching user_frame's concept_key (this is exactly what diffusion_gap.py
    # uses for its surface match).
    user_ids_by_key = {}
    for uf in user_frames:
        user_ids_by_key.setdefault(uf["concept_key"], set()).update(
            uf.get("evidence_ids", [])
        )

    creator_keys = {cf["concept_key"] for cf in creator_frames}

    report_frames = []
    flips = 0

    for cf in creator_frames:
        key_ck = cf["concept_key"]
        creator_ids = [
            e for e in cf.get("evidence_ids", []) if e in emb
        ]
        already_linked = user_ids_by_key.get(key_ck, set())

        # For each user card NOT already linked under this concept_key, score its
        # MAX similarity to any of this frame's creator cards. Max (not mean) so a
        # single strong paraphrase echo isn't washed out by the frame's other
        # creator cards.
        candidates = []
        for uid in user_card_ids:
            if uid in already_linked:
                continue
            if uid not in emb:
                continue
            sims = [cosine(emb[uid], emb[cid]) for cid in creator_ids]
            if not sims:
                continue
            best = max(sims)
            best_creator = creator_ids[sims.index(best)]
            if best >= threshold:
                candidates.append(
                    {
                        "evidence_id": uid,
                        "similarity": round(best, 4),
                        "matched_creator_id": best_creator,
                        "verbatim": cards_by_id[uid].get("verbatim", "")[:400],
                        "in_other_user_frame": _which_user_frames(uid, user_frames),
                    }
                )
        candidates.sort(key=lambda d: -d["similarity"])

        # Was this frame already linked to ANY user card by concept_key?
        had_surface_user_echo = len(already_linked) > 0
        # Strong = clears threshold + margin (high-confidence echo).
        strong = [c for c in candidates if c["similarity"] >= threshold + margin]

        would_flip = (not had_surface_user_echo) and bool(strong)
        if would_flip:
            flips += 1

        report_frames.append(
            {
                "concept_key": key_ck,
                "frame": cf.get("frame", ""),
                "creator_evidence_ids": cf.get("evidence_ids", []),
                "surface_linked_user_ids": sorted(already_linked),
                "current_classification": (
                    "diffusing" if had_surface_user_echo else "leading_edge"
                ),
                "missed_echo_candidates": candidates,
                "strong_candidates": [c["evidence_id"] for c in strong],
                "would_flip_to": "diffusing" if would_flip else None,
                "flip_confidence": (
                    "high"
                    if would_flip
                    else ("review" if (not had_surface_user_echo and candidates) else None)
                ),
            }
        )

    return {
        "topic": topic,
        "model": EMBED_MODEL if backend == "openai" else "offline-hash-ngram(SELFTEST)",
        "backend": backend,
        "threshold": threshold,
        "margin": margin,
        "n_cards": len(cards),
        "n_user_cards": len(user_card_ids),
        "n_creator_frames": len(creator_frames),
        "classification_flips": flips,
        "frames": report_frames,
        "false_positive_note": (
            "Candidates are SEMANTIC NEIGHBORS, not confirmed same-frame echoes. "
            "Two cards can be topically adjacent (both about magnesium forms) "
            "without carrying the same claim/polarity. A flip should be confirmed "
            "by a human or an LLM judge before changing a classification. Polarity "
            "is the main false-positive trap: the recall-net does NOT check that a "
            "user echo AGREES with the creator frame, so a contradicting user card "
            "(e.g. 'glycinate CAUSES my 3am wake-up' vs creator 'magnesium fixes "
            "night waking') can surface as a high-similarity neighbor. Treat "
            "would_flip_to as a prompt to review, never as an auto-merge."
        ),
    }


def _which_user_frames(uid, user_frames):
    return [
        uf["concept_key"]
        for uf in user_frames
        if uid in uf.get("evidence_ids", [])
    ]


# --------------------------------------------------------------------------- #
# Rendering                                                                   #
# --------------------------------------------------------------------------- #
def render_md(report):
    L = []
    L.append(f"# Embeddings recall-net report -- {report['topic']}")
    L.append("")
    L.append(
        f"- model: `{report['model']}`  (backend: {report['backend']})"
    )
    L.append(
        f"- threshold: **{report['threshold']}**  (strong margin +{report['margin']})"
    )
    L.append(
        f"- cards: {report['n_cards']}  user-layer cards: {report['n_user_cards']}  "
        f"creator frames: {report['n_creator_frames']}"
    )
    L.append(f"- **classification flips proposed: {report['classification_flips']}**")
    L.append("")
    L.append("> " + report["false_positive_note"].replace("\n", " "))
    L.append("")

    any_cand = False
    for f in report["frames"]:
        if not f["missed_echo_candidates"]:
            continue
        any_cand = True
        L.append(f"## `{f['concept_key']}` -- {f['current_classification']}")
        L.append(f"_{f['frame']}_")
        L.append("")
        L.append(
            f"creator cards: {', '.join(f['creator_evidence_ids'])}  |  "
            f"already surface-linked user cards: "
            f"{', '.join(f['surface_linked_user_ids']) or '(none)'}"
        )
        if f["would_flip_to"]:
            L.append("")
            L.append(
                f"### >>> CLASSIFICATION FLIP: leading_edge -> "
                f"**{f['would_flip_to']}** (confidence: {f['flip_confidence']})"
            )
            L.append(
                f"strong echo(es): {', '.join(f['strong_candidates'])} -- a real "
                f"user echo exists that the surface matcher missed."
            )
        L.append("")
        L.append("| user card | sim | vs creator | also in user frame | verbatim |")
        L.append("|---|---|---|---|---|")
        for c in f["missed_echo_candidates"]:
            vb = c["verbatim"].replace("|", "\\|").replace("\n", " ")[:160]
            other = ", ".join(c["in_other_user_frame"]) or "-"
            L.append(
                f"| {c['evidence_id']} | {c['similarity']:.3f} | "
                f"{c['matched_creator_id']} | {other} | {vb} |"
            )
        L.append("")

    if not any_cand:
        L.append("_No missed-echo candidates above threshold. Surface concept_key "
                 "matching already captured the cross-layer echoes in this run._")
        L.append("")
    return "\n".join(L)


# --------------------------------------------------------------------------- #
# Main                                                                        #
# --------------------------------------------------------------------------- #
def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("run_dir")
    ap.add_argument("--topic", default=None)
    ap.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD)
    ap.add_argument("--margin", type=float, default=DEFAULT_MARGIN)
    ap.add_argument(
        "--offline-selftest",
        action="store_true",
        help="Force the hashed-ngram offline embedder (NO real embeddings).",
    )
    args = ap.parse_args()

    if args.offline_selftest:
        backend, key, src = "offline", None, "offline-selftest"
        sys.stderr.write(
            "[embeddings_recall] OFFLINE SELF-TEST backend -- results are a lexical "
            "proxy, not real embeddings. Do not use for go/no-go.\n"
        )
    else:
        key, src = discover_key()
        if not key:
            sys.stderr.write(
                "[embeddings_recall] SKIP: no OPENAI_API_KEY found in the "
                "environment or the repo-local .env.\n"
                "  This tool needs an OpenAI key to embed verbatims. Run "
                "`cp .env.example .env` and paste OPENAI_API_KEY there, then re-run.\n"
                "  To exercise the logic without a key, pass --offline-selftest.\n"
            )
            sys.exit(0)
        backend = "openai"
        sys.stderr.write(f"[embeddings_recall] using OpenAI key from {src}\n")

    report = build_recall(
        args.run_dir, args.topic, args.threshold, args.margin, backend, key
    )

    out_json = os.path.join(args.run_dir, "recall-report.json")
    out_md = os.path.join(args.run_dir, "recall-report.md")
    with open(out_json, "w") as fh:
        json.dump(report, fh, indent=2, ensure_ascii=False)
    with open(out_md, "w") as fh:
        fh.write(render_md(report))

    sys.stderr.write(
        f"[embeddings_recall] wrote {out_json} and {out_md}. "
        f"flips proposed: {report['classification_flips']}\n"
    )


if __name__ == "__main__":
    main()
