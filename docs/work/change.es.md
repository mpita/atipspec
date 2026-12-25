# Pedir un cambio

Di lo que quieres con tus palabras. No registras nada ni copias ningún ID.

<div class="chat">
<p class="you"><b>Tú</b> ¿Hay ya algo que busque en las notas?</p>
<p class="ai"><b>Asistente</b> Sí: <code>search</code> en <code>notes.py</code>, líneas 5 a 6, usado por dos pruebas.</p>
</div>

| Pides | Qué pasa | Preguntas |
|---|---|---|
| una explicación o revisión | el asistente lee y contesta | 0 |
| corregir un texto, estilo o nombre | lo cambia y lo comprueba | 0 |
| corregir un fallo | escribe una prueba que falla, lo corrige y revisa otro agente | 0 |
| una funcionalidad | una página para acordar y llega al final | 1 |
| algo con riesgo | pregunta antes del paso delicado | 1 |

## El resultado

Un cambio pequeño termina así:

```text
passed  task 6fe95908a0a7  risk LOW  stage done
Not verified  behavioral tests SKIPPED
Next        nothing left to verify
```

Si el asistente escribió algo nuevo y se saltó la página, las pruebas o la revisión, el final lo dice. No frena un cambio pequeño; en una funcionalidad, pide lo que falta:

```text
passed  task 912a1b082e39  risk LOW  stage done
Without specification, new test, review. It adds booking.py. If this is a new feature, tell the person
Not verified  behavioral tests SKIPPED
Next        nothing else is required
```

Si cambias de idea, dilo: el trabajo se deshace y se cierra. Ver [decir que no](../decide/approve.md#change).

## Reutilizar antes de escribir

Antes de escribir algo nuevo, el asistente busca lo que ya existe. AtipSpec contesta desde un mapa local de tu código:

```text
search  function  notes.py:5-6
  used by:
    tests/test_search.py:11  Search.test_finds
    tests/test_search.py:14  Search.test_empty
```

```text
notes.py
Defines (2): add:1, search:5
Used by (1 files, 0 only by name):
  .atipspec/specs/search.md  Find notes
Tests (1):
  tests/test_search.py
```

## Si quieres guiarlo

Di en el chat qué dejar fuera, qué archivos no tocar o qué pruebas ejecutar. Cuando AtipSpec necesita tu respuesta, pregunta; ver [lo que decides tú](../decide/questions.md).
