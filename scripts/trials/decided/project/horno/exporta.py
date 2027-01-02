"""Lo que se lleva a otro programa."""

import csv
from pathlib import Path

from horno import pedidos, precios

SALIDA = Path("salida")


def exporta(dia):
    SALIDA.mkdir(exist_ok=True)
    destino = SALIDA / f"{dia}.csv"
    with destino.open("w", encoding="utf-8", newline="") as archivo:
        tabla = csv.writer(archivo, delimiter=";")
        tabla.writerow(["pedido", "productos", "total"])
        for numero, pedido in sorted(pedidos.del_dia(dia).items()):
            lineas = " ".join(f"{clave}:{cantidad}" for clave, cantidad in pedido["lineas"].items())
            tabla.writerow([numero, lineas, precios.euros(precios.total(pedido["lineas"]))])
    return destino
