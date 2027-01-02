from dataclasses import dataclass

from shared.database import database
from shared.tenant import current_town


@dataclass(frozen=True)
class Book:
    code: str
    title: str
    author: str
    cost: int  # cents


def add_book(code, title, author, cost):
    with database() as db:
        db.execute("INSERT INTO books(town, code, title, author, cost) VALUES(?,?,?,?,?)", (current_town(), code, title, author, cost))


def lose_book(code):
    with database() as db:
        db.execute("UPDATE books SET lost=1 WHERE town=? AND code=?", (current_town(), code))


def book(code):
    with database() as db:
        return Book(*db.execute("SELECT code, title, author, cost FROM books WHERE town=? AND code=?", (current_town(), code)).fetchone())


def books_to_show():
    """FR-7: a lost book stays in the table, and nobody is shown it."""
    with database() as db:
        rows = db.execute("SELECT code, title, author, cost FROM books WHERE town=? AND lost=0 ORDER BY title", (current_town(),))
        return [Book(*row) for row in rows]
