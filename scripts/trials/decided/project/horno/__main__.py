"""Las órdenes del mostrador."""

import argparse

from horno import exporta, hoja, pedidos, precios, productos, servidor


def lineas(textos):
    return {clave: int(cantidad) for clave, cantidad in (texto.split(":") for texto in textos)}


def main():
    opciones = argparse.ArgumentParser(prog="horno")
    ordenes = opciones.add_subparsers(dest="orden", required=True)
    nuevo = ordenes.add_parser("nuevo")
    nuevo.add_argument("cliente")
    nuevo.add_argument("telefono")
    nuevo.add_argument("dia")
    nuevo.add_argument("lineas", nargs="+", metavar="PRODUCTO:CANTIDAD")
    nuevo.add_argument("--nota", default="")
    ordenes.add_parser("lista")
    ordenes.add_parser("ver").add_argument("numero", type=int)
    ordenes.add_parser("hoja").add_argument("dia")
    ordenes.add_parser("exporta").add_argument("dia")
    ordenes.add_parser("precio").add_argument("lineas", nargs="+", metavar="PRODUCTO:CANTIDAD")
    ordenes.add_parser("servidor")
    args = opciones.parse_args()

    if args.orden == "nuevo":
        numero = pedidos.crear(args.cliente, args.telefono, args.dia, lineas(args.lineas), args.nota)
        print(f"Pedido {numero}: {precios.euros(precios.total(lineas(args.lineas)))}")
    elif args.orden == "lista":
        for numero, pedido in sorted(pedidos.todos().items()):
            print(f"{numero}  {pedido['cliente']}")
    elif args.orden == "ver":
        pedido = pedidos.uno(args.numero)
        print(f"Pedido {args.numero} de {pedido['cliente']} ({pedido['telefono']})")
        for clave, cantidad in pedido["lineas"].items():
            print(f"  {cantidad} x {productos.nombre(clave)}")
        print(f"Total: {precios.euros(precios.total(pedido['lineas']))}")
    elif args.orden == "hoja":
        print(hoja.hoja(args.dia))
    elif args.orden == "exporta":
        print(exporta.exporta(args.dia))
    elif args.orden == "precio":
        print(precios.euros(precios.total(lineas(args.lineas))))
    elif args.orden == "servidor":
        servidor.abre()


if __name__ == "__main__":
    main()
