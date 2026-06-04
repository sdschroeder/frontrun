# 07 - brief pack

six one-shot briefs. each one ends in an operator action with at least one receipt, and each carries a "what we would NOT say" list. an operator should be able to execute any of these without re-opening the corpus. each brief below is a schema-valid `brief` object (market-voice-run.schema.json).

---

## brief 1: ad angle: the 3am cortisol spike

run the diffusing frame as a paid hook before a competitor does.

- hook: "the 3am cortisol spike nobody talks about"
- opening line (creator-derived, not a fabricated quote): "you fall asleep fine. then 3am hits and your eyes snap open like you just remembered a bill."
- turn: "that's the 3am wake-up. glycinate, not oxide, is the form people use to quiet it."
- CTA: "the gummy people use to stop waking up at 3am."
- receipts: ev_001 (creator origin), ev_006 (buyer review headline), ev_012 (Reddit title).

what we would NOT say:
- "clinically proven to lower your nighttime cortisol."
- "magnesium supports healthy sleep and relaxation."

operator_action: test the hook against a control, $50/day, 7 days, Meta. owner: growth. this week: yes.

```json
{
  "brief_type": "ad_angle",
  "headline": "the 3am cortisol spike nobody talks about",
  "source_receipts": ["ev_001", "ev_006", "ev_012"],
  "what_we_would_NOT_say": [
    "clinically proven to lower your nighttime cortisol",
    "magnesium supports healthy sleep and relaxation"
  ],
  "operator_action": {
    "verb": "test",
    "object": "Meta ad set, $50/day, 7 days: '3am cortisol spike' hook vs 'sleep through the night' control",
    "channel_or_owner": "Paid social / growth",
    "this_week": true
  }
}
```

---

## brief 2: landing page copy: the form is the whole game

rebuild the hero around the buying criterion the market already uses.

- hero headline: "oxide did nothing for months. glycinate fixed it in a week."
- subhead: "the form is the whole game. we use glycinate, and we put it on the front."
- above-the-fold comparison: glycinate vs oxide, with our elemental dose stated plainly.
- 3am proof band: "for the people who wake up at 3am wired, this is the form they switched to."
- receipts: ev_013 (the wedge line), ev_015 (put it on the front), ev_024 (creator rule).

what we would NOT say:
- "premium-grade magnesium for superior sleep support."
- "the highest-quality magnesium on the market."

operator_action: build the hero + comparison block; verify packaging states the form before publishing. owner: web/CRO. this week: no.

```json
{
  "brief_type": "landing_page_copy",
  "hero": "oxide did nothing for months. glycinate fixed it in a week.",
  "source_receipts": ["ev_013", "ev_015", "ev_024"],
  "what_we_would_NOT_say": [
    "premium-grade magnesium for superior sleep support",
    "the highest-quality magnesium on the market"
  ],
  "operator_action": {
    "verb": "build",
    "object": "LP hero + glycinate-vs-oxide comparison block with elemental dose above the fold",
    "channel_or_owner": "Web / CRO",
    "this_week": false
  }
}
```

---

## brief 3: SEO content: "why do I wake up at 3am" + the form question

meet two queries the market is already typing.

- target query 1: "why do I wake up at 3am and can't fall back asleep" (the desire, ev_007/ev_012 shape it as a question).
- target query 2: "magnesium glycinate vs oxide for sleep" (ev_006 Reddit title, ev_013, ev_024).
- article spine: name the 3am wake-up, explain the glycinate/oxide form difference honestly, state plainly what is and isn't established about the cortisol mechanism (ev_014), end on "check the form on the front."
- honesty block (required): a paragraph that says the cortisol mechanism is not settled science, because the market's own skeptics demand it (ev_014, ev_023). this builds trust instead of breaking it.
- receipts: ev_012, ev_013, ev_014.

what we would NOT say:
- "science proves a 3am cortisol spike is causing your insomnia."
- "magnesium cures your 3am wake-ups."

operator_action: assign the two articles, with the honesty block as a non-negotiable section. owner: content. this week: no.

```json
{
  "brief_type": "seo_content",
  "target_queries": [
    "why do I wake up at 3am and can't fall back asleep",
    "magnesium glycinate vs oxide for sleep"
  ],
  "source_receipts": ["ev_012", "ev_013", "ev_014"],
  "what_we_would_NOT_say": [
    "science proves a 3am cortisol spike is causing your insomnia",
    "magnesium cures your 3am wake-ups"
  ],
  "operator_action": {
    "verb": "assign",
    "object": "Two SEO articles ('why I wake up at 3am', 'glycinate vs oxide for sleep'), each with the mechanism-honesty block",
    "channel_or_owner": "Content / SEO",
    "this_week": false
  }
}
```

---

## brief 4: competitor positioning: win on form, not on their name

the wedge against the oxide incumbent, played safely.

- the move: lead every comparison with the form question, never with a competitor's name.
- the line: "if the front of the bottle won't tell you the form, the form is oxide. ours says glycinate."
- where NOT to go: do not assert "the green bottle is oxide" as published fact (ev_021 is a reviewer's belief, ev_016/ev_024 are heuristics). naming a competitor on an unverified formula is the trap. let the buyer's own rule do the work.
- the second wedge: adherence vs dose. do not attack their dose (ev_022 shows a customer leaving a better formula for format). attack on "the one you actually take."
- receipts: ev_016 (the heuristic), ev_021 (switch trigger), ev_024 (creator rule).

what we would NOT say:
- "[competitor] uses cheap oxide that does nothing." (unverified, legal risk)
- "we have a higher dose than the leading brand." (picks the fight on their strength)

operator_action: write the comparison framework as form-first, name-free. owner: brand/founder. this week: no.

```json
{
  "brief_type": "competitor_positioning",
  "wedge": "form transparency at the shelf, adherence after the sale",
  "source_receipts": ["ev_016", "ev_021", "ev_024"],
  "what_we_would_NOT_say": [
    "the leading brand uses cheap oxide that does nothing",
    "we have a higher dose than the competition"
  ],
  "operator_action": {
    "verb": "write",
    "object": "Form-first, name-free competitor comparison framework for sales and PDP copy",
    "channel_or_owner": "Brand / founder",
    "this_week": false
  }
}
```

---

## brief 5: creator partnership: @restlessrachel

pitch the coiner, brief her to keep the phrase and drop the biochemistry.

- who: @restlessrachel, who coined "the 3am cortisol spike" (ev_001) and whose phrase now appears in buyer reviews (ev_006, ev_023).
- why her: highest audience fit, already speaks the diffusing frame AND our real differentiator (glycinate).
- the brief to her: tell the 3am-wake-up story in her own voice, show the glycinate form, and do NOT state the cortisol mechanism as medical fact (ev_014, ev_023 are the guardrail).
- the ask: one origin-story video + one "what I check on the label" video.
- receipts: ev_001, ev_006, ev_023.

what we would NOT say (in her brief or ours):
- "tell your audience magnesium fixes their cortisol." (overclaim, ev_014)
- "say it's clinically proven." (it isn't)

operator_action: email @restlessrachel with the partnership brief and the mechanism guardrail. owner: partnerships. this week: yes.

```json
{
  "brief_type": "creator_partnership",
  "creator": "@restlessrachel",
  "source_receipts": ["ev_001", "ev_006", "ev_023"],
  "what_we_would_NOT_say": [
    "tell your audience magnesium fixes their cortisol",
    "say it's clinically proven"
  ],
  "operator_action": {
    "verb": "email",
    "object": "Partnership brief to @restlessrachel: origin-story + label-check videos, with the no-mechanism-claim guardrail",
    "channel_or_owner": "Partnerships / influencer",
    "this_week": true
  }
}
```

---

## brief 6: product messaging: the gummy you remember (the winner)

the top-ranked angle, turned into a retention message and a product decision.

- the message: "we will never take the gummy away. a pill is one more thing you forget. the gummy is the one you actually remember to take."
- the proof to lead with: three same-week cancels over the capsule switch, all reversible (ev_018), plus two public reviews naming it (ev_009, ev_022).
- the win-back: email every capsule-cohort churned subscriber the day the gummy is back: "the gummy is back, your subscription is one click from reactivated." they told us this works (ev_010, ev_018).
- the adjacent fix: protect the candy/texture quality (ev_020), since it is the same adherence mechanism.
- receipts: ev_009, ev_010, ev_018, ev_022.

what we would NOT say:
- "upgrade to our new convenient capsule format."
- "same great formula, now in an easy-to-swallow pill."

operator_action: ship the gummy reinstatement + the win-back email to the churned capsule cohort. owner: retention + product. this week: yes.

```json
{
  "brief_type": "product_messaging",
  "message": "the gummy you remember: format is the retention lever, and the churn is reversible",
  "source_receipts": ["ev_009", "ev_010", "ev_018", "ev_022"],
  "what_we_would_NOT_say": [
    "upgrade to our new convenient capsule format",
    "same great formula, now in an easy-to-swallow pill"
  ],
  "operator_action": {
    "verb": "ship",
    "object": "Reinstate the gummy SKU + win-back email to the churned capsule cohort",
    "channel_or_owner": "Retention + product",
    "this_week": true
  }
}
```

---

## the line every brief holds

use the market's words. never fake a quote. never claim the cortisol mechanism. keep the receipts inline. the operator picks what ships.
