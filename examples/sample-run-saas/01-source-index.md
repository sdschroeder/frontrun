# 01: source index

every source in the run. the chain starts here: a claim points to an `evidence_id`, which points to a `source_id` in this table, which points to a file in `raw/`.

reliability scale: `high` (attributable public review/forum or first-party internal record), `medium` (public creator content, opinion-shaped), `low` (hearsay or claim about a third party we have not independently verified).

| src_id | source_type | platform | url_or_path | date | speaker_type | reliability | is_public |
|---|---|---|---|---|---|---|---|
| src_001 | review | G2 | raw/source-001.md (G2 Front review, synthetic url) | 2026-04-18 | reviewer | high | public |
| src_002 | forum | Reddit | raw/source-002.md (r/CustomerSuccess, synthetic url) | 2026-05-02 | customer | high | public |
| src_003 | review | Capterra | raw/source-003.md (Capterra Hiver review, synthetic url) | 2026-03-29 | reviewer | high | public |
| src_004 | support_ticket | InboxRelay Helpdesk | raw/source-004.md (ticket #4471, anonymized) | 2026-05-11 | customer | high | anonymized |
| src_005 | sales_call_notes | Gong | raw/source-005.md (discovery call, anonymized) | 2026-05-07 | prospect | high | anonymized |
| src_006 | review | G2 | raw/source-006.md (G2 Help Scout review, synthetic url) | 2026-04-02 | reviewer | high | public |
| src_007 | creator_video | YouTube | raw/source-007.md (@opswithoutdrama, synthetic url) | 2026-04-25 | creator | medium | public |
| src_008 | creator_post | LinkedIn | raw/source-008.md (Marcus Reyes post + comments) | 2026-05-14 | creator | medium | public |
| src_009 | review | Capterra | raw/source-009.md (Capterra Missive review, synthetic url) | 2026-03-15 | reviewer | high | public |
| src_010 | churn_survey | InboxRelay | raw/source-010.md (exit survey free-text, anonymized) | 2026-04-30 | customer | high | anonymized |
| src_011 | forum | Reddit | raw/source-011.md (r/smallbusiness, synthetic url) | 2026-05-19 | customer | high | public |
| src_012 | review | G2 | raw/source-012.md (G2 InboxRelay review, synthetic url) | 2026-05-09 | reviewer | high | public |
| src_013 | sales_call_notes | Gong | raw/source-013.md (discovery call, anonymized) | 2026-05-16 | prospect | high | anonymized |
| src_014 | creator_podcast | Spotify | raw/source-014.md (@smallteambiginbox, synthetic url) | 2026-05-05 | creator | medium | public |
| src_015 | support_ticket | InboxRelay Helpdesk | raw/source-015.md (ticket #4503, anonymized) | 2026-05-20 | customer | high | anonymized |

## reliability notes

- creator sources (src_007, src_008, src_014) are `medium`: real public voice but opinion-shaped and reach-weighted, not neutral reports.
- the Front export claim (src_001) is a reviewer's first-hand account, reliability `high` as a *quote*, but the underlying claim about Front's current export tiering is `do_not_use_yet` until we verify the vendor's live policy. see the relevant card in `02-evidence-cards.json`.
