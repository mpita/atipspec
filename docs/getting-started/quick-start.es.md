# Tu primer cambio

Abre Claude Code o Codex en el proyecto y pide algo pequeño.

<div class="chat">
<p class="you"><b>Tú</b> Corrige el título del readme.</p>
<p class="ai"><b>Asistente</b> He cambiado <code># Notes</code> por <code># My notes</code>. No hay más que comprobar.</p>
</div>

## Qué pasa por debajo

La primera edición del asistente abre una tarea. Al terminar, pide a AtipSpec que la compruebe. Esta es la respuesta real:

```text
passed  task 6fe95908a0a7  risk LOW  stage done
Not verified  behavioral tests SKIPPED
Next        nothing left to verify
```

`Not verified` es lo que AtipSpec no ha podido comprobar. Un readme no tiene pruebas, así que lo dice en vez de darlas por buenas. No te ha preguntado nada.

## Compruébalo tú

`atipspec tasks` lista lo hecho. `atipspec task show` da el detalle de una tarea.

En estas páginas, los bloques de AtipSpec son salidas reales (a veces se cortan líneas e IDs largos). Las frases del asistente son ejemplos.

Siguiente: [tu primera funcionalidad](first-feature.md).
