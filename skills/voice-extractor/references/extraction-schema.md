# Extraction Schema (field by field)

prose mirror of `voice-evidence-card.schema.json`. one card is one piece of market language traced to a source. read this before writing `02-evidence-cards.json`. when this doc and the JSON schema disagree, the JSON schema wins.

## Required fields

**`evidence_id`**: stable id, pattern `ev_001` ascending. unique within the run. this is the id every downstream artifact cites as a receipt.

**`source_id`**: pattern `src_001`. must resolve to a row in `01-source-index.md`, which resolves to a file/line in `raw/`. if it does not resolve, the card is invalid. one source can produce many cards, all sharing its `src_id`.

**`verbatim`**: the exact market language, untouched. minLength 1. never paraphrased, never cleaned, never de-typo'd. this is the single most important field. if you cannot quote it from `raw/`, you do not have an evidence card. the validator rejects verbatims that look paraphrased.

**`speaker_type`**: one of: `customer`, `prospect`, `creator`, `competitor`, `reviewer`, `support_agent`, `sales_rep`, `unknown`. carried from intake, not re-guessed here. if intake set `unknown`, it stays `unknown`.

**`theme`**: one of: `pricing`, `trust`, `onboarding`, `status`, `speed`, `support`, `outcome`, `switching`, `other`. the dominant tension category. pick one. do not stretch a phrase across themes.

**`tension`**: one line. what fight this phrase reveals. if there is no tension, it is not worth a card. this is the field that keeps neutral filler out of the corpus.

**`confidence`**: one of: `direct_quote`, `strong_inference`, `weak_pattern`, `do_not_use_yet`. exactly one per card. full rules and examples in `evidence-confidence.md`.

**`usable_for`**: array, at least one of: `ads`, `landing_page`, `seo`, `positioning`, `creator_partnerships`, `product_messaging`, `watchlist`. which downstream artifacts this card can feed. be honest. a vague card is `watchlist` only.

**`why_it_matters`**: one sentence. why an operator should care. not a restatement of the verbatim. the "so what."

**`do_not_claim`**: one line. what this evidence does NOT prove. the anti-overclaim field. example: for "i churned when they removed CSV export," do_not_claim = "does not prove CSV export is the top churn driver overall, only that it drove this churn."

## Optional fields

**`interpretation`**: your reading of the verbatim. a SEPARATE field from `verbatim` by design. optional, but if present it must never be presented as the market's words. this is where your analysis goes so it never contaminates the quote.

**`status_flags`**: array, currently only legal value is `diffusing`. add it when the phrase appears in both creator voice and user voice. see `evidence-confidence.md`. orthogonal to confidence: a card has one confidence label and zero or more flags.

**`voice_layer`**: `user` or `creator`. `user` = what the market feels. `creator` = who shapes how the market talks. drives whether a card feeds the creator map. when unset, treat as `user`.

## Validation reminders

-> `additionalProperties: false`: no invented fields. only the keys above.
-> enum fields must use legal values exactly. no near-misses.
-> `verbatim`, `tension`, `why_it_matters`, `do_not_claim` are all minLength 1. an empty one fails the run.
-> `usable_for` has minItems 1. a card usable for nothing should not exist.
