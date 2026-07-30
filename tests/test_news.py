# tests/test_news.py
import pytest
import respx
import httpx
from sources.news import fetch_top_story, fetch_top_stories, _extract_keywords

MOCK_TOP = {
    "articles": [
        {
            "title": "Gaza ceasefire talks resume in Cairo",
            "description": "Egypt and Qatar are mediating a 6-week pause in fighting.",
            "url": "https://gnews.io/article/1",
            "source": {"name": "Reuters"},
            "publishedAt": "2026-07-28T06:00:00Z",
        }
    ]
}

MOCK_RIGHT = {
    "articles": [
        {
            "title": "India welcomes Gaza ceasefire for regional stability",
            "description": "Ministry of External Affairs reaffirms India's support for a two-state solution.",
            "url": "https://timesofindia.com/article/1",
            "source": {"name": "Times of India"},
            "publishedAt": "2026-07-28T07:00:00Z",
        }
    ]
}

MOCK_LEFT = {
    "articles": [
        {
            "title": "Ceasefire won't fix Gaza's humanitarian catastrophe, say aid workers",
            "description": "Over 2 million Gazans face acute food insecurity as talks drag on.",
            "url": "https://thewire.in/article/1",
            "source": {"name": "The Wire"},
            "publishedAt": "2026-07-28T08:00:00Z",
        }
    ]
}


@pytest.mark.asyncio
@respx.mock
async def test_fetch_top_story_returns_primary_headline():
    """Single API call — returns top headline, perspectives left for Gemini."""
    respx.get(url__startswith="https://gnews.io/api/v4/top-headlines").mock(
        return_value=httpx.Response(200, json=MOCK_TOP)
    )
    result = await fetch_top_story(api_key="test-key")

    assert result["title"] == "Gaza ceasefire talks resume in Cairo"
    assert result["source"] == "Reuters"
    assert result["right_source"] == "Times of India"
    assert result["left_source"] == "The Wire"
    # Perspective headlines are empty — Gemini generates them
    assert result["right_headline"] == ""
    assert result["left_headline"] == ""


@pytest.mark.asyncio
@respx.mock
async def test_fetch_top_story_raises_on_empty_response():
    """Raises ValueError if GNews returns no articles."""
    respx.get(url__startswith="https://gnews.io/api/v4/top-headlines").mock(
        return_value=httpx.Response(200, json={"articles": []})
    )
    with pytest.raises(ValueError, match="no articles"):
        await fetch_top_story(api_key="test-key")


def test_extract_keywords_strips_stopwords():
    title = "Gaza ceasefire talks resume in Cairo as pressure mounts"
    keywords = _extract_keywords(title, max_words=4)
    assert "Gaza" in keywords
    assert "ceasefire" in keywords
    assert "in" not in keywords.split()
    assert "as" not in keywords.split()
    assert len(keywords.split()) <= 4


MOCK_THREE_ARTICLES = {
    "articles": [
        {
            "title": "Gaza ceasefire talks resume in Cairo",
            "description": "Egypt and Qatar are mediating a 6-week pause in fighting.",
            "url": "https://gnews.io/article/1",
            "source": {"name": "Reuters"},
            "publishedAt": "2026-07-28T06:00:00Z",
        },
        {
            "title": "India launches new space mission",
            "description": "ISRO's latest lunar mission lifts off from Sriharikota.",
            "url": "https://gnews.io/article/2",
            "source": {"name": "NDTV"},
            "publishedAt": "2026-07-28T07:00:00Z",
        },
        {
            "title": "Global markets rally on rate cut hopes",
            "description": "Fed signals possible rate cut in September.",
            "url": "https://gnews.io/article/3",
            "source": {"name": "Bloomberg"},
            "publishedAt": "2026-07-28T08:00:00Z",
        },
    ]
}


@pytest.mark.asyncio
@respx.mock
async def test_fetch_top_stories_returns_list_of_three():
    """fetch_top_stories returns a list with up to `count` stories."""
    respx.get(url__startswith="https://gnews.io/api/v4/top-headlines").mock(
        return_value=httpx.Response(200, json=MOCK_THREE_ARTICLES)
    )
    results = await fetch_top_stories(api_key="test-key", count=3)

    assert len(results) == 3
    assert results[0]["title"] == "Gaza ceasefire talks resume in Cairo"
    assert results[1]["title"] == "India launches new space mission"
    assert results[2]["title"] == "Global markets rally on rate cut hopes"


@pytest.mark.asyncio
@respx.mock
async def test_fetch_top_stories_first_story_has_perspective_sources():
    """Only the first story carries perspective source placeholders."""
    respx.get(url__startswith="https://gnews.io/api/v4/top-headlines").mock(
        return_value=httpx.Response(200, json=MOCK_THREE_ARTICLES)
    )
    results = await fetch_top_stories(api_key="test-key", count=3)

    assert results[0]["right_source"] == "Times of India"
    assert results[0]["left_source"] == "The Wire"
    assert results[1]["right_source"] == ""
    assert results[1]["left_source"] == ""
    assert results[2]["right_source"] == ""
    assert results[2]["left_source"] == ""


@pytest.mark.asyncio
@respx.mock
async def test_fetch_top_stories_raises_on_empty_response():
    """Raises ValueError if GNews returns no articles."""
    respx.get(url__startswith="https://gnews.io/api/v4/top-headlines").mock(
        return_value=httpx.Response(200, json={"articles": []})
    )
    with pytest.raises(ValueError, match="no articles"):
        await fetch_top_stories(api_key="test-key")
