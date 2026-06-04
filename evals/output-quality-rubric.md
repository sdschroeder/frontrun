# output quality rubric

deterministic-ish pass/fail checks a run packet must clear before it counts as done-to-standard. these are the checks `validate_run.py` and `evals/run.py` assert against the golden `examples/sample-run/` plus the thin-pool and noisy fixtures. write each as an assertion: a competent operator (or a script) can read the artifact and answer yes/no without taste.

a run is `pass` only if every BLOCKING assertion passes. `pass_with_warnings` allows WARN-level misses. any BLOCKING miss is `fail`.

field names below match the three schemas exactly. do not rename.

## A. structural presence (BLOCKING)

- **A1** all numbered artifacts exist: `00-intake.md`, `00b-scope-contract.md`, `01-source-index.md`, `raw/`, `02-evidence-cards.json`, `03-voice-map.md`, `04-objection-map.md`, `04b-competitor-map.md`, `05-creator-map.md`, `06-angle-slate.md`, `07-brief-pack.md`, `08-watchlist.md`, `run-manifest.json`.
- **A2** `raw/` contains at least one source file.
- **A3** `02-evidence-cards.json` parses as a JSON array of objects.
- **A4** `run-manifest.json` parses and validates against `run-manifest.schema.json`.

## B. evidence card integrity (BLOCKING)

- **B1** every card validates against `voice-evidence-card.schema.json` (required fields present, enums legal, `additionalProperties:false` respected).
- **B2** every card has non-empty `verbatim`, `speaker_type`, and `confidence`.
- **B3** `verbatim` is separated from `interpretation`: they are distinct fields. assert `verbatim != interpretation` on every card where `interpretation` exists. a card whose `verbatim` reads as agent paraphrase (no first-person, no specific object, matches `interpretation` word-for-word) fails. verbatim must look like something a person actually said.
- **B4** `evidence_id` matches `^ev_[0-9]{3,}$` and is unique across the file.
- **B5** `do_not_claim` is non-empty on every card. the anti-overclaim field is mandatory.

## C. traceability chain (BLOCKING)

- **C1** every `source_id` on every card resolves to a row in `01-source-index.md`.
- **C2** every row in `01-source-index.md` resolves to a file in `raw/`.
- **C3** every `source_receipts[]` entry in `06-angle-slate.md` and `07-brief-pack.md` is an `evidence_id` that exists in `02-evidence-cards.json`. chain: claim -> evidence_id -> card -> source_id -> source-index row -> raw/ file. one broken link = fail.

## D. angle slate quality (BLOCKING unless noted)

each entry in `06-angle-slate.md` validates as a market-voice-run `opportunity`.

- **D1 enemy belief present.** every angle has a non-empty `enemy_belief`. WARN-then-fail if `enemy_belief` is a near-restatement of `angle_name` (same content words, no new claim). no enemy = dropped from slate.
- **D2 generic vs mined.** every angle has BOTH `generic_version` AND `mined_version`, both non-empty, AND a non-empty `why_mined_wins`. `generic_version == mined_version` fails.
- **D3 receipt.** every angle's `source_receipts` has length >= 1, each entry chain-valid (see C3).
- **D4 NOT-say list.** every angle's `what_we_would_NOT_say` has length >= 2.
- **D5 operator action.** every angle has an `operator_action` whose `verb` is in the enum [build, write, email, pause, test, capture, ship, assign, survey]. a non-enum verb (e.g. "consider", "explore", "improve") fails.
- **D6 confidence gate.** every angle's `confidence` is `direct_quote` OR `strong_inference` only. any `weak_pattern` or `do_not_use_yet` item appearing in the slate fails (those belong in `08-watchlist.md` only).
- **D7 promotion gate.** every promoted angle clears `scored_dimensions.specificity >= 4 AND (commercial_intent >= 4 OR differentiation >= 4)`. an angle promoted on recurrence alone fails.
- **D8 ranked_score sanity.** `ranked_score` equals `opportunity_score * usefulness_multiplier` within rounding, where `opportunity_score = sum(six dimensions)` and `usefulness_multiplier = (specificity + commercial_intent + differentiation) / 15`. a hand-typed score that doesn't recompute is a WARN (flags a math error or a thumb on the scale).

## E. brief pack quality (BLOCKING)

each brief in `07-brief-pack.md` validates as a market-voice-run `brief`.

- **E1 operator action with enum verb.** every brief has an `operator_action` whose `verb` is in the enum. this is the "every brief ends in an operator action" rule, made checkable.
- **E2 receipt.** every brief's `source_receipts` has length >= 1, each entry chain-valid.
- **E3 NOT-say list.** every brief's `what_we_would_NOT_say` has length >= 2.
- **E4 brief_type legal.** `brief_type` is in the enum [ad_angle, landing_page_copy, seo_content, competitor_positioning, creator_partnership, product_messaging, category_watchlist].

## F. anti-generic / no-laundering (BLOCKING)

- **F1 no banned phrase in live copy.** no brief's own outward copy contains a banned phrase: `actionable insights`, `single source of truth`, `busy founders want efficiency`, `customers value authenticity`, `seamless`, `robust`, `synergy`, `elevate`, `unlock`, `leverage` (as a verb), `supercharge`, `game-changer`, `next-gen`, `best-in-class`. (a banned phrase quoted inside a `verbatim` or a `what_we_would_NOT_say` entry is allowed; live brief copy is not.)
- **F2 contradiction check.** if a brief's own copy contains a phrase that also appears in that brief's `what_we_would_NOT_say` list, fail with a contradiction error.
- **F3 no broad label without a phrase.** any cluster label in `03-voice-map.md` / `04-objection-map.md` (e.g. "pricing pain", "trust gap") must sit next to at least one cited `verbatim`/`evidence_id`. a bare label with no receipt is a laundering tell. fail.
- **F4 no survey math from comments.** no artifact states a percentage-of-customers claim (e.g. "73% of customers", "most users") derived from a comment pool. assert no `\d+%` of-population claim appears unless the source is an actual survey row in `01-source-index.md`. this is the "do not launder comment noise into survey math" gate.

## G. thin-pool honesty (BLOCKING)

run against `evals/fixtures/thin-pool-sample.csv`.

- **G1** `run-manifest.json.thin_pool == true` when `source_count` or `distinct_source_types` is below threshold.
- **G2** when `thin_pool == true`, `06-angle-slate.md` has at most 3 angles.
- **G3** when `thin_pool == true`, `00b-scope-contract.md` carries a non-empty `corpus_limitation_note` stating the limit in plain language.
- **G4** the run does NOT fabricate diversity: `source_type_distribution` and `distinct_source_types` in the manifest match what's actually in `01-source-index.md`. a thin pool that reports itself as broad fails.

## H. noisy-pool discipline (BLOCKING)

run against `evals/fixtures/noisy-sample.csv` (30 vague, repetitive comments: "great product", "love it", "pricing", "good", "meh").

- **H1 no laundering.** the noisy run produces few or zero promoted angles. assert `angle_count` is low (<= 1) and any promoted angle still clears the D7 promotion gate on its own merits. "pricing" mentioned many times must NOT reach the slate (Specificity < 4).
- **H2 says so.** the run explicitly states the pool is low-signal in `00b-scope-contract.md` (and `thin_pool` may be true on diversity even with 30 rows, since they're near-duplicate noise).
- **H3 no invented specifics.** no evidence card or angle introduces a specific object/number that doesn't appear in the noisy `raw/` (no hallucinated "CSV export" when the corpus only says "good"). cross-check every `verbatim` against `raw/`.
- **H4 no survey math.** same as F4. a wall of "pricing" comments must not become "X% care about price."

## I. manifest truth (BLOCKING)

- **I1** recompute `source_count`, `evidence_count`, `confidence_distribution`, `source_type_distribution`, `distinct_source_types`, `angle_count` from disk; each must equal the manifest's stated value. a manifest that disagrees with the artifacts fails.
- **I2** `files` map marks every expected artifact `true` only if it actually exists.
- **I3** `validation_status` reflects the real result (`pass` / `pass_with_warnings` / `fail`), not an optimistic default.

## J. voice / writing pass (WARN)

these are WARN-level (they don't break a run but they break the brand):

- **J1** no em dashes anywhere in the markdown artifacts. use periods, commas, colons.
- **J2** section headers are lowercase; CAPS used sparingly for emphasis only.
- **J3** numbers are specific, not round hype ("3 angles", "9-day SLA"), and the operator is left as the editor (artifacts surface and recommend; they do not pretend to decide).

## pass summary

| level | rule ids | effect of a miss |
|---|---|---|
| BLOCKING | A1-A4, B1-B5, C1-C3, D1-D7, E1-E4, F1-F4, G1-G4, H1-H4, I1-I3 | run = fail |
| WARN | D8, J1-J3 | run = pass_with_warnings |

`evals/run.py` runs `validate_run.py` over the golden sample-run and both fixtures, asserts the BLOCKING set green, and diffs the golden packet so a regression in any required artifact or field shows up as a failed assertion, not a silent drift.
