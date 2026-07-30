# tests/test_schema.py
from schema import DailyPayload, SectionContent, QuizQuestion, WorldAffairsSection, PerspectiveView


def test_section_content_keys():
    sc: SectionContent = {
        "tag": "🌍 World Affairs",
        "headline": "Test headline",
        "lede": "Test lede",
        "body": "Test body",
        "upsc_angle": "Test angle",
        "chips": ["chip1", "chip2"],
    }
    assert sc["tag"] == "🌍 World Affairs"
    assert len(sc["chips"]) == 2


def test_quiz_question_answer_index_in_range():
    q: QuizQuestion = {
        "section": "culture",
        "question": "Who composed Carnatic music?",
        "options": ["A", "B", "C", "D"],
        "answer_index": 1,
        "explanation": "Because B.",
    }
    assert 0 <= q["answer_index"] <= 3


def test_world_affairs_section_has_perspectives():
    right_view: PerspectiveView = {
        "lean": "right",
        "source": "Times of India",
        "headline": "Right-wing headline",
        "angle": "Focuses on national security.",
    }
    left_view: PerspectiveView = {
        "lean": "left",
        "source": "The Wire",
        "headline": "Left-wing headline",
        "angle": "Focuses on humanitarian impact.",
    }
    wa: WorldAffairsSection = {
        "tag": "🌍 World Affairs",
        "headline": "Test headline",
        "lede": "Test lede",
        "body": "Test body",
        "upsc_angle": "GS-II",
        "chips": ["chip1"],
        "perspectives": [right_view, left_view],
    }
    assert len(wa["perspectives"]) == 2
    leans = {p["lean"] for p in wa["perspectives"]}
    assert leans == {"right", "left"}
