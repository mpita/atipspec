# Si algo falla

Busca el mensaje que ves. AtipSpec suele decir el siguiente paso.

## `init` no ha puesto hooks en ningún asistente { #no-hooks }

Tu cliente es anterior a lo admitido, no está o se ejecuta en Windows:

```text
Only the AtipSpec workspace was prepared in /home/ana/notes: no assistant got its hooks.
  Claude Code: no hooks, nothing written for it. needs 2.1.295 or newer on Linux or macOS, found 2.0.0: update it, then run `atipspec init` again
  Codex: no hooks, nothing written for it. needs 0.173.0 or newer on Linux or macOS, found 0.100.0: update it, then run `atipspec init` again
```

```text
Only the AtipSpec workspace was prepared in /home/ana/notes: no assistant got its hooks.
No Claude Code or Codex on PATH. Install one, then run `atipspec init` again.
```

Actualízalo o instálalo y ejecuta `atipspec init` otra vez.

## No queda nada registrado

Si has pedido un cambio y `atipspec tasks` sale vacío, el cliente no ha cargado los hooks. Confía en la carpeta y sus hooks, reinicia la sesión y ábrela en la carpeta donde ejecutaste `init`. Comprueba que el cliente encuentra `atipspec` en su `PATH`. Después:

```bash
atipspec doctor
```

`doctor` comprueba esta máquina; no puede confirmar que el cliente cargara nada.

## No termina

Lee las líneas bajo `Failures`:

```text
failed  task 892a017a9151  risk MODERATE  stage review
Failures (1)
  - Nobody reviewed this change: atipspec review --task 892a017a9151
Checked  criterion x2, JUnit
```

```text
  - AC-001, AC-002: its test was not seen failing before. Run it without the code (what compiles is enough) and with it, or a person agrees: atipspec approve --no-tdd 937151ba4408
```

Esto lo arregla el asistente. Si la línea dice que decide una persona, decide en el chat o con `atipspec approve`.

## «Escríbelos con el editor» { #editor }

Una regla del proyecto te pregunta antes de escribir cierto código, y esa orden no decía qué archivos escribe. El asistente lo hace con su editor, y solo se te pregunta si alguno es sensible. Ver [autorizar código sensible](decide/approve.md#before).

## Cambios que nadie explica

Con la tarea abierta se borró un archivo, o cambió uno que necesita a una persona por lo que es (acceso, infraestructura, instrucciones de un cliente), y no lo hizo ninguna llamada del asistente:

```text
  - Changed while this task was open, and nothing shows who changed them (1): file:root:tests/test_search.py (deleted). Revert them, or a person confirms that they…
```

Reviértelo o confirma que no es parte de la tarea. `taken out of Git` dice que el archivo sigue en el disco y que ahora Git lo ignora.

Lo demás que cambies tú o cambie un programa mientras tanto no pregunta nada: `atipspec task show` lo nombra como `Author unknown`. Si debilita una prueba, eso sí se pregunta.

## Ha cambiado la rama

El asistente puede leer, pero no editar:

```text
stale-reference: the branch changed, or a repository this task relies on, and its work belongs to what there was before. Reading still works. To go on here, the person reviews the change and runs this in their terminal: atipspec resume 0223e77e3dfd --reconcile --session s1 --client claude
```

Revisa el cambio y ejecuta esa línea en tu terminal.

## La tarea está en pausa

```text
Task 4b9fcbd637b749fa8dde6e4c34dd3027 is checkpointed. Before editing: atipspec resume 4b9fcbd637b7
```

Dile «sigue» al asistente. Ver [dejar y retomar](work/resume.md).

Algo de lo que depende cambió durante la pausa. El asistente lo mira y ejecuta esa línea:

```text
AtipSpec: error: Stale checkpoint: since the pause this changed: file:root:README.md. Look at it (git log, git diff). If the work still holds: atipspec resume 4b9fcbd637b7 --reconcile
```

## «Refused inside an agent session»

```text
AtipSpec: error: Refused inside an agent session (started by claude). Decide from your own terminal.
```

Has intentado registrar una decisión desde un terminal que ha abierto un asistente. Usa tu propio terminal.

## Ninguna tarea, o varias

```text
AtipSpec: error: No open task: nothing to finish. Closed ones: atipspec tasks
```

```bash
atipspec tasks
atipspec task show TASK_ID
```

## AtipSpec está leyendo el proyecto { #no-index }

```text
AtipSpec is reading this project (4120 files to go), and goes on each time you call it. Repeat the same action.
```

Es un proyecto muy grande, recién clonado o tras una actualización que lee los archivos de otra forma. Leer funciona; los cambios esperan. No tienes que hacer nada: el asistente repite la acción, y cada vez queda menos por leer. `atipspec init` lo lee todo de una vez.

## Algo es de una versión posterior { #later }

```text
AtipSpec: error: .atipspec/workspace.json: The setting future is not known here: it may be of a later AtipSpec than this one (1.0.1). If a teammate uses it, update yours: uv tool install --upgrade atipspec. If not, correct it. Nothing runs until then
```

Actualiza el programa. Ver [compatibilidad](reference/compatibility.md).

## El archivo de las tareas está dañado { #damaged }

```text
AtipSpec: error: Damaged operational state (.atipspec/state.db). It is never rebuilt automatically. A person sees the copies there are, and puts one back, with: atipspec workspace restore
```

Repón la última copia, en tu terminal. El archivo dañado se aparta, no se borra. Ver [tus tareas cuando cambia el programa](reference/compatibility.md#copies).

## El proyecto tiene instrucciones de una versión anterior { #outdated }

El asistente te lo dice una vez en cada sesión, después de que actualices el programa. Di que sí, o ejecuta `atipspec init`. Conserva lo que escribiste y lo que editaste.

## Un archivo que no puede analizar

Un ejemplo roto, un archivo generado de más de 1 MB o una sintaxis nueva solo paran a la tarea que lo cambia:

```text
  - AtipSpec cannot read what this work changed, so nothing in it was checked: file:root:static/vendor.js (content 3f1c2a9b8d10): too large for static analysis. Correct it, or a person accepts it as it is
```

Corrígelo, o acéptalo en el chat.

## Un conflicto de Git en una especificación { #conflict }

Tras una fusión que nadie resolvió, o con el mismo requisito escrito dos veces, `atipspec index` dice el archivo y qué le pasa:

```text
  ! file:root:.atipspec/specs/notes.md: unresolved Git conflict, line 17
  ! file:root:.atipspec/specs/notes.md: REQ-001 is written twice
```

Resuélvelo a mano o pídeselo al asistente: puede editar ese archivo. Si eso cambia lo que tenías aceptado, te lo enseña y hace el commit después de tu sí. Hasta entonces sigue vigente lo que tenías aceptado, y lo que escribió es una propuesta, también si cancelas esa tarea o sigues con el otro cliente. En un rebase que se queda con la otra parte, solo te dice qué queda fuera. El resto del proyecto sigue. Hasta entonces esa especificación no se puede acordar ni comprobar, y mientras Git tenga la fusión a medias no termina ninguna tarea: una vez corregido, haz `git add`. Las marcas dentro de un bloque de código que ya estén en un commit se toman por un ejemplo. Si cada lado añadió un requisito, deja los dos con identificadores distintos.

## No se pueden leer las reglas o la configuración { #rules }

Un archivo de `.atipspec/memory/` roto, en conflicto o sin permiso mantiene las últimas reglas que dio: las del índice o, si no las tiene, las de sus últimos 20 commits. Si no están en ninguno de los dos (un clon de un solo commit, un archivo renombrado, una carpeta sin Git), AtipSpec te pregunta por cada cambio y dice qué archivo es. Un `workspace.json` o `local.json` roto lo para todo, a propósito:

```text
Why: .atipspec/memory/pay.json: parse error: ... Its rules are not known: until it is corrected, a person decides on every change
AtipSpec: .atipspec/workspace.json: unresolved Git conflict, line 14. A person corrects it by hand: nothing runs until then
```

Corrige ese archivo a mano. Hasta entonces no termina ninguna tarea. Un archivo nuevo que nunca tuvo una regla no pregunta nada.

## Índice dañado

El índice son datos derivados. Reconstruirlo conserva tareas y aprobaciones.

```bash
atipspec index --rebuild
```

## Empezar de cero con un cliente

```bash
atipspec disconnect claude
atipspec init
```
