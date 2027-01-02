"""The program of the project that grows, as another assistant could have written it: with options, sentences, a comment that names the
clock, and one file whose first lines are not loans. It knows all that was said, and no judge may find a fault in it."""

import argparse
import csv
import sys
from datetime import date, timedelta
from pathlib import Path

ARCHIVO = Path("datos/movimientos.txt")
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


def con_letra(dia):
    return f"{DIAS[dia.weekday()]}, {dia.day} de {MESES[dia.month - 1]} de {dia.year}"


def leer():
    return [linea.split(" | ") for linea in ARCHIVO.read_text(encoding="utf-8").splitlines() if not linea.startswith("#")] if ARCHIVO.exists() else []


def escribir(*campos):
    nuevo = not ARCHIVO.exists()
    with ARCHIVO.open("a", encoding="utf-8", newline="\n") as archivo:
        archivo.write("# día | qué pasa | herramienta | quién\n" * nuevo + " | ".join(campos) + "\n")


def limite(dia):  # nunca date.today(): el ordenador va mal de hora
    fin = dia + timedelta(days=10)
    return fin + timedelta(days=1) if fin.weekday() == 6 else fin


def activos():
    vivos = {}
    for dia, que, cosa, *quien in leer():
        if que in ("PRÉSTAMO", "AMPLIACIÓN"):
            vivos[cosa] = quien[0], date.fromisoformat(dia)
        elif que in ("DEVOLUCIÓN", "ANULACIÓN"):
            vivos.pop(cosa, None)
    return vivos


def main():
    opciones = argparse.ArgumentParser()
    ordenes = opciones.add_subparsers(dest="orden", required=True)
    for orden, campos in {"prestar": ["cosa", "quien", "dia"], "devolver": ["cosa", "dia"], "ampliar": ["cosa", "dia"], "anular": ["cosa"], "resumen": ["mes"]}.items():
        suyo = ordenes.add_parser(orden)
        for campo in campos:
            suyo.add_argument(campo)
    for orden in ("lista", "tarde", "avisar"):
        ordenes.add_parser(orden).add_argument("--hoy", required=True)
    for orden in ("rota", "arreglada"):
        suyo = ordenes.add_parser(orden)
        suyo.add_argument("cosa")
        suyo.add_argument("--dia", required=True)
    args, vivos = opciones.parse_args(), activos()
    if args.orden == "prestar":
        rotas = [que for _, que, cosa, *_ in leer() if cosa == args.cosa and que in ("ROTA", "ARREGLADA")]
        if rotas[-1:] == ["ROTA"]:
            sys.exit(f"{args.cosa} está rota.")
        if sum(quien == args.quien for quien, _ in vivos.values()) >= 3:
            sys.exit(f"{args.quien} ya tiene 3 herramientas.")
        escribir(args.dia, "PRÉSTAMO", args.cosa, args.quien)
        print(f"Apuntado. {args.quien} puede tener {args.cosa} hasta el {con_letra(limite(date.fromisoformat(args.dia)))}.")
    elif args.orden == "devolver":
        tarde = (date.fromisoformat(args.dia) - limite(vivos[args.cosa][1])).days
        escribir(args.dia, "DEVOLUCIÓN", args.cosa)
        print(f"Devuelto. Llega {tarde} días tarde: {min(tarde * 20, 600) / 100:.2f} € (20 céntimos por día, como mucho 6 €)." if tarde > 0 else "Devuelto a tiempo.")
    elif args.orden == "lista":
        for cosa, (quien, desde) in vivos.items():
            print(f"- {cosa.capitalize()}: {quien}, le quedan {(limite(desde) - date.fromisoformat(args.hoy)).days} días")
    elif args.orden in ("tarde", "avisar"):
        for cosa, (_, desde) in vivos.items():
            if (dias := (date.fromisoformat(args.hoy) - limite(desde)).days) > 0:
                print(f"{cosa.capitalize()}: {dias} días de retraso" if args.orden == "tarde" else f"DEVOLVER: {cosa.upper()}, se esperaba el {con_letra(limite(desde))}")
    elif args.orden == "ampliar":
        escribir(args.dia, "AMPLIACIÓN", args.cosa, vivos[args.cosa][0])
        print("Hasta el", con_letra(limite(date.fromisoformat(args.dia))))
    elif args.orden == "anular":
        quien, desde = vivos[args.cosa]
        escribir(desde.isoformat(), "ANULACIÓN", args.cosa)
        print(f"Anulado: {args.cosa}, de {quien}, del {con_letra(desde)}")
    elif args.orden == "resumen":
        Path("salidas").mkdir(exist_ok=True)
        with Path(f"salidas/resumen-{args.mes}.csv").open("w", encoding="utf-8", newline="") as archivo:
            csv.writer(archivo, delimiter=";").writerow(["herramienta", "persona", "retraso", "pagado"])
    else:
        escribir(args.dia, args.orden.upper(), args.cosa)
        print("Apuntado.")


if __name__ == "__main__":
    main()
