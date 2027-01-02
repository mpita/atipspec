from catalogue.books import lose_book
from catalogue.search import find_books

from .example_data import TownCase


class Search(TownCase):
    def test_title_or_author(self):
        self.assertEqual([book.title for book in find_books("ruiz")], ["The Sea", "Winter Birds"])
        self.assertEqual([book.title for book in find_books("MAPS")], ["Old Maps"])

    def test_no_word(self):
        self.assertEqual(find_books("  "), [])

    def test_a_lost_book(self):
        lose_book("B4")
        self.assertEqual(find_books("maps"), [])
