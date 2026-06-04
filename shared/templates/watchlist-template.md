# 08-watchlist.md

> the SERIAL artifact. the only one that compares to the previous run. rising phrases, creators framing the category, and noise to ignore. this is the retention loop: a reason to re-run next week. carries a `delta_vs_last_run` block. also the home for every `weak_pattern` and `do_not_use_yet` item that never reached the angle slate.

copy into `market-voice-runs/YYYY-MM-DD-<market-slug>/08-watchlist.md`. on the first run, `delta_vs_last_run` says "first run, no baseline."

---

## rising phrases (gaining velocity, not yet promotable)

language that's moving but hasn't cleared the angle-slate gate. directional. test, don't build the page on it.

| phrase | confidence | first seen | trend | receipts |
|---|---|---|---|---|
| "<phrase>" | <weak_pattern \| do_not_use_yet> | <YYYY-MM-DD or this run> | <new \| rising \| flat \| fading> | ev_022 |
| "<phrase>" | <...> | <...> | <...> | ev_023 |

## creators framing the category (leading edge)

creators tagged `watch` or upstream of category language. who to re-check next run for velocity.

- **<creator>** -> framing: "<the phrase / frame they're pushing>" -> status: <rising | flat | fading> -> receipts: ev_024

## diffusing watch (the queue-jumpers)

phrases now in BOTH creator and user voice. these are the highest-value language in the run and the first to consider promoting next time.

- **"<phrase>"** -> minted by <creator>, repeated by <users> -> receipts: ev_025

## noise to ignore (explicit excludes, with reasons)

loud-but-useless language that keeps surfacing. naming it here stops it re-surfacing next run.

- **"<phrase>"** -> why ignored: <flat, generic, no commercial intent, e.g. "pricing" with no object> -> receipts: ev_026

---

## delta_vs_last_run

> the block that makes this artifact serial. on run #1, fill `baseline` with "first run, no baseline" and leave the diffs empty.

```json
{
  "previous_run": "<market-voice-runs/YYYY-MM-DD-<market-slug> or null>",
  "baseline": "<first run, no baseline | compared to previous run dated YYYY-MM-DD>",
  "newly_rising": [
    {"phrase": "<phrase>", "from_trend": "<new|fading>", "to_trend": "rising", "receipts": ["ev_022"]}
  ],
  "newly_promoted": [
    {"phrase": "<phrase>", "moved_to": "06-angle-slate.md", "reason": "<cleared the gate: specificity>=4 and commercial_intent>=4>"}
  ],
  "newly_faded": [
    {"phrase": "<phrase>", "from_trend": "rising", "to_trend": "fading", "reason": "<stopped recurring>"}
  ],
  "still_noise": ["<phrase>"]
}
```

---

## confidence gate (mechanical)

`weak_pattern` and `do_not_use_yet` items live ONLY here, never in `06-angle-slate.md`. this file is where directional language waits until it earns promotion. the validator enforces the split: a `weak_pattern` item found on the angle slate fails the run.
