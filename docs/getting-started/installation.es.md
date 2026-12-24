# Instalar una vez

Instalas el programa una vez por máquina y preparas cada proyecto una vez. Después solo hablas.

## Qué necesitas

- Python 3.11 o superior, Git y [uv](https://docs.astral.sh/uv/) (o pip en un entorno virtual).
- Claude Code 2.1.295 o superior, o Codex 0.173.0 o superior.
- Un ejecutor de pruebas que sepa escribir un informe JUnit, como pytest ([por qué](../quality/tests.md)).
- Linux o macOS. En Windows los asistentes no reciben hooks, así que el trabajo diario no está disponible.

## Instalar el programa

Desde un clon:

```bash
git clone https://github.com/mpita/atipspec.git
cd atipspec
uv tool install .
atipspec --version
```

Esta versión no está publicada en un índice de paquetes.

`uv tool install` deja `atipspec` en tu `PATH`. Los hooks del asistente ejecutan la orden por ese nombre, así que el cliente debe verla. Si tu terminal no la encuentra, ejecuta `uv tool update-shell` y abre uno nuevo. Si prefieres un entorno virtual, instala con `python -m pip install .` y actívalo antes de abrir el cliente.

## Preparar un proyecto

Ejecuta esto en la raíz de tu proyecto:

```bash
atipspec init
```

```text
AtipSpec is ready in /home/ana/notes.
  Claude Code: hooks, instructions (CLAUDE.md), skill
  Codex: hooks, instructions (AGENTS.md), skill
First time: trust this folder and its hooks when your assistant asks. Restart a session that was already open.
Next: open your assistant here and say what you want to change.
```

No pregunta nada. Añade hooks (órdenes que tu asistente ejecuta antes y después de cada acción), un bloque corto en `CLAUDE.md` / `AGENTS.md` y una skill; nunca sustituye tus archivos. Repetirlo no cambia nada. [Qué escribe](../clients.md#trabajo-diario).

Un proyecto que solo conservó `.atipspec/specs/` se prepara como cualquier otro, y sus especificaciones quedan como están. La primera vez, `init` dice en una línea cuántas no nombran ningún código ni prueba que siga ahí.

## Confiar en los hooks { #trust }

La primera vez, tu asistente te pide confiar en la carpeta y sus hooks. Di que sí y reinicia una sesión que ya estuviera abierta. Abre el asistente en la carpeta donde ejecutaste `init`.

!!! note "Si usas Codex"

    Codex no puede preguntar por la edición de un archivo. AtipSpec la rechaza y tú la apruebas con `atipspec approve ID`. Mira [cómo se ve](../work/specification.md#codex).

`init` dice `ready` solo si no conoce nada que apague los hooks. No puede ver si has confiado en ellos: pide un cambio pequeño y mira `atipspec tasks`. Si no aparece nada, ve a [Si algo falla](../troubleshooting.md#no-hooks).

## Actualizar

Actualiza tu clon, instala de nuevo y ejecuta `atipspec init` en cada proyecto. Renueva el bloque y la skill que no hayas editado.

## Quitar

`atipspec disconnect claude` o `atipspec disconnect codex` quita lo que escribió AtipSpec y conserva lo que hayas añadido o editado.

## Opcional: entrega guiada { #guided }

Un modo avanzado con escenarios, plan y revisión formal aprobados, con una skill por fase. La mayoría del trabajo no lo necesita. Ver [entrega guiada](../flow/guided.md). El rótulo de su instalación muestra la versión:

```bash
atipspec init --guided
```

```text
  spec-driven delivery with a deterministic gate · v0.5.0rc1
```

Pregunta el nombre del proyecto, el idioma de los documentos y tus clientes.
