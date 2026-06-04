# 06-angle-slate.md

> RANKED, SCORED opportunities. one block per angle. only `direct_quote` and `strong_inference` items reach this file. `weak_pattern` and `do_not_use_yet` live in `08-watchlist.md` only. each block validates as a market-voice-run "opportunity". when `thin_pool == true`, this file is capped at 3 angles.

copy into `market-voice-runs/YYYY-MM-DD-<market-slug>/06-angle-slate.md`. rank blocks by `ranked_score`, highest first. one opportunity block below shows every required field.

---

## #1 - <angle_name>

> the human-readable block. the machine-readable mirror is the JSON at the bottom; keep them in sync.

- **thesis:** <the one-sentence claim this angle makes>
- **enemy_belief:** <the specific wrong thing the market currently believes. NOT a restatement of angle_name. no enemy = dropped from slate>
- **generic_version:** "<the flattened, persona-mush phrasing this beats>"
- **mined_version:** "<the sharp, source-derived phrasing>"
- **why_mined_wins:** <one line: what the mined version has that the generic one doesn't>
- **proof_object:** <the receipt that makes it land: number, demo, before/after, named moment>
- **best_use_case:** <ads | landing_page | seo | positioning | creator_partnerships | product_messaging>
- **proof_gap:** <what proof is still missing before this goes live>
- **confidence:** <direct_quote | strong_inference>
- **source_receipts:** ev_001, ev_004
- **what_we_would_NOT_say:** ["<persona-mush version>", "<vendor-language version>"]  (min 2)
- **operator_action:** {verb: <build|write|email|pause|test|capture|ship|assign|survey>, object: "<the literal asset>", channel_or_owner: "<who/where>", this_week: <true|false>}

### scorecard line

`specificity <1-5> | recurrence <1-5> | emotional_charge <1-5> | commercial_intent <1-5> | proof_strength <1-5> | differentiation <1-5>`

```
opportunity_score     = specificity + recurrence + emotional_charge + commercial_intent + proof_strength + differentiation     # 6-30
usefulness_multiplier = (specificity + commercial_intent + differentiation) / 15                                              # 0.4-1.0
ranked_score          = opportunity_score * usefulness_multiplier                                                             # 0-30
```

worked: e.g. `S5 R3 E4 C5 P4 D5` -> raw 26, mult (5+5+5)/15 = 1.0, **ranked_score = 26.0**.

**promotion gate (must clear to be on this file):** `specificity >= 4 AND (commercial_intent >= 4 OR differentiation >= 4)`. recurrence alone never promotes.

### machine-readable mirror

```json
{
  "angle_name": "<angle_name>",
  "thesis": "<thesis>",
  "enemy_belief": "<enemy_belief>",
  "generic_version": "<generic_version>",
  "mined_version": "<mined_version>",
  "why_mined_wins": "<why_mined_wins>",
  "proof_object": "<proof_object>",
  "best_use_case": "positioning",
  "proof_gap": "<proof_gap>",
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
  "source_receipts": ["ev_001", "ev_004"],
  "what_we_would_NOT_say": ["<persona-mush version>", "<vendor-language version>"],
  "operator_action": {
    "verb": "test",
    "object": "<the literal asset, e.g. Meta ad set, $50/day, 7-day vs control hook X>",
    "channel_or_owner": "<who/where>",
    "this_week": true
  }
}
```

---

## #2 - <next angle_name>

<repeat the block above.>

---

## gate reminders

- only `direct_quote` and `strong_inference` confidence is legal on this file.
- every block needs all required opportunity fields. a missing field fails `validate_run.py`.
- `enemy_belief` must not echo `angle_name`.
- `source_receipts` min length 1, each `ev_NNN` must exist in `02-evidence-cards.json`.
- `what_we_would_NOT_say` min length 2.
- if `thin_pool == true`, no more than 3 blocks, and `00b-scope-contract.md` carries the `corpus_limitation_note`.
