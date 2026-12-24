# Cambiar de tema

Puedes pedir otra cosa con una funcionalidad a medias.

<div class="chat">
<p class="you"><b>Tú</b> Y cambia el título del readme.</p>
<p class="tool"><b>AtipSpec pregunta</b> ¿Esto va aparte de la búsqueda, que no está terminada?</p>
<p class="you"><b>Tú</b> Sí.</p>
</div>

El asistente pausa antes la funcionalidad. Entonces, si AtipSpec no puede saber si el trabajo nuevo es parte de ella, tu cliente pregunta. Si no se pausó nada y ya habías acordado la página, el cambio entra en la misma tarea sin preguntar.

```text
Before going on: is this apart from .atipspec/specs/search.md, which is not finished?
Proposed: edit on README.md
Risk: LOW
Yes: it has nothing to do with that. It goes on by itself, and that waits as it is.
No: it is part of that. Go on there: atipspec resume 7fa46d70577b
```

## Tus dos respuestas

Di que sí y el trabajo nuevo sigue por su cuenta. Para decir que no, rechaza la pregunta y pide al asistente que siga allí; ejecuta:

```bash
atipspec resume 7fa46d70577b
```

## No se olvida

Cada cierre posterior nombra la página sin terminar:

```text
Specs       search.md is half done. If this is part of it: atipspec resume 7fa46d70577b. If nobody wants it: delete it or retire it (status: retired)
```

```text
  TASK         STATUS                RISK      CLIENT  TURNS  OBJECTIVE
✔ 50a24008feea completed             LOW       claude      1  Change the title of the readme
‖ 7fa46d70577b interrupted           LOW       claude      2  Let people search their notes
```

## Lo que le falta a una página

Una página está terminada cuando una tarea que la cambió pasa la comprobación final. Hasta entonces le falta tu acuerdo, una prueba o una revisión, pase lo que pase con la tarea. Quien la edite después hereda lo pendiente.
