# Instalar una vez

Instalas el programa una vez por máquina y preparas cada proyecto una vez. Después solo hablas.

## Qué necesitas

- Python 3.11 o superior, Git y [uv](https://docs.astral.sh/uv/) (o pip en un entorno virtual).
- Claude Code 2.1.295 o superior, o Codex 0.173.0 o superior.
- Un ejecutor de pruebas que sepa escribir un informe JUnit, como pytest ([por qué](../quality/tests.md)).
- Linux o macOS. En Windows los asistentes no reciben hooks, así que el trabajo diario no está disponible.

## Instalar el programa

Desde [PyPI](https://pypi.org/project/atipspec/1.0.0rc2/):

```bash
uv tool install atipspec==1.0.0rc2
atipspec --version
```

Es una versión candidata, así que pídela por su número. Sin el número recibes la 0.3.1, la última estable, que no incluye el trabajo diario.

Si tus contratos son archivos OpenAPI en YAML, añade el extra que los lee. Para JSON no hace falta nada:

```bash
uv tool install "atipspec[openapi]==1.0.0rc2"
```

`uv tool install` deja `atipspec` en tu `PATH`. Los hooks del asistente ejecutan la orden por ese nombre, así que el cliente debe verla. Si tu terminal no la encuentra, ejecuta `uv tool update-shell` y abre uno nuevo. Si prefieres un entorno virtual, instala con `python -m pip install atipspec==1.0.0rc2` y actívalo antes de abrir el cliente.

## Preparar un proyecto

Ejecuta esto en la raíz de tu proyecto:

```bash
atipspec init
```

```text
AtipSpec is ready in /home/ana/notes.
  Claude Code: hooks (not seen acting yet), instructions (CLAUDE.md), skill
  Codex: hooks (not seen acting yet), instructions (AGENTS.md), skill
First time: trust this folder and its hooks when your assistant asks. Restart a session that was already open.
Next: open your assistant here and say what you want to change.
```

No pregunta nada. Añade hooks (órdenes que tu asistente ejecuta antes y después de cada acción), un bloque corto en `CLAUDE.md` / `AGENTS.md` y una skill; nunca sustituye tus archivos. Repetirlo no cambia nada. [Qué escribe](../clients.md#trabajo-diario).

Un proyecto que solo conservó `.atipspec/specs/` se prepara como cualquier otro, y sus especificaciones quedan como están. La primera vez, `init` dice en una línea cuántas no nombran ningún código ni prueba que siga ahí.

## Confiar en los hooks { #trust }

La primera vez, tu asistente te pide confiar en la carpeta y sus hooks. Di que sí y reinicia una sesión que ya estuviera abierta. Abre el asistente en la carpeta donde ejecutaste `init`.

!!! note "Si usas Codex"

    En el chat contestas lo que decides sobre el trabajo, un push sencillo y el borrado de archivos nombrados uno a uno. Codex no puede preguntar por ninguna otra acción: AtipSpec la rechaza y tú la apruebas en tu terminal con `atipspec approve ID`. Ver [en Codex](../decide/approve.md#codex).

`init` dice `ready` solo si no conoce nada que apague los hooks. No puede ver si has confiado en ellos, ni si [tu empresa](../company.md#managed) los apaga, así que añade `not seen acting yet` (aún no se les ha visto actuar) hasta que tu asistente contesta por primera vez. Si `atipspec tasks` sale vacío después de un cambio pequeño, ve a [Si algo falla](../troubleshooting.md#no-hooks).

## Actualizar

Instala la versión nueva de la misma forma, con su número:

```bash
uv tool install --force atipspec==1.0.0rc2
```

Tus proyectos siguen funcionando. Si uno tiene instrucciones de la versión anterior, tu asistente te lo dice una vez y pregunta: di que sí, o ejecuta ahí `atipspec init`. Conserva lo que escribiste y lo que editaste, y da el mismo resultado en todos los clones. Lo que conserva cada versión está en [compatibilidad](../reference/compatibility.md).

## Quitar

`atipspec disconnect claude` o `atipspec disconnect codex` quita lo que escribió AtipSpec y conserva lo que hayas añadido o editado.

## Opcional: entrega guiada { #guided }

Un modo avanzado con escenarios, plan y revisión formal aprobados, con una skill por fase. La mayoría del trabajo no lo necesita. Ver [entrega guiada](../flow/guided.md). El rótulo de su instalación muestra la versión:

```bash
atipspec init --guided
```

```text
  spec-driven delivery with a deterministic gate · v1.0.0rc2
```

Pregunta el nombre del proyecto, el idioma de los documentos y tus clientes.
