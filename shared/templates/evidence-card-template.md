# evidence-card-template.md

> a single voice evidence card, every field, shown as JSON-in-markdown. evidence cards are the atomic unit of a run. they live as an array in `02-evidence-cards.json` and validate against `voice-evidence-card.schema.json`. everything else in the run traces back here.

copy the JSON block, fill every required field, drop the placeholders. one card = one piece of market language, traced to one source.

## the card (all fields)

```json
{
  "evidence_id": "ev_001",
  "source_id": "src_001",
  "verbatim": "i churned the day they removed CSV export",
  "interpretation": "loss of a single export path was enough to end the relationship. the feature was load-bearing, not nice-to-have.",
  "speaker_type": "customer",
  "theme": "switching",
  "tension": "a quiet feature removal read as a betrayal of the workflow they'd built on",
  "confidence": "direct_quote",
  "status_flags": [],
  "voice_layer": "user",
  "usable_for": ["positioning", "product_messaging", "ads"],
  "why_it_matters": "names the exact moment of churn, so it's a testable retention wedge, not a vague 'pricing' gripe",
  "do_not_claim": "does not prove CSV export is the top churn driver across the base. it's one named instance."
}
```

## field map (required unless marked)

| field | required | rule |
|---|---|---|
| `evidence_id` | yes | `ev_NNN`, ascending, zero-padded to 3. the receipt other artifacts cite. |
| `source_id` | yes | `src_NNN`. must resolve to a row in `01-source-index.md`. |
| `verbatim` | yes | the exact words, untouched. never paraphrased. if you can't quote it, it isn't a card. |
| `interpretation` | no | the agent's reading. a separate field on purpose. |
| `speaker_type` | yes | enum: customer, prospect, creator, competitor, reviewer, support_agent, sales_rep, unknown. |
| `theme` | yes | enum: pricing, trust, onboarding, status, speed, support, outcome, switching, other. |
| `tension` | yes | one line: what fight this phrase reveals. no tension = not worth a card. |
| `confidence` | yes | enum: direct_quote, strong_inference, weak_pattern, do_not_use_yet. |
| `status_flags` | no | only legal value is `diffusing`. |
| `voice_layer` | no | `user` or `creator`. |
| `usable_for` | yes | min 1. enum: ads, landing_page, seo, positioning, creator_partnerships, product_messaging, watchlist. |
| `why_it_matters` | yes | one sentence. why an operator should care. |
| `do_not_claim` | yes | what this evidence does NOT prove. the anti-overclaim field. |

## prose note: verbatim is not interpretation

these are two fields because they're two different things, and the whole kit dies if they blur.

`verbatim` is what the market said. you may paste it into live copy when `confidence` is `direct_quote`. you do not get to clean up the grammar, soften the anger, or generalize the specific. "double-books room 3" stays "double-books room 3." it does not become "scheduling concerns."

`interpretation` is your reading of what that means. it is useful and it is yours. it never enters copy as if the market said it. the validator rejects a card whose `verbatim` looks paraphrased, because a paraphrase laundered into the `verbatim` slot is the exact failure mode the kit exists to stop: the agent smoothing the market's voice into its own.

when in doubt: could you screenshot this sentence in `raw/` and point at it? if yes, it's a verbatim. if you'd have to defend it as "the gist," it belongs in `interpretation`, and the card's `confidence` is not `direct_quote`.

## confidence picker

| confidence | use when |
|---|---|
| `direct_quote` | the verbatim exists in `raw/`, attributable, copy-pasteable. |
| `strong_inference` | recurs across >=3 independent sources, but it's a synthesis paraphrase. |
| `weak_pattern` | 1-2 mentions or a single source type. directional only. |
| `do_not_use_yet` | unverified, hearsay, or a claim needing proof you don't have. |

`diffusing` is orthogonal: set it when the same phrase shows up in BOTH creator voice and user voice. a card has exactly one confidence label and zero-or-more status flags.
