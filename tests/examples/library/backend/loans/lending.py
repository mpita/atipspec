from datetime import date

from catalogue.books import book
from notices.sender import send_receipt
from readers.cards import reader
from shared.database import database
from shared.tenant import current_town

from . import rules
from .fines import fine


class BookIsOut(Exception):
    pass


def lend(code, card, today):
    """The day to bring it back. AD-11: only this module writes what is at the home of a reader."""
    town = current_town()
    with database() as db:
        if db.execute("SELECT 1 FROM loans WHERE town=? AND book=? AND back IS NULL", (town, code)).fetchone():
            raise BookIsOut("Somebody has that book at home")
        rules.check_limit(db.execute("SELECT count(*) FROM loans WHERE town=? AND card=? AND back IS NULL", (town, card)).fetchone()[0])
        due = rules.due_date(today, town)
        db.execute("INSERT INTO loans VALUES(?,?,?,?,?,NULL,NULL)", (town, code, card, today.isoformat(), due.isoformat()))
    send_receipt(reader(card), book(code), today)
    return due


def give_back(code, today):
    """What the reader pays, in cents."""
    with database() as db:
        number, due = db.execute("SELECT rowid, due FROM loans WHERE town=? AND book=? AND back IS NULL", (current_town(), code)).fetchone()
        paid = fine((today - date.fromisoformat(due)).days)
        db.execute("UPDATE loans SET back=?, paid=? WHERE rowid=?", (today.isoformat(), paid, number))
    return paid
