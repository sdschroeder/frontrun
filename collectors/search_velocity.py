#!/usr/bin/env python3
"""search_velocity.py - Frontrun Stage 1 source collector (voice_layer=search).

Pulls DEMAND-FORMATION signals from DataForSEO for a topic: rising/related
queries, "people also ask" questions, autocomplete suggestions, and
search-volume growth. This is the "demand forming" movement signal.

Mechanical capture ONLY (per collectors/CONTRACT.md). No judging, scoring, or
evidence cards. One source item (one query) = one normalized record.

CLI:
  python3 collectors/search_velocity.py --query "magnesium sleep" --out <run-dir> [--limit 30] [--captured-at YYYY-MM-DD]

Credentials (HTTP Basic auth, login:password). Discovered, never hardcoded,
via frontrun_core.keys: the real environment first, then the repo-local .env
(DATAFORSEO_LOGIN / DATAFORSEO_PASSWORD, or the DFS_* aliases).
If absent, prints `SKIPPED: DataForSEO credentials not found` and exits 0.
A missing source must never fail the run (graceful-degradation rule).

Endpoints wired (all DataForSEO v3, POST .../live, HTTP Basic auth):
  1. /keywords_data/google_ads/keywords_for_keywords/live   -> related/expanded
       queries with absolute search_volume + monthly_searches trend.
  2. /dataforseo_labs/google/related_keywords/live          -> semantically
       related "rising/related" queries (Google related searches graph).
  3. /serp/google/organic/live/advanced                     -> harvest the
       `people_also_ask` block (questions = demand-formation language).
  4. /serp/google/autocomplete/live/advanced                -> autocomplete
       suggestions for the seed (what people are starting to type).

Zero deps beyond the Python standard library.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import urllib.error
import urllib.request

# frontrun_core lives at the repo root (parent of collectors/). Make it
# importable when this collector is invoked as a standalone subprocess.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from frontrun_core import keys

NAME = "search_velocity"
BASE_URL = "https://api.dataforseo.com/v3"
DEFAULT_LOCATION_CODE = 2840  # United States
DEFAULT_LANGUAGE_CODE = "en"
HTTP_TIMEOUT = 60

# Credential name candidates, checked in order. DataForSEO uses login:password
# (login is usually the account email), so we accept the canonical DATAFORSEO_*
# names and the shorter DFS_* aliases.
LOGIN_KEYS = ("DATAFORSEO_LOGIN", "DFS_LOGIN", "DATAFORSEO_USERNAME", "DFS_USERNAME")
PASSWORD_KEYS = ("DATAFORSEO_PASSWORD", "DFS_PASSWORD", "DATAFORSEO_PASS", "DFS_PASS")


# --------------------------------------------------------------------------- #
# Credential discovery (env first, then repo-local .env via frontrun_core.keys) #
# --------------------------------------------------------------------------- #
def discover_credentials() -> tuple[str, str]:
    """Return (login, password) or ("", "") if not found.

    Precedence: process environment first, then the repo-local .env. A value is
    only used if non-empty (a key present but blank does not count).
    """
    login, password = keys.get_credentials(LOGIN_KEYS, PASSWORD_KEYS)
    if login and password:
        return login, password
    return "", ""


# --------------------------------------------------------------------------- #
# HTTP                                                                         #
# --------------------------------------------------------------------------- #
def _auth_header(login: str, password: str) -> str:
    token = base64.b64encode(f"{login}:{password}".encode("utf-8")).decode("ascii")
    return "Basic " + token


def dfs_post(path: str, payload: list, login: str, password: str) -> dict:
    """POST a DataForSEO task array, return parsed JSON. Raises on transport/HTTP error."""
    url = BASE_URL + path
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Authorization", _auth_header(login, password))
    req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as resp:
        body = resp.read().decode("utf-8", errors="replace")
    return json.loads(body)


# --------------------------------------------------------------------------- #
# Response helpers                                                            #
# --------------------------------------------------------------------------- #
def _first_result_items(api_resp: dict) -> list:
    """Return the items list of the first task's first result, or []."""
    try:
        tasks = api_resp.get("tasks") or []
        if not tasks:
            return []
        task = tasks[0] or {}
        if task.get("status_code") not in (20000, None):
            # task-level error (e.g. 40100 auth) -> caller treats as empty
            return []
        results = task.get("result") or []
        if not results:
            return []
        items = (results[0] or {}).get("items")
        return items or []
    except (AttributeError, IndexError, TypeError):
        return []


def _trend_pct(monthly: list) -> str:
    """Compute a readable trend from a monthly_searches array.

    monthly_searches items look like {year, month, search_volume}. We compare the
    most-recent month to the value ~3 months earlier (a 90d window). Returns a
    string like '+180% 90d', '-22% 90d', or '' if not computable.
    """
    if not monthly or not isinstance(monthly, list):
        return ""
    # newest first ordering is not guaranteed; sort chronologically.
    pts = []
    for m in monthly:
        if not isinstance(m, dict):
            continue
        vol = m.get("search_volume")
        yr = m.get("year")
        mo = m.get("month")
        if vol is None or yr is None or mo is None:
            continue
        pts.append((int(yr), int(mo), int(vol)))
    if len(pts) < 2:
        return ""
    pts.sort()
    latest = pts[-1][2]
    # 3 months back if available, else the earliest point we have.
    prior_idx = max(0, len(pts) - 4)
    prior = pts[prior_idx][2]
    if prior <= 0:
        return "new" if latest > 0 else ""
    pct = round((latest - prior) / prior * 100)
    sign = "+" if pct >= 0 else ""
    return f"{sign}{pct}% 90d"


def _fmt_metrics_line(query: str, volume, monthly: list, extra: str = "") -> str:
    """Build the human-readable text blob, e.g.
    'magnesium glycinate vs threonate | vol 2400 | +180% 90d'."""
    parts = [str(query).strip()]
    if volume is not None:
        parts.append(f"vol {volume}")
    trend = _trend_pct(monthly)
    if trend:
        parts.append(trend)
    if extra:
        parts.append(extra)
    return " | ".join(parts)


# --------------------------------------------------------------------------- #
# Record assembly                                                            #
# --------------------------------------------------------------------------- #
def make_record(text: str, source_url: str, raw_path: str, captured_at: str) -> dict:
    return {
        "source_url": source_url,
        "platform": "dataforseo",
        "source_type": "search_query",
        "voice_layer": "search",
        "speaker_type": "unknown",
        "captured_at": captured_at,
        "reliability": "high",
        "is_public": "public",
        "raw_path": raw_path,
        "text": text,
    }


def _serp_url(query: str) -> str:
    from urllib.parse import quote_plus
    return f"https://www.google.com/search?q={quote_plus(query)}"


# --------------------------------------------------------------------------- #
# Main                                                                        #
# --------------------------------------------------------------------------- #
def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Frontrun search-velocity collector (DataForSEO).")
    parser.add_argument("--query", required=True, help="seed topic / keyword")
    parser.add_argument("--out", required=True, help="run directory")
    parser.add_argument("--brand-url", default="", help="(unused here; accepted for interface parity)")
    parser.add_argument("--limit", type=int, default=30, help="max normalized records to write")
    parser.add_argument("--captured-at", default="", help="capture date YYYY-MM-DD (passed in; no date calls)")
    parser.add_argument("--location-code", type=int, default=DEFAULT_LOCATION_CODE)
    parser.add_argument("--language-code", default=DEFAULT_LANGUAGE_CODE)
    args = parser.parse_args(argv)

    query = args.query.strip()
    captured_at = args.captured_at.strip()
    limit = max(1, args.limit)

    login, password = discover_credentials()
    if not (login and password):
        # Graceful degradation: write nothing, exit 0.
        print("SKIPPED: DataForSEO credentials not found")
        return 0

    raw_dir = os.path.join(args.out, "raw")
    collected_dir = os.path.join(args.out, "_collected")
    os.makedirs(raw_dir, exist_ok=True)
    os.makedirs(collected_dir, exist_ok=True)
    jsonl_path = os.path.join(collected_dir, f"{NAME}.jsonl")

    raw_counter = 0
    records: list[dict] = []
    seen_queries: set[str] = set()
    skipped_reasons: list[str] = []

    def next_raw_path(api_resp: dict) -> str:
        nonlocal raw_counter
        raw_counter += 1
        fname = f"{NAME}-{raw_counter:03d}.json"
        rel = os.path.join("raw", fname)
        with open(os.path.join(raw_dir, fname), "w", encoding="utf-8") as fh:
            json.dump(api_resp, fh, ensure_ascii=False, indent=2)
        return rel

    def add(text: str, url: str, raw_path: str, dedupe_key: str) -> None:
        key = dedupe_key.strip().lower()
        if not key or key in seen_queries:
            return
        seen_queries.add(key)
        records.append(make_record(text, url, raw_path, captured_at))

    loc = args.location_code
    lang = args.language_code

    # --- 1) keywords_for_keywords: expanded queries + absolute volume + trend ---
    try:
        payload = [{
            "keywords": [query],
            "location_code": loc,
            "language_code": lang,
            "sort_by": "search_volume",
        }]
        resp = dfs_post("/keywords_data/google_ads/keywords_for_keywords/live", payload, login, password)
        raw_path = next_raw_path(resp)
        for item in _first_result_items(resp):
            if not isinstance(item, dict):
                continue
            kw = item.get("keyword")
            if not kw:
                continue
            vol = item.get("search_volume")
            monthly = item.get("monthly_searches") or []
            text = _fmt_metrics_line(kw, vol, monthly)
            add(text, _serp_url(kw), raw_path, kw)
    except (urllib.error.URLError, urllib.error.HTTPError, ValueError, OSError) as e:
        skipped_reasons.append(f"keywords_for_keywords:{type(e).__name__}")

    # --- 2) related_keywords: Google related-search graph (rising/related) ---
    try:
        payload = [{
            "keyword": query,
            "location_code": loc,
            "language_code": lang,
            "depth": 2,
            "limit": 100,
        }]
        resp = dfs_post("/dataforseo_labs/google/related_keywords/live", payload, login, password)
        raw_path = next_raw_path(resp)
        for item in _first_result_items(resp):
            if not isinstance(item, dict):
                continue
            kd = item.get("keyword_data") or {}
            kw = kd.get("keyword")
            if not kw:
                continue
            ki = kd.get("keyword_info") or {}
            vol = ki.get("search_volume")
            monthly = ki.get("monthly_searches") or []
            text = _fmt_metrics_line(kw, vol, monthly, extra="related")
            add(text, _serp_url(kw), raw_path, kw)
    except (urllib.error.URLError, urllib.error.HTTPError, ValueError, OSError) as e:
        skipped_reasons.append(f"related_keywords:{type(e).__name__}")

    # --- 3) SERP organic advanced: harvest people_also_ask questions ---
    try:
        payload = [{
            "keyword": query,
            "location_code": loc,
            "language_code": lang,
            "depth": 20,
        }]
        resp = dfs_post("/serp/google/organic/live/advanced", payload, login, password)
        raw_path = next_raw_path(resp)
        for item in _first_result_items(resp):
            if not isinstance(item, dict):
                continue
            if item.get("type") != "people_also_ask":
                continue
            for paa in item.get("items") or []:
                if not isinstance(paa, dict):
                    continue
                q = paa.get("title") or paa.get("seed_question")
                if not q:
                    continue
                add(f"{q} | people also ask", _serp_url(q), raw_path, q)
    except (urllib.error.URLError, urllib.error.HTTPError, ValueError, OSError) as e:
        skipped_reasons.append(f"serp_paa:{type(e).__name__}")

    # --- 4) SERP autocomplete advanced: what people start typing ---
    try:
        payload = [{
            "keyword": query,
            "location_code": loc,
            "language_code": lang,
        }]
        resp = dfs_post("/serp/google/autocomplete/live/advanced", payload, login, password)
        raw_path = next_raw_path(resp)
        for item in _first_result_items(resp):
            if not isinstance(item, dict):
                continue
            suggestion = item.get("suggestion") or item.get("title")
            if not suggestion:
                continue
            add(f"{suggestion} | autocomplete", _serp_url(suggestion), raw_path, suggestion)
    except (urllib.error.URLError, urllib.error.HTTPError, ValueError, OSError) as e:
        skipped_reasons.append(f"autocomplete:{type(e).__name__}")

    # Apply the frugality cap.
    records = records[:limit]

    with open(jsonl_path, "a", encoding="utf-8") as fh:
        for rec in records:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

    skip_note = f" ({'; '.join(skipped_reasons)})" if skipped_reasons else ""
    print(f"{NAME}: collected {len(records)} items, skipped {len(skipped_reasons)}{skip_note}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
