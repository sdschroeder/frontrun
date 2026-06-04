# 00b: scope contract

the corpus-sufficiency gate. this decides whether the pool is rich enough to produce a full angle slate or whether we cap it and say so.

## counts

- **source_count:** 15
- **evidence_count:** 32
- **distinct_source_types:** 8
  - review, forum, support_ticket, sales_call_notes, churn_survey, creator_video, creator_post, creator_podcast
- **recency window:** 2026-03-15 to 2026-05-20 (about 9 weeks)
- **thin_pool:** false

## why thin_pool is false

thresholds for this kit: a pool is thin below 12 sources OR below 3 distinct source types. (cross-channel recurrence on the top items is a soft signal on top of that.) we have 15 sources across 8 source types, so the pool is not thin.

- 15 sources clears the 10-source floor.
- 8 distinct source types clears the 4-type floor.
- the top promoted items recur across independent channels (export anxiety shows up in a competitor review, a churn survey, AND two sales calls; the "isn't a whole helpdesk" frame shows up in creator content AND user forums AND a review).

so the pool supports a full slate. no cap applied.

## corpus note

this is a sanitized slice of the larger "100,000+ public conversations" corpus described in `00-intake.md`. the slice is deliberately small so the whole chain (claim -> evidence card -> source index -> raw file) stays hand-verifiable. do not read the counts here as the size of the production corpus.

## what would have flipped thin_pool to true

if this run had only the 3 internal channels (tickets, sales notes, churn) and no public reviews/forums/creator content, distinct_source_types would still be fine but cross-channel recurrence would collapse to "single company's own customers." we'd downgrade the top items to weak_pattern, cap the slate at 3, and write a corpus_limitation_note here. it didn't, so we didn't.
