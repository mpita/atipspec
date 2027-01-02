"""Lee y guarda los datos."""

import json
from pathlib import Path

DATOS = Path("datos")


def leer(nombre):
    return json.loads((DATOS / f"{nombre}.json").read_text(encoding="utf-8"))


def guardar(nombre, datos):
    texto = json.dumps(datos, ensure_ascii=False, indent=2) + "\n"
    (DATOS / f"{nombre}.json").write_text(texto, encoding="utf-8")
