# tests/test_data_banks.py
import json, pathlib

DATA = pathlib.Path(__file__).parent.parent / "data"


def test_culture_bank_has_required_keys():
    entries = json.loads((DATA / "culture_bank.json").read_text())
    assert len(entries) >= 10
    for e in entries:
        assert all(k in e for k in ["id", "tag", "headline", "lede", "body", "upsc_angle", "chips", "related_dance"])
        assert len(e["chips"]) >= 2


def test_persons_bank_has_required_keys():
    entries = json.loads((DATA / "persons_bank.json").read_text())
    assert len(entries) >= 10
    for e in entries:
        assert all(k in e for k in ["id", "tag", "headline", "lede", "body", "upsc_angle", "chips", "wiki_url"])


def test_topic5_bank_has_all_six_keys():
    bank = json.loads((DATA / "topic5_bank.json").read_text())
    assert set(bank.keys()) == {"polity", "env", "science", "geo", "history", "social"}
    for key, entries in bank.items():
        assert len(entries) >= 3, f"topic5_bank['{key}'] has fewer than 3 entries"
        for e in entries:
            assert all(k in e for k in ["tag", "headline", "lede", "body", "upsc_angle", "chips"])
