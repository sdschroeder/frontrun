#!/usr/bin/env python3
"""USER-VOICE source collector (Frontrun v2, Stage 1).

Pulls real user voice from Reddit via the ScrapeCreators API:
  1. search relevant threads for the topic
  2. for each thread, pull the post body + top comments

Obeys collectors/CONTRACT.md exactly:
  - standalone, stdlib-only
  - mechanical capture only (no judging/scoring/cards)
  - graceful degradation: missing key / unreachable API -> SKIPPED, exit 0
  - voice_layer=user, platform=reddit, source_type=forum_thread

CLI:
  python3 collectors/user_voice.py --query "magnesium sleep" --out <run-dir> [--limit 5]

Outputs:
  <run-dir>/raw/user_voice-NNN.json            one unmodified thread API response per thread
  <run-dir>/_collected/user_voice.jsonl        one normalized record per thread
"""

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

# frontrun_core lives at the repo root (parent of collectors/). Make it
# importable when this collector is invoked as a standalone subprocess.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from frontrun_core import keys

NAME = "user_voice"
BASE = "https://api.scrapecreators.com"
SEARCH_PATH = "/v1/reddit/search"
THREAD_PATH = "/v1/reddit/post/comments"
TIMEOUT = 45


# ---------------------------------------------------------------------------
# credential discovery (env first, then repo-local .env via frontrun_core.keys)
# ---------------------------------------------------------------------------
def discover_api_key():
    """Find SCRAPECREATORS_API_KEY. Returns "" if absent."""
    return keys.get_key("SCRAPECREATORS_API_KEY") or ""


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------
def api_get(path, params, api_key):
    """GET BASE+path with x-api-key header. Returns (status, parsed_json_or_None, raw_text)."""
    url = BASE + path + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"x-api-key": api_key})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            status = resp.getcode()
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", errors="replace") if e.fp else ""
        return e.code, _try_json(raw), raw
    except Exception as e:
        return None, None, "EXC:" + repr(e)
    return status, _try_json(raw), raw


def _try_json(raw):
    try:
        return json.loads(raw)
    except Exception:
        return None


# ---------------------------------------------------------------------------
# text cleaning
# ---------------------------------------------------------------------------
def clean_text(s):
    """Strip markup/boilerplate without paraphrasing. Keep the words verbatim."""
    if not s:
        return ""
    s = s.replace("​", "")              # zero-width space
    s = re.sub(r"&amp;", "&", s)
    s = re.sub(r"&lt;", "<", s)
    s = re.sub(r"&gt;", ">", s)
    s = re.sub(r"&#x200B;", "", s)
    s = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r"\1", s)  # md links -> anchor text
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


def flatten_comments(items, depth=0, acc=None, max_depth=4):
    """Depth-first flatten of nested comment items into (score, body) tuples."""
    if acc is None:
        acc = []
    if not items or depth > max_depth:
        return acc
    for c in items:
        body = clean_text(c.get("body", ""))
        author = (c.get("author") or "").lower()
        # skip the stickied AutoModerator rules boilerplate
        if body and author != "automoderator":
            acc.append((c.get("score", 0) or 0, body))
        replies = (c.get("replies") or {}).get("items") or []
        flatten_comments(replies, depth + 1, acc, max_depth)
    return acc


def build_text(post, comments, top_n=15):
    """text = post (title + selftext) + concatenated top comments by score."""
    title = clean_text(post.get("title", ""))
    selftext = clean_text(post.get("selftext", ""))
    parts = []
    if title:
        parts.append("TITLE: " + title)
    if selftext:
        parts.append(selftext)

    flat = flatten_comments(comments)
    flat.sort(key=lambda x: x[0], reverse=True)
    top = flat[:top_n]
    if top:
        parts.append("--- TOP COMMENTS ---")
        for score, body in top:
            parts.append("[+%d] %s" % (score, body))
    return "\n\n".join(parts).strip(), len(flat)


def captured_at_from_post(post):
    """Derive YYYY-MM-DD from the post's created_utc (epoch seconds)."""
    cu = post.get("created_utc") or post.get("created")
    try:
        if cu:
            return datetime.fromtimestamp(int(cu), tz=timezone.utc).strftime("%Y-%m-%d")
    except Exception:
        pass
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="USER-VOICE Reddit collector (Frontrun Stage 1)")
    ap.add_argument("--query", required=True, help="topic to search Reddit for")
    ap.add_argument("--brand-url", default=None, help="unused here; accepted per module interface")
    ap.add_argument("--out", required=True, help="run directory")
    ap.add_argument("--limit", type=int, default=5, help="max threads to pull (default 5)")
    args = ap.parse_args()

    out = os.path.abspath(args.out)
    raw_dir = os.path.join(out, "raw")
    coll_dir = os.path.join(out, "_collected")

    api_key = discover_api_key()
    if not api_key:
        print("SKIPPED: SCRAPECREATORS_API_KEY not found (env or repo-local .env)")
        return 0

    # 1) search for threads
    status, data, raw = api_get(
        SEARCH_PATH,
        {"query": args.query, "sort_by": "relevance", "trim": "true"},
        api_key,
    )
    if data is None or not isinstance(data, dict):
        print("SKIPPED: Reddit search unreachable / unparseable (status=%s)" % status)
        return 0
    if not data.get("success"):
        print("SKIPPED: Reddit search returned success=false (status=%s)" % status)
        return 0

    posts = data.get("posts") or []
    if not posts:
        print("%s: collected 0 items, skipped 0 (no search results for query)" % NAME)
        return 0

    # only create output dirs once we have real work to do
    os.makedirs(raw_dir, exist_ok=True)
    os.makedirs(coll_dir, exist_ok=True)

    jsonl_path = os.path.join(coll_dir, NAME + ".jsonl")
    records = []
    collected = 0
    skipped = 0
    seq = 0

    for post_stub in posts:
        if collected >= args.limit:
            break
        thread_url = post_stub.get("url")
        if not thread_url:
            skipped += 1
            continue

        t_status, t_data, t_raw = api_get(
            THREAD_PATH, {"url": thread_url, "trim": "true"}, api_key
        )
        if t_data is None or not isinstance(t_data, dict) or not t_data.get("success"):
            skipped += 1
            continue

        post = t_data.get("post") or {}
        comments = t_data.get("comments") or []
        if not post and not comments:
            skipped += 1
            continue

        seq += 1
        raw_name = "%s-%03d.json" % (NAME, seq)
        with open(os.path.join(raw_dir, raw_name), "w", encoding="utf-8") as fh:
            fh.write(t_raw)

        text, n_comments = build_text(post, comments)
        if not text:
            skipped += 1
            continue

        record = {
            "source_url": post.get("url") or thread_url,
            "platform": "reddit",
            "source_type": "forum_thread",
            "voice_layer": "user",
            # OP and commenters are end users of the category, not creators/competitors.
            "speaker_type": "customer",
            "captured_at": captured_at_from_post(post),
            "reliability": "medium",
            "is_public": "public",
            "raw_path": os.path.join("raw", raw_name),
            "text": text,
        }
        records.append(record)
        collected += 1

    # append one normalized record per thread
    with open(jsonl_path, "a", encoding="utf-8") as fh:
        for r in records:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    reason = "no usable thread payloads" if skipped else "n/a"
    print("%s: collected %d items, skipped %d (%s)" % (NAME, collected, skipped, reason))
    return 0


if __name__ == "__main__":
    sys.exit(main())
