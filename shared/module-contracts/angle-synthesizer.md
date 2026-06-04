# angle-synthesizer contract

the fourth specialist. scores every candidate opportunity on the six-dimension scorecard, applies the promotion gate, and writes the ranked angle slate. this is where volume-as-insight dies: a 3-mention specific item outranks a 47-mention generic one, by math. also writes the watchlist, the run's only serial artifact.

Input:
- `02-evidence-cards.json` (required) - the receipts.
- `03-voice-map.md`, `04-objection-map.md`, `04b-competitor-map.md`, `05-creator-map.md` (required) - the clustered material to synthesize from.
- `00b-scope-contract.md` (required) - to read `thin_pool` and honor the cap.
- optional `previous_run_dir` - to compute `delta_vs_last_run` in the watchlist.

Output artifacts:
- `06-angle-slate.md` - ranked, scored opportunities.
- `08-watchlist.md` - rising phrases, creators framing the category, noise to ignore, plus `delta_vs_last_run`.

Required fields:
- each opportunity validates as a market-voice-run "opportunity": `angle_name`, `thesis`, `enemy_belief`, `generic_version`, `mined_version`, `why_mined_wins`, `proof_object`, `best_use_case`, `proof_gap`, `confidence`, `scored_dimensions`, `ranked_score`, `source_receipts` (min 1), `what_we_would_NOT_say` (min 2), `operator_action`.
- `scored_dimensions`: all six ints 1-5. `ranked_score = (sum of six) * ((specificity + commercial_intent + differentiation) / 15)`.
- `enemy_belief` non-empty and not a restatement of `angle_name`.
- `confidence` on the slate is only direct_quote or strong_inference.
- `08-watchlist.md` holds every weak_pattern / do_not_use_yet item and a `delta_vs_last_run` block.

Executable owner:
- the `angle-synthesizer` skill (LLM judgment for scoring and synthesis), constrained by `scoring-rubric.md` and the market-voice-run schema.
- `scripts/validate_run.py` recomputes `ranked_score` from `scored_dimensions` and fails on a mismatch; enforces the promotion gate and the confidence split.

Failure mode:
- an item may not reach the slate on recurrence alone. gate: `specificity >= 4 AND (commercial_intent >= 4 OR differentiation >= 4)`. fails the gate -> route to `08-watchlist.md` or drop.
- if `thin_pool == true`, cap the slate at 3 angles and rely on the `corpus_limitation_note`. never launder comment noise into survey math (no "73% of customers" from 40 comments).
- if an angle has no enemy belief, it has no point of view. drop it from the slate.

Gate to next stage:
- `brief-forge` runs only after `06-angle-slate.md` exists, validates, and respects the thin-pool cap.
