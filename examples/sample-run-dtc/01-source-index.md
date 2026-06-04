# 01 - source index

every source, every id, every path. this is the middle link in the traceability chain: card -> source_id -> this table -> file in raw/.

| src_id | source_type | platform | speaker_label | url / path | date | reliability | visibility | raw file |
|---|---|---|---|---|---|---|---|---|
| src_001 | tiktok_creator | TikTok | @restlessrachel | https://www.tiktok.com/@restlessrachel/video/SYNTHETIC-3am-cortisol | 2026-04-09 | high | public | raw/source-001.md |
| src_002 | tiktok_comments | TikTok | commenters under @restlessrachel video | https://www.tiktok.com/@restlessrachel/video/SYNTHETIC-3am-cortisol | 2026-04-10 | medium | public | raw/source-002.md |
| src_003 | amazon_review | Amazon | NightShiftNurse | https://www.amazon.com/SYNTHETIC-lull-mag/reviews/r-003 | 2026-04-22 | high | public | raw/source-003.md |
| src_004 | amazon_review | Amazon | DanaR_LI | https://www.amazon.com/SYNTHETIC-lull-mag/reviews/r-004 | 2026-05-02 | high | public | raw/source-004.md |
| src_005 | trustpilot_review | Trustpilot | Karen P. | https://www.trustpilot.com/reviews/SYNTHETIC-lull-005 | 2026-04-28 | medium | public | raw/source-005.md |
| src_006 | reddit_thread | Reddit | r/supplements OP + replies | https://www.reddit.com/r/supplements/SYNTHETIC-3am-mag-006 | 2026-04-25 | medium | public | raw/source-006.md |
| src_007 | reddit_thread | Reddit | r/supplements OP + replies | https://www.reddit.com/r/supplements/SYNTHETIC-form-confusion-007 | 2026-05-06 | medium | public | raw/source-007.md |
| src_008 | support_email | email | customer "Marcus" + support agent note | internal://lull-support/ticket-8841 | 2026-05-09 | high | private | raw/source-008.md |
| src_009 | amazon_review | Amazon | TiredDadOf3 | https://www.amazon.com/SYNTHETIC-lull-mag/reviews/r-009 | 2026-05-01 | high | public | raw/source-009.md |
| src_010 | trustpilot_review | Trustpilot | Mike | https://www.trustpilot.com/reviews/SYNTHETIC-lull-010 | 2026-05-03 | medium | public | raw/source-010.md |
| src_011 | tiktok_creator | TikTok | @thesupplementpharmacist | https://www.tiktok.com/@thesupplementpharmacist/video/SYNTHETIC-forms | 2026-04-18 | high | public | raw/source-011.md |
| src_012 | amazon_review | Amazon | SwitchedFromCalm | https://www.amazon.com/SYNTHETIC-lull-mag/reviews/r-012 | 2026-05-07 | high | public | raw/source-012.md |
| src_013 | trustpilot_review | Trustpilot | GummyOrNothing | https://www.trustpilot.com/reviews/SYNTHETIC-lull-013 | 2026-05-11 | medium | public | raw/source-013.md |
| src_014 | amazon_review | Amazon | HappyCustomer22 | https://www.amazon.com/SYNTHETIC-lull-mag/reviews/r-014 | 2026-04-30 | high | public | raw/source-014.md |
| src_015 | support_email | email | customer "Priya" + support agent note | internal://lull-support/ticket-8902 | 2026-05-12 | high | private | raw/source-015.md |
| src_016 | reddit_thread | Reddit | r/supplements OP + reply | https://www.reddit.com/r/supplements/SYNTHETIC-cortisol-myth-016 | 2026-05-14 | medium | public | raw/source-016.md |

## source-type distribution

- amazon_review: 5 (src_003, src_004, src_009, src_012, src_014)
- trustpilot_review: 3 (src_005, src_010, src_013)
- reddit_thread: 3 (src_006, src_007, src_016)
- tiktok_creator: 2 (src_001, src_011)
- tiktok_comments: 1 (src_002)
- support_email: 2 (src_008, src_015)

total: 16 sources, 6 distinct types.

## visibility

- public: 14
- private (anonymized first-party support): 2 (src_008, src_015). quoted with names reduced to first-name only.
