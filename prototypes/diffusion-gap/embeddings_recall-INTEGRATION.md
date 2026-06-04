# Embeddings recall-net -- integration note

> The module now lives at `frontrun_core/embeddings_recall.py` (promoted out of
> this prototypes/ folder into the real package). Run it as
> `python3 frontrun_core/embeddings_recall.py <run-dir>` or import
> `from frontrun_core import embeddings_recall`. Key discovery is centralized in
> `frontrun_core.keys` (real env first, then the repo-local `.env`).

`embeddings_recall.py` is a standalone semantic second pass over a Frontrun run.
It does NOT modify `diffusion_gap.py`, the frames file, or the cards. It reads a
run dir and writes `recall-report.json` + `recall-report.md`.

## What it catches

`diffusion_gap.py` matches creator voice to user voice through `concept_key`, a
surface label the frame extractor assigns. That string match silently misses
echoes that share no surface words. The recall-net embeds every card's verbatim
(`text-embedding-3-small`, REST via urllib, no SDK) and, for each creator frame,
finds user-layer cards whose meaning is close to the frame's creator card(s) but
that the `concept_key` match did NOT already link. Those are missed-echo
candidates. A candidate that would move a `leading_edge` frame (no surface user
echo) into `diffusing` is reported as a **classification flip**.

## Where it runs in the pipeline

```
collect -> 02-evidence-cards.json
extract -> extracted-frames.json   (concept_key cross-layer match)
score   -> diffusion_gap.py        (leading_edge / diffusing / established)
RECALL  -> embeddings_recall.py    (semantic second pass, this tool)   <-- NEW
gate    -> human / LLM judge confirms any proposed flip, then re-scores
```

Run it AFTER `extracted-frames.json` exists and ideally right after
`diffusion_gap.py`, because its job is to second-guess the recall of the
surface matcher before a human trusts the `leading_edge` calls. A frame scored
`leading_edge` is the expensive error: it says "creators are minting this, users
haven't picked it up yet" (a frontrun bet). If a user echo actually existed and
was missed, the bet is wrong. The recall-net is the cheap insurance against that.

It is a REVIEW aid, not an auto-merge. It never rewrites frames. A proposed flip
is a prompt for a human or an LLM judge to confirm same-claim + same-polarity,
then optionally add the `evidence_id` to the matching user frame and re-run
`diffusion_gap.py`.

## Key

`OPENAI_API_KEY` via `frontrun_core.keys`: real env first, then the repo-local
`.env`. If neither has it, the tool skips gracefully (exit 0, clear message).
`--offline-selftest` forces a hashed-ngram lexical proxy for wiring tests ONLY
-- it cannot judge paraphrase and must never be used for go/no-go.

## Threshold

Default `--threshold 0.52`, strong margin `--margin 0.05` (flip requires >= 0.57).
`text-embedding-3-small` cosines run high and compressed; topically-adjacent
magnesium cards already sit ~0.40-0.50, so a flip threshold below ~0.55 will pull
in same-topic-different-claim neighbors. Tune per topic on the first run by
eyeballing `recall-report.md`: the strong band should contain paraphrases of the
SAME claim, not merely the same subject. Raise the threshold if unrelated-claim
neighbors appear in the strong band; lower it only if a known true paraphrase is
being missed.

## False-positive risk (read before acting on a flip)

The recall-net measures semantic NEIGHBORHOOD, not agreement. It does not check
polarity. The clearest trap in the magnesium run: the user counter-frame
"glycinate CAUSES my 3am wake-up" (ev_025/ev_026) is a close neighbor of the
creator "magnesium FIXES night waking" frame -- opposite claim, similar words.
If that surfaced as a flip it would manufacture a fake diffusion signal by
merging contradictory claims. So: every flip must pass a same-claim AND
same-polarity confirmation (human or a cheap LLM yes/no judge) before any
`evidence_id` is added to a user frame. Default posture is conservative: report
with scores, never auto-merge.
