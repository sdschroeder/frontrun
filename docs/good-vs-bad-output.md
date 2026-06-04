# good vs bad output

the whole kit exists to beat one bad default: flattened VOC mush. generic tools take ugly, specific, emotional market language and sand it down into "pricing concerns" and "customers want efficiency." polished, true, and worthless.

this doc puts the two outputs next to each other for the four artifacts an operator actually ships from: an evidence card, a voice-map line, an ad angle, and a product-messaging line. the contrast is the point. if your run is producing the left column, it is not mining. it is summarizing.

every GOOD example below uses real schema field names so you can see exactly what the kit enforces.

---

## 1. evidence card

### BAD (flattened mush)

```json
{
  "theme": "pricing",
  "interpretation": "Customers have concerns about pricing clarity and value perception.",
  "confidence": "high"
}
```

no verbatim. the market's words are gone, replaced by the agent's smoothing. "concerns about pricing clarity" could describe any company on earth. `confidence: "high"` is a made-up label with no basis. there is no source, no tension, nothing an operator can act on or trace. this is a word cloud wearing a JSON costume.

### GOOD (mined, source-backed)

```json
{
  "evidence_id": "ev_014",
  "source_id": "src_009",
  "verbatim": "i churned the day they removed CSV export",
  "interpretation": "Removing an export path read as a betrayal, not a feature change. The trigger was loss of data ownership, not price.",
  "speaker_type": "customer",
  "theme": "switching",
  "tension": "they trusted the product with their data, then felt locked out of it",
  "confidence": "direct_quote",
  "status_flags": [],
  "voice_layer": "user",
  "usable_for": ["ads", "landing_page", "positioning"],
  "why_it_matters": "names the exact moment of churn and the exact feature that caused it, which is a competitor wedge",
  "do_not_claim": "does not prove most users want CSV export, only that removing it cost at least this customer"
}
```

`verbatim` is untouched, copy-pasteable, traceable to `src_009` in `raw/`. `interpretation` is the agent's reading, kept in its own field so it can never masquerade as the customer's words. `tension` names the fight. `do_not_claim` stops the operator from overreaching. every field earns its place.

**the delta:** the bad card threw away the only thing of value, the actual sentence, and kept the worthless summary. the good card keeps the sentence and labels everything around it.

---

## 2. voice-map line

`03-voice-map.md` is forward-looking: what the market wants you to say.

### BAD (flattened mush)

> Customers value reliability and ease of use. They want a solution that saves time and gives them confidence in their data.

reliability. ease of use. saves time. confidence. four phrases that are true of literally every B2B product ever sold. there is no enemy belief, no charged language, no receipt. you could paste this under any logo. it tells a copywriter nothing they did not already assume, which means it makes the AI write from the average instead of from the market.

### GOOD (mined, source-backed)

> **desire:** own your data, not just rent access to it.
> **buying language:** "let me get my stuff out" / "i need to be able to export, period" (ev_014, ev_022)
> **enemy belief:** "every tool will let me leave when i want." the market assumes data portability is a given. it is not, and the people who learned that the hard way are loud about it.
> **emotional language:** "churned the day," "felt locked out," "held my data hostage" (ev_014, ev_031)

this names a specific desire (data ownership), quotes the exact buying language with receipts, and surfaces an enemy belief the market holds that is wrong. a copywriter can write a headline straight off this line, and it will sound like the market because it is the market.

**the delta:** the bad line is four adjectives any AI would generate cold. the good line hands you the customer's literal words plus the wrong assumption your copy can attack.

---

## 3. ad angle

`06-angle-slate.md` carries ranked, scored opportunities. each is a full object. here is the load-bearing slice.

### BAD (flattened mush)

> **Angle:** Highlight our flexibility and customer-first approach. Position the product as the reliable, easy-to-use choice that puts users in control. Consider testing messaging around trust and value.

"flexibility." "customer-first." "puts users in control." "consider testing messaging." this is a strategy summary with no operator action (consider is not a verb), no source receipt, no enemy belief, and no generic-vs-mined contrast. it could be the ad strategy for a CRM, a mattress, or a bank. it fails four required schema fields at once.

### GOOD (mined, source-backed)

> **angle_name:** the export betrayal
> **thesis:** the moment a tool removes your ability to leave is the moment you should have already left.
> **enemy_belief:** "every tool will let me get my data out when i want." it won't. some quietly remove the door.
> **generic_version:** "flexible, customer-first software you can trust."
> **mined_version:** "they removed CSV export overnight. she churned that same day. we will never take your export button away."
> **why_mined_wins:** the generic version is four adjectives. the mined version is a named villain (the silent feature removal), a real person's decision, and a promise that directly answers the fear.
> **proof_object:** the competitor's changelog entry removing CSV export.
> **best_use_case:** ads
> **proof_gap:** need a screenshot of the competitor changelog before this can run as a comparison ad.
> **confidence:** direct_quote
> **ranked_score:** 26.0
> **source_receipts:** ["ev_014", "ev_022"]
> **what_we_would_NOT_say:** ["flexible and customer-first", "we put you in control"]
> **operator_action:** { "verb": "test", "object": "Meta ad set, $50/day, 7-day, 'export betrayal' hook vs control", "channel_or_owner": "growth", "this_week": true }

every required field is present and sharp. the enemy belief is not a restatement of the angle. the generic version is shown so the operator sees the mush this beats. the action is an imperative verb tied to a literal asset this week, with receipts.

**the delta:** the bad angle is a vibe with the word "consider" in it. the good angle is a testable ad with a villain, a quote, a budget, and a proof gap you have to close before it ships.

---

## 4. product-messaging line

from the `product_messaging` brief in `07-brief-pack.md`. this is the literal copy the website ships.

### BAD (flattened mush)

> Our platform offers a seamless, robust experience that empowers teams to unlock their full potential and stay in control of their data.

seamless. robust. empowers. unlock. full potential. five banned phrases in one sentence. the validator would throw a contradiction error if any of these also showed up in the brief's `what_we_would_NOT_say` list, which they should. this is vendor language the kit exists to replace. it says nothing, traces to nothing, and sounds like every other landing page.

### GOOD (mined, source-backed)

> **headline:** your data has a door, and we will never lock it.
> **subhead:** export everything to CSV in one click. always free, always there. the day we remove that button is the day you should leave, so we won't.
> **source_receipts:** ["ev_014", "ev_031"]
> **what_we_would_NOT_say:** ["seamless data portability", "empowering you to stay in control of your data"]
> **operator_action:** { "verb": "write", "object": "homepage hero + pricing-page data-ownership block", "channel_or_owner": "web", "this_week": true }

the headline is built from the mined desire (own your data, not rent it) and answers the enemy belief directly. it names a concrete object (the CSV export button), makes a specific promise, and carries receipts. `what_we_would_NOT_say` holds the exact mush versions, so the validator can catch the brief if it backslides into them.

**the delta:** the bad line is five corporate-slop words in a trench coat. the good line is a promise the market's own words demanded, written so plainly a customer would recognize their own fear in it.

---

## the pattern across all four

| | BAD | GOOD |
|---|---|---|
| where the words come from | the training-data average | the market's actual sentences |
| traceable to a source? | no | yes, every claim carries an `evidence_id` |
| names an enemy belief? | no | yes |
| shows the mush it beats? | it IS the mush | yes, `generic_version` / `what_we_would_NOT_say` |
| ends in an operator action? | "consider..." | imperative verb, real asset, this week |
| could it describe any company? | yes | no, only this one |

the left column is what AI writes when it guesses. the right column is what it writes when it listens first. that gap is the entire product.
