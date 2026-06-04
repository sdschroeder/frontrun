# Source Collector Contract (Frontrun v2, Stage 1)

Every collector module obeys this so the build can be parallelized without drift. Collectors do MECHANICAL capture only. They never judge, score, or write evidence cards. The existing `voice-extractor` (Stage 2) turns the collected pool into `02-evidence-cards.json`. Do not duplicate that here.

## Run directory

```
frontrun-runs/YYYY-MM-DD-<brand-slug>/
  raw/                      one file per source item (the unmodified API response)
  _collected/<name>.jsonl   normalized records this module produced (one JSON per line)
  01-source-index.md        written by collectors/build_index.py after all modules run
```

## Module interface

Each module is a standalone, stdlib-only Python script:

```
python3 collectors/<name>.py --query "<topic>" [--brand-url <url>] --out <run-dir> [--limit N]
```

It must:
1. **Discover its own credentials** (see Keys below). If a required key is missing or the API is unreachable, write nothing, print `SKIPPED: <one-line reason>`, and **exit 0**. A missing source must never fail the run. This is the graceful-degradation rule.
2. Hit its real API. Be frugal (these are credit/cost metered): default `--limit` small (e.g. 6 creators, 5 threads, 25 ads).
3. Write each raw API response to `<run-dir>/raw/<name>-NNN.json`.
4. Append one normalized record per source item to `<run-dir>/_collected/<name>.jsonl`:

```json
{
  "source_url": "https://...",
  "platform": "youtube|tiktok|reddit|trustpilot|g2|amazon|dataforseo|meta_ad_library",
  "source_type": "creator_video|creator_post|forum_thread|review|search_query|ad_creative",
  "voice_layer": "creator|user|search|ad",
  "speaker_type": "creator|customer|prospect|reviewer|competitor|unknown",
  "captured_at": "YYYY-MM-DD",
  "reliability": "high|medium|low",
  "is_public": "public|private|anonymized",
  "raw_path": "raw/<name>-001.json",
  "text": "the cleaned verbatim blob: transcript text / thread+comments / review body / ad primary text / query + its metrics"
}
```

`text` is the only field the extractor needs; keep it real and unedited (strip boilerplate/markup, do not paraphrase). One source item = one record (a whole transcript is one record; a whole reddit thread+comments is one record; one ad is one record; one rising query is one record).

5. Print a one-line summary: `<name>: collected N items, skipped K (reason)`.

## voice_layer assignment (fixed per module)

| Module | voice_layer | source_type |
|---|---|---|
| creators.py | creator | creator_video / creator_post |
| user_voice.py | user | forum_thread |
| reviews.py | user | review |
| ad_library.py | ad | ad_creative |
| search_velocity.py | search | search_query |

## Keys (discover, do not hardcode)

All keys are discovered through `frontrun_core.keys`: the real environment first, then the repo-local `.env` (`cp .env.example .env` and paste your keys there). Never hardcode keys.

- **ScrapeCreators** (creators, user_voice, ad_library): `$SCRAPECREATORS_API_KEY`, header `x-api-key`. Base `https://api.scrapecreators.com`. Endpoints OpenAPI: `https://docs.scrapecreators.com/openapi.json`. Proven-working response shapes are in `prototypes/real-noise-test/raw/` (yt-*.json, reddit-*.json, fb-ads-*.json) - study them.
- **DataForSEO** (search_velocity): `DATAFORSEO_LOGIN` / `DATAFORSEO_PASSWORD` (or `DFS_*` aliases). If absent, SKIP with a clear reason.
- **Firecrawl** (target_resolver, reviews): `FIRECRAWL_API_KEY`. If absent, SKIP with a clear reason.

## Orchestration (built separately)

`collectors/collect.py` runs the modules for a query/url, then `collectors/build_index.py` reads every `_collected/*.jsonl`, assigns global `src_###` ids, and writes `01-source-index.md`. Then Stage 2 (`voice-extractor`) consumes the pool. Collectors never assign `src_`/`ev_` ids themselves.

## Definition of done (per module)

- Runs on a real query, writes real raw + records, prints the summary.
- Degrades to `SKIPPED` cleanly when its key is missing (test this path too).
- Zero deps beyond stdlib. No paraphrasing. No card fields.
