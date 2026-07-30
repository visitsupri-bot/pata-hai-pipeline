# sources/culture.py
import json
import datetime
import pathlib
from schema import CultureSection

_BANK: list[CultureSection] = json.loads(
    (pathlib.Path(__file__).parent.parent / "data" / "culture_bank.json").read_text()
)


def get_today_culture(date: datetime.date | None = None) -> list[CultureSection]:
    """Return 3 culture entries for today, rotating through the bank."""
    d = date or datetime.date.today()
    base = d.timetuple().tm_yday % len(_BANK)
    return [_BANK[(base + i) % len(_BANK)] for i in range(3)]
