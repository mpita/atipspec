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

Puede haber varios abiertos a la vez en el mismo navegador, cada uno con su puerto.

Sin navegador:

```bash
atipspec monitor
```

## Leerlo

Primero, lo que te espera: qué decides y dónde contestas. Solo está ahí cuando ya se te ha preguntado, y se va en cuanto contestas. Una orden aparece solo cuando el terminal es la única vía. Después, una columna por fase: Especificación, Implementación, Revisión, Validación y Finalizado. Cada tarjeta dice a quién se espera: «Revisa la propuesta de especificación», «Escribe el código», «Lo mira tu asistente». Un riesgo alto es un aviso solo mientras alguien tiene que decidir; después se queda en la página de la tarea y en Avanzado. Una tarea que terminó con algo sin comprobar, aceptado sin que nadie lo mirara, o mirado antes del último cambio, lo dice, y no sale como verificada del todo. Una acción que solo espera un permiso, como subir, está en lo que te espera y no entre el trabajo.

Cada tarea tiene un nombre: el título de la especificación nueva que escribe, o lo que pediste. Un «sí» o un «adelante» nunca da nombre a una tarea, y lo que acordaste antes en el chat va con ella. Abre una tarjeta para leer qué se pidió, qué asistente trabaja en ella, qué está hecho, qué queda, sus riesgos y cada criterio que añadió o cambió: demostrado por una prueba, comprobado por el asistente, aceptado o comprobado por una persona, o sin comprobar. Los que ya estaban en la página van aparte. Los identificadores, las comprobaciones y las órdenes están en Detalles técnicos.

Habla el idioma en el que escribes: español, inglés o portugués. Solo se guarda cuál es, nunca tu texto. Las vistas de Avanzado están en inglés.

Para poner otro nombre a una tarea:

```bash
atipspec title "Clientes prioritarios"
```

## Solo muestra lo registrado

No decide, ejecuta ni edita nada, ni comprueba si los archivos cambiaron. En un clon nuevo, ejecuta antes `atipspec index`. Las vistas técnicas están en Advanced.

El explorador de conocimiento (Knowledge explorer) dibuja como máximo 40 cosas alrededor de la que eliges, y dice cuántas hay. Las decisiones, reglas y requisitos se quedan antes que los archivos y los símbolos, y lo cercano antes que lo lejano. Una línea continua está confirmada: alguien la declaró, o se leyó así en el proyecto. Una discontinua se infiere por un nombre o un patrón. Una de puntos es desconocida: el índice no tiene uno de sus extremos.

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
