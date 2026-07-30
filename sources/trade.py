# sources/trade.py
import json
import datetime
import pathlib
from schema import TradeSection, TradeItem

_DATA = json.loads(
    (pathlib.Path(__file__).parent.parent / "data" / "india_trade_highlights.json").read_text()
)

# Split into exports and imports
_EXPORTS = [item for item in _DATA if any(r['role'] == 'exporter' for r in item['india_role'])]
_IMPORTS = [item for item in _DATA if any(r['role'] == 'importer_destination' for r in item['india_role'])]

_UPSC_ANGLES = {
    "Rice": "GS-III Economy: India is world's largest rice exporter (40% share). Export bans directly affect food security in West Africa and Southeast Asia.",
    "Crude Oil": "GS-III Economy: India imports ~85% of its crude oil needs. Middle East stability directly impacts India's energy security and current account deficit.",
    "LNG (Liquefied Nat. Gas)": "GS-III Economy: India's LNG imports support the Pradhan Mantri Ujjwala Yojana cooking gas scheme. Qatar and Australia are top suppliers.",
    "Semiconductors (ICs & SoCs)": "GS-III Economy: India's semiconductor mission aims to reduce import dependence on Taiwan/China. Relevant to PLI scheme and Atmanirbhar Bharat.",
    "Chemical Fertilizers (NPK)": "GS-III Economy: India subsidises fertiliser imports under the Nutrient Based Subsidy scheme. Russia and China are top suppliers — geopolitical sensitivity is high.",
    "Pharmaceuticals & Biotech": "GS-III Economy: India is the 'pharmacy of the world' — largest generic drug exporter. API (Active Pharmaceutical Ingredient) dependence on China is a key vulnerability.",
    "Gold Bullion & Ore": "GS-III Economy: India is world's 2nd largest gold consumer. Gold imports are a major driver of India's current account deficit.",
    "Iron Ore": "GS-II/GS-III: India exports iron ore to China and Japan. Relevant to India's steel policy and mining regulations.",
}


def _make_trade_item(raw: dict) -> TradeItem:
    """Convert raw india_trade_highlights entry to TradeItem."""
    india_roles = raw['india_role']
    exporter_role = next((r for r in india_roles if r['role'] == 'exporter'), None)
    importer_roles = [r for r in india_roles if r['role'] == 'importer_destination']

    if exporter_role:
        role = 'exporter'
        share = exporter_role['share']
        destinations = exporter_role['destinations'][:3]
    else:
        role = 'importer'
        # Use the top supplier's name as india_share, collect top 3 source countries as destinations
        share = importer_roles[0]['from']
        destinations = [r['from'] for r in importer_roles[:3]]

    upsc = _UPSC_ANGLES.get(
        raw['name'],
        f"GS-III Economy: {raw['name']} trade is relevant to India's import/export policy and economic security.",
    )

    chips = [
        f"💰 {raw['value']}",
        f"📦 {raw['volume'][:20]}",
        f"{'🇮🇳 Exporter' if role == 'exporter' else '🛒 Importer'}",
    ]

    return TradeItem(
        commodity=raw['name'],
        category=raw['category'],
        value=raw['value'],
        volume=raw['volume'],
        brief=raw['brief'],
        india_role=role,
        india_share=share,
        destinations=destinations,
        upsc_angle=upsc,
        chips=chips,
    )


def get_today_trade(date: datetime.date | None = None) -> TradeSection:
    """Return today's trade section with featured commodity + India exports/imports."""
    d = date or datetime.date.today()
    day_idx = d.timetuple().tm_yday

    # Rotate through all items for featured spotlight
    featured_raw = _DATA[day_idx % len(_DATA)]
    featured = _make_trade_item(featured_raw)

    # Rotate through exports (India as exporter)
    exports: list[TradeItem] = []
    for i in range(min(4, len(_EXPORTS))):
        idx = (day_idx + i) % len(_EXPORTS)
        exports.append(_make_trade_item(_EXPORTS[idx]))

    # Rotate through imports (India as importer)
    imports: list[TradeItem] = []
    for i in range(min(4, len(_IMPORTS))):
        idx = (day_idx + i) % len(_IMPORTS)
        imports.append(_make_trade_item(_IMPORTS[idx]))

    return TradeSection(
        tag="📦 Trade & Commerce",
        headline=f"India in Global Trade: {featured['commodity']} spotlight",
        featured=featured,
        india_exports=exports,
        india_imports=imports,
    )
