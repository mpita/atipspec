# Privacidad

AtipSpec se ejecuta en tu máquina. No tiene servicio propio, no llama a ningún modelo y no necesita clave de API.

## Qué se queda en local

Las tareas, lo que escribiste como petición, las aprobaciones, los puntos de control y las evidencias viven en `.atipspec/`, en archivos que Git ignora y solo tú puedes leer. Cada petición se guarda entera, hasta 12.000 caracteres, para que no se pierda nada de lo que pediste cuando sigue otra sesión u otro asistente. Antes se ocultan los secretos habituales que contenga. No confíes en ello para todo secreto: una contraseña escrita en una frase (`la contraseña es …`) no se reconoce, se guarda con tu petición y llega a quien reanude la tarea. No la escribas en el chat.

Tus clientes guardan cada sesión en un archivo suyo, y AtipSpec lee un poco de él, en tu máquina. En Claude Code, quién envió cada uno de los últimos mensajes, para saber que un sí es tuyo. En Codex, si la sesión es de una persona y quién contesta sus preguntas. No guarda nada de ese archivo. Cuando termina una respuesta, su cliente envía el último mensaje al hook: AtipSpec mira si te enseñó lo que decides y cómo acaba, y no lo guarda.

Cuando decides, las palabras de tu respuesta se guardan con la decisión. Las capturas y los informes que muestran [lo que ninguna prueba demuestra](quality/tests.md#kept) también se copian ahí, durante 90 días.

## Qué subes a Git

Las especificaciones, los ajustes del equipo y el conocimiento de `.atipspec/` son para Git. Revísalos como cualquier archivo. Ver [archivos](reference/files.md).

## Qué sale de tu máquina

AtipSpec no envía nada. Tu asistente envía lo que lee a su proveedor, bajo las condiciones de ese proveedor. AtipSpec no lo cambia.

## Tablero

Escucha solo en 127.0.0.1 y exige el token que imprime.

## Esta web

Sin analítica ni cookies propias. Las páginas con diagramas cargan la librería de dibujo, Mermaid, desde unpkg.com, y la cabecera lee los contadores públicos del repositorio en GitHub.
