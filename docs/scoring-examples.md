# scoring examples

the scorecard is where the kit either earns trust or becomes another VOC toy. the whole job: distinguish volume from usefulness. "pricing" mentioned 47 times is loud and useless. "i churned the day they removed CSV export" mentioned 3 times is gold.

this doc works five real examples end to end so you can see the math do its job. two are the canonical SaaS pair from the scoring rubric. three are DTC. each shows all six dimension scores, the multiplier, the ranked score, the gate result, and the confidence label that lands on the card.

---

## the formula (so you can check the math)

```
opportunity_score     = specificity + recurrence + emotional_charge
                        + commercial_intent + proof_strength + differentiation   # 6-30
usefulness_multiplier = (specificity + commercial_intent + differentiation) / 15  # 0.4-1.0
ranked_score          = opportunity_score * usefulness_multiplier                 # 0-30
```

the hard promotion gate, checked before anything reaches `06-angle-slate.md`:

> **specificity >= 4 AND (commercial_intent >= 4 OR differentiation >= 4)**

fail the gate and the item drops to `08-watchlist.md` if it is directional, or it is dropped entirely. recurrence alone can never promote an item. that single rule kills sentiment mush.

confidence is a separate axis from the score. a high score does not make a quote a `direct_quote`. the confidence label depends on whether the exact words live in `raw/`, how many independent sources carry the pattern, and whether the claim still needs proof.

---

## example 1: the "pricing" cluster (SaaS, the loud-and-useless case)

**verbatim cluster:** 47 mentions of the word "pricing." representative line: `pricing is kind of confusing`.

| dimension | score | why |
|---|---|---|
| specificity | 1 | "pricing" is an abstract category. no object, no moment, no number. |
| recurrence | 5 | 47 mentions across many independent reviewers. genuinely loud. |
| emotional charge | 2 | mild grumbling. nobody is furious, nobody is leaving over it as stated. |
| commercial intent | 2 | adjacent to a decision at best. no switch or churn tied to it. |
| proof strength | 1 | pure assertion. there is no object to point at. |
| differentiation | 1 | every competitor's reviews say the same thing. no wedge. |

```
opportunity_score     = 1 + 5 + 2 + 2 + 1 + 1            = 12
usefulness_multiplier = (1 + 2 + 1) / 15                 = 0.27
ranked_score          = 12 * 0.27                        = 3.2
```

**gate:** specificity is 1, below 4. **fails.**
**result:** not promoted. does not reach the angle slate. stays as a noted theme, nothing built on it.
**confidence label:** `weak_pattern` as written. the cluster is real but it is a category, not language. an operator may treat it as directional ("something about pricing clarity is bugging people, go capture sharper quotes"), never as a page headline.

this is the Sentiment Summary Trap in one row. loud, recurrent, and worth almost nothing until someone says something specific.

---

## example 2: "removed CSV export" (SaaS, the quiet-and-golden case)

**verbatim:** `i churned the day they removed CSV export`. 3 mentions across 3 independent sources.

| dimension | score | why |
|---|---|---|
| specificity | 5 | names the exact object (CSV export) and the exact moment (the day it was removed). |
| recurrence | 3 | only 3 times, scattered. not loud. |
| emotional charge | 4 | "churned the day" is sharp, decisive language a copywriter would not dare invent. |
| commercial intent | 5 | directly tied to churn. this is the buying decision, stated. |
| proof strength | 4 | a receipt exists and is trivially capturable: the changelog entry that removed the feature. |
| differentiation | 5 | reveals a wedge a competitor that kept CSV export can own outright. |

```
opportunity_score     = 5 + 3 + 4 + 5 + 4 + 5            = 26
usefulness_multiplier = (5 + 5 + 5) / 15                 = 1.0
ranked_score          = 26 * 1.0                         = 26.0
```

**gate:** specificity 5 (>=4) AND commercial_intent 5 (>=4). **passes.**
**result:** promoted, top rank of the slate.
**confidence label:** `direct_quote`. the exact words live in `raw/`, attributable and copy-pasteable. an operator may use these exact words in live copy.

**the headline result:** the 3-mention item outranks the 47-mention item 26.0 to 3.2. that behavior is the entire product thesis, made numeric. loud lost to specific by 8x.

---

## example 3: "smells like cat pee after one wash" (DTC, visceral and ownable)

**verbatim:** `the leggings smell like cat pee after literally one wash`. 6 mentions across reviews and one reddit thread.

| dimension | score | why |
|---|---|---|
| specificity | 5 | names the exact object (leggings), the exact failure (the smell), and the exact moment (one wash). un-inventable. |
| recurrence | 4 | 6 mentions across two independent source types. recurs and spreads. |
| emotional charge | 5 | "cat pee" is visceral and sharp. no brand would write this; that is why it converts. |
| commercial intent | 4 | tied to return-and-never-reorder. a churn signal in DTC terms. |
| proof strength | 3 | plausible and repeated, but the smell is not a capturable receipt the way a changelog is. it is testimony, not an object. |
| differentiation | 5 | a competitor whose fabric does not do this owns the "still fresh after 20 washes" wedge outright. |

```
opportunity_score     = 5 + 4 + 5 + 4 + 3 + 5            = 26
usefulness_multiplier = (5 + 4 + 5) / 15                 = 0.93
ranked_score          = 26 * 0.93                        = 24.3
```

**gate:** specificity 5 (>=4) AND (commercial_intent 4 >=4 OR differentiation 5 >=4). **passes.**
**result:** promoted, high rank. this is a competitor-attack wedge and a product-messaging proof point at once.
**confidence label:** `direct_quote`. the exact phrase is in `raw/`. note the `do_not_claim` on the card: this does not prove your own fabric is odor-free, only that the competitor's is not. the wedge is theirs to lose, not yours to assert.

---

## example 4: "i wanted to like it" (DTC, charged but not actionable)

**verbatim cluster:** 22 mentions in the shape of `i really wanted to like this`. representative line: `honestly i wanted to love it`.

| dimension | score | why |
|---|---|---|
| specificity | 2 | "wanted to like it" names a feeling, not an object or moment. no idea what broke. |
| recurrence | 5 | 22 mentions. loud, and oddly consistent in phrasing. |
| emotional charge | 4 | genuine disappointment. the "wanted to" carries real letdown. |
| commercial intent | 3 | adjacent to a return, but the cause is missing so you cannot act on it. |
| proof strength | 1 | pure assertion. no object behind the feeling. |
| differentiation | 2 | could describe almost any underwhelming product. weak wedge. |

```
opportunity_score     = 2 + 5 + 4 + 3 + 1 + 2            = 17
usefulness_multiplier = (2 + 3 + 2) / 15                 = 0.47
ranked_score          = 17 * 0.47                        = 7.9
```

**gate:** specificity is 2, below 4. **fails.**
**result:** not promoted. it lands in `08-watchlist.md` as directional, with an explicit operator action to go capture the missing object: survey the returners and ask what specifically let them down. the charge is real; the actionable object is not in the corpus yet.
**confidence label:** `weak_pattern`. it recurs but it is a feeling-paraphrase, not copy-pasteable language pointing at a thing. directional only. do not build a page on it.

this is the trap's quieter cousin: emotionally charged AND loud, and still not enough. without specificity and proof, charge is just a lead to chase, not an angle to ship.

---

## example 5: "DTC creator coined 'gym-bag test'" (DTC, the diffusing flag)

**verbatim:** the phrase `the gym-bag test` (does it survive being stuffed in a gym bag for a week). it appears in a fitness creator's reel caption AND now in 5 independent customer reviews using the creator's exact words.

| dimension | score | why |
|---|---|---|
| specificity | 4 | names a concrete, repeatable test with a clear object and scenario. |
| recurrence | 4 | the creator plus 5 customers, independent of each other. |
| emotional charge | 3 | playful and sticky rather than visceral, but it travels. |
| commercial intent | 4 | reviewers invoke it as a buy/keep criterion. it gates the purchase decision. |
| proof strength | 4 | trivially capturable: you can literally run the gym-bag test on camera and show the result. |
| differentiation | 4 | the frame is a wedge for whoever passes it and a trap for whoever fails it. |

```
opportunity_score     = 4 + 4 + 3 + 4 + 4 + 4            = 23
usefulness_multiplier = (4 + 4 + 4) / 15                 = 0.80
ranked_score          = 23 * 0.80                        = 18.4
```

**gate:** specificity 4 (>=4) AND commercial_intent 4 (>=4). **passes.**
**result:** promoted. and because the phrase lives in BOTH creator voice and user voice (a creator minted it, customers now repeat it), it carries `status_flags: ["diffusing"]`. diffusing items jump the queue regardless of recurrence, because they are proven language already spreading. this one outranks higher raw scores when it comes to deciding what to test first.
**confidence label:** `direct_quote` (the exact phrase is in `raw/` from both the creator caption and the reviews). the `diffusing` flag is orthogonal to confidence: one confidence label, zero-or-more status flags.

---

## the five at a glance

| example | raw | multiplier | ranked | gate | confidence | promoted? |
|---|---|---|---|---|---|---|
| "pricing" cluster (47x) | 12 | 0.27 | 3.2 | fail | weak_pattern | no |
| "removed CSV export" (3x) | 26 | 1.0 | 26.0 | pass | direct_quote | yes, top |
| "cat pee after one wash" (6x) | 26 | 0.93 | 24.3 | pass | direct_quote | yes |
| "wanted to like it" (22x) | 17 | 0.47 | 7.9 | fail | weak_pattern | no, watchlist |
| "gym-bag test" (diffusing) | 23 | 0.80 | 18.4 | pass | direct_quote | yes, queue-jump |

read the recurrence column against the ranked column. the two loudest clusters (47 and 22 mentions) both fail the gate. the three that win are quieter and specific. that inversion is the product.
