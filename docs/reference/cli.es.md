# Referencia del CLI

Las órdenes de entrega guiada se ejecutan desde cualquier lugar del proyecto. AtipSpec busca
`.atipspec/config.yaml` y lo valida salvo al ejecutar `init` (consulta
[configuración](configuration.md)). Los errores imprimen `AtipSpec: error:
...` y salen con 1 (consulta [códigos de salida](#codigos-de-salida)). El
estado de una entrega es derivado: `status` y `check` lo calculan a partir de
los archivos y de git en cada ejecución. Lo que el CLI registra lo escribe
como archivos en el repositorio: los registros de aprobación,
`progress.json`, la evidencia, `review-rounds.json`, el `run.json` del runner
y el recibo del archivo (consulta [artefactos](artifacts.md)).

**Quién ejecuta qué.** En la conversación guiada, el asistente ejecuta las
órdenes; tú apruebas en la conversación y el asistente registra tu decisión
con `accept` (consulta [tres decisiones
humanas](../flow/guided.md#tres-decisiones-humanas)). Cada sección indica
cuándo una orden corresponde a la persona o a la CI.
`atipspec <command> --help` imprime las opciones.

## Proyecto

### `atipspec help`

```text
atipspec help [--all]
```

`atipspec --help` lista las órdenes de uso diario. `--all` las lista todas, agrupadas. Cada una
conserva su `--help`.

**Sin ID de tarea.** `task show`, `checkpoint`, `resume` y `finish` toman la tarea de la sesión
de cliente que las ejecuta (`CLAUDE_CODE_SESSION_ID`, `CODEX_THREAD_ID`); fuera de una, la única
tarea que encaja: abierta y sin pausar para `checkpoint` y `finish`; para `resume`, pausada, o
cualquiera abierta si ninguna está pausada. `task show` admite también una pausada y, sin ninguna
abierta, enseña la última. Con ninguna o varias no eligen: listan hasta cinco con la orden de
cada una, conservando las opciones dadas, y nunca toman por su cuenta la tarea de otra sesión: solo
`resume`, en una sesión que no tiene ninguna, sigue con la que quedó parada si hay una sola. Una interrumpida en una
sesión que sigue ahí se lista y no se toma.

Dónde sigue `resume`: `--session` siempre manda (sin ID elige además la tarea que tiene esa
sesión); si no, con o sin ID, la sesión de cliente que lo ejecuta, cuando `--client` nombra ese
cliente o no se da. Desde un terminal, un resume sin ID sigue en la sesión que tenía la tarea,
salvo que `--client` nombre otro cliente. Las aprobaciones solo valen en la sesión que las pidió.

Sin ID, una sesión con varias tareas abiertas obtiene en `task show`, `checkpoint` y `finish` la
que está trabajando. `resume ID` sin `--session` no quita, desde una sesión de cliente que AtipSpec
ha visto, una tarea en la que trabaja otra sesión viva: imprime la línea con `--session` que la toma
a propósito. Las órdenes sugeridas conservan tu `--root`, y el objetivo de cada tarea va en su
propia línea de comentario.

`begin` no lee esas variables: sin `--session` abre una sesión propia. Un agente sin hooks le
pasa `--client` y `--session`, o da después el ID de la tarea.

### `atipspec workspace`

```text
atipspec workspace [--root DIR] discover
atipspec workspace init [--shared DIR]
atipspec workspace locate ID PATH
atipspec workspace share
atipspec workspace restore [COPY] [--json]
atipspec workspace register ID PATH [--team TEAM] [--depends ID] [--partial] [--knowledge] [--json]
atipspec workspace remember [JSON_FILE|-]
atipspec workspace index [--rebuild]
atipspec workspace status [--json]
atipspec workspace search QUERY [--limit N] [--history]
atipspec workspace graph ID [--direction in|out|both] [--depth D] [--limit N] [--relation TYPE] [--history]
atipspec workspace context GOAL [--ref ID] [--depth D] [--budget N] [--independent] [--restart] [--goal-changed] [--history]
atipspec workspace task GOAL [--file FILE] [--factor FACTOR] [--action ACTION] [--budget N] [--depth D] [--role ROLE] [--client CLIENT]
atipspec workspace begin GOAL --file FILE [--criterion TEST_ID] [--session ID] [--factor FACTOR] [--client CLIENT] [--budget N] [--depth D]
atipspec workspace finish [EXECUTION] [--report JUNIT] [--checked HOW [--evidence FILE] | --unchecked]
atipspec workspace verify [--report JUNIT]
atipspec workspace evidence SHA256
atipspec workspace handoff GOAL [--state JSON_FILE|-] [--file FILE] [--action ACTION] [--factor FACTOR] [--budget N] [--depth D]
atipspec workspace resume [TASK_ID|SHA256] [--client CLIENT] [--session ID] [--reconcile]
atipspec workspace provider claude|codex
atipspec workspace mcp
atipspec workspace events [--after SEQ]
atipspec workspace dashboard [--port PORT]
```

**Rompe guiones:** `atipspec workspace status` imprime ahora un resumen (1.500 caracteres como
máximo), en una terminal y por una tubería. Añade `--json` para el registro completo, con todas
las tareas (los eventos recientes y las sesiones siguen acotados). Hasta ahora una tubería recibía
JSON.

**Rompe guiones:** `status`, `doctor`, `approvals`, `agents`, `index`, `sync`, `begin`, `checkpoint`, `resume`,
`connect`, `disconnect`, `workspace register` y todas las órdenes `task` responden ahora en pocas líneas, en una
terminal y por una tubería: qué pasó, qué falta y el siguiente paso. Añade `--json` para el mismo registro de antes
(`status` usa `--format json`). `verify` sin una entrega hace ahora lo mismo. El resto del grupo `workspace` sigue dando
JSON, igual que `graph`, `context` y `review` sin `--task`.

Ejecútalo desde la raíz del workspace o pon `--root` antes de la operación. Solo el
descubrimiento y la inicialización funcionan sin manifiesto. El descubrimiento sugiere límites.
La inicialización añade `.atipspec/workspace.json` y entradas de ignorado locales sin cambiar
las aprobaciones guiadas. Guarda en Git el manifiesto, la memoria y los contratos. Da a los
repositorios IDs permanentes y rutas relativas dentro de esta raíz. Registra primero el
repositorio de conocimiento si es independiente. Los ajustes compartidos y los locales están separados. `workspace.json` contiene lo que comparte
el equipo: IDs de repositorio, dependencias, equipos, el repositorio de conocimiento, reglas,
presupuestos y la disposición relativa habitual. `.atipspec/local.json` contiene lo propio de una
máquina y nunca se versiona (está en `.atipspec/.gitignore`): `paths` indica dónde vive aquí un
repositorio cuando tus carpetas son otras, y `preferences` puede bajar `tokens`, `retention`,
`idle_seconds` y `budgets`. Una preferencia por encima del valor del equipo no se aplica y
`doctor` lo avisa. Las reglas son solo del equipo. En un workspace multirrepositorio cuya raíz no
está en Git, `share` publica la configuración del equipo como `.atipspec/workspace.shared.json`
en el repositorio de conocimiento (el `workspace.json` de la raíz se conserva como
`workspace.json.before-share`); un segundo desarrollador clona el repositorio de conocimiento y los
servicios que necesita con cualquier disposición, ejecuta `init --shared DIR` con la copia del
conocimiento y `locate ID PATH` para cada repositorio cuya carpeta sea otra. Los repositorios no
clonados quedan ausentes, no inexistentes.

Repite las opciones de equipo y dependencia
cuando haga falta. Un checkout ausente conserva sus relaciones declaradas. Marca la cobertura
parcial de forma explícita.

Pasa a `remember` un objeto JSON por entidad. Actualizar el mismo ID sustituye su definición en
`.atipspec/memory/` del repositorio de conocimiento; Git conserva el historial. Los ejemplos
suponen los repositorios `api` y `web` registrados.

```json
{"id":"access","kind":"requirement","scope":"workspace","state":"current","text":"Display permissions","links":[{"type":"decided-by","to":"mem:display"}]}
```

```json
{"id":"display","kind":"decision","scope":"organization","state":"current","text":"Show names","reason":"Make permissions readable","links":[{"type":"specifies","to":"mem:list"}]}
```

```json
{"id":"list","kind":"contract","scope":"repo:api","state":"current","text":"List permissions","provider":"api","exports":{"list":"string[]"},"requires":{"web":{"list":"string[]"}},"source":"schema.json"}
```

```json
{"id":"guard","kind":"policy","scope":"organization","state":"current","text":"Protect exports","rules":[{"action":"export","level":"FORBIDDEN"},{"path":"infra/**","level":"HIGH"}]}
```

Ejecutado por un asistente, `remember` no cambia ni retira una política o una restricción que esté `current`: se le dice que escriba ese
archivo con su editor, y se pregunta antes a la persona.

Usa `current`, `proposed`, `discarded`, `superseded`, `observed` o `inferred` (deducido, solo
como contexto opcional). Los tipos incluyen product, domain, component, behavior, requirement,
specification, business_rule, acceptance_criterion, risk, decision, architecture, constraint,
policy, contract, dependency y evidence. Para señalar un desacuerdo, da a dos definiciones
vigentes la misma clave `claim`. La fuente opcional de un contrato es relativa al proveedor: un
mapa JSON de operación a firma o un documento OpenAPI 3.0 o 3.1 en JSON o YAML (YAML necesita el
opcional `uv tool install "atipspec[openapi]==1.0.1"`, leído con el cargador seguro). De OpenAPI, cada
operación se identifica por `operationId` (o `MÉTODO /ruta`) y su firma cubre método, ruta,
parámetros, cuerpo de la petición y respuestas; los `$ref` locales se resuelven. Con
`"exports": {}` el documento es la declaración. Un documento se reconoce por la versión `openapi`
o `swagger` de su primer nivel, esté donde esté en el archivo. Swagger 2.0, las referencias a otros
archivos o URL, YAML sin PyYAML, callbacks, webhooks y links de respuesta no se leen, y los
esquemas anidados a más de seis niveles solo se comparan hasta esa profundidad; todo ello aparece
como límites («OpenAPI coverage incomplete», «Not verified»), y el contrato nunca se da entonces
por compatible. Las
operaciones son nodos del grafo que el documento provee. Las diferencias y los requisitos de
consumidores sin cumplir aparecen como incidencias. El Markdown guiado se observa con
independencia de su aprobación. La búsqueda incluye el historial solo si se pide.

**Almacenamiento.** Dos bases SQLite locales, ambas ignoradas por Git. `.atipspec/index.db` es
derivada: archivos, grafo, búsqueda y caché. Puedes borrarla o reconstruirla en cualquier
momento. Se vuelve a leer sola, una vez, cuando una versión lee los archivos de otra forma, cambia la versión de Python o se
instala el lector de YAML; una versión que no cambia nada de eso no vuelve a leer nada. Un proyecto de más de 1.000 archivos se
lee en tandas cortas, y otras sesiones trabajan entre una y otra.
`.atipspec/state.db` es operativa: tareas, sesiones, turnos, eventos, reservas, aprobaciones, lo que una orden encontró antes de
ejecutarse y el registro de los registros sellados. Una reconstrucción nunca la toca. Los checkpoints, ejecuciones y evidencias
sellados están en `.atipspec/state/records/`, y cada uno dice qué versión lo hizo. Con un índice dañado, cierra los clientes y
ejecuta `atipspec index --rebuild`; una página abierta de `monitor --web` también lo dice. Solo los archivos del índice se apartan
en `.atipspec/tmp/`. Una `state.db` dañada nunca se mueve automáticamente.

`restore` lista las copias de `state.db` que se hicieron antes de que una versión cambiara su forma, o repone una. Cualquiera
puede listarlas; solo una persona en una terminal repone una, y antes se copia lo que hay ahora. Consulta [compatibilidad](compatibility.md#copies).

Python usa extracción AST. Los patrones y llamadas de JS/TS son aproximados. Los demás lenguajes
tienen cobertura de archivo. Los archivos de más de 1 MB se resumen con hash sin analizarse.
Un archivo que no se puede analizar, un documento que no se puede leer o un repositorio que no está aquí solo importan a la
tarea que los cambia o depende de ellos; entonces puedes aceptarlo.
Los IDs del grafo incluyen `repo:api`, `dir:api:src`, `file:api:src/users.py#Users.list` y
`mem:access`. Usa las aristas entrantes para el impacto. La profundidad va de 1 a 8, hasta 300
aristas. Los ciclos cubren solo el subgrafo devuelto.

El contexto clasifica las fuentes en obligatorias, directamente relevantes, opcionales e
históricas. Cuando las restricciones y políticas vigentes no caben enteras, de cada una se da el comienzo, y las que aun así no
caben se cuentan: el trabajo sigue y al asistente se le dice dónde leerlas. Si no cabe ni una, o si el repositorio que las tiene falta o está incompleto, como en un
sparse checkout, no se da ninguna y tu asistente no puede hacer nada, ni siquiera leer: sube `tokens` o trae el repositorio entero. Con un `--budget` propio las recibes enteras o nada. El presupuesto estima el texto a tres bytes UTF-8 por token.
Define `tokens` en el manifiesto o redúcelo por petición. Las recomendaciones son CONTINUE,
ISOLATE_RESEARCH, DELEGATE, CHECKPOINT o FRESH_CONTEXT; son sugerencias. A través de los hooks,
una sesión recibe cada entrada una vez, y otra después de que su cliente compacte o limpie la conversación. De una muy larga llega con la petición solo el comienzo, con el nombre de su archivo, y entera con la primera edición del trabajo del que trata. Los roles son opcionales. Una tarea combina
factores explícitos, rutas del alcance y las reglas aplicables más estrictas. LOW se ejecuta de forma autónoma, MODERATE con sus pruebas,
HIGH prepara el cambio y espera a una persona antes de integrarlo o de la operación sensible,
CRITICAL espera a una persona antes de la acción sensible y FORBIDDEN bloquea.

**Riesgo.** El nombre de una carpeta por sí solo no pregunta a nadie. Un archivo bajo una ruta como
`auth/`, `permissions/` o `security/` es HIGH solo si es código o configuración y su contenido,
antiguo o nuevo, trata del control de acceso, otro código lo usa o no se puede leer. En cualquier
otro archivo, quitar o cambiar una comprobación de acceso, o añadir algo que abre el acceso,
también es HIGH. Los documentos, los estilos y las pruebas no cuentan por su ruta (las pruebas
debilitadas tienen su propia comprobación). Las migraciones, SQL, la infraestructura, las
dependencias, las credenciales, las reglas del workspace, la configuración de los clientes,
`AGENTS.md` y `CLAUDE.md` cuentan por su tipo. Las señales son patrones de texto: pueden no ver una
comprobación escrita de forma poco habitual, y se evalúan de nuevo con el contenido final en
`finish`. Una línea de shell que descarga código y lo ejecuta, en cualquier forma, es CRITICAL
(`remote-code`); solo descargar, no. El trabajo que una persona rechazó, o que espera una decisión,
conserva la reserva de sus archivos mientras está en pausa. Quien continúa otro trabajo en pausa y
sin verificar se compara con el contenido anterior a ese trabajo. Lo mismo vale para lo que cambió fuera
de los archivos de una tarea o no se sabe quién cambió, también tras `resume --reconcile`, hasta que
responde por ello una tarea que se completa o una persona. Una configuración del workspace que
cambió una orden se pregunta también en el siguiente trabajo, hasta que una persona la acepta.

**De quién es un cambio.** El trabajo se compara con el último contenido por el que alguien respondió: lo que dejó una tarea
completada o una persona, o lo que Git trajo de otros. Lo que trae un `git pull` o la fusión de una rama remota no es de nadie
de aquí: no detiene ninguna tarea ni se le carga a ninguna. Una prueba o una comprobación de acceso debilitada aquí se sigue
comparando con lo que había antes, aunque su tarea se pause o se cancele, el cambio se confirme o un formateador reescriba el
archivo. La fusión de una rama hecha en este clon cuenta como trabajo hecho aquí. Un commit es de otra persona cuando está en
una rama de un remoto y este clon no lo hizo, igual para pruebas, comprobaciones y especificaciones. En un archivo que
cambiaron los dos, solo tu parte cuenta como tuya si va después de la suya (`git pull --rebase`, o un cambio hecho tras el
pull). Cuando una fusión junta las dos, todo cuenta como tuyo y se pregunta a una persona, también si lo debilitado es lo suyo.
Una carpeta registrada dentro de un repositorio mayor sigue la historia de ese. Cuentan como tuyos, y se pregunta a una persona:
un commit ajeno traído con `git cherry-pick`, `git merge --squash`, `git pull` de una dirección o `gh pr checkout`. Lo que una
persona aceptó en una tarea no se pregunta otra vez en otra que estaba abierta entonces, mientras siga igual y no lo haya
escrito esa otra; no deja ejecutar ninguna acción. Cuando una tarea que aún no cambió nada pasa a otra rama, parte de lo que
tiene esa rama. Cuando lo que bloquea una tarea viene de un trabajo anterior que nadie verificó, el mensaje nombra esa tarea.
Si se pierde el registro de lo que había al empezar una tarea, el mensaje da la salida: `atipspec task cancel ID`.

Solo cuenta el código: los comentarios, los docstrings, el formato, el orden de los imports, los
nombres de clase y los estilos no, y tampoco una comprobación de acceso que pasa entera a otro archivo
de la tarea o que solo rechaza más. Las páginas y los componentes se juzgan como cualquier otro
archivo, sea cual sea su carpeta: quién puede hacer qué lo decide el servidor. Las plantillas y páginas que se ejecutan en el servidor cuentan como código. Una aprobación cubre el
contenido que la persona vio: si un archivo que necesita una decisión cambia después, `finish` vuelve
a preguntar. El trabajo que empezó antes de una actualización de AtipSpec no se puede
comparar, así que pregunta y lo dice.

**Qué hace una orden.** Una línea que escribe un archivo es una edición, también con una opción de
salida como `curl -o`, `pytest --junitxml` o `eslint --fix`; escribir en `.atipspec/tmp/` o en
`/dev/null` no lo es. También se clasifica lo que ejecutan `sh -c`, `eval`, `timeout`, `sudo` o `ssh`,
y el `command` de cualquier otra herramienta. Descartar trabajo sin confirmar (`git checkout .`,
`git restore`, `git stash drop`) es un borrado; `git checkout release/1.x` no, salvo que un archivo se
llame así, y tampoco `rm` de algo en `.atipspec/tmp/`, de un archivo concreto de la carpeta temporal o de cualquier cosa de la carpeta que Claude Code da a cada sesión para sus archivos (`scratchpad_dir`; Codex no dice cuál es la suya).
Tampoco lo es borrar lo que un build vuelve a crear (`dist`, `node_modules`, `__pycache__`…) si Git lo ignora. En `dist`, `build`,
`out`, `target`, `coverage`, `htmlcov`, `bin`, `obj` y `_build` pregunta cuando encuentra algo que parece dejado por una persona: una base de
datos, un volcado o una copia, también comprimidos, un documento de oficina o un PDF, una clave o un `.env`, otro checkout de Git, una
carpeta llamada `local`, o un `.md` o `.txt` que ninguna herramienta conocida escribe. También pregunta si un segundo no basta para
mirar. Lo que es igual que un archivo que Git conserva no cuenta. En el primer nivel de `bin` también cuenta un script: lo que empieza por `#!` o acaba en `.sh`, `.bash`, `.zsh`, `.fish`, `.py`, `.rb`, `.pl`, `.ps1`, `.js`, `.mjs`, `.ts`, `.bat`, `.cmd`, `.php`, `.lua` o `.sql`. Los certificados y almacenes de claves, `id_rsa`, los cuadernos (`.ipynb`), `.psd` y `.blend` cuentan en cualquier sitio. Nada más se reconoce: una imagen, o un script en otro sitio, se borra sin preguntar.
El texto de un here-document son datos solo si lo lee una orden que únicamente guarda o muestra texto y nada
lo ejecuta después en la línea; el mensaje de `git` y `gh` también son datos. Enviar un archivo fuera pregunta,
también dentro de una dirección o como copia (`scp`, `aws s3 cp`, `| ssh`); enviar datos a esta máquina, no, salvo que la línea ponga un proxy (`http_proxy=…`). Una línea que no se puede leer
pregunta si nombra algo grave. Ejecutar un archivo que una orden anterior de la sesión descargó (`curl`, `wget`, `scp`, `aws s3 cp`, `gsutil cp`…)
o desempaquetó de una descarga también pregunta, igual que iniciar otro cliente de código. Una carpeta nueva que salió de un archivo comprimido cuenta entera, también después de moverla, salvo un
script que el agente escribe en ella y ejecuta por su nombre. Una descarga que falló solo se olvida cuando su línea decía adónde iba el archivo y ahí no hay nada. Los archivos protegidos se reconocen sin importar las
mayúsculas y a través de comodines, llaves y variables. Cuando una orden de la que no se esperaba que
escribiera cambió archivos y no había ninguna tarea abierta, esos cambios reciben su propia tarea al
terminar la orden, la respuesta o la sesión; el aviso dice que cambiaron mientras tanto, no quién lo
hizo. Una orden que sigue después de su llamada (la opción de segundo plano del cliente, `&`, `nohup`, `setsid`, `disown`,
`docker … -d`), o cuyo final nadie comunicó, se sigue hasta que pasa un día sin señales de su sesión: lo que cambia, también
`workspace.json`, va a una tarea o al siguiente `finish`, en cualquier sesión o cliente. Cuando un `finish` se completa, o una
persona cancela la tarea, ese contenido es el nuevo punto de partida. Si la rama cambia antes de que la tarea haya cambiado ningún archivo, el
trabajo sigue allí. Después, también sigue en una rama nueva que una orden de la tarea crea desde el
mismo commit sin cambiar nada más (`git switch -c`), salvo que se llame como una compartida (`main`,
`release/…`) o como una que ya tiene un remoto. Cualquier otro cambio de rama detiene la siguiente edición, nunca una
lectura: el mensaje trae la línea `atipspec resume … --reconcile` que la persona ejecuta en su terminal
tras revisar el cambio. Una tarea declara hasta 100 archivos, y se pueden
verificar hasta 5000 cambiados por sus órdenes.

**Cómo se lee una orden.** Las órdenes habituales están en una tabla. De las demás (una shell, un intérprete, `ssh`, un
programa que no está en la tabla) AtipSpec no averigua qué hacen: son una edición incierta y, si el texto que reciben nombra
algo grave, como `rm` o `terraform apply`, decide una persona. El código que recibe un intérprete cuenta solo cuando ejecuta
órdenes (`os.system`, `child_process`…), borra archivos, envía datos fuera o nombra un archivo con credenciales. Cuenta también
cuando el intérprete se arranca de otra forma: con otras opciones delante del código (`python3 -O -c …`, `node -r m -e …`,
`bash +e -c …`), con el código pegado a su opción (`python3 -c"…"`), dado a un módulo (`python3 -m timeit …`) o a través de un programa
que lo arranca (`uv run -- python -c …`, `flock x python3 -c …`). Un `#` es con seguridad un comentario al principio de una línea o tras
un espacio o un tabulador. En cualquier otro sitio, y dentro de un `${…}`, un `((…))` o un patrón entre paréntesis que sigue abierto, o
después de `=~`, puede no ser un comentario para un shell: la línea se juzga de las dos maneras y cuenta la peor.

| Qué ocurre | Cuándo |
| --- | --- |
| Se rechaza | Una orden leería un archivo con credenciales (`cat .env`, `cp .env x`, `python3 tool.py .env`), un código que nombra uno además usa la red, o la línea registraría una decisión que es de una persona, también repartida entre varias órdenes (`alias a=atipspec; a approve`) |
| Se pregunta a una persona | Borra, descarta trabajo sin confirmar, despliega, migra, publica, integra (`git push`, `git pull`, `git fetch` de una dirección o hacia una rama o referencia tuya), mueve una rama a la fuerza (`git branch -f`), escribe o borra dentro de `.git/` sin Git (leer ahí no pregunta), cambia dónde está un remoto (`git config remote.origin.url …`), envía fuera archivos o variables, necesita más privilegios, ejecuta lo descargado, inicia otro cliente de código o cambia los archivos que gobiernan AtipSpec. También cuando el código de un script, o un texto que `echo` escribe en un archivo, nombra un archivo con credenciales: la pregunta dice `Why: names a file with credentials` |
| Sigue | Lee, prueba, compila, instala dependencias o edita los archivos del proyecto |

`echo .env >> .gitignore` también pregunta. Un código que solo abre el archivo para una biblioteca (`load_dotenv(…)`, `dotenv_values(…)`, `config(…)`,
`verify=`, `cert=`) y usa la red pregunta, no se rechaza. No preguntan: `git fetch origin feature/login`, dar formato o listar un archivo recién
descargado (`python3 -m json.tool`, `python3 -m zipfile -l`, `npx prettier --write`) ni copiar `.claude` a la carpeta temporal. Borrar una
especificación con `rm` o `git rm` es una sola pregunta.

**Qué no se ve.** Esto evita accidentes. No es una frontera de seguridad, y estas órdenes no preguntan a nadie:

- Un secreto que la línea no nombra: `grep -r PASSWORD .`, `tar czf - .`, `docker compose config`, una biblioteca que
  carga `.env` por su cuenta o un nombre construido a trozos. Tampoco una orden que lo imprime: `gh auth token`,
  `kubectl get secret -o yaml`, `cat ~/.config/gh/hosts.yml`.
- Una herramienta, o una orden de una herramienta, que no está en la tabla: `redis-cli FLUSHALL`, `rclone copy`, `argocd app sync`,
  `mvn deploy`, `gradle publish`, `gem push`, `yarn npm publish`, `docker compose push`, `npm unpublish`,
  `aws ec2 terminate-instances`, `gh api -X DELETE`, `ssh` a otra máquina, `mail`, `kill`, `reboot`, `psql < archivo.sql`…
- Lo que hace un script del proyecto o un paquete instalado: `bash deploy.sh`, `npm exec`, `pip install` de una dirección. Tampoco
  el código dado a un intérprete a través de uno de ellos (`bundle exec ruby -e …`), ni lo que un módulo de Python trae y ejecuta.
- Una página de especificación que escribe un script que además oculta su commit. `git reflog expire`, `git reflog delete`, `git
  update-ref refs/remotes/…`, `GIT_REFLOG_ACTION=` (también con `export` o `declare`), `core.logAllRefUpdates`, escribir dentro
  de `.git/` (también con `git log --output=`) y `git config` cuando escribe dónde está un remoto o qué se le sube, `url.….insteadOf`,
  `push.default`, `branch.NOMBRE.remote` o `branch.NOMBRE.pushRemote`, también para quitarlo, sí preguntan cuando la línea los nombra.
  También `git config -e`, uno de esos ajustes dado con `-c` a un fetch o a través de un alias creado en la misma línea, y una opción
  del propio `git` que AtipSpec no conoce.
- Un ajuste de Git cuyo nombre la línea no dice entero (`git config "$K" …`), uno dado con `GIT_CONFIG_COUNT`, o el editor de
  Git que pone otra orden de la línea (`export EDITOR=…`).
- Un shell al que se le dice que no lea comentarios (`shopt -u interactive_comments`), y cualquier otra forma de escribir uno que
  aquí no se conoce: la lectura de una línea no es un shell.
- Un script, o un proceso en segundo plano, que falsifica el historial local de Git: una prueba debilitada en él puede pasar por
  un cambio de otra persona. Lo mismo con lo que vuelve del remoto como un commit que este clon no hizo: tu propia pull request
  integrada con squash o rebase, o lo que publicas desde otro worktree que ya no existe.
- El trabajo que se pierde sin un borrado: `mv`, `truncate`, `: > archivo`. Git lo muestra si estaba confirmado.
- Una orden codificada, o construida por otra, en la misma línea. Lo mismo con una decisión escondida a propósito: `app?ove`,
  `${X#x}`, un texto codificado, o un script escrito en una llamada y ejecutado en otra.

`tests/shell_lines/`, en el repositorio, tiene las listas de órdenes con lo que se espera de cada una. Si necesitas más, enciende
el sandbox de tu cliente: mira [Archivos con secretos y el sandbox](../limits.md#sandbox).

**Ciclo de vida.** Una sesión es una conversación de un cliente. Un turno es un prompt y su
respuesta. Un prompt nunca crea una tarea: la crea la primera edición de una sesión sin tarea
abierta, con el objetivo de ese turno. Los prompts siguientes son turnos de la misma tarea. El
que se envía mientras el cliente aún trabaja espera como un turno propio. El final de una
respuesta deja la tarea `implemented` (cambios sin verificar) o `waiting_input`; nunca la
completa. La primera vez que deja cambios sin comprobar, el hook pide al asistente que siga y los compruebe; solo se avisa a la
persona si no lo hizo. No se dice nada cuando la respuesta termina con una pregunta para ella. Los estados son `created`, `ready`, `in_progress`, `waiting_input`,
`waiting_approval`, `blocked`, `implemented`, `verification_pending`, `verified`, `completed`,
`failed`, `interrupted` y `cancelled`. Solo `finish` completa una tarea, y solo si cada
comprobación obligatoria pasa o la aceptó una persona. ACCEPTED, SKIPPED y UNKNOWN nunca cuentan como superadas.

Begin registra una línea base de edición acotada. Finish comprueba el delta indexado, el
alcance, las dependencias, los contratos, la solidez de cada test, la vigencia de los informes y
la política actual. Desde MODERATE, el código o las dependencias que cambian exigen un informe JUnit
posterior al último cambio, y también los criterios nombrados: consulta [cuándo hace falta una
prueba](../quality/tests.md#needed) y [qué altera un cambio](#what-a-change-alters). Con riesgo, primero va el informe y después decide la persona, una vez. Sin informe, solo una
persona puede aceptar que termine, con [`approve --no-tests`](#atipspec-approve). Una orden de efecto incierto cuenta cuando termina: si cambió archivos que
ejecuta un programa, el cambio es MODERATE mientras sigan cambiados; si no cambió nada, o solo
texto, no añade nada. Un informe con pruebas fallidas mantiene abierta la tarea hasta que lo
sustituya otro más reciente en la misma ruta o uno en el que esos casos pasen: no basta con
omitirlo ni con la aprobación de una persona. Una acción CRITICAL, el trabajo HIGH al hacer
finish y un finish cuyas pruebas dejan de esperar un valor existente que el objetivo no menciona
esperan en `waiting_approval` la decisión de una persona. La evidencia vincula la instantánea y
los resultados importados por digest, sin autenticar su procedencia. Handoff acepta listas
llamadas `scope`, `completed`, `pending`, `criteria`, `decisions`, `discarded`, `risks` y
`evidence`. Resume acepta el ID de una tarea abierta o un checkpoint. Los cambios dentro del
alcance de la tarea o en las decisiones y contratos en los que se apoyaba detienen la
reanudación hasta que los revises y pases `--reconcile`. Una aprobación nunca pasa a otra
sesión; la misma sesión conserva las suyas.

El servidor MCP por stdio expone estas herramientas, cada una con un efecto declarado (`read` o
`state`). Los informes XML deben estar en `.atipspec/tmp/`. La retención de eventos por defecto
es 1.000. En `.atipspec/workspace.json` define `retention`, `idle_seconds`, `approvals`
([cuándo decide una persona](configuration.md#atipspecworkspacejson)) y `budgets` por
tarea. El contexto estimado y el consumo comunicado por el proveedor se registran por separado.
El consumo desconocido queda en null.

`status search graph context task begin finish evidence resume tasks show agents review checkpoint`

```json
{"retention":1000,"idle_seconds":120,"budgets":{"tools":40,"retries":3,"seconds":900,"delegations":2,"estimated_tokens":8000,"tokens":12000,"cost":2.5}}
```

### `atipspec doctor`

```text
atipspec doctor [--root DIR] [--probe] [--json]
```

Una línea por cada área que necesita atención (WARN, ERROR, NOT_CONFIGURED, UNAVAILABLE, UNSUPPORTED o UNKNOWN), primero
los errores, y una línea con las que están OK: entorno, dependencias, workspace, configuración, permisos, proveedores,
SQLite, índice, FTS, conocimiento, repositorios, memoria, agentes y si los archivos que escribió `init` son de esta versión. `--json` añade el detalle de cada una y las
limitaciones conocidas.
Un workspace sano puede no tener clientes. La línea cli indica si el `atipspec` del PATH es la
instalación en uso; otra distinta en el PATH (una versión anterior) es un aviso. Sale con 1 solo si
la política obligatoria o el almacenamiento no se pueden usar.

### `atipspec connect`

```text
atipspec connect claude|codex [--root DIR] [--project] [--dry-run | --check | --disconnect] [--probe] [--json]
```

`init` cubre el trabajo diario. `connect` añade para un cliente los mismos hooks, bloque y skill,
además del servidor MCP del proyecto: úsalo solo si quieres MCP. `disconnect` retira lo que escribió
cualquiera de los dos y conserva lo que añadiste o editaste, listado en `kept`. En un proyecto
guiado (`.atipspec/config.yaml`), y para un cliente que se sabe que no tiene hooks (más antiguo de
lo admitido, Windows o desactivados), `connect` escribe un bloque neutro que se apoya en las
herramientas MCP y no instala la skill `atipspec-work`. Sin `--probe` la versión no se verifica y
se escriben el bloque y la skill diarios.

Previsualiza, comprueba, instala o retira la integración del proyecto. El proyecto es el único
destino. Previsualiza antes de escribir. Un conflicto cancela todo el grupo de cambios. Solo el
sondeo explícito ejecuta la orden de versión del cliente. Sin una versión verificada se
instalan solo las instrucciones y MCP. Los hooks instalados por versiones anteriores se
actualizan en su sitio. Claude Code recibe SessionStart, UserPromptSubmit, PreToolUse,
PostToolUse, Stop, Interrupt y SessionEnd; Codex recibe además PostModelRequest, que comunica el
consumo de tokens, y ejecuta SessionEnd e Interrupt con un límite de 3 segundos. Aprueba el
servidor MCP del proyecto y los hooks en cada cliente.

Lo que cada cliente permite a AtipSpec, verificado para esta versión (`doctor` informa del estado real):

| Capacidad | Claude Code | Codex |
|---|---|---|
| Hooks (con `--probe` y una versión compatible) | sí | sí, desde la versión que indica `doctor` |
| La persona decide en el propio aviso del cliente | sí, en los modos de permisos default, acceptEdits, plan y auto | solo para aprobar, en el modo default, con las reglas que instala `connect` (experimental) |
| La persona decide sobre el trabajo contestando en el chat | sí, cuando anota quién envió cada mensaje (visto en 2.1.358) | sí, en una sesión de la persona; no dice quién escribió |
| Decisiones cuando se omiten los avisos (`bypassPermissions`, `dontAsk`, `claude -p`, Agent SDK) | solo CLI | solo CLI |
| Consumo de tokens | no se informa | se informa (PostModelRequest) |
| Coste, subagentes | no se informa | no se informa |
| Hooks de fin de sesión e interrupción | sin límite de AtipSpec | límite de 3 segundos |

El cliente informa de que una llamada se ejecutó, no de quién la permitió: una decisión tomada en
el aviso del cliente se registra como «client permission prompt», nunca como una identidad
confirmada. Un hook o callback de permisos configurado en el cliente puede responder a ese aviso; AtipSpec no puede distinguirlo.

Codex pregunta mediante `.codex/rules/atipspec.rules`, que `connect codex` instala junto con los
hooks y `disconnect codex` retira. Las reglas son una función experimental de Codex: solo las lee en
un proyecto de confianza y al arrancar, así que inicia una sesión nueva después de conectar. Si el
archivo falta, se editó o es posterior a la sesión, o el modo de permisos no es el default, el hook
deniega la orden y la persona aprueba en una terminal.

Los archivos que escribe connect no nombran ninguna ruta de esta máquina, así que el equipo
puede versionarlos: los hooks ejecutan `atipspec hook CLIENTE` y el servidor MCP `atipspec
workspace mcp`, y ambos encuentran el workspace desde el directorio en que los lanza el cliente.
Nombran `atipspec` cuando el del PATH es esta instalación; si no, nombran la ruta absoluta de esta
instalación, connect lo avisa y esos archivos no deben versionarse. PreToolUse falla de forma
segura en ambos clientes si el hook no puede ejecutarse (`onFailure: block`; Codex desde 0.173.0).
El bloque, la skill y la regla llevan la versión que los escribió y una marca de su contenido: cualquier clon sabe si alguien
editó uno. El siguiente `init` o `connect` actualiza los que nadie editó, conserva los demás y no toca lo que escribió una versión
posterior.

### `atipspec disconnect`

```text
atipspec disconnect claude|codex [--root DIR] [--dry-run] [--json]
```

Retira exactamente lo que añadieron connect o init, usando el recibo local o, en un clon que no lo tiene, las marcas de lo que escribió AtipSpec. De un archivo editado
después solo se retira lo que escribe AtipSpec; lo que editaste se queda y aparece en `kept`, o
como conflicto cuando no se pueden separar. En un clon nada dice quién pidió que Claude Code no lea archivos con secretos: esas reglas se quedan, y te lo dice. Si borraste el bloque entero, es un conflicto y no se retira nada: ejecuta `atipspec init` (en un proyecto guiado, `atipspec connect` con ese cliente) para reponerlo y vuelve a desconectar. Los hooks deniegan a un agente que intente ejecutar
esta orden o editar desde una shell los archivos de hooks del cliente.

### `atipspec hook`

```text
atipspec hook claude|codex [--root DIR]
```

La configuración generada envía JSON por stdin. Cada llamada a una herramienta se clasifica con
una tabla de efectos declarados; las órdenes de shell se dividen como lo hace el shell, con sus
comillas y sustituciones, y se clasifica cada parte: una orden es una lectura solo cuando todas
son lecturas conocidas. Las herramientas desconocidas cuentan como ediciones de efecto incierto.
Las herramientas con ruta de archivo solo trabajan dentro del workspace; la excepción es leer
las salidas largas que Claude Code guarda para esa misma sesión. El adaptador puede denegar
llamadas reconocidas. Mantén activos los permisos nativos y la CI.

Al empezar una sesión, el hook añade después del contexto obligatorio y de las tareas abiertas un
mapa del proyecto de 1500 caracteres como máximo. Si los archivos del proyecto son de una versión anterior o posterior, lo dice una
vez en la sesión, para que el asistente te lo cuente. El mapa tiene: carpetas principales, puntos de entrada
declarados, cómo se ejecutan las pruebas y las órdenes `search` e `impact`. Solo lleva nombres del
índice, nunca contenido de archivos, y no se repite en cada petición.

Cuando el cliente compacta la conversación, se vuelven a decir las reglas vigentes, con el trabajo abierto: lo que se pidió, lo que se
acordó, lo que cambió y el siguiente paso.

Con cada petición, también con trabajo abierto, el hook añade hasta 8 cosas registradas que comparten palabras con toda ella:
decisiones, reglas, contratos y especificaciones que la sesión no ha recibido. Se encuentran por sus palabras y no por su significado:
alguna puede tratar de otra cosa, y puede faltar lo que está escrito en un idioma distinto al de la petición. Un borrador se da como lo
que es, «Nobody accepted it». La especificación aceptada va a su lado cuando la petición también trata de ella. Lo mismo vale para [lo que se decidió](artifacts.md#decisions). De una página de
`.atipspec/decisions/` se dice que no consta el sí de una persona, salvo que alguien aceptara ese texto en esta máquina o, con entrega guiada, se aceptara con el
[contrato](../flow/contract.md) y siga como entonces. Lo que un hook
añade a la conversación se corta en 9900 caracteres en Claude Code y en 9900 bytes en Codex, porque ellos cortan los textos más largos.

Un prompt es un turno de la tarea de la sesión, no una tarea nueva. El mismo ID de turno con el
mismo texto es un solo envío; Claude Code da a un prompt que espera el ID de la respuesta en
curso, así que el ID por sí solo no decide. Sin un ID de turno del cliente, el mismo prompt
repetido en 10 segundos es el mismo envío y se registra como duplicado inferido. Tras un turno
que terminó el trabajo (Stop) o un checkpoint, una petición nueva cuya primera edición toca solo
archivos sin relación conocida con la tarea (ningún archivo compartido, import, llamada, enlace
declarado, dependencia de repositorio ni contrato) abre su propia tarea; lo relacionado sigue en
la misma tarea como aclaración. La separación se registra como inferida.

### `atipspec sync`

```text
atipspec sync [--root DIR] [--rebuild] [--json]
```

Actualiza los archivos locales y la memoria. Esta orden nunca contacta con un remoto.

### `atipspec index`

```text
atipspec index [--root DIR] [--rebuild] [--json]
```

Alias de sync. Rebuild regenera el índice derivado; se conservan tareas, aprobaciones y
evidencias.

### `atipspec search`

```text
atipspec search QUERY [--root DIR] [--limit N] [--history] [--json]
```

Busca nodos vigentes y observados. Pide el historial explícitamente para decisiones retiradas. Lo
que solo dice un borrador de una especificación se da como tal, con el estado `proposed`. La
respuesta, de 1500 caracteres como máximo, da cada definición con ese nombre exacto como
`ruta:primera-última` línea, con los archivos y líneas que la usan, y después algunas coincidencias
más. Un uso que tiene un enlace del índice se da tal cual. En JavaScript y TypeScript decide el import, y una palabra
no es un uso: [más abajo](#who-takes-it) se dice cómo. De todo lo demás, otros archivos indexados que escriban el nombre
como palabra, líneas de comentario aparte, se listan como `by name`: primero los que importan el
archivo o una reexportación suya (también con el nombre nuevo, si se exporta como otro), luego el
resto. No todos: para una función o clase (no un método), un archivo que define el mismo nombre en su
nivel superior, o que llama a otra definición suya, y no importa ni el archivo ni una reexportación,
solo se lista si escribe `.nombre`. Un nombre de Python que el archivo además liga de otra forma (un
parámetro, una asignación, un `def` o `class` anidado, `global`, dos imports distintos) no se toma
por el import: el uso sale como `by name`. Un nombre definido varias veces mantiene separados los usuarios enlazados de cada definición.
Cuando una definición se repite en un archivo (sobrecargas, una propiedad y su setter), el rango es
el de la última que se ejecuta y las demás van como `also at`. Bajo `Could use it, by what they import` van los
sitios cuyo import podría ser ese archivo, sin que nadie pueda saberlo leyendo. `used by: no mention in the indexed files`
solo se dice cuando se ha buscado: ningún import es ese archivo ni podría serlo, y ningún otro archivo indexado escribe un
nombre que define ni el suyo: con su extensión (y su carpeta, cuando varios se llaman así) o, si es un módulo de Python, al
principio de un texto o fuera del código, con sus carpetas (`apps.users.urls`). También dice cuándo no hay
coincidencias y qué archivos no se pudieron analizar, y cuenta lo que deja fuera.

`--json` da cada resultado con los campos de antes más `path`, `line`, `end`, `also` cuando lo hay y,
en las definiciones, `used_by`, completo, `could_use`, con `path`, `line` y lo que importa en `imports`
(`*` es lo que solo se sabe mientras se ejecuta), y `not_looked_for`, lo que se puede decir cuando no hay ninguno;
`workspace search` sigue imprimiendo JSON.

Por MCP, `search` y `graph` recortan las listas largas `used_by`, `users`, `could_use`, `tests`, `tests_through`, `symbols`,
`criteria` y `decisions`:
`..._more` cuenta lo que queda y `all` es la orden que lo imprime,
con los mismos `--depth`, `--limit`, `--relation` y `--history`. Las definiciones de un `search`
se reparten 40 entradas de `used_by`.

Límites conocidos de estos usos:

- Solo se leen archivos indexados. No se leen los ignorados, secretos u ocultos, los de más de 1 MB
  o que no sean UTF-8, la prosa (`.md`, `.rst`, `.txt`, `.adoc`), `.atipspec/` ni los repositorios
  que no estén aquí.
- Un nombre construido en ejecución (`getattr`, concatenación de cadenas, reflexión) no se ve.
- Un cambio de nombre por asignación (`alias = name`) o por desestructuración de JavaScript
  (`{name: other}`) no se sigue: la línea que lo hace se lista, los usos del nombre nuevo no. Una reexportación se sigue por las
  sentencias `import` y `export` y por `*`. De un archivo con `exports` (CommonJS) que toma otro entero se supone que
  pasa lo que escribe suelto y no define él.
- Solo las definiciones tienen usuarios: funciones, clases, pruebas, operaciones y declaraciones
  `const` de JS/TS. Una constante de módulo de Python o un método de clase de JS no lo son; búscalos
  en el texto.
- `by name` puede ser otra cosa que comparte el nombre.
- Cada archivo que se lista `by name` se abre para decir su línea: un nombre que escriben miles de archivos tarda más.

#### Quién lo toma, en JavaScript y TypeScript { #who-takes-it }

Lo que define un módulo solo lo usa quien lo toma con un import que llega a él, también a través de otros archivos que lo
pasan, sean los que sean: `export { Card } from "./Card"`, `export *`, con otro nombre o como `default`. Se da como seguro, con la línea donde
el archivo lo usa. Quien escribe la misma palabra y la toma de una librería o de otro archivo, o de ninguna parte, no se
lista. Si nadie lo toma, dice `no import takes it` o, de un archivo, `no file imports it`; de ese archivo se lista entonces
quien escribe su nombre con la extensión, como la página que lo carga. Quien toma un archivo entero y no escribe el nombre, como
`lazy(() => import("./page"))`, va en `Could use it`.

Queda como pista, `by name`:

- cuando el import no dice qué toma (`import * as ui`, `import()` o `require()` sin nombres) y el archivo escribe el nombre;
- cuando lo que toma el archivo lo lleva dentro, y el archivo escribe `.nombre` o `const { nombre } = ...`: un objeto (`export const api = { load }`), lo
  que devuelve una función, o `Menu.Item = Item`. También cuando un `default` está hecho con él, como `connect(state)(Card)`, y el archivo lo llama así;
- cuando nadie puede saber qué nombra su import, y toma de ahí ese nombre: un paquete que no dice dónde está su código, un alias que solo
  conoce una herramienta de construcción, o un archivo que Git ignora;
- cuando el archivo lo toma y además define algo con ese nombre;
- cuando ningún import tiene que decirlo: un script sin `import` ni `export`, un `.d.ts`, lo que un módulo deja en `window`, `globalThis` o `global`, y lo que
  nombra con su archivo la configuración de lo que lo ejecuta (`handler: src/user.load`);
- cuando un `package.json` pide una herramienta que importa por su cuenta (Nuxt, `unplugin-auto-import`, `unplugin-vue-components`): quien lo llama, o lo escribe como etiqueta.

#### Qué nombra un import { #what-an-import-names }

Se averigua al escribir el índice. `search`, `impact`, `graph`, el riesgo de un cambio y el explorador usan lo que
se guardó entonces. Cuando un archivo llega o se va, o cambia uno de los ajustes de abajo, solo se vuelven a leer los
archivos cuyos imports pasan a significar otra cosa.

| Qué es | Cómo se guarda | Qué se sigue |
|---|---|---|
| Un archivo del proyecto | `file:REPOSITORIO:RUTA` | En Python, primero la carpeta donde empieza el paquete de quien importa; luego, desde ahí hacia arriba, en cada carpeta lo que declara su `pyproject.toml` (`pythonpath` de pytest, `package-dir` y `packages.find.where` de setuptools) y la propia carpeta; y después el único paquete con `__init__.py` que tiene ese nombre. En JavaScript y TypeScript, la ruta relativa con sus extensiones, el `main` del `package.json` de una carpeta o su `index`; `paths`, `baseUrl` y `extends` del `tsconfig.json` o `jsconfig.json` más cercano; y lo que exporta cada `package.json` del repositorio, de `dist/` (o `dist/esm/`) a su fuente: si no se encuentra, podría ser el `index` de `src/`. De varios con el mismo nombre, el código va antes que un `.vue`, y este antes que un `.json`. Sin `paths`, `@/` y `~/` son `src/` o la carpeta de `package.json`, si solo una de ellas tiene el archivo. También `import()`, `require()` e `import_module()` con un texto fijo, y el script de `.vue`, `.svelte` y `.astro`. Después, los demás repositorios del workspace |
| Una librería | `external:py:NOMBRE`, `external:js:NOMBRE` | La tiene el lenguaje, o la piden con ese nombre `pyproject.toml`, un `requirements.txt` o un `package.json`; o ninguna carpeta donde se buscaría tiene una, y están aquí todos los repositorios del workspace |
| No se sabe | `unresolved:REPOSITORIO:RUTA` | El archivo no está en el índice, hay dos que podrían ser (`x.ts` y `x.js`, o un paquete en una carpeta cercana y en otra que se declara más arriba), o parte del nombre se compone mientras se ejecuta, como en `import.meta.glob` y `require.context`. En Python, también un módulo que solo se encuentra si el programa arranca en su carpeta: uno de dentro del paquete de quien importa, o uno con el nombre de una librería en una carpeta que nadie declara y que no tiene `manage.py`. Los que podría ser se enlazan como `could-import`, con la evidencia `unknown`, y cuentan para el riesgo |

No se siguen: otros nombres que solo dan los ajustes de una herramienta de construcción (Vite, webpack), `imports` de
`package.json`, los ajustes que tiene una librería (`extends` de un paquete), las carpetas añadidas con `sys.path` o
`PYTHONPATH`, `require.resolve`, ni una ruta relativa que sale de su repositorio. Cuando otro archivo
acaba como la ruta escrita, se da como uno de los que podría ser. Después de borrar un archivo, también se da así para quien
importa algo con su nombre que nadie pide. El `#` con que empieza un alias se guarda como `%23`.

#### Qué altera un cambio { #what-a-change-alters }

Cuántos archivos usan otro no sube el riesgo: solo ordena y explica. Cada archivo que un trabajo cambió se compara con
lo que daba cuando el trabajo empezó, y se pide una prueba cuando algo que otro archivo ya usaba no es lo que era.
`finish` lo dice en una línea, y también la pregunta de terminar sin pruebas, en tu idioma:

```text
Alters      current (app/company.py), used by 21 files: app/bills.py, app/orders.py and 19 more
```

| Pide una prueba | No pide nada |
|---|---|
| Una función, una clase o un valor que otro archivo toma, o lo que usa dentro de su archivo | Un comentario, lo que documenta el código, cómo está escrito y el aspecto de una página (`class`, `className`, `style`, un bloque `<style>`) |
| Lo que hace un archivo al cargarse, para todos los que lo cargan. También lo que registra en otro sitio, y una importación que el archivo no usa | Algo nuevo que nadie usa todavía: una función, un valor, una clase, o un método de una clase que no extiende otra ni lleva decoradores. Salvo que se registre en algún sitio |
| Lo que ya no está o tiene otro nombre, también si el trabajo cambió, movió o borró a quien lo usaba | Lo que ningún otro archivo usa |
| Un archivo que se borró y que otros siguen nombrando | Un tipo de TypeScript, y los tipos de lo que una función recibe y devuelve: no existen cuando el programa se ejecuta |
| Lo que usa una prueba | Aquello de lo que solo están hechas las pruebas (`conftest.py`, lo que hay en `tests/`, `__tests__/` o `e2e/`), mientras no compruebe menos que antes |
| Las palabras de una página: un título, el texto de un botón | |

En la duda cuenta como cambiado el archivo entero, y se pide una prueba si alguien lo usa: cuando no se puede leer o pasa de
1 MB, cuando lo que dice una página parece un comentario (`image/*`), cuando ni un commit ni el trabajo tienen lo que había,
cuando un módulo se entrega a otra cosa como un valor, y cuando solo se sabe al ejecutarlo qué archivo se importa, o cuál de
sus nombres. Si nada tiene lo que había, la línea lo dice: `it cannot be told what changed in …`.

Python se lee con su propia gramática, y los tipos que declara cuentan, porque hay programas que los leen. JavaScript y
TypeScript, por sus palabras y sus llaves, y lo que ahí no se entiende es de todo el archivo. Una página de Vue, Svelte o Astro
es una sola cosa, sin sus comentarios ni su aspecto. Un cambio de más de 20 archivos necesita sus pruebas, cambie lo que cambie.

Lo que ninguna importación enseña no se ve: el código en cualquier otro lenguaje, una página o una ruta que un framework encuentra por
su carpeta, una orden a la que se llama por su nombre y una llamada por la red. Tampoco se ve que un archivo dé sus valores en otro
orden, ni lo que documenta una función cuando una herramienta lo enseña, como hace `--help`. El código que únicamente usa código
nuevo no se pide por sí solo.

### `atipspec graph`

El grafo, el informe de impacto y el tablero indican con `proposed` las especificaciones en borrador y los requisitos modificados. Un enlace refleja lo que declara la página. La aprobación se comprueba por separado. `impact` nombra aparte los criterios que solo tiene o cambia el borrador. `verify` evalúa la versión aceptada.

```text
atipspec graph ID [--root DIR] [--depth D] [--direction in|out|both] [--limit N] [--relation TYPE] [--history]
```

Sigue por defecto las aristas salientes. Cada arista indica su término del vocabulario
(`relation`: implements, depends_on, requires, affects, consumes, provides, validates,
constrained_by, supersedes, owned_by, related_to; `contains` y `defines` son estructura), si el
tipo guardado se lee al revés (`inverse`) y su `evidence`: confirmed (declarada, manifiesto,
sistema de archivos, import estático resuelto), inferred (una llamada resuelta por nombre, un
patrón JS/TS), external (una librería) o unknown (falta un extremo, o es uno de los archivos que un import podría nombrar). `--relation` acepta un término del vocabulario o un
tipo guardado. Los repositorios son `owned_by` de los equipos que nombra el manifiesto. Las
llamadas JS/TS solo se registran a través de imports o declaraciones del mismo archivo.
Comprueba la confianza y la cobertura antes de fiarte de una llamada inferida. Lo que una especificación nombra como `Code:` se guarda
como `implemented-by`, del requisito al código, y es `implements` leído al revés. `libraries` lista las librerías a las que se llega, y `unresolved` lo que el índice no tiene; una
entidad que la memoria o una decisión tiene como propuesta, inferida o retirada no está ahí, y sus enlaces solo se siguen con `--history`. Los de una especificación en borrador sí se siguen.

### `atipspec impact`

```text
atipspec impact ID [--root DIR] [--depth D] [--direction in|out|both] [--limit N] [--relation TYPE] [--history] [--json]
```

Empieza por las aristas entrantes para identificar los consumidores afectados. `ID` es el ID de un
nodo o la ruta normal de un archivo o de una carpeta, relativa a la carpeta actual o al workspace (con varios
repositorios, también a uno de ellos cuando ningún otro la tiene); una ruta ambigua lista los
candidatos. `graph` admite lo mismo. La respuesta, de 1500 caracteres como máximo, lista lo que
define el archivo, los archivos que lo usan con los nombres que usan, y sus pruebas (`by name`
cuando solo las une el nombre del archivo de prueba). Además de los enlaces del grafo, lista quien toma con un
import un nombre que el archivo define o, cuando no es un módulo de JavaScript o TypeScript, quien lo escribe, `by name` y al
final salvo que lo importe. Los
métodos solo se listan donde el grafo los enlaza: usa `search Class.name`. De un archivo sin nombres que el mapa lea (`.html`, `.css`) se lista quien escribe el nombre del archivo, también `by name`. `--depth` solo continúa
desde archivos enlazados o que importan, y tras el primer paso sigue solo los enlaces del grafo. De un archivo borrado se sigue
diciendo quién lo importa. Cuando no encuentra ningún uso, dice por qué si no lo ha buscado: lo que no está en el índice, un documento, o un
programa en un lenguaje cuyos imports no se leen. `--json` da el registro del grafo más `start`, `path`,
`symbols`, `users`, `could_use`, `not_looked_for` (ese motivo, o null), `tests` y, para un símbolo que el archivo ya no tiene, `missing_symbol`. Con
`--direction out` imprime el registro del grafo. Valen los límites de `search`.

**De una carpeta** (`atipspec impact src/prices/`, o `.`) dice quién la usa desde fuera, y no lo que se usa dentro:

- cada archivo de fuera, con los archivos de la carpeta que usa, también cuando los toma de otro archivo de fuera que los pasa (un
  `index.ts`, un `__init__.py`). Solo cuentan los imports y los enlaces, y nunca un nombre solo;
- las pruebas que importan algo de ella, también las que están dentro, y después las que llegan a ella a través de otros archivos (`through other files`);
- los criterios cuyo `Code:` o `Test:` nombra un archivo suyo;
- lo que se decidió sobre ella: lo enlazado a ella, a algo de dentro o a una carpeta en la que está; lo que la nombra por su ruta; y lo que
  afecta (`affects`) a una de esas especificaciones. Dice cuándo no consta el sí de una persona.

De las especificaciones y de las decisiones se leen hasta 100 de cada, y el resto se cuenta. La carpeta de un repositorio registrado es el
repositorio entero, y quienes lo usan son los demás. En `--json` una carpeta tiene además `inside` (cuántos archivos tiene), `tests_through`,
`criteria`, `decisions` (`title`, `path` y `agreed`), `criteria_more`, `decisions_more` y, en cada usuario, `of`: el archivo que usa. Ahí
`not_looked_for` puede venir con usuarios, cuando una parte de la carpeta está en un lenguaje cuyos imports no se leen.

### `atipspec approve`

```text
atipspec approve [TASK_ID] [--root DIR] [--as NAME] [--note TEXT] [--no-tdd | --no-tests WHY | --seen] [--json]
```

Aprueba la decisión que espera. En tu terminal, el ID solo hace falta cuando esperan varias
decisiones: entonces las lista con la orden de cada una. `atipspec task approve TASK_ID` es lo mismo.

En el chat no lo ejecuta nadie: la persona lee lo que decide sobre el trabajo, contesta ahí, y AtipSpec lo registra. Ver
[qué respuesta cuenta](../decide/approve.md#chat). Si lo ejecuta el asistente, se le dice qué enseñar y con qué pregunta terminar.

Para una acción, y en un cliente que no dice quién escribe, el agente ejecuta exactamente `atipspec approve TASK_ID`, solo en
su línea, y el cliente te pregunta, una vez. Si algo va antes, se le dice al agente y no se pregunta a nadie. Claude Code enseña la pregunta en su diálogo de permisos, y corta una larga
tras unas diez líneas: dicen cuántos criterios son nuevos, cambian o se quitan y empiezan por ellos, y `atipspec task show` la da entera;
Codex la enseña como mensaje y pregunta por la orden. Tu respuesta vale solo para esa
llamada, esa pregunta y ese contenido: si algo cambió mientras tanto, no se aprueba nada. La
orden nunca registra nada por sí misma cuando la ejecuta un agente, y se deniega cuando el cliente
no enseña sus diálogos a una persona. Cualquier otra respuesta necesita tu terminal. También ahí, si una especificación no es la
que se preguntó, no se aprueba nada: la pregunta se retira y se hace otra vez cuando el trabajo sigue.

Lo que solo se [propone decidir](artifacts.md#decisions) se pregunta igual, con «Do you agree that this is decided?» en tu idioma. Cuando es todo lo que hizo la tarea, el sí la termina.

`--no-tdd` pregunta si esa tarea sigue sin pruebas que fallen primero; cada criterio necesita igualmente una que
pase. Si su especificación aún no está acordada, la misma pregunta dice las dos cosas. La respuesta no permite nada más.

`--no-tests "WHY"` pregunta si la tarea termina [sin pruebas](../quality/tests.md#without), tal como está ahora, junto con su
riesgo. AtipSpec la verifica antes: no se pregunta a nadie mientras falle una prueba, falte por entregar un informe posterior al último cambio, a un criterio le
falte su prueba o quede otra cosa por corregir. El motivo es un texto entre comillas, de 10 caracteres o más y sin `$`, `` ` `` ni `\`. La comprobación se
registra como `ACCEPTED`, con el motivo, en `approvals`, en la tarea y en `exceptions` de su evidencia. Vale mientras el contenido
sea el mismo, y nadie puede hacerlo donde `allow_untested` es `false`.

`--seen` pregunta a una persona si comprobó ella misma lo que la tarea marca `[manual]`, y solo a quien dice que lo hizo. `atipspec approve` sin más
pregunta si lo acepta, con lo que el asistente dice que comprobó y cómo. Las dos se registran como `ACCEPTED` para ese texto y ese código, nunca como prueba
superada: la primera como `checked by a person` (comprobado por una persona) y la segunda como `accepted by a person` (aceptado). `--seen` no permite nada más.
En un terminal, una pregunta que nadie te enseñó todavía se enseña primero, y la misma orden con el ID la contesta.

Lo que escribas después retira la pregunta de una acción que no se ha ejecutado (un push, un borrado): un sí sigue valiendo y,
con cualquier otra cosa, el trabajo sigue y la acción se vuelve a preguntar si se intenta. La pregunta de una especificación,
y la de terminar un trabajo con riesgo, se quedan hasta que cambian los mismos archivos: eso retira la pregunta, no aprueba nada y `finish`
vuelve a preguntar.

En Codex, un sí solo cuenta cuando la sesión dice que contesta una persona (`approvals_reviewer = "user"`). Con su revisor automático,
o cuando no se sabe, la orden se deniega y decides en tu terminal.

Un sí a una orden cubre esa línea exacta, que la pregunta enseña, y lo que había entonces en el workspace: `git push --force`, otra
rama, `gh pr merge` o el mismo push tras un cambio nuevo preguntan otra vez. La misma línea sin cambios, no.

Una terminal no cuenta como la de una persona si están definidas las variables de un agente o si
Claude Code o Codex están entre los procesos que la iniciaron. Es una barrera, no una garantía: un
proceso puede soltarse de ambas cosas. Una orden que se muestra para decidir oculta solo sus secretos,
dice cuántos caracteres oculta y avisa cuando está cortada.

### `atipspec task`

```text
atipspec task [--root DIR] show [TASK_ID] [--root DIR] [--json]
atipspec task [--root DIR] assess GOAL [--file FILE] [--action ACTION] [--factor FACTOR] [--client CLIENT] [--role ROLE] [--budget N] [--depth D] [--json]
atipspec task [--root DIR] approve TASK_ID [--as NAME] [--note TEXT] [--json]
atipspec task [--root DIR] reject TASK_ID [--as NAME] [--note TEXT] [--json]
atipspec task [--root DIR] changes TASK_ID --note TEXT [--as NAME] [--json]
atipspec task [--root DIR] redirect TASK_ID --note TEXT [--as NAME] [--json]
atipspec task [--root DIR] scope TASK_ID --file FILE [--note TEXT] [--as NAME] [--json]
atipspec task [--root DIR] reopen TASK_ID [--note TEXT] [--json]
atipspec task [--root DIR] cancel TASK_ID [--reason TEXT] [--json]
atipspec task [--root DIR] withdraw [TASK_ID] [--json]
```

**Rompe guiones:** `task show` imprime ahora un resumen (1.200 caracteres como máximo), también
por una tubería. Añade `--json` para el registro completo, con todas las comprobaciones, archivos
y peticiones. Mientras haya una decisión pendiente, su pregunta se imprime entera, aunque supere
ese tamaño. Una orden muy larga se corta en la pregunta, que lo dice y nombra la orden que la muestra
completa.

Consulta una tarea con sus turnos o evalúa una acción propuesta sin ejecutarla. Cuando hace
falta una decisión, AtipSpec da al cliente una pregunta: primero qué se decide, en una frase, y después la acción
exacta, el riesgo y su motivo, y tu petición. Lo que no dice nada (sin dependientes, sin decisiones registradas) se
omite; `task show --json` lo conserva en `approval.brief`, y la pregunta tal como se hizo en `approval.question`. En Claude Code la persona responde en el propio aviso de
permisos del cliente, sin salir de él (salvo que el cliente omita esos avisos), y puede explicar
sus motivos en la conversación; el agente se adapta. En los dos clientes también puede aprobar en el
chat ([`atipspec approve`](#atipspec-approve)). Para cualquier otra respuesta, y siempre que el
cliente no pueda mostrar un aviso, la persona decide desde una terminal: `approve` deja continuar; `changes` devuelve el trabajo con las modificaciones de
`--note`; `redirect` propone una alternativa o una nueva dirección; `scope` sustituye los
archivos que la tarea puede tocar y el trabajo se evalúa de nuevo; `reject` lo detiene hasta
`reopen` o `cancel`: ni finish, ni reanudar, ni una llamada posterior del cliente levantan un
rechazo. `reopen` acepta lo que hay ahora: los archivos, la rama y los repositorios de los que
depende. Dice en dos líneas qué tarea sigue y qué había cambiado o se borró; `--json` da el registro completo, con
`accepted` al principio. AtipSpec nunca interpreta un prompt ni un mensaje del agente como la
decisión de la persona, y los hooks deniegan estas órdenes al cliente, salvo la aprobación exacta
por la que el propio cliente pregunta a la persona. Una
decisión es un registro sencillo de la tarea, el motivo, su riesgo, la acción propuesta, la
decisión, los cambios pedidos, cuándo y el resultado; no es una firma, ni una garantía, ni una
prueba de identidad. Cubre esa acción sobre esos archivos, hasta ese riesgo, para la sesión que
la pidió: archivos nuevos, un riesgo mayor, otra acción u otra sesión necesitan una nueva
decisión; los cambios menores dentro de ella, no. Las expectativas de prueba eliminadas después
de la decisión se evalúan de nuevo. Cuando no se sabe qué archivos tocará una orden, la
decisión cubre solo esa orden exacta. Claude Code no comunica una negativa: cuando la sesión
sigue con otra cosa, AtipSpec retira la pregunta, no registra ninguna decisión y vuelve a
preguntar si la llamada se repite. Editar las fuentes de los controles (entidades de política y
restricción, configuración de hooks y MCP del cliente) es CRITICAL: una persona decide antes del
cambio. Cancel cierra una tarea abierta y libera sus archivos; cancelar una tarea que espera una
decisión, o que fue rechazada, también es una decisión, así que solo puede hacerlo una persona en una terminal.

`withdraw` es para el asistente: prescinde de una acción que espera una decisión y no se ha ejecutado, y sigue. No aprueba nada, y la
misma acción se vuelve a preguntar. No sirve para un trabajo ya hecho ni para una especificación.

### `atipspec begin`

```text
atipspec begin GOAL --file FILE [--root DIR] [--client CLIENT] [--session ID] [--factor FACTOR] [--criterion TEST_ID] [--budget N] [--depth D] [--json]
```

Reserva de forma cooperativa los archivos indicados. Repite la opción de archivo o criterio para
añadir rutas o IDs de casos JUnit obligatorios. La respuesta da el riesgo con sus factores y cómo leer aquello en lo que se apoya (`atipspec context ID`), y termina con la orden `finish` de esta tarea. `task assess` da lo mismo sin empezarla. Por MCP,
begin, checkpoint y resume pertenecen a la sesión cuyo hook vio la llamada, escriba el agente la
sesión que escriba. El trabajo HIGH se prepara y se decide antes de integrar; el CRITICAL se
crea y espera la decisión de una persona. En una sesión que AtipSpec ya sigue con sus hooks, al asistente se le rechaza esta orden: su tarea ya existe, y una empezada a mano sería otra, con un riesgo que dice el propio asistente.

### `atipspec finish`

```text
atipspec finish [EXECUTION|TASK_ID] [--root DIR] [--report JUNIT] [--checked HOW [--evidence FILE] | --unchecked] [--json]
```

Con varias peticiones, o una larga, el final tiene una línea `Asked for` que dice cuántas hubo. Si un checkpoint dejó algo pendiente,
una línea `Was left` lo enumera. El asistente mira cada cosa y te dice lo que no está hecho.

`--checked "HOW"` dice cómo comprobó el asistente lo marcado `[manual]`: qué abrió y qué vio, en 10 caracteres o más. Se dice de los
criterios que nombra el texto (`AC-003`, `AC-SHOP-003`) o, si no nombra ninguno, de todos. Cuando dos especificaciones del trabajo tienen el mismo
ID, nombra la página en la misma frase, por su archivo o su capacidad: `AC-001 of fees.md: each row fits; AC-001 of queue.md: each row fits`.
Si nadie puede saber cuál es, no se guarda nada y la respuesta dice cómo decirlo. `--evidence FILE` nombra una captura o un informe de lo que vio, en
`.atipspec/tmp/` (repetible): tiene que existir, no estar vacío y ser posterior al último cambio. Con los dos, lo que la persona dejó al asistente
al aceptar la especificación queda resuelto como `REVIEWED`, y no se pregunta a nadie. Lo que no le dejó se le enseña, y decide ella.
Vale mientras haya lo mismo.

En una tarea que ya terminó, `--checked` con `--evidence` añade lo que se miró después, y el resumen dice `looked`. Ver [qué se guarda](../quality/tests.md#kept).

`--unchecked` termina aunque nadie comprobara lo marcado `[manual]`: cada uno queda como `SKIPPED`. Sin ello, la tarea espera a
[`atipspec approve`](#atipspec-approve).

**Rompe guiones:** `finish` imprime ahora un resumen (900 caracteres como máximo), también por una
tubería: resultado, fallos, qué se comprobó y qué no, y el siguiente paso. Añade
`--json` para el recibo completo, con su ID y cada comprobación. Los códigos de salida no cambian y `workspace finish` sigue
imprimiendo JSON.

Comprueba alcance, dependencias, deriva de contratos, solidez de cada test, vigencia de los
informes y resultados obligatorios, y deja la tarea en `completed`, `failed`, `blocked`,
`verification_pending` o `waiting_approval`. Una tarea completada queda cerrada. Un trabajo deshecho, del que no queda nada, es
`discarded`: la tarea queda `cancelled`, el código de salida es 0 y lo siguiente que se pida tiene su propia tarea. En una tarea
descubierta por sus ediciones, un cambio que ninguna llamada de la sesión explica se nombra
como de autor desconocido, y solo se pregunta si se borró, debilita una prueba o necesita a una persona por lo que es
(acceso, infraestructura). En una iniciada con begin queda fuera del alcance y falla. Un borrado que una persona autorizó antes de ejecutarse pasa; cualquier otro
bloquea la tarea. Cuando solo queda algo que una persona puede aceptar, `finish` lo pregunta y ella responde en el chat con
`atipspec approve ID`: esos cambios, un borrado, una prueba debilitada, otra rama, una dependencia o una configuración del
workspace que cambió, un presupuesto o lo que no se pudo verificar. La respuesta cubre exactamente lo que se mostró, y lo que
aparece después se vuelve a preguntar. Sirve para terminar la tarea y no deja ejecutar nada: un push, un merge, un borrado, un
despliegue o una publicación se preguntan aparte. Si hay muchos archivos, van primero los que necesitan a una persona por lo que son. Un enlace que apareció entre medias se nombra: nada lo sigue ni lo verifica. Las pruebas que fallan y los cambios prohibidos nunca se aceptan así.
Un archivo de código nuevo, o una función nueva sin una prueba nueva, en una tarea sin especificación da una línea
`Without specification, new test, review` con lo que falta: informa y no detiene nada. `Deleted` nombra lo que se borró sin preguntar porque Git
lo guarda como estaba.
`Authorized before it was written` nombra el código sensible que una persona autorizó antes del cambio, cuando la regla que lo pide es lo único que lo hace suyo de decidir: el trabajo termina entonces sin otra pregunta, y esa comprobación nunca dice que aceptó el resultado. `Already so` nombra los criterios cuya prueba pasó antes de cambiar el código, en la ejecución en que fallaron las pruebas nuevas. `Changed again, and nobody ever checked it` nombra lo que una persona aceptó sin que nadie mirara, cuando un trabajo posterior lo cambia.
Lo que una persona aceptó no aparece como comprobado: el resumen dice `Accepted by a person`, `Accepted by a person, no test proves it` para lo que es `[manual]`, o `Accepted by a person without
a review` en la revisión de seguridad, o `without a test` con [`--no-tests`](#atipspec-approve), y esa comprobación tiene el estado
`ACCEPTED`. Los recibos locales no prueban la aceptación funcional. Un informe es obsoleto cuando su archivo o su propia hora de ejecución (`timestamp`)
son anteriores al último cambio, así que tocar un informe antiguo no lo renueva. Una hora
sin zona se lee como local o UTC, la más tardía que el archivo permite: un informe anterior al cambio en no más que
tu diferencia con UTC puede pasar si alguien lo tocó; un informe
idéntico a uno usado antes del último cambio y sin hora de ejecución no se distingue de un
archivo reutilizado y no se acepta como vigente. Los informes superados dejan la tarea en
`reported`, no demostrada: AtipSpec no observa la ejecución. Cada comprobación indica su
`basis`: determinista, heurística o humana.

Cuando la tarea cambió los criterios de una especificación, `finish` exige además que una persona los haya acordado,
que la [prueba de cada uno](artifacts.md#specscapabilitymd) se haya visto fallar y pase ahora, y las revisiones.
Lo que la tarea [propuso decidir](artifacts.md#decisions) por primera vez no detiene nada: la tarea termina, `Proposed` dice cómo se pregunta, y espera en una tarea propia
(`proposed` en `--json`). Si ya se te preguntó y no contestaste, lo dice y nadie insiste. `Specs` nombra las especificaciones que este cambio dejó atrás y las que están a medias, con cómo seguir cada una, o que
alguien borró sin acordarlo: es un aviso. Con varios repositorios dice de cuál es, y `(+N more)` cuando no caben todas. Las órdenes que un contrato exige con
`require-command` no se ejecutan aquí: una persona confirma que pasaron.

### `atipspec tasks`

```text
atipspec tasks [--root DIR] [--status STATUS] [--json]
```

Lista las tareas recientes, filtradas por uno de los estados. Toda orden que acepta un ID de
tarea acepta también sus seis primeros caracteres, o más, si solo una tarea empieza por ellos. Una tarea cuya
especificación espera tu acuerdo dice `to be agreed`; en `--json`, su `status` y su `stage`.

**Rompe guiones:** imprime una tabla (1.500 caracteres como máximo) también por una tubería; lo
que no cabe se cuenta. Añade `--json` para la lista completa.

### `atipspec agents`

```text
atipspec agents [--root DIR] [--json]
```

Lista las sesiones observadas con sus turnos. Una sesión sin señal durante `idle_seconds` se
muestra como desconocida, nunca como activa.

### `atipspec approvals`

```text
atipspec approvals [--root DIR] [--task TASK_ID] [--json]
```

Lista las aprobaciones registradas con aprobador, sesión solicitante, caducidad y estado.

### `atipspec title`

```text
atipspec title "NAME" [TASK_ID] [--root DIR] [--json]
```

Da a una tarea el nombre que todas las vistas enseñan antes de su ID. Sin él, el nombre es el título de la especificación que la tarea
escribe o la primera frase de la petición: no se llama a ningún modelo. Si la petición no se registró, el nombre sale de la
especificación o de los archivos, y `task show` lo dice. Un asistente solo pone nombre al trabajo de su propia sesión, y no mientras una
persona decide sobre él. La lista de decisiones pendientes dice qué permite cada una, no el nombre.

### `atipspec looks`

```text
atipspec looks [person|assistant] [--with WHAT] [--root DIR] [--json]
```

Guarda quién mira lo que está marcado `[manual]` en este proyecto, como la persona dijo una vez: ella, o el asistente, y con qué. `WHAT` es un
nombre, como `Chrome`: lo que se vio va en `atipspec finish --checked`. Sin
argumentos dice quién lo hace ahora. Se guarda en esta máquina, cada sesión empieza sabiéndolo y `finish` dice cómo seguir. Es lo que propone cada
especificación nueva, y vale para ella cuando una persona la acepta: el asistente no se lo puede conceder solo.

Lo que una persona eligió solo lo cambia ella. Ejecutada por el asistente, la primera vez guarda lo que dijo. Después de que acepte una propuesta que lo dice, el asistente puede devolverle la revisión (`looks person`), y eso vale al momento; cualquier otra cosa que anote es una propuesta, que la siguiente especificación enseña con las palabras «Cambia lo que elegiste», y que su sí decide. Ejecutada por una persona en su terminal, cambia al momento. `WHAT` es un nombre de hasta tres palabras: una frase sobre qué mirar se rechaza. Lo que contesta está en el idioma de la persona.

### `atipspec checkpoint`

```text
atipspec checkpoint [TASK_ID] [--root DIR] [--pending WORK] [--json]
```

Interrumpe la tarea, libera las reservas y guarda el trabajo pendiente, las referencias y el
contenido de sus archivos. La lista de trabajo pendiente se conserva hasta que se declare otra.
La respuesta dice qué la detiene, qué se hizo y qué cambió sin saberse quién, qué falta, qué no pasó y la orden para
continuar, en la sesión de cualquiera de los dos clientes. Si nadie dijo qué falta, dice cómo hacerlo.

### `atipspec resume`

```text
atipspec resume [TASK_ID|SHA256] [--root DIR] [--client CLIENT] [--session ID] [--reconcile] [--json]
```

Continúa una tarea abierta, o un checkpoint, en otra sesión o cliente. Si no hay checkpoint, se
toma uno antes.
La respuesta es lo necesario para continuar sin volver a leer el proyecto, en este orden: qué la detiene o qué tiene que
decidir una persona, los cambios que pidió, las peticiones, los archivos cambiados, el trabajo pendiente con los
hallazgos de la revisión, los criterios acordados, las decisiones vigentes, cada comprobación abierta y el siguiente
paso. La primera petición y la última salen siempre enteras. Si algo se corta o se omite, lo dice y da la orden que lo
muestra. La sesión que la lee no la recibe otra vez con su siguiente mensaje. Desde una terminal, `resume TASK_ID` deja
la tarea en la sesión que la tenía; si esa terminó, en la próxima sesión nueva del cliente.
Los cambios ajenos se informan; los cambios en
los archivos, referencias o dependencias de la tarea exigen revisión y `--reconcile`, que
convierte el estado revisado en la nueva línea base fuera de los archivos propios de la tarea,
salvo lo que cambió allí mientras estaba abierta y de lo que nadie responde.
Usa el nuevo ID de ejecución con finish. `task show` de una tarea con checkpoint nombra lo que
exige esa revisión y entonces sugiere `--reconcile`. Los handoffs antiguos siguen siendo legibles.

Desde un terminal, `--client` sin `--session` deja la tarea para la siguiente sesión nueva de ese cliente: la primera
que edita la continúa, si es la única tarea que espera así. Las aprobaciones no se heredan, y una sesión que ya
estaba abierta no la toma.

Cuando el cliente preguntó si un cambio es aparte de una funcionalidad a medias y la persona dice que no, `resume`
vuelve a esa funcionalidad. La tarea que preguntó se cancela y sus archivos y peticiones pasan con ella, salvo que tenga
una especificación o una revisión propia: entonces queda pausada como está.

### `atipspec monitor`

```text
atipspec monitor [--root DIR] [--once | --json] [--filter TEXT]
atipspec monitor [--root DIR] --web [--port PORT] [--open]
```

La vista de terminal lista tareas, sesiones, recuentos de atención y consumo. Selecciona con las
flechas o j/k. Filtra con /, abre con Intro, consulta eventos con e, archivos con f y evidencia
con v. Desplázate con [ y ] y sal con q. El modo web sirve solo en 127.0.0.1 y es de solo lectura.
Se abre en el tablero (Board), en inglés: primero lo que espera a una persona (aprobaciones,
acuerdos, rechazos, presupuesto agotado, tareas detenidas, conflictos de conocimiento que bloquean
`finish` y decisiones propuestas), con la orden que responde o, en una decisión, el archivo y el valor
que hay que poner; la que afecta al contrato se acepta con él (`atipspec proposal contract`) si el proyecto usa la entrega guiada. Los demás problemas del índice que bloquean `finish` (un archivo que no se puede
analizar, una referencia sin resolver) van aparte, fuera de ese recuento. Después una columna por etapa
(Specification, Implementation, Review, Validation, Done) con su recuento, y en cuántas tareas
trabaja ahora una sesión: activa dentro de `idle_seconds`, con el turno abierto o cambiando algo
después de cerrarlo, y sin esperarte. Una tarea en pausa dice que pidas a tu asistente que la
continúe; la orden exacta la da `atipspec task show`. La página solo enseña lo que ya está
registrado: no actualiza el índice ni comprueba si los archivos cambiaron después (lo hace
`atipspec index`). Una tarea o una especificación que no se puede leer lo dice en su sitio y el resto
se sigue viendo. Una evidencia anterior a un cambio del workspace se enseña con un aviso, y un criterio cuya
especificación cambió después de la comprobación no lleva resultado. Sin índice, como en un clon nuevo, la página dice que
ejecutes `atipspec index` y nada del proyecto. Cada tarjeta da la petición, el
cliente, la carpeta del repositorio si el workspace tiene varios, el riesgo si es alto, una marca si
falló, está bloqueada o en pausa, y una frase corta de lo que sigue; solo enseña una orden cuando
eres tú quien la ejecuta. Al abrirla se ven los criterios de cada especificación con sus pruebas, las
revisiones, las comprobaciones y lo que no se verificó. Done muestra las cinco más recientes y cuenta
el resto. Las tareas sin terminar se sirven siempre; las terminadas, solo entre las 250 actualizadas
en último lugar, y las canceladas
no aparecen. Bajo Advanced están Overview, Live activity, Execution flow, Workspace, Knowledge
explorer, Context inspector, Reviews, Quality, Usage y Settings & diagnostics. Se actualiza por
SSE, avisa cuando el servidor deja de responder y sigue el tema claro u oscuro del sistema mientras
no elijas uno. Abre un navegador explícitamente o usa la
URL impresa: lleva un token de acceso generado en cada arranque y sin él el dashboard no responde,
así que otros usuarios y procesos de esta máquina no pueden leerlo conociendo el puerto. La cookie que lo
guarda lleva el nombre del puerto, y así puede haber dos tableros abiertos en un navegador. Las bases
de datos y registros locales de `.atipspec/` solo los puede leer su propietario. El uso cuenta
también los posibles bucles (la misma petición tres veces sin cambios), las consultas
redundantes, las recuperaciones que no entregaron nada nuevo y los archivos releídos sin cambios.

### `atipspec init`

```text
atipspec init
atipspec init --workspace
```

`atipspec init` a secas prepara el trabajo diario y no pregunta nada: el
workspace y, para Claude Code y Codex presentes en el `PATH`, los hooks
(comprobando la versión del cliente), el bloque corto en `CLAUDE.md` /
`AGENTS.md` y la skill `atipspec-work`, sin servidor MCP. Revisa todos los
archivos antes de escribir ninguno, amplía los existentes, repetirlo no cambia
nada y `disconnect` lo deshace por cliente. Un cliente que no puede tener hooks
no recibe bloque ni skill, y la salida dice por qué (consulta [trabajo
diario](../clients.md#trabajo-diario)). En un proyecto que ya tiene
`.atipspec/config.yaml` gestiona la instalación guiada, como abajo.
`--workspace` inicializa solo el workspace.

```text
atipspec init --guided
atipspec init [--name NAME] [--language LANG] [--client ID]...
```

Entrega guiada, que se pide con `--guided` o con cualquiera de estas opciones. Crea `.atipspec/` con `config.yaml`, `contract.md`, `overview.md`,
`glossary.md`, las carpetas `specs/`, `deliveries/`, `archive/`,
`decisions/`, `initiatives/`, la copia del framework y los skills de los
clientes seleccionados. Para Claude Code, además, fusiona las reglas de
permisos de AtipSpec en `.claude/settings.json` (consulta [reglas de permisos
de aprobación](../clients.md#reglas-de-permisos-de-aprobacion)). Cuando se
ejecuta en una terminal, pregunta lo que no proporcionan los flags; si no,
usa el nombre de la carpeta, `en` y ningún cliente. `--client` acepta
`claude`, `codex`, `cursor`, `github-copilot`, `antigravity` o `gemini`, y se
puede repetir. `config.yaml` recibe todas las policies escritas
explícitamente. Fuera de un repositorio git avisa:
la puerta necesita git y sin él se queda en rojo. También avisa cuando el
repositorio no tiene `.gitignore`.

En un proyecto ya inicializado: muestra el estado y, en una terminal, un menú
para añadir o quitar clientes, actualizar el framework o cambiar el nombre y
el idioma. Con flags, los aplica directamente. Se ejecuta una vez por
proyecto.

### `atipspec install`

```text
atipspec install [--client ID]... [--update]
```

Instala el framework y los skills de los clientes indicados sin sobrescribir
nada que difiera, y fusiona las reglas de permisos de Claude Code.
`--update` reemplaza los archivos del framework y de los skills que difieren
de la versión instalada del CLI, quita los archivos de `.atipspec/framework/`
que esa versión no instala (salvo los que git ignora) y repara las reglas de
permisos que falten.
También lista las policies de `config.yaml` que difieren de los valores por
defecto de esta versión o que no están definidas, y nunca las edita. Sin
`--client` pregunta en una terminal, o se dirige a los clientes ya instalados
con `--update`. Ejecútalo después de actualizar AtipSpec.

### `atipspec status`

```text
atipspec status --workspace
```

Elige la salida JSON del workspace cuando existe entrega guiada.

```text
atipspec status [SLUG] [--format text|json|markdown]
```

Sin slug: el nombre del proyecto, la rama, la aceptación del contrato
(quién, cuándo, canal, código y decisiones, o qué cambió desde entonces), una
línea `approvals:` con el estado de las reglas de permisos del cliente, las
specs vivas, cada entrega abierta con su status derivado, owner, ticket (con
su enlace, consulta [tickets](../teams.md#tickets)), lead time (`open 5h`, o
`accepted after 5h` cuando su resultado ya está aceptado), las aprobaciones
registradas con su canal y la siguiente acción, un warning por encima de
`max_age_hours`, los warnings de solape, las iniciativas con su progreso, los
slugs entregados con su lead time y un aviso cuando `origin/HEAD` nombra una
rama de integración que no es main ni master y `teams.json` no declara
ninguna, porque un checkout de CI no la encontraría: el aviso pide declararla
en `teams.json` (consulta [cuando main avanza](../teams.md#cuando-main-avanza)). Con un slug: el mismo informe que `check` y, a
continuación, el ticket, las aprobaciones registradas con su canal, como las
muestra el status del proyecto, `review N of M` una vez que `atipspec review`
ha escrito un paquete, y la siguiente acción.

`--format json` imprime el mismo estado como datos (`schema: 1`): cada
entrega abierta con su slug, título, tipo, estado, el código de salida que
daría `check`, owner, ticket y `ticket_url`, tareas, lead time, aprobaciones
registradas y siguiente acción, las iniciativas, cada entrega archivada con
su owner, su ticket y si su recibo registra un resultado aceptado, e
`integration_warning` (ese aviso, o `null`); con un slug, la entrada de esa entrega y sus comprobaciones. `--format markdown`
imprime las entregas como tablas (Delivery, Ticket, Owner, State, Next), para
un pull request o un resumen de job. `status` siempre sale con 0; `check` y
`merge-check` son las puertas.

### `atipspec audit`

```text
atipspec audit
```

Comprueba todo el repositorio contra las reglas del contrato (dependencies
siempre), la validez de cada spec viva y de cada decisión, el tamaño de los
documentos contra sus topes, los solapes entre entregas abiertas y los
roadmaps de las iniciativas. Falla mientras `.atipspec/framework/` no sea lo
que instala la versión instalada (un archivo cambiado, que falta, o añadido y
no ignorado por git): cada fase imprime al agente esas reglas y esos
workflows, y ninguna aprobación de una entrega los cubre, así que
`atipspec install --update` los restaura. Avisa cuando la aceptación del contrato no está
registrada o está desactualizada, cuando faltan las reglas de permisos de
Claude Code o están incompletas, nombrando las que faltan, y, como `status`,
cuando `origin/HEAD` nombra
una rama de integración que no es main ni master y `teams.json` no declara
ninguna, y señala un `strict_scope: false` o un
`strict_criteria: false` heredado de un proyecto anterior. Sale con 1 si hay
errores.

### `atipspec curate`

```text
atipspec curate
```

Regenera el bloque de índice de `overview.md`, informa de los tamaños de los
documentos contra sus topes e imprime el workflow de curate, que reescribe la
prosa (consulta [curate](../flow/curate.md)).

## Entrega guiada

Las órdenes de una entrega en el orden en que las usa el [flujo
guiado](../flow/guided.md). Las órdenes de fase (`spec`, `plan`, `build`, y
`explore` y `fix` más abajo) comprueban lo que exige la fase y salen con 1
con una línea que nombra el paso que falta; si no, imprimen `Phase <name>:
<title> (<slug>)`, el status derivado, el workflow de la fase desde
`.atipspec/framework/workflows/`, las reglas compartidas y la salida de
`atipspec context`. `--no-context` deja fuera el contexto, para volver a
entrar en una fase dentro de la misma sesión. Consulta [qué requiere cada
fase](../flow/index.md#que-requiere-cada-fase).

### `atipspec new`

```text
atipspec new SLUG --title TITLE [--capability NAME] [--impact NAME]...
                  [--owner WHO] [--ticket TICKET] [--initiative SLUG]
                  [--depends-on SLUG]... [--kind feature|fix]
                  [--branch | --worktree] [--branch-name NAME] [--reuse-branch]
```

Crea una entrega guiada en `deliveries/SLUG/`: `spec.md` (`schema: 2`,
`status: draft`, `base` con el id completo del commit actual, `created`,
`change_id`, `requirements: []`, `risk: normal`), `plan.md`, `deferred.md` y
`baseline.json`, que registra ese commit. `check` y la propuesta comparan la
spec viva de la capacidad con la que tiene ese commit, así que
`new` se niega mientras `specs/<capability>.md` tenga cambios sin commitear:
descártalos o, para hacerlos en la entrega, apártalos y vuelve a escribirlos
cuando `new` haya terminado; con un commit propio, fuera de una entrega,
`merge-check` los bloquea. El `spec.md` de una funcionalidad tiene `## Intent`, `## Out of scope` y
`## Quality attributes`, las dos últimas con `- None`; sus requisitos van a
`specs/<capability>.md` (consulta [artefactos](artifacts.md#specmd)).
`--capability` nombra esa spec viva y por defecto es el slug; `--impact`
lista otras specs vivas o secciones del contrato que toca. `--kind fix` crea
un fix guiado, la reparación de un defecto: un `spec.md` con un `## Defect`
que rellenar y un `requirements` que debe apuntar al requisito aceptado que
corrige en la spec viva de `--capability`, un plan de una tarea cuyo
`## Final verification` lista las órdenes obligatorias del contrato y un
marcador de posición para la del test de regresión, y `atipspec fix` como su
fase (consulta [fix](../flow/fix.md)).

`--owner` nombra a quién pertenece (obligatorio cuando `teams.json` lista
owners para la capacidad). `--ticket` acepta una clave como `PROJ-123`, un
número de issue como `#42` o una URL https, y rechaza cualquier otra cosa
(consulta [tickets](../teams.md#tickets)). `--initiative` registra la entrega
en ese roadmap. `--depends-on` nombra una entrega cuyo recibo aceptado debe
estar en el archivo antes de que la comprobación de esta se ponga en verde.
`--branch` crea `delivery/SLUG` y cambia a ella; `--worktree` crea esa rama
en `../<repo>-SLUG` y escribe la entrega ahí. `--branch-name` usa otro nombre
de rama con cualquiera de los dos, y `--reuse-branch` cambia a esa rama
local existente en vez de crearla; ambos necesitan `--branch` o
`--worktree`, y `--reuse-branch` necesita `--branch-name`.

Con `system` en `config.yaml`, `new` fija el `contract.md` del repositorio
system, y su `glossary.md` cuando lo tiene, en el `contracts.json` de la
entrega, e imprime cada fijación; cuando ese checkout no está disponible,
avisa y nombra la orden `contract-pin` que la propuesta necesitará
entonces. Rechaza un slug existente y el slug `contract`, reservado para
`proposal contract` y `accept contract`.

### `atipspec spec`

```text
atipspec spec SLUG [--no-context]
```

Abre la fase spec: la entrevista, los requisitos y escenarios en la spec viva
y la intención de la entrega. Se niega en un fix (usa `atipspec fix`), y en
una entrega antigua mientras la aceptación del contrato
no esté registrada para su contenido actual. Una entrega guiada no necesita
nada más; `check` avisa mientras el contrato no esté aceptado. Consulta
[spec](../flow/spec.md).

### `atipspec ids`

```text
atipspec ids CAPABILITY [--legacy]
```

Imprime un prefijo de IDs de requisito y de criterio para una entrega, como
`REQ-PRICING-7KQ2M-001` y `AC-PRICING-7KQ2M-001`: un token aleatorio de cinco
caracteres que no usa ningún ID que este checkout pueda ver (la spec viva,
todas las entregas y el archivo, y la spec viva en cada ref que lista
`teams.json`), y pide numerar con él los demás requisitos y criterios de la
entrega, `-002`, `-003`. El asistente lo ejecuta una vez por entrega. Dos
ramas que sacaron el mismo token antes de que ninguna se publicara
obtienen IDs duplicados, de los que informa `check`. Los IDs más largos de
versiones anteriores siguen siendo válidos. `--legacy` imprime los siguientes
IDs numéricos a partir del historial local, lo que no es seguro para trabajo
concurrente (consulta [entregas antiguas](legacy.md#ids)).

### `atipspec spec-bind`

```text
atipspec spec-bind SLUG --file PATH
```

Instala requisitos en la spec viva de la entrega guiada,
`specs/<capability>.md`, conservando los demás que haya ahí, lista sus IDs
bajo `requirements` en `spec.md` y lo devuelve a borrador; no aprueba nada.
Un documento con IDs de requisito se vincula tal cual. Uno sin ellos se
importa cuando tiene una sección `Acceptance Criteria`: su título se
convierte en un requisito y cada elemento numerado o con viñeta en uno de sus
criterios, un escenario cuando el elemento tiene pasos `**When**` y
`**Then**`. Los IDs importados son cortos y se derivan de la capacidad y del
título, así que importar de nuevo el mismo documento da los mismos IDs; se
rechaza uno que ya nombra un requisito con otro título en la spec viva. El
original se guarda en `sources/<sha256>.md` de la entrega, listado bajo
`sources` en `spec.md`, y `## Import review notes` en `spec.md` lista lo que
la persona comprueba antes de aprobar. Un documento con cualquier otra forma
se rechaza, sin escribir nada. Una importación nunca deduce una eliminación.
Rechaza las entregas antiguas.

### `atipspec plan`

```text
atipspec plan SLUG [--no-context]
```

Abre la fase plan: enfoque, scope, tareas y verificación final. Una entrega
guiada puede planificar antes de su aprobación, una vez que sus escenarios
están completos sin ningún hallazgo bloqueante de la especificación, su
intención está enunciada, sus secciones de fuera de alcance y de calidad
están decididas (en un fix, su defecto enunciado y los requisitos que
corrige listados) y no hay ninguna pregunta abierta. Una entrega antigua
necesita su spec aceptada para su contenido actual. Consulta
[plan](../flow/plan.md).

### `atipspec proposal`

```text
atipspec proposal SLUG
atipspec proposal contract
```

Presenta lo que aprueba la persona, con su código de aprobación.
`proposal SLUG` muestra el scope, los escenarios, el enfoque, los tests y el
diff de la especificación de una entrega, con su ticket y su enlace; una línea
`Kind: ... · Risk: ...` que dice lo que el nivel de riesgo pide a la puerta;
en un fix, una línea `Corrects:` que dice si cada requisito que lista
es uno aceptado; una línea `Pinned contracts:` con cada contrato fijado desde
otro repositorio (nombre, repositorio, commit y ruta); una línea
`Capability decisions` con las decisiones aceptadas sobre una capacidad que
cargan `context` y el paquete de revisión (se marcan aceptadas en la
conversación, sin código ni registro); el diff de la especificación deja
fuera los requisitos que trajo la rama de integración (consulta [cuando
main avanza](../teams.md#cuando-main-avanza)). En
una entrega antigua, incluido un fix creado antes de 0.3.0, muestra la
aprobación que sigue pendiente (la spec; la spec y el plan juntos como una
sola propuesta cuando una funcionalidad tiene ambos listos; o el plan), o que
no hay ninguna (el plan de un fix antiguo, un plan con
`approve_plan: false` o uno ya aceptado). `proposal contract` muestra el
contrato, sus reglas, los hallazgos de la auditoría y las decisiones cuyo
`affects` nombra `contract`, `contract:<section>` o `*`, o está vacío (una
cuyo Context o Decision sigue como en la plantilla no está lista para
aprobarse), y nombra las aprobaciones de entrega vigentes que registrarlo dejaría
desactualizadas, porque las líneas de status que escribe forman parte de lo
que ellas hashean. El código y la orden `accept` exacta aparecen solo
cuando `accept` registraría ese contenido; si no, la vista lista lo que falta
bajo «Not ready for approval». Debajo, la vista de una entrega dice con qué
rigor se comprueban los criterios (`Criteria check: strict` o
`warnings only`, señalando cuándo `criteria_syntax: free` desactiva la
comprobación de forma), qué necesitan la evidencia y la revisión
(`Evidence check:` con `require_proof` o `risk: high`, y si la revisión debe
venir de una sesión aislada), una línea `Policy changes since the base
commit` con cada policy que `config.yaml` cambia desde la base de la entrega,
y lista los warnings de la spec, del plan (como su tamaño frente a
`max_tasks`) y del contrato (como una aceptación que no está vigente) que el
modelo resuelve o nombra al presentar. Presentar no concede nada.

### `atipspec accept`

```text
atipspec accept SLUG proposal [--code CODE] [--by WHO]
atipspec accept SLUG result [--code CODE] [--by WHO]
atipspec accept SLUG spec [--code CODE] [--by WHO]     legacy deliveries
atipspec accept SLUG plan [--code CODE] [--by WHO]     legacy deliveries
atipspec accept contract [--code CODE] [--by WHO]
```

La persona aprueba en la conversación; después, el asistente ejecuta esta
orden con el código del contenido que presentó. El código es `XXXX-XXXX`:
los primeros 40 bits del sha256 del contenido en base32 de Crockford (dígitos
y letras sin I, L, O ni U). Al teclearlo se ignoran las mayúsculas, los
espacios y el guion, y O, I y L se leen como 0, 1 y 1. Cuando el código no
nombra el contenido actual, la orden no registra nada y dice que el
contenido cambió, sin revelar el código actual. Sin una fase para una entrega,
se niega y nombra las formas.

En una terminal interactiva sin marcador de agente en el entorno, el CLI
siempre pide teclear el código en su prompt; cuando además se da `--code`,
ambos deben coincidir. En cualquier otro caso, `--code` es obligatorio. El
registro indica el canal:

| Canal | Cuándo |
| --- | --- |
| `terminal` | el código se tecleó en el prompt del CLI en una terminal interactiva, sin marcador de agente |
| `client-permission` | Claude Code es el único marcador de agente (`CLAUDECODE`, o `AI_AGENT` nombrando a Claude Code), fuera del Agent SDK y de `claude -p` (`CLAUDE_CODE_ENTRYPOINT` no es `sdk-*`), el intérprete recibió la línea de órdenes con la que coincide su regla ask (el `atipspec accept` instalado o `python -m atipspec accept`), `.claude/settings.json` contiene intactas las reglas de AtipSpec, y ningún hook de `.claude/settings.json` ni de `.claude/settings.local.json` puede contestar la pregunta para Bash, así que Claude Code, en una sesión abierta en la raíz del proyecto, pregunta primero a la persona |
| `assistant` | cualquier otra cosa: un agente sin esas reglas, reglas alteradas, un cliente sin mecanismo de permisos, el marcador de otro agente junto al de Claude Code (Claude Code pasa su marcador a los agentes que inicia), Claude Code ejecutado a través del Agent SDK o de `claude -p`, `python -m atipspec.cli`, `python -m atipspec.__main__` o `python -c`, la CI. Se registra, con un warning |

El canal es lo que declara el propio proceso de la orden, no una prueba de
quién aprobó; el CLI solo ve ese proceso:

- `client-permission` dice que las reglas están en este proyecto, no que la
  sesión las cargara ni que el CLI viera a la persona confirmar. Claude Code
  solo las lee en una sesión abierta en la raíz del proyecto, la carpeta que
  contiene `.claude/settings.json`: una sesión abierta en una carpeta padre o
  en otro repositorio que entra en el proyecto con `cd`, como hacen algunas
  sesiones de workflows y de subagentes, no pregunta y aun así registra
  `client-permission`. Lo mismo ocurre con un script o programa que inicia
  Claude Code y que ejecuta él mismo `atipspec accept`, incluido un agente
  que no define ninguno de los marcadores, aunque la regla de Claude Code
  solo preguntó por el script. Tras registrarlo, `accept` imprime una nota
  con la raíz.
- `terminal` dice que el código se tecleó en un terminal sin marcadores de
  agente. Un agente puede quitar sus marcadores y contestar al prompt desde
  un pseudo-terminal que él crea, así que este canal no es más fuerte que los
  otros.
- Un registro escrito a mano en `approvals/` se lee igual que uno que
  escribió el CLI.

Los marcadores de agente (`CLAUDECODE`, `CODEX_SANDBOX`, `CODEX_THREAD_ID`,
`COPILOT_CLI`, `CURSOR_AGENT`, `GEMINI_CLI`, `AI_AGENT`) solo bajan el canal.
Ningún canal autentica quién aprobó: una aprobación es la decisión de la
persona, registrada con el camino que siguió la orden, no una garantía
criptográfica.

Qué hace cada forma:

- `proposal` valida escenarios, plan, contrato, base y coordinación, y
  rechaza las preguntas abiertas; pone `status: ready` y escribe
  `approvals/local-proposal.json` (en las entregas antiguas, también
  `local-spec.json` y `local-plan.json`, con el código de una vista que
  presentó la propuesta, no solo la spec o solo el plan).
- `result` exige una comprobación local en verde y escribe
  `approvals/local-result.json`; `deliver` lo exige.
- `spec` se niega en las entregas guiadas, y mientras un requisito no tenga
  criterio o haya una pregunta abierta; si no, pone `status: ready` y
  registra el hash de `spec.md` y del contrato.
- `plan` se niega en las entregas guiadas; exige una spec aceptada y un plan
  sin errores, y registra el hash de la spec, el plan y el contrato.
- `contract` valida las reglas, pone `status: accepted` en `contract.md` y en
  cada decisión que listó `proposal contract`, y escribe
  `.atipspec/approvals/contract.json` con sus hashes. Las aprobaciones de
  entrega que hashearon las líneas de status anteriores quedan
  desactualizadas; las nombra.

`--by` es una etiqueta declarada que por defecto es el `user.email` de git;
el asistente solo la pasa con el nombre que dio el usuario. Los registros
guardan el hash y su `subject_version`, el digest de cada parte, el código,
quién, cuándo, el commit y el canal.

`check` compara el hash registrado con los archivos: después de cualquier
edición, la entrega vuelve a ser un borrador (o el plan queda sin aceptar),
con un todo que nombra los archivos, o los requisitos de la spec viva, que
cambiaron, hasta que la persona aprueba el contenido cambiado y se registra
de nuevo. Traer la rama de integración no es una edición de ese tipo
(consulta [cuando main avanza](../teams.md#cuando-main-avanza)).

### `atipspec build`

```text
atipspec build SLUG [--no-context]
```

Abre la fase build y nombra la siguiente tarea: la primera que no está
registrada con `task-done` (o, en una entrega antigua, sin marcador de
commit), o indica que todas las tareas están completas. Una entrega guiada
necesita su propuesta aceptada para su contenido actual; una antigua, un plan
con tareas, aceptado cuando `approve_plan` está activado. Se niega mientras
el plan, la spec, la base, la definición del contrato o la coordinación con
otras entregas tengan un error o un paso pendiente; un archivo que incumple
una regla del contrato es lo que arregla el build, así que no se niega por
eso. Consulta [build](../flow/build.md).

### `atipspec task-done`

```text
atipspec task-done SLUG TASK --note TEXT
```

Registra que una tarea del plan está implementada, con la nota: qué cambió.
Escribe `progress.json` en la carpeta de la entrega, con la hora, el hash del
acuerdo aprobado y el de la tarea sin su título, e imprime la siguiente
acción. Se niega antes de la aprobación, o mientras el plan, la spec, la
definición del contrato, la base o la coordinación tengan un error, ante una
tarea desconocida y ante una nota vacía. Un registro es avance, no
verificación: `verify` y la revisión comprueban el trabajo. Sigue siendo
válido mientras el acuerdo aprobado y la tarea, salvo su título, no cambien.
No hace falta ningún commit.

### `atipspec verify`

```text
atipspec verify [--report JUNIT|FOLDER]... [--json]
```

Sin identificador de entrega, mira lo que tiene este checkout: sus registros y contratos y, criterio a criterio, qué demuestran los
informes sobre sus especificaciones. Es para un [pipeline](../company.md#ci): no ejecuta ninguna orden y no necesita ninguna tarea
ni ajustes de AtipSpec, solo el repositorio. Una carpeta son todos los `.xml` que hay directamente en ella.

#### Qué es cada criterio { #criteria }

| Estado | Significado | Código de salida |
|---|---|---|
| `PASSED` | pasaron todas las pruebas que nombra, en todos los resultados | 0 |
| `MANUAL` | lo comprueba una persona: se lista, nunca como superado | 0 |
| `FAILED` | falló una de sus pruebas | 1 |
| `SKIPPED` | una de sus pruebas no se ejecutó aunque el informe la nombra | 2 |
| `NOT_RUN` | ningún informe que cuente tiene su prueba | 2 |
| `AMBIGUOUS` | los resultados podrían ser de pruebas con el mismo nombre en otros archivos, o en otra clase o grupo del mismo, y no dicen de cuáles | 2 |
| `GONE` | la prueba que nombra ya no está en el código | 2 |
| `NO_TEST` | no nombra ninguna prueba y no está marcado `[manual]` | 2 |
| `ABSENT` | su prueba está en un repositorio que no está en este checkout | 2 |

Cualquier otra prueba de los informes que haya fallado también da 1. También dan 2: una especificación que no se puede leer o no
tiene criterios, un repositorio del workspace que no está aquí y un informe con un `problem`: `missing`, `invalid`, `empty`, `stale`
(sus pruebas se ejecutaron antes del último commit o antes de un cambio posterior de los archivos, o Git lo guarda y no tiene fecha) o `incomplete` (dice que tiene
más pruebas de las que tiene). De un informe `incomplete` cuentan las pruebas que tiene; los demás no demuestran nada. Una especificación retirada se cuenta y no se mira.
`lost_code` nombra el código que cita un criterio y que ya no está, y no cambia ningún código de salida. Lo que no se pudo mirar también da 2, como un
documento OpenAPI en YAML donde PyYAML no está instalado: el texto lo lista en `Not checked`, y `--json` en `limits`. Un borrador nunca se juzga: la especificación es lo que se aceptó.

Los nombres de las pruebas se emparejan con su archivo. Cuando un ejecutor de pruebas no lo escribe y dos archivos tienen una prueba
con ese nombre, usa un generador de informes que escriba el archivo, o deja cada informe en la carpeta de su paquete. Con varios
repositorios, un informe demuestra las del repositorio en cuya carpeta está; uno para todos tiene que nombrar la carpeta de cada
prueba. Cuando un archivo tiene dos pruebas con un mismo nombre, escribe su clase o su grupo en la especificación:
`tests/fees.test.js::late fees::adds a day`. Ningún informe dice en qué rama se ejecutó: después de cambiar de rama, ejecuta las pruebas otra vez.

`--json` imprime el registro: `result` (`passed`, `partial` o `failed`), y `criteria` con `summary`, `reports` y `specifications`. La
parte de `criteria` es la misma para los mismos archivos. Si no se pudo mirar nada, por ejemplo una carpeta en la que Git no confía
dentro de un contenedor, `result` es `error`, `error` dice por qué y el código de salida es 2.

```text
atipspec verify SLUG [--task Tn]... [--timeout SECONDS]
```

Ejecuta, desde la raíz del proyecto y a través del shell, las órdenes de
`## Final verification` del plan una vez para el candidato terminado o, en un
plan sin esa sección, las órdenes de Verify de cada tarea; `--task` ejecuta
solo las órdenes propias de las tareas nombradas, una comprobación de
desarrollo. Imprime el final de la salida de cada orden y escribe
`evidence/<task or FINAL>-<time>.json` con las órdenes, los códigos de
salida, los logs de salida completos y la huella del árbol de trabajo.
`--timeout` limita cada orden (por defecto, 1800 segundos). Sale con 1
cuando una orden falla o las órdenes cambiaron el árbol, lo que deja esa
evidencia obsoleta de inmediato. Requiere git. No necesita ninguna
aprobación; ejecútalo sobre el candidato terminado, después de la
aprobación de la propuesta.

Con un `Report:`, la ruta debe ser una que git ignore, como
`.atipspec/tmp/junit.xml`. `verify` borra ese archivo antes de que se
ejecuten las órdenes y lo lee después: un informe ausente
(`test report not found`) o modificado antes del borrado
(`predates this verification`, con dos segundos de tolerancia) hace fallar
la evidencia, igual que un test fallido dentro de él. La evidencia registra
la copia del informe con `fresh: true`.

### `atipspec review`

```text
atipspec review
```

Sin identificador de entrega muestra incidencias y tareas que requieren revisión.

```text
atipspec review --task [ID] [--security] [--passed | --finding TEXT] [--minor TEXT] [--note TEXT]
```

La revisión del cambio de una tarea del workspace, la de esta sesión si no hay ID. Sola, escribe en
`.atipspec/tmp/` lo que lee un agente nuevo: la especificación, o la petición, y el diff. Con un resultado, lo
registra para ese contenido:

- `--passed`: nada que corregir en el cambio tal como lo mostró su paquete: tras otra edición, vuelve a escribirlo. Tras hallazgos sobre el mismo contenido necesita `--note` con el motivo.
- `--finding "FICHERO:LÍNEA qué falla"`, repetible: el trabajo queda abierto otra vez.
- `--minor TEXT`: una nota que no detiene nada.
- `--security`: la revisión de seguridad, obligatoria cuando una especificación cambia junto con accesos, datos,
  entradas externas o secretos. Con especificación se detectan unas pocas señales de entradas externas y de secretos
  escritos en el código; pídela cuando se les escape algo.

Un cambio posterior la deja caducada. Quién revisó es lo que declara el agente: AtipSpec no demuestra que fuera
otro.

```text
atipspec review SLUG [--out FILE]
```

Se niega, sin escribir nada, mientras una tarea no esté completa, la
evidencia falte o esté obsoleta, o el contrato esté violado. Si no, cuenta la
revisión y escribe el paquete del revisor en
`.atipspec/tmp/SLUG-review-packet.md` (o en `--out`): la rúbrica, el
contrato, las specs vivas de la lista de impact, las decisiones aceptadas que
las afectan, la spec, el plan, deferred, el resumen de la evidencia, los
archivos fuera del `scope` del plan, el diff contra la base (limitado a
200 KB, con `--stat` cuando se trunca) y los archivos sin seguimiento; luego
imprime `review N of M` y el workflow de review. Se cuenta una revisión cada
vez que el paquete es para un candidato distinto del del paquete anterior,
contando la primera, diga lo que diga `review.md`: una revisión que pasó
también cuenta, porque el CLI no puede distinguir los veredictos de un revisor
de unos editados después. Cuando se han contado `review_rounds` revisiones para el
acuerdo aprobado actual y el candidato vuelve a cambiar, se niega, sin contar
nada, y pide presentar `atipspec check SLUG` al usuario: cambiar la
propuesta, subir `review_rounds` o parar; hasta entonces, `check` lo informa
como un error. Un paquete que no se puede construir no cuenta nada. `check`
solo toma la revisión del último paquete contado: un `review.md` escrito sin
ejecutar `review` lo espera. La cuenta está en `review-rounds.json`, que
escribe el CLI desde `accept <slug> proposal`; sin él, `review` se niega en
una entrega guiada creada desde 0.3.0, y empieza en el paquete siguiente en
una creada antes de 0.3.0, cuyo `review.md` nombra un árbol de la huella anterior. El diff
muestra el contenido almacenado: sin filtro textconv, y
un archivo de texto que un atributo local marca como binario, o texto UTF-8
con un byte NUL, se muestra como texto, cada NUL como `␀`; un byte que no es
UTF-8 se muestra como `�`. Un revisor en una sesión aislada lee el paquete y
escribe `review.md` (consulta [review](../flow/review.md)).

### `atipspec check`

```text
atipspec check SLUG [--json]
```

La puerta. Sale con 0 en verde, 1 con errores, 2 incompleta. Consulta [cómo
funciona](../getting-started/how-it-works.md#la-puerta) para los niveles.
Imprime el status derivado, cada hallazgo y la siguiente acción; `--json`
imprime el mismo informe como datos. Falla de forma cerrada: sin git es un
error (el commit base, las reglas del contrato y la frescura de la evidencia
vienen de git), igual que un `.atipspec/framework/` que no es lo que instala la versión instalada
(consulta [`audit`](#atipspec-audit)), que bloquea la propuesta, las tareas,
el build y la revisión hasta `atipspec install --update`.
Nunca ejecuta los tests: juzga la evidencia que escribió `verify` y la
revisión que escribió el revisor. Un veredicto PASS necesita un puntero que
pueda resolver, y `review.md` necesita `reviewer:` y declara su `session:`
(consulta [review](../flow/review.md#que-comprueba-la-puerta-en-reviewmd)). El
nivel de `risk` en el `spec.md` de una entrega cambia lo que pide (consulta
[riesgo](../flow/spec.md#riesgo)). Muestra el lead time de la entrega, desde
su creación hasta la aceptación de su resultado, y avisa, sin bloquear,
cuando supera `max_age_hours`. En una entrega guiada en draft lista además
lo que aún le falta a la propuesta en el plan y en el contrato, y sus
warnings; cuando no falta nada, su único todo es presentar la propuesta para
su aprobación. El verde es `checked`, y `accepted` una vez registrada la
aceptación del resultado actual.

### `atipspec report`

```text
atipspec report SLUG [--format json|markdown|html] [--out FILE]
```

El dosier de aceptación que presenta el asistente para la aceptación del
resultado: el status, el código de aprobación del resultado mientras la
entrega está `checked`, el tipo, el riesgo y el lead time, la matriz de trazabilidad con cada veredicto y aquello a lo que
se resolvió su puntero, el revisor y la sesión de la revisión (con un warning
cuando es compartida), `Revisión N de M` una vez que `atipspec review` ha
contado una revisión, las aprobaciones, las comprobaciones, la evidencia y
los cambios desde el commit base: cada archivo cambiado salvo la carpeta de
la propia entrega, con su status, las líneas añadidas y eliminadas y si queda
fuera del `scope` del plan, y el diff de esos archivos, `config.yaml`, el
contrato y las decisiones incluidos, tal como están almacenados, igual que el
del paquete. Compara la base con el árbol candidato al que están atadas la
evidencia, la revisión y la aceptación del resultado, archivos sin
seguimiento incluidos. Un archivo listado como `binary` no tiene texto en el
diff, y el dosier nombra los archivos binarios que el candidato añade o
cambia: inspecciónalos en el repositorio antes de aceptar. También nombra,
como el paquete de revisión, los archivos cambiados que configuran cómo se
ejecutan los tests y cómo informan (`conftest.py`, `pytest.ini`,
`pyproject.toml`, `package.json`, `jest.config.*` y similares), cuyo cambio
puede alterar lo que dice la evidencia. Los formatos JSON
y HTML conservan hasta 200 KB de diff, y markdown (el valor por defecto),
hasta 50 KB; un diff más largo se corta, con su tamaño completo, su sha256 y
la base desde la que inspeccionar el resto. El recibo archivado conserva los
archivos y el tamaño y el sha256 del diff, no su texto. `--out` escribe fuera
del repositorio, bajo `.atipspec/tmp/` o en `reports/` de la entrega, así que
una exportación no cambia nada de lo que ata la aceptación. El informe de una
entrega archivada lee su recibo.

### `atipspec deliver`

```text
atipspec deliver SLUG
```

Exige una comprobación en verde y la aceptación por la persona del resultado
actual, el registro que escribe `accept SLUG result`. Fusiona los requisitos en la spec viva de la capacidad por ID,
escribe el recibo `reports/acceptance.json` con `code_tree`, el hash de todo
lo que hay fuera de `.atipspec/`, `living_spec`, el digest de la spec viva
que escribió, y `living_requirements`, el texto de cada requisito que lista
tal como lo escribió ahí, pone `status: delivered`, mueve la carpeta a
`archive/` y nombra `merge-check` como el paso previo al merge. No hace
commit, push ni merge.

### `atipspec merge-check`

```text
atipspec merge-check --base REF [--format text|markdown]
```

La puerta de una rama antes de su merge en `REF` (una rama o un commit,
como `origin/main`), que ejecutan el asistente antes de pedir el merge y el
job de CI del pull request. Encuentra las entregas que cambia la rama desde
su base de merge con `REF`, en las carpetas de `deliveries/` y `archive/`
cuyo nombre es un slug, lista cada una con su estado y su ticket (una tabla
en Markdown, con el enlace del ticket) y bloquea cuando:

- una entrega abierta no está `accepted`;
- una entrega archivada en la rama tiene un recibo sin un resultado
  aceptado o sin `code_tree` (entregada antes de 0.3.0), o su `code_tree`
  difiere del código del head: cualquier cambio fuera de `.atipspec/` después
  de `deliver`, incluido tomar la rama de destino (merge o rebase). Nombra
  los archivos cambiados cuando el árbol aceptado o el commit de archivo están
  disponibles, y dice cómo seguir: reabrir la entrega revirtiendo el commit que
  la archivó, y volver a verificarla, revisarla, aceptarla y entregarla
  (revertir los archivos solo sirve para un cambio de la propia rama), y
  tomar la rama de destino antes de `deliver` la próxima vez. También bloquea un recibo que
  cambió después del commit que lo archivó; uno eliminado y añadido de nuevo,
  salvo que el commit anterior tenga la entrega abierta, como tras revertir
  el commit de archivo para reabrirla, o que un archivo anterior añadiera ese
  mismo recibo; y uno cuyo `code_tree` no tiene ni el commit de archivo ni el
  anterior. Así, reescribir `code_tree` tras un cambio del código se ve, pero
  un recibo no está autenticado: una historia reescrita de forma coherente, o
  una reapertura hecha a mano (su carpeta de `archive/` eliminada y la entrega
  restaurada en un commit, y luego archivada de nuevo con un recibo escrito a
  mano), sigue pasando: `merge-check` detecta la deriva, no autentica quién
  aceptó;
- la rama cambia o elimina una entrega archivada antes que ella;
- la rama cambia una spec viva de `specs/` de otra forma que no sea a
  través de `deliver` (el `living_spec` del recibo) o la
  propuesta aprobada de una entrega guiada abierta. También compara cada
  requisito: el head lo contiene tal como lo tenía la base del merge, tal
  como lo escribió la última entrega archivada en la rama que lo lista (el
  texto que registra el `living_requirements` de su recibo, tal como lo
  añadió el commit que la archivó), o tal como lo lista una entrega
  guiada abierta, así que un recibo no respalda un requisito que su entrega
  no listó, ni una edición posterior de uno que sí listó, ni una edición
  posterior del recibo;
- un fix guiado archivado en la rama, o abierto en ella, lista un
  requisito que la spec viva no contenía en la base del merge y que ninguna
  entrega anterior de la rama escribió: un fix corrige un requisito
  aceptado;
- la rama cambia el contrato, o una decisión que lo afecta, y la
  aceptación del contrato no está vigente;
- la rama cambia un archivo fuera de `.atipspec/` que no cubre ninguna
  entrega que archiva o deja abierta y que `exempt_paths` no cubre. Una
  entrega cubre los archivos que muestra su dosier: los que cambiaron entre su
  commit base y el head, y los que cambió la rama de integración y la rama
  tiene de otra forma, también devueltos a como los tenía la base (consulta
  [cuando main avanza](../teams.md#cuando-main-avanza)), salvo los que la
  rama ya había cambiado antes de esa base. El dosier de una entrega
  abierta es el del head, que liga la aceptación de su resultado: cuando la
  entrega devuelve lo que cambió la rama de integración, esa aceptación
  nombra la base del merge, así que volver a integrar la rama la anula. El
  de una entrega archivada es el que tenía al entregarse, tal como lo lista su
  recibo, menos los archivos que la rama de destino cambió después del
  commit que la archivó, cuyo cambio la rama deshace. El código commiteado
  antes de `atipspec new`, o cambiado en un archivo que la entrega vuelve a
  cambiar,
  queda fuera, igual que un cambio de una rama de destino que no es la de
  integración, o de cualquier rama sin ref de integración, que la rama
  devuelve a como lo tenía la base, y todo código de una rama que no toca
  ninguna entrega o solo elimina alguna. Una entrega archivada en la rama
  cuyo commit base no está en la historia de `HEAD`, como en un clon
  superficial o tras un squash o un rebase de la rama, también bloquea: sin
  él, `merge-check` no puede saber qué archivos cubre la entrega, y dice que
  no buscó código fuera de las entregas.
  `exempt_paths`, una lista de globs, se lee del `config.yaml` de `REF`,
  nunca de la rama, así que una rama no puede eximir sus propios cambios:
  la persona decide qué archivos no necesitan entrega y añade los globs antes
  en la rama de destino. No cuentan los archivos del cliente que solo
  contienen lo que instala AtipSpec, como una skill de esta versión o un
  `.claude/settings.json` al que solo se le añadieron sus reglas;
- el árbol de trabajo difiere de `HEAD`: juzga el head con commit;
- `.atipspec/framework/` no es lo que instala la versión de AtipSpec que
  ejecuta `merge-check` (consulta [`audit`](#atipspec-audit));
- `.atipspec/` no está en la raíz del repositorio git.

La línea de cada entrega entregada o aceptada nombra el canal que declaró
`accept` para cada aprobación local: cómo se ejecutó la orden, no quién
aprobó. Una rama que no toca ninguna entrega está lista salvo que cambie una
spec viva, el contrato o un archivo fuera de `.atipspec/` que `exempt_paths`
no cubre; el resultado lista los archivos que dejó pasar `exempt_paths`, y
avisa cuando la rama cambia `exempt_paths`, que ninguna aprobación hashea.
También avisa, sin bloquear, cuando la rama relaja respecto a `REF` una
política de `config.yaml` entre `strict_scope`, `strict_criteria`,
`criteria_syntax`, `review_rounds`, `max_tasks`, `max_requirements`,
`max_age_hours`, `require_proof` y `require_isolated_review`, listada como la propuesta lista sus
cambios de políticas, por ejemplo `review_rounds 3 → 99`, porque toda entrega
que empiece tras el merge las toma y ninguna propuesta las lista; y cuando
añade, cambia o quita `overview.md`, `glossary.md` o una decisión, nombrada
con el estado de cada decisión, porque el agente las lee como contexto en
cada fase y ninguna aprobación de una entrega las cubre; y cuando cambia
`adapter.json`, que nombra el programa que ejecuta `atipspec run` y si sus
revisiones cuentan como aisladas, o `teams.json`. Cuando la rama
cambia el contrato o una decisión que lo afecta, el resultado muestra la
aceptación del contrato con el canal que declaró `accept contract`.
No ejecuta ninguna orden del candidato, solo git y
lecturas de archivos, así que un job de pull request lo ejecuta sin
credenciales. `--format markdown` imprime el resultado para un resumen de job
de CI. Sale con 0 si está lista y con 1 si está bloqueada. El job de CI del
pull request lo ejecuta (consulta [pull requests](../teams.md#pull-requests)).

### `atipspec ship`

```text
atipspec ship SLUG
```

La guía del modo ship: nombra la siguiente fase en la que puede entrar la
entrega, por qué, el punto de parada que sigue (la aprobación de la
propuesta, o la de la spec en una entrega antigua, antes de construir; la
aceptación del resultado antes de `deliver`) y la orden que hay que
ejecutar. La fase que nombra siempre cumple sus propios prerrequisitos.
Consulta [modo ship](../flow/index.md#modo-ship).

### `atipspec context`

```text
atipspec context GOAL --workspace [--ref ID] [--depth D] [--budget N] [--history]
```

Recupera contexto acotado incluso en un proyecto guiado.

```text
atipspec context SLUG [--out FILE] [--summary]
                 [--role guide|analyst|designer|tester|implementer|reviewer] [--task Tn]
```

Imprime el material de la entrega con un resumen de tamaño contra
`context_budget`: el contrato, el overview, el glosario, las specs vivas de
la lista de impact, las decisiones aceptadas que las afectan y los propios
archivos de la entrega, nunca el archivo. `--out` lo escribe en un archivo;
`--summary` imprime solo los tamaños. `--role` añade la instrucción de ese
rol, ajustada al `risk` de la entrega, tal como la envía el runner; `--task`
limita el material a esa tarea y a los requisitos que cubre. Las órdenes de
fase imprimen su salida.

## Otras entregas

### `atipspec explore`

```text
atipspec explore SLUG [--no-context]
```

Abre la fase explore para una entrega que existe: el modelo escribe un
`brief.md` de una página con el problema, lo que existe, las opciones y una
recomendación, y se detiene. Consulta [explore](../flow/explore.md).

### `atipspec fix`

```text
atipspec fix SLUG [--no-context]
```

Abre la fase fix de una entrega creada con `--kind fix`: reproducir el
defecto, corregir el requisito aceptado que rompe con un criterio de
regresión, planificar una tarea y presentar la propuesta. Se niega en una
entrega que no es un fix, y en un fix creado antes de 0.3.0 mientras la
aceptación del contrato no esté registrada para su contenido actual.
Consulta [fix](../flow/fix.md).

### `atipspec migrate`

```text
atipspec migrate SLUG [--apply]
```

Muestra, como un diff, cómo una entrega antigua se convierte en una guiada, y
no escribe nada: sus requisitos pasan a `specs/<capability>.md`, `spec.md`
los lista bajo `requirements` sin su encabezado vacío `## Requirements`, y
recibe `schema: 2`, `status: draft` y un `baseline.json` nuevo. `--apply` lo
escribe después de hacer una copia de seguridad de los originales y de los
registros de aprobación en `.atipspec/migrations/<digest>/`. No es una
aprobación: la entrega vuelve a borrador y necesita que se apruebe su
propuesta. Un fix antiguo mantiene su flujo hasta que se entrega:
`migrate` lo rechaza. Consulta [entregas antiguas](legacy.md).

## Contrato y decisiones

### `atipspec contract`

```text
atipspec contract
```

Abre la fase contract: imprime el workflow, las reglas y el `contract.md`
actual. Nunca se niega. Después, el asistente presenta `atipspec proposal
contract` y registra tu aprobación con
`atipspec accept contract --code <code>`. Consulta
[contract](../flow/contract.md).

### `atipspec decision`

```text
atipspec decision SLUG --title TITLE [--affects NAME]...
```

Crea `decisions/DEC-nnn-SLUG.md` con status `proposed`. `--affects` acepta
nombres de capacidad, `contract`, `contract:<section>` o `*`; sin él, la
decisión lo afecta todo. Una decisión que afecta al contrato o a todo se
acepta con el contrato: `atipspec accept contract` fija su status; nunca lo
edites a mano.

### `atipspec initiative`

```text
atipspec initiative SLUG --title TITLE
```

Crea `initiatives/SLUG/roadmap.md`; `new --initiative SLUG` lista una entrega
en él.

## Automatización

### `atipspec run`

```text
atipspec run SLUG [--resume] [--retry-interrupted] [--budget SECONDS] [--timeout SECONDS] [--max-rounds N]
```

Ejecuta una entrega guiada aprobada a través del adaptador de proceso
configurado e imprime su estado como JSON; consulta [el adaptador de
ejecución](execution-adapter.md). Necesita la propuesta aceptada para su
contenido actual; si no, registra `awaiting_approval` y se detiene; nunca
acepta nada. `--budget` limita los segundos transcurridos para esta versión
aprobada (por defecto, 900), y `--timeout`, cada llamada al adaptador o cada
orden de verificación (por defecto, 300). `--max-rounds` limita las
correcciones automáticas; por defecto vale `review_rounds` de `config.yaml`
menos uno, porque cada corrección se vuelve a revisar, y no puede superarlo.
Las revisiones que pide el runner cuentan igual que en `atipspec review`, y se detiene en `needs_decision` cuando
se agotan. `--resume` continúa después de que resolvieras una decisión o un
fallo informados; `--retry-interrupted` reintenta después de que
inspeccionaras una mutación interrumpida de un agente. Sale con 0 cuando el
estado es `ready_for_acceptance` o `accepted`, y con 2 en cualquier otro
estado. Rechaza las entregas antiguas. El runner necesita un
sistema POSIX (Linux, macOS o WSL) para detener los procesos de un adaptador; en otros
sistemas se niega antes de leer la entrega o de escribir nada, y la entrega
continúa en la conversación guiada, que tiene las mismas fases y la misma
puerta.

### `atipspec adapter`

```text
atipspec adapter
```

Imprime, como JSON, lo que declara el adaptador de `.atipspec/adapter.json` y
lo que proporciona el runner: si la revisión se ejecuta aislada, los
checkpoints, que no es un servicio en segundo plano y que las métricas de
tokens y de coste no están disponibles. Se niega cuando no hay ningún
adaptador configurado.

## Equipos

### `atipspec team`

```text
atipspec team [--fetch] [--json]
```

El tablero: todas las entregas abiertas del checkout de trabajo y de cada ref
que lista `teams.json` (un `*` al final toma todas las refs que coinciden),
con su status, owner, ticket, ref, capacidad, requisitos y dependencias. Solo
lee refs locales; su primera línea dice cuándo hizo fetch el repositorio por
última vez. `--fetch` primero hace fetch de cada remoto que nombra una
entrada `refs/remotes/<remote>/...`, sin pedir credenciales (git y ssh se
ejecutan sin terminal ni programa askpass); un remoto que falla recibe un
warning y el tablero muestra lo último que se obtuvo de él. `--json` imprime
el tablero como datos, con el `ticket_url` de cada ticket. Consulta [el
tablero](../teams.md#el-tablero-atipspec-team).

### `atipspec contract-pin`

```text
atipspec contract-pin SLUG NAME --repository NAME --ref REV --path PATH
```

Fija el archivo `PATH` del checkout de otro repositorio, nombrado en
`repositories` de `teams.json` (`system` toma por defecto el `system` de
`config.yaml`), en el commit al que se resuelve `REV`, en el `contracts.json`
de la entrega bajo `NAME` con su digest, e imprime ese commit. El contexto de
la entrega lee el archivo desde ese commit; `check` rechaza una fijación que
nombra una rama o un tag, o cuyo contenido difiere de su digest.
`contracts.json` forma parte de lo que hashea la aprobación de la propuesta,
así que volver a fijar la anula. Consulta [varios
repositorios](../teams.md#varios-repositorios).

## Pilotos

### `atipspec pilot`

```text
atipspec pilot init NAME
atipspec pilot record NAME --delivery SLUG --cohort baseline|atipspec --source SOURCE --collector WHO
                      [--lead-hours H] --human-review-minutes M --rework-minutes M
                      --escaped-defects N --criteria-total N --criteria-tested N --observation-days N
atipspec pilot report NAME
```

`pilot init` crea un protocolo de evaluación real vacío en
`.atipspec/pilots/NAME/`. `pilot record` añade una observación completa y con
fuente; los valores desconocidos no se introducen como cero. Para la cohorte
`atipspec`, `--lead-hours` puede omitirse: se lee del recibo archivado de la
entrega, o de los registros archivados con ella, y la observación lo indica
en `lead_hours_origin`; nunca se estima. La cohorte `baseline` lo necesita
medido. `pilot report` compara las cohortes registradas, con tamaños de
muestra, medianas y limitaciones, y señala las ventanas de observación
desiguales.

## Códigos de salida

| Código | Significado |
| --- | --- |
| 0 | hecho; para `check`, verde; para `merge-check`, lista; para `run`, `ready_for_acceptance` o `accepted` |
| 1 | error; para `check` y `audit`, rojo; para `merge-check`, bloqueada; para `verify`, una orden falló o cambió el árbol |
| 2 | `check`: incompleta, queda trabajo; `run`: cualquier estado salvo `ready_for_acceptance` y `accepted` |
| 130 | cancelado desde el teclado |

## Entorno

| Variable | Efecto |
| --- | --- |
| `GITHUB_TOKEN`, `GITLAB_TOKEN` | `verify` los elimina de las órdenes que ejecuta, junto con todas las variables `ATIPSPEC_`, `SSH_AUTH_SOCK`, `GIT_ASKPASS`, los tokens de los jobs de CI (`CI_JOB_TOKEN`, `ACTIONS_RUNTIME_TOKEN`) y el token de solicitud OIDC (`ACTIONS_ID_TOKEN_REQUEST_TOKEN`) |
| `NO_COLOR`, `TERM=dumb` | desactivan los colores en la salida de la terminal |
| marcadores de agente y `CLAUDE_CODE_ENTRYPOINT` | deciden el canal que registra `accept`; consulta [entorno](configuration.md#entorno) |
