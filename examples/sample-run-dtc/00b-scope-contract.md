# 00b - scope contract

the corpus-sufficiency gate. run before any angle gets scored. if the pool is thin, the slate gets capped and we say so out loud.

## counts

- source_count: 16
- evidence_count: 27
- distinct_source_types: 6 (amazon_review, trustpilot_review, reddit_thread, tiktok_creator, tiktok_comments, support_email)
- recency window: 2026-04-09 to 2026-05-14 (35 days)
- independent platforms: 4 (Amazon, Trustpilot, Reddit, TikTok) + first-party email

## thresholds

- minimum sources for a full slate: 12. we have 16. pass.
- minimum distinct source types: 3. we have 6. pass.
- minimum independent platforms: 3. we have 4 plus first-party. pass.

## thin_pool

- thin_pool: false

the pool clears every threshold. the angle slate is NOT capped. we still hold the honesty line: no "73% of customers" math from 100 excerpts, no laundering comment volume into survey numbers.

## corpus_limitation_note

not thin, but bounded. this is a 35-day window on one brand's voice plus the creator layer above it. it is enough to rank angles and write briefs. it is not enough to claim market-wide prevalence. the format-switch churn is confirmed across three independent sources (ev_009, ev_017/ev_018, ev_022) plus a support-agent corroboration, which is why it earns a direct claim. the "3am cortisol spike" frame is confirmed as diffusing across creator and user voice (ev_001 creator, then ev_006, ev_012, ev_023 user) but its underlying mechanism is explicitly NOT established (ev_014, ev_023), so it ships as language, never as a medical claim.

## gate result

PASS. proceed to full pipeline. no angle cap.
