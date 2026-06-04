# what not to include

two separate questions live in this doc.

1. what you should NOT feed the kit as input.
2. what the kit deliberately does NOT ship.

both have the same root: protect the machine, and keep the support surface small enough that one person can stand behind it.

---

## what NOT to feed it

the kit ingests raw market voice. that does not mean everything is fair game as input. two hard rules.

### no PII you cannot use

the `is_public` column exists so the kit knows how it may use a quote. you have to be honest in that column for it to mean anything.

-> **do not paste private support tickets and tag them `public`.** a support ticket is `private`. a sales-call note is `private`. an anonymized review where you stripped the name is `anonymized`. the kit uses this to decide whether an angle can quote exact words in live copy. mislabel it and you risk shipping a customer's private words to a landing page.
-> **strip names, emails, phone numbers, account IDs, and order numbers before import** unless the source is genuinely public and you have the right to quote it. the `verbatim` should be the language, not the person.
-> **do not import voice you have no right to use.** a competitor's private community, a leaked transcript, a scraped dataset you are not licensed for. the kit will happily mine it; that does not make it yours to ship.

the kit is an anti-flattening machine, not a compliance layer. it trusts your `is_public` labels. label honestly.

### no fabricated quotes

this is the one that kills the whole product if you break it. the entire value is that every claim traces to a real sentence someone actually said.

-> **do not invent verbatims.** do not write "i churned the day they removed CSV export" because it sounds good and you think a customer probably felt that way. if no one said it, it is not voice. it is you guessing, which is exactly the failure the kit exists to stop.
-> **do not "clean up" a verbatim into something punchier.** the typos, the run-ons, the blunt phrasing are the signal. the schema keeps `verbatim` and `interpretation` as separate fields for this reason. put your reading in `interpretation`. leave the market's words alone.
-> **do not pad a thin pool with synthetic rows to dodge the `thin_pool` cap.** the kit caps the angle slate when the pool is thin and makes you say so. that is a feature. faking volume to clear the gate launders comment noise into survey math, which is the exact mush the kit refuses to produce.

if you would not put it in front of the customer who supposedly said it, do not put it in `verbatim`.

---

## what the KIT deliberately does not ship

V1 is an import contract, not a collection system. these omissions are decisions, not gaps. each one has a reason.

### no scrapers

no scraper scripts. no selectors. no crawl logic. nothing that goes out and pulls reviews, comments, or posts for you.

**why:** a scraper kit's support queue is broken selectors, rotated auth, rate limits, and changed endpoints. forever. that is a full-time maintenance job and it is not the job worth doing. a CSV importer has exactly one failure mode, "your columns don't match," and the normalizer catches it deterministically the second you run it. collection is a commodity. the extraction-to-briefs machine is the moat. the kit ships the machine.

### no auth / no key management

no OAuth flows. no API key storage. no connectors into Zendesk, Gong, G2, or anything else.

**why:** the moment the kit holds your credentials, it owns your security surface and your token-rotation headaches. it does not need them. you export with the tool you already pay for; the kit reads the file. zero keys means zero key leaks, zero "the integration broke when they changed their auth," zero secrets in the repo.

### no n8n / Apify / Make assets

no workflow JSON, no Apify actors, no Make scenarios, no DataForSEO query templates.

**why:** automation assets rot the week after they ship. selectors change, endpoints move, plans get deprecated. shipping them would mean maintaining them, and a stale actor that silently returns garbage is worse than no actor at all. more to the point, bundling them would hand over the exact collection machinery the kit keeps proprietary. you bring your own flow; the kit gives you the target schema and reads what it produces.

### no client corpus / no production data

no bundled customer data. the only data in the repo is the synthetic, clearly-labeled SaaS/DTC sample under `examples/`.

**why:** the proof in the newsletter ("100,000+ conversations") came from a real crawl over real client voice. that corpus is not yours to take, and shipping it would leak both client data and the machinery behind the number. the sample run is hand-authored on a synthetic market so anyone can inspect it without anyone's private voice riding along.

### no corpus-walk machinery

no ingestion pipeline, no warehouse connectors, no the-thing-that-produced-the-100k-number.

**why:** the newsletter sells the result of that crawl. it does not hand over the shovel. the differentiator was never "can you collect voice," it is "does your copy sound like the market or like every other AI." the kit ships the part that makes the difference and keeps the commodity part out.

---

## the one boundary the kit defends

everything above collapses to a single line.

> the kit does not collect voice. it ingests it.

scraping is a commodity. turning raw market language into source-backed briefs is the machine. bring your own market voice; the system turns it into briefs. that boundary is what keeps the support surface small, the moat intact, and the credibility honest.
