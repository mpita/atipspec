# Aprobar, rechazar o cambiar las reglas

Tu respuesta queda registrada con lo que aprobaste. Es un registro, no una firma.

## Aprobar en el chat { #chat }

<div class="chat">
<p class="ai"><b>Asistente</b> Los clientes prioritarios pasan antes, por orden de llegada dentro de cada grupo. No se interrumpe a nadie. ¿Damos por buena esta especificación?</p>
<p class="you"><b>Tú</b> Perfecto, adelante.</p>
<p class="ai"><b>Asistente</b> Aceptada y guardada. Empiezo.</p>
</div>

Lo que decides sobre el trabajo lo dices en el chat: una especificación, un trabajo con riesgo ya hecho, seguir sin pruebas primero, terminar sin pruebas. No ejecutas ni copias nada. Tu sí cuenta cuando se cumple todo esto:

- **Lo escribiste tú.** Claude Code anota quién envió cada mensaje. El informe de otro agente, un mensaje programado u otra sesión no cuentan nunca.
- **Te lo acababan de enseñar entero**, y el mensaje terminaba con esa pregunta. En un trabajo con riesgo, eso es qué dicen las pruebas, cuál es el riesgo y qué no ha revisado nadie. Si falta algo, AtipSpec manda al asistente a enseñártelo.
- **Es un sí y nada más:** «sí», «vale», «perfecto, adelante». «Sí, pero en azul» es un cambio, y se te enseña otra vez. No contestar no es un sí.
- **Puedes preguntar antes de contestar.** El asistente te lo explica, repite qué se hará con tu sí y termina con la misma pregunta. Si quieres otra cosa, se te pregunta por esa.
- **Lo que viste es lo que hay.** Si cambió después, se te pregunta otra vez.

Se guardan tus palabras, la fecha y ese contenido exacto. `atipspec approvals` los lista.

### Lo que sigue pidiendo permiso { #permission }

Borrar, subir, desplegar, los secretos, el código recién descargado, los ajustes de AtipSpec o de tu asistente, y un programa que escriba en tu terminal. Eso lo pregunta tu cliente, en su propia ventana, y un sí en el chat no lo contesta.

## Autorizar código sensible antes de escribirlo { #before }

Son cuatro decisiones, y ninguna vale por otra:

| Decides | Cuándo | Dónde |
| --- | --- | --- |
| lo que se quiere: la especificación | antes del código | el chat |
| que se cambie un código sensible | antes de escribirlo, si lo pide una regla del proyecto | el chat |
| que se haga una acción: subir, borrar, desplegar, secretos, ajustes | antes de hacerla | la ventana del cliente, o tu terminal. En [Codex](#codex), subir y borrar se contestan en el chat |
| que se acepta el resultado | al final, con sus pruebas y su revisión, cuando queda algo que decidir | el chat |

Una regla con el nivel `CRITICAL` pregunta antes. `HIGH` deja escribirlo y pregunta al final. Ponlas en `.atipspec/workspace.json`:

```json
{"rules": [
  {"factor": "authentication", "level": "CRITICAL"},
  {"factor": "migration", "level": "CRITICAL"},
  {"path": "src/payments/**", "level": "CRITICAL"}
]}
```

<div class="chat">
<p class="ai"><b>Asistente</b> Cambia código sensible: app/login.py (autenticación). Quien falle cinco veces espera un minuto. ¿Autorizas este cambio?</p>
<p class="you"><b>Tú</b> Sí.</p>
</div>

- **Con una especificación es una sola respuesta.** La propuesta dice qué código sensible cambia, y tu sí se guarda como dos decisiones.
- **Vale para esos archivos, por ese motivo y en esa tarea.** Otro archivo, otro motivo u otra tarea se pregunta de nuevo. Si otro cliente sigue con la tarea, se mantiene. Si devuelves el trabajo, deja de valer.
- **No se te vuelve a preguntar al final, cuando todo está comprobado.** Las pruebas pasan, otro agente revisó el código y su seguridad, y lo que ninguna prueba demuestra lo miró quien elegiste. El registro dice que lo autorizaste antes de escribirlo, y nunca que aceptaste el resultado. Se te sigue preguntando al final si falta algo por comprobar, si ese código lo escribió un programa, si AtipSpec ve un riesgo por su cuenta (acceso, una migración, un secreto) o si la regla es `HIGH`. Esa pregunta dice qué decides.
- **Nada más pregunta.** Un color, un borrador, las pruebas, un servidor local, `git add` y `git commit` siguen adelante.

El asistente escribe con su editor, o nombra cada archivo en su orden. Si una orden no dice qué escribe, no se ejecuta: un script se escribe otra vez con el editor, sin preguntarte; un programa que decide por su cuenta qué escribe, como un generador, te pide permiso. Ese permiso vale para esa misma orden mientras no cambie ningún programa ni configuración que pueda ejecutar. Hasta dónde es seguro con cada cliente: [límites](../limits.md#before).

## Decir que no, o pedir un cambio { #change }

<div class="chat">
<p class="ai"><b>Asistente</b> La migración añade la columna <code>email</code>. ¿Aceptas este trabajo como está ahora?</p>
<p class="you"><b>Tú</b> No, llámala <code>correo</code>.</p>
</div>

El asistente lo cambia y te lo enseña otra vez. Si ya no quieres el trabajo, dilo: el asistente lo deshace, la tarea se cierra como descartada y lo siguiente que pidas tiene su propia tarea.

## En Codex, y en otras versiones { #codex }

Codex no dice quién escribió un mensaje. AtipSpec toma tu sí del chat cuando está en una sesión tuya, no viene de uno de sus agentes y contesta a lo que te acababan de enseñar. El asistente no puede escribirse a sí mismo con una orden: seguir una sesión con `codex exec` o `claude -p` pide permiso. Si usa una herramienta que programa mensajes, el chat deja de contar en esa sesión. Es un registro, y no una prueba: ver [límites](../limits.md).

También funciona cuando Codex da sus permisos a otra IA (`approvals_reviewer = "auto_review"`): lo que escribes en el chat es tuyo.

Así que en Codex tu sí en el chat vale para lo que AtipSpec te pregunta ahí: la especificación, el resultado, **el código sensible que una regla pide autorizar antes**, **subir**, y **borrar archivos, cada uno con su nombre**. Queda registrado como un sí en el chat de Codex, que no dice quién escribe: no como el de alguien conocido. Si un programa escribiera «sí» en tu sesión, AtipSpec lo tomaría por tuyo. Lo que no cambia: solo cuenta para una pregunta que te enseñaron entera, solo para lo que esa pregunta nombra, y el asistente no puede contestarla nunca.

Subir es una orden que solo sube: `git push`, sola o con un remoto y una rama, escrita con nombres sencillos y nada más. Borrar es de archivos que borra el editor, o que una orden nombra uno a uno y que solo los borra; en un proyecto con reglas, esa orden se sigue contestando en tu terminal. Un sí a un borrado vale para esos archivos tal como te los enseñaron, una vez, los borre el asistente con el editor o con un `rm` sencillo, y no deja pasar nada más del mismo cambio. Al acabar el trabajo no se te vuelve a preguntar por ellos. Si escribes un no antes de que se borren, ese sí deja de valer. Donde Codex te pregunta él mismo («Ask for approval») no cambia nada: lo sigue haciendo. Cualquier otra acción se sigue contestando donde se sabe que eres tú: una subida que reescribe o borra lo que hay, una fusión, una orden que borra sin nombrar cada archivo, un despliegue, tus ajustes:

- **Sí**: ejecuta en otra ventana de terminal el `atipspec approve` que te enseña. Dentro de Codex, una orden que escribas es del asistente, y se rechaza.
- **No**: dilo en el chat, y el asistente sigue sin hacerlo.

Ese terminal también toma cualquier otro sí, si lo prefieres. Lo que el chat no te enseñó entero, te lo enseña primero.

Para contestar dentro de Codex, elige «Ask for approval» en sus permisos. Antes de preguntarte si se borra un archivo que otros necesitan, se le dice al asistente que lo cambie sin borrarlo.

Si tu cliente no dice quién escribe, como un Claude Code anterior, un sí en el chat no se registra: te pregunta el propio cliente, una vez, con la pregunta entera.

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

`atipspec approve` toma tu sí sobre lo que has leído. Lo que el chat no te enseñó entero te lo enseña primero, con el código sensible que ese mismo sí autoriza; ejecútalo otra vez para decir que sí. Su respuesta nombra ese código.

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

Di «esta vez sin pruebas primero». El asistente te lo pregunta en el chat, y tu sí vale para esa tarea. Cada criterio sigue necesitando una prueba que pase. Para quitarlo a todo el equipo, ver [configurar](../configure.md).

Si tu cliente no dice quién escribe, o en un terminal:

```bash
atipspec approve --no-tdd 88bc8b530700
```

## Aceptar un trabajo sin pruebas { #no-tests }

Cuando nada puede probar un cambio, di por qué puede terminar igualmente. El asistente te dice qué no se ha probado y te pregunta en el chat; tu motivo se guarda con tu sí. Ver [terminar sin pruebas](../quality/tests.md#without).

## Un rechazo se mantiene

Una tarea rechazada queda parada hasta que la reabras o la canceles. Terminar, retomar o una llamada posterior no lo levantan. Todas las opciones: [referencia de la CLI](../reference/cli.md#atipspec-task).
