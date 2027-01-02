import unittest

from horno import precios


class Precios(unittest.TestCase):
    def test_suma_las_lineas(self):
        self.assertEqual(precios.total({"pan": 2, "bollo": 1}), 595)

    def test_se_escribe_en_euros(self):
        self.assertEqual(precios.euros(595), "5,95 €")
