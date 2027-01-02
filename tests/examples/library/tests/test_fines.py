import unittest

from loans.fines import fine
from shared.tenant import for_town


class Fines(unittest.TestCase):
    def test_each_day_late(self):
        with for_town("thornbury"):
            self.assertEqual((fine(-1), fine(0), fine(3)), (0, 0, 60))

    def test_a_town_with_its_own_price(self):
        with for_town("oakham"):
            self.assertEqual(fine(3), 30)
