# 06: angle slate (ranked, scored)

five promoted angles, ranked by `ranked_score`. only `direct_quote` and `strong_inference` items reach this file. `weak_pattern` and `do_not_use_yet` are barred here and live in `08-watchlist.md`.

each angle clears the hard promotion gate: **Specificity >= 4 AND (Commercial intent >= 4 OR Differentiation >= 4).**

scoring recap:
```
opportunity_score     = specificity + recurrence + emotional_charge + commercial_intent + proof_strength + differentiation   # 6-30
usefulness_multiplier = (specificity + commercial_intent + differentiation) / 15   # 0.4-1.0
ranked_score          = opportunity_score * usefulness_multiplier   # 0-30
```

## the proof table (this is the product thesis, made numeric)

| rank | angle | S | R | E | C | P | D | raw | mult | ranked |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | the export hostage (CSV churn) | 5 | 3 | 4 | 5 | 4 | 5 | 26 | 1.00 | **26.0** |
| 2 | the double-answer that made us pay | 5 | 4 | 5 | 5 | 3 | 4 | 26 | 0.93 | 24.27 |
| 3 | set it up over coffee (20 min) | 5 | 4 | 3 | 5 | 3 | 4 | 24 | 0.93 | 22.4 |
| 4 | isn't a whole helpdesk | 4 | 5 | 4 | 4 | 2 | 5 | 24 | 0.87 | 20.8 |
| 5 | nobody owns anything | 4 | 3 | 4 | 4 | 3 | 4 | 22 | 0.80 | 17.6 |
| n/a | "pricing is too high" | 1 | 5 | 2 | 2 | 1 | 1 | 12 | 0.27 | **3.2 (NOT promoted)** |

the 3-mention export item (26.0) outranks the 47-mention-style pricing cluster (3.2) by 8x. recurrence alone is loud, not useful. that gap IS the product.

---

## angle 1: the export hostage (ranked_score 26.0)

```json
{
  "angle_name": "the export hostage",
  "thesis": "Data portability is the trust gate that overrides every feature. A customer churned the day a competitor gated CSV export; our plain, unconditional 'export everything, on any plan, today' answers the deepest fear in the category.",
  "enemy_belief": "All these tools lock you in eventually, that's just how SaaS works, so portability isn't worth asking about.",
  "generic_version": "We offer flexible data export options to give you peace of mind.",
  "mined_version": "Get your data out whenever you want. Every conversation, CSV, on any plan, today. No enterprise tier, no hostage situation.",
  "why_mined_wins": "The generic line is vendor boilerplate that triggers the exact distrust it's trying to soothe. The mined line uses the market's own frame ('hostage situation', 'on any plan, today') and answers the literal demo question creators are teaching buyers to ask.",
  "proof_object": "A churned reviewer's quote tying CSV-export removal to same-weekend churn (ev_001), plus a board-data-request export scare from our own churn survey (ev_018) and a pre-purchase export objection from a sales call (ev_025).",
  "best_use_case": "landing_page",
  "proof_gap": "We must time and publish a real full-account export latency before claiming 'today', and confirm our policy actually has no plan gate. ev_018 says ours 'felt slow' under load.",
  "confidence": "strong_inference",
  "scored_dimensions": {"specificity": 5, "recurrence": 3, "emotional_charge": 4, "commercial_intent": 5, "proof_strength": 4, "differentiation": 5},
  "ranked_score": 26.0,
  "source_receipts": ["ev_001", "ev_018", "ev_025", "ev_031", "ev_002"],
  "what_we_would_NOT_say": [
    "Front holds your data hostage behind an enterprise paywall (unverified, ev_030 is do_not_use_yet)",
    "Enterprise-grade data portability you can trust (persona mush, says nothing)",
    "Never worry about your data again (overclaim we cannot back yet)"
  ],
  "operator_action": {"verb": "test", "object": "Meta ad set, $50/day for 7 days, hook 'get your data out whenever you want' vs control 'a shared inbox that isn't a whole helpdesk', driving to a portability LP section", "channel_or_owner": "growth", "this_week": true}
}
```

confidence note: rated `strong_inference` not `direct_quote` because the promoted claim ("export everything, any plan, today") is a synthesis across three independent channels (ev_001 review, ev_018 churn, ev_025 sales), not one person's exact words. the underlying verbatims are direct_quote; the angle is the inference. the Front-specific export-tier claim (ev_030) is deliberately excluded, it is `do_not_use_yet`.

---

## angle 2: the double-answer that made us pay (ranked_score 24.27)

```json
{
  "angle_name": "the double-answer that made us pay",
  "thesis": "The buy trigger isn't a feature wish, it's a specific humiliation: two teammates send the customer two different answers and the team looks like clowns. Selling against that moment converts free shared-gmail users.",
  "enemy_belief": "Double-replies are a minor annoyance we can fix by just being more careful, not a reason to pay for software.",
  "generic_version": "Improve team collaboration and avoid duplicate responses with our shared inbox.",
  "mined_version": "Stop sending customers two different answers. Instant collision warning the second a teammate opens the thread, so you never look like clowns in front of a client again.",
  "why_mined_wins": "Generic 'collaboration' language describes every tool in the category. The mined version names the exact failure (two different answers), the exact stakes (client-visible, 'clowns'), and the exact moment of relief, which is what the market said converted them.",
  "proof_object": "A forum user naming the double-answer as 'what finally made us pay' and 'a trust killer, clients notice' (ev_020), a support ticket (ev_008), and a second forum 'look like clowns' (ev_019), synthesized in ev_032.",
  "best_use_case": "ads",
  "proof_gap": "Our own collision speed is inconsistent (ev_029 instant vs ev_008 8-second lag). We cannot claim 'instant' in the ad until we measure and fix the lag, or the ad writes a check the product can't cash.",
  "confidence": "strong_inference",
  "scored_dimensions": {"specificity": 5, "recurrence": 4, "emotional_charge": 5, "commercial_intent": 5, "proof_strength": 3, "differentiation": 4},
  "ranked_score": 24.27,
  "source_receipts": ["ev_020", "ev_019", "ev_004", "ev_032"],
  "what_we_would_NOT_say": [
    "Seamless team collaboration for modern support teams (banned: seamless; and 'support teams' is the wrong segment)",
    "Boost productivity with real-time presence (persona mush, no stakes)",
    "Our collision detection is instant (unproven, contradicted by ev_008)"
  ],
  "operator_action": {"verb": "write", "object": "3 ad variants on the 'two different answers / look like clowns' frame, paired with a 6-second collision-demo clip", "channel_or_owner": "creative", "this_week": true}
}
```

---

## angle 3: set it up over coffee (ranked_score 22.4)

```json
{
  "angle_name": "set it up over coffee",
  "thesis": "The deal blocker is setup fear, not price. A measured, tiny time-to-value (about 20 minutes, no training, no statuses) is what flips a 'maybe' to a 'yes'.",
  "enemy_belief": "Switching team inbox tools means a week of setup and training the whole team, so it's not worth the disruption.",
  "generic_version": "Get started quickly with our intuitive, easy-to-use platform.",
  "mined_version": "Set it up over coffee. Connect your support@ gmail, your team's in within about 20 minutes. No training call. No 'workflow builder'. No statuses to learn.",
  "why_mined_wins": "'Easy to use' is what every vendor says and no buyer believes. The mined version gives a concrete time (20 minutes), a concrete action (connect gmail), and names the ceremony we remove (training, workflow builder, statuses), which is the exact list the market said it dreads.",
  "proof_object": "A sales call where the 20-minute import flipped the deal (ev_012) and a customer review independently confirming 'set it up over coffee... within twenty minutes, no training call' (ev_028).",
  "best_use_case": "landing_page",
  "proof_gap": "Publish a real median onboarding time. Both 20-minute references are anecdotes (one sales-side, one customer-side), not a measured median across accounts.",
  "confidence": "direct_quote",
  "scored_dimensions": {"specificity": 5, "recurrence": 4, "emotional_charge": 3, "commercial_intent": 5, "proof_strength": 3, "differentiation": 4},
  "ranked_score": 22.4,
  "source_receipts": ["ev_012", "ev_028", "ev_011", "ev_024"],
  "what_we_would_NOT_say": [
    "Onboarding made easy (says nothing, every vendor claims it)",
    "Get up and running in no time (round hype, no number)",
    "Front takes a week to set up (ev_011 is a perception, not a measured fact)"
  ],
  "operator_action": {"verb": "build", "object": "LP hero section with the literal 'set it up over coffee, about 20 minutes' headline and a real onboarding-time stat once measured", "channel_or_owner": "web", "this_week": true}
}
```

---

## angle 4: isn't a whole helpdesk (ranked_score 20.8)

```json
{
  "angle_name": "isn't a whole helpdesk",
  "thesis": "The category's own wedge phrase, already diffusing from creator voice into user voice, is our positioning spine: we are the shared inbox for teams that are NOT a support department.",
  "enemy_belief": "A serious team needs a real helpdesk with statuses, SLAs, and a knowledge base, otherwise you're not taking support seriously.",
  "generic_version": "A simple, lightweight alternative to bloated helpdesk software.",
  "mined_version": "A shared inbox that isn't a whole helpdesk. Built for the team that shares support@, not for a support department. The second a tool asks you to configure SLAs, close the tab.",
  "why_mined_wins": "'Lightweight alternative' is positioning-by-negation that still sounds like a vendor. The mined version is the market's literal phrase (diffusing, ev_022 creator + ev_003/ev_005/ev_028 users) plus the segment line a competitor's own happy customer drew (ev_013).",
  "proof_object": "The phrase appearing in a creator video (ev_022), two forum posts (ev_003, ev_005), a 5-star review (ev_028), and a Help Scout reviewer's segment line 'built for a support DEPARTMENT, not three people' (ev_013).",
  "best_use_case": "positioning",
  "proof_gap": "'Helpdesk theater' (the sharper sub-phrase) is rising creator slang, not settled. Do not lead the homepage with it yet, track velocity in the watchlist first.",
  "confidence": "direct_quote",
  "scored_dimensions": {"specificity": 4, "recurrence": 5, "emotional_charge": 4, "commercial_intent": 4, "proof_strength": 2, "differentiation": 5},
  "ranked_score": 20.8,
  "source_receipts": ["ev_003", "ev_022", "ev_013", "ev_028", "ev_005"],
  "what_we_would_NOT_say": [
    "The all-in-one platform to supercharge your support (banned: supercharge; and we are deliberately NOT all-in-one)",
    "A robust, best-in-class helpdesk solution (banned: robust, best-in-class; and we are the opposite of a helpdesk)",
    "Helpdesk theater (do not put rising creator slang on the homepage yet, ev_023 watchlist)"
  ],
  "operator_action": {"verb": "ship", "object": "homepage hero set to the verbatim 'a shared inbox that isn't a whole helpdesk' with the segment subhead 'for the team that shares support@, not a support department'", "channel_or_owner": "web", "this_week": true}
}
```

---

## angle 5: nobody owns anything (ranked_score 17.6)

```json
{
  "angle_name": "nobody owns anything",
  "thesis": "Against the real status-quo competitor (shared gmail labels), the winning attack is ownership. Shared gmail fails because everyone assumes someone else has it, and a client waits two days.",
  "enemy_belief": "Shared gmail labels are good enough and free, so paying for a tool is a waste until we're much bigger.",
  "generic_version": "Upgrade from messy shared inboxes to organized team collaboration.",
  "mined_version": "On shared gmail, nobody owns anything. An email sits two days because everyone assumed someone else had it. Claim a thread quietly, your teammate backs off, the customer never waits.",
  "why_mined_wins": "'Messy to organized' is a generic upgrade pitch. The mined version names the specific shared-gmail failure (diffusion of responsibility, ev_010) and the relief the market actually asked for: quiet ownership without ticket ceremony (ev_027), not 'organization'.",
  "proof_object": "A sales-call prospect on shared gmail: 'an email sat for two days because everyone assumed someone else had it. nobody owns anything' (ev_010).",
  "best_use_case": "ads",
  "proof_gap": "The 'claim it quietly without statuses' feature is a weak_pattern in demand size (ev_027, one ticket plus an agent note). The pain is well-proven, the exact feature framing is directional, validate before building the page around the feature.",
  "confidence": "direct_quote",
  "scored_dimensions": {"specificity": 4, "recurrence": 3, "emotional_charge": 4, "commercial_intent": 4, "proof_strength": 3, "differentiation": 4},
  "ranked_score": 17.6,
  "source_receipts": ["ev_010", "ev_019", "ev_020"],
  "what_we_would_NOT_say": [
    "Stop the chaos of shared inboxes (round hype, no specific failure)",
    "Better than free with premium collaboration features (you cannot out-cheap free, attack the failure not the price)",
    "Enterprise-grade inbox management (wrong segment entirely)"
  ],
  "operator_action": {"verb": "test", "object": "Meta ad targeting shared-gmail users, 'nobody owns anything' hook vs 'two different answers' hook, $30/day each", "channel_or_owner": "growth", "this_week": false}
}
```

---

## NOT promoted: "pricing is too high" (ranked_score 3.2)

this is the loud-but-useless cluster, kept here only to show the gate working. it does NOT appear as a promoted angle.

```
"pricing is too high" cluster
receipts: ev_006, ev_017, ev_021, ev_007 (the loudest, most recurrent theme in the run)
S1 R5 E2 C2 P1 D1  ->  raw 12  ->  mult (1+2+1)/15 = 0.27  ->  ranked 3.2
gate check: Specificity 1 < 4. FAILS the hard promotion gate.
```

why it fails despite being the most-mentioned theme:
- **specificity 1:** "pricing is too high" / "nothing specific" (ev_017) names no object, no number, no wedge.
- **differentiation 1:** true of every competitor in the category. owning "cheaper" is a race to the bottom against free shared gmail.
- **commercial intent 2:** ev_017's own respondent says "nothing specific", budget cuts get blamed on price.

it goes to `08-watchlist.md` as a recurring-but-flat theme to monitor, not to the slate. if a future run surfaces a SPECIFIC pricing wedge (a named per-seat-creep number tied to a switch), it can be re-scored. the raw "pricing" cluster cannot be promoted on volume alone. that refusal is the whole point.
