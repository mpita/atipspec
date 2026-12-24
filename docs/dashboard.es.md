# Tablero

Mira qué te espera sin leer un registro. Es local y de solo lectura.

## Abrirlo

```bash
atipspec monitor --web --open
```

La dirección que imprime lleva un token nuevo en cada arranque. Solo sirve a tu máquina (127.0.0.1). Deja ese terminal abierto. Si el puerto está ocupado (`address already in use`), elige otro:

```bash
atipspec monitor --web --port 8790
```

Sin navegador:

```bash
atipspec monitor
```

## Leerlo

Primero, lo que te espera, con la orden que lo responde. Después una columna por etapa: Specification, Implementation, Review, Validation, Done. Abre una tarjeta para ver sus criterios, pruebas, revisiones, lo no verificado y, aparte, lo que aceptó una persona.

## Solo muestra lo registrado

No decide, ejecuta ni edita nada, ni comprueba si los archivos cambiaron. En un clon nuevo, ejecuta antes `atipspec index`. Las vistas técnicas están en Advanced.

## En el terminal

```bash
atipspec tasks
atipspec task show
```

```text
  TASK         STATUS                RISK      CLIENT  TURNS  OBJECTIVE
✔ 50a24008feea completed             LOW       claude      1  Change the title of the readme
‖ 7fa46d70577b interrupted           LOW       claude      2  Let people search their notes
```
