# sources/wikipedia.py
"""
Fetches live cultural and person-of-the-day context from Wikipedia's free APIs.

Two endpoints — both free, no API key, no quota:

  1. Wikipedia "On This Day" REST API
     https://en.wikipedia.org/api/rest_v1/feed/onthisday/events/MM/DD
     Returns historically significant events, births, and deaths for today's date.
     Used to seed the Culture and Person Gemini prompts with real, date-anchored content.

  2. Wikipedia Featured Article summary
     https://en.wikipedia.org/api/rest_v1/page/summary/{title}
     Used to enrich person profiles with a real Wikipedia extract.

These replace the dependency on GNews headlines for culture/person seeding,
so those sections stay fresh and current even when GNews is rate-limited.
"""
import datetime
import httpx
import ssl
import truststore

_SSL_CTX = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
_WIKI_API = "https://en.wikipedia.org/api/rest_v1"
_HEADERS = {"User-Agent": "pata-hai-pipeline/1.0 (educational; contact: admin@pata-hai.app)"}


async def fetch_onthisday(date: datetime.date | None = None) -> dict:
    """
    Fetch Wikipedia 'On This Day' data for today's date.

    Returns a dict with:
      - events:  list of dicts {year, text, pages[]}
      - births:  list of dicts {year, text, pages[]}
      - deaths:  list of dicts {year, text, pages[]}

    Each page entry has: title, extract, content_urls.desktop.page (Wikipedia URL)

    Returns empty dict on any failure.
    """
    d = date or datetime.date.today()
    url = f"{_WIKI_API}/feed/onthisday/all/{d.month:02d}/{d.day:02d}"
    try:
        async with httpx.AsyncClient(verify=_SSL_CTX, timeout=12.0) as client:
            resp = await client.get(url, headers=_HEADERS)
            resp.raise_for_status()
            data = resp.json()
            print(f"[wikipedia] On This Day: {len(data.get('events', []))} events, "
                  f"{len(data.get('births', []))} births for {d.strftime('%d %b')}")
            return data
    except Exception as exc:
        print(f"[wikipedia] On This Day fetch failed: {exc}")
        return {}


def summarise_onthisday(data: dict, max_events: int = 6, max_births: int = 4) -> str:
    """
    Converts raw On This Day JSON into a concise text summary for LLM prompting.

    Selects the most UPSC-relevant events (wars, independence, treaties, science,
    art, culture) and notable births (leaders, scientists, artists, reformers).

    Returns a formatted string like:
      ON THIS DAY (6 Aug):
      Events:
      - 1945: US drops atomic bomb on Hiroshima, Japan (WWII, nuclear history)
      - 1962: Jamaica gains independence from Britain
      ...
      Notable Births:
      - 1881: Alexander Fleming, Scottish bacteriologist (discovered penicillin)
      ...
    """
    if not data:
        return ""

    # Keywords to prioritise for UPSC relevance
    _priority = {
        'war', 'battle', 'independence', 'treaty', 'revolution', 'constitution',
        'invented', 'discovered', 'founded', 'established', 'awarded', 'launched',
        'india', 'indian', 'science', 'art', 'music', 'dance', 'culture', 'poet',
        'freedom', 'reform', 'movement', 'protest', 'rights', 'space', 'nuclear',
    }

    def _score(text: str) -> int:
        t = text.lower()
        return sum(1 for kw in _priority if kw in t)

    def _page_url(entry: dict) -> str:
        pages = entry.get("pages", [])
        if pages:
            return pages[0].get("content_urls", {}).get("desktop", {}).get("page", "")
        return ""

    # Pick top events by relevance score
    events = sorted(data.get("events", []), key=lambda e: _score(e.get("text", "")), reverse=True)
    births = sorted(data.get("births", []), key=lambda e: _score(e.get("text", "")), reverse=True)

    lines = [f"ON THIS DAY ({data.get('_date', '')}):"]

    if events:
        lines.append("Events:")
        for e in events[:max_events]:
            year = e.get("year", "?")
            text = e.get("text", "").strip()
            url = _page_url(e)
            line = f"- {year}: {text}"
            if url:
                line += f" [{url}]"
            lines.append(line)

    if births:
        lines.append("Notable Births:")
        for b in births[:max_births]:
            year = b.get("year", "?")
            text = b.get("text", "").strip()
            url = _page_url(b)
            line = f"- {year}: {text}"
            if url:
                line += f" [{url}]"
            lines.append(line)

    return "\n".join(lines)


async def fetch_wikipedia_context(date: datetime.date | None = None) -> str:
    """
    Main entry point: fetch On This Day data and return as a formatted string
    ready to be injected into LLM prompts as live cultural/historical context.

    Returns empty string on failure — callers should handle this gracefully.
    """
    d = date or datetime.date.today()
    data = await fetch_onthisday(d)
    if not data:
        return ""
    # Annotate with date for the summary header
    data["_date"] = d.strftime("%d %b")
    return summarise_onthisday(data)
