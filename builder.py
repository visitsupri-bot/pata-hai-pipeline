# builder.py
import asyncio
import datetime
import json
import pathlib
from sources.news import fetch_top_stories
from sources.economy import fetch_economy_snapshot
from sources.trade import get_today_trade
from sources.wikipedia import fetch_wikipedia_context
from sources.culture import get_today_culture
from sources.persons import get_today_person
from sources.topic5 import get_today_topic5
from llm import (simplify_world_affairs, simplify_for_teen, generate_quiz,
                 generate_india_section, generate_economy_section,
                 generate_trade_trends, generate_unemployment_section,
                 generate_investment_picks, generate_culture_section,
                 generate_person_section, generate_topic5_section,
                 generate_sports_section)
from schema import DailyPayload

# Load Perspective country data (static reference extracted from perspective app)
_COUNTRIES = json.loads(
    (pathlib.Path(__file__).parent / "data" / "perspective_countries.json").read_text()
)

_SEP = chr(10) + chr(10)


async def build_daily_payload(
    date: datetime.date,
    gnews_key: str,
    gemini_key: str,
) -> DailyPayload:
    """Fetch all sources, simplify via LLM, assemble and return DailyPayload."""

    # 1. Fetch news, economy, Wikipedia context, and trade concurrently
    raw_stories, raw_economy, wiki_context = await asyncio.gather(
        fetch_top_stories(api_key=gnews_key, count=5),
        fetch_economy_snapshot(gnews_key=gnews_key),
        fetch_wikipedia_context(date),
    )
    trade = get_today_trade(date)

    # Build a shared headlines string to seed culture / person / topic5 generators
    # raw_stories has source as a plain string; raw_economy news has source as {"name": "..."}
    def _src(s: dict) -> str:
        src = s.get("source", "")
        return src["name"] if isinstance(src, dict) else str(src)

    _news_headlines = "\n".join(
        f"- {s['title']} ({_src(s)})"
        for s in (raw_stories + raw_economy.get("world_news", []) + raw_economy.get("india_news", []))[:12]
    )

    # Combine live news + Wikipedia On This Day — Wikipedia ensures culture/person/topic5
    # always have real, date-anchored context even when GNews is rate-limited
    _all_headlines = "\n\n".join(filter(None, [_news_headlines, wiki_context])) or "(none available)"

    if wiki_context:
        print(f"[builder] ✅ Wikipedia context loaded ({len(wiki_context)} chars)")
    if not _news_headlines:
        print("[builder] ⚠️  No news headlines — culture/person/topic5 seeded from Wikipedia only")

    # 2. Simplify all 3 world affairs stories
    world_affairs_list = []
    for story in raw_stories:
        wa = await simplify_world_affairs(
            title=story["title"],
            description=story["description"],
            api_key=gemini_key,
        )
        world_affairs_list.append(wa)

    # 3. Generate rich economy section (market snapshot + world + India stories)
    economy_section = await generate_economy_section(
        date=date.isoformat(),
        usd_inr=raw_economy["usd_inr"],
        gdp_pct=raw_economy["india_gdp_growth_pct"],
        gdp_year=raw_economy["gdp_year"],
        world_news=raw_economy["world_news"],
        india_news=raw_economy["india_news"],
        api_key=gemini_key,
    )

    # 4. Generate all 6 India categories in one Gemini call
    try:
        india_section = await generate_india_section(date=date.isoformat(), api_key=gemini_key)
    except Exception as exc:
        print(f"[builder] ⚠️  generate_india_section failed: {exc} — using empty fallback")
        india_section = {}

    # 4b. Generate culture, person, topic5, and sports concurrently
    # return_exceptions=True ensures one LLM failure never silently crashes the other sections
    _gather_results = await asyncio.gather(
        generate_culture_section(date=date.isoformat(), news_headlines=_all_headlines, api_key=gemini_key),
        generate_person_section(date=date.isoformat(), news_headlines=_all_headlines, api_key=gemini_key),
        generate_topic5_section(date=date.isoformat(), news_headlines=_all_headlines, api_key=gemini_key),
        generate_sports_section(date=date.isoformat(), news_headlines=_all_headlines, api_key=gemini_key),
        return_exceptions=True,
    )
    _section_labels = ["culture", "person", "topic5", "sports"]
    _bank_fallbacks = [get_today_culture(date), get_today_person(date), get_today_topic5(date), []]
    culture_list, person_list, topic5, sports_section = [
        (print(f"[builder] ⚠️  generate_{lbl} failed: {r} — using bank fallback") or fb)
        if isinstance(r, Exception) else r
        for r, lbl, fb in zip(_gather_results, _section_labels, _bank_fallbacks)
    ]

    # 5. Generate trade market/industry trends using Perspective country data
    _country_snap = "\n".join(
        f"- {c['flag']} {c['name']}: GDP ${c['gdp24']}B, growth {c['grow24']}%, "
        f"unemployment {c['unemployment']}%, inflation {c['infl24']}%, "
        f"stock index {c['stockIndex']}, S&P rating {c.get('ratingsp','N/A')}"
        for c in _COUNTRIES
    )
    _trade_headlines = "\n".join(
        f"- {s['title']} ({s['source']['name']})"
        for s in raw_economy.get("world_news", [])[:5]
    ) or "(none available)"
    try:
        trade_trends = await generate_trade_trends(
            date=date.isoformat(),
            trade_headlines=_trade_headlines,
            country_snapshot=_country_snap,
            api_key=gemini_key,
        )
    except Exception as exc:
        print(f"[builder] ⚠️  generate_trade_trends failed: {exc} — using empty fallback")
        trade_trends = {"trends": []}

    # 6. Generate investment picks based on the top trends
    try:
        investment_picks = await generate_investment_picks(
            date=date.isoformat(),
            top_trends=trade_trends.get("trends", []),
            country_snapshot=_country_snap,
            api_key=gemini_key,
        )
    except Exception as exc:
        print(f"[builder] ⚠️  generate_investment_picks failed: {exc} — using empty fallback")
        investment_picks = {}

    # 7. Generate unemployment analysis using Perspective data
    _india_country = next((c for c in _COUNTRIES if c.get("code") == "IN"), {})
    _unemployment_data = "\n".join(
        f"- {c['flag']} {c['name']}: {c['unemployment']}% "
        f"(GDP growth {c['grow24']}%, inflation {c['infl24']}%)"
        for c in sorted(_COUNTRIES, key=lambda x: x.get("unemployment", 0), reverse=True)
    )
    try:
        unemployment_section = await generate_unemployment_section(
            date=date.isoformat(),
            unemployment_data=_unemployment_data,
            india_unemployment=_india_country.get("unemployment", 8.1),
            india_gdp=_india_country.get("grow24", 7.0),
            india_infl=_india_country.get("infl24", 4.7),
            api_key=gemini_key,
        )
    except Exception as exc:
        print(f"[builder] ⚠️  generate_unemployment_section failed: {exc} — using empty fallback")
        unemployment_section = {}

    # 7. Build sections summary for quiz (use first world affairs story)
    _raw_wa = world_affairs_list[0] if world_affairs_list else {}
    first_wa = _raw_wa[0] if isinstance(_raw_wa, list) else _raw_wa
    if not isinstance(first_wa, dict):
        first_wa = {"headline": "", "body": ""}
    lines = [
        f"WORLD AFFAIRS: {first_wa.get('headline', '')} - {first_wa.get('body', '')}",
        f"ECONOMY: {economy_section.get('india_stories', [{}])[0].get('headline', '')} - {economy_section.get('india_stories', [{}])[0].get('body', '')}",
        f"CULTURE: {culture_list[0]['headline']} - {culture_list[0]['body']}",
        f"PERSON: {person_list[0]['headline']} - {person_list[0]['body']}",
        f"TOPIC5 (polity): {topic5['polity'][0]['headline']} - {topic5['polity'][0]['body']}",
    ]
    summary = _SEP.join(lines)
    quiz_questions = await generate_quiz(sections_summary=summary, api_key=gemini_key)

    # Merge trade trends + investment picks into trade section
    trade_with_trends = dict(trade)
    trade_with_trends["trends"] = trade_trends.get("trends", [])
    trade_with_trends["investment_picks"] = investment_picks

    # Merge unemployment into economy section
    economy_with_unemployment = dict(economy_section)
    economy_with_unemployment["unemployment"] = unemployment_section

    return DailyPayload(
        date=date.isoformat(),
        sections={
            "world_affairs": world_affairs_list,
            "india": india_section,
            "economy": economy_with_unemployment,
            "culture": culture_list,
            "person": person_list,
            "topic5": topic5,
            "quiz": {"questions": quiz_questions},
            "trade": trade_with_trends,
            "sport": sports_section,
        },
    )
