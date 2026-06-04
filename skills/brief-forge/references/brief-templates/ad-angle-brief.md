# ad-angle brief template

`brief_type: ad_angle`

one paid angle, ready to build into a test cell. fill every field. the mined_hook is <= 12 words or it's not a hook, it's a sentence. every claim cites an `evidence_id`.

---

## angle
<the single idea this ad runs on. one line.>
> example: the migration isn't the hard part. your old tool's CSV export is the hostage.

## enemy_belief
<the specific wrong thing the market believes that this ad overturns. not a restatement of the angle.>
> example: "switching tools means a painful two-week migration."

## mined_hook
<the scroll-stopper. <= 12 words. traces to real market language.>
> example: "you're not staying for the tool. you're staying for the export."

## generic_hook
<the persona-mush version an average AI would write. honestly the mush, not a strawman.>
> example: "switch with confidence. migration made easy."

## proof_object + confidence
<the receipt that makes the claim land, and its confidence label.>
> example: 4 independent churn comments naming CSV export as the blocker. confidence: strong_inference.

## audience
<who this hits. the buyer, the trigger state they're in.>
> example: ops leads at 20-50 person SaaS teams mid-evaluation, blocked on data portability.

## objection_answered
<which objection from 04-objection-map.md this ad neutralizes.>
> example: "we can't afford the downtime of a migration."

## creative_direction
<format, visual, and the one beat the creative must land.>
> example: 9:16 screen-record of a one-click CSV import finishing in 6 seconds. no voiceover, on-screen timer.

## why_now
<the trigger event or shift that makes this urgent this week.>
> example: competitor just deprecated their export endpoint. their users are stranded right now.

## source_receipts
<min 1 evidence_id, each present in 02-evidence-cards.json.>
> example: [ev_004, ev_011, ev_019]

## what_we_would_NOT_say
<min 2. the persona-mush / vendor versions we refuse to run.>
> example:
> - "seamless migration experience"
> - "we make switching effortless for busy teams"

## operator_action
<verb (build|write|email|pause|test|capture|ship|assign|survey), object, channel_or_owner, this_week>
> example: test -> Meta ad set, $50/day, mined_hook vs generic_hook as control -> owner: media buyer -> this_week: true
