# Compatibilidad

Desde la 1.0.0, AtipSpec sigue el [versionado semántico](https://semver.org).

## Qué se mantiene dentro de 1.x

- **Lo que escribes tú:** las especificaciones, `.atipspec/decisions/`, `.atipspec/memory/`, `workspace.json`, `local.json` y las entregas guiadas. Una versión posterior lo lee todo.
- **Las órdenes y opciones** de la [referencia del CLI](cli.md), y sus códigos de salida. El texto que imprimen puede cambiar: los scripts usan `--json`.
- **Los campos de estas salidas JSON:** `verify`, `finish`, `task show`, `tasks`, `approvals`, `doctor` y `status --format json`. Pueden aparecer campos nuevos.
- **Lo que pasó en tu máquina:** las tareas, las decisiones, los puntos de control y las evidencias siguen ahí tras una actualización.

## Qué puede cambiar

El índice, los archivos internos de `.atipspec/state/` y `.atipspec/tmp/`, los textos y los nombres de las comprobaciones internas, las señales que encuentran un riesgo, y los hooks, bloques y skills que `init` escribe y actualiza.

## Compañeros con versiones distintas

Un proyecto funciona con varias versiones 1.x a la vez. Lo que escribió una posterior nunca lo deshace una anterior. Si un archivo usa algo que tu versión no conoce, AtipSpec se detiene y lo dice, porque seguir podría ser seguir sin una regla:

```text
AtipSpec: error: .atipspec/workspace.json: The setting future is not known here: it may be of a later AtipSpec than this one (1.0.1). If a teammate uses it, update yours: uv tool install --upgrade atipspec. If not, correct it. Nothing runs until then
```

[Lo que se decidió](artifacts.md#decisions) es una página de texto que la 1.0 también lee. Allí se le da al asistente como decidido, lo escribiera quien lo escribiera, y el asistente puede cambiarlo sin preguntar a nadie: la 1.1 dice entonces que no consta ningún sí a ese texto. Lo que espera en `.atipspec/drafts/` nunca está en Git, así que no le llega a ningún compañero.

En una misma máquina, usa una sola versión: dos que lean los archivos de forma distinta vuelven a leer el proyecto entero cada vez que trabaja la otra.

## Tus tareas cuando cambia el programa { #copies }

Si una versión guarda tus tareas de otra forma, primero hace una copia en `.atipspec/state/copies/`, la comprueba y actualiza las tareas en un solo paso. Si se interrumpe a medias, o no hay sitio para la copia, no cambia nada.

Para ver las copias, o reponer una:

```bash
atipspec workspace restore
atipspec workspace restore 20270110T091500-before-update-3f2a1b.db
```

Solo una persona repone una, en su terminal. También se copia lo que había. Para volver a una versión anterior, repón la copia e instala esa versión antes de abrir tu asistente.

Una tarea que empezó con una versión 1.x puede terminar con otra, anterior o posterior. Solo se pierde un aviso cuando la 1.0 termina una tarea que empezó la 1.1: que el código de una especificación cambió y su página no. Ese aviso nunca detuvo una tarea. Y si el [cambio de algo decidido](artifacts.md#decisions) espera tu sí, la 1.0 lo toma por una especificación sin terminar: pregunta si el trabajo va aparte de `.atipspec/specs/NAME.md`, un archivo que no existe. Di que sí: el borrador se queda como estaba, para cuando vuelvas.

## Versiones anteriores

Los proyectos de la 0.3.1 funcionan: ejecuta `atipspec install --update` en uno guiado. Los proyectos de las versiones candidatas de la 0.5.0 y la 1.0.0 funcionan: ejecuta `atipspec init`. Las compilaciones de desarrollo que nunca se publicaron no se leen; si una dejó un índice, se conserva en `.atipspec/tmp/`.
