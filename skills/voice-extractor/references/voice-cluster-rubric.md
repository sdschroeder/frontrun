# Voice Cluster Rubric

clustering is where most VOC tools quietly destroy the value. they group "removed CSV export," "killed the export button," and "i lost my data export" into a tidy label called "export concerns" and the sharp, un-inventable language is gone. this rubric clusters for counting without flattening for copy.

## The rule

> cluster to count recurrence. never cluster to a label that replaces the verbatim.

a cluster is a set of cards that say the same thing. it has:
-> a **count** (how many independent sources) which feeds `recurrence` in scoring
-> an **exemplar**: the single sharpest verbatim in the cluster, kept exactly
-> the other members, each still its own card with its own verbatim preserved

the cluster's job is to tell the angle synthesizer "this recurs N times" while handing it the sharpest actual sentence to build on. you never hand downstream a smoothed summary in place of the words.

## Picking the exemplar

among cards in a cluster, the exemplar is the one that scores highest on specificity and emotional charge, not the most "representative" or "balanced" one. choose the phrase that names the exact object, moment, or number, and carries the visceral edge.

-> "they killed the export button two weeks before my renewal" beats "export issues."
-> "double-books room 3 every monday" beats "scheduling problems."
-> "i felt stupid for paying for a year up front" beats "pricing regret."

the boring, generic member never becomes the exemplar. it can stay in the cluster as a recurrence tick, but it does not get to speak for the group.

## When NOT to cluster

-> different tensions. "export is slow" (speed) and "they removed export" (switching) are different fights. do not merge on a shared noun.
-> different themes. a `pricing` card and a `trust` card that happen to share a word stay separate.
-> a singular, sharp outlier. a one-off phrase so specific and charged it is its own object does not get absorbed into a fuzzy nearby cluster. let it stand alone as a `weak_pattern` card. it may be exactly the wedge.

## User voice vs creator voice (different extraction)

the two layers are extracted differently because they answer different questions.

| | user voice (`voice_layer: user`) | creator voice (`voice_layer: creator`) |
|---|---|---|
| answers | what the market feels and says | who shapes how the market talks |
| the unit | the **phrase** | the **frame** (a claim, hook, or format plus its reach) |
| cluster on | shared tension and shared verbatim | shared frame, even when the words differ |
| scored later on | recurrence, charge, commercial intent | language velocity, audience fit, who is downstream |
| role in the run | confirming indicator | leading indicator |

extraction differences:
-> for **user voice**, preserve the literal phrase. the exemplar is a sentence. you are mining what to quote.
-> for **creator voice**, preserve the frame and its source. the exemplar is a hook or a claim plus the creator's reach. two creators can express the same frame in different words and still cluster, because the frame is the unit, not the wording.
-> when a creator frame reappears in user phrasing, that crossover is the `diffusing` signal (see `evidence-confidence.md`). flag the user-side cards.

creator voice is the leading indicator: it shows where the category's language is heading before users have fully adopted it. user voice confirms what has already landed. a run uses creator voice to anticipate and user voice to verify.
