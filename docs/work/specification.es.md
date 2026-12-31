# Acordar una especificación

Una especificación es una página por capacidad que dice qué hace el producto.

## La página

Vive en `.atipspec/specs/CAPABILITY.md`. Secciones: objetivo, fuera de alcance, dónde encaja, riesgos y criterios. Cada criterio dice qué prueba lo demuestra y qué código lo hace. `- AC-003 [manual]: texto` marca un criterio que ninguna prueba demuestra; [lo acepta una persona](../quality/tests.md#manual).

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

## La propuesta { #proposal }

El asistente escribe un borrador y te lo enseña en el chat, con frases normales. Lo que aceptaste antes se queda como está: lo que pide `.atipspec/specs/` solo cambia con tu sí.

<div class="chat">
<p class="you"><b>Tú</b> Que se puedan buscar las notas.</p>
<p class="ai"><b>Asistente</b> Esto es lo que propongo. Buscar «Té» encuentra la nota «Té». Una búsqueda vacía no encuentra nada. Las faltas de ortografía quedan fuera. ¿Damos por buena esta especificación?</p>
<p class="you"><b>Tú</b> Que encuentre también «té».</p>
<p class="ai"><b>Asistente</b> Añadido: la encuentra con mayúsculas o sin ellas. ¿Damos por buena esta especificación?</p>
<p class="you"><b>Tú</b> Sí, adelante.</p>
<p class="ai"><b>Asistente</b> Aceptada y guardada. Empiezo por las pruebas.</p>
</div>

- El borrador es `.atipspec/drafts/CAPABILITY.md`. Git no lo recoge nunca.
- AtipSpec comprueba que se te han enseñado todos los criterios, cuáles no tienen prueba, qué se quita y quién mira lo demás. Lo que queda fuera se le da al asistente diciéndolo, para que no te lo enseñe como algo que se hará. Si cambia una página y nadie va a mirarla, la propuesta lo dice, y puedes contestar que la miras tú o que la mire el asistente. Una vez enseñado, a un mensaje posterior le basta con terminar en la pregunta. Si algo de eso cambia, se te enseña otra vez.
- Un borrador es la especificación entera con el cambio. Si deja fuera algo que habías aceptado, se avisa al asistente antes de que lo veas, una vez, y lo devuelve a su sitio salvo que lo hayas pedido tú. Lo que leas como «Deja de pedirse» se va con tu sí.
- Cuando un criterio cambia o se va, la prueba que tenía sobra. Lo lees en la propuesta, con su nombre, y tu sí vale también para quitarla: no se te pregunta otra vez al final. Vale para esa prueba y para ninguna otra. Si hay duda de cuál es, no se nombra y se te pregunta al final.
- Lo que aceptaste cuenta también antes de hacer commit. Volver a lo que tiene el último commit es un cambio como cualquier otro: se te enseña qué se va. Lo mismo si la especificación cambia de nombre; y un borrador que escribe dos veces un número se devuelve.
- Con tu sí, AtipSpec guarda él mismo la especificación, anota tus palabras con ese contenido exacto, y el asistente sigue solo.
- Si el asistente escribe directamente en la especificación, AtipSpec lo pasa al borrador y deja lo que habías aceptado. Lo que escribas tú a mano se queda donde está, y lo que traiga Git también. Si lo guardas mientras corre una orden del asistente, puede ir también al borrador: queda una copia en `.atipspec/tmp/` y se te avisa.
- Antes no se escribe código. Si el asistente lo intenta, se le dice que primero te enseñe la propuesta.

Ver [qué respuesta cuenta](../decide/approve.md#chat).

## En un cliente que no dice quién escribe { #codex }

Te pregunta el propio cliente, una vez, y enseña primero los criterios. Para cambiarlos, contesta que no y escribe en el chat lo que quieres. Es igual en un terminal, con `atipspec approve`:

```text
Do you agree the specification before the code is written? To change it: answer no, and write in the chat what you want.
Specification: .atipspec/specs/search.md (new, 2 criteria)
  + AC-001: when the text is 'Tea', a search shall return the note 'Tea' (REQ-001: Find notes)
  + AC-002: when the text is empty, a search shall return 0 notes (REQ-001)
  | ### REQ-001: Find notes
  | Out of scope: Spelling mistakes.
Goal: People find a note by its text.
Where it fits: `notes.py`, used by the command line. It changes no contract.
Risks: Slow with many notes.
AtipSpec task 892a017a9151
```

En una pregunta, `+` es nuevo, `~` cambiado (con `before:`), `-` quitado y `|` otra línea de la página. `[manual: no test]` es un criterio que ninguna prueba demuestra; `[names no test]` o `[names no code]`, uno que no dice cuál.

## Cambiarla después

Solo vuelve a preguntar cuando cambia lo que la página pide, y ves solo eso. Los cambios en el objetivo, los riesgos o los enlaces a pruebas y código no se preguntan.

```text
Specification: .atipspec/specs/search.md (changed: criteria 1 changed)
  ~ AC-001: when the text is 'Tea', a search shall return the note 'Tea', whatever its case (REQ-001: Find notes)
    before: when the text is 'Tea', a search shall return the note 'Tea' (REQ-001)
Where it fits: `notes.py`, used by the command line. It changes no contract.
```

## Si quieres otra cosa

Dilo. Cualquier respuesta que no sea un sí a secas es un cambio: el asistente cambia el borrador y te lo enseña otra vez.

Si no la quieres, dilo a secas: «no, déjalo», «no lo quiero». AtipSpec aparta el borrador y, si no hay nada más hecho, cierra el trabajo. El borrador queda guardado en `.atipspec/tmp/`. Si ya había escrito su prueba, se le dice que lo deshaga, y el trabajo no termina mientras siga ahí, salvo que lo aceptes. Con otras palabras lo hace el asistente: borra el borrador y termina.

### Si ya habías dicho que sí

Dilo también, a secas: «no, déjalo», «ya no lo quiero». Si lo escribes antes de que el asistente termine de responder a tu sí, y no ha cambiado nada más, AtipSpec devuelve la especificación a como estaba, retira lo que autorizaste con ella y cierra el trabajo, sin preguntarte nada. El texto que habías aceptado queda guardado en `.atipspec/tmp/`.

Eso lo hace AtipSpec cuando lo escribes tú, y el asistente no puede hacerlo por su cuenta. Si ya terminó de responder o te preguntó algo, si hay código, si añadiste la especificación a Git o si la aceptaste más de una vez, el asistente deshace lo suyo y te enseña qué se quita, con las palabras «Deja de pedirse», para que lo aceptes. Un «no» solo no basta: puede contestar a otra cosa. Lo que ya no figura como excluido se te enseña con «Antes decía que quedaba fuera».

## Conviene saber

Una acción peligrosa nunca forma parte de esta respuesta: se pregunta antes y aparte. Una página demasiado larga para mostrarla entera se devuelve para acortarla. Si cambia un contrato que usan otros repositorios, la pregunta los nombra.
