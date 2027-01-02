# Pruebas

El asistente demuestra cada criterio con una prueba.

## Cuándo hace falta una prueba { #needed }

Lo que se comprueba depende de lo que cambia. Quién decide depende del riesgo. Más riesgo nunca quita una comprobación.

| Qué cambia | Qué hay que demostrar | Quién decide |
|---|---|---|
| Texto y estilo | nada | nadie |
| Un comentario, la forma de escribir el código, el aspecto de una página, algo nuevo que nadie usa todavía y el código que nada más usa | nada; el final dice que no se ejecutó ninguna prueba | nadie |
| Una función, una clase o un valor que otro archivo ya usaba, o lo que usa por dentro. Y las dependencias | un informe de pruebas que pasaron | una persona, si el riesgo es alto |
| Acceso y permisos | pruebas que pasaron, y una revisión de seguridad o tu palabra si no la hay | una persona |
| Infraestructura, pipelines, SQL y los ajustes del asistente | ninguna prueba los cubre, y la pregunta lo dice | una persona |

Cuántos archivos usan algo no pide nada por sí solo. `finish` dice [qué ha cambiado de lo que otros usaban](../reference/cli.md#what-a-change-alters), y quiénes son. Cuando AtipSpec no puede saber qué ha cambiado, pide la prueba.

## Terminar sin pruebas { #without }

Puede que un proyecto no tenga pruebas para algo. Entonces solo tú puedes aceptar que el trabajo termine, y dices por qué. El asistente te pide el motivo, y después si lo aceptas, en el chat. En un cliente que no dice quién escribe, lo enseña el cliente:

```text
This change has HIGH risk and no test was run. Do you accept that it ends as it is, without tests?
Tests: none were run
Why without tests: There is no test bench for this printer; I tried it by hand
Changes what others use: print_ticket (shop/printer.py), used by 3 files: shop/till.py, shop/orders.py and 1 more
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

### Un criterio que ya se cumplía { #already }

Un criterio puede decir algo que el código ya hace, para que no se pierda más adelante. El código no puede hacer fallar su prueba, y a nadie se le pregunta si se sigue sin eso. Cuando esa prueba pasó antes de cambiar el código, en la misma ejecución en que fallaron las pruebas nuevas del trabajo, `finish` le dice al asistente que la vea fallar por sí misma, una vez y sin tocar el código: la ejecuta esperando lo contrario, con su informe, y la deja como estaba. Desde entonces cuenta como cualquier otra prueba que se vio fallar; `finish` lo cuenta como `Already so`, y quien revisa el cambio recibe la lista.

El informe de las pruebas se pide cuando aceptas la especificación, con la orden cuando el proyecto dice cómo, para que la primera ejecución sea la que cuente.

## Desactivarlo

Para una tarea, [dilo en el chat](../decide/approve.md#no-tdd). Para todos, pon `"tdd": false` en la [configuración](../configure.md). Una corrección escribe antes la prueba que falla; un cambio pequeño solo pide una comprobación.

## Una prueba que ya pasaba

Cuando una página cambia lo que pide un criterio anterior, su prueba sigue pasando y no demuestra nada del cambio. Al asistente se le dice en cuanto acuerdas la página: hace que esa prueba compruebe lo nuevo y la ve fallar antes de escribir el código. Si no puede, tú puedes aceptar que siga sin ella (`atipspec approve --no-tdd ID`).

## Criterios que ninguna prueba demuestra { #manual }

Márcalos `[manual]` en la especificación. Ahí va solo lo que se ve, como si se lee bien en un móvil: que una casilla se desmarque o que aparezca una etiqueta puede tener una prueba. Si una página cambia y nada lleva esa marca, nadie la mira: te lo dicen la propuesta y el final.

### Quién los mira

El asistente te lo pregunta **una vez en cada proyecto**, y guarda la respuesta:

| Tú dices | Qué pasa al final |
|---|---|
| Lo mira el asistente, y con qué: un navegador, o las pruebas de navegador que ya tenga el proyecto | Lo mira, deja una captura o un informe, y el trabajo termina. Nadie te vuelve a preguntar |
| Lo miras tú | Te dice qué abrir, y te pregunta en el chat si lo has comprobado |

La propuesta de cada especificación lo dice, así que tu sí lo abarca también. **Lo que elegiste solo lo cambias tú.** El asistente puede devolverte la revisión al momento, y no puede quedársela ni cambiar con qué mira: si anota otra cosa (`atipspec looks assistant --with "Chrome"`), eso es solo lo que dirá la próxima propuesta, con las palabras «Cambia lo que elegiste», y tu sí lo decide. Hasta entonces sigue como elegiste. También puedes cambiarlo tú, en tu terminal, con esa misma orden. Mirar con un navegador lleva tiempo y tokens, así que nadie abre uno sin que lo digas.

Si lo que ve está mal, lo corrige y vuelve a mirar. Si no puede mirarlo, o depende de tu gusto, te lo pregunta en el chat.

```bash
atipspec finish --checked "Chrome at 360 px: the list fits" --evidence .atipspec/tmp/phone.png
```

AtipSpec comprueba que la captura o el informe existe, no está vacío y es posterior al último cambio. No puede saber si enseña lo que dice el asistente.

Nunca se mezcla quién comprobó cada criterio:

| Qué pasó | Cómo queda | ¿Lo resuelve? |
|---|---|---|
| Pasó una prueba | verificado por una prueba | sí |
| Se lo dejaste al asistente, y lo miró, con una captura o un informe | comprobado por el asistente | sí |
| Lo miró el asistente, y no se lo habías dejado | el asistente dice cómo lo comprobó | no, decides tú |
| Aceptas lo que el asistente dice que comprobó | aceptado por una persona | sí |
| Lo aceptas como está, y nadie dice que lo haya mirado | aceptado sin comprobar | sí |
| Dices que lo has mirado tú | comprobado por una persona | sí |

Ninguno es nunca una prueba superada. Vale para lo que había: si cambia el texto, o cualquier archivo que no sea una especificación o una prueba, lo cambie quien lo cambie, se vuelve a mirar. Para terminar sin ello, dilo: queda como no comprobado a propósito (`atipspec finish --unchecked`).

### Qué se guarda { #kept }

La captura o el informe que se nombra con `--evidence` se copia en `.atipspec/state/`, en esta máquina y fuera de Git, con quién miró, cómo, cuándo y qué archivos. Lo ve cualquier sesión y cualquier cliente. Solo se guardan esos archivos: como mucho 6 en cada cierre, de 5 MB, y ningún informe que parezca tener un secreto. **AtipSpec no puede ver qué hay en una captura**: no nombres una con datos personales. Las copias se borran a los 90 días, o a los que diga [`evidence_days`](../reference/configuration.md#atipspecworkspacejson); lo que se dijo se queda.

Si un trabajo posterior cambia uno de esos archivos, consta como mirado antes del último cambio. Lo que solo aceptaste, y nadie miró, nunca consta como mirado: el tablero, `finish`, `task show` e `impact` dicen que se aceptó sin comprobar. Quien lo mire otra vez lo añade, también cuando esa tarea ya terminó: `atipspec finish TAREA --checked "CÓMO" --evidence ARCHIVO`. No cambia nada de cómo se aceptó.

Cada comprobación tiene uno de estos estados:

| Estado | Significado |
|---|---|
| `PASSED` | verificado automáticamente |
| `ACCEPTED` | lo dijo una persona, para ese contenido. No es una demostración |
| `REVIEWED` | lo miró el asistente, como eligió una persona, para ese contenido. No es una demostración |
| `FAILED`, `BLOCKED` | falló, o no está demostrado e impide terminar |
| `UNKNOWN` | sin verificar |
| `SKIPPED` | omitido a propósito, o no comparable |

## Pruebas debilitadas

Quitar pruebas o aserciones, marcar pruebas como omitidas o relajar la configuración de las pruebas se señala:

```text
  - Possible weakening: file:root:tests/test_search.py: test test_finds removed; file:root:tests/test_search.py: test test_empty removed
```

Lo tiene que aceptar una persona. La prueba de un criterio que cambiaste o quitaste se acepta con la especificación, si la propuesta la nombró: en Python, JavaScript y TypeScript.

Borrar un archivo de pruebas entero también se pregunta, una vez, al final. No se pregunta si ya habías dejado borrarlo, si solo cambió de nombre con el mismo contenido, o si tu sí a una propuesta nombró todas sus pruebas. Si el asistente reparte sus pruebas en otros archivos, se te pregunta: nadie más puede saber que siguen comprobando lo mismo. Un archivo de apoyo de las pruebas se dice, y no se pregunta.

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
