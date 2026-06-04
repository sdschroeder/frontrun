#!/usr/bin/env python3
"""CREATORS source-collector for the Frontrun pipeline (Stage 1).

Pulls creator voice via the ScrapeCreators API:
  - YouTube: search the topic, take top creators, pull each video's transcript.
  - TikTok:  keyword-search the topic, take top creators, pull caption + post text.

Mechanical capture only. No judging, scoring, or evidence cards.
Obeys collectors/CONTRACT.md: normalized record schema, graceful degradation,
voice_layer=creator, stdlib-only.

Recency: prefer fresh uploads. YouTube search is asked with an uploadDate
window and TikTok with a date_posted window, both derived from --max-age-months.
After fetching, items older than --max-age-months (computed against --now) are
hard-filtered out. If recency leaves too few items, we WIDEN the search
(escalate the API window, paginate TikTok) rather than fall back to stale.

Breadth: at most ONE item per channel/author so a single creator cannot
dominate the layer (this is what tanked the prior run: a wall of one doctor's
2023/2024 videos).

Usage:
    python3 collectors/creators.py --query "magnesium sleep" --out <run-dir> \
        [--limit 6] [--max-age-months 18] [--now 2026-06-01]

Credentials: SCRAPECREATORS_API_KEY (env or repo-local .env), header x-api-key.
If the key is missing or the API is unreachable, prints `SKIPPED: <reason>` and exits 0.
"""

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

# frontrun_core lives at the repo root (parent of collectors/). Make it
# importable when this collector is invoked as a standalone subprocess.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from frontrun_core import keys

BASE = "https://api.scrapecreators.com"
YT_SEARCH = "/v1/youtube/search"
YT_TRANSCRIPT = "/v1/youtube/video/transcript"
TT_SEARCH = "/v1/tiktok/search/keyword"

NAME = "creators"
USER_AGENT = "frontrun-collector/1.0"
REQUEST_TIMEOUT = 60


# ----------------------------------------------------------------------------
# Credential discovery (do not hardcode). Delegated to frontrun_core.keys: real
# env first, then the repo-local .env (public bring-your-own-keys path).
# ----------------------------------------------------------------------------

def discover_api_key():
    return keys.get_key("SCRAPECREATORS_API_KEY")


# ----------------------------------------------------------------------------
# HTTP
# ----------------------------------------------------------------------------

class ApiError(Exception):
    pass


def http_get(path, params, api_key):
    url = BASE + path + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(
        url,
        headers={"x-api-key": api_key, "User-Agent": USER_AGENT, "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT) as resp:
            body = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = e.read().decode("utf-8", errors="replace")[:200]
        except Exception:
            pass
        raise ApiError("HTTP %s on %s %s" % (e.code, path, detail))
    except urllib.error.URLError as e:
        raise ApiError("network error on %s: %s" % (path, e.reason))
    except Exception as e:  # pragma: no cover - defensive
        raise ApiError("request failed on %s: %s" % (path, e))
    try:
        return json.loads(body)
    except json.JSONDecodeError:
        raise ApiError("non-JSON response on %s" % path)


# ----------------------------------------------------------------------------
# Text cleaning (strip markup/boilerplate, do NOT paraphrase)
# ----------------------------------------------------------------------------

def clean_text(raw):
    if not raw:
        return ""
    text = str(raw)
    # Collapse runs of whitespace (YouTube transcript_only_text is heavily spaced).
    text = re.sub(r"[ \t ]+", " ", text)
    text = re.sub(r"\s*\n\s*", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def vtt_to_text(vtt):
    """Convert WEBVTT transcript to plain text (TikTok transcript fallback)."""
    if not vtt:
        return ""
    lines = []
    for line in str(vtt).splitlines():
        s = line.strip()
        if not s or s == "WEBVTT":
            continue
        if "-->" in s:  # timestamp cue
            continue
        if re.fullmatch(r"\d+", s):  # cue number
            continue
        lines.append(s)
    return clean_text("\n".join(lines))


# ----------------------------------------------------------------------------
# Date helpers
# ----------------------------------------------------------------------------

def iso_date_from_yt(item):
    """YouTube search items carry an ISO publishedTime; fall back to relative text."""
    pt = item.get("publishedTime")
    if isinstance(pt, str) and len(pt) >= 10 and pt[4] == "-":
        return pt[:10]
    return None


def iso_date_from_unix(ts):
    try:
        return time.strftime("%Y-%m-%d", time.gmtime(int(ts)))
    except (ValueError, TypeError, OverflowError):
        return None


def today():
    return time.strftime("%Y-%m-%d", time.gmtime())


# ----------------------------------------------------------------------------
# Recency math (stdlib-only, no datetime arithmetic surprises). Dates are plain
# YYYY-MM-DD strings. We compare by (year*12 + month) plus a day tiebreaker so a
# value like "max_age_months=18" means "within the last 18 months from --now".
# ----------------------------------------------------------------------------

def parse_iso_day(s):
    """Parse a YYYY-MM-DD prefix into (year, month, day) ints, or None."""
    if not isinstance(s, str) or len(s) < 10:
        return None
    if s[4] != "-" or s[7] != "-":
        return None
    try:
        return (int(s[0:4]), int(s[5:7]), int(s[8:10]))
    except ValueError:
        return None


def months_between(now_ymd, item_ymd):
    """Whole-ish months from item_ymd up to now_ymd (positive if item is older).

    Returns a float so day-of-month nudges the boundary slightly; None if either
    date is unparseable. Future-dated items return a negative value (kept).
    """
    if not now_ymd or not item_ymd:
        return None
    ny, nm, nd = now_ymd
    iy, im, idd = item_ymd
    months = (ny - iy) * 12 + (nm - im)
    # Day fraction: if the item's day-of-month is later than now's, it has not
    # yet "completed" the current month, so add a partial month.
    months += (nd - idd) / 31.0
    return months


def within_age(captured_at, now_ymd, max_age_months):
    """True if captured_at is no older than max_age_months relative to now_ymd.

    If now is not provided (now_ymd is None) the age gate is skipped (True).
    Items with an unparseable date are treated as STALE (False) when a now is
    given, so undated junk never sneaks past the recency gate.
    """
    if now_ymd is None:
        return True
    item_ymd = parse_iso_day(captured_at)
    if item_ymd is None:
        return False
    age = months_between(now_ymd, item_ymd)
    if age is None:
        return False
    return age <= max_age_months


def yt_upload_window(max_age_months):
    """Map a max-age window onto the ScrapeCreators YouTube `uploadDate` enum.

    Valid values: today | this_week | this_month | this_year. We pick the
    tightest enum that still covers the requested window; for windows wider than
    a year there is no enum, so return this_year (then the client age gate does
    the rest).
    """
    if max_age_months is None:
        return None
    if max_age_months <= 0:
        return "today"
    if max_age_months <= 1:
        return "this_month"
    # this_year is the widest the API offers; for >12mo windows we still ask
    # this_year first and widen by dropping the param if we come up short.
    return "this_year"


def tt_date_window(max_age_months):
    """Map a max-age window onto the TikTok `date_posted` enum.

    Valid: yesterday | this-week | this-month | last-3-months | last-6-months |
    all-time. Pick the tightest enum that covers the window.
    """
    if max_age_months is None:
        return None
    if max_age_months <= 1:
        return "this-month"
    if max_age_months <= 3:
        return "last-3-months"
    if max_age_months <= 6:
        return "last-6-months"
    return "all-time"


# ----------------------------------------------------------------------------
# Run-dir IO
# ----------------------------------------------------------------------------

def ensure_dirs(out_dir):
    raw_dir = os.path.join(out_dir, "raw")
    coll_dir = os.path.join(out_dir, "_collected")
    os.makedirs(raw_dir, exist_ok=True)
    os.makedirs(coll_dir, exist_ok=True)
    return raw_dir, coll_dir


def next_raw_index(raw_dir):
    """Continue numbering if raw/creators-NNN.json already exist."""
    n = 0
    for fn in os.listdir(raw_dir):
        m = re.match(r"^creators-(\d+)\.json$", fn)
        if m:
            n = max(n, int(m.group(1)))
    return n + 1


def write_raw(raw_dir, idx, payload):
    fn = "creators-%03d.json" % idx
    with open(os.path.join(raw_dir, fn), "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
    return "raw/" + fn


def make_record(source_url, platform, source_type, captured_at, reliability, raw_path, text):
    return {
        "source_url": source_url,
        "platform": platform,
        "source_type": source_type,
        "voice_layer": "creator",
        "speaker_type": "creator",
        "captured_at": captured_at or today(),
        "reliability": reliability,
        "is_public": "public",
        "raw_path": raw_path,
        "text": text,
    }


# ----------------------------------------------------------------------------
# YouTube collection
# ----------------------------------------------------------------------------

def _yt_search_pass(query, api_key, upload_date, errors):
    """One YouTube search pass. Returns the videos+shorts list (recency-sorted)."""
    params = {"query": query, "sortBy": "relevance"}
    if upload_date:
        params["uploadDate"] = upload_date
    try:
        search = http_get(YT_SEARCH, params, api_key)
    except ApiError as e:
        errors.append("youtube search failed (uploadDate=%s): %s" % (upload_date, e))
        return []
    videos = []
    if isinstance(search, dict):
        videos = list(search.get("videos") or [])
        # Top up with shorts if not enough long-form videos.
        videos += list(search.get("shorts") or [])
    return videos


def collect_youtube(query, limit, api_key, raw_dir, raw_idx, records, errors,
                    now_ymd, max_age_months):
    """Search YouTube (recency-windowed), pull transcripts, age-gate, dedup.

    Strategy:
      1. Ask the API for the tightest uploadDate window that covers the request.
      2. Hard-filter the returned items by --max-age-months vs --now.
      3. Keep at most ONE video per channel (breadth, no creator domination).
      4. If recency leaves us short, WIDEN (drop the uploadDate param to pull a
         larger candidate pool) instead of falling back to stale items.
    Returns updated raw_idx.
    """
    primary_window = yt_upload_window(max_age_months)

    # Candidate passes, tightest first then a widening pass. The age gate below
    # is the real guard, so widening the API window never admits stale items.
    windows = []
    if primary_window:
        windows.append(primary_window)
    # Widening pass: no uploadDate (full relevance pool) to surface more distinct
    # channels when the windowed pass is thin. Deduped by URL across passes.
    windows.append(None)

    collected = 0
    seen_channels = set()
    seen_urls = set()
    for upload_date in windows:
        if collected >= limit:
            break
        videos = _yt_search_pass(query, api_key, upload_date, errors)
        for v in videos:
            if collected >= limit:
                break
            url = v.get("url")
            if not url or url in seen_urls:
                continue

            # One item per creator, always (no relaxation -> no domination).
            ch = (v.get("channel") or {})
            ch_id = ch.get("id") or ch.get("handle") or ch.get("title") or url
            if ch_id in seen_channels:
                continue

            # Recency gate BEFORE spending a transcript credit.
            captured_at = iso_date_from_yt(v)
            if not within_age(captured_at, now_ymd, max_age_months):
                continue

            try:
                tr = http_get(YT_TRANSCRIPT, {"url": url}, api_key)
            except ApiError as e:
                errors.append("youtube transcript failed for %s: %s" % (url, e))
                continue

            text = clean_text(
                (tr.get("transcript_only_text") if isinstance(tr, dict) else "")
            )
            if not text:
                # No captions available for this video; skip (do not mint empty).
                errors.append("no transcript for %s" % url)
                seen_urls.add(url)
                continue

            raw_path = write_raw(raw_dir, raw_idx, tr)
            raw_idx += 1
            is_short = v.get("type") == "short"
            rec = make_record(
                source_url=url,
                platform="youtube",
                source_type="creator_video",
                captured_at=captured_at,
                reliability="medium" if is_short else "high",
                raw_path=raw_path,
                text=text,
            )
            records.append(rec)
            seen_channels.add(ch_id)
            seen_urls.add(url)
            collected += 1

    return raw_idx


# ----------------------------------------------------------------------------
# TikTok collection
# ----------------------------------------------------------------------------

def _tt_search_pass(query, api_key, date_posted, cursor, errors):
    """One TikTok search pass, sorted by date. Returns (items, next_cursor, has_more)."""
    params = {"query": query, "sort_by": "date-posted"}
    if date_posted:
        params["date_posted"] = date_posted
    if cursor:
        params["cursor"] = cursor
    try:
        search = http_get(TT_SEARCH, params, api_key)
    except ApiError as e:
        errors.append("tiktok search failed (date_posted=%s): %s" % (date_posted, e))
        return [], None, False
    items, next_cursor, has_more = [], None, False
    if isinstance(search, dict):
        items = list(search.get("search_item_list") or [])
        next_cursor = search.get("cursor")
        has_more = bool(search.get("has_more"))
    return items, next_cursor, has_more


def collect_tiktok(query, limit, api_key, raw_dir, raw_idx, records, errors,
                   now_ymd, max_age_months):
    """Keyword-search TikTok (date-sorted, windowed), age-gate, one-per-author.

    Paginates via cursor to fill --limit from DISTINCT authors. If the windowed
    pass runs dry, widens the date_posted window rather than admitting stale.
    Returns updated raw_idx.
    """
    primary_window = tt_date_window(max_age_months)
    # Tightest window first, then widen to all-time as a last resort. The age
    # gate below still enforces --max-age-months, so widening never adds stale.
    windows = [primary_window]
    if primary_window != "all-time":
        windows.append("all-time")

    collected = 0
    seen_authors = set()
    seen_ids = set()
    MAX_PAGES = 4  # bound credit spend; cursor pagination per window

    for date_posted in windows:
        if collected >= limit:
            break
        cursor = None
        for _page in range(MAX_PAGES):
            if collected >= limit:
                break
            items, cursor, has_more = _tt_search_pass(
                query, api_key, date_posted, cursor, errors
            )
            if not items:
                break
            for it in items:
                if collected >= limit:
                    break
                info = it.get("aweme_info") if isinstance(it, dict) else None
                if not isinstance(info, dict):
                    continue
                aweme_id = info.get("aweme_id")
                author = info.get("author") or {}
                handle = author.get("unique_id") or author.get("uid") or ""
                if not aweme_id or not handle:
                    continue
                if aweme_id in seen_ids:
                    continue
                # One item per author, always (breadth, no domination).
                if handle in seen_authors:
                    continue

                # Recency gate.
                captured_at = iso_date_from_unix(info.get("create_time"))
                if not within_age(captured_at, now_ymd, max_age_months):
                    seen_ids.add(aweme_id)
                    continue

                # Caption + post text. TikTok "voice" is the caption (desc).
                desc = clean_text(info.get("desc"))
                parts = []
                nickname = author.get("nickname")
                if nickname:
                    parts.append(clean_text(nickname))
                if desc:
                    parts.append(desc)
                text = "\n\n".join([p for p in parts if p]).strip()
                if not text:
                    errors.append("empty tiktok caption for aweme %s" % aweme_id)
                    seen_ids.add(aweme_id)
                    continue

                canonical_url = "https://www.tiktok.com/@%s/video/%s" % (handle, aweme_id)
                raw_path = write_raw(raw_dir, raw_idx, it)
                raw_idx += 1
                rec = make_record(
                    source_url=canonical_url,
                    platform="tiktok",
                    source_type="creator_post",
                    captured_at=captured_at,
                    reliability="medium",
                    raw_path=raw_path,
                    text=text,
                )
                records.append(rec)
                seen_authors.add(handle)
                seen_ids.add(aweme_id)
                collected += 1
            if not has_more or not cursor:
                break

    return raw_idx


# ----------------------------------------------------------------------------
# Main
# ----------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description="Frontrun CREATORS collector (ScrapeCreators)")
    ap.add_argument("--query", required=True, help="topic to search creator voice for")
    ap.add_argument("--brand-url", default=None, help="(unused here; accepted for interface parity)")
    ap.add_argument("--out", required=True, help="run directory")
    ap.add_argument("--limit", type=int, default=6, help="max creators per platform (default 6)")
    ap.add_argument(
        "--max-age-months", type=int, default=18,
        help="drop creator items older than this many months (default 18)",
    )
    ap.add_argument(
        "--now", default="",
        help="reference date YYYY-MM-DD for the age filter. If empty, the age "
             "filter is SKIPPED (no system date calls).",
    )
    args = ap.parse_args()

    # Parse --now into (y,m,d). Empty -> None -> age filter skipped.
    now_ymd = None
    if args.now:
        now_ymd = parse_iso_day(args.now)
        if now_ymd is None:
            print("SKIPPED: --now must be YYYY-MM-DD (got %r)" % args.now)
            return 0
    max_age_months = args.max_age_months

    api_key = discover_api_key()
    if not api_key:
        print("SKIPPED: SCRAPECREATORS_API_KEY not found in env or repo-local .env")
        return 0

    # Split the budget across the two platforms. At least 1 each.
    yt_limit = max(1, (args.limit + 1) // 2)
    tt_limit = max(1, args.limit // 2)

    raw_dir, coll_dir = ensure_dirs(args.out)
    raw_idx = next_raw_index(raw_dir)

    records = []
    errors = []

    raw_idx = collect_youtube(
        args.query, yt_limit, api_key, raw_dir, raw_idx, records, errors,
        now_ymd, max_age_months,
    )
    raw_idx = collect_tiktok(
        args.query, tt_limit, api_key, raw_dir, raw_idx, records, errors,
        now_ymd, max_age_months,
    )

    # If BOTH platforms hard-failed (no records, all errors are search-level),
    # degrade gracefully rather than emit an empty/garbage run.
    if not records:
        reason = errors[0] if errors else "no creator items found for query"
        print("SKIPPED: %s" % reason)
        return 0

    # Append normalized records to _collected/creators.jsonl (one JSON per line).
    out_path = os.path.join(coll_dir, "creators.jsonl")
    with open(out_path, "a", encoding="utf-8") as fh:
        for rec in records:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

    n_yt = sum(1 for r in records if r["platform"] == "youtube")
    n_tt = sum(1 for r in records if r["platform"] == "tiktok")
    skipped = len(errors)
    reason = ("; ".join(errors[:2])) if errors else "none"
    dates = sorted(r["captured_at"] for r in records if r.get("captured_at"))
    span = ("%s..%s" % (dates[0], dates[-1])) if dates else "n/a"
    gate = ("<=%dmo of %s" % (max_age_months, args.now)) if now_ymd else "off"
    print(
        "%s: collected %d items (youtube=%d, tiktok=%d), dates %s, age-gate %s, "
        "skipped %d (%s)"
        % (NAME, len(records), n_yt, n_tt, span, gate, skipped, reason)
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
