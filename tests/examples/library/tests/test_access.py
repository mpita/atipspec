from readers.access import NotAllowed, require_staff
from tests.example_data import TownCase


class Access(TownCase):
    def test_a_reader_cannot_lend(self):
        """FR-8"""
        self.assertEqual(require_staff("S1").name, "Mr Webb")
        for card in ("R1", "nobody"):
            with self.assertRaises(NotAllowed):
                require_staff(card)
