# sources/topic5.py
import json
import datetime
import pathlib
from schema import SectionContent

_BANK: dict[str, list[SectionContent]] = json.loads(
    (pathlib.Path(__file__).parent.parent / "data" / "topic5_bank.json").read_text()
)

INTEREST_KEYS = ["polity", "env", "science", "geo", "history", "social"]


def get_today_topic5(date: datetime.date | None = None) -> dict[str, list[SectionContent]]:
    """Return all 3 entries for every interest key — rotated so today's entry is first."""
    d = date or datetime.date.today()
    day_idx = d.timetuple().tm_yday
    result = {}
    for key in INTEREST_KEYS:
        entries = _BANK[key]
        start = day_idx % len(entries)
        # Rotate so today's entry is first
        result[key] = [entries[(start + i) % len(entries)] for i in range(len(entries))]
    return result
