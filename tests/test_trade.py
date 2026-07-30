# tests/test_trade.py
import datetime
import pytest
from sources.trade import get_today_trade, _make_trade_item, _DATA, _EXPORTS, _IMPORTS


def test_get_today_trade_returns_trade_section():
    """get_today_trade returns a properly shaped TradeSection."""
    result = get_today_trade(datetime.date(2026, 7, 28))
    assert result["tag"] == "📦 Trade & Commerce"
    assert "India in Global Trade:" in result["headline"]
    assert isinstance(result["featured"], dict)
    assert isinstance(result["india_exports"], list)
    assert isinstance(result["india_imports"], list)


def test_trade_section_export_count():
    """india_exports contains up to 4 items."""
    result = get_today_trade(datetime.date(2026, 1, 1))
    assert 1 <= len(result["india_exports"]) <= 4


def test_trade_section_import_count():
    """india_imports contains up to 4 items."""
    result = get_today_trade(datetime.date(2026, 1, 1))
    assert 1 <= len(result["india_imports"]) <= 4


def test_trade_item_exporter_shape():
    """_make_trade_item returns correct fields for an exporter item."""
    exporter_raw = next(r for r in _DATA if any(x['role'] == 'exporter' for x in r['india_role']))
    item = _make_trade_item(exporter_raw)
    assert item["india_role"] == "exporter"
    assert isinstance(item["destinations"], list)
    assert len(item["destinations"]) <= 3
    assert item["commodity"] == exporter_raw["name"]
    assert len(item["chips"]) == 3
    assert "🇮🇳 Exporter" in item["chips"][2]


def test_trade_item_importer_shape():
    """_make_trade_item returns correct fields for an importer item."""
    importer_raw = next(r for r in _DATA if any(x['role'] == 'importer_destination' for x in r['india_role'])
                        and not any(x['role'] == 'exporter' for x in r['india_role']))
    item = _make_trade_item(importer_raw)
    assert item["india_role"] == "importer"
    assert isinstance(item["destinations"], list)
    assert len(item["destinations"]) >= 1
    assert item["commodity"] == importer_raw["name"]
    assert "🛒 Importer" in item["chips"][2]


def test_featured_commodity_rotates_by_day():
    """Featured commodity changes across different days."""
    day1 = get_today_trade(datetime.date(2026, 1, 1))
    day2 = get_today_trade(datetime.date(2026, 1, 15))
    # With 30 commodities and 14 days apart, spotlight should differ
    assert day1["featured"]["commodity"] != day2["featured"]["commodity"]


def test_upsc_angle_fallback():
    """Items without a hardcoded UPSC angle get a sensible fallback."""
    # Pick an item that's NOT in the _UPSC_ANGLES dict
    from sources.trade import _UPSC_ANGLES
    unlisted = next(r for r in _DATA if r['name'] not in _UPSC_ANGLES)
    item = _make_trade_item(unlisted)
    assert "GS-III Economy" in item["upsc_angle"]
    assert unlisted["name"] in item["upsc_angle"]


def test_data_split_is_exhaustive():
    """Every item in _DATA appears in either _EXPORTS or _IMPORTS (or both)."""
    all_names = {r['name'] for r in _DATA}
    export_names = {r['name'] for r in _EXPORTS}
    import_names = {r['name'] for r in _IMPORTS}
    assert all_names == export_names | import_names
