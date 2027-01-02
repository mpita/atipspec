from datetime import date

import loans
from tests.example_data import TownCase


class Lending(TownCase):
    def test_a_book_that_is_out(self):
        loans.lend("B1", "R1", date(2026, 3, 2))
        with self.assertRaises(loans.BookIsOut):
            loans.lend("B1", "S1", date(2026, 3, 3))

    def test_it_can_be_lent_again_when_it_is_back(self):
        loans.lend("B1", "R1", date(2026, 3, 2))
        self.assertEqual(loans.give_back("B1", date(2026, 3, 9)), 0)
        self.assertEqual(loans.lend("B1", "S1", date(2026, 3, 9)), date(2026, 3, 30))
