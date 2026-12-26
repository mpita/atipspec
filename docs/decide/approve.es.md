# Aprobar, rechazar o cambiar las reglas

Tu respuesta queda registrada con lo que aprobaste. Es un registro, no una firma.

## Aprobar en el chat { #chat }

<div class="chat">
<p class="ai"><b>Asistente</b> Este cambio quita una comprobación de permisos, así que necesito tu decisión. ¿Lo quieres?</p>
<p class="you"><b>Tú</b> Sí, apruébalo.</p>
</div>

Di que estás de acuerdo. El asistente ejecuta exactamente una orden, sola, y tu cliente te pregunta; solo cuenta tu respuesta a ese diálogo. Claude Code muestra sus primeras diez líneas, más o menos, que dicen cuántos criterios son nuevos, cambian o se quitan y empiezan por ellos, y `atipspec task show` la da entera; Codex la muestra como mensaje y luego pregunta por la orden.

```bash
atipspec approve 8c4c7ffbff78
```

Si contestas otra cosa, no se aprueba nada y el trabajo sigue: un push o un borrado se vuelve a preguntar si se intenta. La pregunta de una especificación, o de un trabajo con riesgo, se queda hasta que decidas o pidas un cambio.

## Decir que no, o pedir un cambio { #change }

<div class="chat">
<p class="ai"><b>Asistente</b> La migración añade la columna <code>email</code>. ¿La aceptas como está?</p>
<p class="you"><b>Tú</b> No, llámala <code>correo</code>.</p>
</div>

El asistente lo cambia y la pregunta desaparece. Eso nunca es un sí: al final se te pregunta otra vez, sobre lo que haya entonces. Si ya no quieres el trabajo, dilo: el asistente lo deshace, la tarea se cierra como descartada y lo siguiente que pidas tiene su propia tarea.

## En Codex, solo cuando contestas tú { #codex }

Codex puede dar sus preguntas a otra IA («Approve for me», `approvals_reviewer = "auto_review"`). AtipSpec no toma ese sí como tuyo: aprueba en tu terminal, o elige «Ask for approval» en Codex. Hace lo mismo cuando no puede saber quién contesta.

## Decidir desde tu terminal { #terminal }

Úsalo para rechazar, pedir cambios, redirigir o cambiar el alcance, o cuando el cliente no puede preguntar. Un terminal abierto por un asistente no cuenta:

```bash
atipspec tasks
atipspec task show
atipspec approve
atipspec task changes TASK_ID --note "Use a feature flag"
atipspec task reject TASK_ID --note "Not this sprint"
```

```text
AtipSpec: error: Refused inside an agent session (started by claude). Decide from your own terminal.
```

## Pedir aprobarlo todo { #all }

Por defecto AtipSpec pregunta solo cuando hay riesgo. Para que pregunte en cada tarea, dilo, o añade la clave a `.atipspec/workspace.json`; no sustituyas el archivo (el asistente no puede editarlo por su cuenta):

```json
{"approvals": "all"}
```

```text
This project asks before every change. Do you allow it?
Proposed: edit on README.md
Covers: this whole task, except what needs its own decision
Risk: LOW
```

## Saltar las pruebas primero { #no-tdd }

Di «esta vez sin pruebas primero». El asistente lo pide y tu cliente te pregunta. Cada criterio sigue necesitando una prueba que pase. Para quitarlo a todo el equipo, ver [configurar](../configure.md).

```bash
atipspec approve --no-tdd 88bc8b530700
```

```text
Do you agree to go on in this task without tests that fail first (each criterion still needs one that passes)?
```

## Aceptar un trabajo sin pruebas { #no-tests }

Cuando nada puede probar un cambio, di por qué puede terminar igualmente. El asistente lo pide con tu motivo y tu cliente te pregunta. Ver [terminar sin pruebas](../quality/tests.md#without).

```bash
atipspec approve --no-tests "WHY" 88bc8b530700
```

## Un rechazo se mantiene

Una tarea rechazada queda parada hasta que la reabras o la canceles. Terminar, retomar o una llamada posterior no lo levantan. Todas las opciones: [referencia de la CLI](../reference/cli.md#atipspec-task).
