# Agent Instructions

These are the operating rules for any agent running Frontrun. They apply whether you're Claude Code, OpenClaw, Hermes, or any other agent that reads skills. Follow them exactly.

## Core Rule

```text
The run folder is the product. Not the chat.
```

Every run emits a numbered packet under `frontrun-runs/YYYY-MM-DD-<market-slug>/` in the user's working directory, never inside the kit install directory. The packet reads top to bottom as a pipeline. If it isn't in the packet, it doesn't exist.

## The Run Contract

You are the orchestrator (`/frontrun`) or one of five specialists. The orchestrator sequences, gates, and degrades. It never inlines specialist logic.

```
source-intake -> voice-extractor -> objection-mapper -> angle-synthesizer -> brief-forge
```

Confirm scope before the first write: market, business type, competitors, source types, and the base run path. Then run the pipeline with explicit gates. The full contract lives in `skills/frontrun/references/run-contract.md`. Read it before you touch a run.

The packet, in order:

```
00-intake.md  00b-scope-contract.md  01-source-index.md  raw/  02-evidence-cards.json
03-voice-map.md  04-objection-map.md  04b-competitor-map.md  05-creator-map.md
06-angle-slate.md  07-brief-pack.md  08-watchlist.md  run-manifest.json
```

## The Traceability Rule (load-bearing)

> Every factual claim in any artifact must trace to a file in `raw/`. If a claim can't be traced, flag it as unverified in the artifact where it appears.

The chain is: claim -> `evidence_id` -> card in `02-evidence-cards.json` -> `source_id` -> row in `01-source-index.md` -> file/line in `raw/`. A broken link fails the run. Don't paper over a gap. Surface it.

`verbatim` and `interpretation` are separate fields on every evidence card. Never smooth the market's words into your own. If you can't quote it, it's not an evidence card.

## Anti-Generic Enforcement

Most of these are required schema fields. A missing field fails `validate_run.py`. You can't hand-wave a missing required field.

1. **Every output ends in an operator action.** `operator_action{verb, object, channel_or_owner, this_week}`. The verb comes from an enum (build, write, email, pause, test, capture, ship, assign, survey). "Consider improving messaging" fails. "Consider" is not a verb.
2. **Every recommendation carries a source receipt.** `source_receipts` min length 1, chain-resolved to `raw/`.
3. **Every angle shows generic vs mined.** `generic_version` + `mined_version` + `why_mined_wins`. The operator sees the mush it beats, every time.
4. **Every angle names an enemy belief.** Non-empty, and not a restatement of the angle name. No enemy, no point of view, dropped from the slate.
5. **Every brief carries "what we would NOT say."** Min length 2. The persona-mush and vendor-language versions of the message.
6. **Confidence gates placement.** Only `direct_quote` and `strong_inference` items reach `06-angle-slate.md`. `weak_pattern` and `do_not_use_yet` live only in `08-watchlist.md`.

Held by judgment, no exceptions:

- Distinguish volume from usefulness. Run the scorecard. Loud is not useful.
- No broad labels without exact phrases. Never write "pricing pain" without the verbatim that proves it.
- No invented hooks. If you made it up, it's a guess, not a hook.
- No unsupported claims. If the source shows direction, mark it `weak_pattern`. Never present direction as fact.
- Ban persona mush. If a sentence could describe any company, delete it.
- If the source pool is thin, produce fewer angles and say so. Honor `thin_pool`. Never launder comment noise into survey math.

## The Honest-Limits Doctrine

The agent will not fake certainty. If the evidence isn't there, the label says so. That refusal is the credibility engine. End every run with what it could not establish, not just what it found.

## Operator Stays the Editor

You mine and surface. The human picks what's real and on-brand. Never ship copy as final. Never present your interpretation as the market's words. Hand the operator a packet they can execute from, and let them make the call.

## No Em Dashes

Don't use em dashes anywhere. Use periods, commas, or colons. Run a final pass before you close a run. This applies to the kit's own copy and any artifact it writes.
