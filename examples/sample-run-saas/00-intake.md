# 00: intake

golden run. this is the public proof artifact for Frontrun and the eval fixture the validator diffs against. it is a sanitized, synthetic slice modeled on a real corpus shape.

## market

shared team inbox software for small teams. the wedge phrase the market keeps using: "a shared inbox that isn't a whole helpdesk." our product in this run is **InboxRelay**, a lightweight shared inbox for teams under ~15 people who share an address like support@, info@, or hello@ and keep stepping on each other.

## business_type

saas

## corpus note (the 100,000+ framing)

the public newsletter frames this kit as built on top of "100,000+ public conversations." that is the corpus the production crawl walks. **this sample run is a sanitized slice of that corpus, not the whole thing.**

- exact traceable lower bound in this slice: **15 sources, 32 evidence cards.**
- the "100,000+" figure is a verified public lower bound for the production corpus, not a count of this run. treat it as a floor, re-verify before any hard number goes public.
- nothing in this packet claims survey-grade statistics. 15 sources is a demo slice. every number here traces to a file in `raw/`.

## sources in

- public reviews (G2, Capterra) of competitors and of InboxRelay
- public forum threads (Reddit: r/CustomerSuccess, r/smallbusiness)
- creator content (YouTube, LinkedIn, podcast) in the small-team-ops lane
- internal, anonymized: support tickets, sales-call notes, churn-survey free text

## sources out

- no private customer PII. all internal sources are anonymized.
- no production client data. names, ticket numbers, and URLs are synthetic.
- no scraped-but-unattributable text. if it can't point to a `raw/` file, it isn't here.
- no paid-survey panels. this run is qualitative voice mining, not quant.

## competitors in scope

- **Front**: powerful, broad. the "removed CSV export / hard to get data out" horror story lives here.
- **Help Scout**: strong for actual support departments; overkill for tiny teams; genuinely good knowledge base (do not attack that).
- **Hiver**: gmail-native; per-seat price creep is the recurring gripe.
- **Missive**: collision detection that genuinely works; the feature small teams actually want.
- **shared gmail labels**: the real status-quo competitor for the smallest teams. "works until it doesn't."

## audience

founders and heads of ops at teams of roughly 3 to 15 people who share an inbox. they are not a support department. they are allergic to setup, not to spending. they fear lock-in and they fear looking unprofessional when two people answer the same customer.

## confidence limits

- this is a 15-source slice. treat single-mention items as `weak_pattern` and keep them in the watchlist, not the angle slate.
- internal sources (tickets, sales notes, churn) are anonymized synthesis-safe, but they are a single channel each. cross-channel recurrence is what earns `strong_inference`.
- competitor claims (e.g. Front's export tier behavior) trace to a public reviewer's account, not to the competitor's own docs. flagged `do_not_use_yet` where we'd need to verify the vendor's current policy before naming it in live copy.

## goal: what to produce

a decision-ready packet an operator can run from without reopening the corpus:

- the ranked angles to choose this week's paid tests from, 3 to 4 marked ready to ship now (`06-angle-slate.md`)
- what the homepage hero and key LP sections should literally say (`07-brief-pack.md`)
- where it's safe to attack each competitor and where it is not (`04b-competitor-map.md`)
- which creators to email, mine, or watch (`05-creator-map.md`)
- the rising language to pre-empt and the noise to ignore (`08-watchlist.md`)

every claim carries a receipt. the operator stays the editor.
