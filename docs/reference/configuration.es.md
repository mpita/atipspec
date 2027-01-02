# Configuración

`.atipspec/config.yaml`, escrito por `init`:

```yaml
name: shop
language: es
approve_plan: true
review_rounds: 3
context_budget: 800
strict_scope: true
criteria_syntax: ears
strict_criteria: true
max_requirements: 5
max_tasks: 8
max_age_hours: 8
require_proof: false
require_isolated_review: false
exempt_paths: []
```

| Clave | Por defecto | Significado |
| --- | --- | --- |
| `name` | nombre de la carpeta | nombre del proyecto, mostrado por `status` |
| `language` | `en` | idioma en el que el modelo escribe los artefactos; `en`, `es` y `pt` también gobiernan el lint de criterios, los nombres de sección que acepta el parser y el dosier de aceptación. Otro código funciona con las tablas en inglés, y `audit` lo indica |
| `approve_plan` | `true` | solo entregas antiguas: `atipspec build` se niega hasta que se registra la aprobación propia del plan (`accept <slug> plan`). Una entrega guiada aprueba su plan con la propuesta, diga lo que diga esta clave |
| `review_rounds` | `3` | cuántas revisiones tiene una entrega por cada acuerdo aprobado, contando la primera, digan lo que digan las revisiones; las salidas dicen `review N of M`. `atipspec review` y `atipspec run` las cuentan y se detienen cuando se agotan; menos uno, también es el valor por defecto y el máximo que permite `--max-rounds`. La aprobación de una propuesta guiada la cubre; en una entrega antigua, ninguna aprobación lo hace. Consulta [rondas de revisión](../flow/review.md#rondas-de-revision) |
| `context_budget` | `800` | líneas; `atipspec context` avisa por encima |
| `strict_scope` | `true` | un plan debe declarar su `scope`, y unos globs que juntos coinciden con todas las rutas (`**`, `**/*`, `*` con `*/**`) no declaran ninguno; un archivo cambiado fuera de él es un error. Con `false`, un archivo fuera de un scope declarado es un warning y se permite un scope vacío |
| `criteria_syntax` | `ears` | `ears` señala los enunciados de criterio que no empiezan con un trigger ni llevan un shall; `free` desactiva solo esa comprobación |
| `strict_criteria` | `true` | las comprobaciones estrictas de la especificación son errores y bloquean la propuesta: la forma EARS, los términos vagos en requisitos, criterios y pasos de escenario, y el número en el criterio de un atributo de calidad. Con `false` son warnings. El consejo sobre valores concretos y métodos de medición es un warning en ambos casos; consulta [escribir criterios](spec-quality.md) |
| `max_requirements` | `5` | `check` avisa cuando una spec tiene más requisitos: una entrega debería caber en una jornada de trabajo |
| `max_tasks` | `8` | `check` avisa cuando un plan tiene más tareas |
| `max_age_hours` | `8` | `check`, `status` y el dosier avisan cuando el lead time de una entrega supera este valor: horas de reloj desde su creación (`created`, escrito por `new`) hasta la aceptación de su resultado, o hasta ahora mientras tanto. Un warning, nunca un bloqueo |
| `require_proof` | `false` | `true`: todo criterio bajo `Tests:` necesita una entrada en `Proof:` que nombre su test, y la verificación que lo ejecuta, un `Report:`; si falta, es un error que bloquea la propuesta. Consulta [build](../flow/build.md) |
| `require_isolated_review` | `false` | `true`: una revisión con `session: shared`, o sin sesión, es un error en vez de un warning, como ya lo es con `risk: high` |
| `exempt_paths` | `[]` | globs de archivos fuera de `.atipspec/` que una rama puede cambiar sin que los cubra ninguna entrega, como `["docs/**", "*.md"]`: `**` cruza directorios, `*` y `?` no. `merge-check` los lee del `config.yaml` de la rama de destino (la revisión `--base`), nunca de la rama que juzga, así que una rama no puede eximir sus propios cambios, y avisa en una rama que los cambia. Lo decide la persona. Ninguna aprobación lo hashea. Consulta [merge-check](cli.md#atipspec-merge-check) |
| `system` | sin definir | ruta a un checkout del repositorio system. `atipspec new` fija su `contract.md`, y su `glossary.md` cuando lo tiene, en el commit actual del checkout, en el `contracts.json` de la entrega guiada, y el contexto de esa entrega los lee desde ahí; las entregas antiguas leen el checkout tal como está. Consulta [varios repositorios](../teams.md#varios-repositorios) |

Solo `name` y `language` los gestiona `atipspec init`; edita el resto a
mano. `init --language en` en un proyecto existente conserva las demás
claves.

Todas las órdenes salvo `init` validan primero las policies y se detienen
con `Invalid .atipspec/config.yaml: <key> must be ...`: los booleanos son
`true` o `false`, los números son enteros positivos (`max_age_hours` admite
decimales, como `7.5`), `criteria_syntax` es `ears` o `free`, y
`exempt_paths` es una lista de globs. Una clave omitida toma su valor por
defecto.

Los valores por defecto solo se aplican donde falta una clave. Los proyectos
creados antes de 0.3.0 tienen `strict_scope: false`, `strict_criteria: false`
y `max_age_hours: 48` escritos explícitamente y los conservan; `audit` señala
los dos primeros, e `install --update` lista todas las policies que difieren
de los valores por defecto de esta versión sin editar el archivo.
`config.yaml`, salvo `exempt_paths`, forma parte de lo que hashea la
aprobación de una propuesta guiada: cámbialo cuando ninguna entrega guiada
esté entre su propuesta y su resultado, o vuelve a presentar esas propuestas.

## `.atipspec/teams.json`

Opcional, escrito a mano: las refs que lee el tablero del equipo, los owners
de cada capacidad, los otros repositorios desde los que se fijan contratos, la
rama de integración y la dirección del gestor de tickets. Consulta
[configuración del equipo](../teams.md#configuracion-del-equipo). La
aprobación de una propuesta guiada solo hashea los owners de su capacidad e
`integration`, así que añadir refs, repositorios o `ticket_url` no anula
ninguna aprobación.

## `.atipspec/adapter.json`

Opcional, escrito a mano: el adaptador de proceso al que llama `atipspec run`,
como `{"schema": 1, "name": ..., "command": [...], "isolated_review": false}`.
La orden es un array argv, no código de shell. La aprobación de una
propuesta guiada hashea el archivo. Consulta [el adaptador de
ejecución](execution-adapter.md).

## `.atipspec/.gitignore`

Creado por `init`; ignora `tmp/`, donde se escriben los paquetes de revisión
y donde debe ir el `Report:` JUnit de un plan, como `.atipspec/tmp/junit.xml`.
Todo lo demás bajo `.atipspec/` está pensado para incluirse en commits: el
contrato, las specs vivas, las entregas con su evidencia y sus revisiones, el
archivo.

## `.atipspec/workspace.json`

Lo escribe `atipspec workspace init`: el [workspace de
agentes](cli.md#atipspec-workspace). `approvals` dice cuándo decide una persona:

| Valor | Efecto |
| --- | --- |
| `"risk"` (por defecto) | cuando el riesgo es HIGH o CRITICAL |
| `"all"` | además, en cada tarea: una decisión antes de su primera edición o acción con efecto, que cubre la tarea entera y no un archivo. Lo que el riesgo pregunta conserva su propia decisión. Leer y analizar no preguntan |

`tdd` dice si cada criterio nuevo o cambiado necesita una prueba que se haya visto fallar antes de su código: `true`
(por defecto) o `false`. Un agente no puede editar este archivo por su cuenta, pero puede pedírtelo para
[una tarea](cli.md#atipspec-approve).

`allow_untested` dice si una persona puede aceptar que un trabajo [termine sin pruebas](../quality/tests.md#without), con un
motivo: `true` (por defecto) o `false`. Una regla también puede prohibirlo, con `"allow_untested": false`, para aquello con lo que
coincide; no puede permitirlo. Una regla así trata de cómo termina un trabajo, y por eso no admite una `action` como `deploy`.

`rules` sube el riesgo de aquello con lo que coincide. Cada una tiene un `level` y, si quieres, `path`, `action`, `factor` y `allow_untested`:

```json
{"rules": [{"path": "src/payments/**", "level": "HIGH", "allow_untested": false}]}
```

El nivel dice cuándo decide una persona:

| `level` | Cuándo |
| --- | --- |
| `HIGH` | al final: el cambio se escribe, y lo acepta con sus pruebas |
| `CRITICAL` | [antes de escribirlo](../decide/approve.md#before). También al final, cuando queda algo que decidir |
| `FORBIDDEN` | nunca: ningún cliente lo escribe |

`factor` es de qué trata un cambio, esté donde esté: `authentication`, `authorization`, `security`, `migration`, `infrastructure`, `dependencies` o `architecture`. `dependencies` es un manifiesto, y también un archivo que otros usan, [cambie en él lo que cambie](cli.md#what-a-change-alters). Una regla solo sube lo que se pide; no baja nada.

`evidence_days` dice cuánto se guardan las capturas y los informes de [lo que ninguna prueba demuestra](../quality/tests.md#kept): 90 por defecto. Una persona solo puede pedir menos, en `.atipspec/local.json`: `{"preferences": {"evidence_days": 30}}`.

Un valor, un ajuste o una regla que esta versión no conoce es un error: consulta [compatibilidad](compatibility.md). Todo esto
pertenece a la configuración del equipo: `.atipspec/local.json` no puede cambiarlo.

## `.codex/rules/atipspec.rules`

Lo escribe `atipspec connect codex` y lo retira `atipspec disconnect codex`. Sus reglas hacen que
Codex pregunte antes de `atipspec approve` y `atipspec task approve`. Las reglas son una función
experimental de Codex. El archivo está protegido como la configuración de hooks del cliente; no lo
edites. Consulta [`atipspec connect`](cli.md#atipspec-connect).

## `.claude/settings.json`

Escrito o fusionado por `init` e `install` cuando Claude Code es un cliente:
reglas `ask` para `Bash(*atipspec accept *)` y para `Edit` sobre
`.github/workflows/**`, `.gitlab-ci.yml` y `.claude/settings*.json`, y reglas
`deny` para `Edit` sobre los registros de aprobación, de evidencia, de rondas de revisión
(`review-rounds.json`) y del archivo. Todas las demás claves y entradas se
conservan. Consulta [reglas de permisos de
aprobación](../clients.md#reglas-de-permisos-de-aprobacion).

## Entorno

| Variable | Efecto |
| --- | --- |
| `NO_COLOR` | desactiva los colores en la salida de la terminal |
| `TERM=dumb` | lo mismo |
| `GITHUB_TOKEN`, `GITLAB_TOKEN` | `verify` los elimina, junto con el agente SSH y los tokens de los jobs de CI y de OIDC, de las órdenes que ejecuta |
| `CLAUDECODE`, `CODEX_SANDBOX`, `CODEX_THREAD_ID`, `COPILOT_CLI`, `CURSOR_AGENT`, `GEMINI_CLI`, `AI_AGENT` | los definen los agentes de programación; `accept` nunca registra el canal `terminal` mientras haya uno definido, ni `client-permission` mientras uno nombre a un agente distinto de Claude Code (los valores `0`, `false`, `no` y `off` se ignoran) |
| `CLAUDE_CODE_ENTRYPOINT` | lo define Claude Code; `sdk-ts` y `sdk-py` (el Agent SDK) y `sdk-cli` (`claude -p`) hacen que `accept` registre el canal `assistant` |

## Claves de versiones anteriores

`trust` pertenecía a la aceptación criptográfica que AtipSpec ya no tiene. No forma parte de la
configuración y nunca se escribe. Sin ella todo funciona con normalidad. `trust: optional` no
bloquea nada; `atipspec doctor` la indica como obsoleta. `trust: required` detiene `check`,
`accept`, `deliver`, `merge-check` y las operaciones del workspace que aceptan o integran trabajo
(`finish`, `task approve` y las acciones de integración a través de los hooks) con un mensaje de
migración; las consultas, el diagnóstico, la indexación y el contexto siguen funcionando. Revisa el
cambio con tu equipo y borra tú la línea: AtipSpec nunca la modifica y nada la sustituye.
