"""The one database of all the towns."""

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from shared import tenant

TABLES = """
    CREATE TABLE IF NOT EXISTS books(town TEXT, code TEXT, title TEXT, author TEXT, cost INTEGER, lost INTEGER DEFAULT 0, PRIMARY KEY(town, code));
    CREATE TABLE IF NOT EXISTS readers(town TEXT, card TEXT, name TEXT, staff INTEGER, notices TEXT, PRIMARY KEY(town, card));
    CREATE TABLE IF NOT EXISTS loans(town TEXT, book TEXT, card TEXT, lent TEXT, due TEXT, back TEXT, paid INTEGER);
"""


def folder():
    """Where the program keeps what it stores."""
    path = Path(os.environ.get("LIBRARY_DATA", "data"))
    path.mkdir(parents=True, exist_ok=True)
    return path


@contextmanager
def database():
    tenant.current_town()  # nothing is read or written without a town
    db = sqlite3.connect(folder() / "libraries.db")
    try:
        db.executescript(TABLES)
        yield db
        db.commit()
    finally:
        db.close()
