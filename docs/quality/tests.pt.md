# Testes

O assistente comprova cada critério com um teste.

## Quando um teste é necessário { #needed }

O que se verifica depende do que muda. Quem decide depende do risco. Mais risco nunca retira uma verificação.

| O que muda | O que precisa ser comprovado | Quem decide |
|---|---|---|
| Texto e estilo | nada | ninguém |
| Código que nada mais usa, sem outro risco | nada; o final diz que nenhum teste foi executado | ninguém |
| Outro código, e dependências | um relatório de testes que passaram | uma pessoa, se o risco é alto |
| Acesso e permissões | testes que passaram, e uma revisão de segurança ou a sua palavra sem ela | uma pessoa |
| Infraestrutura, pipelines, SQL e os ajustes do assistente | nenhum teste os cobre, e a pergunta diz isso | uma pessoa |

## Terminar sem testes { #without }

Um projeto pode não ter testes para alguma coisa. Então só você pode aceitar que o trabalho termine, e diz por quê. O assistente pede o motivo a você, e o seu cliente o mostra com a pergunta:

```text
This change has HIGH risk and no test was run. Do you accept that it ends as it is, without tests?
Tests: none were run
Why without tests: There is no test bench for this printer; I tried it by hand
```

```bash
atipspec approve --no-tests "There is no test bench for this printer; I tried it by hand" 8c4c7ffbff78
```

- É uma só pergunta, junto com o risco.
- Fica registrado como **aceito**, com o seu motivo, nunca como um teste que passou.
- Vale para o que você viu: se o código mudar, você é perguntado de novo.
- Um teste que falha nunca é aceito assim, nem quando ninguém entrega o seu relatório. Um critério de uma especificação sem o seu teste também não.
- O assistente não pode dar esta permissão a si mesmo. Um projeto ou uma empresa pode [proibi-la para todos](../reference/configuration.md#atipspecworkspacejson).

## Teste primeiro

Para cada critério novo ou alterado, o AtipSpec precisa ter visto o teste falhar e depois passar, nos relatórios JUnit escritos durante a tarefa. Se um critério muda no meio, o teste precisa falhar de novo. Sem isso a tarefa não termina:

```text
  - AC-001, AC-002: its test was not seen failing before. Run it without the code (what compiles is enough) and with it, or a person agrees: atipspec approve --no-tdd 937151ba4408
```

## Desligar

Para uma tarefa, [diga no chat](../decide/approve.md#no-tdd). Para todos, use `"tdd": false` na [configuração](../configure.md). Uma correção escreve antes o teste que falha; uma mudança pequena só pede uma conferência.

## Critérios que só uma pessoa vê

Marque-os `[manual]` na especificação. Não têm teste e a tarefa espera por você: o assistente mostra como ver e, depois do seu sim, o seu cliente pergunta a você.

```text
Did you check this yourself, and is it as it says?
Risk: LOW
  AC-003: the list is easy to read on a phone
```

Fica registrado como conferido por uma pessoa, nunca como teste que passou, e vale para o que você viu: se mudar o texto, ou qualquer arquivo que não seja uma especificação ou um teste, mude quem mudar, você confere de novo. Para terminar sem isso, diga: fica como não conferido de propósito (`atipspec finish --unchecked`).

Cada verificação tem um destes estados:

| Estado | Significado |
|---|---|
| `PASSED` | verificado automaticamente |
| `ACCEPTED` | uma pessoa disse, para esse conteúdo. Não é uma prova |
| `FAILED`, `BLOCKED` | falhou, ou não está comprovado e impede terminar |
| `UNKNOWN` | sem verificar |
| `SKIPPED` | omitido de propósito, ou não comparável |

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

Um relatório anterior à última mudança não vale. O AtipSpec não sabe quem rodou os testes, nem se os do relatório tratam do que mudou. O seu pipeline pode [conferir os critérios com os próprios resultados](../company.md#ci).
