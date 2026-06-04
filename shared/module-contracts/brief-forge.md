# brief-forge contract

the fifth specialist. turns the ranked slate plus the maps into 6 one-shot action briefs an operator executes without re-opening the corpus. also writes the run manifest, the machine-readable proof of what the run produced. last specialist in the sequence.

Input:
- `06-angle-slate.md` (required) - the ranked opportunities the ad/LP/product briefs build on.
- `03-voice-map.md`, `04-objection-map.md`, `04b-competitor-map.md`, `05-creator-map.md` (required) - feedstock for the LP, SEO, competitor, and creator briefs.
- `02-evidence-cards.json` (required) - to attach receipts.
- `00b-scope-contract.md` (required) - to read `thin_pool` for the manifest.

Output artifacts:
- `07-brief-pack.md` - 6 briefs: ad_angle, landing_page_copy, seo_content, competitor_positioning, creator_partnership, product_messaging.
- `run-manifest.json` - validates against `run-manifest.schema.json`.

Required fields:
- each brief validates as a market-voice-run "brief": `brief_type`, `source_receipts` (min 1), `what_we_would_NOT_say` (min 2), `operator_action`.
- `operator_action`: `verb` (from build|write|email|pause|test|capture|ship|assign|survey), `object`, `channel_or_owner`, `this_week`. "consider" is not a verb.
- `run-manifest.json`: `generated_at`, `run_dir`, `market_slug`, `source_count`, `evidence_count`, `confidence_distribution`, `source_type_distribution`, `thin_pool`, `files`, `validation_status`.
- every brief ends in an operator action with >=1 receipt.

Executable owner:
- the `brief-forge` skill (LLM judgment), using the 7 templates in `skills/brief-forge/references/brief-templates/`.
- `scripts/validate_run.py` recomputes manifest counts and distributions from disk and fails if the manifest disagrees; spot-checks brief copy against the banned-phrase and `what_we_would_NOT_say` lists for contradictions.

Failure mode:
- a brief with zero receipts is flagged and blocked. no receipt, no brief.
- if a brief's own copy contains a phrase from its `what_we_would_NOT_say` list or the banned-phrase list ("actionable insights", "seamless", "robust", "single source of truth", "leverage" as a verb, "game-changer", ...), the validator throws a contradiction error.
- no strategy summary without a brief. an insight with no operator action is dropped.
- if `thin_pool == true`, briefs that depend on capped angles say so and carry the corpus limitation forward; they don't pretend to evidence they don't have.

Gate to run completion:
- the run is done only when all numbered artifacts plus `run-manifest.json` exist, `validate_run.py` passes (or passes with warnings), and the manifest's recomputed counts match disk.
