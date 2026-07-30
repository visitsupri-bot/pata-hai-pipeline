# tests/test_culture.py
import datetime
from sources.culture import get_today_culture
from sources.persons import get_today_person
from sources.topic5 import get_today_topic5


def test_culture_returns_list_of_three():
    today = datetime.date(2026, 7, 28)   # day_of_year = 209
    entries = get_today_culture(date=today)
    assert isinstance(entries, list)
    assert len(entries) == 3
    assert "headline" in entries[0]
    assert "related_dance" in entries[0]
    assert len(entries[0]["chips"]) >= 2


def test_culture_different_days_give_different_first_entries():
    d1 = datetime.date(2026, 7, 28)
    d2 = datetime.date(2026, 7, 29)
    # With 10 entries, consecutive days should differ in first item
    e1 = get_today_culture(date=d1)
    e2 = get_today_culture(date=d2)
    assert e1[0]["id"] != e2[0]["id"]


def test_culture_list_has_no_duplicates():
    today = datetime.date(2026, 7, 28)
    entries = get_today_culture(date=today)
    ids = [e["id"] for e in entries]
    assert len(ids) == len(set(ids))


def test_person_returns_list_of_three():
    today = datetime.date(2026, 7, 28)
    entries = get_today_person(date=today)
    assert isinstance(entries, list)
    assert len(entries) == 3
    assert entries[0]["wiki_url"].startswith("https://en.wikipedia.org/wiki/")


def test_person_rotates_correctly():
    d1 = datetime.date(2026, 7, 28)
    d2 = datetime.date(2026, 8, 28)   # ~31 days later — different slot
    e1 = get_today_person(date=d1)
    e2 = get_today_person(date=d2)
    assert e1[0]["id"] != e2[0]["id"]


def test_person_list_has_no_duplicates():
    today = datetime.date(2026, 7, 28)
    entries = get_today_person(date=today)
    ids = [e["id"] for e in entries]
    assert len(ids) == len(set(ids))


def test_topic5_returns_all_six_interests():
    today = datetime.date(2026, 7, 28)
    result = get_today_topic5(date=today)
    assert set(result.keys()) == {"polity", "env", "science", "geo", "history", "social"}


def test_topic5_each_key_returns_list_of_three():
    today = datetime.date(2026, 7, 28)
    result = get_today_topic5(date=today)
    for key in ["polity", "env", "science", "geo", "history", "social"]:
        assert isinstance(result[key], list)
        assert len(result[key]) == 3
        assert "headline" in result[key][0]


def test_topic5_each_interest_rotates():
    d1 = datetime.date(2026, 7, 28)
    d2 = datetime.date(2026, 7, 29)
    r1 = get_today_topic5(date=d1)
    r2 = get_today_topic5(date=d2)
    # With 3 entries per key, day 209 % 3 = 2, day 210 % 3 = 0  →  different first entry
    assert r1["polity"][0]["headline"] != r2["polity"][0]["headline"]
