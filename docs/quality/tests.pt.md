# Testes

O assistente comprova cada critério com um teste.

## Teste primeiro

Para cada critério novo ou alterado, o AtipSpec precisa ter visto o teste falhar e depois passar, nos relatórios JUnit escritos durante a tarefa. Se um critério muda no meio, o teste precisa falhar de novo. Sem isso a tarefa não termina:

```text
  - AC-001, AC-002: its test was not seen failing before. Run it without the code (what compiles is enough) and with it, or a person agrees: atipspec approve --no-tdd 937151ba4408
```

## Desligar

Para uma tarefa, [diga no chat](../decide/approve.md#no-tdd). Para todos, use `"tdd": false` na [configuração](../configure.md). Uma correção escreve antes o teste que falha; uma mudança pequena só pede uma conferência.

## Critérios que só uma pessoa vê

Marque-os `[manual]` na especificação. Não têm teste e aparecem como não verificados.

## Testes enfraquecidos

Remover testes ou asserções, marcar testes para serem pulados ou afrouxar a configuração dos testes é sinalizado:

```text
  - Possible weakening: file:root:tests/test_search.py: test test_finds removed; file:root:tests/test_search.py: test test_empty removed
```

Uma pessoa precisa aceitar.

Os testes de Python, JavaScript e TypeScript são comparados um a um. Em Go, Java, Kotlin, C#, PHP, Ruby e Rust são comparadas as linhas: menos asserções, uma mais fraca ou constante, menos testes e novos testes pulados são sinalizados; renomear ou mover um teste, não. Qualquer outra mudança nessas linhas, e os testes de outra linguagem, dizem `test strength SKIPPED` com o arquivo, nunca que passaram. O mesmo vale para um arquivo com mais de 1 MB. Leia você.

## O relatório

A conferência final lê um XML JUnit, normalmente `.atipspec/tmp/junit.xml`. O seu executor de testes precisa saber escrevê-lo; o `unittest` do Python não sabe. Com pytest:

```bash
python3 -m pytest --junitxml .atipspec/tmp/junit.xml
```

```bash
atipspec finish --report .atipspec/tmp/junit.xml
```

Um relatório anterior à última mudança não vale. O AtipSpec não sabe quem rodou os testes. Proteja a integração com o seu CI.
