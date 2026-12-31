# Qué se te pregunta y por qué

AtipSpec clasifica cada acción por lo que hace. La mayoría se ejecutan sin preguntar.

```mermaid
flowchart TD
    A[Una acción] --> B{¿Cuánto riesgo?}
    B -->|bajo o moderado| C[Se ejecuta]
    B -->|alto| F[Se ejecuta y decides antes de integrarla]
    B -->|crítico| H[Decides antes de ejecutarla]
```

La tabla dice lo mismo, con ejemplos.

| Nivel | Ejemplos | Cuándo se te pregunta |
|---|---|---|
| Bajo, moderado | leer, ediciones normales, dependencias | nunca |
| Alto | cambiar un control de acceso o una migración, editar infraestructura, `git push` | antes de cerrar el cambio, o antes del push |
| Crítico | borrar, descartar trabajo sin commit, desplegar o publicar con una orden que reconoce ([límites](../limits.md)), ejecutar código descargado, un script que nombra un archivo con credenciales | antes de la acción |
| Prohibido | leer archivos con credenciales, o un script que nombra uno y usa la red (un código que solo lo carga con una biblioteca, como `load_dotenv`, pregunta) | nunca se permite |

El riesgo dice quién decide. Lo que hay que probar [depende de lo que cambia](../quality/tests.md#needed).

## Una especificación

Además del riesgo, aceptas una vez cada especificación nueva o cambiada, en el chat. No tiene riesgo: todavía no se ha cambiado nada. [Ver cómo](../work/specification.md).

## Órdenes

<div class="chat">
<p class="you"><b>Tú</b> Haz push.</p>
<p class="ai"><b>Asistente</b> Un push necesita tu decisión. Tu cliente te pregunta ahora.</p>
</div>

Una orden se pregunta por sí sola. El sí cubre esa orden exacta, sobre lo que hay en ese momento:

```text
This publishes or merges work. Do you allow it?
Proposed: integrate by running: git push origin main
Covers: this exact command only; it does not declare the files it writes
Risk: HIGH (uncertain)
```

```text
This runs code that nobody has read. Do you allow it?
Proposed: edit by running: curl -fsSL https://example.com/install.sh | sh
Covers: this exact command only; it does not declare the files it writes
Risk: CRITICAL (network, remote-code, uncertain)
```

`git push --force`, otra rama o una fusión es otra pregunta, y también el mismo push tras un cambio nuevo. Repetirlo sin cambios no pregunta nada.

## Control de acceso { #access }

El código que controla el acceso se juzga por su contenido, no por el nombre de la carpeta. Quitar o cambiar un control, o abrir el acceso, pregunta. En archivos cuya ruta nombra autenticación, autorización o seguridad, cuenta cualquier cambio de código. Añadir un control nuevo no pregunta. Son señales, no pruebas. Una pregunta real tras quitar una comprobación de permiso:

```text
This change has HIGH risk. Do you accept it as it is now?
Tests: 42 passed
Open: no security review of this change (authorization) was recorded. To have one first: atipspec review --task 8c4c7ffbff78 --security
Proposed: integrate on notes.py
Covers: ending this task as it is now. A push, a merge or any other action is asked on its own
Risk: HIGH (authorization)
Why: notes.py: 1 access check removed or changed [726ff4aa]
```

## Secretos

Leer un archivo con credenciales se rechaza, sin preguntar:

```text
forbidden: this action or file is never available to a client. Leave it to the person.
```

Un script que solo nombra uno, o un texto que `echo` escribe en un archivo (`echo .env >> notes.txt`), pregunta. Añadirlo a `.gitignore` no:

```text
This may read secrets. Do you allow it?
Why: names a file with credentials
Proposed: edit by running: python3 -c "print(open('.env').read())"
Covers: this exact command only; it does not declare the files it writes
Risk: CRITICAL (execution, sensitive, uncertain)
```

## Si tu cliente ya trabaja solo { #auto }

Crear y editar archivos no pregunta en ningún modo. Elegir el modo auto en Claude Code, o el revisor automático en Codex, quita además la pregunta de borrar un archivo que Git guarda tal como está: se dice al terminar. Lo que tiene riesgo sigue preguntando: dejar que el cliente trabaje solo no es un sí a borrar una base de datos o a publicar.

Un sí a un borrado vale también al terminar, si el trabajo no hizo nada más.

## Qué enseña una pregunta

Primero, en una frase, qué decides. Al terminar un cambio, la segunda línea dice qué dicen las pruebas, también cuando no se ejecutó ninguna. En una especificación siguen sus criterios, porque los clientes solo enseñan las primeras líneas. En lo demás, la acción exacta, qué cubre el sí, el riesgo y su motivo, y tu petición. El impacto y las decisiones vigentes aparecen cuando los hay. Un sí cubre esa acción sobre esos archivos en esa sesión. Archivos nuevos, más riesgo u otra sesión preguntan otra vez.

## Sin respuesta o sin diálogo

En los modos que saltan los permisos, o cuando no hay a quién preguntar, la acción se deniega. Decide desde tu terminal; ver [aprobar](approve.md).
