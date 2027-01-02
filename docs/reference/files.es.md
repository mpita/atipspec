# Qué guarda cada archivo

Todo está en tu proyecto. Esto es el trabajo diario; la [entrega guiada tiene más](layout.md).

```mermaid
flowchart LR
    subgraph G["En Git"]
      S[".atipspec/specs/<br>qué hace el producto"]
      W[".atipspec/workspace.json<br>ajustes del equipo"]
    end
    subgraph L["Solo en tu máquina"]
      DB[".atipspec/state.db<br>tareas, aprobaciones"]
      IX[".atipspec/index.db<br>mapa del código"]
    end
    S --> IX
```

Las especificaciones y los ajustes van a Git; las tareas y el mapa del código se quedan en tu máquina.

| Ruta | Guarda | Git |
|---|---|---|
| `.atipspec/specs/` | una página por capacidad | sí |
| `.atipspec/decisions/` | [lo que se decidió](artifacts.md#decisions), una página por cada cosa | sí |
| `.atipspec/drafts/` | lo que se propone y aún no has aceptado: especificaciones y, en `decisions/`, lo que se decide | no |
| `.atipspec/memory/` | decisiones y contratos que registres con `atipspec workspace remember` | sí |
| `.atipspec/workspace.json` | repositorios, reglas, `approvals`, `tdd` | sí |
| `.atipspec/local.json` | dónde están tus repositorios | no |
| `.atipspec/state.db`, `.atipspec/state/` | tareas, peticiones, aprobaciones, puntos de control, evidencias | no |
| `.atipspec/state/copies/` | copias de tus tareas, hechas antes de que una actualización cambie su forma | no |
| `.atipspec/index.db` | el mapa del código, reconstruible | no |
| `.atipspec/tmp/` | informes de pruebas y paquetes de revisión | no |
| `CLAUDE.md`, `AGENTS.md` | un bloque corto | sí |
| `.claude/`, `.codex/`, `.agents/` | hooks, la skill y las reglas del cliente | sí |

## Reconstruir o borrar

`index.db` solo contiene lo que se puede volver a leer: AtipSpec lo actualiza solo, y puedes borrarlo en cualquier momento. Borrar `state.db` o `state/` pierde tus tareas y aprobaciones. Una actualización que cambia `state.db` [hace antes una copia](compatibility.md#copies).

## Qué guarda cada tarea

Cómo estaba tu proyecto cuando empezó, para decir después qué cambió: unos 120 bytes por cada archivo, unos 50 por cada especificación y 12 más por cada enlace `Code` que tenga. No copia tus especificaciones, porque las tiene el commit en el que empezó. Donde todavía no hay ningún commit, las copia: haz el primero antes de escribir muchas.
