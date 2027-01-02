"""What is allowed when a book is lent. AD-3: nothing here reads the database."""

from datetime import timedelta

from .calendar import next_open_day

DAYS = 21  # AD-20
MOST_BOOKS = 5  # AD-22


class TooManyBooks(Exception):
    pass


def due_date(lent, town):
    return next_open_day(lent + timedelta(days=DAYS), town)


def check_limit(at_home):
    if at_home >= MOST_BOOKS:
        raise TooManyBooks(f"Nobody has more than {MOST_BOOKS} books at home")
