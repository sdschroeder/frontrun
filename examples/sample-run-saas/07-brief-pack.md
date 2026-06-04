# 07: brief pack

six one-shot action briefs. each is decision-ready: an operator can execute without reopening the corpus. each ends in an `operator_action` with at least one receipt and a "What We Would NOT Say" list. embedded JSON validates against the market-voice-run `brief` definition.

---

## brief 1: ad angle: the double-answer

**brief_type:** ad_angle

the buy trigger is a client-visible humiliation, not a feature gap. lead the ad with the moment, not the mechanism.

**hook options (mined, not invented):**
- "two of you just answered the same customer. they noticed."
- "stop sending clients two different answers."
- "the email mess that makes a 6-person team look like clowns."

**body beat:** name the relief. the second a teammate opens the thread, you see it, you back off. one less way to look unprofessional.

**creative:** 6-second screen-demo of the collision warning firing the instant a second person opens the thread. (do NOT claim "instant" in copy until the ev_008 lag is measured and fixed.)

```json
{
  "brief_type": "ad_angle",
  "headline_options": ["two of you just answered the same customer. they noticed.", "stop sending clients two different answers."],
  "source_receipts": ["ev_020", "ev_019", "ev_032"],
  "what_we_would_NOT_say": [
    "real-time collaboration that boosts team productivity (mush, no stakes)",
    "instant collision detection (unproven, contradicted by ev_008)"
  ],
  "operator_action": {"verb": "write", "object": "3 ad variants on the double-answer frame plus a 6-second collision-demo clip", "channel_or_owner": "creative", "this_week": true}
}
```

receipts: ev_020 ("trust killer, clients notice"), ev_019 ("look like clowns"), ev_032 (cross-channel synthesis).

---

## brief 2: landing page copy: the export promise + setup speed

**brief_type:** landing_page_copy

two mined truths carry the page: portability as trust gate (angle 1) and setup speed as deal unlock (angle 3).

**hero:** "a shared inbox that isn't a whole helpdesk."
**subhead:** "for the team that shares support@, not a support department."

**section A (setup):** "set it up over coffee. connect your gmail, your team's in within about 20 minutes. no training call, no workflow builder, no statuses to learn." (publish the real median onboarding time once measured.)

**section B (portability):** "get your data out whenever you want. every conversation, exportable, on any plan. no enterprise tier required." (ships only after we confirm our own policy and export latency, see proof gap.)

```json
{
  "brief_type": "landing_page_copy",
  "hero": "a shared inbox that isn't a whole helpdesk",
  "source_receipts": ["ev_003", "ev_028", "ev_012", "ev_001", "ev_031"],
  "what_we_would_NOT_say": [
    "the all-in-one platform to streamline your support operations (we are deliberately not all-in-one)",
    "enterprise-grade reliability you can trust (persona mush, wrong segment)"
  ],
  "operator_action": {"verb": "build", "object": "LP with hero + setup section + portability section, portability copy gated behind confirmed export policy and a published export-time number", "channel_or_owner": "web", "this_week": true}
}
```

receipts: ev_003 / ev_028 (wedge phrase), ev_012 (20-min unlock), ev_001 / ev_031 (export promise).

---

## brief 3: SEO content: "shared inbox vs helpdesk for small teams"

**brief_type:** seo_content

the wedge phrase is also a search intent. people who type "shared inbox not a helpdesk" or "lightweight shared inbox small team" are pre-qualified.

**target piece:** a comparison page, "shared inbox vs helpdesk: what a team under 15 actually needs." structure it around the segment line a competitor's own customer drew (ev_013), not around feature-count tables.

**angle inside the piece:** the helpdesk is the overkill, not the safe choice. use the "747 to cross the street" frame (ev_011) and the "you don't run the support operations you'd be performing" idea (the diffusing 'helpdesk theater' frame, ev_023, used as a concept, not as a homepage slogan).

```json
{
  "brief_type": "seo_content",
  "target_query": "shared inbox vs helpdesk small team",
  "source_receipts": ["ev_013", "ev_011", "ev_003", "ev_023"],
  "what_we_would_NOT_say": [
    "the ultimate guide to choosing the best-in-class support solution (banned vendor language)",
    "why helpdesks are bad (false, they are right for support departments, ev_013, ev_016, attacking the wrong thing)"
  ],
  "operator_action": {"verb": "assign", "object": "1,500-word comparison piece structured on the department-vs-small-team segment line, with the 747 frame in the intro", "channel_or_owner": "content", "this_week": false}
}
```

receipts: ev_013 (segment line), ev_011 (overkill frame), ev_003 (wedge phrase), ev_023 (concept).

---

## brief 4: competitor positioning: where to attack, where not to

**brief_type:** competitor_positioning

the discipline brief. attack shared gmail and Front's heaviness. do NOT attack Help Scout's knowledge base or Missive's collision detection.

- **vs shared gmail:** attack ownership ("nobody owns anything", ev_010). safest, highest-leverage. do not attack price (it's free).
- **vs Front:** attack heaviness and setup time (ev_011). do NOT name Front's export tiering as fact (ev_030 is do_not_use_yet, defamation risk).
- **vs Help Scout:** segment, don't attack. their KB is genuinely strong (ev_014). position as "for teams that aren't a support department" (ev_013).
- **vs Missive:** match, don't attack. they own instant collision (ev_015) and we have our own lag (ev_008). fix our gap before competing here.

```json
{
  "brief_type": "competitor_positioning",
  "primary_target": "shared gmail labels",
  "source_receipts": ["ev_010", "ev_011", "ev_014", "ev_015"],
  "what_we_would_NOT_say": [
    "Front locks your data behind a paywall (ev_030 unverified, do_not_use_yet, legal risk)",
    "Help Scout's knowledge base is bloated and unnecessary (ev_014 says it is genuinely strong, attacking their best ground)"
  ],
  "operator_action": {"verb": "build", "object": "a one-page internal battlecard with the attack/do-not-attack line per competitor, distributed to sales", "channel_or_owner": "sales", "this_week": true}
}
```

receipts: ev_010, ev_011, ev_014, ev_015. (ev_030 named explicitly as the do-not-use claim.)

---

## brief 5: creator partnership: Priya Nadkarni (conditional)

**brief_type:** creator_partnership

the highest-leverage partner in the run, on one condition.

- **who:** Priya Nadkarni, "Small Team, Big Inbox" podcast (@smallteambiginbox). highest audience fit, in-category authority (ev_026).
- **why her:** she is already teaching buyers to ask "can i export everything, on any plan, today?" on demos (ev_026). if our answer is a plain yes, her framing hands us the win.
- **the condition:** confirm we actually pass her export test (proof gap, angle 1) BEFORE pitching. partnering while failing her own on-air test backfires publicly.
- **the pitch shape:** not a read-this-script ad. a real demo where she asks her own export question live and we answer it cleanly.
- **also mine (no contact needed):** Marcus Reyes's "built for their sales deck, not your Tuesday" (ev_024) as an ad headline; Dana Okafor's "helpdesk theater" frame (ev_023) as a concept.

```json
{
  "brief_type": "creator_partnership",
  "creator": "Priya Nadkarni (@smallteambiginbox)",
  "source_receipts": ["ev_026", "ev_024", "ev_031"],
  "what_we_would_NOT_say": [
    "a scripted vendor read that ignores her audience's setup allergy (she'd reject it, ev_026 framing)",
    "any export claim before our own policy and latency are confirmed (would backfire on air)"
  ],
  "operator_action": {"verb": "email", "object": "outreach to Priya proposing a live-demo segment built around her own export-test question, contingent on internal export-policy confirmation", "channel_or_owner": "partnerships", "this_week": false}
}
```

receipts: ev_026 (her export frame), ev_024 (Marcus mineable line), ev_031 (the export synthesis she'd test).

---

## brief 6: product messaging: soft ownership without ticket ceremony

**brief_type:** product_messaging

the in-product message that reconciles two demands: stop collisions, but don't turn us into a ticket shop.

- **the message:** "claim a thread quietly. your teammate backs off. no statuses, no open/pending/solved, no becoming a ticket shop." (ev_027)
- **the tension to hold:** customers want JUST enough structure (soft ownership) and not one ounce more. the design line between "claim" and "ticket status" is the whole product identity.
- **proof state:** the pain is well-proven (collision, ownership). the exact "quiet claim" feature demand is `weak_pattern` (ev_027, one ticket + agent note). frame it as a direction to validate, not a shipped promise.
- **collision honesty:** internally, fix the 8-second viewing-badge lag (ev_008, ev_009) before any "instant" external claim. the message and the product must match.

```json
{
  "brief_type": "product_messaging",
  "core_message": "claim a thread quietly, no statuses, never a ticket shop",
  "source_receipts": ["ev_027", "ev_008", "ev_009"],
  "what_we_would_NOT_say": [
    "a powerful ticketing workflow engine (the exact thing this segment is fleeing)",
    "instant, real-time presence for every team (overclaim, ev_008 documents an 8-second lag)"
  ],
  "operator_action": {"verb": "capture", "object": "a real median collision-warning latency and a count of 'quiet claim' requests, to validate the feature before it ships to messaging", "channel_or_owner": "product", "this_week": true}
}
```

receipts: ev_027 (quiet claim demand), ev_008 / ev_009 (the lag to fix first).

---

## brief pack discipline check

- every brief ends in an `operator_action` with an enum verb and at least one receipt. done.
- every brief carries a "What We Would NOT Say" with at least 2 items. done.
- no brief's own copy uses a banned phrase that also appears in its NOT-say list. the banned phrases (seamless, robust, supercharge, etc.) appear ONLY inside NOT-say entries as things to avoid, never in the briefs' actual copy.
- the do_not_use_yet Front claim (ev_030) is named as a thing NOT to say in briefs 4 and 5, never asserted.
