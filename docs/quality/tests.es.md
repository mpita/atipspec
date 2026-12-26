# Pruebas

El asistente demuestra cada criterio con una prueba.

## Cuándo hace falta una prueba { #needed }

Lo que se comprueba depende de lo que cambia. Quién decide depende del riesgo. Más riesgo nunca quita una comprobación.

| Qué cambia | Qué hay que demostrar | Quién decide |
|---|---|---|
| Texto y estilo | nada | nadie |
| Código que nada más usa, sin otro riesgo | nada; el final dice que no se ejecutó ninguna prueba | nadie |
| Otro código, y las dependencias | un informe de pruebas que pasaron | una persona, si el riesgo es alto |
| Acceso y permisos | pruebas que pasaron, y una revisión de seguridad o tu palabra si no la hay | una persona |
| Infraestructura, pipelines, SQL y los ajustes del asistente | ninguna prueba los cubre, y la pregunta lo dice | una persona |

## Terminar sin pruebas { #without }

Puede que un proyecto no tenga pruebas para algo. Entonces solo tú puedes aceptar que el trabajo termine, y dices por qué. El asistente te pide el motivo, y tu cliente lo enseña con la pregunta:

```text
This change has HIGH risk and no test was run. Do you accept that it ends as it is, without tests?
Tests: none were run
Why without tests: There is no test bench for this printer; I tried it by hand
```

```bash
atipspec approve --no-tests "There is no test bench for this printer; I tried it by hand" 8c4c7ffbff78
```

- Es una sola pregunta, junto con el riesgo.
- Queda como **aceptado**, con tu motivo, nunca como prueba superada.
- Vale para lo que viste: si cambia el código, se pregunta otra vez.
- Una prueba que falla nunca se acepta así, tampoco cuando nadie entrega su informe. Ni un criterio de una especificación sin su prueba.
- El asistente no puede darse este permiso. Un proyecto o una empresa puede [prohibirlo para todos](../reference/configuration.md#atipspecworkspacejson).

## Primero las pruebas

Para cada criterio nuevo o cambiado, AtipSpec debe haber visto su prueba fallar y luego pasar, en los informes JUnit escritos durante la tarea. Si un criterio cambia a mitad, su prueba tiene que fallar otra vez. Sin eso la tarea no termina:

```text
  - AC-001, AC-002: its test was not seen failing before. Run it without the code (what compiles is enough) and with it, or a person agrees: atipspec approve --no-tdd 937151ba4408
```

## Desactivarlo

Para una tarea, [dilo en el chat](../decide/approve.md#no-tdd). Para todos, pon `"tdd": false` en la [configuración](../configure.md). Una corrección escribe antes la prueba que falla; un cambio pequeño solo pide una comprobación.

## Criterios que solo ve una persona

Márcalos `[manual]` en la especificación. No tienen prueba y la tarea te espera: el asistente te dice cómo verlo y, tras tu sí, tu cliente te pregunta.

```text
Did you check this yourself, and is it as it says?
Risk: LOW
  AC-003: the list is easy to read on a phone
```

Queda registrado como comprobado por una persona, nunca como prueba superada, y vale para lo que viste: si cambia el texto, o cualquier archivo que no sea una especificación o una prueba, lo cambie quien lo cambie, lo compruebas otra vez. Para terminar sin ello, dilo: queda como no comprobado a propósito (`atipspec finish --unchecked`).

Cada comprobación tiene uno de estos estados:

| Estado | Significado |
|---|---|
| `PASSED` | verificado automáticamente |
| `ACCEPTED` | lo dijo una persona, para ese contenido. No es una demostración |
| `FAILED`, `BLOCKED` | falló, o no está demostrado e impide terminar |
| `UNKNOWN` | sin verificar |
| `SKIPPED` | omitido a propósito, o no comparable |

## Pruebas debilitadas

Quitar pruebas o aserciones, marcar pruebas como omitidas o relajar la configuración de las pruebas se señala:

```text
  - Possible weakening: file:root:tests/test_search.py: test test_finds removed; file:root:tests/test_search.py: test test_empty removed
```

Lo tiene que aceptar una persona.

Las pruebas de Python, JavaScript y TypeScript se comparan una a una. En Go, Java, Kotlin, C#, PHP, Ruby y Rust se comparan las líneas: se señalan menos aserciones, una más débil o constante, menos pruebas y omisiones nuevas; renombrar o mover una prueba, no. Cualquier otro cambio en esas líneas, y las pruebas de otro lenguaje, dicen `test strength SKIPPED` con el archivo, nunca que han pasado. Igual un archivo de más de 1 MB. Léelas tú.

## El informe

La comprobación final lee un XML de JUnit, normalmente `.atipspec/tmp/junit.xml`. Tu ejecutor de pruebas debe saber escribirlo; el `unittest` de Python no sabe. Con pytest:

```bash
python3 -m pytest --junitxml .atipspec/tmp/junit.xml
```

```bash
atipspec finish --report .atipspec/tmp/junit.xml
```

Un informe anterior al último cambio no cuenta. AtipSpec no puede saber quién ejecutó las pruebas, ni si las del informe tratan de lo que cambió. Tu pipeline puede [comprobar los criterios con sus propios resultados](../company.md#ci).
