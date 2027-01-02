# Qué no garantiza

AtipSpec evita accidentes y deja registro. **No es una frontera de seguridad.** Para eso usa el sandbox del cliente, un contenedor, ramas protegidas y CI.

## Ve lo que el cliente le envía

Solo las llamadas de herramientas que llegan a sus hooks. Un cliente sin hooks, o con ellos apagados, no se vigila. Las órdenes se leen, no se aíslan.

## Secretos por caminos indirectos

Leer por su nombre un archivo de credenciales se rechaza. Un script que nombra uno te pregunta y, si aceptas, puede leerlo; se rechaza cuando el mismo código además usa la red. Esto no se ve: `grep -r PASSWORD .`, `tar czf - .`, `docker compose config`, una biblioteca que carga `.env` sola, o un nombre montado a trozos. `init` añade además reglas en `.claude/settings.json` para que las herramientas de Claude Code no lean `.env`, `.env.local`, `.env.development`, `.env.production`, `.env.test`, `.envrc`, `.netrc`, `.npmrc`, `.pypirc`, `~/.aws`, `~/.gnupg`, `~/.git-credentials`, `~/.kube/config` ni `~/.docker/config.json`. Los hooks rechazan también `~/.ssh` y otros archivos `.env.*`, como `.env.staging` (las plantillas como `.env.example` se pueden leer). Para Codex no se escriben reglas así; sus hooks rechazan los mismos archivos. `atipspec disconnect claude` quita solo las reglas que añadió AtipSpec, e `init` no repone en ese clon una que hayas borrado.

## Herramientas que no están en la lista

Muchas órdenes se ejecutan sin preguntar. Algunas:

- Publican o despliegan: `mvn deploy`, `gradle publish`, `gem push`, `yarn npm publish`, `docker compose push`, `npm unpublish`, `argocd app sync`.
- Cambian, borran o envían algo a otro sitio: `aws ec2 terminate-instances`, `gh api -X DELETE`, `redis-cli FLUSHALL`, `rclone copy`, `psql < archivo.sql`, `mail` y `ssh` a otra máquina, salvo que su línea nombre algo grave, como `rm`.
- Paran cosas aquí: `kill`, `reboot`.
- Imprimen un secreto: `gh auth token`, `kubectl get secret -o yaml`, `cat ~/.config/gh/hosts.yml`.

## Un script oculta sus pasos

`bash deploy.sh`, `npm exec` o `pip install` de una dirección hacen lo que hagan. Uno que escribe tus archivos sin nombrarlos en su línea se ve cuando termina, y no antes: si la especificación aún no estaba acordada, esa orden se adelantó a tu respuesta, y la siguiente la espera. También: una orden codificada o construida en la misma línea, y el trabajo perdido sin borrar (`mv`, `truncate`, `: > archivo`). Git lo muestra si estaba en un commit.

## Código sensible, antes de escribirlo { #before }

Una [regla que pregunta antes](decide/approve.md#before) se basa en lo que cada llamada dice que escribe. Esto es lo que vale, sin nada más:

| Qué escribe el archivo | Claude Code | Codex |
| --- | --- | --- |
| El editor, o un parche | No se ejecuta hasta que lo autorizas, en el chat | Igual. Codex no dice quién escribe en su chat: tu sí ahí queda registrado como eso |
| Una orden que nombra sus archivos | Igual | Igual |
| Código en la línea que no los dice | No se ejecuta. El asistente usa su editor | Igual |
| Un programa que los decide: un generador, un formateador, `./script` | Pide permiso, para esa orden exacta, y otra vez si cambia un programa o una configuración que pueda ejecutar. Un sí le deja escribir en cualquier archivo | Igual, en su pregunta o en tu terminal |
| Pruebas, compilaciones y servidores con su nombre habitual (`npm test`, `pytest`, `npm run build`, `make test`) | Se ejecutan. Si alguno escribe un archivo sensible se ve al terminar, y no se escribe nada más hasta que decidas | Igual |
| Una herramienta que no llega a los hooks, un programa que ya estaba en marcha, o tú | Se ve después, o al final | Igual |

En `usage.context`, `decisions` cuenta las preguntas hechas y resueltas, y las acciones rechazadas. Una pregunta que se enseña otra vez es la misma, y una respuesta puede valer para varias. `mean_ms` es lo que se tardó en preguntar o rechazar, sin contar el arranque del programa. `measured.cache_reports` cuenta los informes que desglosan la entrada con y sin caché. Los tokens de caché ya forman parte de la entrada.

Restaurar un archivo no es haber preguntado antes, y por eso AtipSpec no lo presenta así. Lo que un código abre, en un archivo que no decía nada de accesos, se sabe por su contenido: solo el editor lo dice antes. Para cerrar el resto usa lo que impone el sistema: [el sandbox](#sandbox), un contenedor, o `CODEOWNERS` en tu repositorio. Por un programa arrancado con `node -r` o `ruby -r` no se pregunta: lo que escribe se ve al terminar.

Cuando ya autorizaste ese código y el trabajo está comprobado, no se te pide aceptarlo al final: las pruebas, y las revisiones de su código y de su seguridad que hacen otros agentes, ocupan el lugar de tu mirada. AtipSpec sabe sobre qué contenido fue cada revisión, y no lo bien que se leyó. Si quieres ver tú cada cambio así antes de que termine, pon la regla con el nivel `HIGH`: entonces se acepta al final.

## Carpetas de compilación

Borrar `dist`, `build`, `out`, `target` y parecidas que Git ignora solo pregunta si dentro algo parece de una persona: una base de datos, un documento, una clave. Las imágenes o los JSON escritos a mano se borran sin preguntar.

## Órdenes que siguen en marcha

Lo que cambia mientras una orden todavía puede escribir no es el punto de partida de nadie, en ninguna sesión ni cliente: va a una tarea o al siguiente `finish`. Vale para una en segundo plano (`&`, `nohup`, `docker … -d`, o que dejó ahí tu cliente) y para una cuyo final nadie comunicó. La que sigue en segundo plano se vigila hasta que pasa un día sin señales de su sesión; la que no comunicó su final se olvida al terminar la respuesta, si no cambió nada. Dos cosas no se ven: un programa que deja otro en marcha sin decirlo en su línea, y lo que cambias a mano sin tarea abierta ni nada en marcha, que es donde empieza el siguiente trabajo. Tampoco lo que cambia una línea después del `finish` o del `checkpoint` que lleva esa misma línea.

Lo que cambies tú o cambie un programa con una tarea abierta se nombra y no se pregunta, salvo que borre un archivo, debilite una prueba o cambie algo que siempre necesita a una persona, como el acceso o la infraestructura. Un sí a un push o a otra orden vale aunque un servidor o tú escribáis archivos antes de que se ejecute, si el commit y la rama son los mismos; cualquier otra cosa que el asistente ejecute o edite antes lo retira.

## Quién lo hizo no se demuestra

El asistente dice que revisó otro agente; AtipSpec comprueba qué contenido, no quién. Una aprobación es un registro, no una firma: un hook o una función del cliente puede contestar el diálogo, y AtipSpec no lo distingue. La comprobación del terminal es una barrera, no una garantía: un proceso suelto de su cliente, por ejemplo en su propio `tmux`, parece tuyo. Una orden que esconde `approve` a propósito (`app?ove`, `${X#x}`, un texto codificado, un script escrito en una llamada y ejecutado en otra) no se reconoce. Un informe de pruebas no demuestra quién las ejecutó, ni que sus pruebas traten de lo que cambió: fuera de una especificación basta cualquier informe cuyas pruebas pasaron. Tampoco dice en qué rama se ejecutaron.

Que un sí lo escribiste tú se sabe por lo que Claude Code anota en el archivo de la sesión sobre quién envió cada mensaje. Ningún documento suyo lo dice, y puede cambiar: sin eso, te pregunta el propio cliente. Codex no lo dice: un programa que maneje tu sesión por su propia interfaz, y no con una orden del asistente, parecería tú. Si tu editor escribe algo suyo antes de lo que envías, tu sí llega con eso y no cuenta como un sí: dalo en tu terminal.

En Codex, eso vale para cualquier sí en su chat: a una especificación, a un resultado, al código sensible, a una subida y a un borrado. Cada uno queda registrado como un sí en el chat de Codex, y nunca como tuyo con certeza. Al asistente se le rechazan las formas de decidir por ti que AtipSpec puede leer en una orden: su propio comando, y el código escrito en la orden que cargue este programa, en las formas de arrancar un intérprete que AtipSpec lee. Un programa que escriba y después ejecute, o un código arrancado de una forma que AtipSpec no lee, no se ve, y podría fabricar ese sí. Eso vale para cualquier sitio donde contestes, también tu terminal: es una barrera, no una prueba. Y AtipSpec lee la orden de una subida, no los ajustes de Git. Al asistente se le pregunta antes de escribir uno que cambie qué sube una subida o adónde; pero un ajuste que ya estaba puesto, en el repositorio o en tu propia configuración de Git, puede hacer que la misma orden haga más de lo que dice, la contestes donde la contestes. Si a un proyecto no le basta, contesta en tu terminal, o elige «Ask for approval» en Codex. Que el asistente miró algo se sabe porque hay un archivo reciente, no por lo que enseña.

Una especificación que aceptaste solo cambia con tu sí cuando el asistente lo propone en un borrador o la escribe con su editor. Una orden de terminal que la escribe y hace el commit a la vez no se ejecuta. Lo que trae Git se queda en su sitio y cuenta como la especificación desde ese momento: lo que viene de un remoto no se pregunta, y lo que se hizo en este clon (una rama que se fusiona, un stash, un cherry-pick), sí. Lo que deja mezclado y sin commit, como hacen `git merge --squash`, `git cherry-pick -n` o `git stash pop`, puede ir al borrador: se le dice a tu asistente y no se pierde nada. Una página también se toma por traída por Git cuando un programa la escribe y hace el commit sin que la orden lo diga: haz commit de lo que aceptas.

Todo eso vale también para [lo que se decidió](reference/artifacts.md#decisions), y dos cosas más. Tu sí queda registrado en esta máquina: en otro clon, AtipSpec dice que no consta ninguno. Y se sabe qué dice cada decisión, no si algo va en contra: eso solo lo puede ver quien la lee.

## Pruebas en otros lenguajes

Solo Python, JavaScript y TypeScript se leen prueba a prueba. En Go, Java, Kotlin, C#, PHP, Ruby y Rust se comparan líneas: no se ve que se dejen pruebas fuera por su grupo (`@Tag`, `[Trait]`, `#[Group]`), ni lo que espera `#[should_panic]`, y unir varias pruebas en una tabla pregunta.

Que una prueba se viera fallar demuestra que puede fallar, y no que falle por el motivo correcto: la de un criterio que [ya se cumplía](quality/tests.md#already) falla porque el asistente le hizo esperar lo contrario. Quien revisa el cambio recibe la lista de esas.

## Sin demostrar en el uso diario

Mientras se hacía, esta versión se usó en pruebas cortas con los Claude Code y Codex reales, siempre en copias de un mismo proyecto pequeño, y se corrigió lo que mostraron. Nadie la ha usado aún en su trabajo diario, ni un equipo. El resto se ha probado con sesiones simuladas, que repiten lo que cada cliente escribe de verdad: una sesión simulada no es una real. Si AtipSpec no puede saber quién escribe, te pregunta el cliente.

## Cuando una respuesta termina sin comprobar

AtipSpec pide una vez al asistente que compruebe lo que cambió, y solo te avisa si no lo hizo. Si el asistente te pide que aceptes algo sin habértelo enseñado entero, AtipSpec lo manda una vez a enseñártelo. Depende de cómo continúa cada cliente una respuesta.

## Señales, no análisis

La detección de acceso, secretos y entradas externas usa listas cortas de señales. Detecta enlaces rotos entre especificación y código; no un texto equivocado. La línea que dice qué le falta a una funcionalidad busca archivos nuevos y nombres nuevos de funciones o clases: no nota una escrita dentro de una función que ya estaba.

Quién usa un archivo sale de lo que importan los demás, en Python, JavaScript y TypeScript. Cuando leyendo no se puede saber, porque parte del nombre se compone mientras el programa se ejecuta o porque hay dos archivos que podrían ser, se cuenta como algo que podría usarlo. Lo que solo une una herramienta de construcción, la reflexión o una llamada por la red no se ve. En JavaScript y TypeScript, quien recibe algo sin ningún import, por una herramienta que AtipSpec no conoce, no se nombra. La [referencia](reference/cli.md#what-an-import-names) dice qué se sigue.

Un archivo se vuelve a leer cuando cambian su tamaño o sus fechas. En Windows no se ve un programa que escribe otro texto de la misma longitud y vuelve a poner la fecha anterior.

Se pide una prueba cuando un cambio altera algo que otro archivo ya usaba. Un comentario o algo nuevo que nadie usa todavía no la piden, y tampoco el código que ningún otro archivo importa, aunque un framework lo encuentre por su carpeta o alguien lo llame por su nombre. [Qué altera un cambio](reference/cli.md#what-a-change-alters) dice qué se ve y qué no. Que una prueba pase no dice que compruebe lo que cambió.

## Entre clones y máquinas

Una funcionalidad dejada a medias aquí y terminada por otra persona en su clon puede seguir pareciendo a medias aquí. La coordinación es por máquina; el equipo comparte por Git. Un commit es de un compañero cuando está en una rama de un remoto de Git y no se hizo aquí. Tu propia pull request, integrada allí con squash o rebase, vuelve como uno de los suyos. Los que llegan de otro modo (`git cherry-pick`, `git merge --squash`, un pull desde una carpeta o una dirección suelta, `gh pr checkout`) cuentan como tuyos, y pregunta. También pregunta cuando una fusión junta tu cambio y el suyo en la misma prueba o comprobación. Ese historial es local: un script o un proceso en segundo plano que lo falsifique puede hacer pasar una prueba debilitada por el cambio de un compañero, o saltarse el acuerdo de una especificación. La integración en ramas protegidas depende de las reglas del repositorio.

## Encender el sandbox { #sandbox }

Un sandbox limita dónde pueden escribir las órdenes y qué alcanzan por red. AtipSpec no lo enciende. No hemos probado todos los flujos de AtipSpec dentro de uno.

**Claude Code.** Escribe `/sandbox` y elige un modo, o pon esto en tus ajustes. Funciona en macOS, Linux y WSL2 (en Linux requiere `bubblewrap` y `socat`):

```json
{
  "sandbox": {
    "enabled": true,
    "allowUnsandboxedCommands": false
  }
}
```

Las órdenes aún pueden leer casi todos los archivos; niega más con `sandbox.credentials`. Su [documentación](https://code.claude.com/docs/en/sandboxing) dice que tampoco es una frontera de seguridad y recomienda un contenedor o una máquina virtual para aislar Claude Code.

**Codex.** `workspace-write` limita las ediciones al espacio de trabajo y deja la red apagada por defecto. Ponlo en `config.toml` o usa `--sandbox workspace-write`:

```toml
sandbox_mode = "workspace-write"
approval_policy = "on-request"
```

Ver las páginas de [sandbox](https://learn.chatgpt.com/docs/sandboxing) y [aprobaciones](https://learn.chatgpt.com/docs/agent-approvals-security).
