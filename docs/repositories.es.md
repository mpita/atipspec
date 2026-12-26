# Equipos y varios repositorios

Lo que comparte el equipo viaja por Git. Lo que corre en tu máquina se queda en ella.

## Qué subir a Git

`.atipspec/` (lo ignorado ya está excluido), las carpetas de los clientes, `CLAUDE.md` y `AGENTS.md`. Ver [archivos](reference/files.md). Un compañero ejecuta `atipspec init` en su clon. Sus aprobaciones son suyas.

Tras una actualización, una persona ejecuta `atipspec init` y hace commit de los cambios: cualquier clon da el mismo resultado. Lo que escribió una versión posterior, una anterior lo deja como está.

Si una orden cambia `workspace.json`, el siguiente `finish` te pregunta. Lo que trae en él un commit de un compañero u otra rama no pregunta.

## Varios repositorios

Ejecuta `atipspec init` en la carpeta común y registra cada uno. El repositorio de conocimiento va primero:

```bash
atipspec workspace register project-context project-context --knowledge
atipspec workspace register identity-service identity-service --team backend
atipspec workspace register frontend frontend --depends identity-service
atipspec sync
atipspec impact repo:identity-service
```

También se puede registrar aparte una carpeta de un repositorio: lo que cambia ahí un compañero se sabe por la historia del repositorio entero. Un worktree creado con `git worktree add` funciona como cualquier otro clon, con sus propias tareas. Un repositorio sin clonar sigue visible como ausente. Para compartir la configuración cuando la raíz no está en Git, ver `atipspec workspace share` en la [referencia](reference/cli.md#atipspec-workspace).

## Contratos entre repositorios

Cuando una especificación cambia un contrato, la pregunta nombra los demás repositorios que lo usan. Cada uno se cambia por separado, con el contrato como frontera.

## Proteger la integración

Las comprobaciones locales no son una barrera de merge. Usa ramas protegidas, revisiones obligatorias y CI. Tu pipeline puede [comprobar los criterios acordados](company.md#ci) con sus propios resultados de pruebas. La entrega guiada tiene además `merge-check`: ver [equipos y escala](teams.md).
