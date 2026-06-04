# Opportunity Scorecard

This is where the kit either earns trust or becomes another VOC toy. The whole job: **distinguish volume from usefulness.** "Pricing" mentioned 47 times is loud and useless. "I churned the day they removed CSV export" mentioned 3 times is gold. The scorecard must rank the second above the first, by math, every time.

## Six dimensions (score each 1-5)

| Dimension | 1 | 3 | 5 |
|---|---|---|---|
| **Specificity** | abstract category ("pricing", "ease of use") | named feature or moment, vaguely | names the exact object/moment/number ("double-books room 3", "removed CSV export") |
| **Recurrence** | appears once | a handful of times, scattered | recurs across multiple independent sources/speakers |
| **Emotional charge** | flat / neutral | mild preference | loaded, visceral, sharp language a copywriter wouldn't dare invent |
| **Commercial intent** | idle chatter, no buying signal | adjacent to a buying decision | directly tied to switch/buy/churn/renew |
| **Proof strength** | pure assertion | plausible but no object | a receipt exists or is trivially capturable (number, demo, before/after) |
| **Differentiation** | true of every competitor too | somewhat distinguishing | reveals a wedge a competitor cannot easily claim |

## The formula

```
opportunity_score     = specificity + recurrence + emotional_charge
                        + commercial_intent + proof_strength + differentiation   # 6-30
usefulness_multiplier = (specificity + commercial_intent + differentiation) / 15  # 0.4-1.0
ranked_score          = opportunity_score * usefulness_multiplier                 # 0-30
```

The multiplier is the lever that defeats the Sentiment Summary Trap. Recurrence and emotional charge alone cannot prop up a score: the three usefulness dimensions (specificity, commercial intent, differentiation) gate the whole thing through the multiplier.

## The hard promotion gate

An opportunity may **not** be promoted to `06-angle-slate.md` on Recurrence alone. It must clear:

> **Specificity >= 4 AND (Commercial intent >= 4 OR Differentiation >= 4)**

Items that fail the gate go to `08-watchlist.md` (if directional) or are dropped. This single rule kills sentiment mush.

## Worked examples (these belong in the newsletter)

**"pricing" cluster, 47 mentions**
Specificity 1, Recurrence 5, Emotional charge 2, Commercial intent 2, Proof 1, Differentiation 1
→ raw = 12. multiplier = (1+2+1)/15 = 0.27. **ranked = 3.2.** Fails gate (Specificity < 4). **Do not promote.**

**"i churned the day they removed CSV export", 3 mentions**
Specificity 5, Recurrence 3, Emotional charge 4, Commercial intent 5, Proof 4, Differentiation 5
→ raw = 26. multiplier = (5+5+5)/15 = 1.0. **ranked = 26.0.** Passes gate. **Promote, top rank.**

The 3-mention item outranks the 47-mention item 26.0 to 3.2. That behavior is the entire product thesis, made numeric. Show this table.

## The diffusing flag (value multiplier, not a confidence level)

A phrase present in **both** creator voice and user voice (a creator minted it, users now repeat it) gets `status_flags: ["diffusing"]`. It is the highest-value mined language in a run because it is proven and already spreading. Diffusing items jump the queue regardless of recurrence.

## Confidence labels (one per card, one per angle)

| Label | Applies when | Operator may |
|---|---|---|
| `direct_quote` | verbatim exists in raw/, attributable, copy-pasteable | use the exact words in live copy |
| `strong_inference` | recurs across >=3 independent sources, but it's a synthesis paraphrase | use as a claim/angle, not as a customer quote |
| `weak_pattern` | 1-2 mentions or one source type only | directional only; test it, don't build the page on it |
| `do_not_use_yet` | unverified, hearsay, or a claim needing proof we don't have | block from outward copy; route to a proof-gathering action |

Confidence and the `diffusing` flag are orthogonal. A card has exactly one confidence label and zero-or-more status flags.
