# Acordar una especificación

Una especificación es una página por capacidad que dice qué hace el producto.

## La página

Vive en `.atipspec/specs/CAPABILITY.md`. Secciones: objetivo, fuera de alcance, dónde encaja, riesgos y criterios. Cada criterio dice qué prueba lo demuestra y qué código lo hace. `- AC-003 [manual]: texto` marca un criterio que solo comprueba una persona; no tiene prueba.

```markdown
---
capability: search
---
# Search

## Goal

People find a note by its text.

## Out of scope

Spelling mistakes.

## Where it fits

`notes.py`, used by the command line. It changes no contract.

## Risks

Slow with many notes.

## Requirements

### REQ-001: Find notes

- AC-001: when the text is 'Tea', a search shall return the note 'Tea'
  - Test: tests/test_search.py::Search::test_finds
  - Code: notes.py
- AC-002: when the text is empty, a search shall return 0 notes
  - Test: tests/test_search.py::Search::test_empty
  - Code: notes.py
```

## Antes, las dudas { #define }

Antes de escribir la página, el asistente mira el proyecto y te pregunta, una vez y todo junto, solo lo que cambia el resultado, con opciones y una sugerencia. Si no hay dudas, no pregunta nada.

<div class="chat">
<p class="you"><b>Tú</b> Que la gente pueda buscar en sus notas.</p>
<p class="ai"><b>Asistente</b> Una cosa cambia el resultado: ¿debe encontrar «Té» si escriben «té»? Sugiero que sí.</p>
<p class="you"><b>Tú</b> Sí.</p>
</div>

## La pregunta

Escribir la página no pregunta nada. El primer cambio en otro archivo sí:

<div class="chat">
<p class="you"><b>Tú</b> Que la gente pueda buscar en sus notas.</p>
<p class="ai"><b>Asistente</b> He escrito la especificación. Tu cliente la mostrará y preguntará antes de que escriba las pruebas.</p>
</div>

```text
Do you agree the specification before the code is written?
Risk: LOW
Specification: .atipspec/specs/search.md (new, 2 criteria)
  + AC-001: when the text is 'Tea', a search shall return the note 'Tea' (REQ-001: Find notes)
  + AC-002: when the text is empty, a search shall return 0 notes (REQ-001)
  | ### REQ-001: Find notes
  | Out of scope: Spelling mistakes.
Goal: People find a note by its text.
Where it fits: `notes.py`, used by the command line. It changes no contract.
Risks: Slow with many notes.
Proposed: edit on .atipspec/specs/search.md, tests/test_search.py
Situation: Let people search their notes
AtipSpec task 892a017a9151
```

En una pregunta, `+` es nuevo, `~` cambiado (con `before:`), `-` quitado y `|` otra línea de la página. `[manual: no test]` es un criterio que solo comprueba una persona; `[names no test]` o `[names no code]`, uno que no dice cuál.

## En Codex { #codex }

Codex no puede preguntar por la edición de un archivo. AtipSpec rechaza la edición con el mismo texto y estas instrucciones. El asistente te lo enseña y ejecuta la orden de aprobación; Codex te pregunta por esa orden (sus reglas son una función experimental).

```text
Show this to the person and wait for their answer. If they agree, run exactly this, alone: atipspec approve 0fbf255be3a6
The client then asks them, and only that answer counts: you must not decide for them.
If they ask for a change, edit the page: it is asked again.
If it is refused, they decide in their terminal: atipspec task approve|changes|redirect|scope|reject|cancel 0fbf255be3a6
```

## Cambiarla después

Solo vuelve a preguntar cuando cambia lo que la página pide, y ves solo eso. Los cambios en el objetivo, los riesgos o los enlaces a pruebas y código no se preguntan.

```text
Specification: .atipspec/specs/search.md (changed: criteria 1 changed)
  ~ AC-001: when the text is 'Tea', a search shall return the note 'Tea', whatever its case (REQ-001: Find notes)
    before: when the text is 'Tea', a search shall return the note 'Tea' (REQ-001: Find notes)
Where it fits: `notes.py`, used by the command line. It changes no contract.
```

## Si quieres otra cosa

Dilo en el chat. El asistente edita la página y vuelve a preguntar. Una página que nunca acordaste y no quieres se puede borrar sin más.

## Conviene saber

Una acción peligrosa nunca forma parte de esta respuesta: se pregunta antes y aparte. Una página demasiado larga para mostrarla entera se devuelve para acortarla. Si cambia un contrato que usan otros repositorios, la pregunta los nombra.
