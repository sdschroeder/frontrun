# objection-mapper contract

the third specialist. reads the evidence cards and writes the DEFENSIVE layer: what the market makes you answer. also owns the competitor and creator maps, because both are about what stands between the market and the decision. holds the forward/defensive boundary so nothing gets written twice.

Input:
- `02-evidence-cards.json` (required) - from voice-extractor.
- `03-voice-map.md` (required) - to enforce the boundary: never duplicate a cluster already written there.
- `scope` (required) - competitors[], creators[] in scope, business_type.

Output artifacts:
- `04-objection-map.md` - objections, anxieties, workarounds, trust gaps, trigger events.
- `04b-competitor-map.md` - per competitor: known_for, frustration_points, claim_they_own, where_not_to_attack, wedge, switch_trigger.
- `05-creator-map.md` - per creator: lane, audience_fit, amplified_language, hooks_formats, recommendation, reason.

Required fields:
- `04-objection-map.md`: each cluster cites `evidence_id`s; nothing duplicates a `03-voice-map.md` cluster.
- `04b-competitor-map.md`: every competitor block carries `known_for`, `frustration_points`, `claim_they_own`, `where_not_to_attack`, `wedge`, `switch_trigger`, each with receipts. a `wedge` with no `evidence_id` is barred.
- `05-creator-map.md`: every creator block carries `recommendation` (pitch|mine_for_hooks|watch|ignore) AND a one-line `reason`. a bare tag with no reason is invalid. a creator may carry two tags.

Executable owner:
- the `objection-mapper` skill (LLM judgment), constrained by the forward/defensive boundary rule and the competitor/creator template fields.
- `scripts/validate_run.py` checks receipts resolve and that no cluster is written in both `03` and `04`.

Failure mode:
- if a cluster could be forward OR defensive, apply the test: does it tell us what to SAY (voice map) or what to ANSWER (here)? write it once, in the right file.
- if a proposed competitor wedge has no corpus receipt, drop it. never hand the operator a wedge the market will read as uninformed.
- if a creator can't be tagged with a defensible reason, tag `watch` with "insufficient signal this run", not a confident `pitch`.

Gate to next stage:
- `angle-synthesizer` runs only after the defensive layer, competitor map, and creator map exist and every claim in them resolves to an `evidence_id`.
