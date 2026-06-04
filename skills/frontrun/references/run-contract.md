# Run Contract

The run folder is the product. Not the chat. Every Frontrun run emits a numbered packet that reads top to bottom as a pipeline.

## Base path

Runs are written to the **current working directory**, never inside the kit install directory:

```
frontrun-runs/YYYY-MM-DD-<market-slug>/
```

Confirm the base path with the user before the first write. `<market-slug>` is lowercase, hyphenated, `@` dropped from any handles.

## The packet

```
frontrun-runs/YYYY-MM-DD-<market-slug>/
  00-intake.md            scope: market, business type, sources in/out, competitors, audience, confidence limits, goal
  00b-scope-contract.md   corpus-sufficiency gate: source_count, distinct_source_types, recency window, thin_pool, corpus_limitation_note
  01-source-index.md      every source: src_id, source_type, platform, url/path, date, reliability, public|private|anonymized
  raw/                    unpolished source excerpts/files. source-001.md, source-002.md ...
  02-evidence-cards.json  array of voice evidence cards. Validates against voice-evidence-card.schema.json.
  03-voice-map.md         FORWARD: desires, myths, enemy beliefs, buying language, emotional language. (what to SAY)
  04-objection-map.md     DEFENSIVE: objections, anxieties, workarounds, trust gaps, trigger events. (what to ANSWER)
  04b-competitor-map.md   per competitor: known_for, frustration_points, claim_they_own, where_not_to_attack, wedge, switch_trigger
  05-creator-map.md       per creator: lane, audience_fit, amplified_language, hooks_formats, recommendation, reason
  06-angle-slate.md       RANKED, SCORED opportunities. Only direct_quote / strong_inference. Each validates as a market-voice-run "opportunity".
  07-brief-pack.md        6 one-shot action briefs. Each ends in an operator action with >=1 receipt.
  08-watchlist.md         SERIAL artifact: rising phrases + delta_vs_last_run, creators framing the category, noise_to_ignore
  run-manifest.json       counts, distributions, thin_pool, files present/missing, validation_status. Validates against run-manifest.schema.json.
```

## The traceability rule (load-bearing)

> Every factual claim in any artifact must trace to a file in `raw/`. If a claim cannot be traced, it must be flagged as unverified in the artifact where it appears.

The chain is: claim → `evidence_id` → card in `02-evidence-cards.json` → `source_id` → row in `01-source-index.md` → file/line in `raw/`. `validate_run.py` walks this chain. A broken link fails the run.

## Voice-map vs objection-map boundary

These two artifacts overlap unless you hold the line mechanically:

- **03-voice-map.md is FORWARD-looking** - what the market wants you to *say*: desires, myths, enemy beliefs, buying language, charged words.
- **04-objection-map.md is DEFENSIVE** - what you must *answer*: friction, anxiety, workarounds, trust gaps, trigger events.

If a cluster could go in either, ask: does it tell us what to *say* (voice) or what to *answer* (objection)? Never write the same cluster twice.

## Confidence gating across artifacts

- `06-angle-slate.md` carries **only** `direct_quote` and `strong_inference` items.
- `weak_pattern` and `do_not_use_yet` items live **only** in `08-watchlist.md`.
- This is mechanical separation of "ready to use" from "keep watching." The validator enforces it.

## Thin-pool honesty

Canonical thresholds (the single source of truth for the whole kit; `validate_run.py`, `source-intake`, the examples, and the README all cite these): a pool is **thin** when it has **fewer than 12 sources OR fewer than 3 distinct source types.** Cross-channel recurrence on the top items is a soft signal on top of that, not part of the hard threshold.

If `run-manifest.json.thin_pool == true`:
- cap `06-angle-slate.md` at 3 angles,
- `00b-scope-contract.md` must carry a `corpus_limitation_note` stating the limit in plain language,
- never launder comment noise into survey math (no "73% of customers" from 40 comments).

## raw/ naming

`<source>-<type>-<id>.md` or the imported file's own name. One source file may yield multiple evidence cards; every card points back to the source's `src_id`.
