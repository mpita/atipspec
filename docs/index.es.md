---
hide:
  - navigation
  - toc
---

<div class="hero" markdown>

# Habla con tu asistente de código

<p class="lead">AtipSpec te pide el sí en los pasos arriesgados y no da una funcionalidad por hecha sin pruebas y revisión. Trabaja junto a Claude Code y Codex, se ejecuta en tu máquina y no llama a ningún modelo propio.</p>

[Empezar](getting-started/installation.md){ .md-button .md-button--primary }
[Qué no garantiza](limits.md){ .md-button }

</div>

<div class="chat">
<p class="you"><b>Tú</b> Que la gente pueda buscar en sus notas.</p>
<p class="ai"><b>Asistente</b> He escrito una especificación de una página. Léela antes de que programe.</p>
<p class="tool"><b>AtipSpec pregunta</b> ¿Aceptas la especificación antes del código? + una búsqueda devuelve las notas que contienen el texto; + una búsqueda vacía no devuelve nada; fuera de alcance: errores de escritura.</p>
<p class="you"><b>Tú</b> Sí.</p>
<p class="ai"><b>Asistente</b> Listo. Las pruebas han fallado primero y ahora pasan, y otro agente ha revisado el cambio.</p>
</div>

<p class="chat-note">Ejemplo resumido y traducido. AtipSpec muestra su pregunta en inglés.</p>

## Qué cambia para ti

<div class="grid cards" markdown>

- **Lo pequeño se hace sin más**

    Corregir un texto o renombrar algo no pide permiso ni especificación.

- **Una funcionalidad se acuerda una vez**

    Lees una página corta antes de que se escriba código y dices que sí.

- **El riesgo se detiene y pregunta**

    Borrar, hacer push o desplegar con una orden que reconoce te pregunta antes. Debilitar un control de acceso se decide antes de cerrar el cambio. Lo que esconde un script no lo ve.

- **El trabajo sobrevive al chat**

    Haz una pausa, cierra la sesión o sigue en el otro asistente.

</div>

## Una funcionalidad de principio a fin

```mermaid
flowchart TD
    A([Pides]) --> B[Especificación]
    B -->|aceptas| C[Primero la prueba, luego el código]
    C --> D[Revisión de otro agente]
    D --> E([Listo])
```

Pides y aceptas la especificación; después van la prueba, el código, la revisión de otro agente y el final.

Siguiente: [instálalo una vez](getting-started/installation.md) y [haz un primer cambio](getting-started/quick-start.md).
