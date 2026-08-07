# sources/news.py
"""
Fetches top world-affairs stories, prioritising:
  1. GNews API (category=world + India-angle query) — when quota is available.
  2. RSS fallback — free, no API key, no quota. Used automatically when GNews
     returns 429 / empty. Parses feeds from Reuters, BBC, The Hindu, and
     Google News RSS (no auth required, standard Atom/RSS XML).

Stories are deduplicated by title and merged, then truncated to `count`.
Right/left perspective fields are intentionally left empty here — Gemini fills
them in llm.py using the raw article content as context.
"""
import ssl
import xml.etree.ElementTree as ET
import truststore
import httpx
from typing import TypedDict

_SSL_CTX = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)


class RawStory(TypedDict):
    title: str
    description: str
    url: str
    source: str
    published_at: str


class DualPerspectiveStory(TypedDict):
    """Top story enriched with metadata for dual-perspective LLM prompting."""
    title: str
    description: str
    url: str
    source: str
    published_at: str
    right_headline: str
    right_source: str
    left_headline: str
    left_source: str


# Search query that surfaces stories with a clear India dimension
_INDIA_ANGLE_QUERY = (
    "India OR Modi OR Indian economy OR India trade OR India China "
    "OR India US OR India Pakistan OR India Russia "
    "OR India diplomacy OR India climate OR India border "
    "OR India BRICS OR India UN OR India defence"
)

# ---------------------------------------------------------------------------
# RSS feed catalogue — all free, no API key required
# Ordered by preference: most reliable / broadest coverage first.
# Each entry: (source_label, feed_url)
# ---------------------------------------------------------------------------
_WORLD_RSS_FEEDS = [
    # AP News — highly reliable from GCP, no geo-blocking, clean RSS 2.0
    ("AP News", "https://rsshub.app/apnews/topics/apf-intlnews"),
    # DW (Deutsche Welle) — GCP-friendly, strong India/Asia coverage
    ("DW World", "https://rss.dw.com/rdf/rss-en-world"),
    # Reuters — HTTPS, now works with ca-certificates in Docker
    ("Reuters", "https://feeds.reuters.com/reuters/worldNews"),
    # BBC News — reliable once SSL certs are present
    ("BBC News", "https://feeds.bbci.co.uk/news/world/rss.xml"),
    # Al Jazeera — good geopolitics coverage
    ("Al Jazeera", "https://www.aljazeera.com/xml/rss/all.xml"),
    # NPR World — clean RSS, no GCP restrictions
    ("NPR World", "https://feeds.npr.org/1004/rss.xml"),
]

_INDIA_RSS_FEEDS = [
    # PIB India — Government of India press releases, no geo-blocking, always up
    ("PIB India", "https://pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=3"),
    # NDTV India — reliable RSS feed
    ("NDTV India", "https://feeds.feedburner.com/ndtvnews-india-news"),
    # The Hindu — strong UPSC-relevant national coverage
    ("The Hindu", "https://www.thehindu.com/news/national/feeder/default.rss"),
    # Indian Express — GCP-friendly
    ("Indian Express", "https://indianexpress.com/section/india/feed/"),
    # Times of India — fallback
    ("Times of India", "https://timesofindia.indiatimes.com/rssfeeds/296589292.cms"),
]

# Keywords that signal a geopolitically significant story (score +points each)
_SIGNIFICANCE_KEYWORDS = {
    # High value (+3)
    'war': 3, 'conflict': 3, 'invasion': 3, 'ceasefire': 3, 'sanctions': 3,
    'nuclear': 3, 'missile': 3, 'coup': 3, 'crisis': 3, 'climate': 3,
    'summit': 3, 'treaty': 3, 'election': 3, 'referendum': 3,
    # Medium value (+2)
    'trade': 2, 'economy': 2, 'inflation': 2, 'recession': 2, 'gdp': 2,
    'diplomacy': 2, 'diplomatic': 2, 'bilateral': 2, 'multilateral': 2,
    'parliament': 2, 'government': 2, 'president': 2, 'minister': 2,
    'un ': 2, 'nato': 2, 'eu ': 2, 'g20': 2, 'g7': 2, 'brics': 2,
    'military': 2, 'defence': 2, 'security': 2, 'protest': 2, 'strike': 2,
    'india': 2, 'china': 2, 'russia': 2, 'us ': 2, 'ukraine': 2,
    # Low value (+1)
    'policy': 1, 'law': 1, 'court': 1, 'rights': 1, 'refugee': 1,
    'migration': 1, 'energy': 1, 'oil': 1, 'gas': 1, 'food': 1,
    'health': 1, 'pandemic': 1, 'earthquake': 1, 'flood': 1,
    # Negative signals (-3 each — soft news, not geopolitics)
    'ranking': -3, 'ranked': -3, 'top 100': -3, 'best cuisine': -3,
    'scholarship': -3, 'recipe': -3, 'celebrity': -3, 'viral': -3,
    'wedding': -3, 'death of': -3, 'found dead': -3, 'body found': -3,
    'murder': -2, 'crime': -2, 'arrest': -2,
}


def _score_article(article: dict) -> int:
    """Score an article's geopolitical significance. Higher = more relevant."""
    text = (article.get('title', '') + ' ' + article.get('description', '')).lower()
    score = 0
    for keyword, points in _SIGNIFICANCE_KEYWORDS.items():
        if keyword in text:
            score += points
    return score


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

async def fetch_top_stories(
    api_key: str,
    lang: str = "en",
    count: int = 5,
) -> list[DualPerspectiveStory]:
    """
    Fetch up to `count` world-affairs stories.

    Strategy:
      1. Try GNews API (Pass 1: category=world, Pass 2: India-angle query).
      2. If GNews returns nothing (rate-limited / quota exhausted), fall back
         to RSS feeds — no key required, no quota.
    """
    async with httpx.AsyncClient(timeout=15.0, verify=_SSL_CTX) as client:
        # ── Pass 1 & 2: GNews ──────────────────────────────────────
        world_arts: list[dict] = []
        india_arts: list[dict] = []

        if api_key:
            world_arts = await _fetch_gnews(
                client, api_key, lang=lang, max_results=count, category="world"
            )
            india_arts = await _fetch_gnews(
                client, api_key, lang=lang, max_results=count, query=_INDIA_ANGLE_QUERY
            )

        gnews_ok = bool(world_arts or india_arts)

        # ── Fallback: RSS ──────────────────────────────────────────
        if not gnews_ok:
            print("[news] GNews unavailable — switching to RSS fallback")
            world_arts = await _fetch_rss_pool(client, _WORLD_RSS_FEEDS, max_results=count + 2)
            india_arts = await _fetch_rss_pool(client, _INDIA_RSS_FEEDS, max_results=count)

        if not world_arts and not india_arts:
            print("[news] All sources exhausted — proceeding with Gemini-only generation")
            return []

    # Deduplicate: prefer India-angle articles; fill with world articles
    seen: set[str] = set()
    merged: list[dict] = []
    for art in india_arts + world_arts:
        key = _normalise_title(art["title"])
        if key not in seen:
            seen.add(key)
            merged.append(art)

    stories: list[DualPerspectiveStory] = []
    for art in merged[:count]:
        stories.append(DualPerspectiveStory(
            title=art["title"],
            description=art.get("description") or "",
            url=art.get("url", ""),
            source=art.get("source", ""),
            published_at=art.get("published_at", ""),
            right_headline="",
            right_source="Times of India",
            left_headline="",
            left_source="The Wire",
        ))
    return stories


# ---------------------------------------------------------------------------
# Legacy single-story helper (kept for backward compatibility)
# ---------------------------------------------------------------------------

async def fetch_top_story(api_key: str, lang: str = "en") -> DualPerspectiveStory:
    """Fetch the single top world headline (backward compat wrapper)."""
    stories = await fetch_top_stories(api_key, lang=lang, count=1)
    return stories[0]


# ---------------------------------------------------------------------------
# GNews helpers
# ---------------------------------------------------------------------------

async def _fetch_gnews(
    client: httpx.AsyncClient,
    api_key: str,
    lang: str = "en",
    max_results: int = 5,
    category: str | None = None,
    query: str | None = None,
) -> list[dict]:
    """Single GNews API call. Returns [] on any error (incl. 429)."""
    if query:
        endpoint = "https://gnews.io/api/v4/search"
        params = {
            "apikey": api_key,
            "lang": lang,
            "max": max_results,
            "q": query,
            "sortby": "publishedAt",
        }
    else:
        endpoint = "https://gnews.io/api/v4/top-headlines"
        params = {
            "apikey": api_key,
            "lang": lang,
            "max": max_results,
            "category": category or "world",
        }

    try:
        resp = await client.get(endpoint, params=params)
        resp.raise_for_status()
        return resp.json().get("articles", [])
    except Exception as exc:
        print(f"[news] GNews fetch failed ({endpoint}): {exc}")
        return []


# ---------------------------------------------------------------------------
# RSS helpers
# ---------------------------------------------------------------------------

async def _fetch_rss_pool(
    client: httpx.AsyncClient,
    feeds: list[tuple[str, str]],
    max_results: int = 5,
) -> list[dict]:
    """
    Try each RSS feed in order; return articles from the first one that
    yields results. Returns [] only if every feed fails.
    """
    for source_label, feed_url in feeds:
        try:
            resp = await client.get(feed_url, follow_redirects=True, timeout=12.0)
            resp.raise_for_status()
            articles = _parse_rss(resp.text, source_label)
            if articles:
                # Score and sort by geopolitical significance
                scored = sorted(articles, key=_score_article, reverse=True)
                # Only return articles with score >= 0 (filter out pure soft news)
                significant = [a for a in scored if _score_article(a) >= 0]
                result = significant[:max_results] if significant else scored[:max_results]
                print(f"[news] RSS fallback: got {len(articles)} articles from {source_label}, top {len(result)} after scoring")
                return result
        except Exception as exc:
            print(f"[news] RSS feed failed ({source_label}): {exc}")

    return []


def _parse_rss(xml_text: str, source_label: str) -> list[dict]:
    """
    Parse RSS 2.0 or Atom 1.0 XML and return a normalised list of article dicts
    compatible with the GNews article shape expected by the rest of the pipeline.
    """
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        print(f"[news] RSS XML parse error: {exc}")
        return []

    articles: list[dict] = []
    ns = {
        "atom": "http://www.w3.org/2005/Atom",
        "media": "http://search.yahoo.com/mrss/",
    }

    # ── RSS 2.0 format (<channel><item>…</item></channel>) ──────────
    channel = root.find("channel")
    if channel is not None:
        for item in channel.findall("item"):
            title = _text(item, "title")
            desc  = _text(item, "description") or _text(item, "summary") or ""
            link  = _text(item, "link") or _text(item, "guid") or ""
            pub   = _text(item, "pubDate") or _text(item, "published") or ""

            # Strip HTML tags from description (some feeds include markup)
            desc = _strip_html(desc)

            if title:
                articles.append({
                    "title":        title.strip(),
                    "description":  desc.strip()[:400],
                    "url":          link.strip(),
                    "source":       source_label,
                    "published_at": pub.strip(),
                    # Match GNews shape so rest of pipeline is unchanged
                    "publishedAt":  pub.strip(),
                })
        return articles

    # ── Atom 1.0 format (<feed><entry>…</entry></feed>) ─────────────
    if root.tag in ("{http://www.w3.org/2005/Atom}feed", "feed"):
        for entry in root.findall("{http://www.w3.org/2005/Atom}entry"):
            title = _text(entry, "{http://www.w3.org/2005/Atom}title")
            desc  = (_text(entry, "{http://www.w3.org/2005/Atom}summary") or
                     _text(entry, "{http://www.w3.org/2005/Atom}content") or "")
            pub   = (_text(entry, "{http://www.w3.org/2005/Atom}published") or
                     _text(entry, "{http://www.w3.org/2005/Atom}updated") or "")
            # Atom links are in <link href="..."> elements
            link_el = entry.find("{http://www.w3.org/2005/Atom}link")
            link = (link_el.get("href", "") if link_el is not None else "")

            desc = _strip_html(desc)

            if title:
                articles.append({
                    "title":        title.strip(),
                    "description":  desc.strip()[:400],
                    "url":          link.strip(),
                    "source":       source_label,
                    "published_at": pub.strip(),
                    "publishedAt":  pub.strip(),
                })
        return articles

    return []


def _text(el: ET.Element, tag: str) -> str:
    """Safe text extraction from an XML element."""
    child = el.find(tag)
    return (child.text or "").strip() if child is not None else ""


def _strip_html(text: str) -> str:
    """Remove HTML tags from a string using a simple regex-free approach."""
    import re
    return re.sub(r"<[^>]+>", "", text).strip()


def _normalise_title(title: str) -> str:
    """Lowercase + strip punctuation for dedup comparison."""
    return "".join(c for c in title.lower() if c.isalnum() or c.isspace()).strip()


def _extract_keywords(title: str, max_words: int = 4) -> str:
    """Extract key content words from a headline for search queries."""
    stop_words = {
        "a", "an", "the", "in", "on", "at", "to", "for", "of", "and",
        "or", "but", "is", "are", "was", "were", "be", "been", "being",
        "as", "by", "with", "it", "its", "this", "that", "from", "says",
        "say", "said", "after", "over", "into", "up", "down", "his", "her",
        "their", "has", "have", "had",
    }
    words = [w.strip('.,!?\'"') for w in title.split()]
    keywords = [w for w in words if w.lower() not in stop_words and len(w) > 2]
    return " ".join(keywords[:max_words])
