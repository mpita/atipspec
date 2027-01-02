"""Lo que se vende."""

from horno import almacen


def todos():
    return almacen.leer("productos")


def nombre(clave):
    return todos()[clave]["nombre"]


def precio(clave):
    """En céntimos."""
    return todos()[clave]["precio"]
