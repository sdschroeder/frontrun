# Polarity / Layer-Leak Guard -- integration note

> The module now lives at `frontrun_core/polarity_guard.py` (promoted out of this
> prototypes/ folder into the real package). Run it as
> `python3 frontrun_core/polarity_guard.py <run-dir>` or import
> `from frontrun_core import polarity_guard`. The optional OpenAI key is
> discovered via `frontrun_core.keys` (real env first, then the repo-local `.env`).

`polarity_guard.py` is a **gate that runs before** a frame is promoted as a
clean "diffusing" signal by `diffusion_gap.py`. It does not modify
`diffusion_gap.py` and reads the same two inputs (`02-evidence-cards.json`,
`extracted-frames.json`). It writes `guard-report.json` + `guard-report.md` into
the run dir.

## Why it exists

The diffusion-gap thesis pays a 0.35 "diffusing premium" to any creator-minted
`concept_key` that also shows up in user voice. The single most dangerous way to
get a *fake* premium is to merge **opposite-polarity** echoes under one frame:

- creators: magnesium glycinate FIXES the 3am wake-up
- a Reddit faction: glycinate CAUSES the 3am wake-up

If both count as one "3am" frame diffusing, the brief tells the brand to run an
angle the market actively contradicts. The guard catches that and any case where
**ad / competitor copy** is being counted as organic user/creator reach.

## What it checks

1. **In-frame polarity (BLOCK on split).** For every frame that
   `diffusion_gap.py` would classify as diffusing (creator key with user
   echoes), it signs the creator claim and each user echo and flags
   `POLARITY_SPLIT` if any echo is subject-attached opposite. Object-attachment
   logic prevents false splits when a negative is about a *foil* form ("oxide
   failed me" under a glycinate-over-oxide frame, "glycinate gave me a hangover
   so I switched to threonate" under a threonate frame). Splits get a proposed
   two-frame decomposition (positive frame + counter-narrative).

2. **Cross-frame object collision (WARN, or BLOCK if merged).** Re-links frames
   by shared *outcome* object (3am-wakeup, anxiety, grogginess, juggling) even
   when the extractor correctly kept them under two `concept_key`s. A *managed*
   split (separate keys) is correct and only WARNs (surface the
   counter-narrative). A *merged* split (one key carrying both polarities) is the
   regression case and BLOCKs.

3. **Layer leak.**
   - HARD (BLOCK): an `ad`/`search` evidence id sitting inside a frame counted as
     user/creator diffusion reach.
   - SOFT (WARN): a competitor ad running an organic user pain as copy
     (TryAlveta's "stop juggling bottles" == `multi-form-blend-one-cap`). Not
     diffusion reach; a "competitor already here" warning.

## Gate semantics / exit codes

| gate | meaning | exit |
| --- | --- | --- |
| BLOCK | in-frame split, merged collision, or ad inside a frame | 2 |
| WARN  | managed counter-narrative and/or competitor-ad collision present | 0 |
| PASS  | clean | 0 |

## Wiring it in

Run it as a pre-promotion step. Suggested wrapper (not added to
`diffusion_gap.py` so the two stay decoupled):

```sh
python3 frontrun_core/polarity_guard.py "$RUN_DIR" || {
  echo "polarity guard BLOCKED promotion -- see guard-report.md"
  exit 1
}
python3 frontrun_core/diffusion_gap.py "$RUN_DIR"
```

On a BLOCK, before promoting:
- apply the `proposed_decomposition` (split the frame into the positive frame +
  a `-COUNTER` frame), then re-run; or
- remove the leaked ad/search id from the frame's `evidence_ids`.

On a WARN, promotion of the positive frame is fine, but the brief must carry the
counter-narrative as a "where you're exposed" note and must not fold the
competitor-ad volume into organic diffusion reach.

## LLM assist

Optional. Reads `OPENAI_API_KEY` via `frontrun_core.keys` (real env first, then
the repo-local `.env`; text via `urllib`, no SDK). Used only on **borderline**
pairs (a side abstained,
or the object-attachment heuristic flipped a negative). Absent key -> heuristic
-only, which is the primary path. `--no-llm` forces heuristic-only.

## False-positive posture

Deliberately conservative on the BLOCK path: a false split only delays a
promotion, a missed split ships a contradicted angle. The object-attachment +
migration-destination + clause-level subject logic exists specifically to keep
section 1 from false-blocking aligned diffusing frames (it took three real
false positives on this run -- oxide-failed, glycinate-switched-to-threonate x2
-- to zero). Residual FP risk is on novel phrasings of "switched away from the
subject form" the migration lexicon doesn't cover; those would surface as a
section-1 split with the foil form named in `echo_forms`, which is auditable.
