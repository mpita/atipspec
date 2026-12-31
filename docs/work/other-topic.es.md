# Cambiar de tema

Puedes pedir otra cosa con una funcionalidad a medias.

<div class="chat">
<p class="you"><b>Tú</b> El botón de reiniciar se confunde con el otro. Ponlo más discreto.</p>
<p class="ai"><b>Asistente</b> La búsqueda queda abierta: falta escribir su código. Hago antes lo del botón.</p>
</div>

El asistente dice de qué trabajo se trata **antes de cambiar nada**:

- **Es otra cosa.** Te dice qué queda abierto y qué le falta, lo pausa y hace lo otro como una tarea propia, en el mismo chat. Nadie te pregunta.
- **Es lo mismo.** Sigue ahí.
- **No lo sabe**, o lo nuevo toca los archivos de lo pausado. Te lo pregunta en el chat, y no cambia nada hasta que contestes.

Si no dice cuál, AtipSpec detiene su primer cambio, también el que hace con un script, y se lo pregunta. Solo el asistente puede reconocer que es otro tema, así que alguna vez puede no verlo. Entonces el cambio entra en la tarea abierta.

Lo que se pidió, se aceptó y se probó del trabajo en pausa se conserva, y lo que pediste después no se mezcla con él. Para seguir, dilo en el chat; el asistente ejecuta:

```bash
atipspec resume 7fa46d70577b
```

## En otra sesión

Una sesión nueva que toca algo a medias no puede saber si es parte de ello. Te lo pregunta antes del cambio:

<div class="chat">
<p class="ai"><b>Asistente</b> Esto toca la búsqueda, que está a medias. ¿Esto va aparte de lo que no está terminado?</p>
<p class="you"><b>Tú</b> Sí.</p>
</div>

## No se olvida

Cada cierre posterior nombra la página sin terminar:

```text
Specs       search.md is half done. If this is part of it: atipspec resume 7fa46d70577b. If nobody wants it: delete it or retire it (status: retired)
```

```text
  TASK         STATUS                RISK      CLIENT  TURNS  TITLE
✔ 50a24008feea completed             LOW       claude      1  Change the title of the readme
‖ 7fa46d70577b interrupted           LOW       claude      2  Let people search their notes
```

## Lo que le falta a una página

Una página está terminada cuando una tarea que la cambió pasa la comprobación final. Hasta entonces le falta tu acuerdo, una prueba o una revisión, pase lo que pase con la tarea. Quien la edite después hereda lo pendiente.
