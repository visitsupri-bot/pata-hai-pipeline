# schema.py
from typing import TypedDict


class SectionContent(TypedDict):
    tag: str
    headline: str
    lede: str
    body: str
    upsc_angle: str
    chips: list[str]


class PerspectiveView(TypedDict):
    """A single political-lean perspective on a news story."""
    lean: str          # "right" | "left"
    source: str        # e.g. "Times of India", "The Wire"
    headline: str
    angle: str         # 1–2 sentences on how this side frames the story


class WorldAffairsSection(SectionContent):
    """World Affairs section — includes dual political perspectives and India impact."""
    india_impact: str                     # one sentence: concrete effect on India
    perspectives: list[PerspectiveView]   # always [right_view, left_view]


class RelatedDance(TypedDict):
    name: str
    desc: str
    emoji: str


class CultureSection(SectionContent):
    related_dance: RelatedDance


class PersonSection(SectionContent):
    wiki_url: str


class SportEntry(SectionContent):
    """A single sport story card."""
    fun_fact: str   # only present on unexplored entries; optional


class SportSection(TypedDict):
    mainstream:  list[SportEntry]
    unexplored:  list[SportEntry]
    india_sport: list[SportEntry]


class QuizQuestion(TypedDict):
    section: str          # e.g. "culture"
    question: str
    options: list[str]    # always 4 options
    answer_index: int     # 0-based index of correct option
    explanation: str


class Quiz(TypedDict):
    questions: list[QuizQuestion]


class Topic5Bank(TypedDict):
    polity:  SectionContent
    env:     SectionContent
    science: SectionContent
    geo:     SectionContent
    history: SectionContent
    social:  SectionContent


class TradeItem(TypedDict):
    commodity: str          # e.g. "Rice"
    category: str           # e.g. "Agri & Food"
    value: str              # e.g. "$32 Billion"
    volume: str             # e.g. "55 Million Tons"
    brief: str              # one sentence description
    india_role: str         # "exporter" or "importer"
    india_share: str        # e.g. "40% share" (if exporter) or country name (if importer)
    destinations: list[str]  # top 3 destinations/sources
    upsc_angle: str         # UPSC relevance
    chips: list[str]        # 3 emoji chips


class TradeSection(TypedDict):
    tag: str
    headline: str
    featured: TradeItem             # today's spotlight commodity
    india_exports: list[TradeItem]  # India as exporter (up to 4)
    india_imports: list[TradeItem]  # India as importer (up to 4)


class DailySections(TypedDict):
    world_affairs: list[WorldAffairsSection]        # changed: list of 3
    india:         dict[str, SectionContent]        # 6 keys: politics/economy/social/security/science/environment
    economy:       SectionContent
    culture:       list[CultureSection]             # changed: list of 3
    person:        list[PersonSection]              # changed: list of 3
    topic5:        dict[str, list[SectionContent]]  # changed: each key has list of 3
    quiz:          Quiz
    trade:         TradeSection
    sport:         SportSection                     # optional — may be absent in legacy JSON


class DailyPayload(TypedDict):
    date: str          # ISO format: "2026-07-28"
    sections: DailySections
