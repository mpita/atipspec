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

Primero, lo que te espera, con la orden que lo responde. Después una columna por etapa: Specification, Implementation, Review, Validation, Done. Cada tarea tiene un nombre: el título de la especificación que escribe o la primera frase de tu petición. Abre una tarjeta para leer qué se pidió, qué asistente trabaja en ella, qué está hecho, qué queda, sus riesgos y cada criterio: verificado por una prueba, comprobado por una persona o sin verificar. Los identificadores, las comprobaciones y las órdenes están en Technical details.

Para poner otro nombre a una tarea:

```bash
atipspec title "Clientes prioritarios"
```

## Solo muestra lo registrado

No decide, ejecuta ni edita nada, ni comprueba si los archivos cambiaron. En un clon nuevo, ejecuta antes `atipspec index`. Las vistas técnicas están en Advanced.

## En el terminal

```bash
atipspec tasks
atipspec task show
```

```text
  TASK         STATUS                RISK      CLIENT  TURNS  TITLE
✔ 50a24008feea completed             LOW       claude      1  Change the title of the readme
‖ 7fa46d70577b interrupted           LOW       claude      2  Let people search their notes
```
