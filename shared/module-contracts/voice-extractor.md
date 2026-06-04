# voice-extractor contract

the second specialist. reads the indexed sources and writes the atomic units: evidence cards. then clusters them forward into the voice map. this is where verbatim stays verbatim. the anti-flattening line is defended here or nowhere.

Input:
- `01-source-index.md` + `raw/` (required) - from source-intake.
- `scope` (required) - market, business_type, audience, from `00-intake.md`.

Output artifacts:
- `02-evidence-cards.json` - array of voice evidence cards.
- `03-voice-map.md` - FORWARD clusters: desires, myths, enemy beliefs, buying language, emotional language.

Required fields:
- each card validates against `voice-evidence-card.schema.json`: `evidence_id`, `source_id`, `verbatim`, `speaker_type`, `theme`, `tension`, `confidence`, `usable_for` (min 1), `why_it_matters`, `do_not_claim`. `interpretation`, `status_flags`, `voice_layer` optional.
- `verbatim` is the exact source language. `interpretation` is a separate field. a paraphrase in the `verbatim` slot is rejected.
- `confidence` is exactly one of direct_quote | strong_inference | weak_pattern | do_not_use_yet.
- `status_flags: ["diffusing"]` set when a phrase appears in both creator and user voice.
- every `03-voice-map.md` cluster cites the `evidence_id`s that prove it.

Executable owner:
- the `voice-extractor` skill (LLM judgment), constrained by `voice-evidence-card.schema.json`.
- `scripts/validate_run.py` checks card conformance and the verbatim/interpretation separation deterministically after the fact.

Failure mode:
- if a candidate insight has no quotable `verbatim`, it does not become a card. no card, no claim.
- if `verbatim` cannot be traced to a `raw/` file via its `source_id`, the card fails referential integrity and the run fails.
- if the agent can only describe a direction, not quote it, the card is `weak_pattern`, never `direct_quote`. never present direction as fact.

Gate to next stage:
- `objection-mapper` and the competitor/creator maps run only after `02-evidence-cards.json` validates against the schema and the forward/defensive boundary is clear (voice map holds only what-to-SAY clusters).
