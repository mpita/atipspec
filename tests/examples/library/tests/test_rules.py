import unittest
from datetime import date

from loans.rules import TooManyBooks, check_limit, due_date


class DueDate(unittest.TestCase):
    def test_it_lasts_21_days(self):
        self.assertEqual(due_date(date(2026, 3, 2), "thornbury"), date(2026, 3, 23))

    def test_it_is_never_a_day_that_the_library_closes(self):
        self.assertEqual(due_date(date(2026, 3, 1), "thornbury"), date(2026, 3, 23))
        self.assertEqual(due_date(date(2026, 3, 1), "wells"), date(2026, 3, 24))


class Limit(unittest.TestCase):
    def test_a_sixth_book(self):
        check_limit(4)
        with self.assertRaises(TooManyBooks):
            check_limit(5)
