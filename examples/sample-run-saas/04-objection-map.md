# 04: objection map (defensive)

what you must ANSWER. friction, anxiety, workarounds, trust gaps, trigger events. forward-looking desires and buying language live in `03-voice-map.md`. this file is the part of the conversation where a deal stalls.

## objections (why they hesitate)

**"switching will eat a week."** migration fear is the deal blocker, ahead of price.
- receipts: ev_011, ev_012
- answer: lead with the measured import time. "connect gmail, team is in, about 20 minutes." show it, do not assert it. (ev_028 is the customer-side proof.)

**"i don't want to learn a status system."** they reject ceremony, not capability.
- receipts: ev_012, ev_027
- answer: name what we do NOT make them do (no statuses, no SLAs, no workflow builder). the absence is the feature.

**"it's per seat and it adds up."** the pricing objection. real, recurring, but flat.
- receipts: ev_006, ev_017, ev_021, ev_007
- answer: do not get pulled into a price fight on the category's terms. this objection has no wedge inside it (see `06-angle-slate.md`, the 3.2 loser). answer it with predictability framing if asked, do not build a campaign on it.

## anxieties (the fear under the objection)

**lock-in / "can i get my data out."** the deepest trust gap in the run. triggered by past trauma (a previous tool removed a depended-on feature) and by rare high-stakes events (a board data request).
- receipts: ev_001, ev_002, ev_018, ev_025, ev_026, ev_031
- trigger events: removed-feature trauma (ev_025), board/legal data request (ev_018)
- answer: a plain, unconditional portability promise, on any plan, today. but only if the product actually passes. see proof gap below.

**"will i look unprofessional in front of clients."** the double-reply is felt as a reputation risk, not an inconvenience.
- receipts: ev_019 ("clowns"), ev_020 ("trust killer. clients notice"), ev_008 ("they think we're a mess")

## workarounds (what they do today instead)

- **shared gmail labels.** the real status quo for the smallest teams. fails through diffusion of responsibility. (ev_010 "nobody owns anything")
- **slack-forwarding emails to ask "did you get this one".** the manual collision check. (ev_009 implied; ev_015 the "claim it" request is the desire to replace this)

## trust gaps and proof gaps

- **our own collision speed is inconsistent.** ev_029 says instant, ev_008 says 8-second lag. we cannot claim "instant" universally. PROOF GAP: capture a real median collision-warning latency before any "instant" claim ships.
- **our export speed is unproven under load.** ev_018 says it "felt slow" during a board request. PROOF GAP: time a full-account export and publish the number before leaning on the portability promise.
- **the Front export-tier claim is unverified.** ev_030 is `do_not_use_yet`. PROOF GAP: confirm Front's current published export policy before any competitor brief names their tiering.

## trigger events worth instrumenting

these are the moments willingness-to-pay flips, mine them for timing:
- a customer gets two different answers (the buy trigger). (ev_020)
- a client email sits for two days, unowned. (ev_010)
- a high-stakes data request the team cannot fulfill fast. (ev_018)
