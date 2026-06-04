# Embeddings recall-net report -- magnesium-sleep

- model: `text-embedding-3-small`  (backend: openai)
- threshold: **0.52**  (strong margin +0.05)
- cards: 21  user-layer cards: 12  creator frames: 3
- **classification flips proposed: 0**

> Candidates are SEMANTIC NEIGHBORS, not confirmed same-frame echoes. Two cards can be topically adjacent (both about magnesium forms) without carrying the same claim/polarity. A flip should be confirmed by a human or an LLM judge before changing a classification. Polarity is the main false-positive trap: the recall-net does NOT check that a user echo AGREES with the creator frame, so a contradicting user card (e.g. 'glycinate CAUSES my 3am wake-up' vs creator 'magnesium fixes night waking') can surface as a high-similarity neighbor. Treat would_flip_to as a prompt to review, never as an auto-merge.

## `glycinate-sleep-calm` -- diffusing
_Creators promote magnesium glycinate as part of a holistic sleep solution._

creator cards: ev_011  |  already surface-linked user cards: ev_006

| user card | sim | vs creator | also in user frame | verbatim |
|---|---|---|---|---|
| ev_001 | 0.576 | ev_011 | - | Mag glycinate is a total lifesaver! Sleeping way better, feeling way calmer,  and it even helps w/ muscle recovery after my workouts. |

## `glycinate-gentle-stomach` -- diffusing
_Magnesium glycinate is preferred for its gentleness on the stomach compared to citrate._

creator cards: ev_010  |  already surface-linked user cards: ev_017, ev_018

| user card | sim | vs creator | also in user frame | verbatim |
|---|---|---|---|---|
| ev_003 | 0.754 | ev_010 | - | doctors recommend magnesium glycinate. It's absorbable and it doesn't cause digestives issues as strong or bad as the other types of magnesium. |
| ev_005 | 0.525 | ev_010 | - | I found stacking Magnesium Glycinate with Magnesium L-threonate works better for me and my friends. |
| ev_001 | 0.523 | ev_010 | - | Mag glycinate is a total lifesaver! Sleeping way better, feeling way calmer,  and it even helps w/ muscle recovery after my workouts. |
