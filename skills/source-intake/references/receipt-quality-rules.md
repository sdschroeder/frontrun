# Receipt Quality Rules

a receipt is what lets the kit say "the market said this" and prove it. these rules decide whether a source can back a claim, and how strongly.

## What makes a usable receipt

a usable receipt has three properties:

1. **quotable**: there is an exact verbatim string. not a summary, not a vibe. if you cannot copy and paste a real sentence, it is not a receipt. it might still be context, but it cannot anchor a `direct_quote`.
2. **attributable**: it ties to a `src_id` in `01-source-index.md` with a `source_type`, a `speaker_type`, and ideally a date and platform. "someone on the internet" is not attribution.
3. **in raw/**: the excerpt physically lives in a file under `raw/`. the traceability chain is `evidence_id` -> card -> `source_id` -> index row -> `raw/` file. if the `raw/` file is missing, the chain is broken and the run fails validation.

if all three hold, the source can support a `direct_quote` card. if quotable fails, the best it can support is `strong_inference` (a synthesis paraphrase across sources) or `weak_pattern`.

## When to downgrade confidence

the extractor sets confidence, but intake flags the conditions that force a downgrade. record these in `01-source-index.md` and `00-intake.md`:

-> **single source type only.** if the entire corpus is one `source_type`, every cross-source pattern is at most `weak_pattern`. one channel is one lens.
-> **speaker is the operator's own staff.** `support_agent` and `sales_rep` rows are paraphrase. downgrade to `strong_inference` unless they directly quote the customer inside the verbatim.
-> **`source_type: other` or `speaker_type: unknown`.** downgrade one step. honest ambiguity is not free.
-> **no date.** undated sources cannot support recency claims or watchlist deltas. mark them and keep them out of `delta_vs_last_run` math.
-> **rating without text.** a star rating with no verbatim is signal, not a receipt. it can inform `recurrence` counts but cannot anchor a quote.

never upgrade confidence to compensate for thin data. if the evidence is not there, the label says so. that refusal is the credibility engine.

## is_public handling

`is_public` takes one of three values and governs how a verbatim may be surfaced:

| `is_public` | meaning | how its verbatim may be used |
|---|---|---|
| `public` | published where anyone can read it (public review, public post, public comment) | verbatim may be quoted as-is in outward copy when confidence is `direct_quote` |
| `private` | a private channel (support ticket, sales call, DM, internal note) | do NOT reproduce verbatim in outward-facing copy. use it to inform angles and as a `strong_inference`. it can prove a pattern internally, but the literal words stay inside the run. |
| `anonymized` | real voice with identifying detail stripped | verbatim may be used as a representative quote, but never attributed to a named person. strip any residual identifiers before it reaches a brief. |

default when unknown: treat as `private`. it is the safe choice. a public source mislabeled private only costs you a quote. a private source mislabeled public is a breach.

the orchestrator and `brief-forge` honor `is_public`: a brief that wants to drop a literal customer quote must check that the backing card is `public` (or `anonymized` and de-identified). a `private`-backed claim can still drive an angle, but as a paraphrased `strong_inference`, never as a quotation marks quote.
