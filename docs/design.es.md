# Diseño de AtipSpec

AtipSpec separa la asistencia de planificación, las comprobaciones técnicas
locales y la aceptación humana. Cada una tiene una autoridad distinta y
un modo de fallo distinto.

## Tres tiempos de vida

El contrato de arquitectura define reglas estructurales locales. Las specs
vivas conservan los IDs de requisito y de criterio, con alcance de capacidad,
a través de los cambios. Las entregas contienen la especificación propuesta,
las tareas, los mapeos de tests, la evidencia, la revisión técnica, los
hallazgos aplazados y las aprobaciones. El archivado conserva un recibo de
aceptación.

El CLI calcula el estado a partir de estos artefactos y de Git. Un registro de
`task-done` es la declaración de avance del asistente, no una prueba de
corrección semántica. El código de salida de una orden registra un resultado
de ejecución, no una cobertura de tests completa. Un puntero de prueba de la
revisión es una afirmación que el revisor técnico y la persona que acepta el
resultado deben evaluar.

## Aceptación local

La persona decide en la conversación; el asistente registra la decisión con
`atipspec accept`. Hay tres decisiones: la propuesta (escenarios, enfoque,
tests y riesgo; la spec, en las entregas antiguas), el resultado revisado y
el contrato con las decisiones que lo afectan, una vez por proyecto. El
mecanismo que se describe abajo no añade ninguna; la solicitud de permiso del
cliente confirma la misma decisión.

Cada decisión se presenta con una vista que imprime un **código de
aprobación**: `proposal <slug>`, `report <slug>` o `proposal contract`. El
código son los primeros 40 bits del sha256 del contenido en base32 de
Crockford (`XXXX-XXXX`), fácil de leer y de dictar; al teclearlo se ignoran
las mayúsculas y el guion. No es un secreto. Ata el registro a la versión
presentada: si el contenido cambió entretanto, `accept --code` se niega sin
revelar el código actual. Hace que la solicitud de permiso del cliente muestre
qué se está aprobando, y obliga al asistente a pasar por la vista de
presentación.

El registro guarda el hash del contenido aceptado, el digest de cada archivo,
el código, quién (`--by`, una etiqueta declarada que por defecto es la
identidad de git), cuándo y el **canal**: `terminal` cuando alguien tecleó el
código en el prompt del CLI en una terminal interactiva sin marcador de
agente; `client-permission` cuando Claude Code es el único marcador de
agente, no se ejecuta a través del Agent SDK ni de `claude -p` (que pueden no
cargar la configuración del proyecto, y cuyas solicitudes van a un programa), el
intérprete recibió la línea de órdenes con la que coincide su regla ask
(`atipspec accept` o `python -m atipspec accept`) y el CLI encontró intactas
sus reglas de permisos de AtipSpec en `.claude/settings.json`; `assistant` en
cualquier otro caso. Claude Code pasa su marcador a todos los procesos que
inicia, así que el marcador de otro agente junto al suyo significa que ese
agente ejecutó la orden, fuera de las reglas de Claude Code. Los marcadores
de agente del entorno (`CLAUDECODE`, `CODEX_SANDBOX`, `CODEX_THREAD_ID`,
`COPILOT_CLI`, `CURSOR_AGENT`, `GEMINI_CLI`, `AI_AGENT`) solo pueden bajar el
canal, nunca subirlo. La puerta compara el hash con los archivos en cada
ejecución, así que un cambio hecho después de la aceptación, por un modelo o
por cualquiera, es visible, nombra el archivo y devuelve la entrega a la
persona. Las entregas guiadas necesitan el registro de la propuesta; un par
de spec y plan no lo sustituye.
El registro del contrato, `.atipspec/approvals/contract.json`, hashea el
contrato y cada decisión que lo afecta sin sus líneas de status: una decisión
añadida, editada o marcada como aceptada a mano después deja la aceptación
desactualizada. Las aprobaciones de entrega hashean `contract.md` entero, así
que las líneas de status que escribe `accept contract` las dejan
desactualizadas; `proposal contract`
nombra esas aprobaciones antes de que la persona decida.
Los registros viven fuera de la huella del árbol: atan contenido e indican el
canal, no la identidad. Una aprobación es la decisión de una persona,
registrada como tal; AtipSpec nunca la presenta como una garantía
criptográfica.

Lo que esto cubre: un asistente cooperativo pero apresurado que registraría
una aprobación por su cuenta por el camino normal. No puede hacerlo sin el
código, el registro dice cómo se hizo y, con las reglas de Claude Code, el
cliente pregunta primero a la persona y prohíbe a sus herramientas de edición
los registros de aprobación y de evidencia.
Lo que no cubre: un agente que se propone saltarse las protecciones, por
ejemplo escribiendo archivos desde un script o borrando `review-rounds.json`
con una orden de shell, lo que reinicia la cuenta de rondas a partir del
`review.md` de la carpeta; ejecutando `atipspec accept` dentro de un script o
programa que inicia Claude Code, como un agente que no define ninguno de los
marcadores (el CLI solo ve su propio proceso, así que el registro sigue
diciendo `client-permission`); ejecutando la orden en una terminal sin
marcador de agente y tecleando él mismo el código; iniciando la sesión fuera
de la raíz del proyecto para que la configuración no se cargue; o mediante
configuración gestionada o hooks que responden a las solicitudes de permiso.
Calcular el código nunca fue la barrera: ata el contenido, no a la persona.

## La puerta

`check` valida la gramática, la cobertura, los registros de aceptación de la
persona, el scope declarado, la forma de los criterios, las órdenes y
resultados exactos de la evidencia, los tests nombrados por criterio, la
frescura y las reglas locales del contrato. El éxito es **checked**, y
**accepted** una vez registrada la aceptación del resultado actual por la
persona. Como los archivos candidatos son editables por su autor, no afirma
una ejecución autenticada ni la identidad de la persona. `deliver` exige la
aceptación registrada del resultado actual.

La puerta falla de forma cerrada. El commit base, las reglas del contrato y la
frescura vienen de git, así que sin git `check` da un error en vez de un
warning. Un plan debe declarar un scope más estrecho que el repositorio
(`strict_scope`), y los requisitos y criterios deben superar las
comprobaciones de forma, de términos vagos y de criterio de ajuste
(`strict_criteria`); ambas están activadas en los proyectos nuevos. Los
hallazgos blocker y major se deben corregir; solo un hallazgo minor se puede
aplazar, y un criterio nunca. Los valores de policy no válidos detienen todos
las órdenes antes de que se ejecuten.

En la CI, `check` y `merge-check` se ejecutan como puertas normales, sin
credenciales: confirman que la rama contiene lo que se aceptó y cómo se
registró cada aprobación, no quién la dio. Quién puede hacer el merge sigue
dependiendo de las reglas propias del repositorio, como las revisiones
obligatorias y las ramas protegidas.

## Frescura sin hashes circulares

La huella del código fuente y de la especificación excluye los archivos de
evidencia, revisión, aplazamiento, aprobación e informe de la entrega. Esos
archivos describen al candidato y no deben invalidarse a sí mismos de forma
recursiva. La aceptación del resultado resuelve el problema de dependencia
restante: ata el árbol junto con la revisión y los términos del aplazamiento,
y la puerta exige evidencia fresca para ese árbol. Por tanto, cambiar los
archivos excluidos invalida la aceptación aunque el hash del código fuente se
mantenga constante.

`deliver` cambia la propia huella de la entrega (la carpeta se mueve y la spec
viva la absorbe), así que el recibo guarda también `code_tree`: el hash de
todo lo que hay fuera de `.atipspec/`. Nada de lo que AtipSpec escribe después
lo cambia, y cualquier cambio de código sí. `merge-check` lo compara con el
head de la rama antes del merge, y comprueba que toda entrega abierta que la
rama toca esté aceptada: el hueco entre la aceptación y el merge lo cierra
el mismo hash, no la confianza en la rama.

## Identidades duraderas

Las specs vivas se fusionan por ID de requisito, conservando los IDs de
criterio. Los títulos pueden cambiar sin cambiar la identidad. `atipspec ids`
da a cada entrega un prefijo aleatorio corto que no usa ningún ID visible en
el checkout ni en las refs del equipo, así que las ramas paralelas no
colisionan; los IDs numerados de las entregas antiguas, asignados por encima
del máximo encontrado en los artefactos vivos, activos y archivados, siguen
siendo válidos. La comparación de tres vías detecta ediciones concurrentes
del mismo requisito o colisiones en la propiedad de un criterio, y `check`
informa de los IDs duplicados. Todo requisito y criterio de aceptación recibe
un ID estable desde el principio.

## Límites operativos

Las reglas del contrato comprueban rutas, patrones, dependencias y órdenes
obligatorias; no demuestran la corrección arquitectónica. Los mapeos de tests
y los punteros de prueba necesitan revisión semántica. Git excluye los
archivos ignorados de las huellas del código fuente, así que mantén
versionados los inputs de build y los lockfiles, y reproduce el entorno de
ejecución. Los informes son índices y resúmenes de la evidencia, no
certificaciones. Los informes archivados describen una aceptación histórica.
`merge-check` compara todo el árbol de código, así que traer la rama de
destino a una rama ya entregada, o cualquier arreglo posterior, reabre la
entrega: revierte el commit de archivo y vuelve a verificar, revisar, aceptar
y entregar. Trae la rama de destino con un merge antes de la verificación
final; una entrega por rama lo mantiene barato. El recibo es una
declaración dentro de la rama: una edición de su `code_tree` se ve en el
diff del pull request. Los pilotos informan de
observaciones reales con fuente, con tamaños de muestra y limitaciones; no
inventan ROI.

## Límites arquitectónicos aceptados

Cuatro límites forman parte del diseño; no son defectos pendientes de
arreglo. AtipSpec no los sortea: etiqueta lo que dejan sin demostrar, para
que nada se presente como más seguro de lo que es. Los registros usan cuatro
etiquetas:

| Etiqueta | Significado |
|---|---|
| confirmed (confirmado) | Lo afirma su fuente: una declaración, un manifiesto, el sistema de archivos, un import de Python que se resuelve a un archivo, un recuento de tokens que comunica el cliente. |
| inferred (inferido) | Deducido de un patrón: una llamada resuelta por nombre, un import o una llamada JS/TS, un prompt repetido, un archivo atribuido a la tarea abierta. Se sirve como contexto opcional, nunca como instrucción. |
| observed (observado) | Visto en esta máquina sin prueba de quién lo produjo: un evento de hook, una sesión, una decisión en el aviso de permisos del cliente, un informe de tests leído del disco (la tarea que respalda es `reported`). |
| unknown (desconocido) | No visto, o uno de los archivos que un import podría nombrar. Lo desconocido nunca se muestra como cero, como superado ni como ausente. |

### Una máquina; el conocimiento viaja por Git

Tareas, sesiones, turnos, aprobaciones e índice viven en dos bases SQLite
locales, y ninguna otra máquina los ve: no hay bloqueo, reserva ni
aprobación compartidos entre máquinas. El conocimiento se comparte con un
commit (`atipspec workspace share` publica la configuración del equipo en el
repositorio de conocimiento); un compañero lo ve tras hacer pull e indexar.

- Dos personas pueden cambiar los mismos archivos a la vez. La colisión se ve
  en Git, no en AtipSpec, y una aprobación dada en una máquina no existe en
  otra.
- Un repositorio ausente de este checkout se informa como no verificado,
  nunca como compatible.
- Acordad quién trabaja en qué mediante vuestros tickets y ramas.

### La integración protegida corresponde a la CI y al repositorio

La decisión de una persona se impone dentro de los hooks del cliente: una
acción CRITICAL, o un trabajo HIGH al terminar, espera allí. Fuera de los
hooks (un shell o un cliente sin ellos, un `git push` directo) AtipSpec no
detiene nada.

- Una tarea `completed` no demuestra que la integración se revisara.
- Protege la rama de destino con revisiones obligatorias y checks de CI
  obligatorios.
- Un registro de decisión nombra el canal por el que llegó, como «client
  permission prompt» (observado); no autentica a la persona.
- El control de acceso se reconoce por patrones de texto, y el código
  descargado por lo que dice una línea de shell. Una comprobación desactivada
  de forma poco habitual, o un script que descarga y ejecuta algo por su
  cuenta, no se ve: la revisión sigue siendo necesaria.
- Leer las órdenes evita accidentes e instrucciones inyectadas corrientes. No
  es un aislamiento: para eso está el sandbox del cliente.
- `atipspec hook` es la vía por la que un cliente cuenta lo que pasó, también
  una aprobación en su chat. Se detiene al agente que escribe `atipspec hook`
  en una línea de órdenes, pero si lo inicia desde un programa propio no se
  distingue del cliente: ambos descienden del mismo proceso.
- Las reglas de acceso escritas en el lenguaje de otro programa (nginx, XML
  como el de Spring Security, Firestore u otros lenguajes de políticas) no se
  analizan: en una ruta que nombra el control de acceso, cualquier cambio
  pregunta; en otra, ninguno.
- Lo que una orden borra, despliega o envía se conoce para los programas
  habituales; los demás son ediciones inciertas. No se ve un secreto que se lee sin nombrarlo
  ni una orden codificada. La [referencia de la CLI](reference/cli.md) enumera estos límites.
- De un programa que deja otro en marcha sin decirlo en su línea no se sabe que
  sigue: lo que cambie después de terminar se toma como hecho por una persona. Lo
  que cambia mientras sigue uno conocido va a una tarea o al siguiente `finish`.

### Las relaciones JS/TS y Python pueden ser inferidas

Un import de Python que se resuelve a un archivo, leído del árbol
sintáctico, es confirmado. Una llamada Python resuelta por nombre es
inferida, y también toda relación JS/TS: imports, declaraciones y llamadas se
leen por patrón (las llamadas, solo a través de un import o de una
declaración en el mismo archivo). La reflexión, la inyección de dependencias y
las llamadas a través de otros lenguajes no se ven: esas relaciones son
desconocidas.

Qué archivo nombra un import se averigua una sola vez, al escribir el índice, y
todas las respuestas usan ese enlace: `search`, `impact`, el riesgo de un cambio
y el explorador. Es un archivo del proyecto, una librería, o no se sabe. Entre
dos archivos AtipSpec no elige, y un nombre que se compone mientras el programa
se ejecuta no se sabe: entonces guarda qué archivos podría ser. La
[referencia de la CLI](reference/cli.md#what-an-import-names) dice qué sigue.

- `atipspec graph` y `atipspec impact` dan a cada arista su `evidence`. Trata
  una arista inferida como una pista que comprobar, y una arista que falta
  como desconocida, no como independencia.
- El impacto puede omitir un dependiente o nombrar uno que no depende del
  cambio.
- El rango de líneas de las declaraciones JS/TS se deduce de la sangría, y allí
  los métodos de clase no son símbolos.
- `search` e `impact` añaden como `by name` archivos indexados que escriben un
  nombre, así que un uso que ningún enlace tiene aparece pero no está probado; un
  archivo con su propia definición del mismo nombre puede quedar fuera. De un módulo
  de JavaScript o TypeScript no: solo lo usa quien toma el nombre con un import, y una
  palabra es otra cosa. No
  se ven los nombres construidos en ejecución, los cambios de nombre por
  asignación ni los archivos no indexados o no leídos (la referencia de la CLI los
  lista).

### Informes JUnit sin procedencia criptográfica

AtipSpec lee JUnit XML y lo vincula a la instantánea por digest. No puede
demostrar qué proceso escribió el archivo ni que los tests se ejecutaran.

- Una tarea cuyos tests vienen de un informe es `reported`, no una ejecución
  que AtipSpec observara. Un informe escrito a mano, o por el agente, se lee
  igual que uno escrito por un runner de tests.
- La frescura usa la hora de ejecución que declara el informe y, si no la
  tiene, la fecha de modificación del archivo; ambas vienen del archivo, y
  `touch` cambia la segunda. Un informe sin hora de ejecución idéntico a uno
  usado antes del último cambio es UNKNOWN.
- Para todo lo que condicione la integración, ejecuta los tests en una CI
  protegida.
