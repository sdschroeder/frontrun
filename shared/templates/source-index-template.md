# 01-source-index.md

> fill-in skeleton for the run's source index. one row per source. every `src_id` here must resolve to a file in `raw/`, and every evidence card's `source_id` must resolve to a row here. this is the second link in the traceability chain: card -> source row -> raw file.

copy this into `market-voice-runs/YYYY-MM-DD-<market-slug>/01-source-index.md` and replace every `<...>`.

## sources

| src_id | source_type | platform | url_or_path | date | reliability | is_public |
|---|---|---|---|---|---|---|
| src_001 | <review\|ticket\|sales_note\|forum_post\|churn_survey\|creator_post\|podcast_transcript\|other> | <g2\|capterra\|zendesk\|reddit\|app_store\|youtube\|...> | raw/source-001.md | <YYYY-MM-DD or unknown> | <high\|medium\|low> | <public\|private\|anonymized> |
| src_002 | <...> | <...> | raw/source-002.md | <...> | <...> | <...> |

## field notes

- **src_id** -> matches `source_id` on the evidence cards. pattern `src_NNN`, ascending, zero-padded to 3.
- **source_type** -> captured at import, never inferred. maps to the `source_type_distribution` key in `run-manifest.json`.
- **platform** -> where the voice was said. one token, lowercase.
- **url_or_path** -> a live url when public, else the `raw/` file path. the validator confirms the `raw/` file exists.
- **date** -> ISO `YYYY-MM-DD`. use `unknown` when the export drops it. unknown dates downgrade recency, never block.
- **reliability** -> `high` (named, attributable, first-party), `medium` (platform-verified review), `low` (anonymous forum, hearsay). feeds confidence on derived cards.
- **is_public** -> `public` (quotable as-is), `private` (paraphrase only, never quote outward), `anonymized` (scrub identity before any external use).

## referential-integrity reminder

the chain `validate_run.py` walks:

```
claim -> evidence_id -> card in 02-evidence-cards.json -> source_id -> row here -> file in raw/
```

a row with no matching `raw/` file fails the run. a card pointing at a `src_id` that isn't listed here fails the run.
