# category-watchlist brief template

`brief_type: category_watchlist`

the serial artifact that drives 08-watchlist.md. it's the only brief that compares to the previous run, and the only place weak_pattern / do_not_use_yet items live. every line carries source_receipts + a confidence label. ONE operator_action at the end: the single thing to do this week. if there's no prior run, write "baseline run, no delta yet" wherever a delta is expected.

---

## rising_phrases
<phrases gaining velocity. each with recurrence delta vs last run + confidence.>
> example:
> - "data hostage" -> up from 1 to 4 mentions (delta +3). confidence: strong_inference. receipts: [ev_019, ev_022]. diffusing.
> - "switch tax" -> new this run (delta: baseline). confidence: weak_pattern. receipts: [ev_031].

## creators_framing_category
<who's minting the language to track. each with why they matter + confidence.>
> example: @opsmaria -> coined "data hostage," users now repeat it. confidence: strong_inference. receipts: [ev_019].

## competitor_claims_spreading
<claims gaining ground we may need to pre-empt. each with delta + confidence.>
> example: "[competitor] now markets 'one-click export' too" -> new, delta baseline. confidence: weak_pattern. receipts: [ev_028].

## objections_getting_louder
<friction trending up. each with delta + confidence.>
> example: "worried about hidden migration costs" -> up from 0 to 3 (delta +3). confidence: strong_inference. receipts: [ev_033, ev_034, ev_035].

## formats_hooks_to_test
<mechanics worth a cheap test. each with confidence.>
> example: on-screen import timer with no voiceover -> creator format converting elsewhere. confidence: weak_pattern. receipts: [ev_021].

## noise_to_ignore
<explicit. the loud-but-useless clusters named so they stop re-surfacing. each with the reason.>
> example:
> - "pricing" (47 mentions) -> failed the scorecard gate, specificity 1. loud, useless. ignore.
> - generic "great product" reviews -> no tension, no object. ignore.

## what_we_would_NOT_say
<min 2. the watchlist-mush we refuse to elevate into the slate prematurely.>
> example:
> - "data hostage is taking over the category" (overclaim from 4 mentions)
> - "competitors are scared of us" (no evidence)

## source_receipts
<min 1 evidence_id across the watchlist.>
> example: [ev_019, ev_022, ev_031, ev_033]

## operator_action (single, the one thing this week)
<verb (build|write|email|pause|test|capture|ship|assign|survey), object, channel_or_owner, this_week>
> example: capture -> 5 more verbatim mentions of "data hostage" to promote it to the slate next run -> owner: growth -> this_week: true
