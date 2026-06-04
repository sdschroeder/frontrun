#!/usr/bin/env python3
"""reviews.py - Frontrun Stage 1 collector: real public customer reviews.

CONTRACT module (see collectors/CONTRACT.md). Mechanical capture only: no
judging, scoring, or evidence cards. One review = one normalized record.

    python3 collectors/reviews.py --query "<brand or product>" --out <run-dir> [--limit 30]

Fixed per CONTRACT:
    voice_layer = user
    source_type = review
    speaker_type = reviewer
    platform    = trustpilot | g2 | amazon  (here: the reachable review source)
    captured_at = the review's own date
    text        = the review body, real and unedited

Source order (use whatever is reachable, SKIP cleanly if none):
  1. ScrapeCreators reviews. It has no generic "reviews by brand" endpoint, but
     it does expose TikTok Shop: search products for the query, then pull real
     verbatim customer reviews per product. ($SCRAPECREATORS_API_KEY from env
     or the repo-local .env, header x-api-key.) platform recorded as
     'tiktok_shop'.
  2. Trustpilot via urllib (no key) - parse the public review JSON-LD / __NEXT
     payload for the brand's Trustpilot page. platform 'trustpilot'.
  3. If neither is reachable: print SKIPPED and exit 0.

Zero deps beyond the standard library. Never fails the run.
"""
from __future__ import annotations

import argparse
import datetime
import html as html_mod
import json
import os
import re
import ssl
import sys
import urllib.parse
import urllib.request

# frontrun_core lives at the repo root (parent of collectors/). Make it
# importable when this collector is invoked as a standalone subprocess.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from frontrun_core import keys

SC_BASE = "https://api.scrapecreators.com"
UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)


# ---------------------------------------------------------------------------
# credentials
# ---------------------------------------------------------------------------

def discover_scrapecreators_key() -> str | None:
    """env first, then repo-local .env (via frontrun_core.keys). None if absent."""
    return keys.get_key("SCRAPECREATORS_API_KEY")


# ---------------------------------------------------------------------------
# http
# ---------------------------------------------------------------------------

def _get(url: str, headers: dict | None = None, timeout: int = 60) -> bytes:
    req = urllib.request.Request(url, headers=headers or {"User-Agent": UA})
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
        return resp.read()


def _get_json(url: str, headers: dict, timeout: int = 60):
    return json.loads(_get(url, headers, timeout).decode("utf-8", "ignore"))


def _dump_raw(raw_dir: str, idx: int, obj) -> str:
    name = f"reviews-{idx:03d}.json"
    with open(os.path.join(raw_dir, name), "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2)
    return f"raw/{name}"


def _clean(text: str) -> str:
    text = html_mod.unescape(text or "")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n\s*\n+", "\n\n", text)
    return text.strip()


def _epoch_ms_to_date(val) -> str:
    try:
        n = int(str(val))
        if n > 1e12:  # ms
            n = n / 1000.0
        return datetime.datetime.fromtimestamp(n, datetime.timezone.utc).date().isoformat()
    except Exception:
        return datetime.date.today().isoformat()


# ---------------------------------------------------------------------------
# source 1: ScrapeCreators TikTok Shop reviews
# ---------------------------------------------------------------------------

def _product_url(prod: dict, pid) -> str:
    """seo_url may be a plain string or an object with canonical_url/slug."""
    seo = prod.get("seo_url")
    if isinstance(seo, str) and seo:
        return seo
    if isinstance(seo, dict):
        if seo.get("canonical_url"):
            return seo["canonical_url"]
        if seo.get("slug"):
            return f"https://www.tiktok.com/shop/pdp/{seo['slug']}"
    return f"https://www.tiktok.com/shop/pdp/{pid}"


def collect_scrapecreators(query: str, limit: int, run_dir: str, raw_dir: str,
                           key: str) -> tuple[int, str | None]:
    headers = {"x-api-key": key, "User-Agent": UA}
    # 1. find products for the query
    search_url = (f"{SC_BASE}/v1/tiktok/shop/search?query="
                  f"{urllib.parse.quote(query)}&region=US")
    try:
        search = _get_json(search_url, headers)
    except Exception as e:  # noqa: BLE001
        return 0, f"scrapecreators shop search failed ({type(e).__name__})"
    products = search.get("products") or []
    if not products:
        return 0, "scrapecreators shop search returned no products"

    jsonl_path = os.path.join(run_dir, "_collected", "reviews.jsonl")
    raw_idx = 0
    written = 0
    today = datetime.date.today().isoformat()

    with open(jsonl_path, "a", encoding="utf-8") as out:
        for prod in products:
            if written >= limit:
                break
            pid = prod.get("product_id")
            if not pid:
                continue
            seo_url = _product_url(prod, pid)
            prod_title = _clean(prod.get("title") or "")
            rev_url = (f"{SC_BASE}/v1/tiktok/shop/product/reviews?product_id="
                       f"{urllib.parse.quote(str(pid))}&region=US")
            try:
                rev_resp = _get_json(rev_url, headers)
            except Exception:
                continue
            reviews = rev_resp.get("product_reviews") or []
            if not reviews:
                continue
            raw_idx += 1
            raw_path = _dump_raw(raw_dir, raw_idx, rev_resp)

            for r in reviews:
                if written >= limit:
                    break
                body = _clean(r.get("review_text") or "")
                if not body:
                    continue
                rating = r.get("review_rating")
                verified = bool(r.get("is_verified_purchase"))
                source_url = seo_url
                # rating prefix keeps the star context for the extractor without
                # paraphrasing the body
                text = body
                if rating is not None:
                    text = f"[{rating}/5 stars] {body}"
                record = {
                    "source_url": source_url,
                    "platform": "tiktok_shop",
                    "source_type": "review",
                    "voice_layer": "user",
                    "speaker_type": "reviewer",
                    "captured_at": _epoch_ms_to_date(r.get("review_time")),
                    "reliability": "high" if verified else "medium",
                    "is_public": "public",
                    "raw_path": raw_path,
                    "text": text,
                    "_meta": {
                        "product_title": prod_title,
                        "product_id": pid,
                        "review_rating": rating,
                        "is_verified_purchase": verified,
                        "is_incentivized": bool(r.get("is_incentivized_review")),
                        "reviewer_name": r.get("reviewer_name"),
                    },
                }
                out.write(json.dumps(record, ensure_ascii=False) + "\n")
                written += 1
    if written == 0:
        return 0, "scrapecreators products had no usable review bodies"
    return written, None


# ---------------------------------------------------------------------------
# source 2: Trustpilot (no key) via urllib
# ---------------------------------------------------------------------------

def _brand_slug(query: str) -> str:
    # a Trustpilot business unit is keyed by domain; map a brand name to a guess.
    q = query.strip().lower()
    # if it already looks like a domain, use it
    if "." in q and " " not in q:
        return q.replace("www.", "")
    slug = re.sub(r"[^a-z0-9]+", "", q)
    return f"{slug}.com" if slug else ""


def collect_trustpilot(query: str, limit: int, run_dir: str, raw_dir: str) -> tuple[int, str | None]:
    domain = _brand_slug(query)
    if not domain:
        return 0, "could not derive a Trustpilot domain from query"
    url = f"https://www.trustpilot.com/review/{domain}"
    tp_headers = {
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": "https://www.trustpilot.com/",
    }
    try:
        html = _get(url, headers=tp_headers).decode("utf-8", "ignore")
    except Exception as e:  # noqa: BLE001
        return 0, f"trustpilot page unreachable for {domain} ({type(e).__name__})"

    # Trustpilot embeds its data in a __NEXT_DATA__ JSON blob.
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    reviews = []
    if m:
        try:
            blob = json.loads(m.group(1))
            reviews = _walk_trustpilot_reviews(blob)
        except Exception:
            reviews = []
    if not reviews:
        # fallback: JSON-LD Review objects
        for ld in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S):
            try:
                obj = json.loads(ld)
            except Exception:
                continue
            for rev in _ldjson_reviews(obj):
                reviews.append(rev)
    if not reviews:
        return 0, f"no parseable reviews on Trustpilot page for {domain}"

    raw_path = _dump_raw(raw_dir, 900, {"domain": domain, "url": url, "reviews": reviews})
    jsonl_path = os.path.join(run_dir, "_collected", "reviews.jsonl")
    written = 0
    with open(jsonl_path, "a", encoding="utf-8") as out:
        for rev in reviews:
            if written >= limit:
                break
            body = _clean(rev.get("text") or "")
            if not body:
                continue
            rating = rev.get("rating")
            text = f"[{rating}/5 stars] {body}" if rating is not None else body
            record = {
                "source_url": url,
                "platform": "trustpilot",
                "source_type": "review",
                "voice_layer": "user",
                "speaker_type": "reviewer",
                "captured_at": (rev.get("date") or datetime.date.today().isoformat())[:10],
                "reliability": "medium",
                "is_public": "public",
                "raw_path": raw_path,
                "text": text,
                "_meta": {"review_rating": rating, "reviewer_name": rev.get("author"),
                          "domain": domain},
            }
            out.write(json.dumps(record, ensure_ascii=False) + "\n")
            written += 1
    if written == 0:
        return 0, f"trustpilot reviews had no usable bodies for {domain}"
    return written, None


def _walk_trustpilot_reviews(blob) -> list[dict]:
    """Find the reviews array anywhere in the __NEXT_DATA__ tree."""
    out: list[dict] = []

    def visit(node):
        if isinstance(node, dict):
            if "reviews" in node and isinstance(node["reviews"], list):
                for r in node["reviews"]:
                    if isinstance(r, dict) and (r.get("text") or r.get("title")):
                        out.append({
                            "text": (r.get("text") or "") or (r.get("title") or ""),
                            "rating": (r.get("rating")
                                       or (r.get("stars") if isinstance(r.get("stars"), int) else None)),
                            "date": (r.get("dates", {}) or {}).get("publishedDate")
                                    or r.get("createdAt") or r.get("date"),
                            "author": (r.get("consumer", {}) or {}).get("displayName")
                                      or r.get("author"),
                        })
            for v in node.values():
                visit(v)
        elif isinstance(node, list):
            for v in node:
                visit(v)

    visit(blob)
    # de-dup by text
    seen, uniq = set(), []
    for r in out:
        k = (r["text"] or "")[:80]
        if k and k not in seen:
            seen.add(k)
            uniq.append(r)
    return uniq


def _ldjson_reviews(obj) -> list[dict]:
    out = []
    nodes = obj if isinstance(obj, list) else [obj]
    for n in nodes:
        if not isinstance(n, dict):
            continue
        revs = n.get("review") or n.get("reviews") or []
        if isinstance(revs, dict):
            revs = [revs]
        for r in revs:
            if not isinstance(r, dict):
                continue
            body = r.get("reviewBody") or r.get("description") or ""
            rating = None
            rr = r.get("reviewRating")
            if isinstance(rr, dict):
                rating = rr.get("ratingValue")
            author = r.get("author")
            if isinstance(author, dict):
                author = author.get("name")
            if body:
                out.append({"text": body, "rating": rating,
                            "date": r.get("datePublished"), "author": author})
    return out


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Frontrun reviews collector (CONTRACT)")
    ap.add_argument("--query", required=True, help="brand or product to pull reviews for")
    ap.add_argument("--out", required=True, help="run directory")
    ap.add_argument("--limit", type=int, default=30, help="max reviews to collect")
    args = ap.parse_args(argv)

    run_dir = args.out
    raw_dir = os.path.join(run_dir, "raw")
    coll_dir = os.path.join(run_dir, "_collected")
    os.makedirs(raw_dir, exist_ok=True)
    os.makedirs(coll_dir, exist_ok=True)

    skip_reasons: list[str] = []

    # ---- source 1: ScrapeCreators ----
    sc_key = discover_scrapecreators_key()
    if sc_key:
        n, err = collect_scrapecreators(args.query, args.limit, run_dir, raw_dir, sc_key)
        if n > 0:
            print(f"reviews: collected {n} items, skipped 0 (scrapecreators tiktok_shop)")
            return 0
        skip_reasons.append(err or "scrapecreators returned nothing")
    else:
        skip_reasons.append("no SCRAPECREATORS_API_KEY")

    # ---- source 2: Trustpilot (no key) ----
    n, err = collect_trustpilot(args.query, args.limit, run_dir, raw_dir)
    if n > 0:
        print(f"reviews: collected {n} items, skipped 0 (trustpilot); "
              f"prior: {skip_reasons[-1] if skip_reasons else ''}")
        return 0
    skip_reasons.append(err or "trustpilot returned nothing")

    print(f"SKIPPED: no reachable review source ({'; '.join(skip_reasons)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
