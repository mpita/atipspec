"""Who has a card of the library, and how they want to be told things."""

from dataclasses import dataclass

from shared.database import database
from shared.tenant import current_town


@dataclass(frozen=True)
class Reader:
    card: str
    name: str
    staff: bool
    notices: str  # "email" or "post": the name of the module of notices that takes it there


def add_reader(card, name, *, staff=False, notices="post"):
    with database() as db:
        db.execute("INSERT INTO readers VALUES(?,?,?,?,?)", (current_town(), card, name, staff, notices))


def reader(card):
    with database() as db:
        row = db.execute("SELECT card, name, staff, notices FROM readers WHERE town=? AND card=?", (current_town(), card)).fetchone()
    return Reader(row[0], row[1], bool(row[2]), row[3]) if row else None
