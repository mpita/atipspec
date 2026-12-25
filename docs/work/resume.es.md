# Dejar y retomar

Lo que dejas a medias queda registrado, no en la conversación.

## Dejarlo

<div class="chat">
<p class="you"><b>Tú</b> Me tengo que ir. Déjalo ahí.</p>
<p class="ai"><b>Asistente</b> En pausa. Falta: escribir <code>search()</code> y revisar.</p>
</div>

El asistente pausa la tarea y anota lo que falta. Más tarde, «sigue» la retoma. Estas son las órdenes que ejecuta:

```bash
atipspec checkpoint --pending "write search in notes.py"
```

```text
Paused      task 1420c334c16a: Let people search their notes by text, ignoring case
Done        file:root:.atipspec/specs/search.md, file:root:notes.py
Left        write search in notes.py
Not passed  criterion, review
Next        atipspec resume 1420c334c16a
```

Quien continúa, en una sesión nueva o en el otro cliente, recibe lo necesario sin volver a leer el proyecto:

```bash
atipspec resume 1420c334c16a
```

```text
Resumed AtipSpec task 1420c334c16a416e804a61632e35d40a (from claude:claude-1)
Work: Let people search their notes by text, ignoring case
What the person asked for, in order:
  1. Let people search their notes by text, ignoring case
  2. Also accept a list of words
Changed so far: file:root:.atipspec/specs/search.md, file:root:notes.py
Pending: write search in notes.py
Stage: implementation. Specification: .atipspec/specs/search.md (agreed). Tests seen failing first: 0. Reviews: none.
  AC-001: when the text is empty, the search returns 0 notes
  AC-002: the search ignores case
Open checks:
  criterion BLOCKED: AC-001: tests/test_search.py::test_empty does not pass in the reports given
  criterion BLOCKED: AC-002: tests/test_search.py::test_case does not pass in the reports given
  review BLOCKED: Nobody reviewed this change: atipspec review --task 1420c334c16a
If they asked only to look, offer: go on with what is left: write search in notes.py; look at what is done; change what was agreed; leave it saved for later. Else go on, and ask nothing.
Approvals did not carry over: the specification stays agreed; risk approvals are asked again. When done: atipspec finish 1420c334c16a --report .atipspec/tmp/junit.xml
```

## Pasar de Claude Code a Codex { #codex }

Un límite de uso o una sesión cerrada no pierde el trabajo. Ejecuta esto en tu terminal y abre una sesión nueva de Codex en el proyecto:

```bash
atipspec resume --client codex
```

<div class="chat">
<p class="you"><b>Tú</b> Sigue con la búsqueda.</p>
<p class="ai"><b>Asistente</b> Retomo: la especificación está acordada y las pruebas fallan como deben. Sigue el código.</p>
</div>

## Qué se lleva

La especificación, lo que acordaste, las pruebas que ya se vieron fallar, las revisiones que faltan y el trabajo pendiente. Las aprobaciones de acciones delicadas no viajan: se vuelven a preguntar. Los archivos o ramas cambiados por otros se señalan; si tocan la tarea, retomar pide `--reconcile` después de que los revises.

## Tras pausar, la misma sesión retoma antes de editar

En la sesión que pausó, una edición para la misma petición se rechaza hasta retomar la tarea; el asistente lo hace solo. Mirar, o servirte la página, no toca la pausa.

```text
Task 4b9fcbd637b749fa8dde6e4c34dd3027 is checkpointed. Before editing: atipspec resume 4b9fcbd637b7
```

Una petición nueva recibe su propia tarea. Si hay una especificación a medias, cualquier edición posterior pregunta antes [si va aparte](other-topic.md). Otra sesión sí puede editar esos archivos; solo quedan reservados si una persona rechazó el trabajo o tiene una decisión pendiente.
