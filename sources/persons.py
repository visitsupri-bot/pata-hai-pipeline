# sources/persons.py
import json
import datetime
import pathlib
from schema import PersonSection

_BANK: list[PersonSection] = json.loads(
    (pathlib.Path(__file__).parent.parent / "data" / "persons_bank.json").read_text()
)


def get_today_person(date: datetime.date | None = None) -> list[PersonSection]:
    """Return 3 person entries for today, rotating through the bank."""
    d = date or datetime.date.today()
    base = d.timetuple().tm_yday % len(_BANK)
    return [_BANK[(base + i) % len(_BANK)] for i in range(3)]
