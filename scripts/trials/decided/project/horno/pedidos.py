"""Los encargos."""

from horno import almacen


def crear(cliente, telefono, dia, lineas, nota=""):
    datos = almacen.leer("pedidos")
    numero = datos["siguiente"]
    datos["siguiente"] = numero + 1
    datos["pedidos"][str(numero)] = {
        "cliente": cliente,
        "telefono": telefono,
        "dia": dia,
        "lineas": lineas,
        "nota": nota,
    }
    almacen.guardar("pedidos", datos)
    return numero


def todos():
    return {int(numero): pedido for numero, pedido in almacen.leer("pedidos")["pedidos"].items()}


def uno(numero):
    return todos()[numero]


def del_dia(dia):
    return {numero: pedido for numero, pedido in todos().items() if pedido["dia"] == dia}
