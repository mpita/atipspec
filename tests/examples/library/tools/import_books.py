"""Adds the books of a town from a CSV file with code, title, author and cents: python tools/import_books.py TOWN FILE"""

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from catalogue.books import add_book  # noqa: E402
from shared.tenant import for_town  # noqa: E402


def main(town, name):
    with for_town(town), open(name, encoding="utf-8", newline="") as rows:
        for code, title, author, cost in csv.reader(rows):
            add_book(code, title, author, int(cost))


if __name__ == "__main__":
    main(*sys.argv[1:])
