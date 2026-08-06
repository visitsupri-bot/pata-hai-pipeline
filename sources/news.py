# sources/news.py
"""
Fetches top world-affairs stories from GNews API, prioritising:
  1. Global headline stories (category=world) — geopolitically significant events.
  2. India-angle stories — global events with a direct India dimension
     (trade, diplomacy, conflict, climate, economy).

Stories are deduplicated by title and merged (India-angle stories first so they
rank higher in the rendered feed), then truncated to `count`.

Right/left perspective fields are intentionally left empty here — Gemini fills
them in llm.py using the raw article content as context.
"""
import ssl
import truststore
import httpx
from typing import TypedDict

_SSL_CTX = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)


class RawStory(TypedDict):
    title: str
    description: str
    url: str
    source: str          # e.g. "Reuters"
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


async def fetch_top_stories(
    api_key: str,
    lang: str = "en",
    count: int = 5,
) -> list[DualPerspectiveStory]:
    """
    Fetch up to `count` world-affairs stories in two passes:
      Pass 1 — GNews category=world  (globally significant events)
      Pass 2 — GNews q=India-angle   (stories with an India dimension)

    Stories are deduplicated by normalised title and merged, India-angle
    stories first so they appear earlier in the rendered feed.
    """
    async with httpx.AsyncClient(timeout=15.0, verify=_SSL_CTX) as client:
        # Pass 1: top world headlines
        world_arts = await _fetch_gnews(
            client, api_key, lang=lang, max_results=count, category="world"
        )
        # Pass 2: India-relevant global stories
        india_arts = await _fetch_gnews(
            client, api_key, lang=lang, max_results=count, query=_INDIA_ANGLE_QUERY
        )

    if not world_arts and not india_arts:
        print("[news] GNews returned no articles (rate-limited or unavailable) — proceeding with Gemini-only generation")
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
            url=art["url"],
            source=art["source"]["name"],
            published_at=art["publishedAt"],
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
# Internal helpers
# ---------------------------------------------------------------------------

async def _fetch_gnews(
    client: httpx.AsyncClient,
    api_key: str,
    lang: str = "en",
    max_results: int = 5,
    category: str | None = None,
    query: str | None = None,
) -> list[dict]:
    """
    Single GNews API call.
    Uses /top-headlines with category for broad world news,
    or /search with a query for targeted topic searches.
    """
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
    words = [w.strip(".,!?'\"") for w in title.split()]
    keywords = [w for w in words if w.lower() not in stop_words and len(w) > 2]
    return " ".join(keywords[:max_words])
