# Testes

O assistente comprova cada critério com um teste.

## Quando um teste é necessário { #needed }

O que se verifica depende do que muda. Quem decide depende do risco. Mais risco nunca retira uma verificação.

| O que muda | O que precisa ser comprovado | Quem decide |
|---|---|---|
| Texto e estilo | nada | ninguém |
| Um comentário, a forma de escrever o código, o aspecto de uma página, algo novo que ninguém usa ainda e o código que nada mais usa | nada; o final diz que nenhum teste foi executado | ninguém |
| Uma função, uma classe ou um valor que outro arquivo já usava, ou o que usa por dentro. E as dependências | um relatório de testes que passaram | uma pessoa, se o risco é alto |
| Acesso e permissões | testes que passaram, e uma revisão de segurança ou a sua palavra sem ela | uma pessoa |
| Infraestrutura, pipelines, SQL e os ajustes do assistente | nenhum teste os cobre, e a pergunta diz isso | uma pessoa |

Quantos arquivos usam algo não pede nada por si só. `finish` diz [o que mudou do que outros usavam](../reference/cli.md#what-a-change-alters), e quem são. Quando o AtipSpec não consegue saber o que mudou, pede o teste.

## Terminar sem testes { #without }

Um projeto pode não ter testes para alguma coisa. Então só você pode aceitar que o trabalho termine, e diz por quê. O assistente pede o motivo a você, e depois se você aceita, no chat. Num cliente que não diz quem escreve, o cliente mostra:

```text
This change has HIGH risk and no test was run. Do you accept that it ends as it is, without tests?
Tests: none were run
Why without tests: There is no test bench for this printer; I tried it by hand
Changes what others use: print_ticket (shop/printer.py), used by 3 files: shop/till.py, shop/orders.py and 1 more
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

### Um critério que já se cumpria { #already }

Um critério pode dizer algo que o código já faz, para que não se perca depois. O código não consegue fazer o teste dele falhar, e ninguém é perguntado se segue sem isso. Quando esse teste passou antes de o código mudar, na mesma execução em que falharam os testes novos do trabalho, `finish` diz ao assistente para vê-lo falhar por si mesmo, uma vez e sem tocar no código: ele o executa esperando o contrário, com o relatório, e o deixa como estava. A partir daí conta como qualquer outro teste que foi visto falhando; `finish` conta isso como `Already so`, e quem revisa a mudança recebe a lista.

O relatório dos testes é pedido quando você aceita a especificação, com o comando quando o projeto diz como, para que a primeira execução seja a que conta.

## Desligar

Para uma tarefa, [diga no chat](../decide/approve.md#no-tdd). Para todos, use `"tdd": false` na [configuração](../configure.md). Uma correção escreve antes o teste que falha; uma mudança pequena só pede uma conferência.

## Um teste que já passava

Quando uma página muda o que pede um critério anterior, o teste dele continua passando e não comprova nada da mudança. O assistente fica sabendo assim que você aprova a página: faz esse teste conferir o que é novo e o vê falhar antes de escrever o código. Se não puder, você pode aceitar seguir sem ele (`atipspec approve --no-tdd ID`).

## Critérios que nenhum teste comprova { #manual }

Marque-os `[manual]` na especificação. Ali vai só o que se vê, como se lê bem num celular: que uma caixa se desmarque ou que apareça uma etiqueta pode ter um teste. Se uma página muda e nada leva essa marca, ninguém a olha: a proposta e o final dizem isso a você.

### Quem olha

O assistente pergunta a você **uma vez em cada projeto**, e guarda a resposta:

| Você diz | O que acontece no fim |
|---|---|
| O assistente olha, e com quê: um navegador, ou os testes de navegador que o projeto já tenha | Ele olha, deixa uma captura ou um relatório, e o trabalho termina. Ninguém pergunta de novo |
| Você mesmo olha | Ele diz o que abrir, e pergunta no chat se você conferiu |

A proposta de cada especificação diz isso, então o seu sim também o abrange. **O que você escolheu só você muda.** O assistente pode devolver a revisão a você na hora, e não pode ficar com ela nem mudar com o que olha: se ele anota outra coisa (`atipspec looks assistant --with "Chrome"`), isso é só o que a próxima proposta dirá, com as palavras “Muda o que você escolheu”, e o seu sim decide. Até lá continua como você escolheu. Você também pode mudar isso, no seu terminal, com esse mesmo comando. Olhar com um navegador leva tempo e tokens, por isso ninguém abre um sem você dizer.

Se o que ele vê está errado, corrige e olha de novo. Se não consegue olhar, ou depende do seu gosto, pergunta a você no chat.

```bash
atipspec finish --checked "Chrome at 360 px: the list fits" --evidence .atipspec/tmp/phone.png
```

O AtipSpec confere que a captura ou o relatório existe, não está vazio e é posterior à última mudança. Não consegue saber se mostra o que o assistente diz.

Nunca se mistura quem conferiu cada critério:

| O que aconteceu | Como fica | Resolve? |
|---|---|---|
| Passou um teste | verificado por um teste | sim |
| Você deixou para o assistente, e ele olhou, com uma captura ou um relatório | conferido pelo assistente | sim |
| O assistente olhou, e você não tinha deixado para ele | o assistente diz como o conferiu | não, você decide |
| Você aceita o que o assistente diz que conferiu | aceito por uma pessoa | sim |
| Você aceita como está, e ninguém diz que olhou | aceito sem verificar | sim |
| Você diz que olhou | conferido por uma pessoa | sim |

Nenhum deles é nunca um teste que passou. Vale para o que havia: se o texto mudar, ou qualquer arquivo que não seja uma especificação ou um teste, mude quem mudar, olha-se de novo. Para terminar sem isso, diga: fica como não conferido de propósito (`atipspec finish --unchecked`).

### O que se guarda { #kept }

A captura ou o relatório nomeado com `--evidence` é copiado para `.atipspec/state/`, nesta máquina e fora do Git, com quem olhou, como, quando e quais arquivos. Qualquer sessão e qualquer cliente vê. Só esses arquivos são guardados: no máximo 6 em cada fechamento, de 5 MB, e nenhum relatório que pareça ter um segredo. **O AtipSpec não pode ver o que há em uma captura**: não nomeie uma com dados pessoais. As cópias são apagadas depois de 90 dias, ou dos que [`evidence_days`](../reference/configuration.md#atipspecworkspacejson) disser; o que foi dito fica.

Se um trabalho posterior muda um desses arquivos, consta como olhado antes da última mudança. O que você só aceitou, e ninguém olhou, nunca consta como olhado: o quadro, `finish`, `task show` e `impact` dizem que foi aceito sem verificar. Quem olhar de novo acrescenta, também quando essa tarefa já terminou: `atipspec finish TAREFA --checked "COMO" --evidence ARQUIVO`. Não muda nada de como foi aceita.

| Estado | Significado |
|---|---|
| `PASSED` | verificado automaticamente |
| `ACCEPTED` | uma pessoa disse, para esse conteúdo. Não é uma prova |
| `REVIEWED` | o assistente olhou, como uma pessoa escolheu, para esse conteúdo. Não é uma prova |
| `FAILED`, `BLOCKED` | falhou, ou não está comprovado e impede terminar |
| `UNKNOWN` | sem verificar |
| `SKIPPED` | omitido de propósito, ou não comparável |

## Testes enfraquecidos

Remover testes ou asserções, marcar testes para serem pulados ou afrouxar a configuração dos testes é sinalizado:

```text
  - Possible weakening: file:root:tests/test_search.py: test test_finds removed; file:root:tests/test_search.py: test test_empty removed
```

Uma pessoa precisa aceitar. O teste de um critério que você mudou ou tirou é aceito com a especificação, se a proposta o nomeou: em Python, JavaScript e TypeScript.

Apagar um arquivo de testes inteiro também é perguntado, uma vez, no fim. Não é perguntado se você já tinha deixado apagá-lo, se só mudou de nome com o mesmo conteúdo, ou se o seu sim a uma proposta nomeou todos os testes dele. Se o assistente espalha os testes em outros arquivos, perguntam a você: ninguém mais pode saber que continuam conferindo o mesmo. Um arquivo de apoio dos testes é dito, e não perguntado.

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
