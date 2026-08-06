# tests/test_builder.py
import pytest
import datetime
from unittest.mock import AsyncMock, patch
from builder import build_daily_payload

MOCK_STORY_ITEM = {
    "title": "Gaza ceasefire talks resume in Cairo",
    "description": "Egypt and Qatar are mediating.",
    "url": "https://x.com",
    "source": {"name": "Reuters"},
    "published_at": "2026-07-28",
}
MOCK_STORIES = [MOCK_STORY_ITEM, MOCK_STORY_ITEM, MOCK_STORY_ITEM]

MOCK_ECONOMY = {
    "usd_inr": 84.2,
    "india_gdp_growth_pct": 7.2,
    "gdp_year": "2024",
    "world_news": [MOCK_STORY_ITEM],
    "india_news": [MOCK_STORY_ITEM],
}
MOCK_WORLD_AFFAIRS = {
    "tag": "🌍 World Affairs",
    "headline": "Gaza ceasefire explained for India",
    "lede": "Lede.",
    "body": "Body.",
    "upsc_angle": "GS-II",
    "chips": ["chip1"],
    "india_impact": "India impact.",
    "perspectives": [
        {"lean": "right", "source": "Times of India", "headline": "Right headline", "angle": "Right angle."},
        {"lean": "left",  "source": "The Wire",       "headline": "Left headline",  "angle": "Left angle."},
    ],
}
MOCK_SECTION = {
    "tag": "📈 Economy Pulse",
    "headline": "Economy headline",
    "lede": "Lede.",
    "body": "Body.",
    "upsc_angle": "GS-III",
    "chips": ["chip1"],
}
MOCK_ECONOMY_SECTION = {
    **MOCK_SECTION,
    "world_stories": [MOCK_SECTION],
    "india_stories": [MOCK_SECTION],
    "market_snapshot": {"usd_inr": "84.2", "gdp_growth": "7.2% (2024)", "market_mood": "📈 Bullish", "mood_reason": "Reason."},
}
MOCK_CULTURE = {**MOCK_SECTION, "tag": "🎭 Culture & Arts", "related_dance": {"name": "Bharatnatyam", "desc": "Dance", "emoji": "💃"}}
MOCK_PERSON  = {**MOCK_SECTION, "tag": "🌟 Person of the Day", "wiki_url": "https://en.wikipedia.org/wiki/Test"}
MOCK_QUIZ    = [{"section": "world_affairs", "question": "Q?", "options": ["A", "B", "C", "D"], "answer_index": 0, "explanation": "E."}] * 5

MOCK_CULTURE_LIST = [MOCK_CULTURE] * 3
MOCK_PERSON_LIST  = [MOCK_PERSON] * 3
TOPIC5 = {k: [MOCK_SECTION] * 3 for k in ["polity", "env", "science", "geo", "history", "social"]}
MOCK_UNEMPLOYMENT = {"india_rank": "1", "global_avg": "5.0%", "india_rate": "8.1%", "analysis": "Analysis."}
MOCK_TRADE_TRENDS = {"trends": [{"tag": "trend", "headline": "h", "body": "b", "chips": []}]}
MOCK_INVESTMENT_PICKS = {"large_cap": [], "mid_cap": []}


@pytest.mark.asyncio
async def test_build_daily_payload_has_all_sections():
    with (
        patch("builder.fetch_top_stories",        AsyncMock(return_value=MOCK_STORIES)),
        patch("builder.fetch_economy_snapshot",    AsyncMock(return_value=MOCK_ECONOMY)),
        patch("builder.simplify_world_affairs",    AsyncMock(return_value=MOCK_WORLD_AFFAIRS)),
        patch("builder.generate_economy_section",  AsyncMock(return_value=MOCK_ECONOMY_SECTION)),
        patch("builder.generate_india_section",    AsyncMock(return_value={})),
        patch("builder.generate_culture_section",  AsyncMock(return_value=MOCK_CULTURE_LIST)),
        patch("builder.generate_person_section",   AsyncMock(return_value=MOCK_PERSON_LIST)),
        patch("builder.generate_topic5_section",   AsyncMock(return_value=TOPIC5)),
        patch("builder.generate_trade_trends",     AsyncMock(return_value=MOCK_TRADE_TRENDS)),
        patch("builder.generate_investment_picks", AsyncMock(return_value=MOCK_INVESTMENT_PICKS)),
        patch("builder.generate_unemployment_section", AsyncMock(return_value=MOCK_UNEMPLOYMENT)),
        patch("builder.generate_quiz",             AsyncMock(return_value=MOCK_QUIZ)),
    ):
        payload = await build_daily_payload(
            date=datetime.date(2026, 7, 28),
            gnews_key="k1",
            gemini_key="k2",
        )

    assert payload["date"] == "2026-07-28"
    assert set(payload["sections"].keys()) == {"world_affairs", "india", "economy", "culture", "person", "topic5", "quiz", "trade"}
    assert len(payload["sections"]["quiz"]["questions"]) == 5


@pytest.mark.asyncio
async def test_build_daily_payload_world_affairs_is_list_of_three():
    with (
        patch("builder.fetch_top_stories",        AsyncMock(return_value=MOCK_STORIES)),
        patch("builder.fetch_economy_snapshot",    AsyncMock(return_value=MOCK_ECONOMY)),
        patch("builder.simplify_world_affairs",    AsyncMock(return_value=MOCK_WORLD_AFFAIRS)),
        patch("builder.generate_economy_section",  AsyncMock(return_value=MOCK_ECONOMY_SECTION)),
        patch("builder.generate_india_section",    AsyncMock(return_value={})),
        patch("builder.generate_culture_section",  AsyncMock(return_value=MOCK_CULTURE_LIST)),
        patch("builder.generate_person_section",   AsyncMock(return_value=MOCK_PERSON_LIST)),
        patch("builder.generate_topic5_section",   AsyncMock(return_value=TOPIC5)),
        patch("builder.generate_trade_trends",     AsyncMock(return_value=MOCK_TRADE_TRENDS)),
        patch("builder.generate_investment_picks", AsyncMock(return_value=MOCK_INVESTMENT_PICKS)),
        patch("builder.generate_unemployment_section", AsyncMock(return_value=MOCK_UNEMPLOYMENT)),
        patch("builder.generate_quiz",             AsyncMock(return_value=MOCK_QUIZ)),
    ):
        payload = await build_daily_payload(
            date=datetime.date(2026, 7, 28),
            gnews_key="k1",
            gemini_key="k2",
        )

    wa = payload["sections"]["world_affairs"]
    assert isinstance(wa, list)
    assert len(wa) == 3
    assert "perspectives" in wa[0]
    leans = {p["lean"] for p in wa[0]["perspectives"]}
    assert leans == {"right", "left"}


@pytest.mark.asyncio
async def test_build_daily_payload_culture_and_person_are_dynamic_lists():
    with (
        patch("builder.fetch_top_stories",        AsyncMock(return_value=MOCK_STORIES)),
        patch("builder.fetch_economy_snapshot",    AsyncMock(return_value=MOCK_ECONOMY)),
        patch("builder.simplify_world_affairs",    AsyncMock(return_value=MOCK_WORLD_AFFAIRS)),
        patch("builder.generate_economy_section",  AsyncMock(return_value=MOCK_ECONOMY_SECTION)),
        patch("builder.generate_india_section",    AsyncMock(return_value={})),
        patch("builder.generate_culture_section",  AsyncMock(return_value=MOCK_CULTURE_LIST)),
        patch("builder.generate_person_section",   AsyncMock(return_value=MOCK_PERSON_LIST)),
        patch("builder.generate_topic5_section",   AsyncMock(return_value=TOPIC5)),
        patch("builder.generate_trade_trends",     AsyncMock(return_value=MOCK_TRADE_TRENDS)),
        patch("builder.generate_investment_picks", AsyncMock(return_value=MOCK_INVESTMENT_PICKS)),
        patch("builder.generate_unemployment_section", AsyncMock(return_value=MOCK_UNEMPLOYMENT)),
        patch("builder.generate_quiz",             AsyncMock(return_value=MOCK_QUIZ)),
    ):
        payload = await build_daily_payload(
            date=datetime.date(2026, 7, 28),
            gnews_key="k1",
            gemini_key="k2",
        )

    assert isinstance(payload["sections"]["culture"], list)
    assert len(payload["sections"]["culture"]) == 3
    assert "related_dance" in payload["sections"]["culture"][0]
    assert isinstance(payload["sections"]["person"], list)
    assert len(payload["sections"]["person"]) == 3
    assert "wiki_url" in payload["sections"]["person"][0]


@pytest.mark.asyncio
async def test_build_daily_payload_topic5_values_are_dynamic_lists():
    with (
        patch("builder.fetch_top_stories",        AsyncMock(return_value=MOCK_STORIES)),
        patch("builder.fetch_economy_snapshot",    AsyncMock(return_value=MOCK_ECONOMY)),
        patch("builder.simplify_world_affairs",    AsyncMock(return_value=MOCK_WORLD_AFFAIRS)),
        patch("builder.generate_economy_section",  AsyncMock(return_value=MOCK_ECONOMY_SECTION)),
        patch("builder.generate_india_section",    AsyncMock(return_value={})),
        patch("builder.generate_culture_section",  AsyncMock(return_value=MOCK_CULTURE_LIST)),
        patch("builder.generate_person_section",   AsyncMock(return_value=MOCK_PERSON_LIST)),
        patch("builder.generate_topic5_section",   AsyncMock(return_value=TOPIC5)),
        patch("builder.generate_trade_trends",     AsyncMock(return_value=MOCK_TRADE_TRENDS)),
        patch("builder.generate_investment_picks", AsyncMock(return_value=MOCK_INVESTMENT_PICKS)),
        patch("builder.generate_unemployment_section", AsyncMock(return_value=MOCK_UNEMPLOYMENT)),
        patch("builder.generate_quiz",             AsyncMock(return_value=MOCK_QUIZ)),
    ):
        payload = await build_daily_payload(
            date=datetime.date(2026, 7, 28),
            gnews_key="k1",
            gemini_key="k2",
        )

    t5 = payload["sections"]["topic5"]
    for key in ["polity", "env", "science", "geo", "history", "social"]:
        assert isinstance(t5[key], list)
        assert len(t5[key]) == 3
