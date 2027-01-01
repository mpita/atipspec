# Revisión y seguridad

Un segundo agente mira el cambio antes de darlo por hecho.

## Cómo funciona

AtipSpec escribe un paquete con la especificación, o tu petición, lo que está decidido en el proyecto y el diff. Un agente nuevo lee solo ese archivo, y señala lo que va contra una decisión aunque funcione. El asistente registra el resultado:

```text
Packet      .atipspec/tmp/review-892a017a9151.md (3 files)
Next        start a new agent that reads only that file, then record what it says: atipspec review --task 892a017a9151 --passed
Or          atipspec review --task 892a017a9151 --finding "FILE:LINE what fails"
```

## Hallazgos

Un hallazgo reabre el trabajo; una edición posterior pide otra revisión. Ver [corregir un fallo](../work/bug.md).

## Cuándo la exige AtipSpec

Cuando la tarea escribió una especificación, AtipSpec no la termina sin revisión. En una corrección o cambio sin ella, la skill pide al asistente que revise, y nada bloquea si no lo hace. Si tu asistente no puede abrir otro agente, te lo dice y deja el trabajo en pausa: abre un chat nuevo y pídele que lo revise y lo termine.

## Revisión de seguridad

<div class="chat">
<p class="you"><b>Tú</b> Revisa también la seguridad.</p>
<p class="ai"><b>Asistente</b> Otro agente nuevo está leyendo el cambio solo por seguridad.</p>
</div>

Una funcionalidad que toca acceso, datos, entradas externas o secretos necesita además una revisión de seguridad. Una lista corta de señales encuentra las habituales (`request.`, `subprocess`, una contraseña escrita en el código); otras se le escapan, y entonces la tiene que pedir el asistente. Cuando un cambio necesita tu decisión, la pregunta dice que no se registró revisión de seguridad, y tu sí cubre eso:

```text
This change has HIGH risk. Do you accept it as it is now?
Open: no security review of this change (authorization) was recorded. To have one first: atipspec review --task 8c4c7ffbff78 --security
Proposed: integrate on notes.py
Covers: ending this task as it is now. A push, a merge or any other action is asked on its own
Risk: HIGH (authorization)
Why: notes.py: 1 access check removed or changed [726ff4aa]
```

Después de ese sí, el resumen no la da por comprobada:

```text
Accepted by a person without a review  security review
```

## Qué no demuestra

El asistente dice que revisó otro agente. AtipSpec comprueba qué contenido se revisó, y si el asistente lanzó otro agente después de preparar la revisión: no lo que ese agente leyó. Un agente que empieza con toda la conversación no cuenta como otro lector, y en Codex empieza así si no se le dice lo contrario. Si no lanzó ninguno que cuente, la revisión se cuenta como suya («el asistente lo revisó él mismo»), la ves en el resumen, y no sustituye a tu mirada al final del [código sensible](../decide/approve.md#before). Nunca se te pide que revises tú el código.
