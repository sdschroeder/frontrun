# 06 - angle slate (ranked, scored)

six angles, ranked by `ranked_score`. only `direct_quote` and `strong_inference` items reach this file. the loud-but-useless clusters do not appear here; they are quarantined in 08-watchlist.md. each angle below is a schema-valid `opportunity` object (market-voice-run.schema.json).

## the proof, made numeric

the run's whole thesis in one table. the 3-mention churn trigger outranks the 47-mention praise cluster by an order of magnitude.

| item | S | R | E | C | P | D | raw | mult | ranked | promoted? |
|---|---|---|---|---|---|---|---|---|---|---|
| format-switch churn trigger (3 sources) | 5 | 3 | 4 | 5 | 4 | 5 | 26 | 1.00 | **26.0** | yes, top rank |
| "great product / love it" praise (loud loser) | 1 | 5 | 2 | 1 | 1 | 1 | 11 | 0.20 | **2.2** | NO. fails gate (Specificity < 4) |

the praise cluster has the highest recurrence in the corpus (ev_011, ev_025, ev_027, and most 5-star bodies) and the lowest usefulness. it never reaches the slate. that single behavior is the product.

## ranked slate

### 1. the gummy you remember (format-switch churn + repurchase trigger): ranked 26.0

```json
{
  "angle_name": "the gummy you remember",
  "thesis": "Format, not formula, is the retention lever in this category. People stay subscribed because a nightly gummy is a habit they keep; switch them to capsules and they churn the same day, with a stated, reversible win-back condition.",
  "enemy_belief": "Switching gummies to capsules is a harmless product upgrade because the active ingredient is identical.",
  "generic_version": "Our magnesium now comes in a convenient capsule for easy daily use.",
  "mined_version": "We will never take the gummy away. A pill is one more thing you forget. The gummy is the one you actually remember to take.",
  "why_mined_wins": "Three independent churned customers and a support agent all named the gummy-to-capsule switch as the reason they left, and all said the gummy would win them back. The generic line celebrates the exact change that caused the churn.",
  "proof_object": "Support log: three same-week cancellations citing the format switch, all reversible (ev_018), plus two independent public reviews naming the same trigger (ev_009, ev_022).",
  "best_use_case": "product_messaging",
  "proof_gap": "We have the mechanism (format drives adherence) but not the size of the pill-fatigue segment or a measured win-back rate. Capture both before quoting any percentage.",
  "confidence": "direct_quote",
  "scored_dimensions": {
    "specificity": 5,
    "recurrence": 3,
    "emotional_charge": 4,
    "commercial_intent": 5,
    "proof_strength": 4,
    "differentiation": 5
  },
  "ranked_score": 26.0,
  "source_receipts": ["ev_009", "ev_010", "ev_017", "ev_018", "ev_022"],
  "what_we_would_NOT_say": [
    "Upgrade to our new convenient capsule format.",
    "Same great formula, now in an easy-to-swallow pill."
  ],
  "operator_action": {
    "verb": "ship",
    "object": "Reinstate the gummy SKU and email every churned subscriber from the capsule cohort: 'the gummy is back, your subscription is one click from reactivated.'",
    "channel_or_owner": "Retention / lifecycle email + product",
    "this_week": true
  }
}
```

### 2. the 3am cortisol spike (DIFFUSING): ranked 21.67

```json
{
  "angle_name": "the 3am cortisol spike",
  "thesis": "A creator-coined phrase has diffused into verified buyer reviews and Reddit titles. Own the frame as the category's name for the 3am wake-up. Use it as language, never as a medical claim.",
  "enemy_belief": "Waking up wired at 3am means something is wrong with you personally, and there is nothing to be done about it.",
  "generic_version": "Magnesium supports healthy, restful sleep.",
  "mined_version": "You fall asleep fine. Then 3am hits and your eyes snap open like you just remembered a bill. That's the 3am wake-up. Glycinate, not oxide, is the form people use to stop it.",
  "why_mined_wins": "The phrase already lives in buyers' own review headlines and Reddit titles, attributed by name to the creator who coined it. The generic line could describe any magnesium ever sold.",
  "proof_object": "Creator origin post (ev_001) plus the phrase reappearing in a verified Amazon review headline (ev_006), a Reddit thread title (ev_012), and attributed to the creator by name (ev_023).",
  "best_use_case": "ads",
  "proof_gap": "The cortisol mechanism is explicitly not established (ev_014, ev_023). Legal and copy must keep the phrase as resonant language and strip any biochemical claim before launch.",
  "confidence": "direct_quote",
  "scored_dimensions": {
    "specificity": 5,
    "recurrence": 4,
    "emotional_charge": 5,
    "commercial_intent": 4,
    "proof_strength": 3,
    "differentiation": 4
  },
  "ranked_score": 21.67,
  "source_receipts": ["ev_001", "ev_006", "ev_012", "ev_023"],
  "what_we_would_NOT_say": [
    "Clinically proven to lower your 3am cortisol spike.",
    "Magnesium supports healthy sleep cycles and relaxation."
  ],
  "operator_action": {
    "verb": "test",
    "object": "Meta ad set, $50/day, 7 days: hook 'the 3am cortisol spike nobody talks about' vs control hook 'sleep through the night'.",
    "channel_or_owner": "Paid social / growth",
    "this_week": true
  }
}
```

### 3. the form is the whole game (glycinate vs oxide): ranked 18.4

```json
{
  "angle_name": "the form is the whole game",
  "thesis": "Buyers learned on their own that the magnesium form decides whether it works for sleep. Lead with glycinate over oxide as the buying criterion, in the market's own words.",
  "enemy_belief": "All magnesium is basically the same, so the cheapest sleep magnesium is fine.",
  "generic_version": "Premium, high-quality magnesium for better sleep.",
  "mined_version": "Oxide did nothing for months. Glycinate fixed it in a week. The form is the whole game. We use glycinate, and we put it on the front.",
  "why_mined_wins": "Customers and a credentialed creator independently supply the exact line 'the form is the whole game.' The generic line ('premium') is the mush every competitor uses and proves nothing.",
  "proof_object": "User statement of the wedge (ev_013) and a creator codifying the same rule (ev_024), both echoing the same form-transparency heuristic.",
  "best_use_case": "landing_page",
  "proof_gap": "We must verify our own label states glycinate and the elemental dose on the front before claiming transparency (ev_015 demands it). Confirm packaging before the page goes live.",
  "confidence": "strong_inference",
  "scored_dimensions": {
    "specificity": 4,
    "recurrence": 4,
    "emotional_charge": 4,
    "commercial_intent": 4,
    "proof_strength": 3,
    "differentiation": 4
  },
  "ranked_score": 18.4,
  "source_receipts": ["ev_013", "ev_015", "ev_016", "ev_024"],
  "what_we_would_NOT_say": [
    "Premium-grade magnesium for superior sleep support.",
    "The highest-quality magnesium on the market."
  ],
  "operator_action": {
    "verb": "build",
    "object": "Landing page hero + comparison block: 'glycinate vs oxide: the form is the whole game,' with the form and elemental dose stated above the fold.",
    "channel_or_owner": "Web / CRO",
    "this_week": false
  }
}
```

### 4. pill fatigue (the over-medicated buyer): ranked 17.6

```json
{
  "angle_name": "pill fatigue",
  "thesis": "A real segment cannot face one more pill. For them the gummy is not a preference, it is the only format that gets taken. Target pill fatigue directly.",
  "enemy_belief": "If the product works, people will take it in any format.",
  "generic_version": "Easy to add to your daily wellness routine.",
  "mined_version": "If you already take a fistful of pills every night, you don't need one more. The gummy is the one that doesn't feel like medicine.",
  "why_mined_wins": "A customer named 'pill fatigue from other meds' as the literal reason the gummy worked and the capsule failed. The generic line ignores that the format is the adherence mechanism.",
  "proof_object": "Support email naming pill fatigue as the reason the gummy worked (ev_017), reinforced by the ADHD ritual case (ev_022).",
  "best_use_case": "ads",
  "proof_gap": "We can describe the segment but not size it. Survey the churned and active cohorts on other-medication load before scaling spend against it.",
  "confidence": "strong_inference",
  "scored_dimensions": {
    "specificity": 4,
    "recurrence": 3,
    "emotional_charge": 4,
    "commercial_intent": 4,
    "proof_strength": 3,
    "differentiation": 4
  },
  "ranked_score": 17.6,
  "source_receipts": ["ev_017", "ev_010", "ev_022"],
  "what_we_would_NOT_say": [
    "A convenient addition to your supplement stack.",
    "A frictionless addition to your daily routine."
  ],
  "operator_action": {
    "verb": "test",
    "object": "Meta ad set, $40/day, 7 days targeting interests around ADHD/chronic-condition meds: hook 'the one supplement that doesn't feel like another pill'.",
    "channel_or_owner": "Paid social / growth",
    "this_week": false
  }
}
```

### 5. front of the bottle (transparency wedge): ranked 14.67

```json
{
  "angle_name": "front of the bottle",
  "thesis": "The market built a trust rule: if a brand hides the form, the form is oxide. Win by stating the form and dose on the front, loudly, and let the heuristic reward you.",
  "enemy_belief": "Supplement labels are all confusing on purpose, so you can't really know what you're buying.",
  "generic_version": "Transparent labeling you can trust.",
  "mined_version": "We put GLYCINATE on the front, not buried in 6pt font on the back. If a brand won't tell you the form up front, the form is oxide. Ours isn't.",
  "why_mined_wins": "Buyers and a creator both supply the 'front of the bottle' heuristic in near-identical words. 'Transparent labeling you can trust' is a claim; the mined version is the buyer's own rule turned into a promise.",
  "proof_object": "User demand to state the form on the front (ev_015), the self-built trust heuristic (ev_016), and the creator rule that matches it (ev_024).",
  "best_use_case": "positioning",
  "proof_gap": "Requires our packaging to actually state form and elemental dose on the front. Verify before publishing the claim (ev_015).",
  "confidence": "strong_inference",
  "scored_dimensions": {
    "specificity": 4,
    "recurrence": 3,
    "emotional_charge": 3,
    "commercial_intent": 3,
    "proof_strength": 3,
    "differentiation": 4
  },
  "ranked_score": 14.67,
  "source_receipts": ["ev_015", "ev_016", "ev_024"],
  "what_we_would_NOT_say": [
    "Industry-leading transparency and quality.",
    "Trust the label, trust the brand."
  ],
  "operator_action": {
    "verb": "write",
    "object": "Positioning one-pager: 'front of the bottle' as the brand's transparency promise, with the form and elemental dose rule for all packaging and PDP copy.",
    "channel_or_owner": "Brand / founder",
    "this_week": false
  }
}
```

### 6. the adjustment period (night-three honesty): ranked 13.93

```json
{
  "angle_name": "the adjustment period",
  "thesis": "Early grogginess makes people quit on night three, right before it works. Set the expectation honestly up front and you save the night-three churn.",
  "enemy_belief": "If a sleep supplement makes you groggy at first, it isn't working and you should stop.",
  "generic_version": "Wake up refreshed from night one.",
  "mined_version": "Heads up: some people feel a little groggy the first few nights, then it settles and the 3am wake-ups go quiet. Don't quit on night three.",
  "why_mined_wins": "A reviewer almost quit over night-three grogginess and wrote the exact fix: tell people it fades. 'Refreshed from night one' is the overclaim that causes the quit.",
  "proof_object": "Reviewer's near-quit and self-supplied fix (ev_019), consistent with the night four/five time-to-effect cluster (ev_007).",
  "best_use_case": "product_messaging",
  "proof_gap": "Grogginess fading is one reviewer's experience plus the onset cluster, not a measured rate. Phrase as 'some people,' never 'everyone.' Capture more day-1-to-7 feedback before formalizing.",
  "confidence": "strong_inference",
  "scored_dimensions": {
    "specificity": 4,
    "recurrence": 2,
    "emotional_charge": 3,
    "commercial_intent": 4,
    "proof_strength": 3,
    "differentiation": 3
  },
  "ranked_score": 13.93,
  "source_receipts": ["ev_019", "ev_007"],
  "what_we_would_NOT_say": [
    "Wake up refreshed from the very first night.",
    "No adjustment period, works instantly for everyone."
  ],
  "operator_action": {
    "verb": "write",
    "object": "Day-1 onboarding email + PDP FAQ entry: 'the first few nights' expectation-setting copy.",
    "channel_or_owner": "Lifecycle email / CX",
    "this_week": false
  }
}
```

## why these six and not the praise cluster

the praise cluster (ev_011, ev_025, ev_027) is the most recurrent thing in the corpus and scores 2.2. it fails the promotion gate on specificity alone. recurrence bought it nothing. that is the scorecard doing its one job.
