# tests/test_llm.py
import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from llm import simplify_for_teen, simplify_world_affairs, generate_quiz

MOCK_WORLD_AFFAIRS_RESPONSE = """{
  "tag": "🌍 World Affairs",
  "headline": "Gaza ceasefire — what it means for India",
  "lede": "While most of us were sleeping, diplomats in Cairo were trying to stop a war.",
  "body": "Egypt and Qatar are acting as peace brokers in a ceasefire deal between Israel and Hamas. India has called for restraint from both sides. This is called strategic autonomy — India's policy of not taking sides in foreign conflicts.",
  "upsc_angle": "GS-II International Relations: India's stance in West Asia conflicts and strategic autonomy are frequently tested.",
  "chips": ["🕊️ Egypt-Qatar mediators", "🇮🇳 India abstained UN vote", "🌍 West Asia conflict"],
  "perspectives": [
    {
      "lean": "right",
      "source": "Times of India",
      "headline": "India welcomes Gaza ceasefire for regional stability",
      "angle": "Frames the ceasefire as a win for regional security and India's diplomatic standing."
    },
    {
      "lean": "left",
      "source": "The Wire",
      "headline": "Ceasefire won't fix Gaza's humanitarian catastrophe",
      "angle": "Focuses on the ongoing humanitarian crisis and questions whether a pause addresses root causes."
    }
  ]
}"""

MOCK_SIMPLIFY_RESPONSE = """{
  "headline": "India's Economy Beats Expectations in 2024",
  "lede": "India grew faster than almost every major economy last year.",
  "body": "India's GDP grew by 7.2% in 2024, well above the global average of 3.1%. This growth was driven by manufacturing and services. Understanding GDP growth is essential for GS-III Indian Economy questions.",
  "upsc_angle": "GS-III Indian Economy: GDP growth rate and its drivers are standard Prelims and Mains topics.",
  "chips": ["📈 7.2% GDP growth", "🏭 Manufacturing surge", "🌍 Above global average"]
}"""

MOCK_QUIZ_RESPONSE = """[
  {
    "section": "world_affairs",
    "question": "India's policy of not aligning with any power bloc is called?",
    "options": ["Strategic neutrality", "Strategic autonomy", "Non-alignment", "Panchsheel"],
    "answer_index": 1,
    "explanation": "Strategic autonomy is India's post-Cold War foreign policy doctrine. Non-Alignment was the Cold War era stance."
  }
]"""


def _make_mock_response(text: str) -> MagicMock:
    mock_response = MagicMock()
    mock_response.text = text
    return mock_response


@pytest.mark.asyncio
async def test_simplify_world_affairs_returns_both_perspectives():
    with patch("llm._call_gemini", AsyncMock(return_value=MOCK_WORLD_AFFAIRS_RESPONSE)):
        result = await simplify_world_affairs(
            title="Gaza ceasefire talks resume in Cairo",
            description="Egypt and Qatar are mediating.",
            api_key="test-key",
        )

    assert result["headline"] == "Gaza ceasefire — what it means for India"
    assert len(result["perspectives"]) == 2
    leans = {p["lean"] for p in result["perspectives"]}
    assert leans == {"right", "left"}
    assert result["perspectives"][0]["source"] == "Times of India"
    assert result["perspectives"][1]["source"] == "The Wire"


@pytest.mark.asyncio
async def test_simplify_for_teen_returns_section_content():
    with patch("llm._call_gemini", AsyncMock(return_value=MOCK_SIMPLIFY_RESPONSE)):
        result = await simplify_for_teen(
            raw_title="India GDP growth 7.2% in 2024",
            raw_body="India's economy grew at 7.2%.",
            section="economy",
            api_key="test-key",
        )

    assert "headline" in result
    assert len(result["chips"]) >= 3


@pytest.mark.asyncio
async def test_generate_quiz_returns_questions():
    with patch("llm._call_gemini", AsyncMock(return_value=MOCK_QUIZ_RESPONSE)):
        questions = await generate_quiz(
            sections_summary="Some daily content", api_key="test-key"
        )

    assert len(questions) == 1
    assert questions[0]["answer_index"] == 1
    assert len(questions[0]["options"]) == 4
