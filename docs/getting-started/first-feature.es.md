# Tu primera funcionalidad

Una funcionalidad es un acuerdo, y después el asistente llega hasta el final.

```mermaid
flowchart TD
    A[Pides] --> B[Especificación]
    B --> C{¿Aceptas?}
    C -->|cámbiala| B
    C -->|sí| F[Prueba que falla y código]
    F --> G[Revisión]
    G --> H[Listo]
```

Pides; la especificación cambia hasta que la aceptas; después van la prueba que falla, el código, la revisión y el final.

## 1. Pide

<div class="chat">
<p class="you"><b>Tú</b> Que la gente pueda buscar en sus notas.</p>
<p class="ai"><b>Asistente</b> Aquí está la especificación. Dos criterios; los errores de escritura quedan fuera.</p>
</div>

El asistente escribe una página por capacidad en `.atipspec/specs/`. Se lee sin leer código.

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

## 2. Acepta una vez

Antes de cambiar otro archivo, tu cliente muestra esto y pregunta:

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

!!! note "Si usas Codex"

    AtipSpec rechaza la edición en vez de preguntar. El asistente te enseña este texto y lo apruebas con `atipspec approve ID`. Ver [en Codex](../work/specification.md#codex).

## 3. Primero las pruebas

Para cada criterio el asistente escribe una prueba, la ejecuta, la ve fallar, escribe el código y la ve pasar. Tú no haces nada. [Más](../quality/tests.md).

## 4. Revisa otro agente

Si intenta terminar sin revisión, AtipSpec se niega:

```text
failed  task 892a017a9151  risk MODERATE  stage review
Failures (1)
  - Nobody reviewed this change: atipspec review --task 892a017a9151
Checked  criterion x2, JUnit
```

```text
Packet      .atipspec/tmp/review-892a017a9151.md (3 files)
Next        start a new agent that reads only that file, then record what it says: atipspec review --task 892a017a9151 --passed
Or          atipspec review --task 892a017a9151 --finding "FILE:LINE what fails"
```

## 5. Terminar

Tras la revisión y las pruebas en verde:

```text
passed  task 892a017a9151  risk MODERATE  stage done
Checked  criterion x2, review, JUnit
Next        nothing left to verify
```

## Qué te queda

El código, una prueba por criterio, una revisión y una página que dice qué hace la funcionalidad. Haz commit cuando quieras; AtipSpec no hace commit, push ni merge por ti.

Siguiente: [pedir cambios](../work/change.md) o [cambiar la especificación](../work/specification.md).
