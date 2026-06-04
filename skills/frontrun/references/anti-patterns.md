# Anti-Patterns

The rules that keep Frontrun from becoming another VOC summarizer. Most are enforced as required schema fields, so a run that breaks them fails `validate_run.py`. The rest are judgment the orchestrator and specialists must hold.

## Enforced by schema (a missing field fails the run)

1. **Every output ends in an operator action.** `operator_action{verb, object, channel_or_owner, this_week}`. The verb is from an enum (build, write, email, pause, test, capture, ship, assign, survey). "Consider improving messaging" fails: "consider" is not a verb.
2. **Every recommendation carries a source receipt.** `source_receipts` has min length 1; each `evidence_id` chain-resolves to `raw/`.
3. **Every angle shows generic vs mined.** `generic_version` + `mined_version` + `why_mined_wins`. The operator sees the mush it beats, every time.
4. **Every angle names an enemy belief.** `enemy_belief` non-empty and not a restatement of the angle. No enemy, no point of view, dropped from slate.
5. **Every brief carries "What We Would NOT Say."** `what_we_would_NOT_say` min length 2 - the persona-mush and vendor-language versions of this message.
6. **Verbatim is separate from interpretation.** Two fields on the card. Never smooth the market's words into the agent's.

## Held by judgment (the specialists must obey)

- **Distinguish volume from usefulness.** Run the scorecard. Loud is not useful.
- **No broad labels without exact phrases.** Never write "pricing pain" without the verbatim that proves it.
- **No invented hooks.** Hooks trace to market language or a creator mechanic. If you made it up, it is not a hook, it is a guess.
- **No unsupported claims.** If the source only shows a direction, mark it directional (`weak_pattern`). Never present direction as fact.
- **No strategy summary without briefs.** "Insights" with no operator action are banned.
- **Ban persona mush.** Forbidden: "busy founders want efficiency", "customers value authenticity", "marketers need better insights." If a sentence could describe any company, delete it.
- **If the source pool is thin, produce fewer angles and say so.** Honor `thin_pool`. Never launder comment noise into survey math.

## Banned phrases (the validator spot-checks these in brief copy)

If a brief's own copy contains one of these AND the same phrase appears in its `what_we_would_NOT_say` list, the validator throws a contradiction error. More broadly, these are vendor language the kit exists to replace:

```
actionable insights
single source of truth
busy founders want efficiency
customers value authenticity
seamless
robust
synergy
elevate
unlock
leverage (as a verb)
supercharge
game-changer
next-gen
best-in-class
```

## The honest-limits doctrine

The agent will not fake certainty. If the evidence isn't there, the label says so. That refusal IS the credibility engine. Always end a run with what it could not establish, not just what it found.

## Writing voice (the kit's own copy and the newsletter)

- No em dashes. Run a final pass. Use periods, commas, or colons.
- Lowercase section headers; CAPS sparingly for emphasis; contractions; short paragraphs; specific numbers, never round hype.
- The operator stays the editor. The agent mines and surfaces; the human picks what is real and on-brand.
