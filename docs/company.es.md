# AtipSpec en una empresa

AtipSpec trabaja en la máquina de quien desarrolla y en Git. Encaja junto a las herramientas, los pipelines y las políticas que ya tienes, y no sustituye a ninguno.

## Quién responde de qué

| AtipSpec garantiza | AtipSpec facilita | La empresa decide |
|---|---|---|
| Lo acordado está escrito junto al código | Tu pipeline lo comprueba con **tus** resultados de pruebas | Quién es cada persona: identidad, inicio de sesión único |
| El sí de una persona nunca cuenta como una prueba que pasó | Reglas de riesgo por ruta, compartidas en Git | Quién puede hacer merge, desplegar y publicar |
| Pregunta antes de las acciones peligrosas que reconoce | Registros en JSON con una forma estable | Ramas protegidas y revisiones obligatorias |
| Funciona sin red, sin servidor y sin telemetría | Una orden para actualizar, una versión para todos | Análisis de seguridad y aislamiento |
| Dice lo que no sabe | Irse: `disconnect` quita solo lo que escribió | Conservación, auditoría y cumplimiento |
| | | El proveedor de IA y sus condiciones |

No es una frontera de seguridad, y un registro local no demuestra quién hizo algo. Lee [qué no garantiza](limits.md).

## Comprobar los criterios acordados en tu pipeline { #ci }

Las especificaciones están en el repositorio, así que cualquier pipeline puede comprobarlas. Ejecuta tus pruebas como siempre, escribe un informe JUnit y después:

```bash
atipspec verify --report .atipspec/tmp/junit.xml
```

```text
partial  4 of 5 criteria proven by 1 reports, in 2 specifications
Not proven (1)
  - .atipspec/specs/loans.md AC-002 NOT_RUN: tests/test_loans.py::test_no_days
For a person to check (1)
  - .atipspec/specs/loans.md AC-006: the list is easy to read on a phone
```

No ejecuta ninguna de tus órdenes, no necesita credenciales y no lee nada de la máquina donde se hizo el trabajo. Los mismos archivos dan la misma respuesta.

| Código de salida | Significado |
|---|---|
| 0 | Todos los criterios con una prueba están demostrados. Los que solo comprueba una persona se listan, nunca cuentan como superados |
| 1 | Falló una prueba |
| 2 | Algo no está demostrado: un resultado que falta, omitido, antiguo, roto o ambiguo, un criterio sin prueba, o algo que no se pudo mirar, como un documento OpenAPI en YAML sin PyYAML. El texto dice cuál |

Tú eliges qué detiene una entrega: usa el código de salida, o lee `criteria.summary` de `--json`. Este deja pasar un criterio cuya prueba no se ejecutó, y se detiene con cualquier otra cosa:

```bash
atipspec verify --report .atipspec/tmp/junit.xml --json > criteria.json
```

```bash
jq -e '.result != "failed" and (.criteria.summary | .GONE + .NO_TEST + .AMBIGUOUS + .SKIPPED + .ABSENT + .unreadable + .unusable_reports + .absent_repositories == 0)' criteria.json
```

Los pasos para GitHub Actions; en cualquier otro pipeline, las mismas dos órdenes:

```yaml
- run: python -m pytest --junitxml .atipspec/tmp/junit.xml
- run: pipx run atipspec==1.0.0 verify --report .atipspec/tmp/junit.xml
  if: always()
```

Ejecútalo donde la rama no pueda cambiarlo, y exígelo en las reglas de tu repositorio. Lo que necesita de cada informe está en la [referencia](reference/cli.md#criteria).

## Reglas para todos { #rules }

Ponlas en `.atipspec/workspace.json` o, con varios repositorios, en el repositorio de conocimiento. Nadie puede cambiarlas solo en su máquina: `local.json` no las contiene.

```json
{
  "allow_untested": false,
  "rules": [
    {"path": "src/payments/**", "level": "HIGH"},
    {"path": "infra/**", "level": "CRITICAL"}
  ]
}
```

`HIGH` pregunta al final, con las pruebas; `CRITICAL` pregunta [antes de escribirlo](decide/approve.md#before), y al final solo cuando queda algo que decidir. Lo que vale con cada cliente está en [límites](limits.md#before).

`allow_untested: false` dice que ningún trabajo termina sin pruebas, lo acepte quien lo acepte. En una regla vale solo para aquello con lo que coincide la regla. Ver [configuración](reference/configuration.md#atipspecworkspacejson).

## Guardar los registros que necesitas { #records }

Las tareas, las decisiones y las evidencias se quedan en cada máquina. Si tu proceso las necesita, cópialas donde guardas los registros:

```bash
atipspec tasks --json
atipspec task show TASK_ID --json
atipspec approvals --json
```

Dicen qué se pidió, qué se comprobó, qué aceptó una persona sin comprobación y por qué, y qué versión hizo cada registro. No demuestran la identidad: eso lo hacen tu repositorio y tu pipeline. La forma de estas salidas es [estable dentro de una versión mayor](reference/compatibility.md).

## Ajustes que gestiona tu empresa { #managed }

Si tu empresa solo deja ejecutar sus propios hooks (`allowManagedHooksOnly` en Claude Code), los de AtipSpec no actúan e `init` no puede verlo. Dice `not seen acting yet` (aún no se les ha visto actuar) hasta que el cliente comunica algo; `atipspec doctor` también lo dice. Instalar los hooks para todos desde ajustes gestionados no está admitido en esta versión: en una carpeta sin AtipSpec rechazarían todas las acciones.

## Versiones

Instala una sola versión para el equipo. Un proyecto dice cuál escribió sus archivos, y el asistente te avisa cuando la tuya es anterior o posterior. Ver [actualizar](getting-started/installation.md#actualizar).
