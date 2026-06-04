# source-intake contract

the first specialist. turns whatever the operator brought (CSV, folder of `.md`/`.txt`, or pasted comments) into a canonical, traceable source layer. does not interpret. only normalizes, indexes, and checks the pool is sufficient to mine.

Input:
- `raw_input` (required) - a CSV path, a folder of `.md`/`.txt` files, or pasted text. the only hard-required column on a CSV is `verbatim`.
- `scope` (required) - from `00-intake.md`: market, business_type (saas|dtc|other), competitors[], audience, source types in/out.
- optional `previous_run_dir` - path to the last run, so the watchlist downstream can diff.

Output artifacts:
- `01-source-index.md`
- `raw/` (one file per source: `source-001.md`, `source-002.md`, ...)
- `00b-scope-contract.md`

Required fields:
- in `01-source-index.md`: `src_id`, `source_type`, `platform`, `url_or_path`, `date`, `reliability`, `is_public` per row.
- in `00b-scope-contract.md`: `source_count`, `distinct_source_types`, `recency_window`, `thin_pool` (bool), and `corpus_limitation_note` (required when `thin_pool == true`).
- `speaker_type` and `source_type` are captured at import, never inferred later. everything but `verbatim` degrades gracefully (defaults + confidence downgrade).

Executable owner:
- `scripts/normalize_sources.py` - CSV / folder-of-files / JSON -> canonical CSV + `01-source-index.md` + populated `raw/`. idempotent.
- thin-pool threshold lives here: below the source-count or source-type-diversity floor, sets `thin_pool: true`.

Failure mode:
- if the CSV has no `verbatim` column, halt and ask the operator to map their column to `verbatim`. do not guess which column holds the voice.
- if a row's `verbatim` is empty, drop the row and log it to `00b-scope-contract.md` under skipped_rows; never fabricate a quote.
- if `thin_pool == true`, do not fail. continue, set the flag, write the `corpus_limitation_note`, and signal downstream to cap the angle slate at 3.

Gate to next stage:
- `voice-extractor` runs only after `01-source-index.md` and `raw/` exist and every indexed `src_id` has a matching `raw/` file. a missing `raw/` file is a broken chain and blocks the run.
