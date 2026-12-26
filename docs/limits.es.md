# Qué no garantiza

AtipSpec evita accidentes y deja registro. **No es una frontera de seguridad.** Para eso usa el sandbox del cliente, un contenedor, ramas protegidas y CI.

## Ve lo que el cliente le envía

Solo las llamadas de herramientas que llegan a sus hooks. Un cliente sin hooks, o con ellos apagados, no se vigila. Las órdenes se leen, no se aíslan.

## Secretos por caminos indirectos

Leer por su nombre un archivo de credenciales se rechaza. Un script que nombra uno te pregunta y, si aceptas, puede leerlo; se rechaza cuando el mismo código además usa la red. Esto no se ve: `grep -r PASSWORD .`, `tar czf - .`, `docker compose config`, una biblioteca que carga `.env` sola, o un nombre montado a trozos. `init` añade además reglas en `.claude/settings.json` para que las herramientas de Claude Code no lean `.env`, `.env.local`, `.env.development`, `.env.production`, `.env.test`, `.envrc`, `.netrc`, `.npmrc`, `.pypirc`, `~/.aws`, `~/.gnupg`, `~/.git-credentials`, `~/.kube/config` ni `~/.docker/config.json`. Los hooks rechazan también `~/.ssh` y otros archivos `.env.*`, como `.env.staging` (las plantillas como `.env.example` se pueden leer). Para Codex no se escriben reglas así; sus hooks rechazan los mismos archivos. `atipspec disconnect claude` quita solo las reglas que añadió AtipSpec, e `init` no repone en ese clon una que hayas borrado.

## Herramientas que no están en la lista

Muchas órdenes se ejecutan sin preguntar. Algunas:

- Publican o despliegan: `mvn deploy`, `gradle publish`, `gem push`, `yarn npm publish`, `docker compose push`, `npm unpublish`, `argocd app sync`.
- Cambian, borran o envían algo a otro sitio: `aws ec2 terminate-instances`, `gh api -X DELETE`, `redis-cli FLUSHALL`, `rclone copy`, `psql < archivo.sql`, `mail` y `ssh` a otra máquina, salvo que su línea nombre algo grave, como `rm`.
- Paran cosas aquí: `kill`, `reboot`.
- Imprimen un secreto: `gh auth token`, `kubectl get secret -o yaml`, `cat ~/.config/gh/hosts.yml`.

## Un script oculta sus pasos

`bash deploy.sh`, `npm exec` o `pip install` de una dirección hacen lo que hagan. También: una orden codificada o construida en la misma línea, y el trabajo perdido sin borrar (`mv`, `truncate`, `: > archivo`). Git lo muestra si estaba en un commit.

## Carpetas de compilación

Borrar `dist`, `build`, `out`, `target` y parecidas que Git ignora solo pregunta si dentro algo parece de una persona: una base de datos, un documento, una clave. Las imágenes o los JSON escritos a mano se borran sin preguntar.

## Órdenes que siguen en marcha

Lo que cambia mientras una orden todavía puede escribir no es el punto de partida de nadie, en ninguna sesión ni cliente: va a una tarea o al siguiente `finish`. Vale para una en segundo plano (`&`, `nohup`, `docker … -d`, o que dejó ahí tu cliente) y para una cuyo final nadie comunicó. La que sigue en segundo plano se vigila hasta que pasa un día sin señales de su sesión; la que no comunicó su final se olvida al terminar la respuesta, si no cambió nada. Dos cosas no se ven: un programa que deja otro en marcha sin decirlo en su línea, y lo que cambias a mano sin tarea abierta ni nada en marcha, que es donde empieza el siguiente trabajo.

Lo que cambies tú o cambie un programa con una tarea abierta se nombra y no se pregunta, salvo que borre un archivo, debilite una prueba o cambie algo que siempre necesita a una persona, como el acceso o la infraestructura. Un sí a un push o a otra orden vale aunque un servidor o tú escribáis archivos antes de que se ejecute, si el commit y la rama son los mismos; cualquier otra cosa que el asistente ejecute o edite antes lo retira.

## Quién lo hizo no se demuestra

El asistente dice que revisó otro agente; AtipSpec comprueba qué contenido, no quién. Una aprobación es un registro, no una firma: un hook o una función del cliente puede contestar el diálogo, y AtipSpec no lo distingue. La comprobación del terminal es una barrera, no una garantía: un proceso suelto de su cliente, por ejemplo en su propio `tmux`, parece tuyo. Una orden que esconde `approve` a propósito (`app?ove`, `${X#x}`, un texto codificado, un script escrito en una llamada y ejecutado en otra) no se reconoce. Un informe de pruebas no demuestra quién las ejecutó, ni que sus pruebas traten de lo que cambió: fuera de una especificación basta cualquier informe cuyas pruebas pasaron. Tampoco dice en qué rama se ejecutaron.

## Pruebas en otros lenguajes

Solo Python, JavaScript y TypeScript se leen prueba a prueba. En Go, Java, Kotlin, C#, PHP, Ruby y Rust se comparan líneas: no se ve que se dejen pruebas fuera por su grupo (`@Tag`, `[Trait]`, `#[Group]`), ni lo que espera `#[should_panic]`, y unir varias pruebas en una tabla pregunta.

## Sin demostrar en el uso diario

Esta versión se probó con sesiones de cliente simuladas. Una candidata anterior se usó una vez con Claude Code y Codex reales; esta no se ha validado con ellos en el trabajo de cada día. Aprobar en el chat desde Codex se apoya en sus reglas, una función experimental, y en un ajuste que Codex escribe en el archivo de la sesión, con un formato que puede cambiar: si AtipSpec no puede leerlo, decides en tu terminal.

## Cuando una respuesta termina sin comprobar

AtipSpec pide una vez al asistente que compruebe lo que cambió, y solo te avisa si no lo hizo. Se apoya en cómo continúa una respuesta cada cliente, y en esta versión no lo hemos probado con los reales. Si el asistente termina con una pregunta para ti, no se dice nada.

## Señales, no análisis

La detección de acceso, secretos y entradas externas usa listas cortas de señales. Detecta enlaces rotos entre especificación y código; no un texto equivocado. La línea que dice qué le falta a una funcionalidad busca archivos nuevos y nombres nuevos de funciones o clases: no nota una escrita dentro de una función que ya estaba.

## Entre clones y máquinas

Una funcionalidad dejada a medias aquí y terminada por otra persona en su clon puede seguir pareciendo a medias aquí. La coordinación es por máquina; el equipo comparte por Git. Un commit es de un compañero cuando está en una rama de un remoto de Git y no se hizo aquí. Tu propia pull request, integrada allí con squash o rebase, vuelve como uno de los suyos. Los que llegan de otro modo (`git cherry-pick`, `git merge --squash`, un pull desde una carpeta o una dirección suelta, `gh pr checkout`) cuentan como tuyos, y pregunta. También pregunta cuando una fusión junta tu cambio y el suyo en la misma prueba o comprobación. Ese historial es local: un script o un proceso en segundo plano que lo falsifique puede hacer pasar una prueba debilitada por el cambio de un compañero, o saltarse el acuerdo de una especificación. La integración en ramas protegidas depende de las reglas del repositorio.

## Encender el sandbox { #sandbox }

Un sandbox limita dónde pueden escribir las órdenes y qué alcanzan por red. AtipSpec no lo enciende. No hemos probado todos los flujos de AtipSpec dentro de uno.

**Claude Code.** Escribe `/sandbox` y elige un modo, o pon esto en tus ajustes. Funciona en macOS, Linux y WSL2 (en Linux requiere `bubblewrap` y `socat`):

```json
{
  "sandbox": {
    "enabled": true,
    "allowUnsandboxedCommands": false
  }
}
```

Las órdenes aún pueden leer casi todos los archivos; niega más con `sandbox.credentials`. Su [documentación](https://code.claude.com/docs/en/sandboxing) dice que tampoco es una frontera de seguridad y recomienda un contenedor o una máquina virtual para aislar Claude Code.

**Codex.** `workspace-write` limita las ediciones al espacio de trabajo y deja la red apagada por defecto. Ponlo en `config.toml` o usa `--sandbox workspace-write`:

```toml
sandbox_mode = "workspace-write"
approval_policy = "on-request"
```

Ver las páginas de [sandbox](https://learn.chatgpt.com/docs/sandboxing) y [aprobaciones](https://learn.chatgpt.com/docs/agent-approvals-security).
