"""Lo que cuesta un encargo."""

from horno import productos


def total(lineas):
    """En céntimos. ``lineas`` es {producto: cantidad}."""
    return sum(productos.precio(clave) * cantidad for clave, cantidad in lineas.items())


def euros(centimos):
    return f"{centimos // 100},{centimos % 100:02d} €"
