# Frontrun

<p>
  <img src="https://img.shields.io/badge/License-MIT-yellow?style=for-the-badge" alt="MIT License" />
  <img src="https://img.shields.io/badge/Claude%20Code-plugin-6D28D9?style=for-the-badge" alt="Claude Code Plugin" />
  <img src="https://img.shields.io/badge/Codex-plugin-0F766E?style=for-the-badge" alt="Codex Plugin" />
  <img src="https://img.shields.io/badge/Agent-ready-F43F5E?style=for-the-badge" alt="Agent Ready" />
</p>

**Paste a URL. Get to the angle before your competitors do.**

Your AI writes from the average of the entire internet. It has never heard your market. Frontrun makes it listen first, then hands you a source-backed brief: where your category is moving, where your competitor is exposed, and the ad angle to run next. Every claim is backed by a real quote you can trace to its source.

Built for Claude Code, Codex, OpenClaw, and any agent that can read skills. Also runs as one plain command with no agent at all.

**Built by Matthew Berman.**

> **See the output first:** open [`examples/run-preview.html`](examples/run-preview.html) in a browser, or skim [`examples/sample-run-saas/`](examples/sample-run-saas/) (B2B SaaS) and [`examples/sample-run-dtc/`](examples/sample-run-dtc/) (DTC) for complete golden runs.

---

**URL in -> live market voice -> evidence cards -> diffusion gap -> executive brief out.**

One command, about 5 minutes:

```bash
python3 run.py --url https://yourbrand.com --out runs/yourbrand
```

From that URL, Frontrun:

- **Resolves your target** - brand, category, and a ranked competitor set (Brave)
- **Collects 5 live layers of market voice** - creators on YouTube and TikTok, user voice on Reddit and reviews, ads from the Meta Ad Library, search velocity from DataForSEO
- **Extracts evidence cards** - the atomic unit, verbatim kept separate from interpretation (gpt-4o)
- **Runs the diffusion-gap engine** - embeddings recall-net, polarity guard, and a deterministic gate
- **Writes the brief** - where the category is MOVING, where the competitor is EXPOSED, and the ad ANGLE to run, each with receipts

It reads dozens to low-hundreds of real sources per brand, not a hundred-thousand-row scrape. The point is signal you can trace, not volume you can't.

---

## the core idea: the diffusion gap

The language that wins a category shows up in customer voice before it shows up in the ads.

Creators mint a phrase. Some of it diffuses into reviews and search. Most of it has not yet. **That not-yet-diffused language is the leading edge of the category.** Trade on it before the market prices it in and you are frontrunning. Wait until it is in everyone's ad copy and you are late.

That is the whole framework, and it is the part worth stealing even if you never run the kit:

```
creators mint language  ->  diffuses to reviews + search  ->  shows up in ads (late)
                       ^
              the gap is the edge
```

Frontrun's engine exists to catch that gap on purpose. The polarity guard makes sure a creator's "X fixes it" and a user's "X causes it" never get merged into a fake diffusion signal. The deterministic gate decides what is real enough to act on. What survives becomes the brief.

---

## what it is

A downloadable kit with two front doors onto the same engine.

**The fast path** is one command. `run.py` takes a URL (or a raw category query), collects live market voice, extracts evidence, runs the diffusion-gap engine, and writes an executive brief plus a full run packet. No agent required.

**The agent-native path** is six skills. One orchestrator (`/frontrun`) sequences five specialists, for when you want to drive it from inside an agent and bring your own corpus:

```
source-intake -> voice-extractor -> objection-mapper -> angle-synthesizer -> brief-forge
```

Either way you get a numbered run packet that reads top to bottom as a pipeline. The contract: an artifact is decision-ready only if a competent operator can execute from it without re-opening the source corpus. Receipts are inline.

## what it is NOT

This is not another voice-of-customer summarizer.

VOC tools mention "pricing" 47 times and call it insight. They take ugly, specific, emotional market language and flatten it into "pricing concerns," "ease-of-use matters," "customers want efficiency," and output polished mush. That is the Sentiment Summary Trap, and it is the thing this kit exists to beat.

- **Not social listening.** Social listening gives you dashboards. This gives you briefs.
- **Not a summarizer.** It refuses to flatten "double-books room 3" into "scheduling concerns."
- **Not a 100k scrape.** It reads dozens to low-hundreds of sources per brand and keeps every one traceable.
- **Not the decision-maker.** You stay the editor. The kit mines and surfaces. You pick what's real and on-brand.

The named villain: AI writing from the training-data average instead of from what your market is saying right now. Medium is the enemy of good. The kit's job is to stop your AI from guessing and make it listen first.

---

## the pipeline

`run.py` chains seven stages into one command. Each stage degrades on its own. A failed or key-less stage is noted and the run continues on whatever survived. A `run-manifest.json` records every stage.

```text
[1 COLLECT] -> [2 EXTRACT] -> [3 RECALL] -> [4 GUARD] -> [5 GATE] -> [6 GAP] -> [7 BRIEF]
 live voice    evidence       recall-net    polarity     keep what   movement   executive
 5 layers      cards          embeddings    guard        is real     signals    brief
```

| # | Stage | What it does |
|---|---|---|
| 1 | **COLLECT** | Resolves target via Brave, pulls 5 live voice layers into a raw pool and source index |
| 2 | **EXTRACT** | gpt-4o turns raw voice into evidence cards, verbatim kept separate from interpretation |
| 3 | **RECALL** | Embeddings recall-net finds cross-layer echoes of the same claim |
| 4 | **GUARD** | Polarity guard rejects opposite-polarity matches so no fake diffusion gets through |
| 5 | **GATE** | Deterministic gate keeps only what is real enough to act on |
| 6 | **GAP** | Diffusion-gap engine surfaces where the category is moving |
| 7 | **BRIEF** | gpt-4o writes the executive brief: movement, exposure, angle, with receipts |

---

## prerequisites

You bring your own API keys. Four of them, all on free or pay-as-you-go tiers:

| Key | Where to get it | What it powers |
|---|---|---|
| `SCRAPECREATORS_API_KEY` | scrapecreators.com | creator, social, and ad-library voice |
| `DATAFORSEO_LOGIN` + `DATAFORSEO_PASSWORD` | dataforseo.com | search velocity and category demand |
| `BRAVE_API_KEY` | brave.com/search/api | target resolution and web/review discovery |
| `OPENAI_API_KEY` | platform.openai.com | extraction, embeddings, the brief |

A run takes about 5 minutes and costs a few cents in API spend. Every collector degrades on its own: a missing key just skips that source and the run completes on whatever came back. You need `OPENAI_API_KEY` plus at least one collector source key (ScrapeCreators, DataForSEO, or Brave): a run that collects zero sources stops with an error, so the brief always rests on real market language.

## quickstart

```bash
# 1. clone
git clone https://github.com/TheMattBerman/frontrun.git
cd frontrun

# 2. add your keys
cp .env.example .env
# open .env and paste your keys

# 3. run it
python3 run.py --url https://yourbrand.com --out runs/yourbrand
```

No URL? Point it at a raw category query instead:

```bash
python3 run.py --query "magnesium glycinate sleep" --out runs/mag
```

`.env` is gitignored, so your keys never get committed. Frontrun looks for keys in your real environment first, then your repo-local `.env`, so either works. To keep keys in a shared file outside the repo, point `$FRONTRUN_SECRETS` at it (`export FRONTRUN_SECRETS=/path/to/secrets.env`) and Frontrun loads that too.

## what you get

The headline is **`executive-brief.md`**: where the category is moving, where competitors are exposed, and the angle to run. It's the thing you skim first.

It opens with a **category stage map**: every angle tagged with its search-demand stage (pre-wave / rising / mature / declining / unverified) and the move that implies, so a mature brand gets a full read instead of an empty "no frontrun found." The stage-appropriate sections that follow:

- **ride now** (rising demand: get in before it saturates),
- **the battleground** (mature demand: where the buyers already are, win on language),
- **fading** (declining demand: cut spend),
- **where you're exposed** (competitor weakness + live objections, freshest wedge first by mention velocity),
- **saturated angles to avoid** (angles already run by multiple distinct advertisers in the ad library),
- **frontrun** (the rare pre-wave call, only when a term truly clears the gate).

Every figure in those sections is computed in code from real evidence (a distinct-advertiser ad count, a `captured_at` timestamp bin, or a DataForSEO search stage). Where a signal can't be computed (thin ad pool, missing timestamps, no DataForSEO key) the section says so explicitly. There are no fabricated velocity, saturation, or lead-time numbers.

Behind it, the fast path (`run.py`) writes the full evidence trail:

```text
00-target.md            who you are + the ranked competitor set + the category (Brave)
01-source-index.md      every source pulled, layer-tagged, traced to a file in raw/
raw/ + raw-pool.jsonl   the unpolished collected voice. raw market language stays visible.
02-evidence-cards.json  the atomic unit. verbatim kept separate from interpretation. everything traces here.
extracted-frames.json   the conceptual frames per layer (plus .gated.json after the gate)
recall-report.md        cross-layer echoes the embeddings recall-net found
guard-report.md         polarity splits and layer leaks the guard caught
movement-signals.md     the diffusion-gap output: where the category is moving
search-receipts.json    the raw per-term search-trajectory anchor (the gate's receipt; validation re-derives every early/frontrun call from it)
executive-brief.md      the top-line read: moving / exposed / the angle, with receipts
brief-model.json        the structured brief model the markdown AND the designed HTML/visuals both consume (one source, no drift)
executive-brief.html    the designed, data-driven document (dark default + light/print theme), with the visuals embedded
social/                 standalone, share-ready PNGs (see below)
brief-integrity.json    proof the brief is non-contradicting (the disjointness enforcer)
run-manifest.json       sources, counts, confidence distribution, validation status
```

Every angle ships with the generic version it beats, the mined version, the enemy belief, and at least one source receipt. You see the mush it's beating, every time.

### the designed report + share-ready visuals

Every run also emits a **designed `executive-brief.html`** (the war-room aesthetic: Inter + JetBrains Mono, emerald accents, grid background, dark default with a built-in light/print theme toggle) plus a `social/` folder of standalone, share-ready PNGs, all rendered with no browser:

```text
social/stage-map.png      the signature scatter: every angle by demand lane x search index, colored by move
social/demand-bars.png    ranked bars of the most-capturable demand by index
social/pull-quote.png     the single strongest mined verbatim as a branded card
social/angle-tile-1x1.png the run-this-week angle as a square social card (1080x1080)
social/angle-tile-4x5.png the same angle, portrait (1080x1350)
social/diffusion-gap.png  the pre-wave timeline -- ONLY when a frontrun term clears the gate
```

The HTML and every visual are built from the **same gated `brief-model.json`** the markdown uses, so they can never show a number or quote the markdown doesn't have. `scripts/validate_run.py` holds the HTML to the same fail-closed standard as the markdown: every demand index, rise ratio, stage, move, and at-a-glance count it renders must match `movement-signals.json`, and any quote it shows must be a real cited verbatim.

**Zero-dep baseline:** the HTML document and all the PNGs need only `matplotlib` + `Pillow` (no browser). **Optional:** if `playwright` is importable (`pip install playwright && playwright install chromium`), the run ALSO emits a single-page `executive-brief.pdf` + a full-page `.png` of the whole document; when playwright is absent the run logs one note and skips them, never failing.

**Branding + CTA:** the free version is Big Players branded (fixed), with a publisher brand strip up top and a "have us run it" call-to-action at the bottom; there is no public way to change it.

The agent-native path writes a fuller numbered packet instead (`00-intake` through `08-watchlist`, including the ranked `06-angle-slate.md` and the six-brief `07-brief-pack.md`); see [`examples/sample-run-saas/`](examples/sample-run-saas/) for the complete shape. From the angle slate you pick this week's paid tests. From the brief pack you get the landing-page sections, the SEO briefs to assign, where to attack the incumbent, which creators to email, and the positioning lock. From the watchlist, the rising language to pre-empt and a reason to re-run.

## skills

The agent-native path ships as a Claude Code and Codex plugin. Each skill is a plain markdown file, independently invocable, so any agent that reads skills can run the whole kit or any single stage.

| Skill | What it does |
|---|---|
| `frontrun` | Orchestrator. Sequences the five specialists, holds the gates, degrades gracefully |
| `source-intake` | Confirms scope, normalizes raw voice into an indexed corpus |
| `voice-extractor` | Turns the corpus into evidence cards plus the voice map (what to say) |
| `objection-mapper` | Maps objections, anxieties, and trust gaps (what to answer) |
| `angle-synthesizer` | Builds the ranked, scored angle slate from the card set |
| `brief-forge` | Forges six one-shot action briefs, each ending in an operator action |

## the 6-dimension scorecard

Volume is a liar. "Pricing" mentioned 47 times is loud and useless. "I churned the day they removed CSV export" mentioned 3 times is gold. The scorecard ranks the second above the first, by math, every time.

Every opportunity is scored 1 to 5 on six dimensions:

| Dimension | 1 | 5 |
|---|---|---|
| Specificity | abstract ("pricing") | exact object/moment/number ("removed CSV export") |
| Recurrence | once | recurs across independent sources |
| Emotional charge | flat | visceral, sharp, un-inventable |
| Commercial intent | idle chatter | tied to switch/buy/churn/renew |
| Proof strength | pure assertion | a receipt exists or is trivially capturable |
| Differentiation | true of every competitor | reveals a wedge a competitor can't claim |

```text
opportunity_score     = sum of all six                                            # 6 to 30
usefulness_multiplier = (specificity + commercial_intent + differentiation) / 15  # 0.4 to 1.0
ranked_score          = opportunity_score * usefulness_multiplier                 # 0 to 30
```

Recurrence is one-sixth of the raw score and never sufficient on its own. The multiplier is the lever that kills sentiment mush.

**Worked example.** Watch the 3-mention phrase beat the 47-mention phrase:

| Phrase | Mentions | S | R | E | C | P | D | raw | x mult | ranked |
|---|---|---|---|---|---|---|---|---|---|---|
| "pricing" cluster | 47 | 1 | 5 | 2 | 2 | 1 | 1 | 12 | 0.27 | **3.2** |
| "i churned the day they removed CSV export" | 3 | 5 | 3 | 4 | 5 | 4 | 5 | 26 | 1.0 | **26.0** |

The 3-mention item outranks the 47-mention item 26.0 to 3.2. That single behavior is the entire product thesis, made numeric.

There's a hard promotion gate on top of the math: an item may not reach the angle slate on recurrence alone. It needs **Specificity >= 4 AND (Commercial intent >= 4 OR Differentiation >= 4).**

## defensible by design

The kit refuses to fake certainty. That refusal is the credibility engine.

- **Every claim traces to a real verbatim.** The chain is claim -> `evidence_id` -> card -> `source_id` -> row in the source index -> file in `raw/`. A broken link fails the run.
- **`verbatim` and `interpretation` are separate fields.** The market's words never get smoothed into yours. If you can't quote it, it's not an evidence card.
- **The brief is structurally non-contradicting.** A deterministic gate, backed by the polarity guard, blocks opposite-polarity claims from being merged into a fake signal.
- **The scorecard ranks by usefulness, not volume.** A 3-mention specific churn moment outranks a 47-mention "pricing" cluster, 26.0 to 3.2, by math.
- **Honest limits.** Only `direct_quote` and `strong_inference` items reach the angle slate. Weaker signal lives in the watchlist, labeled. Every run ends with what it could not establish.

## the agent-native path (bring your own corpus)

Prefer to drive it from inside an agent and bring your own CSV? Install the skills:

```bash
./install.sh claude        # or: ./install.sh codex
                           # or: ./install.sh --dir <path-to-skills>
```

Restart your agent, then run `/frontrun`. Bring a CSV. The one hard-required column is `verbatim`. Minimum viable input is 50 to 200 pasted comments or reviews. Everything else degrades gracefully. See `examples/sanitized-input-sample.csv` for the shape, `docs/how-to-get-raw-voice.md` for four ways to get a corpus, and `examples/sample-run-saas/` (B2B SaaS) or `examples/sample-run-dtc/` (DTC) for complete golden runs.

The kit is plain skills and JSON schemas, so it runs on Claude Code, Codex, or any agent that reads skills and can write files. The run contract, the schemas, and the anti-generic rules travel with the kit. The agent changes. The receipts don't.

## verify your install

```bash
bash doctor.sh                                            # structure health-check, no API spend
python3 scripts/validate_run.py examples/sample-run-saas  # golden run validates
```

## honest limits

- It reads dozens to low-hundreds of sources per brand, not a hundred-thousand-row scrape. Depth of signal over volume.
- A full URL-in run needs four API keys and about 5 minutes. Missing keys skip sources rather than fake them.
- Live voice quality depends on what the source APIs return for a given category. Thin pools produce fewer angles, and the run says so.
- It mines and surfaces. The operator still decides what is real, on-brand, and worth shipping.
- It produces decision-ready briefs, not published copy.

---

## more operator kits

Frontrun sits in the same family as the rest of the agent kit stack:

- [Short-Form Idea Engine](https://github.com/TheMattBerman/shortform-idea-engine) - competitor videos to ranked, brand-fit scripts
- [Creator Breakout Kit](https://github.com/TheMattBerman/creator-breakout-kit) - creator angles and concepts before you pay to produce
- [Offload Kit](https://github.com/TheMattBerman/offload-kit) - the shared filesystem contract for multi-agent work
- [Slideshow Kit](https://github.com/TheMattBerman/slideshow-kit) - daily brand-DNA carousel engine
- [Landing Page Factory](https://github.com/TheMattBerman/landing-page-factory) - URL to deployable landing page

Frontrun owns the positioning lane: the layer that decides what to say before any of the others decide how to say it.

---

## license

MIT. Fork it. No upsell, no catch.

---

Built by [Matt Berman](https://twitter.com/themattberman).

- Twitter/X: [@themattberman](https://twitter.com/themattberman)
- Newsletter: [Big Players](https://bigplayers.co)
- Agency: [Emerald Digital](https://emerald.digital)

---

Stop letting your AI guess. Start letting it listen.
