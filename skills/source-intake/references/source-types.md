# Source Types and Speaker Types

the taxonomy `source-intake` captures at import. both `source_type` and `speaker_type` are recorded when the source enters the corpus, never inferred from the text later. inferring who spoke after the fact is the exact guessing the kit exists to kill.

## source_type taxonomy

| `source_type` | what it is | default reliability |
|---|---|---|
| `review` | a public rating-site or store review (G2, Capterra, App Store, Amazon) | high |
| `comment` | a reply or comment on a post, video, or thread | medium |
| `post` | an original social post or status (the author chose to publish it) | medium |
| `transcript` | a transcribed call, podcast, interview, or video (sales call, Gong/Fathom, YouTube) | high |
| `support_ticket` | an inbound support or help-desk message (Zendesk, Intercom) | high |
| `sales_note` | a rep's note from a sales conversation (paraphrased by the rep) | medium |
| `forum_thread` | a Reddit/community/forum post or thread | medium |
| `other` | anything that does not fit cleanly | low (downgrade) |

mapping rules:
-> a column literally named `source_type` wins. trust the operator's label.
-> if the input is a single export from one platform (e.g. a G2 dump), set the whole batch's `source_type` from that platform and record it in `00-intake.md`.
-> when genuinely unknown, use `other` and downgrade reliability. do not promote a guess to a specific type.

## speaker_type taxonomy

mirrors the evidence-card schema enum exactly. capture it at import.

| `speaker_type` | who is talking |
|---|---|
| `customer` | a current paying user of the operator's product |
| `prospect` | someone evaluating but not yet a customer |
| `creator` | a content creator / influencer shaping how the category talks |
| `competitor` | a competitor's voice (their copy, their team, their marketing) |
| `reviewer` | a review-site author whose customer/prospect status is unknown |
| `support_agent` | the operator's own support staff (their wording, not the customer's) |
| `sales_rep` | the operator's own sales staff (paraphrase, treat with care) |
| `unknown` | speaker genuinely cannot be established from the import |

rules:
-> `reviewer` is the honest default for review-site rows where you cannot confirm the person bought.
-> `support_agent` and `sales_rep` are the operator's OWN people. their phrasing is a paraphrase of the market, not the market's verbatim. cards from them lean toward `strong_inference`, not `direct_quote`, unless they quote the customer directly.
-> never upgrade `unknown` to a specific speaker by reading tone. `unknown` is a legitimate, honest value.

## how source and speaker map to reliability

reliability is recorded in `01-source-index.md` and feeds the confidence label the extractor assigns later.

-> high-reliability source types (`review`, `transcript`, `support_ticket`) with a named or attributable speaker can support `direct_quote`.
-> medium types (`comment`, `post`, `forum_thread`, `sales_note`) usually support `strong_inference` or `weak_pattern` depending on recurrence.
-> `other` and any `unknown` speaker downgrade by one step.
-> a private or anonymized source is still usable, but `is_public` constrains how its verbatim can be shown (see `receipt-quality-rules.md`).

reliability is a property of the source. confidence is a property of the evidence card. intake sets reliability; the extractor sets confidence using it.
