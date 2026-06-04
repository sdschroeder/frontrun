# how to get raw voice

the kit does not collect voice. it ingests it. bring your own market voice; the system turns it into briefs.

that one line is the whole boundary. Frontrun is not a scraper, not a social-listening dashboard, not a crawler. it is the machine that reads raw market language and turns it into source-backed briefs. collection is a commodity. you can do it by hand in 20 minutes or pipe it from a warehouse. the kit does not care where the voice comes from. it cares that every claim it makes traces back to a real sentence someone actually said.

so this doc is just an on-ramp. four tiers, easiest first. every tier hands off to the exact same CSV. pick the lowest tier that gets you 50 to 200 real verbatims and stop there. you do not need automation to get a great run.

---

## the only thing that matters: the CSV contract

every tier ends here. the kit reads one canonical CSV (or a folder of `.md`/`.txt` files, see Tier 3). one column is hard-required. everything else degrades gracefully: leave it blank and the kit fills a default and downgrades confidence where it has to.

| column | required? | what it is | example |
|---|---|---|---|
| `source_id` | auto | the normalizer assigns this. leave it blank. | `src_001` |
| `verbatim` | REQUIRED | the exact thing the person said. untouched. do not clean it up. | `i churned the day they removed CSV export` |
| `speaker_type` | recommended | who said it. captured now, never guessed later. | `customer` |
| `source_type` | recommended | what kind of source this is. captured now, never guessed later. | `g2_review` |
| `platform` | optional | where it lives. | `G2` |
| `source_url` | optional | link back to the original, if there is one. | `https://g2.com/...` |
| `date` | optional | when it was said. ISO format. | `2026-04-18` |
| `rating` | optional | star rating or score, if the source had one. | `2` |
| `speaker_label` | optional | a handle, first name, or anonymized tag. | `verified buyer` |
| `is_public` | optional | `public`, `private`, or `anonymized`. how you may use it. | `public` |
| `notes` | optional | anything you want the kit to know. | `left after 14 months` |

two columns earn their "recommended" tag for one hard reason: **`speaker_type` and `source_type` are captured at import time and never inferred later.** reconstructing who spoke and where they spoke is exactly the guessing the kit exists to kill. if you know a row came from a churned customer on G2, write it down once at import. the kit will never have to fake it downstream.

`is_public` is your governance column. `public` means it lives on the open internet and you can quote it. `private` means a support ticket or sales note you can mine but not publish verbatim. `anonymized` means you stripped the name. the kit respects this when it decides whether an angle can use exact words in live copy.

if all you have is a column of verbatims, that is a valid run. paste them, leave the rest blank, go.

---

## Tier 0: manual (the default, zero setup)

this is where most people should start. no exports, no tools, no API keys. you open the blank template, paste 50 to 200 real comments, and run the kit.

50 is the floor where clustering means anything. 200 is plenty for a sharp first run. you do not need 10,000. you need real ones.

### where to find 100 comments fast

you already have more market voice than you think. fastest sources, roughly in order of signal:

-> **app store / play store reviews.** filter to 1, 2, and 3 stars. that is where the specific, emotional, churn-adjacent language lives. 5-star reviews are mostly noise for mining.
-> **G2 / Capterra reviews.** read the "what do you dislike" field. that field is a gold mine of switch-trigger language. copy it straight in.
-> **reddit.** search your category, your product name, and your competitors' names. sort by top. the comments are blunter than any survey you could run.
-> **youtube comments.** under competitor demos, category explainers, and your own videos. people narrate their actual workflow and where it breaks.
-> **your sales-call notes.** the objection someone raised on the call. the exact phrase they used for the pain. mark these `private`.
-> **your support inbox.** the ticket that starts with "this is the third time." the workaround a customer invented because your product made them. mark these `private` or `anonymized`.

aim for spread. 100 reviews from one app store page is thinner than 60 reviews split across G2, reddit, and your own tickets. the kit scores diversity, and a one-source pool gets flagged `thin_pool` and capped. mix your sources.

### the move

1. open `examples/sanitized-input-sample.csv` to see a filled example, then start a blank copy with the same headers.
2. paste each comment into its own `verbatim` row. one quote per row.
3. fill `speaker_type` and `source_type` while you remember them. it takes seconds now and saves the kit from guessing later.
4. save the CSV. run `/frontrun` and point it at the file.

that is the entire Tier 0 path. nothing to break.

---

## Tier 1: no-code exports

you run a tool that already holds your market voice. G2, Zendesk, Gong, the App Store. most of these export a CSV in two clicks. you do not need to retype anything. you map their column headers to ours.

### where the exports live

-> **G2 / Capterra.** review export from the vendor dashboard, or copy-paste the review feed if you are not on a plan that exports. the "dislike" / "cons" field maps to `verbatim`.
-> **Zendesk / Intercom.** export tickets or conversations to CSV. the customer's message body maps to `verbatim`. tag these `private`.
-> **Gong / Fathom / Otter.** export call transcripts. pull the customer's lines (not your rep's). each charged phrase becomes a `verbatim` row. mark `private`.
-> **App Store Connect / Play Console.** reviews export to CSV directly. the review body maps to `verbatim`, the star value to `rating`.
-> **Reddit.** no clean export needed. copy-paste the comment text into `verbatim` rows. add the thread `source_url` if you want the receipt.

### column-mapping cheatsheet

export headers are never named the way ours are. here is how the common ones line up. the normalizer auto-detects most of these, but knowing the mapping lets you fix the stragglers by hand.

| their export header | maps to our column |
|---|---|
| `Review`, `Review Text`, `Body`, `Comment`, `Content`, `Message` | `verbatim` |
| `Cons`, `What do you dislike?`, `Dislikes` | `verbatim` (this is the high-signal one) |
| `Reviewer`, `Author`, `Name`, `User`, `Display Name` | `speaker_label` |
| `Star Rating`, `Rating`, `Score`, `Stars` | `rating` |
| `Date`, `Created At`, `Submitted`, `Review Date`, `Timestamp` | `date` |
| `URL`, `Permalink`, `Link`, `Review URL` | `source_url` |
| `Source`, `Channel`, `Platform` | `platform` |
| `Tags`, `Labels`, `Category` | `notes` |

what the kit does NOT ship at this tier: no connectors, no OAuth, no live API into Zendesk or Gong. you do the export with the tool you already pay for. the kit reads the file. that keeps the support surface tiny: the only thing that can break is "your columns don't match," and the normalizer catches that the moment you run it.

a few fields they will never give you: `source_type` and `speaker_type`. fill those yourself, in bulk, while you still know the export came from "zendesk tickets, all customers." one find-and-replace beats a downstream guess every time.

---

## Tier 2: no-code automation (optional)

you already run an automation tool. n8n, Apify, Make. you want it to dump fresh market voice to a CSV on a schedule so your weekly re-run has new input without manual copy-paste.

great. do that. the kit ships **pointers only** at this tier, on purpose.

-> point your n8n / Apify / Make flow at whatever source you already pull (reviews, subreddit, comment feeds).
-> have the final step write a CSV that matches the canonical contract above. that is the only requirement.
-> the one column that must land clean is `verbatim`. set `source_type` and `speaker_type` as constants in your flow so every row carries them.
-> drop the CSV where the kit can read it and re-run `/frontrun`.

what the kit does NOT ship at this tier: no workflow JSON, no Apify actors, no Make scenarios, no query templates. those rot the week after they ship (selectors change, endpoints move, auth rotates) and bundling them would hand over the exact collection machinery the kit deliberately keeps out. you bring the flow. the kit reads the CSV it produces. the target schema is the whole interface.

if you do not already have an automation tool, skip this tier. Tier 0 gets you a great run today with zero setup.

---

## Tier 3: advanced (bring your own pipeline)

you have a real data stack. a warehouse, ScrapeCreators or DataForSEO access, a corpus you built yourself. you do not need an on-ramp. you need the target shape, and then you are done.

-> **warehouse.** `SELECT ... INTO CSV` (or your engine's equivalent) with the customer text aliased to `verbatim` and your source dimensions aliased to `source_type` / `speaker_type`. one query, one file.
-> **ScrapeCreators / DataForSEO / your own crawler.** produce the CSV. the kit does the rest. it does not want your keys, your endpoints, or your crawl logic.
-> **a folder instead of a CSV.** the normalizer also accepts a directory of `.md` or `.txt` files. one file per source, or one file per quote. point the kit at the folder and it builds the source index for you. this is the fastest path if your voice already lives as exported transcripts or saved markdown.

what the kit does NOT ship at this tier: no API keys, no corpus-walk scripts, no warehouse connectors, no ingestion code. the boundary is firm. you produce the CSV (or the folder); the extraction, clustering, scoring, and brief machine is the kit.

> produce the CSV, the kit does the rest.

---

## every tier ends in the same place

```
Tier 0  manual paste        ─┐
Tier 1  no-code export       ├──>  canonical CSV  ──>  /frontrun  ──>  source-backed briefs
Tier 2  no-code automation   │       (or a folder of .md/.txt)
Tier 3  BYO pipeline        ─┘
```

scraping is a commodity. turning raw market language into source-backed briefs is the machine. bring the voice. the kit brings the rest.
