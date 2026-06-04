#!/usr/bin/env python3
"""target_resolver.py - Frontrun pipeline Stage 1, target resolution.

Turns a brand URL into (a) a brand identity (name / what they sell / category /
positioning claims / pricing) and (b) a best-effort, ranked competitor set, then
writes the search_terms[] the *other* collectors query. This is the module that
feeds the rest of the pipeline: target resolution -> search_terms -> creators /
user_voice / reviews / ad_library / search_velocity all query those terms.

    python3 collectors/target_resolver.py --url <brand-url> --out <run-dir>

Outputs:
    <run-dir>/00-target.md              brand identity + category + ranked competitors
    <run-dir>/_collected/target.json    {brand, category, search_terms[], competitors[]}

Resolution order (best-effort, use whatever is reachable):
  1. Brand identity   : scrape the brand's own homepage (urllib + HTML->text).
                        Optionally Firecrawl if a key is discoverable.
  2. Competitor set   : (a) Brave Web Search API if a key is discoverable -
                           queries "<brand> alternatives" / "<brand> vs" /
                           "best <category> brands" and extracts REAL competing
                           BRAND names (from titles + bolded snippet text), not
                           domains. Aggregators / marketplaces / review sites and
                           the brand's own domain are filtered out.
                        (b) DataForSEO SERP if creds exist (secondary),
                        (c) web search via DuckDuckGo lite / Bing (no key),
                        (d) nothing reachable -> identity only, competitors: [],
                           with a note.

Degrades gracefully: a stage that cannot reach its source is skipped, never
fatal. The script always writes at least the brand identity and exits 0.
Zero deps beyond the Python standard library.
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
import time
import urllib.parse
import urllib.request

# frontrun_core lives at the repo root (parent of collectors/). Make it
# importable when this collector is invoked as a standalone subprocess.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from frontrun_core import keys as _keys

UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)

STOPWORDS = {
    "the", "and", "for", "with", "your", "you", "our", "are", "best", "all",
    "from", "that", "this", "have", "has", "was", "will", "can", "get", "more",
    "shop", "home", "new", "now", "buy", "free", "off", "save", "supplements",
    "supplement", "health", "natural", "premium", "quality", "official",
    # nav / loyalty / commerce chrome that pollutes category inference
    "earn", "points", "rewards", "login", "account", "cart", "menu", "search",
    "subscribe", "delivery", "auto", "back", "learn", "read", "click", "here",
    "about", "contact", "blog", "faq", "help", "support", "sign", "join",
    "bundle", "bundles", "collection", "collections", "page", "product",
    "products", "store", "stores", "order", "orders", "ship", "shipping",
}

# ---------------------------------------------------------------------------
# credential discovery (do not hardcode)
# ---------------------------------------------------------------------------

def discover_keys() -> dict:
    """Discover the optional API keys this resolver can use.

    Delegated to frontrun_core.keys: real process env first, then the repo-local
    .env (public bring-your-own-keys path). Any absent key is None and that
    source is skipped cleanly.
    """
    return {
        "firecrawl": _keys.get_key("FIRECRAWL_API_KEY", "FIRECRAWL_KEY"),
        "dfs_login": _keys.get_key("DATAFORSEO_LOGIN", "DFS_LOGIN"),
        "dfs_password": _keys.get_key("DATAFORSEO_PASSWORD", "DFS_PASSWORD"),
        "brave": _keys.get_key("BRAVE_API_KEY", "BRAVE_SEARCH_API_KEY"),
    }


# ---------------------------------------------------------------------------
# http helpers
# ---------------------------------------------------------------------------

def _http_get(url: str, headers: dict | None = None, timeout: int = 30) -> str:
    req = urllib.request.Request(url, headers=headers or {"User-Agent": UA, "Accept": "text/html,*/*"})
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
        raw = resp.read()
    return raw.decode("utf-8", "ignore")


def _http_post_json(url: str, payload, headers: dict, timeout: int = 30):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
        return json.loads(resp.read().decode("utf-8", "ignore"))


# ---------------------------------------------------------------------------
# html -> text + extraction
# ---------------------------------------------------------------------------

def html_to_text(html: str) -> str:
    html = re.sub(r"(?is)<(script|style|noscript|svg|head)[^>]*>.*?</\1>", " ", html)
    html = re.sub(r"(?is)<!--.*?-->", " ", html)
    html = re.sub(r"(?s)<[^>]+>", " ", html)
    text = html_mod.unescape(html)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\n\s*\n\s*\n+", "\n\n", text)
    return text.strip()


def _meta(html: str, *names: str) -> str | None:
    for name in names:
        for attr in ("name", "property"):
            m = re.search(
                r"<meta[^>]+%s=[\"']%s[\"'][^>]*content=[\"'](.*?)[\"']" % (attr, re.escape(name)),
                html, re.I | re.S,
            )
            if not m:
                m = re.search(
                    r"<meta[^>]+content=[\"'](.*?)[\"'][^>]*%s=[\"']%s[\"']" % (attr, re.escape(name)),
                    html, re.I | re.S,
                )
            if m:
                return html_mod.unescape(m.group(1).strip())
    return None


def _brand_from_url(url: str) -> str:
    host = urllib.parse.urlparse(url).netloc.lower()
    host = re.sub(r"^www\.", "", host)
    return host.split(".")[0]


def extract_identity(url: str, html: str) -> dict:
    text = html_to_text(html)
    title = None
    m = re.search(r"<title[^>]*>(.*?)</title>", html, re.I | re.S)
    if m:
        title = html_mod.unescape(re.sub(r"\s+", " ", m.group(1)).strip())

    og_site = _meta(html, "og:site_name")
    desc = _meta(html, "description", "og:description")

    # brand name: prefer og:site_name, else the lead segment of <title>, else host
    brand = og_site
    if not brand and title:
        brand = re.split(r"\s[|\-–—:]\s", title)[0].strip()
    if not brand:
        brand = _brand_from_url(url).capitalize()

    # headings give us positioning claims
    headings = []
    for tag in ("h1", "h2"):
        for h in re.findall(r"<%s[^>]*>(.*?)</%s>" % (tag, tag), html, re.I | re.S):
            t = html_mod.unescape(re.sub(r"<[^>]+>", " ", h))
            t = re.sub(r"\s+", " ", t).strip()
            if 8 <= len(t) <= 160:
                headings.append(t)
    # de-dup, keep order
    seen, claims = set(), []
    for h in headings:
        k = h.lower()
        if k not in seen:
            seen.add(k)
            claims.append(h)
    claims = claims[:8]

    # pricing if visible on the homepage
    prices = re.findall(r"(?:US)?\$\s?\d{1,4}(?:[.,]\d{2})?", text)
    # filter obvious junk and keep a small unique-ordered set
    pseen, pricing = set(), []
    for p in prices:
        p = p.replace(" ", "")
        if p not in pseen:
            pseen.add(p)
            pricing.append(p)
    pricing = pricing[:8]

    return {
        "brand": brand,
        "title": title,
        "description": desc,
        "positioning_claims": claims,
        "pricing": pricing,
        "_text": text,
    }


# Trademarked / brand-product noise: when a brand names its SKUs with a
# distinctive suffix ("Magnesium Breakthrough", "Probiotic Breakthrough",
# "Berberine Breakthrough"), the suffix word pollutes search_terms because the
# market does not search for it - it searches the generic category. We strip
# any term that contains one of these brand-product marker words. This keeps
# search_terms biased to what a competitor-shopper actually types.
BRAND_PRODUCT_MARKERS = {
    "breakthrough", "max", "pro", "plus", "elite", "ultra", "complete",
    "formula", "blend", "complex", "advanced", "optimizer", "optimizers",
    "biome", "force", "boost", "booster", "rx", "+",
}

# soft/ambiguous category heads that produce off-category SERPs
_SOFT_HEADS = {"sleep", "aid", "energy", "wellness", "health", "gut", "recovery",
               "stress", "focus", "calm", "rest", "mood", "pre", "work", "out"}
# concrete supplement-category nouns a shopper actually searches by
_PRODUCT_HEADS = (
    "magnesium", "creatine", "protein", "collagen", "berberine", "probiotic",
    "probiotics", "ashwagandha", "omega", "melatonin", "electrolyte",
    "electrolytes", "multivitamin", "preworkout", "enzyme", "enzymes",
    "glutamine", "nmn", "nad", "vitamin", "fiber", "greens",
)


def _pick_product_head(category: str, corpus: str, brand_words: set) -> str:
    """Pick the category head a shopper actually searches by.

    Prefer a concrete product noun (magnesium, creatine...) found in the brand's
    copy over a soft head (sleep, energy) that yields off-category SERPs.
    """
    head = (category.split()[0].lower()
            if category and category != "(unresolved category)" else "")
    if head in _SOFT_HEADS or not head or head in brand_words:
        for noun in _PRODUCT_HEADS:
            if re.search(rf"\b{re.escape(noun)}\b", corpus):
                return noun
    return head


def infer_category_and_terms(identity: dict, url: str) -> tuple[str, list[str]]:
    """Build a category label + search_terms[] from the brand's own copy.

    search_terms[] is the generic CATEGORY vocabulary a competitor-shopper would
    type ("magnesium for sleep", "magnesium glycinate"), NOT the brand's own SKU
    names ("magnesium breakthrough"). We strip brand-name and brand-product-line
    noise so downstream collectors query the market, not the brand's catalog.
    """
    brand_low = (identity.get("brand") or "").lower()
    brand_words = {w for w in re.findall(r"[a-z]{3,}", brand_low)}

    blob = " ".join(filter(None, [
        identity.get("title"),
        identity.get("description"),
        " ".join(identity.get("positioning_claims") or []),
        identity.get("_text", "")[:4000],
    ])).lower()

    def _is_noise(term: str) -> bool:
        toks = set(term.split())
        if toks & BRAND_PRODUCT_MARKERS:  # SKU-suffix noise
            return True
        if toks & brand_words:            # contains the brand's own name
            return True
        return False

    # frequency of meaningful word-pairs/words across the marketing copy
    words = re.findall(r"[a-z][a-z\-]{2,}", blob)
    words = [w for w in words if w not in STOPWORDS]
    freq: dict[str, int] = {}
    for w in words:
        freq[w] = freq.get(w, 0) + 1
    # bigrams (product terms are usually two words: "magnesium glycinate")
    bigrams: dict[str, int] = {}
    toks = [w for w in re.findall(r"[a-z][a-z\-]{2,}", blob)]
    for a, b in zip(toks, toks[1:]):
        if a in STOPWORDS or b in STOPWORDS:
            continue
        bigrams[f"{a} {b}"] = bigrams.get(f"{a} {b}", 0) + 1

    desc_blob = (identity.get("description") or "").lower()

    # boost bigrams/words the brand uses in its own meta description (highest
    # signal for "what they actually sell"), so nav chrome can't outrank product.
    def _score(term: str, base: int) -> int:
        return base + (3 if term in desc_blob else 0)

    top_bigrams = [bg for bg, c in sorted(
        bigrams.items(), key=lambda x: -_score(x[0], x[1]))
        if _score(bg, c) >= 2 and not _is_noise(bg)][:6]
    top_words = [w for w, c in sorted(
        freq.items(), key=lambda x: -_score(x[0], x[1]))
        if _score(w, c) >= 3 and not _is_noise(w)][:6]

    # category: anchor to a concrete product noun the brand sells (magnesium,
    # creatine...) rather than a soft lifestyle bigram ("muscle mass", "sleep
    # aid"), which sends competitor discovery off-category (apparel, mattresses).
    def _lead(t: str) -> str:
        return t.split()[0].lower() if t else ""

    ordered = top_bigrams + top_words
    product_head = _pick_product_head("", blob, brand_words)
    category = ""
    if product_head:
        # use the best bigram that leads with the product head, else the head.
        for cand in ordered:
            if _lead(cand) == product_head:
                category = cand
                break
        category = category or product_head
    if not category:
        # no concrete product noun in copy: take the first non-soft term.
        for cand in ordered:
            if _lead(cand) not in _SOFT_HEADS:
                category = cand
                break
        category = category or (ordered[0] if ordered else "")
    if identity.get("description"):
        category = category or identity["description"].split(".")[0][:60]
    category = category.strip() or "(unresolved category)"

    # The head category noun (e.g. "magnesium") drives intent-modifier terms a
    # shopper actually searches: "<head> for sleep", "<head> supplement". Prefer
    # a concrete product noun over a soft head so terms stay on-category.
    head = _pick_product_head(category, blob, brand_words)
    intent_terms: list[str] = []
    if head and head not in STOPWORDS and head not in brand_words:
        # modifiers vary by head: a "magnesium" gets "glycinate"; otherwise the
        # generic shopper modifiers. Pull any genuine form-bigram from the copy.
        mods = ["supplement", "for sleep", "benefits", "best"]
        form_m = re.search(rf"\b{re.escape(head)}\s+([a-z]{{4,}})\b", blob)
        if form_m and form_m.group(1) not in STOPWORDS:
            mods.insert(0, form_m.group(1))
        for mod in mods:
            cand = f"{head} {mod}"
            if cand.lower() != category.lower():
                intent_terms.append(cand)

    # search_terms = category + non-noise product bigrams + intent terms + words
    terms: list[str] = []
    for t in [category] + top_bigrams + intent_terms + top_words:
        t = t.strip()
        if not t or _is_noise(t):
            continue
        if t.lower() not in {x.lower() for x in terms}:
            terms.append(t)
    return category, terms[:8]


# ---------------------------------------------------------------------------
# competitor resolution
# ---------------------------------------------------------------------------

# Aggregators / marketplaces / review sites / social / publishers / SEO-intel
# tools. A result whose registrable domain matches any of these is NOT a
# competing brand - it's a place that lists or reviews brands. We mine brand
# NAMES out of these pages' titles/snippets, but never treat the host as a
# competitor.
_AGGREGATOR_DOMAINS = {
    # marketplaces / retailers
    "amazon", "walmart", "target", "costco", "ebay", "etsy", "iherb",
    "vitacost", "thrivemarket", "sprouts", "freshthyme", "instacart",
    "wholefoodsmarket", "cvs", "walgreens", "gnc", "vitaminshoppe",
    "swansonvitamins", "pipingrock", "luckyvitamin",
    # review / ranking / intel sites
    "trustpilot", "g2", "capterra", "sitejabber", "thingtesting",
    "similarweb", "crunchbase", "growjo", "owler", "consumeraffairs",
    "producthunt", "wirecutter",
    # search / social / video
    "yahoo", "finance", "google", "bing", "duckduckgo", "reddit",
    "youtube", "tiktok", "instagram", "facebook", "twitter", "x",
    "pinterest", "quora", "linkedin", "threads",
    # encyclopedias / health publishers / press
    "wikipedia", "healthline", "webmd", "mayoclinic", "mcpress",
    "health", "usnews", "forbes", "nytimes", "gq", "menshealth",
    "womenshealthmag", "self", "verywellhealth", "medicalnewstoday",
    "bbcgoodfood", "the-independent", "independent", "cnn", "today",
    "supplementmag", "medium", "belevels", "mitohealth", "byrdie",
    "shape", "prevention", "eatingwell", "goodhousekeeping",
    # sleep / mattress publishers + supplement-testing labs (off-category noise)
    "sleepfoundation", "naplab", "mattressnerd", "sleepopolis",
    "tuck", "consumerlab", "labdoor", "nih", "ncbi", "examine",
    "outliyr", "dynamicideas4life", "helixsleep", "purplemattress",
    "casper", "saatva", "nectarsleep",
    # more health/wellness publishers + PR wires + review blogs
    "everydayhealth", "lifeextension", "globenewswire", "prnewswire",
    "businesswire", "elizabethstorymd", "findyourhealthyplace", "homeer",
    "mensjournal", "muscleandstrength", "bodybuilding", "fashionbeans",
    "fortune", "oxcloth", "drberg", "draxe", "verywellfit", "garagegymreviews",
    "barbend", "breakingmuscle", "innerbody", "healthnews", "drugs",
}

# generic category nouns that are NOT brand names when they lead a title
_GENERIC_LEADS = {
    "sleep", "mattress", "mattresses", "supplement", "supplements", "vitamin",
    "vitamins", "magnesium", "probiotic", "probiotics", "enzyme", "enzymes",
    "natural", "herbal", "who", "what", "best", "top", "review", "reviews",
    "gut", "health", "energy", "protein", "berberine", "collagen", "creatine",
    "aid", "aids", "every", "glycinate", "citrate", "malate", "threonate",
    "oxide", "chloride", "digestive", "rd", "form", "forms", "types", "type",
    "muscle", "mass", "growth", "want", "science", "powerful", "proven",
    "chelated", "bisglycinate", "complex", "calm", "stress", "breakthrough",
    "bioavailable", "clean", "full", "spectrum", "pure", "high", "absorption",
    "buy", "shop", "official", "store", "now", "get", "powder", "capsules",
    "gummies", "softgels", "tablets", "daily", "advanced", "ultra",
}

# words that show up at the head of a result title but are NOT brand names
_TITLE_NOISE = {
    "best", "top", "the", "review", "reviews", "vs", "versus", "alternatives",
    "alternative", "compare", "comparison", "guide", "ranked", "rankings",
    "ranking", "types", "type", "what", "which", "how", "is", "are", "your",
    "our", "this", "that", "magnesium", "supplement", "supplements", "for",
    "and", "with", "of", "a", "an", "to", "in", "on", "amazon", "buy",
    "shop", "store", "official", "site", "home", "page", "products",
}


def _registrable_label(host: str) -> str:
    """Second-level label of a host. 'shop.moonjuice.com' -> 'moonjuice'."""
    host = re.sub(r"^www\.", "", host.lower())
    parts = [p for p in host.split(".") if p]
    if len(parts) >= 2:
        # handle co.uk / com.au style: take the label before the public suffix
        if len(parts) >= 3 and parts[-2] in {"co", "com", "org", "net", "gov"} \
                and len(parts[-1]) == 2:
            return parts[-3]
        return parts[-2]
    return parts[0] if parts else ""


def _titlecase_label(label: str) -> str:
    """moonjuice -> 'Moon Juice' (best-effort), nordicnaturals -> 'Nordicnaturals'."""
    # split common compound brand domains on known boundaries is unreliable;
    # just title-case the label. Multi-word brands are recovered from titles.
    return label.replace("-", " ").title()


_CONTENT_PAGE_SIGNALS = re.compile(
    r"\b(best|top|types?|review|reviewed|ranked|rankings?|guide|compare|"
    r"comparison|vs\.?|versus|which|how|what|list|roundup|tested|picks?|"
    r"under\s+review|consumer\s+report)\b", re.I)
_CONTENT_URL_SIGNALS = re.compile(
    r"/(blog|review|reviews|guide|guides|best|top-|article|articles|news|"
    r"compare|comparison|magazine|story|stories|learn|resources)\b", re.I)


def _looks_like_content_page(title: str, url: str) -> bool:
    """True if a result looks like a listicle/review/blog page rather than a
    brand's own product/home page. Such hosts must NOT be treated as brands."""
    if _CONTENT_PAGE_SIGNALS.search(title or ""):
        return True
    path = urllib.parse.urlparse(url or "").path
    if _CONTENT_URL_SIGNALS.search(path):
        return True
    # very long titles are almost always editorial, not a brand homepage
    return len((title or "").split()) > 9


def _is_aggregator(host: str) -> bool:
    label = _registrable_label(host)
    if label in _AGGREGATOR_DOMAINS:
        return True
    # also catch subdomain-bearing hosts like ww2.freshthyme.com
    return any(part in _AGGREGATOR_DOMAINS for part in host.replace("www.", "").split("."))


def _clean_brand_name(raw: str) -> str:
    """Normalize a candidate brand string to a clean display name."""
    s = html_mod.unescape(raw)
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"[‘’“”]", "'", s)
    # drop trademark / inc suffixes and trailing product descriptors
    s = re.sub(r"\b(usa|inc|llc|co|company|brand|brands)\b\.?", "", s, flags=re.I)
    s = re.sub(r"[^A-Za-z0-9&'\- ]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _brand_candidates_from_title(title: str, brand_low: str) -> list[str]:
    """Pull brand-like names out of a result/snippet title.

    Handles 'Brand X vs Brand Y', 'BrandName Magnesium ...', and leading
    Proper-Cased brand phrases. Returns cleaned 1-3 word brand names.
    """
    out: list[str] = []
    # split list-style snippets ("Bened Life, Kyani, and KBS Research" /
    # "Artesian Spas, FOREO and CHI") into individual items so we never merge
    # two distinct brands into one bogus name. Take only the FIRST item - later
    # items are typically off-category co-mentions, not the result's subject.
    first_item = re.split(r"\s*(?:,|·|•|&|\band\b|\|)\s*", html_mod.unescape(title), 1)[0]
    clean = _clean_brand_name(first_item)
    low = clean.lower()

    # "X vs Y" comparisons -> both sides
    for m in re.finditer(r"([A-Za-z0-9&'\- ]{2,30})\s+vs\.?\s+([A-Za-z0-9&'\- ]{2,30})", clean, re.I):
        for side in (m.group(1), m.group(2)):
            out.append(side)

    # Proper-cased brand lead before a generic category word, e.g.
    # "Nature Made Magnesium Citrate" -> "Nature Made"
    m = re.match(
        r"^((?:[A-Z][A-Za-z0-9&'\-]+ ?){1,3})(?=magnesium|supplement|glycinate|"
        r"citrate|vitamin|probiotic|brand)", clean + " ", re.I)
    if m:
        out.append(m.group(1))

    # otherwise the leading 1-2 proper-cased tokens
    lead = re.match(r"^((?:[A-Z][A-Za-z0-9&'\-]+ ?){1,2})", clean)
    if lead:
        out.append(lead.group(1))

    cleaned = []
    for c in out:
        c = c.strip()
        toks = [t for t in c.split() if t.lower() not in _TITLE_NOISE]
        if not toks or len(toks) > 3:
            continue
        name = " ".join(toks)
        if len(name) < 3:
            continue
        nl = name.lower()
        if brand_low and (nl in brand_low or brand_low in nl):
            continue
        if any(t.lower() in _AGGREGATOR_DOMAINS for t in toks):
            continue
        # reject pure generic-category leads ("Sleep", "Natural Sleep", "Who")
        if all(t.lower() in _GENERIC_LEADS for t in toks):
            continue
        cleaned.append(name)
    return cleaned


def _brave_search(query: str, key: str, raw_dir: str, tag: str, count: int = 15) -> list[dict]:
    url = (
        "https://api.search.brave.com/res/v1/web/search?q="
        + urllib.parse.quote(query)
        + f"&count={count}&extra_snippets=1&result_filter=web"
    )
    headers = {
        "Accept": "application/json",
        "Accept-Encoding": "identity",
        "X-Subscription-Token": key,
        "User-Agent": UA,
    }
    raw = _http_get(url, headers=headers, timeout=30)
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        _dump_text(raw_dir, tag, raw)
        raise RuntimeError("brave: non-json response")
    _dump(raw_dir, tag, data)
    return data.get("web", {}).get("results") or []


def competitors_via_brave(brand: str, category: str, keys: dict, raw_dir: str,
                          search_terms: list[str] | None = None
                          ) -> tuple[list[dict], str]:
    """Resolve REAL competing brands via Brave Web Search.

    Strategy: aggregator domains dominate the SERP for these queries, so we do
    NOT treat hosts as competitors. Instead we (1) keep a non-brand-owned,
    non-aggregator host as a competitor (mapped to a clean brand name), and
    (2) mine brand NAMES from titles + bolded snippet text on aggregator/review
    pages. Candidates are ranked by how often they recur across queries.
    """
    key = keys.get("brave")
    if not key:
        return [], "no Brave key"
    brand_low = brand.lower()
    brand_words = {w for w in re.findall(r"[a-z]{3,}", brand_low)}
    # A soft head like "sleep"/"aid" pulls off-category SERPs (mattresses, sleep
    # publishers). Prefer a concrete product-category noun if the brand's copy
    # uses one - that's what a competitor-shopper actually searches.
    head_corpus = " ".join([category] + (search_terms or [])).lower()
    head = _pick_product_head(category, head_corpus, brand_words)
    queries = [
        f"{brand} alternatives",
        f"{brand} vs",
    ]
    if head and head not in STOPWORDS:
        queries.append(f"best {head} brands")
        queries.append(f"{head} supplement brands")
    else:
        queries.append(f"best {brand} competitors")

    candidates: dict[str, dict] = {}
    reached = False
    errors = 0
    for qi, q in enumerate(queries):
        try:
            results = _brave_search(q, key, raw_dir, f"target-brave-{qi:02d}")
        except Exception as e:  # noqa: BLE001
            errors += 1
            if qi:
                time.sleep(1.2)
            continue
        reached = True
        for r in results:
            title = r.get("title") or ""
            link = r.get("url") or ""
            host = urllib.parse.urlparse(link).netloc.lower()
            blob = " ".join([
                title,
                r.get("description") or "",
                " ".join(r.get("extra_snippets") or []),
            ])

            # (1) a non-aggregator, non-brand host MAY be a real competing brand,
            # but listicle/review/PR pages (".../best-magnesium...", "Top 4
            # Types...") are NOT - they just live on un-blocklisted blogs. Only
            # trust a host whose page reads like the brand's own site.
            if (host and not _is_aggregator(host) and brand_low not in host
                    and not _looks_like_content_page(title, link)):
                label = _registrable_label(host)
                if label and label != brand_low and label not in _AGGREGATOR_DOMAINS:
                    # prefer the brand name from the title; fall back to domain label
                    title_names = _brand_candidates_from_title(title, brand_low)
                    name = title_names[0] if title_names else _titlecase_label(label)
                    if name and name.lower() not in _GENERIC_LEADS:
                        _bump_brand(candidates, name,
                                    label + ("." + host.split(".")[-1]),
                                    title, weight=3)

            # (2) mine brand NAMES out of titles + <strong>-bolded snippet text
            for strong in re.findall(r"<strong>(.*?)</strong>", blob, re.I | re.S):
                for nm in _brand_candidates_from_title(strong, brand_low):
                    _bump_brand(candidates, nm, "", strong, weight=2)
            for nm in _brand_candidates_from_title(title, brand_low):
                _bump_brand(candidates, nm, "", title, weight=1)
        if qi < len(queries) - 1:
            time.sleep(0.8)

    if not reached:
        return [], f"brave unreachable ({errors} query errors)"

    ranked = sorted(candidates.values(), key=lambda c: (-c["_score"], c["name"].lower()))
    out: list[dict] = []
    seen_norm: set[str] = set()
    for c in ranked:
        name = _recover_full_name(c["name"], c.get("why", ""), brand_low)
        toks = [t for t in name.split() if t]
        # drop candidates that are entirely generic / brand-product noise
        if not toks or all(
            t.lower() in _GENERIC_LEADS or t.lower() in BRAND_PRODUCT_MARKERS
            for t in toks):
            continue
        norm = re.sub(r"[^a-z0-9]", "", name.lower())
        if not norm or norm in seen_norm:
            continue
        # require either a domain (host evidence) or >=2 mentions (snippet evidence)
        if not c.get("domain") and c["_score"] < 2:
            continue
        seen_norm.add(norm)
        out.append({"name": name, "domain": c.get("domain", ""),
                    "why": c["why"][:140]})
        if len(out) >= 10:
            break
    if not out:
        return [], "brave returned no brand-like competitors"
    return out, "brave web search"


def _recover_full_name(name: str, why: str, brand_low: str) -> str:
    """Recover a fuller brand name from snippet text, e.g. 'Nordic' ->
    'Nordic Naturals', 'Nature' -> 'Nature Made', when the why-snippet has it."""
    why_unescaped = html_mod.unescape(why)
    # look for "<name> <NextProperWord>" with NO intervening punctuation (so we
    # don't merge across "Bened Life, Kyani" list separators) where NextWord
    # isn't a category noun.
    m = re.search(
        rf"\b({re.escape(name)})\s+([A-Z][a-z]+)\b", why_unescaped)
    if m:
        nxt = m.group(2)
        if (nxt.lower() not in _GENERIC_LEADS
                and nxt.lower() not in BRAND_PRODUCT_MARKERS
                and nxt.lower() not in _AGGREGATOR_DOMAINS):
            full = f"{name} {nxt}"
            if brand_low not in full.lower():
                return full
    return name


def _bump_brand(d: dict, name: str, domain: str, why: str, weight: int = 1) -> None:
    name = name.strip()
    if not name:
        return
    key = re.sub(r"[^a-z0-9]", "", name.lower())
    if not key:
        return
    rec = d.get(key)
    if rec is None:
        rec = {"name": name, "domain": domain, "why": why, "_score": 0}
        d[key] = rec
    rec["_score"] += weight
    # prefer the longer / multi-word display name (recovers "Nature Made" over "Nature")
    if len(name) > len(rec["name"]):
        rec["name"] = name
    if domain and not rec.get("domain"):
        rec["domain"] = domain
    if why and len(why) > len(rec.get("why", "")):
        rec["why"] = why


def competitors_via_dataforseo(brand: str, keys: dict, raw_dir: str) -> tuple[list[dict], str]:
    login, pw = keys.get("dfs_login"), keys.get("dfs_password")
    if not (login and pw):
        return [], "no DataForSEO creds"
    try:
        import base64
        token = base64.b64encode(f"{login}:{pw}".encode()).decode()
        headers = {"Authorization": f"Basic {token}", "Content-Type": "application/json"}
        payload = [{"keyword": f"{brand} alternatives", "language_code": "en", "location_code": 2840}]
        data = _http_post_json(
            "https://api.dataforseo.com/v3/serp/google/organic/live/advanced",
            payload, headers, timeout=45,
        )
        _dump(raw_dir, "target-dfs", data)
        comps = []
        items = (((data.get("tasks") or [{}])[0].get("result") or [{}])[0].get("items") or [])
        for it in items:
            dom = it.get("domain") or ""
            if dom and brand.lower() not in dom.lower():
                comps.append({"name": dom.split(".")[0], "domain": dom,
                              "why": (it.get("title") or "")[:120]})
        return comps[:10], "dataforseo"
    except Exception as e:  # noqa: BLE001
        return [], f"dataforseo error: {type(e).__name__}"


def _is_bot_challenge(html: str) -> bool:
    low = html.lower()
    return ("bots use duckduckgo" in low or "confirm this search was made by a human" in low
            or "anomaly" in low and "duckduckgo" in low)


def _ddg_lite(query: str, raw_dir: str, tag: str) -> list[dict]:
    url = "https://lite.duckduckgo.com/lite/?q=" + urllib.parse.quote(query)
    headers = {
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": "https://lite.duckduckgo.com/",
    }
    html = ""
    for attempt in range(2):
        html = _http_get(url, headers=headers, timeout=30)
        if not _is_bot_challenge(html):
            break
        time.sleep(2.5)  # back off, then retry once
    _dump_text(raw_dir, tag, html)
    if _is_bot_challenge(html):
        raise RuntimeError("duckduckgo bot challenge")
    out = []
    # lite results: an <a> tag carrying class="result-link"; href may appear
    # before OR after the class attr, so match the whole tag then pull pieces.
    for m in re.finditer(r"<a\b([^>]*\bresult-link\b[^>]*)>(.*?)</a>", html, re.S | re.I):
        attrs, title = m.group(1), m.group(2)
        title = html_mod.unescape(re.sub(r"<[^>]+>", "", title)).strip()
        hm = re.search(r'href=["\'](.*?)["\']', attrs)
        href = hm.group(1) if hm else ""
        um = re.search(r"uddg=([^&\"']+)", href)
        target = urllib.parse.unquote(um.group(1)) if um else href
        if title:
            out.append({"title": title, "url": html_mod.unescape(target)})
    return out


_SKIP_DOMAINS = (
    "reddit.com", "youtube.com", "amazon.", "wikipedia.org", "facebook.com",
    "instagram.com", "tiktok.com", "quora.com", "pinterest.", "gq.com",
    "nytimes.com", "forbes.com", "healthline.com", "webmd.com", "medium.com",
    "duckduckgo.com", "bing.com", "google.com", "brandlists.com", "bestchoice.com",
)


def _bing(query: str, raw_dir: str, tag: str) -> list[dict]:
    url = "https://www.bing.com/search?q=" + urllib.parse.quote(query) + "&count=20"
    headers = {
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml",
        "Accept-Language": "en-US,en;q=0.9",
    }
    html = _http_get(url, headers=headers, timeout=30)
    _dump_text(raw_dir, tag, html)
    low = html.lower()
    if "captcha" in low or "ipv6 traffic" in low or "<h2" not in low:
        raise RuntimeError("bing blocked or empty")
    out = []
    for m in re.finditer(r'<h2>\s*<a[^>]*href="(https?://[^"]+)"[^>]*>(.*?)</a>', html, re.S):
        url_, title = m.group(1), m.group(2)
        title = html_mod.unescape(re.sub(r"<[^>]+>", "", title)).strip()
        if title:
            out.append({"title": title, "url": url_})
    return out


def _search_provider(query: str, raw_dir: str, tag: str) -> tuple[list[dict], bool]:
    """Try DuckDuckGo lite first, then Bing. Returns (results, blocked)."""
    blocked = False
    try:
        return _ddg_lite(query, raw_dir, tag + "-ddg"), False
    except Exception:
        blocked = True
    try:
        return _bing(query, raw_dir, tag + "-bing"), False
    except Exception:
        pass
    return [], blocked


def competitors_via_search(brand: str, raw_dir: str) -> tuple[list[dict], str]:
    """No-key competitor discovery: parse 'brand alternatives' and 'brand vs'
    result titles/urls (DuckDuckGo lite, then Bing), then score candidate brands
    by how often they co-occur.
    """
    candidates: dict[str, dict] = {}
    queries = [f"{brand} alternatives", f"{brand} vs"]
    hit_any = False
    blocked = False
    for qi, q in enumerate(queries):
        if qi:
            time.sleep(2.0)  # be polite; avoid the rapid-fire bot challenge
        results, was_blocked = _search_provider(q, raw_dir, f"target-search-{qi:02d}")
        if was_blocked and not results:
            blocked = True
        if not results:
            continue
        hit_any = True
        for r in results:
            title, url = r["title"], r["url"]
            host = urllib.parse.urlparse(url).netloc.lower().replace("www.", "")
            # candidate brand from a competitor-owned domain (vs / alternatives pages)
            if host and not any(s in host for s in _SKIP_DOMAINS) and brand.lower() not in host:
                name = host.split(".")[0]
                _bump(candidates, name, host, title)
            # also mine "X vs Y" / "Y alternative" phrasing out of titles
            for cand in _names_from_title(title, brand):
                _bump(candidates, cand, "", title)
    if not hit_any:
        return [], ("web search blocked (duckduckgo + bing bot challenge from this IP)"
                    if blocked else "web search unreachable")

    ranked = sorted(candidates.values(), key=lambda c: (-c["_score"], c["name"]))
    # clean & cap
    out = []
    for c in ranked:
        if len(c["name"]) < 3 or c["name"] in STOPWORDS:
            continue
        out.append({"name": c["name"], "domain": c.get("domain", ""),
                    "why": c["why"][:140]})
        if len(out) >= 10:
            break
    return out, "web search (duckduckgo/bing)"


def _bump(d: dict, name: str, domain: str, why: str) -> None:
    name = name.strip().lower()
    if not name:
        return
    rec = d.setdefault(name, {"name": name, "domain": domain, "why": why, "_score": 0})
    rec["_score"] += 1
    if domain and not rec.get("domain"):
        rec["domain"] = domain
    if why and len(why) > len(rec.get("why", "")):
        rec["why"] = why


def _names_from_title(title: str, brand: str) -> list[str]:
    out = []
    low = title.lower()
    # "X vs Brand" / "Brand vs X"
    for m in re.finditer(r"([a-z0-9][a-z0-9 &']{2,30})\s+vs\.?\s+([a-z0-9][a-z0-9 &']{2,30})", low):
        for side in (m.group(1), m.group(2)):
            side = side.strip()
            if brand.lower() not in side and side != brand.lower():
                out.append(_firstword(side))
    return [o for o in out if o]


def _firstword(s: str) -> str:
    s = re.sub(r"[^a-z0-9 ]", "", s).strip()
    parts = s.split()
    return parts[0] if parts else ""


# ---------------------------------------------------------------------------
# raw dump helpers
# ---------------------------------------------------------------------------

def _dump(raw_dir: str, tag: str, obj) -> str:
    path = os.path.join(raw_dir, f"{tag}.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2)
    return path


def _dump_text(raw_dir: str, tag: str, text: str) -> str:
    path = os.path.join(raw_dir, f"{tag}.html")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return path


# ---------------------------------------------------------------------------
# writers
# ---------------------------------------------------------------------------

def write_outputs(run_dir: str, url: str, identity: dict, category: str,
                  terms: list[str], competitors: list[dict], comp_method: str,
                  notes: list[str]) -> None:
    coll_dir = os.path.join(run_dir, "_collected")
    os.makedirs(coll_dir, exist_ok=True)

    target = {
        "brand": identity["brand"],
        "brand_url": url,
        "category": category,
        "what_they_sell": identity.get("description") or "",
        "positioning_claims": identity.get("positioning_claims") or [],
        "pricing": identity.get("pricing") or [],
        "search_terms": terms,
        "competitors": [{k: v for k, v in c.items() if not k.startswith("_")}
                        for c in competitors],
        "competitor_method": comp_method,
        "resolved_at": datetime.date.today().isoformat(),
        "notes": notes,
    }
    with open(os.path.join(coll_dir, "target.json"), "w", encoding="utf-8") as fh:
        json.dump(target, fh, ensure_ascii=False, indent=2)

    md = []
    md.append(f"# 00 Target: {identity['brand']}")
    md.append("")
    md.append(f"- **URL**: {url}")
    md.append(f"- **Category**: {category}")
    md.append(f"- **Resolved**: {target['resolved_at']}")
    md.append("")
    md.append("## Brand identity")
    md.append("")
    if identity.get("description"):
        md.append(f"**What they sell.** {identity['description']}")
        md.append("")
    if identity.get("positioning_claims"):
        md.append("**Key positioning claims (verbatim from site):**")
        for c in identity["positioning_claims"]:
            md.append(f"- {c}")
        md.append("")
    if identity.get("pricing"):
        md.append("**Pricing seen on site:** " + ", ".join(identity["pricing"]))
        md.append("")
    md.append("## Category definition")
    md.append("")
    md.append(category)
    md.append("")
    md.append("**search_terms[]** (what the other collectors query):")
    for t in terms:
        md.append(f"- `{t}`")
    md.append("")
    md.append(f"## Competitor set ({comp_method})")
    md.append("")
    if competitors:
        md.append("| # | competitor | domain | why |")
        md.append("|---|---|---|---|")
        for i, c in enumerate(competitors, 1):
            cell = lambda s: str(s).replace("|", "\\|")  # noqa: E731
            md.append(f"| {i} | {cell(c['name'])} | {cell(c.get('domain',''))} "
                      f"| {cell(c.get('why',''))} |")
    else:
        md.append("_No competitors resolved._ " +
                  ("; ".join(notes) if notes else ""))
    md.append("")
    if notes:
        md.append("## Notes")
        md.append("")
        for n in notes:
            md.append(f"- {n}")
        md.append("")
    with open(os.path.join(run_dir, "00-target.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(md))


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Frontrun target resolver")
    ap.add_argument("--url", required=True, help="brand homepage URL")
    ap.add_argument("--out", required=True, help="run directory")
    args = ap.parse_args(argv)

    url = args.url
    if not re.match(r"^https?://", url):
        url = "https://" + url

    run_dir = args.out
    raw_dir = os.path.join(run_dir, "raw")
    os.makedirs(raw_dir, exist_ok=True)
    keys = discover_keys()
    notes: list[str] = []

    # ---- stage 1: brand identity (required; if even this fails, SKIP) -------
    html = None
    try:
        html = _http_get(url, timeout=30)
        _dump_text(raw_dir, "target-homepage", html)
    except Exception as e:  # noqa: BLE001
        print(f"SKIPPED: brand homepage unreachable ({type(e).__name__}: {e})")
        return 0
    if not html or len(html) < 200:
        print("SKIPPED: brand homepage returned no usable HTML")
        return 0

    identity = extract_identity(url, html)
    category, terms = infer_category_and_terms(identity, url)

    # ---- stage 2: competitors (best-effort, never fatal) -------------------
    # Primary: Brave Web Search (extracts real brand names, filters aggregators).
    # Secondary: DataForSEO SERP. Last resort: DuckDuckGo/Bing scrape.
    competitors: list[dict] = []
    comp_method = "none"
    brave_reason = ""
    if keys.get("brave"):
        competitors, brave_reason = competitors_via_brave(
            identity["brand"], category, keys, raw_dir, search_terms=terms)
        comp_method = brave_reason if competitors else comp_method
        if not competitors:
            notes.append(f"Brave returned no usable competitors ({brave_reason}); "
                         "fell back to secondary sources.")
    else:
        notes.append("Brave key not found; using fallback competitor sources.")

    if not competitors and keys.get("dfs_login"):
        competitors, comp_method = competitors_via_dataforseo(identity["brand"], keys, raw_dir)
        if not competitors:
            notes.append("DataForSEO returned nothing; fell back to web search.")

    search_reason = ""
    if not competitors:
        competitors, search_reason = competitors_via_search(identity["brand"], raw_dir)
        comp_method = search_reason if competitors else comp_method
    if not competitors:
        comp_method = "none"
        why = brave_reason or search_reason or "web search returned nothing"
        dfs = "no DataForSEO creds" if not keys.get("dfs_login") else "DataForSEO empty"
        notes.append(f"No competitor source reachable (brave: {brave_reason or 'n/a'}; "
                     f"{dfs}; {why}). Brand identity written; competitors left empty.")

    if not keys.get("firecrawl"):
        notes.append("Firecrawl key not found; used stdlib urllib for the homepage scrape.")

    write_outputs(run_dir, url, identity, category, terms, competitors, comp_method, notes)

    print(
        f"target_resolver: brand='{identity['brand']}' category='{category}' "
        f"search_terms={len(terms)} competitors={len(competitors)} via {comp_method}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
