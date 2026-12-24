# Especificaciones vivas

Una página por capacidad, junto al código y cambiada con él.

## Una capacidad, una página

Cambiar una funcionalidad edita su página en la misma tarea. Git guarda las versiones antiguas; el asistente lee solo la actual.

## Cuando se queda atrás

Si un criterio pierde su prueba o su código, el resumen final lo dice y el asistente propone actualizar la página o retirarla:

```text
Specs       search.md: AC-002 lost tests/test_search.py::Search::test_empty: update it or retire it (status: retired)
```

Si el código nombrado cambió y la página no, solo pide comprobarla. Son avisos, y detectan enlaces rotos, no significados.

## Retirar

Una página con `status: retired` ya no se entrega al asistente. Nada borra una sin preguntarte. Para listar las páginas cuyos enlaces no llevan a nada:

```bash
atipspec workspace status
```

## Páginas que ya existían

Una página que ya estaba en Git, o que llegó con commits de un compañero, no pregunta nada hasta que se cambia aquí, y entonces solo por ese cambio.
