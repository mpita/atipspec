# Equipos y escala

AtipSpec está construido para proyectos que duran meses con varias personas y
sus agentes. Dos ideas sostienen todo el peso: la unidad de asignación es la
entrega, y el coste de una petición está acotado por la entrega, no por el
proyecto.

## Entregas, no tareas

| Jira | AtipSpec | Unidad de |
| --- | --- | --- |
| Epic | iniciativa | meses de trabajo, varias personas |
| Story | entrega | asignación a una persona, una rama |
| Sub-task | tarea | una ejecución de agente con un contexto limpio |

Las tareas dentro de una entrega comparten una spec y una rama, y se
ejecutan en secuencia. Una entrega está dimensionada para cerrarse en una
jornada de trabajo: `check` avisa por encima de `max_requirements` y
`max_tasks`, `status` muestra el lead time de cada entrega, desde su creación
hasta la aceptación de su resultado, y `check`, `status` y el dosier avisan por
encima de `max_age_hours` (8 por defecto). El trabajo más grande se convierte
en varias entregas bajo una iniciativa. El trabajo que dos personas deberían
hacer en paralelo se convierte en dos entregas, divididas por propiedad, con
la interfaz entre ellas fijada en la iniciativa:

```bash
atipspec initiative orders --title "Orders"
atipspec new orders-api    --title "Orders API"    --capability orders    --owner ana  --initiative orders --worktree
atipspec new orders-screen --title "Orders screen" --capability orders-ui --owner luis --initiative orders --worktree --impact orders
```

Crear una entrega con `--initiative` la incluye en el roadmap. El roadmap
tiene una sección *Interfaces* para lo que ambas partes acuerdan (la forma de
una API, un evento, un esquema) y el archivo que es su fuente de verdad.

```bash
atipspec status
```

```text
- orders-screen [in_progress] tasks 1/3 @luis SHOP-12 (https://example.atlassian.net/browse/SHOP-12), open 1d 3h: Orders screen
    accepted: proposal accepted by luis@example.com at 2026-10-02T09:12:00Z via client-permission (Claude Code) (current)
    next: T2 is not complete: implement it and record `atipspec task-done orders-screen T2 --note <summary>`
initiatives:
- orders 1/2: orders-api delivered; orders-screen in_progress
```

`atipspec status --format json` da el mismo estado a los scripts, y
`--format markdown` lo da como tablas para un pull request o un resumen de
job; con un slug, la entrada de la entrega y sus comprobaciones.

## Una entrega, una rama, un worktree

```bash
atipspec new orders-api --title "Orders API" --worktree
```

crea la rama `delivery/orders-api` en una carpeta hermana
`../<repo>-orders-api`. Cada persona, y cada agente, trabaja en su propio
árbol; nada se comparte hasta el pull request. `--branch` hace lo mismo en la
carpeta actual. Un equipo con sus propios nombres de rama pasa
`--branch-name feature/SHOP-12-orders-api` con cualquiera de los dos, y
`--reuse-branch` con `--branch-name` para empezar la entrega en una rama
local que ya existe.

Una entrega que necesita otra antes la nombra con `--depends-on`:

```bash
atipspec new orders-screen --title "Orders screen" --capability orders-ui --depends-on orders-api --worktree
```

Hasta que `orders-api` esté archivada con un recibo aceptado en este checkout,
`check orders-screen` mantiene un todo `Waiting for accepted dependency
orders-api`, así que su puerta no está en verde y su resultado no se puede
aceptar.

Integrar main cambia el árbol, lo que deja obsoletas la evidencia y la
revisión. La puerta te obliga a volver a verificar y revisar después de
integrar, así que no existe eso de «en mi rama funcionaba». Integra antes de
la verificación final: después de `deliver`, `merge-check` bloquea cualquier
cambio del código de la rama, integración incluida, hasta que la entrega se
reabre y se acepta de nuevo. Una entrega por rama lo mantiene barato;
entregar otra entrega en la misma rama también deja obsoletas las que
siguen abiertas.

Empieza una entrega desde un main actualizado, y trae main con un merge solo
cuando la rama lo necesite. Lo que trae main no anula la propuesta aprobada,
ni cuenta como cambio de la entrega en `check`, en el paquete de revisión ni
en el dosier, una vez que AtipSpec sabe qué rama es main: consulta [cuando
main avanza](#cuando-main-avanza). Un rebase sobre main
reescribe la rama: cuando `new` se ejecutó después de commits propios de la
rama, reescribe el commit desde el que empezó la entrega, y entonces `check`
se detiene hasta que restauras el historial de antes del rebase (`git reflog`
lo muestra) y haces un merge en su lugar.

## Cuando main avanza

Es habitual que varias entregas cambien la misma capacidad, cada una en su
rama. Cuando una se integra en main y otra rama trae main, la spec viva de
la segunda entrega contiene ahora también los requisitos de la primera.
AtipSpec los atribuye a la **rama de integración**:

- `integration` en `teams.json`, como `"refs/remotes/origin/main"`;
- sin ella, la primera de `refs/remotes/origin/HEAD`, que define `git clone`,
  `refs/remotes/origin/main` y `refs/remotes/origin/master` que resuelva, así
  que un checkout de CI sin `origin/HEAD` encuentra la misma rama; declara
  `integration` cuando main tiene otro nombre, porque un checkout de CI no
  tiene `origin/HEAD`; `status` y `audit` avisan cuando `origin/HEAD` nombra
  una rama así e `integration` no está definida.

Lo que trajo main es lo que cambió entre el commit donde la base de la entrega
se encuentra con main y la base del merge de `HEAD` con main, como en el diff
de una pull request: cada archivo que la entrega no ha cambiado desde
entonces, y cada requisito tal como lo contiene esa base del merge. Da igual
que main integrara las otras entregas con merge, con squash o con rebase.
Entonces:

- La aprobación de la propuesta sigue vigente, y también los registros de
  `task-done`: hashea los requisitos que lista la entrega, no el resto de la
  spec viva. El texto fuera de los requisitos, antes del primero o bajo un
  encabezado entre ellos, el frontmatter, y un comentario HTML o un bloque
  de código cercado en un requisito que la entrega no lista no están en
  ninguna aprobación: `check` avisa cuando cambian, frente a lo que contiene
  main donde main los cambió, y solo los cubre la aceptación del resultado,
  que liga el árbol entero.
- `check` y el diff de la propuesta comparan la spec viva con lo que contiene
  main, así que un requisito que trajo main no es cambio de la entrega.
  Editarlo, eliminarlo o devolverlo a como estaba sí lo es: un requisito que
  la entrega cambia sin listarlo es un error, en todos los niveles de riesgo,
  y `merge-check` también lo bloquea.
- Los archivos que trajo main no quedan fuera del `scope` del plan, y el
  paquete de revisión y el dosier los listan aparte en vez de en el diff. Un
  archivo que la entrega también cambia sigue siendo suyo, esté en el índice o
  no, y también uno que devuelve a como lo tenía la base, como un archivo que
  borró main: el paquete de revisión y el dosier lo muestran frente a la base
  del merge, como el diff de una pull request, y `check` avisa cuando la
  entrega deshace en él, del todo o en parte, lo que cambió main: una línea
  que añadió main y que la entrega quita o reescribe, o una que quitó main y
  que la entrega vuelve a poner donde estaba, o en cualquier sitio si main no
  dejó ninguna igual en el archivo.
- La evidencia y la revisión quedan obsoletas, como después de cualquier
  cambio del árbol: verifica y revisa de nuevo.

Sin una ref que se resuelva no se atribuye nada, ni cuando main contiene la
carpeta de la propia entrega, como cuando se registró en un commit en la
misma main. `merge-check` cubre lo que muestra el dosier, así que sin ref, o
cuando la pull request va a una rama que no es la de integración, como una
rama de release, un cambio de esa rama que la rama devuelve a como lo
tenía la base es código fuera de toda entrega. Cuenta el dosier que aceptó
la persona. Cuando una entrega abierta devuelve lo que cambió la rama de
integración, la aceptación de su resultado nombra la base del merge frente a
la que su dosier muestra esos archivos, así que volver a integrar esa rama
después la anula, aunque se conserve el árbol, como lo conserva
`git merge -s ours`. Una entrega archivada cubre los archivos que mostraba su
dosier cuando se entregó, tal como los lista su recibo, no lo que mostraría un dosier en el head, ni un archivo que la
rama de destino cambió después del commit que la archivó: al conservar el
código entregado, la rama deshace ese cambio. El riesgo aceptado: un cambio
que main hizo fuera de una entrega,
como un hotfix, también cuenta como traído, igual que en el diff de una pull
request: se juzga donde entró en main, en su propia pull request, cuyo
`merge-check` bloquea el código fuera de toda entrega salvo que lo exima
`exempt_paths` en main. Un archivo que cambió
una entrega archivada antes en la misma rama, y que main también cambió, deja
de coincidir con lo que contiene main cuando la rama integra main, así que
cuenta como cambio de la entrega abierta, también fuera de su scope: una
entrega por rama lo evita. La ref y los recibos de las entregas archivadas en
la rama son archivos locales que se podrían mover o escribir, y un recibo
escrito a mano y con commit avala los requisitos que lista su spec, y cubre
los archivos que lista, igual que uno escrito por `deliver`: esto detecta la
deriva, no autentica.

Un merge con conflictos que todavía no tiene commit cuenta como cambio de la
entrega hasta el commit del merge: la atribución lee `HEAD`. Dos entregas que
añaden requisitos a la misma capacidad entran en conflicto en git donde ambas
añaden al final; conserva los dos bloques al resolverlo.

## Configuración del equipo

`.atipspec/teams.json` es opcional y se escribe a mano:

```json
{
  "schema": 1,
  "refs": ["refs/remotes/origin/delivery/*", "refs/heads/release"],
  "owners": {"orders": ["ana"], "orders-ui": ["luis", "marta"]},
  "repositories": {"api": "../shop-api"},
  "integration": "refs/remotes/origin/main",
  "ticket_url": "https://example.atlassian.net/browse/{ticket}"
}
```

| Clave | Significado |
| --- | --- |
| `refs` | nombres de ref completos que leen el tablero y `check`; un `*` al final toma todas las refs que coinciden en ese último segmento |
| `owners` | capacidad a sus owners humanos: una entrega guiada de una capacidad con owners necesita un `owner` en `spec.md` |
| `repositories` | nombre a un checkout local, para `contract-pin`; `system` toma por defecto el `system` de `config.yaml` |
| `integration` | la rama de integración, como nombre de ref completo; consulta [cuando main avanza](#cuando-main-avanza) |
| `ticket_url` | una dirección https con `{ticket}` donde va la clave de un ticket o el número de una issue |

La aprobación de una propuesta guiada hashea solo los owners de su capacidad
e `integration`; editar las demás claves no anula ninguna aprobación.

## El tablero: `atipspec team`

```bash
atipspec team [--fetch] [--json]
```

lista todas las entregas abiertas del checkout de trabajo y de cada ref de
`refs`: su status, owner, ticket, ref, capacidad, requisitos y dependencias.
Ejecútalo antes de tocar una capacidad que otros puedan estar cambiando.
`check` informa de un requisito que dos entregas declaran de forma distinta.
Solo lee refs locales y nunca hace fetch; la primera línea dice cuándo hizo
fetch el repositorio por última vez. `--fetch` primero hace fetch, sin pedir
credenciales, de cada remoto que nombra una entrada `refs/remotes/<remote>/...`:
git y ssh se ejecutan sin terminal ni programa askpass, así que falla un
remoto que necesite una contraseña o una frase de paso que no tengan el
credential helper ni el ssh-agent. Un remoto que falla recibe un warning y el
tablero muestra lo último que se obtuvo. Es la única orden que usa la red.

## Tickets

`atipspec new --ticket` acepta una clave como `SHOP-12` (Jira, Linear), un
número de issue como `#42` o una URL https; cualquier otra cosa se rechaza.
Con `ticket_url` en `teams.json`, una clave o un número se convierte en un
enlace en `status`, `team`, la propuesta, el dosier (`ticket_url` en su JSON,
un enlace en Markdown y HTML) y `merge-check`. El ticket no forma parte de lo
que hashea la aprobación de la propuesta: añádelo o corrígelo en `spec.md` en
cualquier momento. AtipSpec enlaza el ticket; nunca escribe en el gestor de
tickets. Un ticket de texto libre escrito antes de 0.3.0 se muestra tal cual,
sin enlace.

## Pull requests

Haz de `atipspec merge-check --base <target>` la comprobación del pull
request, un job obligatorio en la rama de destino. Falla mientras una
entrega que toca la rama está en borrador o sin aceptar, cuando el código
del head difiere del que aceptó un recibo, cuando la rama reescribe un
archivo anterior, cambia una spec viva fuera de `deliver`, cambia el contrato
aceptado sin su nueva aceptación, o cambia código fuera de `.atipspec/` que
ninguna entrega de la rama cambió después de su commit base, como el código
commiteado antes de `atipspec new`, salvo que `exempt_paths` en el
`config.yaml` de la rama de destino exima esos archivos (consulta la
[referencia del CLI](reference/cli.md#atipspec-merge-check)). También falla
mientras `.atipspec/framework/` no es lo que instala la versión fijada, porque
cada fase imprime esas reglas y workflows al agente: ejecuta
`atipspec install --update` con esa versión. Avisa, sin bloquear, cuando la
rama relaja una policy de `config.yaml` respecto a la rama de destino, o
cambia `overview.md`, `glossary.md`, una decisión, `adapter.json` o
`teams.json`.

El job:

- hace checkout del head de la rama, no del commit de merge sintético del
  proveedor, con la historia completa, y de la rama de destino; nada debe
  escribir en el checkout antes de `merge-check`, que juzga el head con
  commit;
- instala un AtipSpec fijado desde fuera del checkout y lo ejecuta con
  `python -I`, así que nunca se carga un paquete `pip/` ni un wheel que
  commitee la rama;
- no ejecuta ninguna orden del candidato y no necesita credenciales; los
  tests del proyecto se ejecutan en su propio job;
- con `--format markdown`, escribe el resultado en el resumen del job: una
  tabla de las entregas que toca la rama con su estado y su ticket, y
  después las comprobaciones.

```sh
python -I -m atipspec merge-check --base origin/main --format markdown
```

Cuando el usuario pide al agente que abra un pull request, el agente pone en
su descripción el ticket de la entrega y la salida de `atipspec report <slug>
--format markdown`. Un recibo no está autenticado: la comprobación muestra que
la rama coincide con lo que se aceptó y cómo se registró cada aprobación (su
canal), no quién la dio.

El proveedor ejecuta el workflow que trae la rama, así que una rama puede
reescribir o quitar la comprobación. Exígela desde fuera del candidato: en
GitHub, un ruleset que exija el workflow desde un repositorio protegido, o
CODEOWNERS sobre `.github/workflows/` con revisión obligatoria de los code
owners; en GitLab, una pipeline execution policy o un compliance pipeline. En
local, Claude Code pregunta antes de que sus herramientas de edición cambien
`.github/workflows/**`, `.gitlab-ci.yml` o sus propios ajustes (consulta
[reglas de permisos de
aprobación](clients.md#reglas-de-permisos-de-aprobacion)); eso no es ningún
control sobre la rama.

### Archivos que no necesitan entrega

`exempt_paths` en la rama de destino deja que una rama cambie los archivos
que coinciden sin entrega y sin ninguna aceptación. Limítalo a archivos que no
la necesitan, como la documentación, y revisa un cambio en él como un cambio
de la CI: no exime nada hasta que se integra en la rama de destino, y
`merge-check` avisa en la rama que lo cambia. Qué archivos no necesitan
entrega lo decide el usuario: las reglas instaladas le dicen al agente que
cambie `exempt_paths` solo cuando el usuario lo pida. Ninguna aprobación lo
hashea, así que definirlo en main no devuelve a borrador la propuesta de
ninguna entrega abierta; una rama que lo integra verifica y revisa de nuevo,
como después de cualquier cambio del árbol.

Una lista de partida, para que el usuario la adapte. Cada entrada es código
que ninguna persona aprueba en una entrega: una rama cambia los archivos que
coinciden sin entrega alguna.

```yaml
exempt_paths:
  - "docs/**"
  - "README.md"
  - "CHANGELOG.md"
  - "LICENSE"
  - "package-lock.json"
  - "uv.lock"
```

La documentación y los lockfiles son los candidatos habituales. Un lockfile
fija las versiones de las dependencias con las que se ejecuta el código:
exímelo solo donde otra cosa revise las actualizaciones de dependencias, como
una revisión obligatoria de los pull requests del bot de actualizaciones.
Nunca listes código, tests, `.github/**`, `.claude/**` ni archivos que el
agente lee como instrucciones, como `AGENTS.md` o `CLAUDE.md`; un glob amplio
como `**/*.md` también coincide con ellos.

El archivo que añade el job también es código fuera de `.atipspec/`, y ninguna
entrega lo cubre: el pull request que lo añade falla su propio `merge-check`
mientras la rama de destino no tiene `exempt_paths`, así que intégralo antes
de exigir el job. Un cambio posterior de ese archivo, como fijar otra versión
de AtipSpec, falla igual: hazlo en una entrega o, si el usuario decide que no
la necesita, lista solo ese archivo en `exempt_paths` en la rama de destino
primero, bajo los owners que revisan la CI; `.github/**` dejaría que una
rama cambiara cualquier workflow sin entrega.

## Solapes

`status` y `audit` avisan cuando dos entregas abiertas declaran la misma spec
viva en su `impact`:

```text
  warning: orders-api and orders-screen both touch orders
```

Ese es el conflicto que merece la pena detectar antes de que exista código.
Los conflictos de git siguen siendo asunto de git.

## Varios repositorios

Cada repositorio tiene su propio `.atipspec/`, porque las aprobaciones y la
evidencia están atadas al árbol de su repositorio. Para las partes
compartidas, un pequeño repositorio **system** contiene el contrato del
sistema, el glosario compartido, los contratos de API y los esquemas, y las
iniciativas que abarcan varios repositorios. Apunta cada proyecto a un
checkout de él:

```yaml
# .atipspec/config.yaml
system: ../shop-system
```

Entonces `atipspec new` fija el `contract.md` del system, y su `glossary.md`
cuando lo tiene, en el commit actual del checkout, en el `contracts.json` de
la entrega:

```text
Pinned system contract.md at 3f2a9c41d0e7 as system-contract (contracts.json)
```

El contexto de la entrega los lee desde ese commit, así que el avance del
system no cambia ni lo que lee el agente ni la propuesta aprobada. Cuando el
checkout no está disponible, `new` avisa y la propuesta no se puede aprobar
hasta que exista la fijación:

```bash
atipspec contract-pin <slug> system-contract --repository system --ref HEAD --path contract.md
```

Cualquier otro contrato, como un esquema de API en otro repositorio, se fija
de la misma forma después de nombrar su checkout en `repositories` de
`teams.json`:

```bash
atipspec contract-pin orders-screen orders-api --repository api --ref main --path openapi.yaml
```

`--ref` se resuelve una vez a un id de commit completo; `check` rechaza una
fijación que nombra una rama o un tag, o cuyo contenido ya no tiene el
digest registrado. Volver a fijar cambia `contracts.json`, lo que anula la
aprobación de la propuesta: un contrato compartido cambió, y la persona
aprueba la entrega contra el nuevo. Las entregas antiguas siguen leyendo el
checkout tal como está.

## Mantener el contexto pequeño

Cada orden de fase imprime la salida de `atipspec context <slug>`, que
carga el contrato, el overview, el glosario, las specs vivas de la lista de
impact, las decisiones aceptadas que las afectan y los propios archivos de la
entrega. Imprime el tamaño:

```text
Context for orders-api: 184 lines (budget 800)
     43  contract (.atipspec/contract.md)
     22  overview (.atipspec/overview.md)
     10  glossary (.atipspec/glossary.md)
     37  decision DEC-001
     48  spec (.atipspec/deliveries/orders-api/spec.md)
     24  plan (.atipspec/deliveries/orders-api/plan.md)
```

Dos cosas lo mantienen acotado con el tiempo: la fase
[curate](flow/curate.md) con sus topes, y la lista de impact, que es la razón
por la que una spec declara lo que toca en vez de que el modelo lo adivine.

## Policies por proyecto

La ceremonia es un dial en `config.yaml`, y en el
[`risk`](flow/spec.md#riesgo) de cada entrega, no una propiedad de la
herramienta:

```yaml
approve_plan: true      # legacy deliveries: build waits for the plan's own approval
review_rounds: 3        # reviews per approved proposal, the first included, before `review` refuses and you decide
context_budget: 800     # lines; context warns above it
max_requirements: 5     # check warns above it: split the delivery
max_tasks: 8            # same, for the plan
max_age_hours: 8        # check and status warn when a delivery has been open longer
```

Los dos puntos de parada, la propuesta y el resultado, se mantienen en todos
los proyectos: los diales cambian lo que la puerta pide entre ellos. Un
proyecto regulado añade `require_proof: true`, `require_isolated_review:
true` y un presupuesto bajo.
