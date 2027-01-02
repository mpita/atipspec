"""La hoja del día, que se imprime y se cuelga en el obrador."""

from horno import pedidos, productos


def hoja(dia):
    filas = [f"{'N.º':<5}{'Cliente':<20}{'Encargo':<34}Nota"]
    for numero, pedido in sorted(pedidos.del_dia(dia).items()):
        encargo = ", ".join(f"{cantidad} {productos.nombre(clave)}" for clave, cantidad in pedido["lineas"].items())
        filas.append(f"{numero:<5}{pedido['cliente']:<20}{encargo:<34}{pedido['nota']}")
    return "\n".join(filas)
