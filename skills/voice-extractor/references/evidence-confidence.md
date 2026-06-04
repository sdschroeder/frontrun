# Evidence Confidence

every card carries exactly one confidence label. it may also carry the orthogonal `diffusing` flag. confidence answers "how much can the operator lean on this." the flag answers "is this language already spreading." they are independent: a card has one label and zero or more flags.

## The four confidence labels

| Label | Applies when | Operator may |
|---|---|---|
| `direct_quote` | the verbatim exists in `raw/`, is attributable, and is copy-pasteable | use the exact words in live copy |
| `strong_inference` | the pattern recurs across >= 3 independent sources, but the card is a synthesis paraphrase, not one person's literal words | use as a claim or angle, not as a customer quote |
| `weak_pattern` | 1-2 mentions, or it shows up in only one source type | treat as directional only. test it, do not build the page on it |
| `do_not_use_yet` | unverified, hearsay, or a claim that needs proof you do not have | block from outward copy. route to a proof-gathering action |

### How to pick

-> start at the evidence. is there an exact quotable string in `raw/`, attributable to a `src_id`? if yes and `is_public` allows it, `direct_quote`.
-> no single clean quote, but the same idea recurs across 3+ independent sources? `strong_inference`. the card's `verbatim` can still hold the sharpest single phrase, but the confidence reflects that the claim rests on synthesis.
-> only 1-2 mentions, or all from one channel? `weak_pattern`. one lens is not a pattern.
-> can you not actually back it (a rumor, a "i heard people say," a claim with no object)? `do_not_use_yet`. honest ambiguity is a feature.

### Examples

-> "i churned the day they removed CSV export": exact, in a public review, attributable. `direct_quote`.
-> across 4 sources, customers describe leaving when an export feature disappeared, no single quote you want to lift. `strong_inference`.
-> one comment says "setup felt slow." nothing else mentions onboarding speed. `weak_pattern`.
-> a sales note says "heard a competitor's customers hate their new pricing" with no source. `do_not_use_yet`.

## The diffusing flag

`status_flags: ["diffusing"]` marks a phrase present in BOTH creator voice and user voice: a creator minted it, and users now repeat it. it is the highest-value mined language in a run, because it is proven AND already spreading. it jumps the queue regardless of recurrence.

how to detect it: you have a `creator`-layer card and one or more `user`-layer cards carrying the same distinctive phrasing or frame. tag the user-side card(s) `diffusing`. the language has crossed from who-shapes-the-talk into what-the-market-says.

example: a creator coins "the export hostage problem" in a post (`voice_layer: creator`). three customer reviews later use "export hostage" unprompted (`voice_layer: user`). the customer cards get `diffusing`. that phrase is a candidate to lead the angle slate even at low recurrence.

diffusing is NOT a confidence level. a diffusing card still needs a confidence label set by the rules above. a `direct_quote` + `diffusing` card is the strongest single object a run can surface.
