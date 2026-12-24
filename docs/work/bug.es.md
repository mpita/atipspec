# Corregir un fallo

Di qué debería pasar y qué pasa en su lugar.

<div class="chat">
<p class="you"><b>Tú</b> La búsqueda falla con mayúsculas: 'te' debería encontrar 'Tea'.</p>
<p class="ai"><b>Asistente</b> He añadido una prueba, la he visto fallar y lo he corregido. Ahora mira el revisor.</p>
</div>

## Qué hace el asistente

Dice en una línea el comportamiento esperado, escribe una prueba que falla, corrige el código y la ejecuta de nuevo. Después un agente nuevo revisa el cambio. No te pregunta salvo que la corrección tenga riesgo.

## Cuando la revisión encuentra algo

El hallazgo reabre el trabajo y bloquea el final:

```text
failed  task 0512fc6ddcba  risk MODERATE  stage implementation
Failures (1)
  - The review found: notes.py:6 an empty note list with None text raises. Fix it and review again: atipspec review --task 0512fc6ddcba
Specs       search.md AC-001: notes.py changed and it did not: check it
```

El asistente no puede dar por buena esa misma versión sin más. Si cree que un hallazgo no es real, tiene que decir por qué:

```text
AtipSpec: error: The change is the one with those findings. Fix it and review again; if they are not real, say why: atipspec review --task 0512fc6ddcba --passed --note "why"
```

## Después de la revisión

Cualquier edición posterior necesita otra revisión:

```text
  - The work changed after its review: atipspec review --task 0512fc6ddcba
```
