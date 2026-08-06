# tests/test_culture.py
# Static bank tests remain valid (banks still exist as reference data).
# New tests cover the dynamic LLM-based generators introduced in this change.
import asyncio
import datetime
import pytest
from unittest.mock import AsyncMock, patch


# ── Static bank tests (sources still exist for fallback reference) ───────────

def test_culture_bank_still_loads():
    """Culture bank JSON is still valid and accessible."""
    from sources.culture import _BANK
    assert len(_BANK) >= 10
    assert "headline" in _BANK[0]
    assert "related_dance" in _BANK[0]


def test_persons_bank_still_loads():
    """Persons bank JSON is still valid and accessible."""
    from sources.persons import _BANK
    assert len(_BANK) >= 10
    assert "wiki_url" in _BANK[0]


def test_topic5_bank_still_loads():
    """Topic5 bank JSON is still valid and accessible."""
    from sources.topic5 import _BANK, INTEREST_KEYS
    assert set(_BANK.keys()) == set(INTEREST_KEYS)
    for key in INTEREST_KEYS:
        assert len(_BANK[key]) >= 3


# ── Dynamic LLM generator tests ───────────────────────────────────────────────

_MOCK_CULTURE_ENTRY = {
    "tag": "🎵 World Music",
    "headline": "Afrobeats Goes Global With Major World Tour",
    "lede": "A sound born in Lagos is now filling arenas worldwide.",
    "body": "Sentence one. Sentence two. Sentence three.",
    "upsc_angle": "GS-I: Art & Culture — World Music Traditions",
    "chips": ["🎵 Afrobeats", "🌍 Nigeria", "🎤 World Tour"],
    "related_dance": {"name": "Afrobeats", "desc": "West African urban dance", "emoji": "💃"},
}

_MOCK_PERSON_ENTRY = {
    "tag": "🌟 Person of the Day",
    "headline": "Aryan Singh Wins Gold at 16 in World Chess",
    "lede": "He learned chess on a torn board — now he is world champion.",
    "body": "Sentence one. Sentence two. Sentence three.",
    "upsc_angle": "GS-I: Achievements of Indians in Science & Technology",
    "chips": ["♟️ Chess", "🇮🇳 India", "🏆 World Champion", "👦 Under 18"],
    "wiki_url": "https://en.wikipedia.org/wiki/Aryan_Singh",
}

_MOCK_TOPIC5 = {k: [
    {"tag": f"⚖️ {k.upper()}", "headline": f"{k} headline {i}", "lede": "Lede.", "body": "Body.", "upsc_angle": "GS-II", "chips": ["chip1"]}
    for i in range(3)
] for k in ["polity", "env", "science", "geo", "history", "social"]}


@pytest.mark.asyncio
async def test_generate_culture_section_returns_list_of_three():
    from llm import generate_culture_section
    with patch("llm._call_gemini", AsyncMock(return_value=f'[{{}},{{}},{{}}]')):
        import json
        mock_json = json.dumps([_MOCK_CULTURE_ENTRY] * 3)
        with patch("llm._call_gemini", AsyncMock(return_value=mock_json)):
            result = await generate_culture_section(date="2026-07-31", news_headlines="- Headline (Source)", api_key="test")
    assert isinstance(result, list)
    assert len(result) == 3
    assert "related_dance" in result[0]
    assert "headline" in result[0]


@pytest.mark.asyncio
async def test_generate_person_section_returns_list_of_three():
    from llm import generate_person_section
    import json
    mock_json = json.dumps([_MOCK_PERSON_ENTRY] * 3)
    with patch("llm._call_gemini", AsyncMock(return_value=mock_json)):
        result = await generate_person_section(date="2026-07-31", news_headlines="- Headline (Source)", api_key="test")
    assert isinstance(result, list)
    assert len(result) == 3
    assert "wiki_url" in result[0]
    assert result[0]["wiki_url"].startswith("https://en.wikipedia.org/wiki/")


@pytest.mark.asyncio
async def test_generate_topic5_section_returns_all_six_keys():
    from llm import generate_topic5_section
    import json
    mock_json = json.dumps(_MOCK_TOPIC5)
    with patch("llm._call_gemini", AsyncMock(return_value=mock_json)):
        result = await generate_topic5_section(date="2026-07-31", news_headlines="- Headline (Source)", api_key="test")
    assert set(result.keys()) == {"polity", "env", "science", "geo", "history", "social"}
    for key in result:
        assert isinstance(result[key], list)
        assert len(result[key]) == 3
        assert "headline" in result[key][0]


@pytest.mark.asyncio
async def test_generate_culture_section_handles_dict_wrapped_response():
    """Gemini sometimes wraps the array in a dict — verify we unwrap it."""
    from llm import generate_culture_section
    import json
    mock_json = json.dumps({"entries": [_MOCK_CULTURE_ENTRY] * 3})
    with patch("llm._call_gemini", AsyncMock(return_value=mock_json)):
        result = await generate_culture_section(date="2026-07-31", news_headlines="(none)", api_key="test")
    # Should unwrap to the first dict value
    assert isinstance(result, list)
    assert len(result) == 3
