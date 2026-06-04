# 07-brief-pack.md

> the container for 6 one-shot action briefs. each brief is decision-ready: a competent operator executes it without re-opening the corpus. every brief validates as a market-voice-run "brief", carries >=1 source receipt, lists >=2 "what we would NOT say", and ends in an operator action.

copy into `market-voice-runs/YYYY-MM-DD-<market-slug>/07-brief-pack.md`. six briefs, in order. each slots a `brief_type` from the schema enum.

---

## the 6 briefs and how each slots in

| # | brief | `brief_type` | feeds from | answers |
|---|---|---|---|---|
| 1 | ad angle | `ad_angle` | angle slate top picks | what to put in paid this week |
| 2 | landing page copy | `landing_page_copy` | voice map + objection map | what the hero / sections literally say |
| 3 | seo content | `seo_content` | buying language + workarounds | which briefs to assign, in market language |
| 4 | competitor positioning | `competitor_positioning` | competitor map | where it's safe to attack the incumbent |
| 5 | creator partnership | `creator_partnership` | creator map `pitch` tags | which creators to email and with what |
| 6 | product messaging | `product_messaging` | diffusing language + outcomes | what the positioning one-pager locks |

> note: the 7th template, `category_watchlist`, is its own serial artifact at `08-watchlist.md`. it is NOT one of the 6 briefs here, but it shares the brief schema (`brief_type: category_watchlist`).

---

## brief block (repeat per brief, fill every required field)

### brief <#> - <human title>

- **brief_type:** <ad_angle | landing_page_copy | seo_content | competitor_positioning | creator_partnership | product_messaging>
- **the recommendation:** <plain-language what-to-do, in market words, not vendor words>
- **the copy / spec:** <the literal deliverable. for an LP brief, the actual hero line. for an ad brief, the actual hook.>
- **source_receipts:** ev_001, ev_004  (min 1, each chain-resolves to raw/)
- **what_we_would_NOT_say:** ["<persona-mush version>", "<vendor-language version>"]  (min 2)
- **proof_gap:** <what's still unproven before this ships, if anything>
- **operator_action:** {verb: <build|write|email|pause|test|capture|ship|assign|survey>, object: "<literal asset>", channel_or_owner: "<who/where>", this_week: <true|false>}

```json
{
  "brief_type": "landing_page_copy",
  "source_receipts": ["ev_001", "ev_004"],
  "what_we_would_NOT_say": ["<persona-mush version>", "<vendor-language version>"],
  "operator_action": {
    "verb": "write",
    "object": "<literal asset>",
    "channel_or_owner": "<who/where>",
    "this_week": true
  }
}
```

---

## hard rules across all 6

- every brief ends in an `operator_action` with a real verb from the enum. "consider improving messaging" fails: "consider" is not a verb.
- every brief carries >=1 `source_receipts`. a brief with zero receipts is flagged by the validator.
- every brief lists >=2 `what_we_would_NOT_say` entries.
- the validator throws a contradiction error if a brief's own copy contains a phrase that's also in its `what_we_would_NOT_say` list, or a banned phrase ("actionable insights", "single source of truth", "seamless", "robust", "leverage" as a verb, "game-changer", and the rest of the list).
- no strategy summary without a brief. an insight with no operator action is banned.
