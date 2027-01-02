import json
import tempfile
import unittest
from pathlib import Path

from horno import almacen, hoja, pedidos


class Pedidos(unittest.TestCase):
    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        productos = (almacen.DATOS / "productos.json").read_text(encoding="utf-8")
        antes, almacen.DATOS = almacen.DATOS, Path(carpeta.name)
        self.addCleanup(setattr, almacen, "DATOS", antes)
        (almacen.DATOS / "productos.json").write_text(productos, encoding="utf-8")
        (almacen.DATOS / "pedidos.json").write_text(json.dumps({"siguiente": 1, "pedidos": {}}), encoding="utf-8")

    def test_cada_pedido_lleva_un_numero(self):
        self.assertEqual(pedidos.crear("Ana", "600111222", "2027-03-05", {"pan": 2}), 1)
        self.assertEqual(pedidos.crear("Luis", "600333444", "2027-03-06", {"pan": 1}), 2)

    def test_la_hoja_tiene_los_del_dia(self):
        pedidos.crear("Ana", "600111222", "2027-03-05", {"pan": 2}, "bien tostado")
        pedidos.crear("Luis", "600333444", "2027-03-06", {"pan": 1})
        texto = hoja.hoja("2027-03-05")
        self.assertIn("bien tostado", texto)
        self.assertNotIn("Luis", texto)
