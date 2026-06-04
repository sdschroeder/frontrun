#!/usr/bin/env python3
"""ad_library.py - Frontrun Stage 1 source-collector for the AD voice layer.

Pulls category ad creatives from the Facebook Ad Library via ScrapeCreators.
This is the category-positioning radar: which advertisers run which frames.
Downstream (voice-extractor, Stage 2) uses advertiser name + ad copy + first-seen
date to detect cross-advertiser convergence on a frame.

Obeys collectors/CONTRACT.md exactly:
  - standalone, stdlib-only
  - discovers its own credentials; SKIPPED + exit 0 if key missing / API unreachable
  - writes one raw file per ad to raw/ad_library-NNN.json
  - appends one normalized record per ad to _collected/ad_library.jsonl
  - voice_layer=ad, platform=meta_ad_library, source_type=ad_creative,
    speaker_type=competitor, reliability=medium
  - mechanical capture only; no judging/scoring/dedupe

CLI:
  python3 collectors/ad_library.py --query "magnesium sleep" --out <run-dir> [--limit 25]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

# frontrun_core lives at the repo root (parent of collectors/). Make it
# importable when this collector is invoked as a standalone subprocess.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from frontrun_core import keys

BASE = "https://api.scrapecreators.com"
ENDPOINT = "/v1/facebook/adLibrary/search/ads"
PAGE_SIZE_HINT = 30  # observed ads per page from the real-noise test
TIMEOUT = 45


def discover_key() -> str | None:
    """ScrapeCreators key: live env var first, then the repo-local .env
    (via frontrun_core.keys). None if absent."""
    return keys.get_key("SCRAPECREATORS_API_KEY")


def fetch_page(key: str, query: str, cursor: str | None) -> dict:
    params = {"query": query, "country": "US"}
    if cursor:
        params["cursor"] = cursor
    url = f"{BASE}{ENDPOINT}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"x-api-key": key, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return json.loads(resp.read().decode("utf-8"))


def epoch_to_date(value) -> str | None:
    """start_date is a unix epoch (seconds). Return YYYY-MM-DD (UTC)."""
    if not isinstance(value, (int, float)):
        return None
    try:
        import datetime
        return datetime.datetime.fromtimestamp(int(value), datetime.timezone.utc).strftime("%Y-%m-%d")
    except Exception:
        return None


def first_seen(ad: dict) -> str | None:
    """First-seen / start date. Prefer the ISO string, fall back to epoch."""
    s = ad.get("start_date_string")
    if isinstance(s, str) and len(s) >= 10:
        return s[:10]
    return epoch_to_date(ad.get("start_date"))


def advertiser_name(ad: dict) -> str:
    sn = ad.get("snapshot") or {}
    return (sn.get("page_name") or ad.get("page_name") or "Unknown advertiser").strip()


def build_text(ad: dict) -> str:
    """advertiser name + the ad's primary/headline copy.

    Captures everything a frame-convergence detector needs: who ran it, the
    headline (title), the primary body text, the CTA, and the landing caption.
    Verbatim, no paraphrasing.
    """
    sn = ad.get("snapshot") or {}
    advertiser = advertiser_name(ad)

    title = (sn.get("title") or "").strip()
    body = sn.get("body") or {}
    body_text = (body.get("text") if isinstance(body, dict) else "") or ""
    body_text = body_text.strip()
    caption = (sn.get("caption") or "").strip()
    cta = (sn.get("cta_text") or "").strip()

    lines = [f"Advertiser: {advertiser}"]
    if title:
        lines.append(f"Headline: {title}")
    if body_text:
        lines.append(f"Primary text: {body_text}")
    if cta:
        lines.append(f"CTA: {cta}")
    if caption:
        lines.append(f"Link: {caption}")
    return "\n".join(lines)


def main(argv=None) -> int:
    argv = argv or sys.argv[1:]
    ap = argparse.ArgumentParser(description="Frontrun ad_library collector (Meta Ad Library via ScrapeCreators)")
    ap.add_argument("--query", required=True, help="category keyword to search")
    ap.add_argument("--out", required=True, help="run directory")
    ap.add_argument("--limit", type=int, default=25, help="max ads to collect (default 25)")
    ap.add_argument("--brand-url", default=None, help="(accepted for interface parity; unused)")
    args = ap.parse_args(argv)

    key = discover_key()
    if not key:
        print("SKIPPED: SCRAPECREATORS_API_KEY not found in env or repo-local .env")
        return 0

    run_dir = args.out
    raw_dir = os.path.join(run_dir, "raw")
    collected_dir = os.path.join(run_dir, "_collected")

    # Fetch pages until we have --limit ads (frugal: stop as soon as we hit it).
    ads: list[dict] = []
    cursor = None
    try:
        while len(ads) < args.limit:
            page = fetch_page(key, args.query, cursor)
            if not isinstance(page, dict) or not page.get("success", True):
                # API reachable but signalled failure: degrade gracefully.
                if not ads:
                    print(f"SKIPPED: API returned no success for query={args.query!r}")
                    return 0
                break
            results = page.get("searchResults") or []
            if not results:
                break
            ads.extend(results)
            cursor = page.get("cursor")
            if not cursor:
                break
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError) as exc:
        if not ads:
            print(f"SKIPPED: Ad Library unreachable ({exc})")
            return 0
        # Partial data already gathered: keep what we have, note the cut-off.
        print(f"ad_library: warning, fetch interrupted after {len(ads)} ads ({exc})", file=sys.stderr)
    except Exception as exc:
        if not ads:
            print(f"SKIPPED: Ad Library fetch failed ({exc})")
            return 0
        print(f"ad_library: warning, {exc}", file=sys.stderr)

    ads = ads[: args.limit]
    if not ads:
        print("ad_library: collected 0 items, skipped 0 (no ads returned)")
        return 0

    os.makedirs(raw_dir, exist_ok=True)
    os.makedirs(collected_dir, exist_ok=True)

    collected = 0
    skipped = 0
    jsonl_path = os.path.join(collected_dir, "ad_library.jsonl")
    with open(jsonl_path, "a", encoding="utf-8") as out_fh:
        for i, ad in enumerate(ads, start=1):
            text = build_text(ad)
            # An ad with no copy at all is useless for frame detection; skip it.
            sn = ad.get("snapshot") or {}
            has_copy = any([
                (sn.get("title") or "").strip(),
                ((sn.get("body") or {}).get("text") if isinstance(sn.get("body"), dict) else "") or "",
                (sn.get("caption") or "").strip(),
            ])
            if not has_copy:
                skipped += 1
                continue

            raw_name = f"ad_library-{i:03d}.json"
            raw_path_abs = os.path.join(raw_dir, raw_name)
            with open(raw_path_abs, "w", encoding="utf-8") as rf:
                json.dump(ad, rf, ensure_ascii=False, indent=2)

            archive_id = ad.get("ad_archive_id")
            source_url = ad.get("url") or (
                f"https://www.facebook.com/ads/library?id={archive_id}" if archive_id else BASE + ENDPOINT
            )

            record = {
                "source_url": source_url,
                "platform": "meta_ad_library",
                "source_type": "ad_creative",
                "voice_layer": "ad",
                "speaker_type": "competitor",
                "captured_at": first_seen(ad),
                "reliability": "medium",
                "is_public": "public",
                "raw_path": os.path.join("raw", raw_name),
                "text": text,
            }
            out_fh.write(json.dumps(record, ensure_ascii=False) + "\n")
            collected += 1

    print(f"ad_library: collected {collected} items, skipped {skipped} (no ad copy)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
